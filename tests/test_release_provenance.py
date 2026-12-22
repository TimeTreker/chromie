import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.release_provenance import (
    collect_provenance,
    declared_images,
    effective_ollama_models,
    exact_requirement_errors,
    mutable_image_errors,
    model_lock_errors,
    ollama_models,
    parse_env,
    source_environment,
)


class ReleaseProvenanceTests(unittest.TestCase):
    def test_repository_dependency_inputs_are_exactly_pinned(self) -> None:
        self.assertEqual(exact_requirement_errors(ROOT), [])

    def test_repository_model_lock_matches_profiles(self) -> None:
        self.assertEqual(model_lock_errors(ROOT), [])

    def test_hardware_sglang_role_requires_its_own_model_lock(self) -> None:
        def changed_profile(path):
            values = parse_env(path)
            if path.name == "rtx4090_laptop.env":
                values["AGENT_PLANNER_MODEL"] = "unlocked-model"
            return values

        with mock.patch("scripts.release_provenance.parse_env", side_effect=changed_profile):
            errors = model_lock_errors(ROOT)
        self.assertTrue(any("unlocked-model" in error for error in errors), errors)

    def test_sglang_candidate_served_model_is_source_revision_locked(self) -> None:
        env = {
            "AGENT_LLM_PROVIDER": "sglang",
            "AGENT_MODEL": "chromie-qwen35-4b",
            "AGENT_USER_MEANING_INTERPRETER_MODEL": "chromie-qwen35-4b",
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_MODEL": "chromie-qwen35-4b",
            "AGENT_GOAL_ASSOCIATION_MODEL": "chromie-qwen35-4b",
            "AGENT_PLANNER_MODEL": "chromie-qwen35-4b",
            "AGENT_DELIBERATIVE_MODEL": "chromie-qwen35-4b",
            "AGENT_SKILL_SELECTION_MODEL": "chromie-qwen35-4b",
            **{
                key: value
                for key, value in source_environment(ROOT).items()
                if key.startswith("TTS_")
                or key.startswith("COSYVOICE3_")
                or key.startswith("QWEN3_TTS_")
            },
        }
        self.assertEqual(model_lock_errors(ROOT, env), [])
        lock = json.loads((ROOT / "release" / "model-lock.json").read_text(encoding="utf-8"))
        self.assertNotIn("chromie-qwen35-9b-sglang", lock["sglang"]["candidate_served_models"])
        self.assertEqual(lock["sglang"]["promotion_status"], "runtime_selected_release_unqualified")
        laptop = lock["sglang"]["candidate_served_models"]["chromie-qwen35-4b"]
        self.assertEqual(laptop["source_model_id"], "cyankiwi/Qwen3.5-4B-AWQ-4bit")
        self.assertEqual(laptop["revision"], "ef85d23bebaba87b3c4672ba11c449c79dbdb23e")
        self.assertEqual(laptop["quantization"], "compressed_tensors_w4a16_awq")
        gemma = lock["sglang"]["candidate_served_models"]["chromie-gemma4-12b"]
        self.assertEqual(gemma["source_model_id"], "google/gemma-4-12B-it")
        self.assertEqual(gemma["revision"], "707f0a3b8a3c7ad586ed01e27eafbad8a27dd0f7")
        self.assertEqual(gemma["quantization"], "fp8_online")

    def test_declared_images_cover_default_tts_base_and_sglang_runtime(self) -> None:
        env = {**parse_env(ROOT / ".env.common"), **parse_env(ROOT / "env/profiles/default.env")}
        images = declared_images(ROOT, env)
        self.assertIn(env["TTS_CANDIDATE_CUDA_IMAGE"], images)
        self.assertIn(env["ASR_CUDA_IMAGE"], images)
        self.assertNotIn(f"chromie-sglang:{env['CHROMIE_IMAGE_TAG']}", images)
        sglang = declared_images(ROOT, {**env, "AGENT_LLM_PROVIDER": "sglang"})
        self.assertIn(f"chromie-sglang:{env['CHROMIE_IMAGE_TAG']}", sglang)
        self.assertNotIn(env["OLLAMA_IMAGE"], sglang)

    def test_basalt_lock_checks_the_served_binding(self) -> None:
        env = {**source_environment(ROOT), **parse_env(ROOT / "env/profiles/rtx5090.env")}
        self.assertEqual(model_lock_errors(ROOT, env), [])
        config = json.loads(env["AGENT_INFERENCE_CONFIG"])
        config["models"]["*"]["model"] = "unlocked-model"
        errors = model_lock_errors(ROOT, {**env, "AGENT_INFERENCE_CONFIG": json.dumps(config)})
        self.assertTrue(any("unlocked-model" in error for error in errors), errors)

    def test_effective_ollama_models_follow_compact_cognition(self) -> None:
        env = {
            "AGENT_MODEL": "gemma4:e2b",
            "OLLAMA_MODEL": "gemma4:e2b",
            "AGENT_USER_MEANING_INTERPRETER_MODEL": "qwen3.5:4b",
            "AGENT_PLANNER_MODEL": "qwen3:4b",
            "AGENT_SKILL_SELECTION_MODEL": "qwen3:4b",
            "TTS_COSYVOICE_OLLAMA_MODEL": "compact:model",
        }
        self.assertEqual(effective_ollama_models(env), ["compact:model", "qwen3:4b"])
        uncompact = effective_ollama_models({**env, "TTS_COSYVOICE_COMPACT_COGNITION": "0"})
        self.assertEqual(uncompact, ["gemma4:e2b", "qwen3.5:4b", "qwen3:4b"])
        self.assertEqual(
            effective_ollama_models({**env, "CHROMIE_TTS_BACKEND": "oute"}), uncompact
        )

    def test_ollama_role_models_must_be_locked(self) -> None:
        def changed_profile(path):
            values = parse_env(path)
            if path.name == "default.env":
                values["AGENT_GOAL_ASSOCIATION_MODEL"] = "unlocked:role"
            return values

        with mock.patch("scripts.release_provenance.parse_env", side_effect=changed_profile):
            errors = model_lock_errors(ROOT)
        self.assertTrue(any("role_models" in error and "unlocked:role" in error for error in errors), errors)

        common = parse_env(ROOT / ".env.common")
        for provider, profile in (("ollama", "default.env"), ("sglang", "rtx4090_laptop.env"), ("basalt", "rtx5090.env")):
            for compact in ("0", "1"):
                with self.subTest(provider=provider, compact=compact):
                    env = {
                        **common, **parse_env(ROOT / "env/profiles" / profile),
                        "AGENT_LLM_PROVIDER": provider,
                        "CHROMIE_TTS_BACKEND": "cosyvoice3",
                        "TTS_COSYVOICE_COMPACT_COGNITION": compact,
                        "TTS_COSYVOICE_OLLAMA_MODEL": "unlocked:compact",
                    }
                    errors = model_lock_errors(ROOT, env)
                    self.assertEqual(
                        any("unlocked:compact" in error for error in errors),
                        provider == "ollama" and compact == "1", errors,
                    )

    def test_maintained_asr_profiles_are_multilingual(self) -> None:
        for profile in sorted((ROOT / "env" / "profiles").glob("*.env")):
            with self.subTest(profile=profile.name):
                values = {}
                for line in profile.read_text(encoding="utf-8").splitlines():
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    values[key] = value
                model = values.get("ASR_MODEL", "")
                self.assertFalse(
                    model.endswith(".en"),
                    f"{profile.relative_to(ROOT)} uses English-only ASR model {model!r}",
                )
                self.assertTrue(values.get("ASR_MODEL_REVISION"))
                self.assertIn("sense-voice", model)

    def test_mutable_image_tags_are_rejected(self) -> None:
        self.assertEqual(mutable_image_errors(["python:3.12.10-slim"]), [])
        self.assertTrue(mutable_image_errors(["python:latest", "local/image"]))

    def test_preview_provenance_reports_runtime_and_mutable_image_blockers(self) -> None:
        with mock.patch("scripts.release_provenance.shutil.which", return_value=None), mock.patch(
            "scripts.release_provenance.ollama_models", side_effect=OSError("offline")
        ):
            result = collect_provenance(ROOT, require_runtime=False)
        self.assertFalse(result["complete"])
        self.assertTrue(result["source_errors"])
        self.assertTrue(
            all("mutable tag" in item for item in result["source_errors"]),
            result["source_errors"],
        )
        self.assertTrue(result["runtime_errors"])
        self.assertIn("model_lock", result)

    def test_ollama_digest_capture_requires_each_configured_model(self) -> None:
        payload = {
            "models": [
                {"name": "qwen3:4b", "digest": "sha256:abc", "size": 12}
            ]
        }
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with mock.patch("scripts.release_provenance.urllib.request.urlopen", return_value=response), mock.patch(
            "scripts.release_provenance.json.load", return_value=payload
        ):
            result = ollama_models("http://localhost:11434", ["qwen3:4b"])
            self.assertEqual(result[0]["digest"], "sha256:abc")
            with self.assertRaisesRegex(RuntimeError, "not installed"):
                ollama_models("http://localhost:11434", ["missing:tag"])


if __name__ == "__main__":
    unittest.main()
