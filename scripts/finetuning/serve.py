"""Explicit isolated candidate launch with the frozen Gemma SGLang evaluation policy."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .common import Rejected, digest, file_digest, loads
from .model import LOCK_PATH


def command(*, merged: Path, image: str, port: int = 30001) -> list[str]:
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image) or not 1024 <= port <= 65535 or port == 30000:
        raise Rejected("pinned_local_image_and_separate_port_required")
    artifact = loads((merged / "chromie-adaptation.json").read_text())
    if artifact["base"]["lock_sha256"] != digest(loads(LOCK_PATH.read_text())):
        raise Rejected("merged_base_identity_mismatch")
    for name, sha in artifact["files"].items():
        if Path(name).name != name or file_digest(merged / name) != sha:
            raise Rejected("merged_file_identity_mismatch")
    # The deployed 5090 profile uses Basalt. Keep the original SGLang
    # comparison policy local to this offline tool, independent of startup.
    arguments = [
        "--model-path", "/model", "--served-model-name", "chromie-gemma4-12b-ft-candidate",
        "--host", "127.0.0.1", "--port", str(port),
        "--quantization", "fp8", "--dtype", "bfloat16",
        "--context-length", "65536", "--max-total-tokens", "65536",
        "--max-running-requests", "3", "--swa-full-tokens-ratio", "0.125",
        "--mem-fraction-static", "0.80", "--chunked-prefill-size", "2048",
        "--schedule-policy", "fcfs", "--enable-priority-scheduling",
        "--default-priority-value", "0", "--abort-on-priority-when-disabled",
        "--priority-scheduling-preemption-threshold", "10",
        "--reasoning-parser", "gemma4", "--tool-call-parser", "gemma4",
        "--enable-metrics", "--enable-request-time-stats-logging",
    ]
    return ["docker", "run", "--rm", "--name", "chromie-lora-candidate", "--gpus", "all", "--ipc", "host",
            "--network", "host", "-e", "HF_HUB_OFFLINE=1", "-e", "TRANSFORMERS_OFFLINE=1",
            "-e", "HF_HUB_DISABLE_TELEMETRY=1", "-v", str(merged.resolve()) + ":/model:ro",
            "--entrypoint", "python3", image, "-m", "sglang.launch_server", *arguments]


def launch(argv: list[str]) -> int:
    # Check a locally present image, never pull a mutable remote tag.
    image = argv[argv.index("python3") + 1]
    actual = subprocess.check_output(["docker", "image", "inspect", image, "--format", "{{.Id}}"], text=True).strip()
    if actual != image:
        raise Rejected("local_serving_image_identity_mismatch")
    return subprocess.call(argv)
