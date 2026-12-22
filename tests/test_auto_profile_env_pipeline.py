from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from shared.chromie_runtime.llm_diagnostics import ollama_prompt_preflight_diagnostics


ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts" / "generate_runtime_env.py"
MODEL_KEYS = (
    "AGENT_MODEL",
    "OLLAMA_MODEL",
    "AGENT_USER_MEANING_INTERPRETER_MODEL",
    "AGENT_COGNITIVE_GATEWAY_ATTENTION_MODEL",
    "AGENT_PLANNER_MODEL",
    "AGENT_GOAL_ASSOCIATION_MODEL",
    "AGENT_DELIBERATIVE_MODEL",
)


def parse_env(path: Path) -> dict[str, str]:
    command = [
        "bash",
        "-lc",
        f"set -a; source {path!s}; set +a; env -0",
    ]
    result = subprocess.run(command, check=True, capture_output=True)
    values: dict[str, str] = {}
    for item in result.stdout.split(b"\0"):
        if not item or b"=" not in item:
            continue
        key, value = item.split(b"=", 1)
        values[key.decode()] = value.decode()
    return values


class AutomaticProfileEnvironmentTests(unittest.TestCase):
    def _minimal_root(self, directory: str) -> Path:
        root = Path(directory)
        (root / "scripts").mkdir(parents=True)
        (root / "env").mkdir()
        shutil.copy2(ROOT / ".env.common", root / ".env.common")
        shutil.copytree(ROOT / "env" / "profiles", root / "env" / "profiles")
        shutil.copytree(ROOT / "env" / "modes", root / "env" / "modes")
        shutil.copytree(ROOT / "env" / "validation", root / "env" / "validation")
        shutil.copy2(ROOT / "scripts" / "detect_hardware_profile.sh", root / "scripts")
        return root

    def _system_info(self, path: Path, *, gpu: str, compute: str, memory: str, cuda_arch: str) -> None:
        path.write_text(
            "\n".join(
                (
                    "CHROMIE_OS_KERNEL='Linux test'",
                    "CHROMIE_HOST_TIMEZONE=Asia/Shanghai",
                    "CHROMIE_CPU_ARCH=x86_64",
                    "CHROMIE_CPU_MODEL='Test CPU'",
                    "CHROMIE_CPU_CORES=24",
                    "CHROMIE_MEM_TOTAL_MIB=65536",
                    "CHROMIE_IS_JETSON=0",
                    "CHROMIE_JETSON_MODEL=''",
                    f"CHROMIE_NVIDIA_GPU_NAME={gpu!r}",
                    f"CHROMIE_NVIDIA_COMPUTE_CAP={compute}",
                    f"CHROMIE_NVIDIA_MEMORY_TOTAL_MIB={memory}",
                    f"CHROMIE_DETECTED_CUDA_ARCH={cuda_arch}",
                    "",
                )
            ),
            encoding="utf-8",
        )

    @staticmethod
    def _generator_env() -> dict[str, str]:
        env = dict(os.environ)
        # Tests that validate default mode selection must not inherit operator
        # state leaked by another test or by the developer's current shell.
        env.pop("CHROMIE_OPERATOR_MODE", None)
        # A stale inherited hardware marker must not control selection.
        env["CHROMIE_HARDWARE_PROFILE"] = "rtx4090_laptop"
        return env

    def _generate(
        self,
        root: Path,
        system_info: Path,
        *,
        check: bool = True,
        strict: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        env = self._generator_env()
        if strict:
            env["CHROMIE_ENV_STRICT"] = "1"
        else:
            env.pop("CHROMIE_ENV_STRICT", None)
        return subprocess.run(
            [
                "python3",
                str(GENERATOR),
                "--root",
                str(root),
                "--system-info-file",
                str(system_info),
            ],
            cwd=root,
            env=env,
            check=check,
            capture_output=True,
            text=True,
        )


    def test_operator_modes_own_complete_supported_combinations(self) -> None:
        required = {
            "CHROMIE_OPERATOR_MODE",
            "ORCH_ENABLE_AGENT",
            "ORCH_ENABLE_INTERACTION_RESPONSE",
            "ORCH_ENABLE_SORIDORMI_CAPABILITIES",
            "ORCH_COGNITIVE_RUNTIME_MODE",
            "ORCH_ACTION_DRY_RUN",
        }
        modes = {}
        for path in sorted((ROOT / "env" / "modes").glob("*.env")):
            values = {}
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values[key] = value
            modes[path.stem] = values
            with self.subTest(mode=path.stem):
                self.assertEqual(required - values.keys(), set())
                self.assertEqual(values["CHROMIE_OPERATOR_MODE"], path.stem)
                self.assertEqual(values["ORCH_COGNITIVE_RUNTIME_MODE"], "apply")
        self.assertEqual(
            set(modes),
            {"qualification", "services", "speech", "voice_mujoco"},
        )
        for mode_name in ("services", "speech", "voice_mujoco"):
            with self.subTest(mode=mode_name, budget="user_meaning_interpreter"):
                self.assertEqual(
                    modes[mode_name]["AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"],
                    "60000",
                )
                self.assertEqual(
                    modes[mode_name]["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"],
                    "65000",
                )


    def test_process_selected_operator_mode_is_applied_and_protected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            env = self._generator_env()
            env["CHROMIE_OPERATOR_MODE"] = "voice_mujoco"
            completed = subprocess.run(
                [
                    "python3",
                    str(GENERATOR),
                    "--root",
                    str(root),
                    "--system-info-file",
                    str(system_info),
                ],
                cwd=root,
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            values = parse_env(root / ".env.runtime")
            manifest = json.loads(
                (root / ".chromie" / "runtime_profile.json").read_text()
            )

        self.assertIn("Operator mode: voice_mujoco", completed.stdout)
        self.assertEqual(values["CHROMIE_OPERATOR_MODE"], "voice_mujoco")
        self.assertEqual(values["ORCH_ENABLE_SORIDORMI_CAPABILITIES"], "1")
        self.assertEqual(values["ORCH_ACTION_DRY_RUN"], "false")
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "60000")
        self.assertEqual(values["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "65000")
        self.assertEqual(manifest["active_operator_mode"], "voice_mujoco")
        self.assertEqual(
            manifest["cognitive_budgets"]["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"],
            "65000",
        )
        self.assertIn("user_meaning_interpreter=60000ms", completed.stdout)
        self.assertIn("host_user_meaning_interpreter=65000ms", completed.stdout)

    def test_every_profile_owns_the_complete_model_plan(self) -> None:
        for profile in sorted((ROOT / "env" / "profiles").glob("*.env")):
            values = {}
            for raw in profile.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values[key] = value
            with self.subTest(profile=profile.name):
                self.assertEqual(set(MODEL_KEYS) - values.keys(), set())
                self.assertTrue(all(values[key] for key in MODEL_KEYS))

    def test_rtx5090_is_detected_and_generates_one_reasoning_model(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            result = self._generate(root, system_info)
            values = parse_env(root / ".env.runtime")
            manifest = json.loads((root / ".chromie" / "runtime_profile.json").read_text())

        self.assertIn("Auto-detected hardware profile: rtx5090", result.stdout)
        self.assertEqual(values["CHROMIE_ACTIVE_PROFILE"], "rtx5090")
        self.assertEqual(values["CHROMIE_HOST_TIMEZONE"], "Asia/Shanghai")
        for key in (*MODEL_KEYS, "AGENT_SKILL_SELECTION_MODEL"):
            self.assertEqual(values[key], "chromie-gemma4-12b", key)
        self.assertEqual(
            values["ASR_MODEL_REVISION"],
            "asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17",
        )
        self.assertEqual(values["TTS_MODEL_SIZE"], "0.6B")
        self.assertEqual(values["TTS_COSYVOICE_COMPACT_COGNITION"], "0")
        self.assertNotIn("TTS_COSYVOICE_OLLAMA_NUM_CTX", values)
        self.assertEqual(values["AGENT_COGNITIVE_ACTIVATION_NUM_CTX"], "65536")
        self.assertEqual(values["OLLAMA_MAX_LOADED_MODELS"], "1")
        self.assertEqual(values["OLLAMA_REQUIRE_ALL_WARM_MODELS_RESIDENT"], "1")
        self.assertEqual(values["OLLAMA_FLASH_ATTENTION"], "1")
        self.assertEqual(values["OLLAMA_KV_CACHE_TYPE"], "q8_0")
        for key in (
            "OLLAMA_NUM_CTX",
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_NUM_CTX",
            "AGENT_USER_MEANING_INTERPRETER_LLM_NUM_CTX",
            "AGENT_GOAL_ASSOCIATION_NUM_CTX",
            "AGENT_PLANNER_NUM_CTX",
            "AGENT_DELIBERATIVE_NUM_CTX",
        ):
            self.assertEqual(values[key], "65536", key)
        self.assertEqual(values["AGENT_SKILL_SELECTION_NUM_CTX"], "65536")
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_LLM_NUM_PREDICT"], "2048")
        self.assertEqual(values["AGENT_GOAL_ASSOCIATION_NUM_PREDICT"], "2048")
        self.assertEqual(values["AGENT_PLANNER_NUM_PREDICT"], "4096")
        self.assertEqual(values["AGENT_DELIBERATIVE_NUM_PREDICT"], "4096")
        self.assertEqual(values["AGENT_LLM_CONTEXT_SAFETY_MARGIN_TOKENS"], "2048")
        self.assertEqual(manifest["active_profile"], "rtx5090")
        self.assertEqual(manifest["active_operator_mode"], "speech")
        self.assertEqual(values["CHROMIE_OPERATOR_MODE"], "speech")
        self.assertEqual(manifest["mode_file"], "env/modes/speech.env")
        self.assertEqual(manifest["active_ollama_models"], [])
        self.assertEqual(manifest["active_inference_models"], ["chromie-gemma4-12b"])
        self.assertEqual(values["AGENT_LLM_PROVIDER"], "basalt")
        inference = json.loads(values["AGENT_INFERENCE_CONFIG"])
        self.assertEqual(set(inference["models"]), {"*"})
        binding = inference["models"]["*"]
        self.assertEqual(binding["model"], values["AGENT_MODEL"])
        backend = inference["backends"][binding["backend"]]
        self.assertEqual(backend["type"], "basalt")
        self.assertEqual(backend["endpoint"], "http://chromie-llm:8080/v1")
        self.assertEqual(backend["max_in_flight"], 2)
        self.assertEqual(backend["max_waiting"], 4)
        self.assertEqual(values["CHROMIE_COMPOSE_OVERRIDE_FILES"], "docker-compose.basalt.yml")
        self.assertEqual(values["WARM_OLLAMA_BEFORE_ORCH"], "0")
        self.assertEqual(values["ORCH_PRESENTATION_COMPUTE_LEASE_ENABLED"], "0")
        self.assertEqual(manifest["fingerprint"], values["CHROMIE_RUNTIME_ENV_FINGERPRINT"])
        self.assertEqual(
            manifest["cognitive_budgets"]["CHROMIE_COGNITIVE_BUDGET_PROFILE"],
            "interactive",
        )
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "60000")
        self.assertEqual(values["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "65000")
        self.assertEqual(
            manifest["cognitive_budgets"]["AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"],
            "60000",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"],
            "65000",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS"],
            "300000",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["ORCH_TTS_PLAYBACK_START_TIMEOUT_MS"],
            "6000",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["OLLAMA_NUM_CTX"],
            "65536",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["AGENT_DELIBERATIVE_NUM_PREDICT"],
            "4096",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["AGENT_LLM_CONTEXT_SAFETY_MARGIN_TOKENS"],
            "2048",
        )

    def test_rtx4090_laptop_is_detected_without_manual_profile_argument(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 4090 Laptop GPU",
                compute="8.9",
                memory="16384",
                cuda_arch="89",
            )
            self._generate(root, system_info)
            values = parse_env(root / ".env.runtime")
            manifest = json.loads((root / ".chromie" / "runtime_profile.json").read_text())

        self.assertEqual(values["CHROMIE_ACTIVE_PROFILE"], "rtx4090_laptop")
        served_model = "chromie-qwen35-4b"
        ollama_fallback_model = "qwen3.5:4b"
        self.assertEqual(
            values["AGENT_USER_MEANING_INTERPRETER_MODEL"],
            served_model,
        )
        for key in (
            "AGENT_MODEL",
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_MODEL",
            "AGENT_GOAL_ASSOCIATION_MODEL",
            "AGENT_PLANNER_MODEL",
            "AGENT_DELIBERATIVE_MODEL",
            "AGENT_SKILL_SELECTION_MODEL",
        ):
            self.assertEqual(values[key], served_model, key)
            self.assertNotIn(":", values[key], key)
        self.assertEqual(values["OLLAMA_MODEL"], ollama_fallback_model)
        self.assertEqual(values["TTS_COSYVOICE_COMPACT_COGNITION"], "0")
        self.assertNotIn("TTS_COSYVOICE_OLLAMA_NUM_CTX", values)
        self.assertEqual(values["AGENT_COGNITIVE_ACTIVATION_NUM_CTX"], "49152")
        self.assertEqual(values["OLLAMA_MAX_LOADED_MODELS"], "1")
        self.assertEqual(values["OLLAMA_NUM_PARALLEL"], "1")
        self.assertNotIn("OLLAMA_REQUIRE_ALL_WARM_MODELS_RESIDENT", values)
        self.assertEqual(values["OLLAMA_FLASH_ATTENTION"], "1")
        self.assertEqual(values["OLLAMA_KV_CACHE_TYPE"], "q8_0")
        self.assertEqual(manifest["active_ollama_models"], [])
        self.assertEqual(manifest["active_inference_models"], [served_model])
        self.assertEqual(values["AGENT_LLM_PROVIDER"], "sglang")
        self.assertEqual(values["AGENT_SGLANG_URL"], "http://chromie-llm:30000/v1")
        self.assertEqual(
            values["CHROMIE_COMPOSE_OVERRIDE_FILES"],
            "docker-compose.sglang-rtx4090-laptop.yml",
        )
        self.assertEqual(values["WARM_OLLAMA_BEFORE_ORCH"], "0")
        self.assertEqual(values["ORCH_PRESENTATION_COMPUTE_LEASE_ENABLED"], "1")
        self.assertEqual(values["ORCH_PRESENTATION_COMPUTE_LEASE_MODE"], "in_place")
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_LLM_NUM_CTX"], "16384")
        for key in (
            "OLLAMA_CONTEXT_LENGTH",
            "OLLAMA_NUM_CTX",
            "AGENT_PLANNER_NUM_CTX",
            "AGENT_DELIBERATIVE_NUM_CTX",
        ):
            self.assertEqual(values[key], "49152", key)
        for key in (
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_NUM_CTX",
            "AGENT_GOAL_ASSOCIATION_NUM_CTX",
            "AGENT_SKILL_SELECTION_NUM_CTX",
        ):
            self.assertEqual(values[key], "32768", key)
        self.assertEqual(values["AGENT_LLM_CONTEXT_SAFETY_MARGIN_TOKENS"], "2048")
        # Retained complete re-entry requests, including source Plan and terminal
        # Evidence, must fit without reducing their output allowance or margin.
        for context_key, input_chars, output_tokens in (
            ("AGENT_PLANNER_NUM_CTX", 62557, 2048),
            ("AGENT_DELIBERATIVE_NUM_CTX", 72056, 4096),
        ):
            with self.subTest(context_key=context_key):
                options = {
                    "num_ctx": int(values[context_key]),
                    "num_predict": output_tokens,
                }
                diagnostics = ollama_prompt_preflight_diagnostics(
                    prompt_chars=input_chars,
                    options=options,
                    chars_per_token=float(values["AGENT_LLM_PROMPT_CHARS_PER_TOKEN_ESTIMATE"]),
                    safety_margin_tokens=int(values["AGENT_LLM_CONTEXT_SAFETY_MARGIN_TOKENS"]),
                )
                self.assertFalse(any(item.event == "llm_prompt_budget_exceeded" for item in diagnostics))
                oversized = ollama_prompt_preflight_diagnostics(
                    prompt_chars=options["num_ctx"] * 2,
                    options=options,
                    chars_per_token=2.0,
                    safety_margin_tokens=2048,
                )
                self.assertTrue(any(item.event == "llm_prompt_budget_exceeded" for item in oversized))
        self.assertEqual(values["AGENT_COGNITIVE_GATEWAY_ATTENTION_TIMEOUT_MS"], "2500")
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "60000")
        self.assertEqual(values["AGENT_GOAL_ASSOCIATION_TIMEOUT_MS"], "60000")
        self.assertEqual(values["AGENT_PLANNER_TIMEOUT_MS"], "60000")
        self.assertEqual(values["AGENT_DELIBERATIVE_TIMEOUT_MS"], "120000")
        self.assertEqual(values["ORCH_GOAL_ASSOCIATION_TIMEOUT_MS"], "65000")
        self.assertEqual(values["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "65000")
        self.assertEqual(values["ORCH_PLANNER_TIMEOUT_MS"], "65000")
        self.assertEqual(values["ORCH_DELIBERATIVE_TIMEOUT_MS"], "125000")
        self.assertEqual(values["ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS"], "300000")
        self.assertEqual(values["ORCH_TTS_PLAYBACK_START_TIMEOUT_MS"], "6000")

    def test_primary_gpu_profiles_do_not_own_foreground_latency(self) -> None:
        retired_profile_owned_budgets = {
            "CHROMIE_COGNITIVE_BUDGET_PROFILE",
            "AGENT_TIMEOUT_MS",
            "ORCH_AGENT_TIMEOUT_MS",
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_TIMEOUT_MS",
            "AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS",
            "ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS",
            "AGENT_GOAL_ASSOCIATION_TIMEOUT_MS",
            "AGENT_PLANNER_TIMEOUT_MS",
            "AGENT_DELIBERATIVE_TIMEOUT_MS",
            "ORCH_GOAL_ASSOCIATION_TIMEOUT_MS",
            "ORCH_PLANNER_TIMEOUT_MS",
            "ORCH_DELIBERATIVE_TIMEOUT_MS",
            "ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS",
            "ORCH_TTS_PLAYBACK_START_TIMEOUT_MS",
        }
        for profile_name in ("rtx5090", "rtx4090_laptop"):
            values: dict[str, str] = {}
            profile = ROOT / "env" / "profiles" / f"{profile_name}.env"
            for raw in profile.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values[key] = value
            with self.subTest(profile=profile_name):
                self.assertEqual(retired_profile_owned_budgets & values.keys(), set())

    def test_qualification_operator_mode_owns_long_watchdogs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            env = self._generator_env()
            env["CHROMIE_OPERATOR_MODE"] = "qualification"
            subprocess.run(
                [
                    "python3",
                    str(GENERATOR),
                    "--root",
                    str(root),
                    "--system-info-file",
                    str(system_info),
                ],
                cwd=root,
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            values = parse_env(root / ".env.runtime")
            manifest = json.loads(
                (root / ".chromie" / "runtime_profile.json").read_text()
            )

        self.assertEqual(values["CHROMIE_OPERATOR_MODE"], "qualification")
        self.assertEqual(values["CHROMIE_COGNITIVE_BUDGET_PROFILE"], "qualification")
        self.assertEqual(values["AGENT_COGNITIVE_GATEWAY_ATTENTION_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_USER_MEANING_INTERPRETER_WARM_LLM_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_SKILL_SELECTION_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_EXTERNAL_INFORMATION_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_WEATHER_TIMEOUT_S"], "120")
        self.assertEqual(values["AGENT_GOAL_ASSOCIATION_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_PLANNER_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_DELIBERATIVE_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_DELIBERATIVE_NUM_CTX"], "40960")
        self.assertEqual(values["ORCH_AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS"], "150000")
        self.assertEqual(values["ORCH_GOAL_ASSOCIATION_TIMEOUT_MS"], "150000")
        self.assertEqual(values["ORCH_PLANNER_TIMEOUT_MS"], "150000")
        self.assertEqual(values["ORCH_DELIBERATIVE_TIMEOUT_MS"], "150000")
        self.assertEqual(values["ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS"], "900000")
        self.assertEqual(values["ORCH_TTS_PLAYBACK_START_TIMEOUT_MS"], "120000")
        self.assertEqual(values["AGENT_TIMEOUT_MS"], "240000")
        self.assertEqual(values["ORCH_AGENT_TIMEOUT_MS"], "300000")
        self.assertEqual(
            manifest["cognitive_budgets"]["CHROMIE_COGNITIVE_BUDGET_PROFILE"],
            "qualification",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS"],
            "900000",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["AGENT_DELIBERATIVE_NUM_CTX"],
            "40960",
        )
        self.assertEqual(
            manifest["cognitive_budgets"]["ORCH_TTS_PLAYBACK_START_TIMEOUT_MS"],
            "120000",
        )

    def test_generated_runtime_env_has_one_assignment_per_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            self._generate(root, system_info)
            assignments = [
                line.split("=", 1)[0]
                for line in (root / ".env.runtime").read_text().splitlines()
                if line and not line.startswith("#") and "=" in line
            ]

        self.assertEqual(len(assignments), len(set(assignments)))

    def test_profile_owned_local_values_are_ignored_and_safe_local_values_still_win(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            (root / ".env.local").write_text(
                "CHROMIE_HARDWARE_PROFILE=rtx4090_laptop\n"
                "AGENT_PLANNER_MODEL=stale-goal-interpreter-model\n"
                "LOG_LEVEL=DEBUG\n",
                encoding="utf-8",
            )
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            result = self._generate(root, system_info)
            values = parse_env(root / ".env.runtime")
            manifest = json.loads((root / ".chromie" / "runtime_profile.json").read_text())

        self.assertIn("[env][warning] Ignoring .env.local values", result.stderr)
        self.assertIn("AGENT_PLANNER_MODEL", result.stderr)
        self.assertEqual(values["CHROMIE_ACTIVE_PROFILE"], "rtx5090")
        self.assertEqual(values["CHROMIE_HARDWARE_PROFILE"], "rtx5090")
        self.assertNotEqual(values["AGENT_PLANNER_MODEL"], "stale-goal-interpreter-model")
        self.assertEqual(values["LOG_LEVEL"], "DEBUG")
        self.assertEqual(
            set(manifest["ignored_local_overrides"]),
            {
                            "CHROMIE_HARDWARE_PROFILE",
                "AGENT_PLANNER_MODEL",
            },
        )
        self.assertFalse(manifest["strict_local_conflicts"])

    def test_strict_mode_rejects_profile_owned_local_values_before_writing_runtime_env(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            (root / ".env.local").write_text(
                "AGENT_PLANNER_MODEL=stale-goal-interpreter-model\n",
                encoding="utf-8",
            )
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            result = self._generate(root, system_info, check=False, strict=True)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(".env.local overrides profile/mode/validation-owned settings", result.stderr)
            self.assertFalse((root / ".env.runtime").exists())
            self.assertFalse((root / ".env").exists())

    def test_ignored_local_profile_values_do_not_change_runtime_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            local_path = root / ".env.local"
            local_path.write_text("AGENT_PLANNER_MODEL=stale-one\n", encoding="utf-8")
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            self._generate(root, system_info)
            first = json.loads((root / ".chromie" / "runtime_profile.json").read_text())

            local_path.write_text("AGENT_PLANNER_MODEL=stale-two\n", encoding="utf-8")
            self._generate(root, system_info)
            second = json.loads((root / ".chromie" / "runtime_profile.json").read_text())

        self.assertEqual(first["fingerprint"], second["fingerprint"])
        self.assertEqual(first["ignored_local_overrides"], ["AGENT_PLANNER_MODEL"])
        self.assertEqual(second["ignored_local_overrides"], ["AGENT_PLANNER_MODEL"])

    def test_profile_cuda_arch_must_match_detected_hardware(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._minimal_root(directory)
            profile = root / "env" / "profiles" / "rtx5090.env"
            profile.write_text(profile.read_text().replace("TTS_CUDA_ARCH=120", "TTS_CUDA_ARCH=89"))
            system_info = root / "system.env"
            self._system_info(
                system_info,
                gpu="NVIDIA GeForce RTX 5090",
                compute="12.0",
                memory="32607",
                cuda_arch="120",
            )
            result = self._generate(root, system_info, check=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("hardware detection reported 120", result.stderr)

    def test_compose_passes_planner_and_deliberative_profile_values(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        agent = compose.split("  chromie-agent:", 1)[1].split("\nnetworks:", 1)[0]
        for fragment in (
            "CHROMIE_ACTIVE_PROFILE: ${CHROMIE_ACTIVE_PROFILE:?",
            "CHROMIE_RUNTIME_ENV_FINGERPRINT: ${CHROMIE_RUNTIME_ENV_FINGERPRINT:?",
            "CHROMIE_COGNITIVE_BUDGET_PROFILE: ${CHROMIE_COGNITIVE_BUDGET_PROFILE:-interactive}",
            "AGENT_PLANNER_MODEL: ${AGENT_PLANNER_MODEL:-qwen3:4b}",
            "AGENT_DELIBERATIVE_MODEL: ${AGENT_DELIBERATIVE_MODEL:-gemma4:e2b}",
            "AGENT_DELIBERATIVE_TIMEOUT_MS: ${AGENT_DELIBERATIVE_TIMEOUT_MS:-120000}",
            "AGENT_DELIBERATIVE_NUM_CTX: ${AGENT_DELIBERATIVE_NUM_CTX:-8192}",
        ):
            self.assertIn(fragment, agent)
        tts = yaml.safe_load(compose)["services"]["chromie-tts"]
        self.assertTrue(
            tts["build"]["args"]["CHROMIE_BUILD_PROFILE"].startswith("${CHROMIE_ACTIVE_PROFILE:?")
        )
        self.assertTrue(tts["environment"]["TTS_CUDA_ARCH"].startswith("${TTS_CUDA_ARCH:?"))
        dockerfile = (ROOT / "tts" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn('org.chromie.tts-cuda-arch="${TTS_CUDA_ARCH}"', dockerfile)
        self.assertIn('org.chromie.hardware-profile="${CHROMIE_BUILD_PROFILE}"', dockerfile)

    def test_system_info_collector_records_host_timezone(self) -> None:
        source = (ROOT / "scripts" / "collect_system_info.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn("timedatectl show --property=Timezone --value", source)
        self.assertIn("emit CHROMIE_HOST_TIMEZONE", source)
        self.assertIn('host_timezone="UTC"', source)

    def test_compose_aligns_every_service_to_detected_host_timezone(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        services = (
            "chromie-asr",
            "chromie-tts",
            "chromie-tts-oute",
            "chromie-tts-qwen3",
            "chromie-llm",
            "chromie-agent",
        )
        for index, service in enumerate(services):
            start = compose.index(f"  {service}:")
            next_positions = [
                compose.find(f"  {candidate}:", start + 1)
                for candidate in services[index + 1 :]
            ]
            next_positions = [position for position in next_positions if position >= 0]
            end = min(next_positions) if next_positions else compose.index("\nnetworks:", start)
            block = compose[start:end]
            with self.subTest(service=service):
                self.assertIn(
                    "TZ: ${CHROMIE_HOST_TIMEZONE:?CHROMIE_HOST_TIMEZONE must be detected}",
                    block,
                )
                self.assertIn("- /etc/localtime:/etc/localtime:ro", block)

    def test_supported_build_and_start_paths_regenerate_and_verify_profile(self) -> None:
        sources = {
            name: (ROOT / "scripts" / name).read_text(encoding="utf-8")
            for name in (
                "compose.sh",
                "start_services.sh",
                "start_chromie.sh",
                "start_orchestrator.sh",
                "deploy_chromie.sh",
                "warm_ollama.sh",
            )
        }
        for name, source in sources.items():
            with self.subTest(script=name):
                self.assertIn("build_runtime_env.sh", source)
        self.assertIn("verify_runtime_profile.sh", sources["start_services.sh"])
        self.assertIn('docker compose "${COMPOSE_ARGS[@]}" config --quiet', sources["start_services.sh"])
        self.assertNotIn("--hardware-profile", (ROOT / "scripts" / "start_voice_mujoco.sh").read_text())

    def test_startup_warms_complete_active_model_inventory(self) -> None:
        orchestrator = (ROOT / "scripts" / "start_orchestrator.sh").read_text()
        warm = (ROOT / "scripts" / "warm_ollama.sh").read_text()
        self.assertIn("list_runtime_ollama_models.sh", orchestrator)
        self.assertIn("list_runtime_ollama_models.sh", warm)
        self.assertNotIn('WARM_MODELS=("${AGENT_MODEL:-gemma4:e2b}")', orchestrator)

    def test_active_model_inventory_deduplicates_shared_fast_models(self) -> None:
        env = {
            **os.environ,
            "CHROMIE_ACTIVE_PROFILE": "test",
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_ENABLED": "0",
            "AGENT_USER_MEANING_INTERPRETER_MODEL": "shared-fast",
            "AGENT_USE_LLM": "1",
            "AGENT_MODEL": "shared-fast",
            "AGENT_GOAL_ASSOCIATION_ENABLED": "1",
            "AGENT_GOAL_ASSOCIATION_MODEL": "shared-fast",
            "AGENT_PLANNER_ENABLED": "1",
            "AGENT_PLANNER_MODEL": "shared-fast",
            "AGENT_DELIBERATIVE_ENABLED": "0",
        }

        result = subprocess.run(
            [str(ROOT / "scripts" / "list_runtime_ollama_models.sh")],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.stdout.splitlines(), ["shared-fast"])


if __name__ == "__main__":
    unittest.main()
