#!/usr/bin/env python3
"""Text-to-MuJoCo interaction check without microphone or ASR.

This runner feeds user text into the deployed Cognitive Core and, by default, the
maintained goal-driven cognitive runtime. It executes the resulting structured
response through the host Trusted Capability Runtime and optionally plays Chromie
speech through the configured speaker. Retired Agent ``/interaction``
compatibility is not part of this runner. This is a simulator/live-integration
check, not supervised microphone evidence.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from orchestrator.runtime.evidence_identity import (
    load_runtime_evidence_identity,
)
from orchestrator.runtime.playback_transport import (
    transport_for as playback_transport_for,
)
from orchestrator.runtime.observability_recording import (
    record_cognitive_runtime_evidence,
)
from orchestrator.runtime.shutdown_lifecycle import shutdown_voice_assistant
from orchestrator.runtime.soridormi_scene_perception import refresh_soridormi_ambient_scene_once
from scripts.evidence_io import write_json as _write_json  # noqa: E402
from scripts.outcome_observations import observed_capability_args
from shared.chromie_contracts.social_cognition import SOCIAL_SKILL_CONTEXT_KEY
DEFAULT_EVIDENCE_ROOT = ROOT / ".chromie" / "acceptance" / "text-mujoco"
DEFAULT_TEXT = (
    "walk ahead at 0.2 speed for 10 seconds and then nod your head twice, "
    "then turn left"
)
INTERNAL_SPEECH_PATTERNS = [
    r"\bTask Split\b",
    r"\bKey Risk\b",
    r"\bNext Step\b",
    r"\bExecute\s+soridormi\.",
    r"\bsoridormi\.[A-Za-z0-9_.-]+",
    r"\bchromie\.[A-Za-z0-9_.-]+",
 ]


@contextmanager
def _exclusive_host_lock():
    """Refuse to run a second Host beside the microphone Orchestrator.

    The text checker owns a complete in-process ``VoiceAssistant``.  Sharing
    Agent/TTS/Soridormi services is intended; sharing the Host is not.  In
    particular, an already-running microphone Host can hear this checker's TTS
    and turn Chromie's own acknowledgement into a new user turn.
    """

    lock_path = Path(os.getenv("ORCH_LOCK_FILE", "/tmp/chromie-orchestrator.lock"))
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                "Another Chromie Host is running. Stop the microphone/text Host first; "
                "keep services running with start_chromie.sh --keep-services --no-orchestrator, "
                "then rerun this text-to-MuJoCo check."
            ) from exc
        yield
    finally:
        os.close(descriptor)


def acceptance_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _parse_scalar(value: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def parse_expected_arg(raw: str) -> tuple[int, str, Any]:
    """Parse ``INDEX:KEY=VALUE`` expectation syntax."""

    try:
        index_text, assignment = raw.split(":", 1)
        key, value = assignment.split("=", 1)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "expected args must use INDEX:KEY=VALUE syntax"
        ) from exc
    key = key.strip()
    if not key:
        raise argparse.ArgumentTypeError("expected arg key must not be empty")
    try:
        index = int(index_text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected arg index must be an integer") from exc
    if index < 0:
        raise argparse.ArgumentTypeError("expected arg index must be non-negative")
    return index, key, _parse_scalar(value.strip())


def _numbers_close(left: Any, right: Any, *, tolerance: float) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= tolerance
    return left == right


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _retained_capability_contracts(assistant: Any, response: Any) -> dict[str, Any]:
    """The exact contract of each emitted Capability, so acceptance reads its declared defaults.

    The reflex path (deterministic silence plus a residual request) retains it too (live
    2026-10-24: "别说话，点两下头。" nodded with the default count 2, read as no count).
    """
    contracts = {}
    for capability in getattr(response, "capabilities", []):
        definition = assistant.interaction_runtime.capability_definition(capability.capability_id)
        contracts[capability.request_id] = {
            "capability_id": definition.capability_id,
            "capability_version": definition.version,
            "input_schema": copy.deepcopy(definition.input_schema),
        }
    return contracts


def validate_contract(
    *,
    interpretation: Any,
    response: Any,
    expected_capabilities: list[str],
    expect_no_capabilities: bool,
    expected_args: list[tuple[int, str, Any]],
    arg_tolerance: float,
    capability_contracts: dict[str, Any] | None = None,
) -> list[str]:
    del interpretation
    errors: list[str] = []
    capabilities = [
        item
        for item in getattr(response, "capabilities", [])
        if str(item.capability_id) != "chromie.speak"
    ]
    capability_ids = [item.capability_id for item in capabilities]

    if expected_capabilities:
        if capability_ids != expected_capabilities:
            errors.append(
                "interaction capabilities mismatch: "
                f"expected {expected_capabilities!r}, got {capability_ids!r}"
            )

    if expect_no_capabilities:
        if capability_ids:
            errors.append(f"interaction emitted executable capabilities, expected none: {capability_ids!r}")

    for index, key, expected in expected_args:
        if index >= len(capabilities):
            errors.append(
                f"expected arg {index}:{key}={expected!r}, "
                f"but only {len(capabilities)} Soridormi skill(s) were emitted"
            )
            continue
        actual = observed_capability_args(
            capabilities[index].model_dump(mode="json"), capability_contracts or {},
        ).get(key)
        if not _numbers_close(actual, expected, tolerance=arg_tolerance):
            errors.append(
                f"arg mismatch for skill[{index}] {capabilities[index].capability_id} "
                f"{key}: expected {expected!r}, got {actual!r}"
            )
    return errors


def validate_speech_contract(
    response: Any,
    reject_patterns: list[str],
) -> list[str]:
    errors: list[str] = []
    if not reject_patterns:
        return errors
    compiled = [
        (pattern, re.compile(pattern, flags=re.IGNORECASE))
        for pattern in reject_patterns
    ]
    for index, item in enumerate(getattr(response, "speech", [])):
        text = str(getattr(item, "text", "") or "")
        for pattern, regex in compiled:
            if regex.search(text):
                preview = text.replace("\n", " ")[:220]
                errors.append(
                    f"speech[{index}] matched forbidden pattern {pattern!r}: "
                    f"{preview!r}"
                )
    return errors


def diagnostic_confirmation_granted(override: bool | None, response_metadata: dict[str, Any]) -> bool:
    """Apply the supervised harness grant only within the person's original scope."""
    if override is not None:
        return override
    plan = response_metadata.get("canonical_plan", {})
    metadata = plan.get("metadata", {}) if isinstance(plan, dict) else None
    if not isinstance(metadata, dict):
        return False
    return metadata.get("plan_relation") == "exact" and not metadata.get("user_confirmation_required")


def safe_idle_errors(status: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if status.get("safe_idle") is not True:
        errors.append(f"safe_idle is not true: {status.get('safe_idle')!r}")
    if "active_task" not in status or status.get("active_task") is not None:
        errors.append(f"active_task is not idle: {status.get('active_task')!r}")
    if status.get("emergency_stop") is not False:
        errors.append(f"emergency_stop is not false: {status.get('emergency_stop')!r}")
    if status.get("fallen") is not False:
        errors.append(f"fallen is not false: {status.get('fallen')!r}")
    return errors


def should_require_tts_speech(*, require_speech: bool) -> bool:
    return bool(require_speech)


def is_optional_social_decoration_result(result: Any) -> bool:
    """Recognize the Runtime's exact optional Social Cognition trust tuple."""

    metadata = result.metadata if isinstance(result.metadata, dict) else {}
    return bool(
        metadata.get("execution_role") == "social_decoration"
        and metadata.get("source") == "social_cognition_auxiliary_activity"
        and metadata.get("auxiliary_plan_activity") is True
        and metadata.get("semantic_owner") == "social_cognition"
        and not metadata.get("source_goal_ids")
    )


def is_declared_non_completion_result(result: Any) -> bool:
    """Recognize a provider that ran, declared it did not complete and did not move.

    That is honest Evidence the person is told about, not an integrity failure (owner
    decision 2026-10-21); the scenario's own expectations judge the case. Callers still
    require a safe-idle final state.
    """

    if isinstance(result, dict):
        status, metadata = result.get("status"), result.get("metadata")
    else:
        status, metadata = getattr(result, "status", None), getattr(result, "metadata", None)
    output = metadata.get("provider_output") if isinstance(metadata, dict) else None
    return bool(
        status == "failed"
        and isinstance(output, dict)
        and output.get("completed") is False
        and output.get("no_motion") is True
    )


def _workflow_field(message: str, key: str) -> str:
    match = re.search(rf"(?:^|\s){re.escape(key)}=([^\s]+)", message)
    if not match:
        return ""
    return match.group(1).strip().strip("'\"")


def required_speech_delivery_errors(
    session_state: Any,
    *,
    allow_interrupted: bool = False,
) -> list[str]:
    """Validate completed, correlated delivery for one required-speech turn."""

    if not isinstance(session_state, dict):
        return ["required speech delivery has no retained session state"]

    def count(name: str) -> int:
        try:
            return int(session_state.get(name, 0))
        except (TypeError, ValueError):
            return 0

    scheduled = count("scheduled_tts")
    played = count("played_tts")
    failed = count("failed_tts")
    skipped = count("skipped_tts")
    interrupted = session_state.get("interrupted") is True
    errors: list[str] = []
    if scheduled < 1:
        errors.append("required speech delivery scheduled no TTS items")
    if failed > 0:
        errors.append(f"required speech delivery failed {failed} TTS item(s)")
    if skipped > 0 and not (allow_interrupted and interrupted):
        errors.append(f"required speech delivery skipped {skipped} TTS item(s)")
    if scheduled < 1 or (
        played != scheduled and not (allow_interrupted and interrupted)
    ):
        errors.append(
            "required speech delivery incomplete: "
            f"scheduled={scheduled} played={played}"
        )

    workflow_events = session_state.get("workflow_events") or []
    if isinstance(workflow_events, list):
        for item in workflow_events:
            if not isinstance(item, dict) or item.get("event") != "capability_result":
                continue
            message = str(item.get("message") or "")
            capability_id = (
                _workflow_field(message, "capability_id")
            )
            status = _workflow_field(message, "status").casefold()
            if capability_id == "chromie.speak" and status not in {
                "completed",
                "ok",
                "success",
            }:
                errors.append(
                    "required chromie.speak execution failed with status "
                    f"{status or 'unknown'!r}"
                )
    return errors


def build_debug_summary(
    *,
    interpretation: Any,
    response: Any,
    errors: list[str],
) -> dict[str, Any]:
    responsibilities = [
        item
        for item in _field(interpretation, "responsibilities", [])
        if isinstance(item, dict)
    ]
    capabilities = [
        str(item.capability_id)
        for item in getattr(response, "capabilities", [])
        if str(item.capability_id) != "chromie.speak"
    ]
    speech = [str(item.text) for item in getattr(response, "speech", [])]
    interpretation_summary = (
        f"responsibilities={len(responsibilities)} "
        f"confidence={float(_field(interpretation, 'confidence', 0.0)):.2f} "
        f"unresolved={len(_field(interpretation, 'unresolved', []) or [])}"
    )
    return {
        "interpretation": interpretation_summary,
        "responsibility_outcomes": [
            str(item.get("outcome") or "") for item in responsibilities
        ],
        "capabilities": capabilities,
        "speech_items": len(speech),
        "speech_preview": speech[0][:160] if speech else "",
        "errors": list(errors),
    }


def print_debug_summary(debug_summary: dict[str, Any]) -> None:
    print(
        f"[interaction-text-mujoco][debug] "
        f"{debug_summary.get('interpretation') or '?'}",
        file=sys.stderr,
    )
    if debug_summary.get("capabilities"):
        print(
            "[interaction-text-mujoco][debug] emitted_skills: "
            + ", ".join(debug_summary["capabilities"]),
            file=sys.stderr,
        )
    else:
        print("[interaction-text-mujoco][debug] emitted_skills: none", file=sys.stderr)
    if debug_summary.get("speech_items"):
        print(
            f"[interaction-text-mujoco][debug] speech_items: {debug_summary['speech_items']} "
            f"preview={debug_summary.get('speech_preview', '')!r}",
            file=sys.stderr,
        )
    if debug_summary.get("errors"):
        print(
            "[interaction-text-mujoco][debug] errors: "
            + " | ".join(debug_summary["errors"]),
            file=sys.stderr,
        )


def print_result_summary(summary: dict[str, Any]) -> None:
    """Print the operator result; full evidence remains in summary.json."""

    session = summary.get("session_state")
    session = session if isinstance(session, dict) else {}
    report = session.get("workflow_report")
    report = report if isinstance(report, dict) else {}
    outcome = report.get("outcome")
    outcome = outcome if isinstance(outcome, dict) else {}

    if session.get("done_logged"):
        terminal = "complete"
    elif session.get("interrupted"):
        terminal = "interrupted"
    else:
        terminal = "unfinished"

    provider_started = outcome.get("requested_work_provider_start_observed")
    provider = (
        "started"
        if provider_started is True
        else "not_started"
        if provider_started is False
        else "unknown"
    )
    played = int(session.get("played_tts") or 0)
    scheduled = int(session.get("scheduled_tts") or 0)
    total_ms = float((summary.get("timings_ms") or {}).get("total_ms") or 0.0)
    print(
        "[interaction-text-mujoco][result] "
        f"{'PASS' if summary.get('ok') else 'FAIL'} "
        f"sid={summary.get('sid') or '-'} "
        f"session={terminal} "
        f"requested_work_provider={provider} "
        f"tts={played}/{scheduled} "
        f"total={total_ms / 1000.0:.2f}s"
    )
    evidence_dir = str(summary.get("evidence_dir") or "").strip()
    if evidence_dir:
        print(
            "[interaction-text-mujoco][evidence] "
            f"{Path(evidence_dir) / 'summary.json'}"
        )


def _exception_text(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {str(exc) or exc.__class__.__name__}"


def _git_text(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _manifest_upstream_revision(path: Path) -> str | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    metadata = payload.get("metadata") if isinstance(payload, dict) else None
    if not isinstance(metadata, dict):
        return None
    revision = str(metadata.get("upstream_commit") or "").strip()
    return revision or None


def _endpoint_source_revision(status: dict[str, Any] | None) -> str | None:
    if not isinstance(status, dict):
        return None
    candidates: list[Any] = [
        status.get("source_revision"),
        status.get("provider_revision"),
        status.get("build_revision"),
        status.get("revision"),
    ]
    for key in ("metadata", "provider", "build"):
        nested = status.get(key)
        if isinstance(nested, dict):
            candidates.extend(
                [
                    nested.get("source_revision"),
                    nested.get("provider_revision"),
                    nested.get("build_revision"),
                    nested.get("revision"),
                    nested.get("git_revision"),
                ]
            )
    for value in candidates:
        normalized = str(value or "").strip()
        if normalized:
            return normalized
    return None


def collect_run_provenance(
    *,
    manifest: Path,
    cognitive_runtime: bool,
    cognitive_runtime_selected: bool | None = None,
    soridormi_repo: Path | None = None,
    endpoint_revision: str | None = None,
    runtime_identity_path: Path | None = None,
    semantic_runtime_path: str | None = None,
    root: Path = ROOT,
) -> dict[str, Any]:
    """Capture the source and semantic-runtime identity for retained evidence."""

    version_path = root / "VERSION"
    try:
        version = version_path.read_text(encoding="utf-8").strip() or None
    except OSError:
        version = None
    revision = _git_text(root, "rev-parse", "HEAD")
    status = _git_text(root, "status", "--short")
    manifest_path = manifest.expanduser().resolve()
    soridormi_repo_path = soridormi_repo.expanduser().resolve() if soridormi_repo else None
    soridormi_revision = (
        _git_text(soridormi_repo_path, "rev-parse", "HEAD")
        if soridormi_repo_path is not None
        else None
    )
    soridormi_status = (
        _git_text(soridormi_repo_path, "status", "--short")
        if soridormi_repo_path is not None
        else None
    )
    selected = cognitive_runtime if cognitive_runtime_selected is None else bool(
        cognitive_runtime_selected
    )
    runtime_identity = load_runtime_evidence_identity(runtime_identity_path)
    runtime_identity_ref = {
        "path": str(runtime_identity_path) if runtime_identity_path else None,
        "identity_sha256": (
            runtime_identity.get("identity_sha256")
            if isinstance(runtime_identity, dict)
            else None
        ),
        "complete": runtime_identity is not None,
    }
    source_binding = (
        "endpoint_reported_revision"
        if endpoint_revision
        else "declared_paired_checkout"
    )
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "chromie": {
            "revision": revision,
            "version": version,
            "dirty": None if status is None else bool(status),
        },
        "soridormi": {
            "manifest": str(manifest_path),
            "upstream_revision": _manifest_upstream_revision(manifest_path),
            "checkout": str(soridormi_repo_path) if soridormi_repo_path else None,
            "checkout_revision": soridormi_revision,
            "checkout_dirty": (
                None if soridormi_status is None else bool(soridormi_status)
            ),
            "source_binding": source_binding,
            "endpoint_revision": endpoint_revision,
        },
        "runtime_identity": runtime_identity_ref,
        "semantic_runtime": {
            "path": (
                semantic_runtime_path
                or (
                    "goal_driven_cognitive_runtime"
                    if selected
                    else (
                        "goal_driven_cognitive_runtime_disabled"
                    )
                )
            ),
            "configured_cognitive_runtime_mode": (
                "apply" if cognitive_runtime else "off"
            ),
            "cognitive_runtime_selected": selected,
        },
    }


def _apply_soridormi_skill_timeout(response: Any, timeout_s: float | None) -> Any:
    if timeout_s is None or timeout_s <= 0:
        return response
    timeout_ms = int(timeout_s * 1000)
    capabilities = [
        skill.model_copy(
            update={"timeout_ms": max(int(skill.timeout_ms or 0), timeout_ms)}
        )
        if str(skill.capability_id).startswith("soridormi.")
        else skill
        for skill in response.capabilities
    ]
    return response.model_copy(deep=True, update={"capabilities": capabilities})


def _planner_communication_already_scheduled(resolution: Any) -> bool:
    """Preserve output ordering after an apply-mode Planner speech commit.

    The production Host uses the same cognitive-resolution evidence to avoid
    resetting playback when the Planner has already handed a Communicative
    Activity to the Host. The live diagnostic must not discard that queued
    speech or leave its session accounting unterminated before dispatching the
    canonical response.
    """

    metadata = getattr(resolution, "metadata", None)
    return bool(
        isinstance(metadata, dict)
        and metadata.get("fast_vocal_activity_ids")
    )


def _configure_environment(args: argparse.Namespace, evidence_dir: Path) -> None:
    # Imported Orchestrator use intentionally does not load generated runtime
    # configuration by itself. This live qualification runner is an explicit
    # bootstrap, so load the owned profile before applying its diagnostic-only
    # I/O, conversation, and evidence overrides. Without this call the runner
    # silently falls back to short production defaults (for example the 3.5s
    # Goal Association wait) even when .env.runtime contains the reviewed
    # architecture-validation budgets.
    from orchestrator.orchestrator import load_runtime_environment  # noqa: PLC0415

    load_runtime_environment()
    os.environ["AGENT_URL"] = args.agent_url
    os.environ["ORCH_ENABLE_AGENT"] = "1"
    os.environ["ORCH_ENABLE_INTERACTION_RESPONSE"] = "1"
    os.environ["ORCH_ENABLE_SORIDORMI_CAPABILITIES"] = "1"
    os.environ["ORCH_AUDIO_INPUT_MODE"] = "stdin"
    os.environ["ORCH_AUDIO_OUTPUT_MODE"] = "device" if args.speaker else "discard"
    if not args.speaker:
        os.environ.setdefault("ORCH_DISCARD_PLAYBACK_REALTIME", "0")
    os.environ["ORCH_SORIDORMI_MANIFEST"] = str(args.manifest)
    os.environ["ORCH_EVENT_LOG_PATH"] = str(evidence_dir / "events.jsonl")
    os.environ["RECORDINGS_DIR"] = str(evidence_dir / "recordings")
    os.environ["ORCH_SESSION_TIMING_LOGS"] = "1"
    # Consent-bound profile Memory runs in every case with its own store beside that case's
    # evidence, so what one case keeps never reaches another (owner decision 2026-10-26).
    os.environ["ORCH_ENABLE_DURABLE_PROFILE_MEMORY"] = "1"
    os.environ["ORCH_DURABLE_PROFILE_MEMORY_PATH"] = str(evidence_dir / "profile_memory.json")
    conversation_id = str(getattr(args, "conversation_id", "") or "").strip()
    if conversation_id:
        os.environ["ORCH_CONVERSATION_ID"] = conversation_id
    os.environ["ORCH_COGNITIVE_RUNTIME_MODE"] = (
        "apply" if args.cognitive_runtime else "off"
    )
    runtime_identity = getattr(args, "runtime_identity", None)
    if runtime_identity:
        os.environ["ORCH_COGNITIVE_RUN_IDENTITY_PATH"] = str(runtime_identity)
    if args.cognitive_runtime:
        os.environ["ORCH_COGNITIVE_EVIDENCE_ENABLED"] = "1"
        os.environ["ORCH_COGNITIVE_EVIDENCE_PATH"] = str(
            evidence_dir / "cognitive_runtime_events.jsonl"
        )
    else:
        os.environ["ORCH_COGNITIVE_EVIDENCE_ENABLED"] = "0"
    if args.soridormi_mcp_url:
        os.environ["SORIDORMI_MCP_URL"] = args.soridormi_mcp_url


# Soridormi's GAZE_TURN_MAX_DURATION_S (20 s) plus margin: the longest body turn the running
# long-running social skill makes toward its person.
SOCIAL_SKILL_TURN_SETTLE_S = 30.0


async def _settled_soridormi_status(
    invoker: Any, social_skill: Any, *, reflex: bool = False,
) -> dict[str, Any]:
    """The post-turn status; Work left running still fails the safe-idle check.

    While the long-running social skill runs, its own body turn toward a person beyond the
    head's range is that skill's ongoing behaviour, not leftover Work: it may finish first
    (live 2026-10-29: attention started at the end of a celebrate turn and was still turning).
    """

    if social_skill is not None:
        await social_skill.settle()
    status = await _invoke_soridormi_status(invoker)
    if reflex:
        return status  # No grace period after a protective control.
    deadline = time.monotonic() + SOCIAL_SKILL_TURN_SETTLE_S
    while (isinstance(task := status.get("active_task"), dict)
           and task.get("skill_id") == "look_at_person" and task.get("purpose") == "turn_toward_gaze_target"
           and not status.get("emergency_stop") and not status.get("fallen")
           and social_skill is not None
           and social_skill.context().get(SOCIAL_SKILL_CONTEXT_KEY, {}).get("active") is True
           and time.monotonic() < deadline):
        await asyncio.sleep(1.0)
        status = await _invoke_soridormi_status(invoker)
    return status


async def _invoke_soridormi_status(invoker: Any) -> dict[str, Any]:
    outcome = await invoker.invoke("soridormi.robot.get_status", {})
    if outcome.status != "success":
        raise RuntimeError(
            outcome.error or f"Soridormi status returned {outcome.status}"
        )
    if not isinstance(outcome.output, dict):
        raise RuntimeError("Soridormi status output is not an object")
    return outcome.output


async def wait_for_session_done(
    assistant: Any,
    sid: str,
    *,
    timeout_s: float,
    allow_interrupted: bool = False,
) -> str:
    """Retain in-flight social work before judging the terminal session state."""

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = assistant.sessions.state.get(sid) or {}
        social_pending = bool(state.get("pending_social_tasks", 0))
        if not social_pending and state.get("social_task_failures"):
            raise RuntimeError(f"session {sid} social work failed: {state['social_task_failures']}")
        if state.get("done_logged") and not social_pending:
            return "done"
        if state.get("interrupted") and state.get("llm_done") and not social_pending:
            if allow_interrupted:
                return "interrupted"
            raise RuntimeError(f"session {sid} interrupted before completion")
        await asyncio.sleep(0.05)
    raise TimeoutError(f"session {sid} did not finish within {timeout_s:.1f}s")


async def settle_case_follow_up_work(assistant: Any, before: set[Any], *, timeout_s: float) -> float:
    """Wait for this case's detached result re-entries, including those they start.

    A conditional's held action runs only after its read re-enters; closing the case
    first let that action run into the next case (live 2026-10-13). Reflection and the
    ambient perception loop cause no effects and are not awaited.
    """

    started = time.monotonic()
    while True:
        pending = [
            task for task in getattr(assistant, "active_cognitive_runtime_tasks", {})
            if task not in before and not task.done()
            and task.get_name().startswith("capability-result-reentry:")
        ]
        if not pending:
            return (time.monotonic() - started) * 1000.0
        remaining = timeout_s - (time.monotonic() - started)
        if remaining <= 0:
            raise TimeoutError(f"{len(pending)} follow-up result re-entries did not settle within {timeout_s:.1f}s")
        await asyncio.wait(pending, timeout=remaining)


async def wait_for_provider_started(
    runtime: Any,
    *,
    interaction_id: str,
    skill_prefix: str,
    timeout_s: float,
) -> dict[str, Any]:
    """Wait until a matching provider request has actually started.

    Cancellation qualification must not issue the interrupt while work is only
    planned or queued. The Trusted Capability Runtime observation excludes request
    arguments and provider payloads; it is used only to establish the timing
    boundary for the retained stop command.
    """

    # VoiceAssistant exposes the trusted runtime through its coordinator. Keep
    # the qualification boundary read-only while accepting either the
    # coordinator or the underlying CapabilityRuntime in focused tests/tools.
    observer = getattr(runtime, "runtime", runtime)
    observe = getattr(observer, "execution_observation", None)
    if not callable(observe):
        raise RuntimeError("Trusted Capability Runtime execution observation is unavailable")
    deadline = time.monotonic() + timeout_s
    last_observation: dict[str, Any] = {}
    while time.monotonic() < deadline:
        observation = await observe()
        last_observation = observation.model_dump(mode="json")
        for request in observation.requests:
            if (
                request.interaction_id == interaction_id
                and request.capability_id.startswith(skill_prefix)
                and request.provider_started
                and not request.task_done
            ):
                return last_observation
        await asyncio.sleep(0.05)
    raise TimeoutError(
        "no matching provider request started within "
        f"{timeout_s:.1f}s for interaction={interaction_id!r} "
        f"skill_prefix={skill_prefix!r}; last_observation={last_observation!r}"
    )


def record_execution_bindings(
    assistant: Any,
    response: Any,
    *,
    sid: str,
    confirmed_request_ids: set[str] | None,
) -> None:
    """Mirror the Host commit boundary before an acceptance-only execution."""

    conversation_state = getattr(assistant, "conversation_state", None)
    record = getattr(conversation_state, "record_interaction_response", None)
    if not callable(record):
        raise RuntimeError("conversation state execution binding is unavailable")
    record(
        sid,
        response,
        confirmed_request_ids=confirmed_request_ids,
    )


async def dispatch_initial_reflex(
    *,
    assistant: Any,
    text: str,
    sid: str,
    turn_capture: Any,
    timeout_s: float,
) -> tuple[dict[str, Any], Any, dict[str, Any], list[str]]:
    """Exercise an admitted deterministic control through the production path.

    The text/MuJoCo runner captures the Gateway turn itself so it can retain
    evidence.  A matched reflex must still be dispatched by
    ``VoiceAssistant.handle_routed_text``: that is the owner of output
    invalidation, trusted cancellation, Goal reconciliation, and the guarantee
    that pure controls bypass cognition. Compound output stops retain their
    production semantic continuation and actual Runtime evidence.
    """

    from shared.chromie_contracts.interaction import (  # noqa: PLC0415
        InteractionResponse,
    )

    outcome = turn_capture.reflex_candidate
    if outcome.action == "continue":
        raise ValueError("dispatch_initial_reflex requires a matched reflex")

    residual = bool(
        outcome.action == "interrupt"
        and outcome.cancellation_scope == "output_only"
        and outcome.metadata.get("residual_semantic_input") is True
    )
    resolutions: list[Any] = []
    dispatches: list[tuple[Any, list[Any]]] = []
    originals: dict[str, Any] = {}
    missing = object()
    previous_attributes: dict[str, Any] = {}
    if residual:
        # Observe the real Host path without replacing semantic or execution
        # owners. The old reflex-only projection hid dropped residual work.
        for name in ("_run_cognitive_runtime_pipeline", "_dispatch_detached_interaction"):
            originals[name] = getattr(assistant, name)
            previous_attributes[name] = vars(assistant).get(name, missing)

        async def capture_resolution(*args: Any, **kwargs: Any) -> Any:
            result = await originals["_run_cognitive_runtime_pipeline"](*args, **kwargs)
            resolutions.append(result)
            return result

        async def capture_dispatch(response: Any, *args: Any, **kwargs: Any) -> Any:
            before = set(getattr(assistant, "active_cognitive_runtime_tasks", {}))
            receipt = await originals["_dispatch_detached_interaction"](response, *args, **kwargs)
            tasks = [
                task for task in getattr(assistant, "active_cognitive_runtime_tasks", {})
                if task not in before
            ]
            dispatches.append((response, tasks))
            return receipt

        assistant._run_cognitive_runtime_pipeline = capture_resolution
        assistant._dispatch_detached_interaction = capture_dispatch

    try:
        await assistant.handle_routed_text(text, sid, channel="text")
        await wait_for_session_done(
            assistant, sid, timeout_s=timeout_s, allow_interrupted=not residual,
        )
        if residual:
            # Keep strong references even after the normal done callback removes
            # each result task from the active registry.
            async def finish_dispatches() -> None:
                for _, tasks in dispatches:
                    if tasks:
                        await asyncio.gather(*tasks)

            await asyncio.wait_for(finish_dispatches(), timeout=timeout_s)
    finally:
        for name, previous in previous_attributes.items():
            if previous is missing:
                delattr(assistant, name)
            else:
                setattr(assistant, name, previous)

    recorded_turn: dict[str, Any] = {}
    for item in reversed(assistant.conversation_state.get_history()):
        metadata = item.get("metadata") if isinstance(item, dict) else None
        if (
            isinstance(metadata, dict)
            and isinstance(metadata.get("reflex_outcome"), dict)
            and (item.get("sid") in (None, sid))
        ):
            recorded_turn = item
            break

    recorded_metadata = (
        recorded_turn.get("metadata")
        if isinstance(recorded_turn.get("metadata"), dict)
        else {}
    )
    recorded_outcome = (
        recorded_metadata.get("reflex_outcome")
        if isinstance(recorded_metadata.get("reflex_outcome"), dict)
        else {}
    )
    errors: list[str] = []
    if not recorded_turn:
        errors.append("production reflex dispatch retained no reflex user turn")
    retained_envelope = recorded_metadata.get("user_turn_envelope")
    if not isinstance(retained_envelope, dict):
        retained_envelope = recorded_metadata.get("turn_envelope")
    if not isinstance(retained_envelope, dict):
        retained_envelope = {}
    retained_reflex = retained_envelope.get("reflex")
    if not isinstance(retained_reflex, dict):
        retained_reflex = recorded_outcome
    if retained_reflex.get("action") != outcome.action:
        errors.append(
            "production reflex action mismatch: "
            f"expected {outcome.action!r}, got {retained_reflex.get('action')!r}"
        )
    if recorded_outcome.get("cancellation_scope") != outcome.cancellation_scope:
        errors.append(
            "production reflex cancellation scope mismatch: "
            f"expected {outcome.cancellation_scope!r}, got "
            f"{recorded_outcome.get('cancellation_scope')!r}"
        )
    if outcome.action == "interrupt" and not isinstance(
        recorded_metadata.get("cancellation_dispatch_receipt"), dict
    ):
        errors.append("production interrupt retained no cancellation dispatch receipt")

    reflex_evidence = {
        "captured_outcome": outcome.model_dump(mode="json"),
        "recorded_turn": recorded_turn,
        "user_meaning_interpretation_bypassed": not residual,
    }
    reflex_projection = outcome.model_dump(mode="json")
    response = InteractionResponse(
        metadata={
            "source": "cognitive_gateway_reflex",
            "reflex_action": outcome.action,
            "no_interaction_response": True,
        }
    )
    if residual:
        if not resolutions:
            errors.append("compound output stop did not reach the cognitive runtime")
        elif resolutions[0].status != "applied":
            errors.append("compound output stop cognitive runtime failed: " + resolutions[0].fallback_reason)
        if not dispatches:
            errors.append("compound output stop retained no production dispatch")
        else:
            response = dispatches[0][0]
        executions = [task.result() for _, tasks in dispatches for task in tasks]
        if any(item.status != "completed" for item in executions):
            errors.append("compound output stop Runtime execution did not complete")
        if any(item.speech for item, _ in dispatches):
            errors.append("compound output stop admitted forbidden speech")
        reflex_evidence.update({
            "cognitive_runtime": resolutions[0].model_dump(mode="json", exclude_none=True) if resolutions else None,
            "interaction_responses": [item.model_dump(mode="json") for item, _ in dispatches],
            "executions": [item.model_dump(mode="json") for item in executions],
            "execution": executions[0].model_dump(mode="json") if executions else None,
        })
    return reflex_projection, response, reflex_evidence, errors


async def _prepare_ambient_perception(assistant: Any) -> dict[str, Any]:
    """Give the text Host the live Host's trusted perception before a turn.

    A live Host polls the scene before the microphone opens. Text admits a turn at
    once, so prime one read, then keep the same mechanical poll running for this
    Host's lifetime. An unavailable read is recorded; it never blocks the turn.
    """

    if not getattr(assistant, "enable_soridormi_capabilities", False):
        return {"enabled": False}
    try:
        primed = await refresh_soridormi_ambient_scene_once(assistant)
    except Exception as exc:  # the production poll also records and continues
        primed = f"unavailable:{type(exc).__name__}: {str(exc)[:200]}"
    assistant.start_soridormi_ambient_perception()
    projection = getattr(assistant, "_ambient_situation_projection", None)
    return {
        "enabled": True,
        "primed": primed,
        "scene_revision": getattr(assistant, "_ambient_scene_revision", None),
        "interpretation_count": len(projection.interpretations) if projection is not None else 0,
    }


async def run_check(
    args: argparse.Namespace,
    *,
    assistant: Any | None = None,
    configure_environment: bool = True,
) -> dict[str, Any]:
    evidence_dir = Path(args.evidence_dir or DEFAULT_EVIDENCE_ROOT / acceptance_id())
    evidence_dir = evidence_dir.expanduser().resolve()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    if configure_environment:
        _configure_environment(args, evidence_dir)
    raw_soridormi_repo = str(getattr(args, "soridormi_repo", "") or "").strip()

    # Import after the explicit environment bootstrap and harness overrides.
    from orchestrator.orchestrator import VoiceAssistant  # noqa: PLC0415

    owns_assistant = assistant is None
    if assistant is None:
        assistant = VoiceAssistant()
    if getattr(args, "new_conversation", False):
        # A later conversation with the same person starts at the Host's own boundary.
        assistant.conversation_state.start_new_conversation(reason="scenario_new_conversation")
    errors: list[str] = []
    timings_ms: dict[str, float] = {}
    completion_failure: dict[str, str] | None = None
    total_start = time.perf_counter()
    execution_payload: dict[str, Any] | None = None
    pending_confirmation: dict[str, Any] | None = None
    status_before: dict[str, Any] | None = None
    status_after: dict[str, Any] | None = None
    cognitive_runtime_selected = False
    interrupt_payload: dict[str, Any] | None = None

    try:
        if bool(getattr(assistant, "action_dry_run", False)) and not args.preview_only:
            errors.append(
                "Text-MuJoCo execution requires ORCH_ACTION_DRY_RUN=false; the current "
                "Host is dry-run and would synthesize Capability results instead of "
                "starting the real provider. Restart Chromie in voice_mujoco mode or "
                "pass --preview-only for an explicit planning-only check."
            )

        health_start = time.perf_counter()
        # Like the production Host, interact only once every service can serve the turn
        # (live 2026-10-12: a cold TTS cancelled the first reply).
        wait_for_services = getattr(assistant, "wait_for_interaction_services", None)
        if wait_for_services is not None:
            gate = await wait_for_services(require_asr=False, deadline_s=180.0)
            timings_ms["service_readiness_ms"] = (time.perf_counter() - health_start) * 1000.0
            _write_json(evidence_dir / "tts_readiness.json", gate.tts_provider_health)
        session = await assistant.get_http_session()
        agent_health = await assistant.agent_client.health(session)
        timings_ms["health_ms"] = (time.perf_counter() - health_start) * 1000.0
        _write_json(evidence_dir / "agent_health.json", agent_health)

        if "soridormi" not in set(agent_health.get("capability_sources") or []):
            errors.append(
                "Agent service did not load the Soridormi manifest. "
                "Start Chromie with AGENT_CAPABILITY_MANIFESTS=/app/capabilities/soridormi.json."
            )

        invoker = assistant.interaction_runtime.soridormi_invoker
        if invoker is None:
            raise RuntimeError("Soridormi Trusted Capability Runtime invoker is not configured")
        social_skill = getattr(assistant.interaction_runtime, "long_running_social_skill", None)
        social_skill_mark = len(getattr(social_skill, "events", []))

        status_before_start = time.perf_counter()
        status_before = await _invoke_soridormi_status(invoker)
        timings_ms["status_before_ms"] = (
            time.perf_counter() - status_before_start
        ) * 1000.0
        _write_json(evidence_dir / "status_before.json", status_before)
        if not args.allow_non_sim and status_before.get("mode") != "sim":
            errors.append(
                "Refusing to execute because Soridormi mode is "
                f"{status_before.get('mode')!r}; pass --allow-non-sim only for "
                "a separately supervised non-sim run."
            )
        errors.extend(safe_idle_errors(status_before))

        if errors:
            # Core realization and deterministic reflexes can run before the
            # final capability dispatch guard. Reject the qualification case
            # before admitting a turn when its provider/state checks fail.
            timings_ms["total_ms"] = (time.perf_counter() - total_start) * 1000.0
            summary = {
                "ok": False,
                "text": args.text,
                "sid": None,
                "speaker": args.speaker,
                "preview_only": args.preview_only,
                "evidence_dir": str(evidence_dir),
                "timings_ms": timings_ms,
                "debug_summary": build_debug_summary(
                    interpretation={}, response=None, errors=errors
                ),
                "errors": errors,
                "harness_failure": {
                    "failure_domain": "preflight",
                    "failure_class": "preflight_rejected",
                },
                "status_before": status_before,
                "status_after": None,
                "cognitive_runtime": None,
                "execution": None,
            }
            _write_json(evidence_dir / "summary.json", summary)
            return summary

        ambient_perception = await _prepare_ambient_perception(assistant)
        _write_json(evidence_dir / "ambient_perception.json", ambient_perception)
        tasks_before_case = set(getattr(assistant, "active_cognitive_runtime_tasks", {}))
        sid = assistant.create_session()
        context = assistant.build_context(sid)
        robot_state = dict(context.get("robot_state") or {})
        robot_state.update(
            {
                "emergency_stop": bool(status_before.get("emergency_stop")),
                "mode": status_before.get("mode"),
                "backend": status_before.get("backend"),
            }
        )
        context["robot_state"] = robot_state

        gateway = assistant._cognitive_gateway_adapter()
        turn_capture = gateway.capture(
            args.text,
            session_id=sid,
            conversation_id=context.get("conversation_id"),
            channel="text",
        )
        if turn_capture.reflex_candidate.action != "continue":
            if args.preview_only:
                raise RuntimeError(
                    "preview-only cannot dispatch a deterministic reflex; use a "
                    "non-preview retained run so cancellation evidence is real"
                )
            reflex_start = time.perf_counter()
            reflex_projection, response, reflex_evidence, reflex_errors = (
                await dispatch_initial_reflex(
                    assistant=assistant,
                    text=args.text,
                    sid=sid,
                    turn_capture=turn_capture,
                    timeout_s=args.timeout_s,
                )
            )
            timings_ms["reflex_ms"] = (
                time.perf_counter() - reflex_start
            ) * 1000.0
            errors.extend(reflex_errors)
            capability_contracts = _retained_capability_contracts(assistant, response)
            errors.extend(
                validate_contract(
                    interpretation=reflex_projection,
                    response=response,
                    expected_capabilities=args.expect_capability,
                    expect_no_capabilities=args.expect_no_capabilities,
                    expected_args=args.expect_arg,
                    arg_tolerance=args.arg_tolerance,
                    capability_contracts=capability_contracts,
                )
            )
            reject_speech_patterns = list(
                getattr(args, "reject_speech_pattern", []) or []
            )
            if bool(getattr(args, "reject_internal_speech", False)):
                reject_speech_patterns = (
                    INTERNAL_SPEECH_PATTERNS + reject_speech_patterns
                )
            errors.extend(
                validate_speech_contract(response, reject_speech_patterns)
            )

            _write_json(evidence_dir / "reflex.json", reflex_evidence)
            _write_json(
                evidence_dir / "interaction_response.json",
                response.model_dump(mode="json"),
            )
            try:
                status_after_start = time.perf_counter()
                status_after = await _settled_soridormi_status(invoker, social_skill, reflex=True)
            except Exception as exc:
                errors.append(
                    "post-reflex Soridormi status probe failed: "
                    f"{_exception_text(exc)}"
                )
                _write_json(
                    evidence_dir / "status_after_error.json",
                    {"error": _exception_text(exc)},
                )
            else:
                timings_ms["status_after_ms"] = (
                    time.perf_counter() - status_after_start
                ) * 1000.0
                _write_json(evidence_dir / "status_after.json", status_after)
                if not args.allow_non_sim and status_after.get("mode") != "sim":
                    errors.append(
                        "Post-reflex Soridormi mode is not sim: "
                        f"{status_after.get('mode')!r}"
                    )
                errors.extend(safe_idle_errors(status_after))

            attention = social_skill.context() if social_skill is not None else {}
            unreleased = attention.get(SOCIAL_SKILL_CONTEXT_KEY, {}).get("active") is True
            if unreleased:
                errors.append("protective control did not release sustained attention")
            debug_summary = build_debug_summary(
                interpretation={},
                response=response,
                errors=errors,
            )
            summary = {
                "ok": not errors,
                "text": args.text,
                "sid": sid,
                "speaker": args.speaker,
                "preview_only": False,
                "capability_timeout_s": args.capability_timeout_s,
                "evidence_dir": str(evidence_dir),
                "timings_ms": {
                    **{
                        name: round(value, 1)
                        for name, value in timings_ms.items()
                    },
                    "total_ms": round(
                        (time.perf_counter() - total_start) * 1000.0,
                        1,
                    ),
                },
                "debug_summary": debug_summary,
                "errors": errors,
                "reflex_outcome": reflex_projection,
                "social_skill_events": list(getattr(social_skill, "events", []))[social_skill_mark:],
                **attention,
                **({"harness_failure": {"failure_domain": "safe_idle", "failure_stage": "status_after",
                                        "failure_class": "attention_not_released"}} if unreleased else {}),
                "interaction_response": response.model_dump(mode="json"),
                "capability_contracts": capability_contracts,
                "reflex": reflex_evidence,
                "cognitive_runtime": reflex_evidence.get("cognitive_runtime"),
                "execution": reflex_evidence.get("execution"),
                "interrupt": None,
                "cognitive_events": str(
                    evidence_dir / "cognitive_runtime_events.jsonl"
                ),
                "status_before": status_before,
                "status_after": status_after,
                "session_state": assistant.sessions.state.get(sid),
                "provenance": collect_run_provenance(
                    manifest=Path(args.manifest),
                    cognitive_runtime=bool(args.cognitive_runtime),
                    cognitive_runtime_selected=bool(reflex_evidence.get("cognitive_runtime")),
                    soridormi_repo=(
                        Path(raw_soridormi_repo)
                        if raw_soridormi_repo
                        else None
                    ),
                    endpoint_revision=_endpoint_source_revision(status_before),
                    runtime_identity_path=(
                        Path(args.runtime_identity)
                        if getattr(args, "runtime_identity", None)
                        else None
                    ),
                    semantic_runtime_path=(
                        "goal_driven_cognitive_runtime"
                        if reflex_evidence.get("cognitive_runtime")
                        else "cognitive_gateway_reflex"
                    ),
                ),
            }
            _write_json(evidence_dir / "summary.json", summary)
            return summary
        context_snapshot = gateway.assemble_context(turn_capture, context)
        attention_request = gateway.attention_request(
            turn_capture,
            context_snapshot,
        )
        attention_review = await assistant.agent_client.review_attention(
            session,
            request=attention_request,
        )
        _write_json(
            evidence_dir / "attention_review.json",
            {
                "request": attention_request.model_dump(mode="json"),
                "result": attention_review.model_dump(mode="json"),
            },
        )
        turn_envelope = gateway.admit_attention(
            turn_capture,
            context_snapshot,
            attention_review,
        )
        if turn_envelope.admission != "admit":
            raise RuntimeError(
                "text-to-MuJoCo acceptance input was suppressed before Core entry"
            )

        # Match production admission before concurrent SC can publish its reply.
        # The later semantic record enriches this same turn without appending it.
        assistant.conversation_state.record_accepted_user_turn(
            sid,
            args.text,
            metadata={
                "source": "cognitive_gateway_admitted_dialogue",
                "admission": turn_envelope.admission,
                "turn_envelope": turn_envelope.model_dump(
                    mode="json", exclude_none=True,
                ),
            },
        )

        interpretation_start = time.perf_counter()
        core_interpretation = await assistant.agent_client.interpret_turn(
            session,
            turn_envelope=turn_envelope,
            context_snapshot=context_snapshot,
        )
        interpretation_ms = (time.perf_counter() - interpretation_start) * 1000.0
        timings_ms["user_meaning_interpretation_ms"] = interpretation_ms
        _write_json(
            evidence_dir / "core_interpretation.json",
            core_interpretation.model_dump(mode="json"),
        )
        assistant.session_log(
            sid,
            "cognitive_core_done: responsibilities=%s confidence=%.2f unresolved=%s interpretation_ms=%.1f",
            len(core_interpretation.responsibilities),
            core_interpretation.confidence,
            len(core_interpretation.meaning_uncertainties),
            interpretation_ms,
        )

        agent_start = time.perf_counter()
        cognitive_resolution_payload: dict[str, Any] | None = None
        cognitive_runtime_selected = bool(args.cognitive_runtime)
        if cognitive_runtime_selected:
            cognitive_resolution = await assistant._run_cognitive_runtime_pipeline(
                session,
                user_text=args.text,
                session_id=sid,
                context=context,
                core_interpretation=core_interpretation,
                record_evidence=False,
                turn_envelope=turn_envelope,
            )
            cognitive_resolution_payload = cognitive_resolution.model_dump(
                mode="json", exclude_none=True
            )
            _write_json(
                evidence_dir / "cognitive_runtime_resolution.json",
                cognitive_resolution_payload,
            )
            if (
                cognitive_resolution.status != "applied"
                or cognitive_resolution.interaction_response is None
            ):
                errors.append(
                    "goal-driven runtime did not produce an applied interaction: "
                    f"status={cognitive_resolution.status!r} "
                    f"reason={cognitive_resolution.fallback_reason!r}"
                )
                assistant.sessions.state[sid]["semantic_status"] = "failed"
                delivered = cognitive_resolution.interaction_response
                response = delivered.model_copy(deep=True) if (
                    delivered is not None and delivered.metadata.get("presentation_already_dispatched") is True
                ) else assistant._host_speech_response(
                    "Goal-driven runtime did not produce an executable interaction.",
                    style="warning",
                    source="cognitive_text_check_failure",
                )
            else:
                response = cognitive_resolution.interaction_response.model_copy(deep=True)
                response = assistant.interaction_runtime.prepare_response(
                    response, session_id=sid
                )
                if (
                    cognitive_resolution.metadata.get("goal_state_commit_stage")
                    == "goal_association"
                ):
                    goal_state_results = list(cognitive_resolution.goal_state_results)
                else:
                    goal_state_results = assistant._apply_cognitive_goal_state(
                        cognitive_resolution,
                        session_id=sid,
                        user_text=args.text,
                    )
                response.metadata = {
                    **assistant._metadata_with_turn_envelope(
                        response.metadata,
                        turn_envelope,
                    ),
                    "goal_state_results": goal_state_results,
                    "cognitive_runtime_resolution": (
                        assistant._cognitive_resolution_summary(
                            cognitive_resolution
                        )
                    ),
                }
                cognitive_resolution.goal_state_results = goal_state_results
                cognitive_resolution.metadata = {
                    **cognitive_resolution.metadata,
                    "host_commit_status": "prepared_and_goal_state_committed",
                }
            record_cognitive_runtime_evidence(
                assistant.cognitive_evidence,
                cognitive_resolution,
                session_id=sid,
                user_text=args.text,
                session_log=assistant.session_log,
            )
        else:
            errors.append(
                "goal-driven Cognitive Runtime is disabled; the maintained runner has no legacy semantic path"
            )
            response = assistant._host_speech_response(
                "Goal-driven runtime is disabled.",
                style="warning",
                source="cognitive_text_check_runtime_disabled",
            )
        agent_ms = (time.perf_counter() - agent_start) * 1000.0
        timings_ms["agent_ms"] = agent_ms
        response = response.model_copy(
            deep=True,
            update={
                "metadata": {
                    **response.metadata,
                    "language": core_interpretation.language,
                }
            },
        )
        response = _apply_soridormi_skill_timeout(response, args.capability_timeout_s)
        capability_contracts = _retained_capability_contracts(assistant, response)
        _write_json(
            evidence_dir / "interaction_response.json",
            response.model_dump(mode="json"),
        )
        assistant.session_log(
            sid,
            "text_check_interaction_done: status=%s speech=%s capabilities=%s confirmation=%s agent_ms=%.1f",
            response.status,
            len(response.speech),
            len(response.capabilities),
            response.requires_confirmation,
            agent_ms,
        )

        interpretation_projection = {
            "confidence": core_interpretation.confidence,
            "responsibilities": [
                item.model_dump(mode="json")
                for item in core_interpretation.responsibilities
            ],
            "unresolved": list(core_interpretation.meaning_uncertainties),
        }
        errors.extend(
            validate_contract(
                interpretation=interpretation_projection,
                response=response,
                expected_capabilities=args.expect_capability,
                expect_no_capabilities=args.expect_no_capabilities,
                expected_args=args.expect_arg,
                arg_tolerance=args.arg_tolerance,
                capability_contracts=capability_contracts,
            )
        )
        reject_speech_patterns = list(getattr(args, "reject_speech_pattern", []) or [])
        if bool(getattr(args, "reject_internal_speech", False)):
            reject_speech_patterns = INTERNAL_SPEECH_PATTERNS + reject_speech_patterns
        errors.extend(validate_speech_contract(response, reject_speech_patterns))

        confirmation_request_ids = (
            await assistant.interaction_runtime.confirmation_request_ids(response)
        )
        assistant.conversation_state.record_user_turn(
            sid,
            args.text,
            metadata={
                "source": "interaction_text_mujoco_check",
                "semantic_task_resolution_authoritative": bool(
                    cognitive_runtime_selected
                ),
                "turn_envelope": turn_envelope.model_dump(
                    mode="json",
                    exclude_none=True,
                ),
            },
        )
        presentation_delivered = response.metadata.get("presentation_already_dispatched") is True
        if args.preview_only or errors or presentation_delivered:
            assistant.conversation_state.record_interaction_response(
                sid,
                response,
                bind_planned_execution=not args.preview_only,
            )
        can_dispatch = not args.preview_only and not errors and not presentation_delivered
        grant = bool(confirmation_request_ids) and diagnostic_confirmation_granted(args.grant_confirmation, response.metadata)
        if can_dispatch and confirmation_request_ids and not grant:
            staged = await assistant._stage_interaction_confirmation(
                response, sid, language=core_interpretation.language,
            )
            pending = assistant.confirmation_dialogue.pending
            if staged and pending is not None:
                pending_confirmation = {
                    "confirmation_id": pending.confirmation_id,
                    "interaction_id": pending.response.interaction_id,
                    "request_ids": sorted(pending.confirmed_request_ids),
                    "fingerprint": pending.fingerprint,
                    "prompt": pending.prompt,
                }
            else:
                errors.append("Host could not bind the proposed Work to a pending confirmation.")

        # Independent SC delivery has already joined Runtime and recorded its
        # terminal evidence. Preserve its response/history, as the production
        # Host does, without dispatching the same speech and decoration again.
        if can_dispatch and not errors and pending_confirmation is None:
            execution_start = time.perf_counter()
            confirmed = confirmation_request_ids if grant else None
            record_execution_bindings(
                assistant,
                response,
                sid=sid,
                confirmed_request_ids=confirmed,
            )
            before_result_tasks = set(
                getattr(assistant, "active_cognitive_runtime_tasks", {})
            )
            await assistant._dispatch_detached_interaction(
                response,
                sid,
                confirmed_request_ids=confirmed,
                reset_playback=not _planner_communication_already_scheduled(
                    cognitive_resolution
                ),
                mark_session_done=True,
            )
            current_result_tasks = getattr(
                assistant, "active_cognitive_runtime_tasks", {}
            )
            created_result_tasks = [
                task
                for task in current_result_tasks
                if task not in before_result_tasks
            ]
            if len(created_result_tasks) != 1:
                raise RuntimeError(
                    "detached interaction did not register exactly one result task"
                )
            execution_task = created_result_tasks[0]

            if args.interrupt_text:
                provider_observation = await wait_for_provider_started(
                    assistant.interaction_runtime,
                    interaction_id=response.interaction_id,
                    skill_prefix=args.interrupt_capability_prefix,
                    timeout_s=args.interrupt_start_timeout_s,
                )
                interrupt_sid = assistant.create_session()
                interrupt_started = time.perf_counter()
                await assistant.handle_routed_text(
                    args.interrupt_text,
                    interrupt_sid,
                    channel="text",
                )
                await wait_for_session_done(
                    assistant,
                    interrupt_sid,
                    timeout_s=args.timeout_s,
                )
                interrupt_payload = {
                    "text": args.interrupt_text,
                    "text_sha256": hashlib.sha256(
                        args.interrupt_text.encode("utf-8")
                    ).hexdigest(),
                    "sid": interrupt_sid,
                    "duration_ms": round(
                        (time.perf_counter() - interrupt_started) * 1000.0, 1
                    ),
                    "provider_observation_before_interrupt": provider_observation,
                    "session_state": assistant.sessions.state.get(interrupt_sid),
                }
                _write_json(evidence_dir / "interrupt.json", interrupt_payload)
            execution = await asyncio.wait_for(
                asyncio.shield(execution_task),
                timeout=args.timeout_s,
            )
            timings_ms["execution_ms"] = (
                time.perf_counter() - execution_start
            ) * 1000.0
            if execution is None:
                raise RuntimeError("Interaction execution returned no result")
            execution_payload = execution.model_dump(mode="json")
            _write_json(evidence_dir / "execution.json", execution_payload)
            body_results = [
                result
                for result in execution.results
                if result.capability_id.startswith("soridormi.")
            ]
            if args.expect_cancelled:
                if not args.interrupt_text:
                    errors.append("--expect-cancelled requires --interrupt-text")
                if execution.status != "cancelled":
                    errors.append(
                        f"Trusted Capability Runtime status was {execution.status!r}; expected 'cancelled'"
                    )
                cancelled_body = [
                    result
                    for result in body_results
                    if result.status == "cancelled"
                    and str(result.reason_code or "").startswith("cancelled")
                ]
                if not cancelled_body:
                    errors.append(
                        "no Soridormi result retained trusted cancellation evidence"
                    )
            else:
                unfinished = [
                    result
                    for result in execution.results
                    if result.status != "completed"
                    and not is_optional_social_decoration_result(result)
                ]
                declared = bool(unfinished) and all(
                    is_declared_non_completion_result(result) for result in unfinished
                )
                if execution.status != "completed" and not (
                    execution.status == "failed" and declared
                ):
                    errors.append(f"Trusted Capability Runtime status was {execution.status!r}")
                for result in body_results:
                    if (
                        result.status != "completed"
                        and not is_optional_social_decoration_result(result)
                        and not is_declared_non_completion_result(result)
                    ):
                        errors.append(
                            f"{result.capability_id} ended with status {result.status!r}: "
                            f"{result.reason_code or result.message}"
                        )

        if not args.preview_only and execution_payload is None and presentation_delivered:
            assistant._finish_delivered_social_session(sid, response)
        if not args.preview_only and (
            execution_payload is not None or pending_confirmation is not None or presentation_delivered
        ):
            try:
                await wait_for_session_done(
                    assistant,
                    sid,
                    timeout_s=args.timeout_s,
                    allow_interrupted=bool(args.interrupt_text),
                )
            except Exception as exc:
                errors.append(f"session completion wait failed: {_exception_text(exc)}")
                completion_failure = {
                    "failure_domain": "harness",
                    "failure_class": type(exc).__name__,
                    "failure_stage": "session_completion",
                    "error": _exception_text(exc),
                }
            try:
                timings_ms["follow_up_settle_ms"] = await settle_case_follow_up_work(
                    assistant, tasks_before_case, timeout_s=args.timeout_s)
            except TimeoutError as exc:
                errors.append(f"follow-up result re-entry did not settle: {_exception_text(exc)}")

            session_state = assistant.sessions.state.get(sid) or {}
            require_tts = should_require_tts_speech(require_speech=args.require_speech)
            if require_tts:
                errors.extend(
                    required_speech_delivery_errors(
                        session_state,
                        allow_interrupted=bool(args.interrupt_text),
                    )
                )

        # An admitted turn may fail after provisional work or another runtime
        # transition. Final state evidence must not depend on semantic success.
        if args.preview_only and social_skill is not None:
            await social_skill.settle()
        if not args.preview_only:
            try:
                status_after_start = time.perf_counter()
                status_after = await _settled_soridormi_status(invoker, social_skill)
            except Exception as exc:
                errors.append(f"post-run Soridormi status probe failed: {_exception_text(exc)}")
                _write_json(
                    evidence_dir / "status_after_error.json",
                    {"error": _exception_text(exc)},
                )
            else:
                timings_ms["status_after_ms"] = (
                    time.perf_counter() - status_after_start
                ) * 1000.0
                _write_json(evidence_dir / "status_after.json", status_after)
                if not args.allow_non_sim and status_after.get("mode") != "sim":
                    errors.append(
                        "Post-run Soridormi mode is not sim: "
                        f"{status_after.get('mode')!r}"
                    )
                errors.extend(safe_idle_errors(status_after))

        debug_summary = build_debug_summary(
            interpretation=interpretation_projection,
            response=response,
            errors=errors,
        )
        summary = {
            "ok": not errors,
            "text": args.text,
            "sid": sid,
            "speaker": args.speaker,
            "preview_only": args.preview_only,
            "capability_timeout_s": args.capability_timeout_s,
            "evidence_dir": str(evidence_dir),
            "timings_ms": {
                **{name: round(value, 1) for name, value in timings_ms.items()},
                "total_ms": round((time.perf_counter() - total_start) * 1000.0, 1),
            },
            "debug_summary": debug_summary,
            "errors": errors,
            "user_meaning_interpretation": core_interpretation.model_dump(mode="json"),
            "interaction_response": response.model_dump(mode="json"),
            "capability_contracts": capability_contracts,
            "cognitive_runtime": cognitive_resolution_payload,
            "execution": execution_payload,
            "pending_confirmation": pending_confirmation,
            "interrupt": interrupt_payload,
            "cognitive_events": str(
                evidence_dir / "cognitive_runtime_events.jsonl"
            ),
            "ambient_perception": ambient_perception,
            # The long-running social skill's transitions during this turn and its state after it.
            "social_skill_events": list(getattr(social_skill, "events", []))[social_skill_mark:],
            **(social_skill.context() if social_skill is not None else {}),
            "status_before": status_before,
            "status_after": status_after,
            "session_state": assistant.sessions.state.get(sid),
            "final_goal_snapshots": (
                assistant.conversation_state.active_goal_snapshots()
                + assistant.conversation_state.recent_goal_snapshots()
            ),
            "provenance": collect_run_provenance(
                manifest=Path(args.manifest),
                cognitive_runtime=bool(args.cognitive_runtime),
                cognitive_runtime_selected=cognitive_runtime_selected,
                soridormi_repo=(
                    Path(raw_soridormi_repo) if raw_soridormi_repo else None
                ),
                endpoint_revision=_endpoint_source_revision(status_before),
                runtime_identity_path=(
                    Path(args.runtime_identity)
                    if getattr(args, "runtime_identity", None)
                    else None
                ),
            ),
        }
        if completion_failure is not None:
            summary["harness_failure"] = completion_failure
        _write_json(evidence_dir / "summary.json", summary)
        return summary
    finally:
        if owns_assistant:
            await shutdown_voice_assistant(
                assistant,
                close_output_stream=(
                    playback_transport_for(assistant).close_output_stream
                ),
            )


async def run_check_sequence(
    turn_args: list[argparse.Namespace],
    *,
    evidence_dir: Path,
    continue_after_failure: bool = False,
) -> list[dict[str, Any]]:
    """Run multiple retained turns through one live conversation state.

    The first turn configures and owns the shared Host runtime. Each later turn
    gets a fresh SID and artifact directory while reusing the same bounded
    conversation, Goal snapshots, tool evidence, and deployed service clients.
    A basic runner failure stops the episode by default. Diagnostic callers may
    attempt later turns through their normal preflight, retaining every failure.
    """

    if not turn_args:
        raise ValueError("live text sequence requires at least one turn")
    root = evidence_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    _configure_environment(turn_args[0], root)

    from orchestrator.orchestrator import VoiceAssistant  # noqa: PLC0415

    assistant = VoiceAssistant()
    summaries: list[dict[str, Any]] = []
    try:
        for args in turn_args:
            try:
                summary = await run_check(
                    args,
                    assistant=assistant,
                    configure_environment=False,
                )
            except Exception as exc:
                if not continue_after_failure:
                    raise
                summary = {
                    "ok": False,
                    "text": args.text,
                    "evidence_dir": str(args.evidence_dir),
                    "errors": [_exception_text(exc)],
                    "harness_failure": {
                        "failure_domain": "harness",
                        "failure_class": type(exc).__name__,
                        "failure_stage": "live_turn",
                    },
                }
                _write_json(Path(args.evidence_dir) / "summary.json", summary)
            summaries.append(summary)
            if not summary.get("ok") and not continue_after_failure:
                break
    finally:
        await shutdown_voice_assistant(
            assistant,
            close_output_stream=playback_transport_for(assistant).close_output_stream,
        )
    return summaries


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run text through the maintained goal-driven runtime and trusted "
            "Trusted Capability Runtime to Soridormi/MuJoCo without microphone or ASR."
        )
    )
    parser.add_argument("text", nargs="?", default=DEFAULT_TEXT)
    parser.add_argument("--agent-url", default=os.getenv("AGENT_URL", "http://127.0.0.1:8092"))
    parser.add_argument(
        "--soridormi-mcp-url",
        default=os.getenv("SORIDORMI_MCP_URL", "http://127.0.0.1:8000/mcp"),
    )
    parser.add_argument("--manifest", type=Path, default=ROOT / "capabilities" / "soridormi.json")
    parser.add_argument(
        "--soridormi-repo",
        default=os.getenv("SORIDORMI_REPO", ""),
        help=(
            "Declared paired Soridormi Git checkout recorded for diagnostic "
            "provenance; this does not identify the source executing behind the "
            "MCP endpoint."
        ),
    )
    parser.add_argument("--language", default=None)
    parser.add_argument("--evidence-dir")
    parser.add_argument(
        "--runtime-identity",
        type=Path,
        default=ROOT / ".chromie" / "evidence" / "runtime-identity.json",
        help="Source/model/image identity captured for the evaluated deployment.",
    )
    parser.add_argument(
        "--conversation-id",
        default="",
        help=(
            "Optional isolated conversation ID. Live acceptance supplies one per case "
            "to prevent retained goal state from leaking between cases."
        ),
    )
    parser.add_argument(
        "--speaker",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Play Chromie TTS through the configured speaker; use --no-speaker for headless checks.",
    )
    parser.set_defaults(cognitive_runtime=True)
    parser.add_argument("--preview-only", action="store_true", help="Run the maintained cognitive path without executing Soridormi capabilities.")
    parser.add_argument("--allow-non-sim", action="store_true", help="Permit non-sim Soridormi modes. Use only under separate supervision.")
    parser.add_argument(
        "--grant-confirmation",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Explicitly grant or withhold confirmation in this supervised diagnostic. "
            "By default grant ordinary provider confirmations and hold changed-scope "
            "or user-confirmed plans for the person."
        ),
    )
    parser.add_argument("--require-speech", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument(
        "--expect-no-capabilities",
        action="store_true",
        help="Optional post-run assertion that no Soridormi capabilities were emitted.",
    )
    parser.add_argument(
        "--expect-capability",
        action="append",
        default=[],
        help="Optional post-run assertion for the exact Soridormi skill sequence.",
    )
    parser.add_argument(
        "--expect-arg",
        action="append",
        type=parse_expected_arg,
        default=[],
        metavar="INDEX:KEY=VALUE",
        help="Optional post-run assertion for a selected emitted skill argument.",
    )
    parser.add_argument("--arg-tolerance", type=float, default=1e-6)
    parser.add_argument(
        "--reject-internal-speech",
        action="store_true",
        help=(
            "Fail if TTS text leaks internal planner labels or model-facing "
            "skill IDs such as Task Split, Key Risk, Next Step, or soridormi.*."
        ),
    )
    parser.add_argument(
        "--reject-speech-pattern",
        action="append",
        default=[],
        metavar="REGEX",
        help="Additional case-insensitive regex that must not appear in emitted speech.",
    )
    parser.add_argument("--timeout-s", type=float, default=90.0)
    parser.add_argument(
        "--interrupt-text",
        default="",
        help=(
            "Optional deterministic interrupt utterance sent only after a matching "
            "provider request has started. Intended for supervised cancellation "
            "qualification, not normal interaction."
        ),
    )
    parser.add_argument(
        "--interrupt-capability-prefix",
        default="soridormi.",
        help="Skill prefix whose provider-start boundary triggers the interrupt.",
    )
    parser.add_argument(
        "--interrupt-start-timeout-s",
        type=float,
        default=30.0,
        help="Maximum wait for the selected provider-start boundary.",
    )
    parser.add_argument(
        "--expect-cancelled",
        action="store_true",
        help=(
            "Require a cancelled Trusted Capability Runtime result with trusted Soridormi "
            "cancellation evidence."
        ),
    )
    parser.add_argument(
        "--capability-timeout-s",
        type=float,
        default=120.0,
        help=(
            "Per-Soridormi-skill timeout used by this live diagnostic runner. "
            "Set to 0 to use catalog/default skill timeouts unchanged."
        ),
    )
    parser.add_argument(
        "--output-format",
        choices=("human", "json"),
        default="human",
        help=(
            "Terminal output format. Human is concise; json preserves the previous "
            "full-summary stdout for machine consumers. Full summary.json evidence "
            "is always retained."
        ),
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.expect_no_capabilities and args.expect_capability:
        parser.error("--expect-no-capabilities cannot be combined with --expect-capability")
    if args.expect_cancelled and not args.interrupt_text:
        parser.error("--expect-cancelled requires --interrupt-text")
    if args.interrupt_text and args.preview_only:
        parser.error("--interrupt-text cannot be used with --preview-only")
    try:
        with _exclusive_host_lock():
            summary = asyncio.run(run_check(args))
    except Exception as exc:
        print(f"[interaction-text-mujoco][error] {exc}", file=sys.stderr)
        return 1
    print_debug_summary(summary["debug_summary"])
    if args.output_format == "json":
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print_result_summary(summary)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
