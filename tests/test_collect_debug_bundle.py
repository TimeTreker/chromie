from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import textwrap
import unittest
from unittest.mock import Mock

from shared.chromie_runtime.llm_diagnostics import log_llm_call_evidence


REPO_ROOT = Path(__file__).resolve().parents[1]
COLLECTOR = REPO_ROOT / "scripts" / "collect_debug_bundle.sh"


class CollectDebugBundleTest(unittest.TestCase):
    def test_collects_paired_launcher_and_soridormi_container_logs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "chromie"
            home = Path(temp_dir) / "home"
            bin_dir = Path(temp_dir) / "bin"
            scripts_dir = root / "scripts"
            voice_logs = root / ".chromie" / "voice-mujoco" / "logs"
            workflow_reports = (
                root
                / ".chromie"
                / "evidence"
                / "cognitive-runtime"
                / "session-workflows"
            )
            text_mujoco_run = (
                root
                / ".chromie"
                / "acceptance"
                / "text-mujoco"
                / "20260917T040443Z"
            )
            scripts_dir.mkdir(parents=True)
            voice_logs.mkdir(parents=True)
            workflow_reports.mkdir(parents=True)
            text_mujoco_run.mkdir(parents=True)
            home.mkdir()
            bin_dir.mkdir()

            collector = scripts_dir / COLLECTOR.name
            shutil.copy2(COLLECTOR, collector)
            collector.chmod(0o755)
            (voice_logs / "soridormi.log").write_text(
                "paired Soridormi launcher marker\n", encoding="utf-8"
            )
            (voice_logs / "chromie.log").write_text(
                "paired Chromie launcher marker\n", encoding="utf-8"
            )
            (root / ".chromie" / "voice-mujoco" / "run.env").write_text(
                "SORIDORMI_REPO=/tmp/soridormi\nSORIDORMI_TOKEN=secret\n",
                encoding="utf-8",
            )
            (workflow_reports / "20260810-session1.json").write_text(
                '{"schema_version":1,"sid":"session1"}\n',
                encoding="utf-8",
            )
            (workflow_reports / "20260810-session1.md").write_text(
                "# Session workflow\n",
                encoding="utf-8",
            )
            (text_mujoco_run / "summary.json").write_text(
                '{"ok":true,"sid":"live-turn"}\n', encoding="utf-8"
            )
            (text_mujoco_run / "cognitive_runtime_events.jsonl").write_text(
                json.dumps({
                    "event": "cognitive_execution_outcome",
                    "sid": "live-turn",
                    "provider_realizations": [{
                        "capability_id": "soridormi.turn_in_place",
                        "semantic_args": {"direction": "left"},
                        "provider_args": {"yaw_radps": 0.12},
                        "semantic_facade_applied": True,
                    }],
                }) + "\n",
                encoding="utf-8",
            )
            (text_mujoco_run / "recordings").mkdir()
            (text_mujoco_run / "recordings" / "private.wav").write_bytes(b"not copied")

            logger = Mock()
            request = {
                "model": "chromie-gemma4-12b",
                "system": "complete system prompt",
                "prompt": "complete user prompt",
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": "plan", "schema": {"type": "object", "properties": {
                        "role": {"const": "capability"},
                        "capability_id": {"const": "soridormi.blink_eyes"},
                        "args": {"type": "object", "properties": {
                            "intensity": {"type": "number"},
                            "count": {"type": "integer"},
                        }},
                    }},
                }},
            }
            log_llm_call_evidence(
                logger, call_id="llmcall_test_bundle", purpose="fast_planner",
                stage="fast_planner.primary", transport="sglang.chat_stream",
                status="accepted", request=request,
                response={"choices": [{"message": {"content": '{"decision":"continue"}'}}]},
                correlations={"turn_id": "daily-case"},
            )
            (bin_dir / "llm.log").write_text(
                "chromie-agent | llm_call_evidence " + logger.info.call_args.args[2] + "\n",
                encoding="utf-8",
            )

            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                textwrap.dedent(
                    """\
                    #!/usr/bin/env bash
                    set -euo pipefail

                    command_name="${1:-}"
                    shift || true
                    case "$command_name" in
                      compose)
                        if [[ "$*" == "logs chromie-agent --tail=5000" ]]; then
                          cat "$(dirname "$0")/llm.log"
                        else
                          printf 'fake compose output: %s\\n' "$*"
                        fi
                        ;;
                      ps)
                        if [[ " $* " == *" --filter name=soridormi "* ]]; then
                          printf '%s\\n' soridormi-runtime-mcp soridormi-simulator
                        else
                          printf 'container-id\\tchromie-agent\\tchromie-agent:test\\tUp\\tcom.docker.compose.project=chromie\\n'
                          printf 'soridormi-id\\tsoridormi-runtime-mcp\\tsoridormi:test\\tExited (1)\\tcom.docker.compose.project=soridormi\\n'
                        fi
                        ;;
                      inspect)
                        if [[ "${1:-}" == "--format" ]]; then
                          shift 2
                          container="${1:?container required}"
                          printf 'Name=/%s\\nStatus=exited\\nExitCode=1\\n' "$container"
                        else
                          exit 0
                        fi
                        ;;
                      logs)
                        container="${*: -1}"
                        printf 'fresh docker log marker for %s\\n' "$container"
                        ;;
                      port)
                        printf '8000/tcp -> 127.0.0.1:8000\\n'
                        ;;
                      *)
                        printf 'unsupported fake docker command: %s %s\\n' "$command_name" "$*" >&2
                        exit 2
                        ;;
                    esac
                    """
                ),
                encoding="utf-8",
            )
            fake_docker.chmod(0o755)

            fake_curl = bin_dir / "curl"
            fake_curl.write_text(textwrap.dedent("""\
                #!/usr/bin/env python3
                import sys
                args = sys.argv[1:]
                if "--max-time" not in args or not 0 < float(args[args.index("--max-time") + 1]) <= 10:
                    sys.exit("missing bounded HTTP deadline")
                if args[-1].endswith("/health"):
                    print("agent health read timed out", file=sys.stderr)
                    sys.exit(28)
                print('{"openapi":"3.1.0"}')
                """), encoding="utf-8")
            fake_curl.chmod(0o755)

            env = os.environ.copy()
            env["HOME"] = str(home)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            subprocess.run(
                ["bash", str(collector)],
                cwd=root,
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )

            archives = list((home / "Downloads").glob("chromie_debug_bundle_*.tar.gz"))
            self.assertEqual(len(archives), 1)
            with tarfile.open(archives[0], "r:gz") as archive:
                members = {member.name for member in archive.getmembers()}
                bundle_root = next(iter(members)).split("/", 1)[0]

                expected = {
                    f"{bundle_root}/soridormi-launcher.log",
                    f"{bundle_root}/chromie-launcher.log",
                    f"{bundle_root}/soridormi-runtime-mcp.docker.log",
                    f"{bundle_root}/soridormi-runtime-mcp.docker.inspect.txt",
                    f"{bundle_root}/soridormi-simulator.docker.log",
                    f"{bundle_root}/soridormi_docker_containers.txt",
                    f"{bundle_root}/voice_mujoco_run.env.redacted.txt",
                    f"{bundle_root}/llm_calls.jsonl",
                    f"{bundle_root}/session-workflows/20260810-session1.json",
                    f"{bundle_root}/session-workflows/20260810-session1.md",
                    f"{bundle_root}/text-mujoco-evidence/20260917T040443Z/summary.json",
                    f"{bundle_root}/text-mujoco-evidence/20260917T040443Z/cognitive_runtime_events.jsonl",
                }
                self.assertTrue(expected.issubset(members))
                self.assertIn(b"health read timed out", archive.extractfile(
                    f"{bundle_root}/agent_health.stderr").read())
                self.assertEqual(json.load(archive.extractfile(
                    f"{bundle_root}/openapi.json")), {"openapi": "3.1.0"})
                self.assertNotIn(
                    f"{bundle_root}/text-mujoco-evidence/20260917T040443Z/recordings/private.wav",
                    members,
                )

                launcher = archive.extractfile(
                    f"{bundle_root}/soridormi-launcher.log"
                )
                self.assertIsNotNone(launcher)
                self.assertIn(
                    "paired Soridormi launcher marker",
                    launcher.read().decode("utf-8"),
                )

                docker_log = archive.extractfile(
                    f"{bundle_root}/soridormi-runtime-mcp.docker.log"
                )
                self.assertIsNotNone(docker_log)
                self.assertIn(
                    "fresh docker log marker for soridormi-runtime-mcp",
                    docker_log.read().decode("utf-8"),
                )

                redacted = archive.extractfile(
                    f"{bundle_root}/voice_mujoco_run.env.redacted.txt"
                )
                self.assertIsNotNone(redacted)
                redacted_text = redacted.read().decode("utf-8")
                self.assertIn("SORIDORMI_TOKEN=<redacted>", redacted_text)
                self.assertNotIn("SORIDORMI_TOKEN=secret", redacted_text)

                llm_calls = archive.extractfile(f"{bundle_root}/llm_calls.jsonl")
                self.assertIsNotNone(llm_calls)
                llm_record = json.loads(llm_calls.read().decode("utf-8").strip())
                self.assertEqual(llm_record["call_id"], "llmcall_test_bundle")
                self.assertEqual(
                    llm_record["request"]["system"], "complete system prompt"
                )
                # Equality of dict values alone hides decoder property reordering.
                self.assertEqual(
                    json.dumps(llm_record["request"]), json.dumps(request)
                )
                self.assertEqual(
                    llm_record["response"]["raw_model_output"],
                    '{"decision":"continue"}',
                )
                self.assertIn("chromie-agent.log", llm_record["_bundle_sources"])

                runtime_evidence = archive.extractfile(
                    f"{bundle_root}/text-mujoco-evidence/20260917T040443Z/cognitive_runtime_events.jsonl"
                )
                self.assertIsNotNone(runtime_evidence)
                runtime_record = json.loads(
                    runtime_evidence.read().decode("utf-8").strip()
                )
                self.assertEqual(runtime_record["sid"], "live-turn")
                self.assertEqual(
                    runtime_record["provider_realizations"][0]["provider_args"],
                    {"yaw_radps": 0.12},
                )


if __name__ == "__main__":
    unittest.main()
