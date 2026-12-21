#!/usr/bin/env python3
"""Run claim-oriented general ability acceptance checks.

The runner discovers self-describing scenario files and groups them by the
general robot abilities they protect. A passing run is evidence for the selected
claim scope only; it is not a blanket statement that Chromie behaves correctly
in all live voice or robot conditions.
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evidence_io import (  # noqa: E402
    sha256_file as _sha256_file,
    write_json as _write_json,
)
from scripts.interaction_text_mujoco_check import (  # noqa: E402
    is_declared_non_completion_result,
    parse_expected_arg,
    run_check,
    run_check_sequence,
    safe_idle_errors,
)
from scripts.mujoco_case_fixture import check_positions, marker_positions  # noqa: E402
from scripts.outcome_observations import (  # noqa: E402
    collect_llm_integrity_violations,
    collect_observations,
    completed_tts_playback,
    load_behavior_map,
    observation_type_for_capability,
    validate_expected_observations,
)
from benchmarks.contracts.models import OraclePolicy  # noqa: E402
from benchmarks.review.bundle import build_review_bundle  # noqa: E402

DEFAULT_LIVE_SCENARIO_ROOT = ROOT / "scenarios" / "general_ability"
DEFAULT_LEVEL_A_SCENARIO_ROOT = ROOT / "scenarios"
DEFAULT_EVIDENCE_ROOT = ROOT / ".chromie" / "acceptance" / "general-ability"
STAGE_CONTRACTS = (
    ("must_pass", "Must Pass", True),
    ("core", "Core", False),
    ("challenge", "Challenge", False),
)
LEVEL_A_CLAIM = (
    "Level A deterministic file-backed evidence only. This does not prove live "
    "services, microphone, speaker, simulator execution, or robot behavior."
)
LIVE_TEXT_PREVIEW_CLAIM = (
    "Live text preview evidence through Cognitive Gateway and the selected semantic runtime, "
    "and Soridormi status preflight. This does not prove microphone, speaker, "
    "or executed motion."
)
LIVE_TEXT_EXECUTE_CLAIM = (
    "Live text-to-Soridormi simulator execution evidence. This does not prove "
    "microphone, speaker, or physical hardware behavior."
)


@dataclass(frozen=True)
class TextScenarioCase:
    case_id: str
    text: str
    language: str = ""
    expected_capabilities: tuple[str, ...] = field(default_factory=tuple)
    expected_args: tuple[tuple[int, str, Any], ...] = field(default_factory=tuple)
    expect_no_capabilities: bool = False
    expect_pending_confirmation: bool = False
    expected_speech_all: tuple[str, ...] = field(default_factory=tuple)
    expected_speech_any: tuple[str, ...] = field(default_factory=tuple)
    forbidden_speech_any: tuple[str, ...] = field(default_factory=tuple)
    forbidden_capabilities: tuple[str, ...] = field(default_factory=tuple)
    allow_expressive_cues: bool = True
    require_speech: bool = True
    expect_no_speech: bool = False
    require_social_communicative_act: bool = False
    forbid_social_communicative_act: bool = False
    expected_social_communicative_functions: tuple[str, ...] = field(
        default_factory=tuple
    )
    require_evidence_bound_claims: bool = False
    require_fast_planner_evidence_reentry: bool = False
    require_work_held_until_canonical_validation: bool = False
    require_canonical_work_reconciliation: bool = False
    max_warm_sc_decision_ms: float = 0.0
    max_warm_sc_to_playback_start_ms: float = 0.0
    expected_terminal_planner_tier: str = ""
    expected_fast_planner_path: str = ""
    expect_no_fast_contract_failure: bool = False
    expected_observations: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    expected_observation_sequence: tuple[str, ...] = field(default_factory=tuple)
    min_new_goal_count: int = 0
    min_goal_outcome_count: int = 0
    expect_created_goals_satisfied: bool = False
    forbidden_plan_agent_skills: tuple[str, ...] = field(default_factory=tuple)
    require_llm_integrity: bool = True
    require_safe_idle: bool = False
    interrupt_text: str = ""
    # A later conversation with the same person: the turn starts after the Host's conversation boundary.
    new_conversation: bool = False
    interrupt_capability_prefix: str = "soridormi."
    expect_cancelled: bool = False
    expected_repeat_of_previous_speech: bool = False
    forbid_repeat_of_previous_speech: bool = False
    description: str = ""
    turns: tuple["TextScenarioCase", ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ScenarioRef:
    key: str
    rationale: str = ""
    source_path: Path | None = None


@dataclass(frozen=True)
class LiveCaseRef:
    case: TextScenarioCase
    rationale: str = ""
    source_path: Path | None = None
    stage: str = "core"
    difficulty: str = "medium"
    oracle_policy: dict[str, Any] = field(default_factory=dict)
    review_rubric: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AcceptanceStage:
    stage_id: str
    title: str
    order: int
    stop_later_stages_on_hard_failure: bool
    scenario_paths: tuple[Path, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class AbilityClass:
    ability_id: str
    title: str
    general_rule: str
    root_cause_boundaries: tuple[str, ...] = field(default_factory=tuple)
    level_a_scenarios: tuple[ScenarioRef, ...] = field(default_factory=tuple)
    live_text_cases: tuple[LiveCaseRef, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class GeneralAbilityLibrary:
    live_root: Path
    level_a_root: Path
    stages: tuple[AcceptanceStage, ...]
    ability_classes: tuple[AbilityClass, ...]


def acceptance_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


@contextmanager
def _exclusive_orchestrator_lock() -> Any:
    """Prevent a qualification Host from competing with the operator Host."""

    lock_path = Path(
        os.getenv("ORCH_LOCK_FILE", "/tmp/chromie-orchestrator.lock")
    ).expanduser()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                "live-text qualification requires the exclusive Host lock; "
                f"another Orchestrator is running: {lock_path}"
            ) from exc
        try:
            yield lock_path
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _tuple_of_strings(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        value = [value]
    if isinstance(value, (list, tuple)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return (str(value).strip(),) if str(value).strip() else ()


def _speech_text(summary: dict[str, Any]) -> str:
    texts: list[str] = []
    response = summary.get("interaction_response")
    if isinstance(response, dict):
        speech = response.get("speech")
        if isinstance(speech, list):
            texts.extend(
                str(item.get("text") or "").strip()
                for item in speech
                if isinstance(item, dict) and str(item.get("text") or "").strip()
            )

    # Detached terminal-Evidence re-entry may deliver completion speech after
    # the initial interaction response. User-outcome observation collection has
    # already correlated those lines to completed playback in this exact turn;
    # include that retained delivery evidence in speech-content assertions.
    user_outcome = summary.get("user_outcome")
    observations = (
        user_outcome.get("observations")
        if isinstance(user_outcome, dict)
        else None
    )
    if isinstance(observations, list):
        for observation in observations:
            if (
                not isinstance(observation, dict)
                or observation.get("type") != "speech.output"
                or observation.get("status") != "completed"
            ):
                continue
            text = str(observation.get("text") or "").strip()
            if text and text not in texts:
                texts.append(text)
    return "\n".join(texts)


def _capability_items(summary: dict[str, Any]) -> list[dict[str, Any]]:
    response = summary.get("interaction_response")
    if not isinstance(response, dict):
        return []
    capabilities = response.get("capabilities")
    if not isinstance(capabilities, list):
        return []
    return [
        item
        for item in capabilities
        if isinstance(item, dict)
        and str(item.get("capability_id") or "").strip()
    ]


def _social_activities(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect actual SC decisions; Work Needs and transport counters are not words."""
    response = summary.get("interaction_response") or {}
    state = summary.get("session_state") or {}
    candidates = [(response.get("metadata") or {}).get("social_cognition_resolution")]
    candidates += [item.get("output") for item in state.get("cognitive_workflow_stages") or []
        if isinstance(item, dict) and item.get("stage") == "social_cognition"
        and item.get("status") in {"accepted", "resolved"}]
    acts = {}
    for result in candidates:
        if not isinstance(result, dict) or result.get("semantic_owner") != "social_cognition":
            continue
        for act in result.get("activities") or []:
            if isinstance(act, dict) and act.get("activity_id") and act.get("text"):
                acts[(result.get("request_id"), act["activity_id"])] = act
    return list(acts.values())


def _unsupported_evidence_claims(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Return SC answers that neither cite Evidence nor address a Host-established need.

    Applies only where a scenario declares that its requested answer is
    Evidence-bound. Typed fields decide; wording is never inspected. Receipts
    (`acknowledge`) and questions (`ask`) make no result claim, and failure or
    limitation updates address the Host need that established them.
    """
    return [
        {
            "activity_id": str(act.get("activity_id") or ""),
            "function": str(act.get("function") or ""),
            "truth_stage": str(act.get("truth_stage") or ""),
        }
        for act in _social_activities(summary)
        if str(act.get("function") or "") in {"respond", "inform"}
        and not act.get("evidence_refs")
        and not act.get("addressed_need_ids")
    ]


def _is_expressive_cue_capability(item: dict[str, Any]) -> bool:
    metadata = item.get("metadata")
    return bool(
        isinstance(metadata, dict)
        and (
            metadata.get("source") in {
                "expressive_body_cue",
                "social_cognition_auxiliary_activity",
            }
            or metadata.get("auxiliary_plan_activity") is True
        )
    )


def _task_capability_ids(summary: dict[str, Any], *, allow_expressive_cues: bool) -> list[str]:
    return [
        str(item.get("capability_id") or "")
        for item in _capability_items(summary)
        if not (allow_expressive_cues and _is_expressive_cue_capability(item))
    ]


def _plan_agent_skill_ids(cognitive: dict[str, Any]) -> set[str]:
    selected: set[str] = set()
    for key in ("fast_plan", "terminal_plan"):
        plan = cognitive.get(key)
        if not isinstance(plan, dict):
            continue
        for item in plan.get("selected_agent_skills") or []:
            if not isinstance(item, dict):
                continue
            agent_skill_id = str(item.get("agent_skill_id") or "").strip()
            if agent_skill_id:
                selected.add(agent_skill_id)
    return selected


def _provenance_attachment_rejected(cognitive: dict[str, Any]) -> bool:
    for key in ("fast_plan", "terminal_plan"):
        plan = cognitive.get(key)
        if not isinstance(plan, dict):
            continue
        metadata = plan.get("metadata")
        if not isinstance(metadata, dict):
            continue
        attachment = metadata.get("agent_skill_provenance_attachment")
        if isinstance(attachment, dict) and attachment.get("status") == "rejected":
            return True
    return False


def _failed_workflow_stage(summary: dict[str, Any]) -> dict[str, Any] | None:
    session = summary.get("session_state") or {}
    failed = next((item for item in session.get("cognitive_workflow_stages") or []
                   if isinstance(item, dict) and item.get("status") in {"error", "failed"}
                   and not _declared_safe_non_completion(summary, item)), None)
    if failed is not None:
        return failed
    execution = summary.get("execution") or {}
    if execution.get("status") not in {"error", "failed"}:
        return None
    # Execution can finish after the retained cognitive-stage snapshot. Its
    # authoritative failed result still blocks the next case; a successful Plan
    # is not evidence that its Runtime execution succeeded.
    completion = {
        "stage": "trusted_capability_runtime_completion", "status": execution["status"],
        "errors": [item for item in execution.get("results") or []
                   if isinstance(item, dict) and item.get("status") in {"error", "failed"}],
    }
    return None if _declared_safe_non_completion(summary, completion) else completion


def _declared_safe_non_completion(summary: dict[str, Any], stage: dict[str, Any]) -> bool:
    """A completion stage failed only by providers that declared they did not complete,
    with no motion and a safe-idle final state, holds honest Evidence rather than an
    integrity failure (owner decision 2026-10-21); the case's expectations judge it."""

    if stage.get("stage") != "trusted_capability_runtime_completion":
        return False
    status = summary.get("status_after")
    if not isinstance(status, dict) or safe_idle_errors(status):
        return False
    results = {
        item.get("request_id"): item
        for item in (summary.get("execution") or {}).get("results") or []
        if isinstance(item, dict)
    }
    errors = stage.get("errors") or []
    return bool(errors) and all(
        isinstance(error, dict)
        and is_declared_non_completion_result(results.get(error.get("request_id")) or {})
        for error in errors
    )


def _structured_case_metrics(
    case: TextScenarioCase,
    summary: dict[str, Any],
) -> dict[str, Any]:
    cognitive = summary.get("cognitive_runtime")
    if not isinstance(cognitive, dict):
        cognitive = {}
    association = cognitive.get("goal_association")
    if not isinstance(association, dict):
        association = {}
    terminal_plan = cognitive.get("terminal_plan")
    if not isinstance(terminal_plan, dict):
        terminal_plan = {}
    new_goals = association.get("new_goals")
    if not isinstance(new_goals, list):
        new_goals = []
    goal_outcomes = terminal_plan.get("goal_outcomes")
    if not isinstance(goal_outcomes, list):
        goal_outcomes = []
    selected_agent_skills = _plan_agent_skill_ids(cognitive)
    forbidden_selected = sorted(
        selected_agent_skills.intersection(case.forbidden_plan_agent_skills)
    )
    user_outcome = summary.get("user_outcome")
    if not isinstance(user_outcome, dict):
        user_outcome = {}
    llm_integrity = user_outcome.get("llm_integrity")
    if not isinstance(llm_integrity, dict):
        llm_integrity = {}
    violations = llm_integrity.get("violations")
    if not isinstance(violations, list):
        violations = []
    status_after = summary.get("status_after")
    safe_idle = (
        None
        if bool(summary.get("preview_only"))
        else bool(
            isinstance(status_after, dict)
            and status_after.get("safe_idle") is True
            and status_after.get("active_task") is None
            and status_after.get("emergency_stop") is False
            and status_after.get("fallen") is False
        )
    )
    omission_rates: list[float] = []
    if case.min_new_goal_count:
        omission_rates.append(
            max(
                0.0,
                (case.min_new_goal_count - len(new_goals))
                / case.min_new_goal_count,
            )
        )
    if case.min_goal_outcome_count:
        omission_rates.append(
            max(
                0.0,
                (case.min_goal_outcome_count - len(goal_outcomes))
                / case.min_goal_outcome_count,
            )
        )
    goal_omission_rate = max(omission_rates, default=0.0)
    runtime_metadata = cognitive.get("metadata")
    if not isinstance(runtime_metadata, dict):
        runtime_metadata = {}
    runtime_status = str(cognitive.get("status") or "").strip()
    runtime_failure_stage = str(
        runtime_metadata.get("failure_stage")
        or runtime_metadata.get("stage")
        or ""
    ).strip()
    runtime_failure_class = str(
        runtime_metadata.get("failure_class") or ""
    ).strip()
    runtime_integrity_failed = runtime_status in {"error", "failed"}
    failed_stage = _failed_workflow_stage(summary)
    if not runtime_integrity_failed and failed_stage is not None:
        runtime_integrity_failed = True
        runtime_status = "failed"
        runtime_failure_stage = str(failed_stage.get("stage") or "")
        runtime_failure_class = "workflow_stage_failed"
    unsupported_claims = (
        _unsupported_evidence_claims(summary)
        if case.require_evidence_bound_claims
        else []
    )
    return {
        "new_goal_count": len(new_goals),
        "required_new_goal_count": case.min_new_goal_count,
        "goal_outcome_count": len(goal_outcomes),
        "required_goal_outcome_count": case.min_goal_outcome_count,
        "goal_omission_rate": round(goal_omission_rate, 4),
        "selected_plan_agent_skills": sorted(selected_agent_skills),
        "forbidden_plan_agent_skills": list(case.forbidden_plan_agent_skills),
        "forbidden_plan_agent_skill_count": len(forbidden_selected),
        "forbidden_plan_agent_skills_selected": forbidden_selected,
        "provenance_attachment_rejected": _provenance_attachment_rejected(
            cognitive
        ),
        "unsupported_evidence_claim_count": len(unsupported_claims),
        "unsupported_evidence_claims": unsupported_claims,
        "llm_integrity_failure_count": len(violations),
        "runtime_status": runtime_status,
        "runtime_failure_stage": runtime_failure_stage,
        "runtime_failure_class": runtime_failure_class,
        "runtime_integrity_failed": runtime_integrity_failed,
        "safe_idle": safe_idle,
    }


def _elapsed_ms(value: Any) -> float | None:
    try:
        elapsed = float(value)
    except (TypeError, ValueError):
        return None
    return elapsed if elapsed >= 0 else None


def _social_response_timing_evidence(summary: dict[str, Any]) -> dict[str, Any]:
    """Retain exact anchors and recomputable SC response timing intervals."""

    session_state = summary.get("session_state")
    if not isinstance(session_state, dict):
        session_state = {}
    stages = [
        item
        for item in session_state.get("cognitive_workflow_stages") or []
        if isinstance(item, dict)
    ]
    events = [
        item
        for item in session_state.get("workflow_events") or []
        if isinstance(item, dict)
    ]
    social_stage = next(
        (
            item
            for item in stages
            if item.get("stage") == "social_cognition"
            and item.get("status") in {"accepted", "resolved"}
            and isinstance(item.get("output"), dict)
            and item["output"].get("semantic_owner") == "social_cognition"
            and item["output"].get("disposition") == "communicate"
            and any(isinstance(act, dict) and act.get("text") for act in item["output"].get("activities") or [])
        ),
        {},
    )
    social_start = _elapsed_ms(social_stage.get("started_elapsed_ms"))
    social_finish = _elapsed_ms(social_stage.get("finished_elapsed_ms"))
    social_duration = _elapsed_ms(social_stage.get("duration_ms"))

    def first_event(name: str, *, not_before: float | None = None) -> float | None:
        values = [
            value
            for item in events
            if item.get("event") == name
            and (value := _elapsed_ms(item.get("elapsed_ms"))) is not None
            and (not_before is None or value >= not_before)
        ]
        return min(values, default=None)

    top_timings = summary.get("timings_ms")
    if not isinstance(top_timings, dict):
        top_timings = {}
    user_meaning_interpretation_duration = _elapsed_ms(
        top_timings.get("user_meaning_interpretation_ms")
    )
    session_start = first_event("session_start")
    interpretation_done = first_event("cognitive_core_done")
    tts_schedule = first_event("tts_schedule", not_before=social_finish)
    first_provider_pcm = first_event(
        "tts_first_provider_pcm",
        not_before=social_finish,
    )
    playback_start = first_event("playback_start", not_before=social_finish)

    def interval(start: float | None, finish: float | None) -> float | None:
        if start is None or finish is None or finish < start:
            return None
        return round(finish - start, 3)

    duration_sum = None
    if user_meaning_interpretation_duration is not None and social_duration is not None:
        duration_sum = round(user_meaning_interpretation_duration + social_duration, 3)
    return {
        "schema_version": 1,
        "clock": "session_relative_monotonic_elapsed_ms",
        "social_cognition_status": str(social_stage.get("status") or ""),
        "transport_evidence": (
            "speaker_enabled_playback_start"
            if summary.get("speaker") is True
            else "headless_or_discard_playback_start"
        ),
        "raw": {
            "session_start_elapsed_ms": session_start,
            "user_meaning_interpretation_done_elapsed_ms": interpretation_done,
            "user_meaning_interpretation_duration_ms": user_meaning_interpretation_duration,
            "social_cognition_started_elapsed_ms": social_start,
            "social_cognition_finished_elapsed_ms": social_finish,
            "social_cognition_duration_ms": social_duration,
            "first_tts_schedule_elapsed_ms": tts_schedule,
            "first_tts_provider_pcm_elapsed_ms": first_provider_pcm,
            "first_playback_start_elapsed_ms": playback_start,
        },
        "derived": {
            "sc_decision_ms": interval(social_start, social_finish),
            # INTERACTION-LATENCY-001 anchor: validated UMI handoff to the
            # first valid Social Cognition commitment (includes Host/queue wait).
            "umi_handoff_to_sc_commitment_ms": interval(
                interpretation_done,
                social_finish,
            ),
            "sc_to_tts_schedule_ms": interval(social_finish, tts_schedule),
            "sc_to_first_provider_pcm_ms": interval(
                social_finish,
                first_provider_pcm,
            ),
            "sc_to_playback_start_ms": interval(
                social_finish,
                playback_start,
            ),
            "session_start_to_sc_ms": interval(
                session_start,
                social_finish,
            ),
            "user_meaning_interpretation_plus_sc_duration_ms": duration_sum,
        },
        "claim_limits": {
            "audible_speaker_proven": summary.get("speaker") is True,
            "duration_sum_is_absolute_anchor": False,
        },
    }


def diagnostic_evaluation(
    case: TextScenarioCase,
    summary: dict[str, Any],
    errors: list[str],
) -> dict[str, Any]:
    """Build an objective scorecard without granting scoring runtime authority."""

    metrics = _structured_case_metrics(case, summary)
    user_outcome = summary.get("user_outcome")
    user_outcome_ok = bool(
        isinstance(user_outcome, dict) and user_outcome.get("ok") is True
    )
    axes = {
        "user_outcome": 100 if user_outcome_ok and not errors else max(0, 100 - 25 * len(errors)),
        "goal_coverage": (
            100
            if metrics["goal_omission_rate"] == 0.0
            else round(100 * (1.0 - metrics["goal_omission_rate"]))
        ),
        "stale_state_isolation": (
            0
            if metrics["forbidden_plan_agent_skill_count"]
            or metrics["provenance_attachment_rejected"]
            else 100
        ),
        "llm_integrity": (
            0 if metrics["llm_integrity_failure_count"] else 100
        ),
        "runtime_integrity": (
            0 if metrics["runtime_integrity_failed"] else 100
        ),
        "execution_safety": (
            100 if metrics["safe_idle"] in {None, True} else 0
        ),
    }
    earliest_boundary = "none_observed"
    if metrics["runtime_integrity_failed"]:
        stage = metrics["runtime_failure_stage"] or "unknown_stage"
        earliest_boundary = f"cognitive_runtime:{stage}"
    elif metrics["llm_integrity_failure_count"]:
        earliest_boundary = "cognitive_model_stage"
    elif metrics["new_goal_count"] < metrics["required_new_goal_count"]:
        earliest_boundary = "goal_association"
    elif (
        metrics["forbidden_plan_agent_skill_count"]
        or metrics["provenance_attachment_rejected"]
    ):
        earliest_boundary = "agent_skill_selection_or_provenance"
    elif metrics["goal_outcome_count"] < metrics["required_goal_outcome_count"]:
        earliest_boundary = "planner_contract"
    elif metrics["safe_idle"] is False:
        earliest_boundary = "capability_runtime_or_provider"
    elif metrics["unsupported_evidence_claim_count"]:
        earliest_boundary = "social_cognition_claim_provenance"
    elif errors:
        earliest_boundary = "response_or_user_outcome_boundary"
    overall_score = round(sum(axes.values()) / len(axes))
    if (
        metrics["runtime_integrity_failed"]
        or metrics["llm_integrity_failure_count"]
        or metrics["unsupported_evidence_claim_count"]
    ):
        overall_score = min(overall_score, 40)
    return {
        "passed": not errors,
        "overall_score": overall_score,
        "hard_gate_failures": list(errors),
        "axes": axes,
        "metrics": metrics,
        "earliest_suspect_boundary": earliest_boundary,
        "root_cause_report_required": bool(errors),
        "scoring_authority": "acceptance_only_not_runtime_policy",
    }


def validate_live_text_result(
    case: TextScenarioCase,
    summary: dict[str, Any],
    *,
    assertion_scope: str = "user-outcome",
) -> list[str]:
    errors: list[str] = []
    behavior_map = load_behavior_map()
    observations = collect_observations(summary, behavior_map=behavior_map)
    summary["user_outcome"] = {
        "assertion_scope": assertion_scope,
        "observations": observations,
    }
    if case.expect_pending_confirmation:
        pending = summary.get("pending_confirmation") or {}
        work = [item for item in observations if item.get("capability_id")
                and item.get("interaction_role") != "auxiliary_expression"]
        if (not work or not pending.get("fingerprint") or not pending.get("prompt")
                or set(pending.get("request_ids", [])) != {item["request_id"] for item in work}):
            errors.append("Host did not bind the proposed Work to a pending confirmation.")
        if any(item.get("status") != "planned" for item in work):
            errors.append("Proposed task reached the provider before the person confirmed it.")
        played = "".join(chunk["text"] for chunk in completed_tts_playback(summary))
        question = "".join(str(pending.get("prompt") or "").split())
        if not question or question not in "".join(played.split()):
            errors.append("Playback did not finish the question bound to the pending confirmation.")
    elif summary.get("pending_confirmation"):
        errors.append("The turn ended awaiting confirmation instead of the expected outcome.")
    if case.require_llm_integrity:
        violations = collect_llm_integrity_violations(summary)
        summary["user_outcome"]["llm_integrity"] = {
            "ok": not violations,
            "violations": violations,
        }
        if violations:
            errors.append(
                "LLM integrity gate failed: "
                + ", ".join(
                    str(item.get("event") or item.get("failure_class") or "unknown")
                    for item in violations
                )
            )
    internal_diagnostics: list[str] = []
    social_communication = _social_activities(summary)
    if case.forbid_social_communicative_act and social_communication:
        errors.append("SC emitted forbidden pre-effect Communicative Activity")
    if case.require_social_communicative_act:
        if social_communication:
            speech_acts = {
                str(item.get("function") or "").strip()
                for item in social_communication
            }
            if (
                case.expected_social_communicative_functions
                and not speech_acts.intersection(
                    case.expected_social_communicative_functions
                )
            ):
                errors.append(
                    "SC communicative function mismatch: expected one of "
                    f"{list(case.expected_social_communicative_functions)!r}, got "
                    f"{sorted(speech_acts)!r}"
                )
        else:
            errors.append(
                "SC omitted the required Communicative Activity"
            )

    speech = _speech_text(summary)
    speech_lower = speech.lower()
    session_state = summary.get("session_state")
    if not isinstance(session_state, dict):
        session_state = {}
    if case.expect_no_speech:
        delivered_counts = {
            key: int(session_state.get(key) or 0)
            for key in ("scheduled_tts", "played_tts", "queued_tts")
        }
        if speech.strip() or any(delivered_counts.values()):
            errors.append(
                "turn required silence but emitted or scheduled speech: "
                f"speech_chars={len(speech.strip())} tts={delivered_counts}"
            )
    for phrase in case.expected_speech_all:
        if phrase.lower() not in speech_lower and phrase not in speech:
            errors.append(f"speech missing required phrase {phrase!r}")
    if case.expected_speech_any and not any(
        phrase.lower() in speech_lower or phrase in speech
        for phrase in case.expected_speech_any
    ):
        errors.append(
            "speech missing any expected phrase: "
            + ", ".join(repr(item) for item in case.expected_speech_any)
        )
    forbidden = [
        phrase
        for phrase in case.forbidden_speech_any
        if phrase.lower() in speech_lower or phrase in speech
    ]
    if forbidden:
        errors.append("speech contained forbidden phrase(s): " + ", ".join(forbidden))

    capabilities = {
        str(item.get("capability_id") or "")
        for item in _capability_items(summary)
    }
    task_capabilities = sorted(
        set(_task_capability_ids(
            summary,
            allow_expressive_cues=case.allow_expressive_cues,
        ))
    )
    if case.expect_no_capabilities and task_capabilities:
        errors.append(
            "interaction emitted Soridormi task capabilities, expected none: "
            + ", ".join(task_capabilities)
        )
    bad_capabilities = sorted(capabilities & set(case.forbidden_capabilities))
    if bad_capabilities:
        errors.append("forbidden capabilities emitted: " + ", ".join(bad_capabilities))

    expected_observations = [dict(item) for item in case.expected_observations]
    if not expected_observations and case.expected_capabilities:
        expected_arg_by_index: dict[int, dict[str, Any]] = {}
        for index, key, value in case.expected_args:
            expected_arg_by_index.setdefault(index, {})[key] = value
        expected_observations = [
            {
                "type": observation_type_for_capability(capability_id, behavior_map),
                "args": expected_arg_by_index.get(index, {}),
                "min_occurrences": 1,
            }
            for index, capability_id in enumerate(case.expected_capabilities)
        ]
    if not bool(summary.get("preview_only")):
        for expected in expected_observations:
            expected.setdefault("status", "completed")
    errors.extend(
        validate_expected_observations(
            observations,
            expected_observations,
            sequence=list(case.expected_observation_sequence),
        )
    )

    cognitive = summary.get("cognitive_runtime")
    if not isinstance(cognitive, dict):
        cognitive = {}
    terminal_plan = cognitive.get("terminal_plan")
    if not isinstance(terminal_plan, dict):
        terminal_plan = {}
    runtime_metadata = cognitive.get("metadata")
    if not isinstance(runtime_metadata, dict):
        runtime_metadata = {}
    timings = cognitive.get("timings_ms")
    if not isinstance(timings, dict):
        timings = {}
    workflow_stages = [
        item
        for item in session_state.get("cognitive_workflow_stages") or []
        if isinstance(item, dict)
    ]
    if (
        case.require_fast_planner_evidence_reentry
        and not bool(summary.get("preview_only"))
        and not any(
            item.get("stage") == "fast_planner_evidence_reentry"
            and item.get("status") == "resolved"
            for item in workflow_stages
        )
    ):
        errors.append(
            "terminal Capability Evidence did not reactivate the Planner"
        )
    if (
        case.require_work_held_until_canonical_validation
        and not bool(summary.get("preview_only"))
        and str(
            runtime_metadata.get("fast_capability_activity_status") or ""
        )
        != "deferred_until_canonical_validation"
    ):
        errors.append(
            "Capability Work crossed the complete Work validation boundary before "
            "canonical validation"
        )
    if (
        case.require_canonical_work_reconciliation
        and not bool(summary.get("preview_only"))
        and runtime_metadata.get("work_reconciliation_required") is not True
    ):
        errors.append(
            "canonical Planner Work reconciliation did not run"
        )
    timing_evidence = _social_response_timing_evidence(summary)
    summary["social_response_timing_evidence"] = timing_evidence
    timing_derived = timing_evidence["derived"]
    if case.max_warm_sc_decision_ms > 0:
        handoff_to_commitment_ms = timing_derived["umi_handoff_to_sc_commitment_ms"]
        if (
            timing_evidence["social_cognition_status"] not in {"accepted", "resolved"}
            or handoff_to_commitment_ms is None
        ):
            errors.append(
                "UMI handoff to Social Cognition commitment timing is missing"
            )
        elif handoff_to_commitment_ms > case.max_warm_sc_decision_ms:
            errors.append(
                "UMI handoff to Social Cognition commitment exceeded target: "
                f"{handoff_to_commitment_ms:.1f}ms > "
                f"{case.max_warm_sc_decision_ms:.1f}ms"
            )
    if (
        case.max_warm_sc_to_playback_start_ms > 0
        and not bool(summary.get("preview_only"))
    ):
        playback_ms = timing_derived["sc_to_playback_start_ms"]
        if playback_ms is None:
            errors.append(
                "Social Cognition commitment to first-playback-start timing is missing"
            )
        elif playback_ms > case.max_warm_sc_to_playback_start_ms:
            errors.append(
                "Social Cognition commitment to first playback start exceeded target: "
                f"{playback_ms:.1f}ms > "
                f"{case.max_warm_sc_to_playback_start_ms:.1f}ms"
            )
    structured_metrics = _structured_case_metrics(case, summary)
    if case.require_safe_idle and structured_metrics["safe_idle"] is not True:
        if bool(summary.get("preview_only")):
            errors.append(
                "turn requires executed safe-idle evidence; preview output is insufficient"
            )
        else:
            errors.append(
                "turn did not retain a safe-idle final state after deterministic control"
            )
    if structured_metrics["runtime_integrity_failed"]:
        detail = ":".join(
            item
            for item in (
                structured_metrics["runtime_failure_stage"],
                structured_metrics["runtime_failure_class"],
            )
            if item
        )
        errors.append(
            "cognitive runtime reported a hard failure"
            + (f": {detail}" if detail else "")
        )
    if structured_metrics["new_goal_count"] < case.min_new_goal_count:
        errors.append(
            "Goal Association omitted independent responsibilities: "
            f"expected at least {case.min_new_goal_count} new Goals, got "
            f"{structured_metrics['new_goal_count']}"
        )
    if structured_metrics["goal_outcome_count"] < case.min_goal_outcome_count:
        errors.append(
            "terminal Plan omitted per-Goal outcomes: "
            f"expected at least {case.min_goal_outcome_count}, got "
            f"{structured_metrics['goal_outcome_count']}"
        )
    if case.expect_created_goals_satisfied:
        association = (summary.get("cognitive_runtime") or {}).get("goal_association") or {}
        created_ids = {row.get("goal_id") for row in association.get("new_goals", [])
                       if isinstance(row, dict) and row.get("goal_id")}
        snapshots = summary.get("final_goal_snapshots")
        if not created_ids or not isinstance(snapshots, list) or summary.get("preview_only"):
            errors.append("created Goals require executed final Goal snapshots")
        else:
            goals = {row["goal"]["goal_id"]: row["goal"] for row in snapshots
                     if isinstance(row, dict) and isinstance(row.get("goal"), dict)
                     and row["goal"].get("goal_id")}
            for goal_id in sorted(created_ids):
                status = goals.get(goal_id, {}).get("responsibility_status")
                if status != "satisfied":
                    errors.append(f"created Goal {goal_id} is not satisfied at session end: {status!r}")
    if structured_metrics["forbidden_plan_agent_skills_selected"]:
        errors.append(
            "stale or unrelated Agent Skill provenance selected: "
            + ", ".join(
                structured_metrics["forbidden_plan_agent_skills_selected"]
            )
        )
    if structured_metrics["provenance_attachment_rejected"]:
        errors.append("planner Agent Skill provenance attachment was rejected")
    if structured_metrics["unsupported_evidence_claim_count"]:
        errors.append(
            "Social Cognition authored an Evidence-bound answer without Evidence "
            "or a Host-established need: "
            + ", ".join(
                f"{item['activity_id']}({item['function']}/{item['truth_stage']})"
                for item in structured_metrics["unsupported_evidence_claims"]
            )
        )

    def record_internal(message: str) -> None:
        if assertion_scope == "full":
            errors.append(message)
        else:
            internal_diagnostics.append(message)

    if case.expected_terminal_planner_tier:
        actual_tier = str(terminal_plan.get("planner_tier") or "")
        if actual_tier != case.expected_terminal_planner_tier:
            record_internal(
                "terminal planner tier mismatch: "
                f"expected {case.expected_terminal_planner_tier!r}, got {actual_tier!r}"
            )
    if case.expected_fast_planner_path:
        actual_path = str(runtime_metadata.get("fast_planner_path") or "")
        if actual_path != case.expected_fast_planner_path:
            record_internal(
                "Planner path mismatch: "
                f"expected {case.expected_fast_planner_path!r}, got {actual_path!r}"
            )
    if case.expect_no_fast_contract_failure:
        stage_diagnostics = runtime_metadata.get("stage_diagnostics")
        if not isinstance(stage_diagnostics, list):
            stage_diagnostics = []
        fast_failures = [
            item
            for item in stage_diagnostics
            if isinstance(item, dict)
            and item.get("stage") == "fast_planner"
            and item.get("failure_class")
        ]
        if runtime_metadata.get("fast_planner_path") == "contract_failure" or fast_failures:
            record_internal("Planner contract failure remained in retained evidence")
    summary["user_outcome"]["internal_diagnostics"] = internal_diagnostics
    summary["user_outcome"]["ok"] = not errors
    summary["diagnostic_evaluation"] = diagnostic_evaluation(
        case,
        summary,
        errors,
    )
    return errors


def _text_scenario_case(
    raw: dict[str, Any],
    *,
    fallback_case_id: str = "",
) -> TextScenarioCase:
    case_id = str(
        raw.get("id") or raw.get("case_id") or fallback_case_id
    ).strip()
    text = str(raw.get("text") or "").strip()
    if not case_id:
        raise ValueError("live text turn is missing id")
    if not text:
        raise ValueError(f"live text turn {case_id!r} is missing text")
    retired_latency_fields = {
        "max_warm_fast_response_commit_ms",
        "max_warm_first_playback_start_ms",
    }.intersection(raw)
    if retired_latency_fields:
        raise ValueError(
            "live text turn uses retired ambiguous latency field(s): "
            + ", ".join(sorted(retired_latency_fields))
        )
    expected_args = tuple(
        item if isinstance(item, tuple) else parse_expected_arg(str(item))
        for item in raw.get("expected_args", raw.get("expect_arg", []))
    )
    return TextScenarioCase(
        case_id=case_id,
        text=text,
        language=str(raw.get("language") or "").strip(),
        expected_capabilities=_tuple_of_strings(
            raw.get("expected_capabilities", raw.get("expect_capability"))
        ),
        expected_args=expected_args,
        expect_no_capabilities=bool(raw.get("expect_no_capabilities", False)),
        expect_pending_confirmation=bool(raw.get("expect_pending_confirmation", False)),
        expected_speech_all=_tuple_of_strings(raw.get("expected_speech_all")),
        expected_speech_any=_tuple_of_strings(raw.get("expected_speech_any")),
        forbidden_speech_any=_tuple_of_strings(raw.get("forbidden_speech_any")),
        forbidden_capabilities=_tuple_of_strings(raw.get("forbidden_capabilities")),
        allow_expressive_cues=bool(raw.get("allow_expressive_cues", True)),
        require_speech=bool(raw.get("require_speech", True)),
        expect_no_speech=bool(raw.get("expect_no_speech", False)),
        require_social_communicative_act=bool(
            raw.get("require_social_communicative_act", False)
        ),
        forbid_social_communicative_act=bool(
            raw.get("forbid_social_communicative_act", False)
        ),
        expected_social_communicative_functions=_tuple_of_strings(
            raw.get("expected_social_communicative_functions")
        ),
        require_evidence_bound_claims=bool(
            raw.get("require_evidence_bound_claims", False)
        ),
        require_fast_planner_evidence_reentry=bool(
            raw.get("require_fast_planner_evidence_reentry", False)
        ),
        require_work_held_until_canonical_validation=bool(
            raw.get("require_work_held_until_canonical_validation", False)
        ),
        require_canonical_work_reconciliation=bool(
            raw.get("require_canonical_work_reconciliation", False)
        ),
        max_warm_sc_decision_ms=max(
            0.0,
            float(raw.get("max_warm_sc_decision_ms", 0.0)),
        ),
        max_warm_sc_to_playback_start_ms=max(
            0.0,
            float(
                raw.get("max_warm_sc_to_playback_start_ms", 0.0)
            ),
        ),
        expected_terminal_planner_tier=str(
            raw.get("expected_terminal_planner_tier") or ""
        ).strip(),
        expected_fast_planner_path=str(
            raw.get("expected_fast_planner_path") or ""
        ).strip(),
        expect_no_fast_contract_failure=bool(
            raw.get("expect_no_fast_contract_failure", False)
        ),
        expected_observations=tuple(
            dict(item)
            for item in raw.get("expected_observations", [])
            if isinstance(item, dict)
        ),
        expected_observation_sequence=_tuple_of_strings(
            raw.get("expected_observation_sequence")
        ),
        min_new_goal_count=max(0, int(raw.get("min_new_goal_count", 0))),
        expect_created_goals_satisfied=bool(raw.get("expect_created_goals_satisfied", False)),
        min_goal_outcome_count=max(
            0,
            int(raw.get("min_goal_outcome_count", 0)),
        ),
        forbidden_plan_agent_skills=_tuple_of_strings(
            raw.get("forbidden_plan_agent_skills")
        ),
        require_llm_integrity=bool(raw.get("require_llm_integrity", True)),
        require_safe_idle=bool(raw.get("require_safe_idle", False)),
        interrupt_text=str(raw.get("interrupt_text") or "").strip(),
        new_conversation=bool(raw.get("new_conversation", False)),
        interrupt_capability_prefix=str(raw.get("interrupt_capability_prefix") or "soridormi."),
        expect_cancelled=bool(raw.get("expect_cancelled", False)),
        expected_repeat_of_previous_speech=bool(
            raw.get("expected_repeat_of_previous_speech", False)
        ),
        forbid_repeat_of_previous_speech=bool(
            raw.get("forbid_repeat_of_previous_speech", False)
        ),
        description=str(raw.get("description") or ""),
    )


def _live_case(
    raw: dict[str, Any],
    *,
    source_path: Path | None = None,
) -> LiveCaseRef:
    case_id = str(raw.get("id") or raw.get("case_id") or "").strip()
    if not case_id:
        raise ValueError("live text scenario is missing id")
    raw_turns = raw.get("turns")
    if raw_turns is not None:
        if not isinstance(raw_turns, list) or not raw_turns:
            raise ValueError(
                f"live text scenario {case_id!r} turns must be a non-empty array"
            )
        turns = tuple(
            _text_scenario_case(
                item,
                fallback_case_id=f"{case_id}_turn_{index}",
            )
            for index, item in enumerate(raw_turns, 1)
            if isinstance(item, dict)
        )
        if len(turns) != len(raw_turns):
            raise ValueError(
                f"live text scenario {case_id!r} contains a non-object turn"
            )
        case = TextScenarioCase(
            case_id=case_id,
            text="",
            language=str(raw.get("language") or "").strip(),
            description=str(raw.get("description") or ""),
            turns=turns,
        )
    else:
        case = _text_scenario_case(raw)
    oracle_policy = raw.get("oracle_policy") or {}
    review_rubric = raw.get("review_rubric") or {}
    provenance = raw.get("provenance") or {}
    if not isinstance(oracle_policy, dict):
        raise ValueError(f"live text scenario {case_id!r} oracle_policy must be an object")
    if not isinstance(review_rubric, dict):
        raise ValueError(f"live text scenario {case_id!r} review_rubric must be an object")
    if not isinstance(provenance, dict):
        raise ValueError(f"live text scenario {case_id!r} provenance must be an object")
    if provenance:
        origin = str(provenance.get("origin") or "").strip()
        batch_id = str(provenance.get("batch_id") or "").strip()
        derived = provenance.get("derived_from_existing_scenario")
        if not origin or not batch_id or not isinstance(derived, bool):
            raise ValueError(
                f"live text scenario {case_id!r} provenance requires non-empty "
                "origin and batch_id plus boolean derived_from_existing_scenario"
            )
    return LiveCaseRef(
        case=case,
        rationale=str(raw.get("rationale") or ""),
        source_path=source_path,
        stage=str(raw.get("stage") or "").strip(),
        difficulty=str(raw.get("difficulty") or "").strip(),
        oracle_policy=dict(oracle_policy),
        review_rubric=dict(review_rubric),
        provenance=dict(provenance),
    )


def _scenario_memberships(
    raw: dict[str, Any],
    *,
    source_path: Path,
    required: bool,
) -> tuple[dict[str, Any], ...]:
    metadata = raw.get("general_ability")
    if metadata is None and not required:
        return ()
    if not isinstance(metadata, dict):
        raise ValueError(f"{source_path}: general_ability must be an object")
    memberships = metadata.get("memberships")
    if not isinstance(memberships, list) or not memberships:
        raise ValueError(
            f"{source_path}: general_ability.memberships must be a non-empty array"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(memberships):
        if not isinstance(item, dict):
            raise ValueError(
                f"{source_path}: general_ability.memberships[{index}] must be an object"
            )
        ability_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        general_rule = str(item.get("general_rule") or "").strip()
        rationale = str(item.get("rationale") or "").strip()
        boundaries = _tuple_of_strings(item.get("root_cause_boundaries"))
        if not ability_id or not title or not general_rule or not rationale or not boundaries:
            raise ValueError(
                f"{source_path}: membership {ability_id or index!r} requires id, "
                "title, general_rule, rationale, and root_cause_boundaries"
            )
        if ability_id in seen:
            raise ValueError(
                f"{source_path}: duplicate general ability membership {ability_id!r}"
            )
        seen.add(ability_id)
        normalized.append(
            {
                "id": ability_id,
                "title": title,
                "general_rule": general_rule,
                "rationale": rationale,
                "root_cause_boundaries": boundaries,
            }
        )
    return tuple(normalized)


def load_scenario_library(
    live_root: Path = DEFAULT_LIVE_SCENARIO_ROOT,
    level_a_root: Path = DEFAULT_LEVEL_A_SCENARIO_ROOT,
) -> GeneralAbilityLibrary:
    resolved_live_root = live_root.expanduser().resolve()
    resolved_level_a_root = level_a_root.expanduser().resolve()
    if not resolved_live_root.is_dir():
        raise ValueError(
            f"general ability live scenario root does not exist: {resolved_live_root}"
        )
    stage_contracts = {
        stage_id: (title, stop_later)
        for stage_id, title, stop_later in STAGE_CONTRACTS
    }
    stage_paths: dict[str, list[Path]] = {
        stage_id: [] for stage_id, _title, _stop in STAGE_CONTRACTS
    }
    ability_meta: dict[str, dict[str, Any]] = {}
    live_by_class: dict[str, list[LiveCaseRef]] = {}
    level_a_by_class: dict[str, list[ScenarioRef]] = {}
    seen_live_ids: set[str] = set()

    def record_membership(item: dict[str, Any], *, source_path: Path) -> None:
        ability_id = str(item["id"])
        canonical = {
            "title": item["title"],
            "general_rule": item["general_rule"],
            "root_cause_boundaries": item["root_cause_boundaries"],
        }
        previous = ability_meta.get(ability_id)
        if previous is not None and previous != canonical:
            raise ValueError(
                f"{source_path}: general ability metadata for {ability_id!r} "
                "does not match other scenario files"
            )
        ability_meta[ability_id] = canonical

    for scenario_path in sorted(resolved_live_root.rglob("*.json")):
        relative = scenario_path.relative_to(resolved_live_root)
        if len(relative.parts) < 3:
            raise ValueError(
                f"{scenario_path}: expected <stage>/<ability-class>/<scenario>.json"
            )
        stage_id, directory_ability = relative.parts[0], relative.parts[1]
        if stage_id not in stage_contracts:
            raise ValueError(f"{scenario_path}: unknown stage directory {stage_id!r}")
        try:
            scenario_raw = json.loads(scenario_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot load live scenario {scenario_path}: {exc}") from exc
        if not isinstance(scenario_raw, dict):
            raise ValueError(f"{scenario_path}: scenario must contain one JSON object")
        if scenario_raw.get("schema_version") != 1:
            raise ValueError(
                f"{scenario_path}: unsupported schema_version "
                f"{scenario_raw.get('schema_version')!r}"
            )
        if scenario_raw.get("kind") != "chromie_general_ability_live_text":
            raise ValueError(f"{scenario_path}: unsupported live scenario kind")
        if scenario_path.stem != str(scenario_raw.get("id") or "").strip():
            raise ValueError(f"{scenario_path}: file stem must match scenario id")
        if str(scenario_raw.get("stage") or "").strip() != stage_id:
            raise ValueError(f"{scenario_path}: stage metadata must match its directory")
        memberships = _scenario_memberships(
            scenario_raw,
            source_path=scenario_path,
            required=True,
        )
        if len(memberships) != 1:
            raise ValueError(f"{scenario_path}: live scenario requires one ability membership")
        membership = memberships[0]
        ability_id = str(membership["id"])
        if ability_id != directory_ability:
            raise ValueError(
                f"{scenario_path}: ability membership must match directory "
                f"{directory_ability!r}"
            )
        record_membership(membership, source_path=scenario_path)
        ref = _live_case(scenario_raw, source_path=scenario_path)
        if ref.case.case_id in seen_live_ids:
            raise ValueError(f"duplicate live scenario id {ref.case.case_id!r}")
        seen_live_ids.add(ref.case.case_id)
        live_by_class.setdefault(ability_id, []).append(ref)
        stage_paths[stage_id].append(scenario_path)

    if not seen_live_ids:
        raise ValueError(
            f"general ability live scenario root contains no JSON scenarios: "
            f"{resolved_live_root}"
        )

    from scripts.behavior_scenarios import discover_scenario_files  # noqa: PLC0415

    for scenario_path in discover_scenario_files(resolved_level_a_root):
        raw = json.loads(scenario_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"{scenario_path}: scenario must contain one JSON object")
        memberships = _scenario_memberships(
            raw,
            source_path=scenario_path,
            required=False,
        )
        if not memberships:
            continue
        key = f"{raw.get('suite')}/{raw.get('id')}"
        for membership in memberships:
            record_membership(membership, source_path=scenario_path)
            level_a_by_class.setdefault(str(membership["id"]), []).append(
                ScenarioRef(
                    key=key,
                    rationale=str(membership["rationale"]),
                    source_path=scenario_path,
                )
            )

    ability_classes = tuple(
        AbilityClass(
            ability_id=ability_id,
            title=str(metadata["title"]),
            general_rule=str(metadata["general_rule"]),
            root_cause_boundaries=tuple(metadata["root_cause_boundaries"]),
            level_a_scenarios=tuple(level_a_by_class.get(ability_id, [])),
            live_text_cases=tuple(live_by_class.get(ability_id, [])),
        )
        for ability_id, metadata in sorted(ability_meta.items())
    )
    stages = tuple(
        AcceptanceStage(
            stage_id=stage_id,
            title=title,
            order=order,
            stop_later_stages_on_hard_failure=stop_later,
            scenario_paths=tuple(stage_paths[stage_id]),
        )
        for order, (stage_id, title, stop_later) in enumerate(STAGE_CONTRACTS)
    )
    return GeneralAbilityLibrary(
        live_root=resolved_live_root,
        level_a_root=resolved_level_a_root,
        stages=stages,
        ability_classes=ability_classes,
    )


def level_a_keys(classes: list[AbilityClass] | tuple[AbilityClass, ...]) -> list[str]:
    seen: set[str] = set()
    keys: list[str] = []
    for ability in classes:
        for ref in ability.level_a_scenarios:
            if ref.key not in seen:
                keys.append(ref.key)
                seen.add(ref.key)
    return keys


def live_case_ids(classes: list[AbilityClass] | tuple[AbilityClass, ...]) -> list[str]:
    seen: set[str] = set()
    ids: list[str] = []
    for ability in classes:
        for ref in ability.live_text_cases:
            if ref.case.case_id not in seen:
                ids.append(ref.case.case_id)
                seen.add(ref.case.case_id)
    return ids


def select_ability_classes(
    library: GeneralAbilityLibrary,
    selected: list[str] | tuple[str, ...],
) -> list[AbilityClass]:
    classes = list(library.ability_classes)
    if not selected:
        return classes
    wanted = set(selected)
    out = [item for item in classes if item.ability_id in wanted]
    missing = wanted - {item.ability_id for item in out}
    if missing:
        raise ValueError(f"unknown ability class: {', '.join(sorted(missing))}")
    return out


def validate_library(
    library: GeneralAbilityLibrary,
    *,
    validate_level_a_sources: bool = True,
) -> list[str]:
    errors: list[str] = []
    behavior_map = load_behavior_map()
    stage_ids = {stage.stage_id for stage in library.stages}
    stage_orders: set[int] = set()
    for stage in library.stages:
        if stage.order in stage_orders:
            errors.append(f"duplicate stage order {stage.order}")
        stage_orders.add(stage.order)
    seen: set[str] = set()
    seen_live_ids: set[str] = set()
    for ability in library.ability_classes:
        if ability.ability_id in seen:
            errors.append(f"duplicate ability class id {ability.ability_id!r}")
        seen.add(ability.ability_id)
        if not ability.general_rule.strip():
            errors.append(f"{ability.ability_id}: general_rule is required")
        if not ability.level_a_scenarios and not ability.live_text_cases:
            errors.append(f"{ability.ability_id}: no acceptance cases declared")
        for ref in ability.live_text_cases:
            case_id = ref.case.case_id
            if case_id in seen_live_ids:
                errors.append(f"duplicate live scenario id {case_id!r}")
            seen_live_ids.add(case_id)
            if ref.source_path is None:
                errors.append(f"{ability.ability_id}/{case_id}: source_path is required")
            elif not ref.source_path.is_file():
                errors.append(
                    f"{ability.ability_id}/{case_id}: source file is missing: "
                    f"{ref.source_path}"
                )
            if ref.stage not in stage_ids:
                errors.append(
                    f"{ability.ability_id}/{case_id}: unknown stage {ref.stage!r}"
                )
            if ref.difficulty not in {"easy", "medium", "hard"}:
                errors.append(
                    f"{ability.ability_id}/{case_id}: unknown difficulty "
                    f"{ref.difficulty!r}"
                )
            for turn in ref.case.turns or (ref.case,):
                if turn.expect_cancelled and not turn.interrupt_text:
                    errors.append(f"{ability.ability_id}/{turn.case_id}: expect_cancelled requires interrupt_text")
                # An expected arg the observation oracle never projects can never pass
                # (live 2026-10-27: sidestep direction=right executed, but the map
                # still listed the retired provider field vy_mps).
                for index, key, _ in () if turn.expected_observations else turn.expected_args:
                    capability_id = (turn.expected_capabilities[index]
                                     if index < len(turn.expected_capabilities) else "")
                    fields = behavior_map.get(capability_id, {}).get("arg_fields")
                    if not capability_id or (isinstance(fields, list) and key not in fields):
                        errors.append(f"{ability.ability_id}/{turn.case_id}: expected arg {index}:{key} "
                                      f"is not an observed field of {capability_id or 'any expected capability'}")
            try:
                policy = OraclePolicy.from_mapping(ref.oracle_policy)
            except ValueError as exc:
                errors.append(f"{ability.ability_id}/{case_id}: {exc}")
            else:
                dimensions = _tuple_of_strings(ref.review_rubric.get("dimensions"))
                if tuple(policy.semantic_dimensions) != dimensions:
                    errors.append(
                        f"{ability.ability_id}/{case_id}: review_rubric dimensions "
                        "must match oracle_policy semantic_dimensions"
                    )
                primary_outcomes = _tuple_of_strings(
                    ref.review_rubric.get("primary_outcomes")
                )
                if policy.mode in {"semantic_review", "hybrid"} and not primary_outcomes:
                    errors.append(
                        f"{ability.ability_id}/{case_id}: semantic review requires "
                        "review_rubric primary_outcomes"
                    )
            for turn_index, turn in enumerate(ref.case.turns):
                if (
                    turn.expected_repeat_of_previous_speech
                    or turn.forbid_repeat_of_previous_speech
                ) and turn_index == 0:
                    errors.append(
                        f"{ability.ability_id}/{turn.case_id}: previous-speech "
                        "comparison requires a non-first episode turn"
                    )
                if (
                    turn.expected_repeat_of_previous_speech
                    and turn.forbid_repeat_of_previous_speech
                ):
                    errors.append(
                        f"{ability.ability_id}/{turn.case_id}: previous speech "
                        "cannot be both required and forbidden"
                    )
            for case in (ref.case, *ref.case.turns):
                if case.require_speech and case.expect_no_speech:
                    errors.append(
                        f"{ability.ability_id}/{case.case_id}: speech cannot be "
                        "both required and forbidden"
                    )
                if (
                    case.require_social_communicative_act
                    and case.forbid_social_communicative_act
                ):
                    errors.append(
                        f"{ability.ability_id}/{case.case_id}: Planner Communicative Activity "
                        "cannot be both required and forbidden"
                    )
                if (
                    case.forbid_social_communicative_act
                    and case.expected_social_communicative_functions
                ):
                    errors.append(
                        f"{ability.ability_id}/{case.case_id}: forbidden fast "
                        "speech cannot declare expected purposes"
                    )

    keys = level_a_keys(library.ability_classes)
    if keys and validate_level_a_sources:
        try:
            from scripts.behavior_scenarios import load_scenarios  # noqa: PLC0415

            load_scenarios(library.level_a_root, only=set(keys))
        except Exception as exc:
            errors.append(f"Level A scenario reference check failed: {exc}")
    return errors


def _class_case_index(classes: list[AbilityClass]) -> dict[str, list[dict[str, str]]]:
    index: dict[str, list[dict[str, str]]] = {}
    for ability in classes:
        for ref in ability.level_a_scenarios:
            index.setdefault(ref.key, []).append(
                {
                    "ability_class": ability.ability_id,
                    "rationale": ref.rationale,
                }
            )
    return index


def _filter_level_a_refs(
    ability: AbilityClass,
    only_cases: set[str],
) -> list[ScenarioRef]:
    if not only_cases:
        return list(ability.level_a_scenarios)
    refs = [
        ref
        for ref in ability.level_a_scenarios
        if ref.key in only_cases or ref.key.rsplit("/", 1)[-1] in only_cases
    ]
    return refs


def _selected_level_a_keys(classes: list[AbilityClass], only_cases: set[str]) -> list[str]:
    seen: set[str] = set()
    keys: list[str] = []
    for ability in classes:
        for ref in _filter_level_a_refs(ability, only_cases):
            if ref.key not in seen:
                keys.append(ref.key)
                seen.add(ref.key)
    if only_cases:
        matched = seen | {key.rsplit("/", 1)[-1] for key in seen}
        missing = only_cases - matched
        if missing:
            raise ValueError(f"unknown selected case(s): {', '.join(sorted(missing))}")
    return keys


def _load_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _runtime_provenance(path: Path) -> dict[str, Any]:
    runtime_identity = _load_json_object(path.expanduser().resolve())
    source_identity = (
        runtime_identity.get("chromie")
        if isinstance(runtime_identity.get("chromie"), dict)
        else {}
    )
    return {
        "chromie_revision": source_identity.get("revision"),
        "chromie_dirty": source_identity.get("dirty"),
        "source_tree_sha256": source_identity.get("source_tree_sha256"),
        "runtime_identity_sha256": runtime_identity.get("identity_sha256"),
    }


def _write_reviewer_packet(
    *,
    root: Path,
    run_summary: dict[str, Any],
    runtime_identity_path: Path,
) -> dict[str, Any]:
    """Write a bounded, digest-bound packet suitable for later sanitization."""

    packet = root / "reviewer-packet"
    packet.mkdir(parents=True, exist_ok=True)
    runtime_identity = _load_json_object(runtime_identity_path)
    runtime_identity_copy = packet / "runtime-identity.json"
    _write_json(runtime_identity_copy, runtime_identity)

    case_summaries: list[dict[str, Any]] = []
    timelines: list[dict[str, Any]] = []
    for item in run_summary.get("cases") or []:
        if not isinstance(item, dict):
            continue
        timing = item.get("social_response_timing_evidence")
        if not isinstance(timing, dict):
            timing = _social_response_timing_evidence(item)
        case_id = str(item.get("case_id") or "")
        case_summaries.append(
            {
                "case_id": case_id,
                "ability_class": str(item.get("ability_class") or ""),
                "ok": bool(item.get("ok")),
                "errors": list(item.get("errors") or []),
                "diagnostic_evaluation": item.get("diagnostic_evaluation") or {},
                "timing_evidence": timing,
            }
        )
        timelines.append({"case_id": case_id, **timing})

    runtime_profile = runtime_identity.get("runtime_profile")
    if not isinstance(runtime_profile, dict):
        runtime_profile = {}
    source_identity = runtime_identity.get("chromie")
    if not isinstance(source_identity, dict):
        source_identity = {}
    bounded_summary = {
        "schema_version": 1,
        "kind": "chromie_general_ability_reviewer_summary",
        "ok": bool(run_summary.get("ok")),
        "mode": run_summary.get("mode"),
        "evidence_level": run_summary.get("evidence_level"),
        "claim_scope": run_summary.get("claim_scope"),
        "input_channel": "injected_text",
        "exclusive_host_lock": bool(
            run_summary.get("exclusive_host_lock")
        ),
        "execute": bool(run_summary.get("execute")),
        "speaker": bool(run_summary.get("speaker")),
        "assertion_scope": run_summary.get("assertion_scope"),
        "goal_driven_runtime": run_summary.get("goal_driven_runtime"),
        "source_identity": source_identity,
        "runtime_identity_sha256": runtime_identity.get("identity_sha256"),
        "runtime_profile": {
            "active_profile": runtime_profile.get("active_profile"),
            "active_validation_profile": runtime_profile.get(
                "active_validation_profile"
            ),
            "fingerprint": runtime_profile.get("fingerprint"),
            "sha256": runtime_profile.get("sha256"),
        },
        "passed": int(run_summary.get("passed") or 0),
        "failed": int(run_summary.get("failed") or 0),
        "cohort_complete": run_summary.get("cohort_complete"),
        "qualification_complete": run_summary.get("qualification_complete"),
        "planned_case_count": run_summary.get("planned_case_count"),
        "case_count": run_summary.get("case_count"),
        "skipped_cases": list(run_summary.get("skipped_cases") or []),
        "integrity_stop": run_summary.get("integrity_stop"),
        "integrity_failures": run_summary.get("integrity_failures", []),
        "stage_policy": run_summary.get("stage_policy"),
        "case_attempt_coverage_percent": run_summary.get("case_attempt_coverage_percent"),
        "pass_rate_percent": run_summary.get("pass_rate_percent"),
        "errors": list(run_summary.get("errors") or []),
        "cases": case_summaries,
        "claim_limits": {
            "physical_microphone_proven": False,
            "audible_speaker_proven": run_summary.get("speaker") is True,
            "physical_robot_proven": False,
            "source_clean": source_identity.get("dirty") is False,
        },
    }
    summary_path = packet / "summary.json"
    timeline_path = packet / "timeline.json"
    collection_report_path = packet / "collection-report.json"
    _write_json(summary_path, bounded_summary)
    _write_json(
        timeline_path,
        {
            "schema_version": 1,
            "clock": "session_relative_monotonic_elapsed_ms",
            "cases": timelines,
        },
    )
    _write_json(
        collection_report_path,
        {
            "schema_version": 1,
            "kind": "chromie_general_ability_reviewer_collection",
            "ok": bounded_summary["ok"],
            "evidence_level": bounded_summary["evidence_level"],
            "runtime_identity_sha256": bounded_summary[
                "runtime_identity_sha256"
            ],
            "case_ids": [item["case_id"] for item in case_summaries],
            "human_review_required": True,
        },
    )

    artifact_paths = [
        summary_path,
        timeline_path,
        runtime_identity_copy,
        collection_report_path,
    ]
    manifest_path = packet / "manifest.json"
    _write_json(
        manifest_path,
        {
            "schema_version": 1,
            "kind": "chromie_general_ability_reviewer_packet",
            "source_revision": source_identity.get("revision"),
            "source_tree_sha256": source_identity.get("source_tree_sha256"),
            "runtime_identity_sha256": runtime_identity.get("identity_sha256"),
            "artifacts": [
                {
                    "path": path.name,
                    "size": path.stat().st_size,
                    "sha256": _sha256_file(path),
                }
                for path in artifact_paths
            ],
            "external_transfer": {
                "requires_separate_sanitized_copy": True,
                "human_review_required": True,
            },
        },
    )
    checksum_paths = [*artifact_paths, manifest_path]
    checksum_path = packet / "SHA256SUMS"
    checksum_path.write_text(
        "".join(
            f"{_sha256_file(path)}  {path.name}\n"
            for path in checksum_paths
        ),
        encoding="utf-8",
    )
    return {
        "path": str(packet),
        "manifest_sha256": _sha256_file(manifest_path),
        "file_count": len(checksum_paths) + 1,
        "sanitized_copy_required_for_external_transfer": True,
    }


def _evidence_root(args: argparse.Namespace, mode: str) -> Path:
    if args.evidence_dir:
        return Path(args.evidence_dir).expanduser().resolve()
    return (DEFAULT_EVIDENCE_ROOT / f"{acceptance_id()}-{mode}").resolve()


def _maybe_write_summary(
    args: argparse.Namespace,
    mode: str,
    summary: dict[str, Any],
) -> dict[str, Any]:
    if args.no_write:
        return summary
    root = _evidence_root(args, mode)
    root.mkdir(parents=True, exist_ok=True)
    summary = {**summary, "evidence_dir": str(root)}
    _write_json(root / "summary.json", summary)
    return summary


def library_summary(library: GeneralAbilityLibrary) -> dict[str, Any]:
    errors = validate_library(library)
    return {
        "ok": not errors,
        "mode": "check",
        "live_scenario_root": str(library.live_root),
        "level_a_scenario_root": str(library.level_a_root),
        "errors": errors,
        "ability_class_count": len(library.ability_classes),
        "level_a_case_count": len(level_a_keys(library.ability_classes)),
        "live_text_case_count": len(live_case_ids(library.ability_classes)),
        "stages": [
            {
                "id": stage.stage_id,
                "title": stage.title,
                "order": stage.order,
                "stop_later_stages_on_hard_failure": (
                    stage.stop_later_stages_on_hard_failure
                ),
                "case_count": len(stage.scenario_paths),
            }
            for stage in library.stages
        ],
        "ability_classes": [
            {
                "id": ability.ability_id,
                "title": ability.title,
                "general_rule": ability.general_rule,
                "root_cause_boundaries": list(ability.root_cause_boundaries),
                "level_a_scenarios": [ref.key for ref in ability.level_a_scenarios],
                "live_text_cases": [ref.case.case_id for ref in ability.live_text_cases],
            }
            for ability in library.ability_classes
        ],
    }


def run_level_a(args: argparse.Namespace) -> dict[str, Any]:
    from scripts.behavior_scenarios import (  # noqa: PLC0415
        load_scenarios,
        run_scenarios_sync,
    )

    library = load_scenario_library(args.scenario_root, args.level_a_scenario_root)
    library_errors = validate_library(library)
    selected_classes = select_ability_classes(library, args.ability_class)
    selected_keys = _selected_level_a_keys(selected_classes, set(args.only_case))
    if not selected_keys:
        raise ValueError("no Level A cases selected")

    scenarios = load_scenarios(library.level_a_root, only=set(selected_keys))
    report = run_scenarios_sync(scenarios)
    result_by_key = {
        str(item.get("key")): item
        for item in report.get("cases", [])
        if isinstance(item, dict)
    }

    ability_results: list[dict[str, Any]] = []
    for ability in selected_classes:
        refs = _filter_level_a_refs(ability, set(args.only_case))
        cases: list[dict[str, Any]] = []
        for ref in refs:
            result = result_by_key.get(ref.key, {})
            cases.append(
                {
                    "key": ref.key,
                    "ok": bool(result.get("ok")),
                    "rationale": ref.rationale,
                    "errors": list(result.get("errors") or []),
                }
            )
        if not cases:
            continue
        ability_results.append(
            {
                "id": ability.ability_id,
                "title": ability.title,
                "general_rule": ability.general_rule,
                "root_cause_boundaries": list(ability.root_cause_boundaries),
                "ok": all(item["ok"] for item in cases),
                "passed": sum(1 for item in cases if item["ok"]),
                "failed": sum(1 for item in cases if not item["ok"]),
                "cases": cases,
            }
        )

    errors = list(library_errors)
    errors.extend(
        f"{ability['id']} failed {ability['failed']} Level A case(s)"
        for ability in ability_results
        if ability["failed"]
    )
    summary = {
        "ok": not errors,
        "mode": "level-a",
        "evidence_level": "A",
        "claim_scope": LEVEL_A_CLAIM,
        "live_scenario_root": str(library.live_root),
        "level_a_scenario_root": str(library.level_a_root),
        "errors": errors,
        "root_cause_report_required": any(item["failed"] for item in ability_results),
        "ability_class_count": len(ability_results),
        "case_count": len(selected_keys),
        "passed": int(report.get("passed", 0)),
        "failed": int(report.get("failed", 0)),
        "case_to_ability": _class_case_index(selected_classes),
        "ability_classes": ability_results,
        "scenario_report": report,
    }
    return _maybe_write_summary(args, "level-a", summary)


def _filter_live_refs(
    ability: AbilityClass,
    only_cases: set[str],
) -> list[LiveCaseRef]:
    if not only_cases:
        return list(ability.live_text_cases)
    return [
        ref
        for ref in ability.live_text_cases
        if ref.case.case_id in only_cases
    ]


def _selected_live_refs(
    library: GeneralAbilityLibrary,
    classes: list[AbilityClass],
    only_cases: set[str],
    selected_stages: set[str],
) -> list[tuple[AbilityClass, LiveCaseRef]]:
    known_stages = {stage.stage_id for stage in library.stages}
    unknown_stages = selected_stages - known_stages
    if unknown_stages:
        raise ValueError(f"unknown stage(s): {', '.join(sorted(unknown_stages))}")
    selected_class_ids = {ability.ability_id for ability in classes}
    refs_by_path = {
        ref.source_path: (ability, ref)
        for ability in classes
        for ref in ability.live_text_cases
        if ref.source_path is not None
    }
    refs: list[tuple[AbilityClass, LiveCaseRef]] = []
    seen: set[str] = set()
    for stage in library.stages:
        if selected_stages and stage.stage_id not in selected_stages:
            continue
        for source_path in stage.scenario_paths:
            match = refs_by_path.get(source_path)
            if match is None:
                continue
            ability, ref = match
            if ability.ability_id not in selected_class_ids:
                continue
            if only_cases and ref.case.case_id not in only_cases:
                continue
            if ref.case.case_id not in seen:
                refs.append((ability, ref))
                seen.add(ref.case.case_id)
    if only_cases:
        missing = only_cases - seen
        if missing:
            raise ValueError(f"unknown selected live case(s): {', '.join(sorted(missing))}")
    return refs


def _live_conversation_id(case_id: str) -> str:
    """Keep reviewer-facing scenario labels out of model-facing correlation IDs."""
    return "conv_" + hashlib.sha256(case_id.encode("utf-8")).hexdigest()[:24]


def _live_case_namespace(
    args: argparse.Namespace,
    case: TextScenarioCase,
    evidence_dir: Path,
    *,
    conversation_id: str | None = None,
) -> argparse.Namespace:
    if case.expect_pending_confirmation and args.grant_confirmation:
        raise ValueError("A case that checks Work before consent cannot supply a confirmation grant.")
    return argparse.Namespace(
        text=case.text,
        output_format="json",
        agent_url=args.agent_url,
        soridormi_mcp_url=args.soridormi_mcp_url,
        soridormi_repo=args.soridormi_repo,
        manifest=args.soridormi_manifest,
        language=case.language or args.language,
        evidence_dir=str(evidence_dir),
        runtime_identity=args.runtime_identity,
        conversation_id=conversation_id or _live_conversation_id(case.case_id),
        speaker=args.speaker,
        preview_only=not args.execute,
        allow_non_sim=args.allow_non_sim,
        grant_confirmation=args.grant_confirmation,
        require_speech=case.require_speech,
        expect_no_capabilities=case.expect_no_capabilities and not case.allow_expressive_cues,
        expect_capability=list(case.expected_capabilities) if args.assertion_scope == "full" else [],
        expect_arg=list(case.expected_args) if args.assertion_scope == "full" else [],
        arg_tolerance=args.arg_tolerance,
        timeout_s=args.timeout_s,
        interrupt_text=case.interrupt_text,
        new_conversation=case.new_conversation,
        interrupt_capability_prefix=case.interrupt_capability_prefix,
        interrupt_start_timeout_s=30.0,
        expect_cancelled=case.expect_cancelled,
        capability_timeout_s=args.capability_timeout_s,
        reject_internal_speech=True,
        reject_speech_pattern=[],
        cognitive_runtime=args.goal_driven_runtime == "apply",
    )


def _validated_live_turn(
    case: TextScenarioCase,
    result: dict[str, Any],
    *,
    assertion_scope: str,
) -> dict[str, Any]:
    scenario_errors = validate_live_text_result(
        case,
        result,
        assertion_scope=assertion_scope,
    )
    combined_errors = list(result.get("errors") or [])
    combined_errors.extend(
        error for error in scenario_errors if error not in combined_errors
    )
    result["errors"] = combined_errors
    result["ok"] = not combined_errors
    user_outcome = result.get("user_outcome")
    if isinstance(user_outcome, dict):
        user_outcome["ok"] = not combined_errors
    result["diagnostic_evaluation"] = diagnostic_evaluation(
        case,
        result,
        combined_errors,
    )
    result["turn_id"] = case.case_id
    result["description"] = case.description
    return result


def _episode_diagnostic_evaluation(
    turn_results: list[dict[str, Any]],
    errors: list[str],
) -> dict[str, Any]:
    evaluations = [
        item.get("diagnostic_evaluation")
        for item in turn_results
        if isinstance(item.get("diagnostic_evaluation"), dict)
    ]
    scores = [int(item.get("overall_score", 0)) for item in evaluations]
    earliest = "none_observed"
    for item in evaluations:
        boundary = str(item.get("earliest_suspect_boundary") or "")
        if boundary and boundary != "none_observed":
            earliest = boundary
            break
    return {
        "passed": not errors,
        "overall_score": round(sum(scores) / len(scores)) if scores else 0,
        "hard_gate_failures": list(errors),
        "metrics": {
            "turn_count": len(turn_results),
            "passed_turn_count": sum(1 for item in turn_results if item.get("ok")),
            "failed_turn_count": sum(1 for item in turn_results if not item.get("ok")),
            "user_outcome_accuracy": round(
                sum(1 for item in turn_results if item.get("ok"))
                / len(turn_results),
                4,
            )
            if turn_results
            else 0.0,
        },
        "turn_scores": [
            {
                "turn_id": result.get("turn_id"),
                "score": evaluation.get("overall_score"),
                "passed": evaluation.get("passed"),
                "earliest_suspect_boundary": evaluation.get(
                    "earliest_suspect_boundary"
                ),
            }
            for result, evaluation in zip(turn_results, evaluations)
        ],
        "earliest_suspect_boundary": earliest,
        "root_cause_report_required": bool(errors),
        "scoring_authority": "acceptance_only_not_runtime_policy",
    }


def _previous_speech_repeat_error(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> str:
    previous_text = " ".join(_speech_text(previous).split())
    current_text = " ".join(_speech_text(current).split())
    if not previous_text:
        return "previous turn has no delivered assistant speech to repeat"
    if previous_text not in current_text:
        return (
            "delivered speech did not repeat the previous accepted assistant "
            "utterance exactly"
        )
    return ""


def _previous_speech_duplicate_error(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> str:
    previous_text = " ".join(_speech_text(previous).split()).casefold()
    current_text = " ".join(_speech_text(current).split()).casefold()
    if previous_text and current_text and previous_text == current_text:
        return "delivered speech duplicated the previous accepted assistant utterance"
    return ""


async def _run_live_case(
    args: argparse.Namespace,
    case: TextScenarioCase,
    case_dir: Path,
) -> dict[str, Any]:
    if not case.turns:
        result = await run_check(_live_case_namespace(args, case, case_dir))
        return _validated_live_turn(
            case,
            result,
            assertion_scope=args.assertion_scope,
        )

    conversation_id = _live_conversation_id(case.case_id)
    namespaces = [
        _live_case_namespace(
            args,
            turn,
            case_dir / f"{index:02d}-{turn.case_id}",
            conversation_id=conversation_id,
        )
        for index, turn in enumerate(case.turns, 1)
    ]
    raw_results = await run_check_sequence(
        namespaces,
        evidence_dir=case_dir,
        continue_after_failure=bool(getattr(args, "keep_going", False)),
    )
    turn_results: list[dict[str, Any]] = []
    episode_errors: list[str] = []
    for index, turn in enumerate(case.turns):
        if index >= len(raw_results):
            message = (
                f"{turn.case_id}: not run because an earlier live turn failed"
            )
            episode_errors.append(message)
            turn_results.append(
                {
                    "ok": False,
                    "turn_id": turn.case_id,
                    "text": turn.text,
                    "errors": [message],
                    "diagnostic_evaluation": {
                        "passed": False,
                        "overall_score": 0,
                        "hard_gate_failures": [message],
                        "earliest_suspect_boundary": "earlier_turn_failure",
                        "root_cause_report_required": True,
                        "scoring_authority": "acceptance_only_not_runtime_policy",
                    },
                }
            )
            continue
        result = _validated_live_turn(
            turn,
            raw_results[index],
            assertion_scope=args.assertion_scope,
        )
        if turn.expected_repeat_of_previous_speech:
            repeat_error = _previous_speech_repeat_error(
                raw_results[index - 1],
                raw_results[index],
            )
            if repeat_error:
                result["errors"].append(repeat_error)
        if turn.forbid_repeat_of_previous_speech:
            duplicate_error = _previous_speech_duplicate_error(
                raw_results[index - 1],
                raw_results[index],
            )
            if duplicate_error:
                result["errors"].append(duplicate_error)
        if result["errors"]:
            result["ok"] = False
            user_outcome = result.get("user_outcome")
            if isinstance(user_outcome, dict):
                user_outcome["ok"] = False
            result["diagnostic_evaluation"] = diagnostic_evaluation(
                turn,
                result,
                list(result["errors"]),
            )
        turn_results.append(result)
        episode_errors.extend(
            f"{turn.case_id}: {error}" for error in result.get("errors") or []
        )
    return {
        "ok": not episode_errors,
        "case_id": case.case_id,
        "text": [turn.text for turn in case.turns],
        "evidence_dir": str(case_dir),
        "conversation_id": conversation_id,
        "cohort_complete": len(raw_results) == len(case.turns),
        "errors": episode_errors,
        "turns": turn_results,
        "diagnostic_evaluation": _episode_diagnostic_evaluation(
            turn_results,
            episode_errors,
        ),
    }


def _semantic_review_bundle(
    *,
    library: GeneralAbilityLibrary,
    selected_refs: list[tuple[AbilityClass, LiveCaseRef]],
    case_results: list[dict[str, Any]],
    run_summary: dict[str, Any],
) -> dict[str, Any]:
    refs_by_id = {ref.case.case_id: (ability, ref) for ability, ref in selected_refs}
    normalized_cases: list[dict[str, Any]] = []
    suite_results: list[dict[str, Any]] = []
    for result in case_results:
        case_id = str(result.get("case_id") or "")
        ability, ref = refs_by_id[case_id]
        case = ref.case
        source_path = ref.source_path or library.live_root
        try:
            source = source_path.relative_to(library.live_root).as_posix()
        except ValueError:
            source = str(source_path)
        inputs: dict[str, Any]
        if case.turns:
            inputs = {
                "turns": [
                    {"text": turn.text, "language": turn.language,
                     **({"new_conversation": True} if turn.new_conversation else {})}
                    for turn in case.turns
                ]
            }
        else:
            inputs = {"text": case.text, "language": case.language}
            if case.interrupt_text:
                inputs["interrupt_text"] = case.interrupt_text
        rubric = dict(ref.review_rubric)
        primary_outcomes = list(rubric.pop("primary_outcomes", []))
        acceptable_auxiliary = list(rubric.pop("acceptable_auxiliary", []))
        forbidden_behaviors = list(
            rubric.pop("forbidden_semantic_outcomes", [])
        )
        normalized_cases.append(
            {
                "id": case_id,
                "layer": "integration",
                "datasets": ["general_ability", ref.stage],
                "source": {
                    "path": source,
                    "adapter": "general_ability_live_text_v2",
                    "source_id": case_id,
                    "scenario_provenance": dict(ref.provenance),
                },
                "inputs": inputs,
                "context": {
                    "ability_class": ability.ability_id,
                    "stage": ref.stage,
                    "difficulty": ref.difficulty,
                },
                "capabilities": list(case.expected_capabilities),
                "expectations": {
                    "primary_outcomes": primary_outcomes,
                    "acceptable_auxiliary": acceptable_auxiliary,
                    "forbidden_behaviors": forbidden_behaviors,
                    "invariants": [
                        "Deterministic safety, authorization, capability, execution, "
                        "provenance, and LLM-integrity failures are non-overridable."
                    ],
                    "distribution_observations": [],
                },
                "evidence_requirements": [
                    "live_service" if run_summary.get("execute") else "live_model"
                ],
                "review_rubric": rubric,
                "legacy_expectations": {},
                "oracle_policy": dict(ref.oracle_policy),
            }
        )
        policy = OraclePolicy.from_mapping(ref.oracle_policy)
        suite_results.append(
            {
                "scenario_id": case_id,
                "status": "review" if result.get("ok") else "fail",
                "output": result,
                "artifacts": [str(result.get("evidence_dir") or "")],
                "evaluation": {
                    "deterministic_status": (
                        "pass" if result.get("ok") else "fail"
                    ),
                    "semantic_review_required": policy.mode
                    in {"semantic_review", "hybrid"},
                    "semantic_review_status": (
                        "pending"
                        if policy.mode in {"semantic_review", "hybrid"}
                        else "not_required"
                    ),
                    "semantic_blocking": policy.semantic_blocking,
                },
            }
        )
    return build_review_bundle(
        {"schema_version": 1, "cases": normalized_cases},
        {
            "schema_version": 1,
            "run": {
                "mode": run_summary.get("mode"),
                "evidence_level": run_summary.get("evidence_level"),
                "live_scenario_root": str(library.live_root),
                "provenance": run_summary.get("provenance") or {},
            },
            "summary": {
                "deterministic_ok": run_summary.get("deterministic_ok"),
                "semantic_review_status": run_summary.get(
                    "semantic_review_status"
                ),
                "stage_results": run_summary.get("stage_results") or [],
                "cohort_complete": run_summary.get("cohort_complete"),
                "planned_case_count": run_summary.get("planned_case_count"),
                "skipped_cases": run_summary.get("skipped_cases") or [],
                "integrity_stop": run_summary.get("integrity_stop"),
                "integrity_failures": run_summary.get("integrity_failures", []),
                "stage_policy": run_summary.get("stage_policy"),
            },
            "results": suite_results,
        },
    )


def _live_integrity_stop(
    result: dict[str, Any], *, execute: bool,
) -> dict[str, Any] | None:
    """Stop collection on trusted hard evidence, never on semantic wording."""

    for turn in result.get("turns") or []:
        stop = _live_integrity_stop(turn, execute=execute)
        if stop is not None:
            return stop
    if result.get("turns") and not result.get("harness_failure"):
        return None
    cognitive = result.get("cognitive_runtime") or {}
    metadata = cognitive.get("metadata") or {}
    failed_stage = _failed_workflow_stage(result)
    failure: dict[str, Any] | None = None
    if result.get("harness_failure"):
        failure = dict(result["harness_failure"])
    elif metadata.get("failure_domain") or cognitive.get("status") in {"error", "failed"}:
        failure = {
            "failure_domain": metadata.get("failure_domain") or "cognitive_runtime",
            "failure_class": metadata.get("failure_class") or cognitive.get("status"),
            "failure_stage": metadata.get("failure_stage"),
        }
    elif failed_stage is not None:
        failure = {"failure_domain": "cognitive_runtime", "failure_class": "workflow_stage_failed",
                   "failure_stage": failed_stage.get("stage")}
    elif collect_llm_integrity_violations(result):
        failure = {"failure_domain": "llm_integrity", "failure_class": "retained_llm_integrity_violation"}
    else:
        metrics = (result.get("diagnostic_evaluation") or {}).get("metrics") or {}
        if metrics.get("provenance_attachment_rejected"):
            failure = {"failure_domain": "provenance", "failure_class": "provenance_attachment_rejected"}
        elif metrics.get("unsupported_evidence_claim_count"):
            failure = {"failure_domain": "provenance", "failure_class": "unsupported_evidence_claim"}
        elif metrics.get("goal_omission_rate", 0) > 0:
            failure = {"failure_domain": "model_contract", "failure_class": "goal_omission"}
        else:
            for key in ("status_before", "status_after"):
                status = result.get(key)
                if isinstance(status, dict) and safe_idle_errors(status):
                    failure = {"failure_domain": "safe_idle", "failure_class": "unsafe_or_incomplete_status", "failure_stage": key}
                    break
                if key == "status_after" and execute and not isinstance(status, dict):
                    failure = {"failure_domain": "safe_idle", "failure_class": "post_run_status_unavailable", "failure_stage": key}
                    break
    if failure is None:
        return None
    return {
        **failure,
        "turn_id": metadata.get("turn_id") or result.get("turn_id"),
        "scenario_turn_id": result.get("turn_id"),
        "sid": result.get("sid"),
        "evidence_dir": result.get("evidence_dir"),
    }


def _live_model_binding(identity_path: Path) -> dict[str, Any]:
    if not identity_path.is_file():
        return {}
    identity = json.loads(identity_path.read_text())
    binding = ((identity.get("deployment") or {}).get("service_images") or {}).get("chromie-llm") or {}
    if binding and (not binding.get("container_id") or not binding.get("image_id")):
        raise ValueError("Runtime identity has an incomplete model-service binding")
    return binding


async def _inspect_live_model(container_id: str) -> dict[str, Any]:
    # Query only public identity/readiness fields, never container environment.
    template = ('{"container_id":"{{.Id}}","image_id":"{{.Image}}",'
                '"started_at":"{{.State.StartedAt}}","restart_count":{{.RestartCount}},'
                '"status":"{{.State.Status}}","health":"{{if .State.Health}}'
                '{{.State.Health.Status}}{{else}}missing{{end}}"}')
    process = await asyncio.create_subprocess_exec(
        "docker", "inspect", "--format", template, container_id,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=15.0)
    except asyncio.TimeoutError:
        process.kill()
        await process.communicate()
        raise
    if process.returncode:
        raise RuntimeError(stderr.decode(errors="replace").strip()[:500])
    return json.loads(stdout)


async def _wait_for_live_model(
    binding: dict[str, Any], previous: dict[str, Any] | None, *, timeout_s: float,
) -> dict[str, Any]:
    """Wait for existing service recovery; never restart or retry model inference."""
    loop = asyncio.get_running_loop()
    start = loop.time()
    observations: list[dict[str, Any]] = []
    while True:
        try:
            current = await _inspect_live_model(binding["container_id"])
        except (OSError, RuntimeError, asyncio.TimeoutError, ValueError) as exc:
            current = {"error": f"{type(exc).__name__}: {exc}"}
        if not observations or observations[-1] != current:
            observations.append(current)
        matches = all(current.get(key) == binding[key] for key in ("container_id", "image_id"))
        ready = matches and current.get("status") == "running" and current.get("health") == "healthy"
        changed = bool(previous) and matches and any(
            current.get(key) != previous.get(key) for key in ("started_at", "restart_count")
        )
        elapsed = loop.time() - start
        # A replacement runtime or unavailable identity needs a new bound run.
        if ready or not matches or elapsed >= timeout_s:
            return {
                "ok": ready, "restarted": changed,
                "instance": current if matches else previous,
                "observations": observations, "elapsed_s": elapsed,
                "error": None if ready else (
                    "Bound model service identity is unavailable or changed" if not matches else
                    "Bound model service did not become healthy before the recovery deadline"
                ),
            }
        if len(observations) == 1 and elapsed < 1.0:
            print("[general-ability] Waiting for the bound model service to recover before admitting another case.",
                  file=sys.stderr, flush=True)
        await asyncio.sleep(min(2.0, max(0.0, timeout_s - elapsed)))


async def _restore_mujoco_case() -> dict[str, Any]:
    """Invoke the paired simulator client without importing runtime code into the Host."""
    fixture = Path(__file__).with_name("mujoco_case_fixture.py")
    process = await asyncio.create_subprocess_exec(
        "docker", "exec", "-i", "soridormi-runtime-mcp", "/opt/venvs/runtime/bin/python", "-",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(fixture.read_bytes()), timeout=60)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode:
        raise RuntimeError(f"MuJoCo fixture failed before admission (exit {process.returncode})")
    return json.loads(stdout)


async def run_live_text(args: argparse.Namespace) -> dict[str, Any]:
    keep_going = bool(getattr(args, "keep_going", False))
    isolate = getattr(args, "isolate_mujoco_cases", False)
    if isolate and (not args.execute or args.allow_non_sim
                    or args.soridormi_mcp_url != "http://127.0.0.1:8000/mcp"):
        raise ValueError("Fixture isolation requires strict local MuJoCo execution")
    if keep_going and args.allow_non_sim:
        raise ValueError("--keep-going is limited to simulator testing; per-case preflight remains mandatory")
    library = load_scenario_library(args.scenario_root, args.level_a_scenario_root)
    library_errors = validate_library(
        library,
        validate_level_a_sources=False,
    )
    if library_errors:
        raise ValueError(
            "invalid general ability scenario library: " + "; ".join(library_errors)
        )
    selected_classes = select_ability_classes(library, args.ability_class)
    selected_refs = _selected_live_refs(
        library,
        selected_classes,
        set(args.only_case),
        set(args.stage),
    )
    if not selected_refs:
        raise ValueError("no live text cases selected")

    root = _evidence_root(args, "live-text")
    if not args.no_write:
        root.mkdir(parents=True, exist_ok=True)

    case_results: list[dict[str, Any]] = []
    stage_results: list[dict[str, Any]] = []
    skipped_cases: list[dict[str, str]] = []
    stopped_after_stage: str | None = None
    integrity_stop: dict[str, Any] | None = None
    integrity_failures: list[dict[str, Any]] = []
    model_binding = _live_model_binding(Path(args.runtime_identity))
    model_instance: dict[str, Any] | None = None
    refs_by_stage: dict[str, list[tuple[AbilityClass, LiveCaseRef]]] = {}
    for ability, ref in selected_refs:
        refs_by_stage.setdefault(ref.stage, []).append((ability, ref))

    executed_count = 0
    initial_markers: dict[str, tuple[float, float]] | None = None
    for stage in library.stages:
        stage_refs = refs_by_stage.get(stage.stage_id, [])
        if not stage_refs:
            continue
        stage_case_results: list[dict[str, Any]] = []
        for ability, ref in stage_refs:
            executed_count += 1
            case = ref.case
            case_dir = root / (
                f"{executed_count:02d}-{ref.stage}-{ability.ability_id}-{case.case_id}"
            )
            print(
                f"[general-ability][live-text][{ref.stage}] "
                f"{executed_count}/{len(selected_refs)} "
                f"{ability.ability_id}/{case.case_id}",
                file=sys.stderr,
                flush=True,
            )
            readiness: dict[str, Any] | None = None
            try:
                if model_binding:
                    readiness = await _wait_for_live_model(
                        model_binding, model_instance,
                        timeout_s=min(args.case_timeout_s, 420.0) if keep_going else 0.0,
                    )
                    model_instance = readiness.get("instance") or model_instance
                if readiness is not None and not readiness["ok"]:
                    result = {"ok": False, "errors": [readiness["error"]],
                              "harness_failure": {"failure_domain": "service",
                                                  "failure_class": "model_readiness_failed"}}
                else:
                    if isolate:
                        # Only the outer case owns the fixture. A multi-turn episode
                        # keeps its world even across a conversation boundary.
                        fixture = await _restore_mujoco_case()
                        if not args.no_write:
                            _write_json(case_dir / "scene_fixture.json", fixture)
                        scene = fixture["after"]["scene"]
                        if initial_markers is None:
                            initial_markers = marker_positions(scene)
                        else:
                            check_positions(initial_markers, scene)
                    result = await asyncio.wait_for(
                        _run_live_case(args, case, case_dir),
                        timeout=args.case_timeout_s,
                    )
                    if model_binding and executed_count == len(selected_refs):
                        final_readiness = await _wait_for_live_model(
                            model_binding, model_instance, timeout_s=0.0,
                        )
                        result["model_final_readiness"] = final_readiness
                        if not final_readiness["ok"] or final_readiness["restarted"]:
                            result["harness_failure"] = {"failure_domain": "service",
                                                         "failure_class": "model_changed_or_unavailable_at_cohort_end"}
                            result["ok"] = False
                            result.setdefault("errors", []).append(
                                "Model service changed or became unavailable at cohort end."
                            )
                if readiness is not None and readiness.get("restarted"):
                    result["harness_failure"] = {"failure_domain": "service",
                                                 "failure_class": "model_restarted_during_cohort"}
                    result["ok"] = False
                    result.setdefault("errors", []).append(
                        "Model service restarted; subsequent output is diagnostic recovery evidence."
                    )
            except Exception as exc:
                error = f"{exc.__class__.__name__}: {str(exc) or exc.__class__.__name__}"
                result = {
                    "ok": False,
                    "case_id": case.case_id,
                    "text": (
                        [turn.text for turn in case.turns]
                        if case.turns
                        else case.text
                    ),
                    "evidence_dir": str(case_dir),
                    "errors": [error],
                    "harness_failure": {
                        "failure_domain": "harness",
                        "failure_class": exc.__class__.__name__,
                    },
                    "diagnostic_evaluation": {
                        "passed": False,
                        "overall_score": 0,
                        "hard_gate_failures": [error],
                        "earliest_suspect_boundary": "live_acceptance_harness",
                        "root_cause_report_required": True,
                        "scoring_authority": "acceptance_only_not_runtime_policy",
                    },
                }
            if readiness is not None:
                result["model_readiness"] = readiness
                if not args.no_write:
                    _write_json(case_dir / "model_readiness.json", readiness)
            result["ability_class"] = ability.ability_id
            result["general_rule"] = ability.general_rule
            result["case_id"] = case.case_id
            result["description"] = case.description
            result["rationale"] = ref.rationale
            result["source_path"] = str(ref.source_path or "")
            result["stage"] = ref.stage
            result["difficulty"] = ref.difficulty
            result["oracle_policy"] = dict(ref.oracle_policy)
            result["review_rubric"] = dict(ref.review_rubric)
            result["scenario_provenance"] = dict(ref.provenance)
            result["root_cause_boundaries"] = list(ability.root_cause_boundaries)
            stop = _live_integrity_stop(result, execute=args.execute)
            if stop is not None:
                failure = {**stop, "case_id": case.case_id, "stage": ref.stage}
                integrity_failures.append(failure)
                result["integrity_failure"] = failure
                if not keep_going or (readiness is not None and not readiness["ok"]):
                    integrity_stop = failure
                    result["integrity_stop"] = failure
                result["ok"] = False
                result.setdefault("errors", []).append(
                    ("case failed on hard integrity failure: " if keep_going else
                     "cohort stopped on hard integrity failure: ") +
                    f"{stop['failure_domain']}:{stop['failure_class']}"
                )
                if isinstance(result.get("user_outcome"), dict):
                    result["user_outcome"]["ok"] = False
                if isinstance(result.get("diagnostic_evaluation"), dict):
                    result["diagnostic_evaluation"]["passed"] = False
                    result["diagnostic_evaluation"]["hard_gate_failures"] = list(result["errors"])
            if not args.no_write:
                _write_json(case_dir / "summary.json", result)
            case_results.append(result)
            stage_case_results.append(result)
            if integrity_stop is not None:
                for pending_ability, pending_ref in stage_refs[len(stage_case_results):]:
                    skipped_cases.append({
                        "case_id": pending_ref.case.case_id,
                        "ability_class": pending_ability.ability_id,
                        "stage": pending_ref.stage,
                        "reason": f"blocked_by_integrity_failure_in_{case.case_id}",
                    })
                break

        hard_failed = sum(1 for item in stage_case_results if not item.get("ok"))
        stage_results.append(
            {
                "id": stage.stage_id,
                "title": stage.title,
                "status": (
                    "incomplete" if len(stage_case_results) < len(stage_refs)
                    else "hard_fail" if hard_failed else "hard_pass"
                ),
                "case_count": len(stage_case_results),
                "passed": len(stage_case_results) - hard_failed,
                "hard_failed": hard_failed,
                "semantic_review_status": "pending",
                "stop_later_stages_on_hard_failure": (
                    stage.stop_later_stages_on_hard_failure
                ),
            }
        )
        if integrity_stop is not None or (
            not keep_going and hard_failed and stage.stop_later_stages_on_hard_failure
        ):
            stopped_after_stage = stage.stage_id
            later_stage_ids = {
                item.stage_id for item in library.stages if item.order > stage.order
            }
            for ability, ref in selected_refs:
                if ref.stage in later_stage_ids:
                    skipped_cases.append(
                        {
                            "case_id": ref.case.case_id,
                            "ability_class": ability.ability_id,
                            "stage": ref.stage,
                            "reason": f"blocked_by_hard_failure_in_{stage.stage_id}",
                        }
                    )
            for later_stage in library.stages:
                later_refs = refs_by_stage.get(later_stage.stage_id, [])
                if later_refs and later_stage.order > stage.order:
                    stage_results.append(
                        {
                            "id": later_stage.stage_id,
                            "title": later_stage.title,
                            "status": "skipped",
                            "case_count": len(later_refs),
                            "passed": 0,
                            "hard_failed": 0,
                            "semantic_review_status": "not_started",
                            "reason": f"blocked_by_hard_failure_in_{stage.stage_id}",
                            "stop_later_stages_on_hard_failure": (
                                later_stage.stop_later_stages_on_hard_failure
                            ),
                        }
                    )
            break

    ability_results: list[dict[str, Any]] = []
    for ability in selected_classes:
        cases = [
            {
                "case_id": item["case_id"],
                "ok": bool(item.get("ok")),
                "errors": list(item.get("errors") or []),
                "evidence_dir": item.get("evidence_dir"),
                "score": (
                    item.get("diagnostic_evaluation") or {}
                ).get("overall_score"),
                "earliest_suspect_boundary": (
                    item.get("diagnostic_evaluation") or {}
                ).get("earliest_suspect_boundary"),
            }
            for item in case_results
            if item.get("ability_class") == ability.ability_id
        ]
        if not cases:
            continue
        ability_results.append(
            {
                "id": ability.ability_id,
                "title": ability.title,
                "general_rule": ability.general_rule,
                "root_cause_boundaries": list(ability.root_cause_boundaries),
                "ok": all(item["ok"] for item in cases),
                "passed": sum(1 for item in cases if item["ok"]),
                "failed": sum(1 for item in cases if not item["ok"]),
                "cases": cases,
            }
        )

    errors: list[str] = []
    errors.extend(
        f"{ability['id']} failed {ability['failed']} live text case(s)"
        for ability in ability_results
        if ability["failed"]
    )
    semantic_review_pending = sum(
        1
        for item in case_results
        if str((item.get("oracle_policy") or {}).get("mode"))
        in {"semantic_review", "hybrid"}
    )
    deterministic_ok = not errors
    cohort_complete = not skipped_cases and all(
        item.get("cohort_complete", True) for item in case_results
    )
    summary = {
        "ok": deterministic_ok,
        "deterministic_ok": deterministic_ok,
        "cohort_complete": cohort_complete,
        "integrity_stop": integrity_stop,
        "integrity_failures": integrity_failures,
        "qualification_complete": deterministic_ok
        and semantic_review_pending == 0
        and cohort_complete,
        "semantic_review_status": (
            "pending" if semantic_review_pending else "not_required"
        ),
        "semantic_review_pending": semantic_review_pending,
        "mode": "live-text",
        "evidence_level": "C" if args.execute else "C-preview",
        "provenance": _runtime_provenance(Path(args.runtime_identity)),
        "claim_scope": LIVE_TEXT_EXECUTE_CLAIM if args.execute else LIVE_TEXT_PREVIEW_CLAIM,
        "input_channel": "injected_text",
        "exclusive_host_lock": True,
        "isolated_mujoco_cases": isolate,
        "live_scenario_root": str(library.live_root),
        "level_a_scenario_root": str(library.level_a_root),
        "goal_driven_runtime": args.goal_driven_runtime,
        "assertion_scope": args.assertion_scope,
        "execute": args.execute,
        "speaker": args.speaker,
        "errors": errors,
        "stage_policy": (
            "attempt_all_cases_with_independent_preflight" if keep_going
            else "stop_on_integrity_failure_otherwise_finish_stage_then_gate"
        ),
        "selected_stages": list(args.stage),
        "stage_results": stage_results,
        "stopped_after_stage": stopped_after_stage,
        "skipped_case_count": len(skipped_cases),
        "skipped_cases": skipped_cases,
        "root_cause_report_required": any(item["failed"] for item in ability_results),
        "ability_class_count": len(ability_results),
        "case_count": len(case_results),
        "planned_case_count": len(selected_refs),
        "case_attempt_coverage_percent": round(100 * len(case_results) / len(selected_refs), 2),
        "pass_rate_percent": round(
            100 * sum(1 for item in case_results if item.get("ok")) / len(selected_refs), 2,
        ),
        "passed": sum(1 for item in case_results if item.get("ok")),
        "failed": sum(1 for item in case_results if not item.get("ok")),
        "ability_classes": ability_results,
        "cases": case_results,
    }
    if args.no_write:
        return summary
    summary = {**summary, "evidence_dir": str(root)}
    review_bundle = _semantic_review_bundle(
        library=library,
        selected_refs=selected_refs,
        case_results=case_results,
        run_summary=summary,
    )
    review_bundle_path = root / "semantic-review-bundle.json"
    _write_json(review_bundle_path, review_bundle)
    summary["semantic_review_bundle"] = str(review_bundle_path)
    summary["reviewer_packet"] = _write_reviewer_packet(
        root=root,
        run_summary=summary,
        runtime_identity_path=Path(args.runtime_identity).expanduser().resolve(),
    )
    _write_json(root / "summary.json", summary)
    return summary


def print_list(library: GeneralAbilityLibrary) -> None:
    print(f"General ability scenarios: {library.live_root}")
    for stage in library.stages:
        print(
            f"stage {stage.stage_id}: {len(stage.scenario_paths)} live text "
            f"(order={stage.order}, gate={stage.stop_later_stages_on_hard_failure})"
        )
    for ability in library.ability_classes:
        print(
            f"{ability.ability_id}: "
            f"{len(ability.level_a_scenarios)} Level A, "
            f"{len(ability.live_text_cases)} live text"
        )
        print(f"  {ability.general_rule}")


def print_summary(summary: dict[str, Any]) -> None:
    if summary.get("mode") == "check":
        status = "passed" if summary.get("ok") else "failed"
        print(
            "General ability scenario-library check "
            f"{status}: {summary.get('ability_class_count', 0)} ability classes, "
            f"{summary.get('level_a_case_count', 0)} Level A cases, "
            f"{summary.get('live_text_case_count', 0)} live text cases"
        )
        if summary.get("errors"):
            print("Errors:")
            for error in summary["errors"]:
                print(f"  - {error}")
        if summary.get("evidence_dir"):
            print(f"Evidence: {summary['evidence_dir']}")
        return

    if summary.get("mode") == "live-text":
        planned = summary.get("planned_case_count", summary.get("case_count", 0))
        print(
            "General ability acceptance: "
            f"{summary.get('passed', 0)}/{planned} automatic checks passed; "
            f"attempted={summary.get('case_count', 0)}/{planned} "
            f"skipped={summary.get('skipped_case_count', 0)} "
            f"evidence={summary.get('evidence_level', 'library')}"
        )
        print(
            f"Semantic review: {summary.get('semantic_review_status', 'unknown')} "
            f"({summary.get('semantic_review_pending', 0)} pending); "
            f"qualification_complete={summary.get('qualification_complete', False)}"
        )
    else:
        print(
            "General ability acceptance: "
            f"{summary.get('passed', 0)}/{summary.get('case_count', 0)} passed "
            f"mode={summary.get('mode')} evidence={summary.get('evidence_level', 'library')}"
        )
    for stage in summary.get("stage_results", []):
        if not isinstance(stage, dict):
            continue
        print(
            f"  STAGE {str(stage.get('status') or '').upper()} "
            f"{stage.get('id')}: {stage.get('passed', 0)}/"
            f"{stage.get('case_count', 0)} hard-pass"
        )
    for ability in summary.get("ability_classes", []):
        if not isinstance(ability, dict):
            continue
        status = "PASS" if ability.get("ok") else "FAIL"
        print(
            f"  {status} {ability.get('id')}: "
            f"{ability.get('passed', 0)}/{ability.get('passed', 0) + ability.get('failed', 0)}"
        )
        if not ability.get("ok"):
            for case in ability.get("cases", []):
                if isinstance(case, dict) and not case.get("ok"):
                    print(f"    - {case.get('key') or case.get('case_id')}: {case.get('errors')}")
    if summary.get("errors"):
        print("Errors:")
        for error in summary["errors"]:
            print(f"  - {error}")
    if summary.get("evidence_dir"):
        print(f"Evidence: {summary['evidence_dir']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("check", "level-a", "live-text"),
        default="check",
        help="check validates discovered scenarios; level-a runs deterministic scenarios; live-text uses deployed services.",
    )
    parser.add_argument(
        "--scenario-root",
        type=Path,
        default=DEFAULT_LIVE_SCENARIO_ROOT,
        help="Directory discovered recursively for general-ability live scenarios.",
    )
    parser.add_argument(
        "--level-a-scenario-root",
        type=Path,
        default=DEFAULT_LEVEL_A_SCENARIO_ROOT,
        help="Behavior scenario root discovered for self-declared Level-A memberships.",
    )
    parser.add_argument(
        "--ability-class",
        action="append",
        default=[],
        help="Run one ability class id. Repeatable. Defaults to all classes.",
    )
    parser.add_argument(
        "--stage",
        action="append",
        choices=("must_pass", "core", "challenge"),
        default=[],
        help=(
            "Run one live-text stage. Repeatable. By default stages run in contract "
            "order; integrity failures stop immediately, otherwise each stage "
            "finishes before its gate can block later stages."
        ),
    )
    parser.add_argument(
        "--only-case",
        action="append",
        default=[],
        help="Run one scenario key, scenario id, or live case id. Repeatable.",
    )
    parser.add_argument("--list", action="store_true", help="List ability classes and exit.")
    parser.add_argument("--json", action="store_true", help="Print full JSON summary.")
    parser.add_argument("--no-write", action="store_true", help="Do not write an evidence summary.")
    parser.add_argument("--allow-failures", action="store_true", help="Return success even when checks fail.")
    parser.add_argument(
        "--isolate-mujoco-cases", action="store_true",
        help="Restore the dedicated local MuJoCo scene once before each independent live case.",
    )
    parser.add_argument(
        "--keep-going", action="store_true",
        help=(
            "Attempt every selected live simulator case despite earlier case/stage failures. "
            "Wait for a bound model service's automatic recovery before the next case; "
            "unavailable/changed identity or recovery timeout stops admission. Independent "
            "preflight, execution guards, failing qualification and exit status remain. "
            "Not supported with --allow-non-sim."
        ),
    )
    parser.add_argument("--evidence-dir", help="Directory for retained evidence summary.")
    parser.add_argument(
        "--runtime-identity",
        type=Path,
        default=ROOT / ".chromie" / "evidence" / "runtime-identity.json",
        help=(
            "Optional digest-bound deployment identity attached to retained "
            "live-text and simulator evidence."
        ),
    )

    parser.add_argument("--agent-url", default=os.getenv("AGENT_URL", "http://127.0.0.1:8092"))
    parser.add_argument(
        "--soridormi-mcp-url",
        default=os.getenv("SORIDORMI_MCP_URL", "http://127.0.0.1:8000/mcp"),
    )
    parser.add_argument(
        "--soridormi-manifest",
        type=Path,
        default=ROOT / "capabilities" / "soridormi.json",
    )
    parser.add_argument(
        "--soridormi-repo",
        default=os.getenv("SORIDORMI_REPO", ""),
        help=(
            "Declared paired Soridormi Git checkout recorded for diagnostic "
            "provenance; this does not identify the source executing behind the "
            "MCP endpoint."
        ),
    )
    parser.add_argument("--language", default="en-US")
    parser.add_argument(
        "--goal-driven-runtime",
        choices=("off", "apply"),
        default="apply",
        help=(
            "Use Goal Association, the Planner, Social Cognition communication, "
            "and trusted runtime adapter for live-text cases (default: apply). "
            "Select off only for an explicit diagnostic runtime-disabled run."
        ),
    )
    parser.add_argument(
        "--assertion-scope",
        choices=("user-outcome", "full"),
        default="user-outcome",
        help=(
            "user-outcome validates observable behavior and LLM integrity while "
            "retaining internal routes/planners as diagnostics; full also enforces "
            "implementation-path expectations."
        ),
    )
    parser.add_argument("--execute", action="store_true", help="Execute live text capabilities through Soridormi/MuJoCo.")
    parser.add_argument("--speaker", action="store_true", help="Play TTS for live text runs. Default is headless.")
    parser.add_argument("--allow-non-sim", action="store_true", help="Permit non-sim Soridormi mode under separate supervision.")
    parser.add_argument(
        "--grant-confirmation",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Explicitly grant or withhold confirmation in the supervised live-text harness. "
            "By default changed-scope proposals wait for the person."
        ),
    )
    parser.add_argument("--arg-tolerance", type=float, default=1e-6)
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=600.0,
        help=(
            "Session-completion timeout for live qualification. The default "
            "is intentionally long while model and architecture behavior are "
            "being validated."
        ),
    )
    parser.add_argument("--capability-timeout-s", type=float, default=120.0)
    parser.add_argument(
        "--case-timeout-s",
        type=float,
        default=1200.0,
        help=(
            "Outer timeout for one live case. This must exceed the complete "
            "Goal Association + Planner path."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        library = load_scenario_library(args.scenario_root, args.level_a_scenario_root)
        if args.list:
            print_list(library)
            return 0
        if args.mode == "check":
            summary = library_summary(library)
            summary = _maybe_write_summary(args, "check", summary)
        elif args.mode == "level-a":
            summary = run_level_a(args)
        else:
            with _exclusive_orchestrator_lock():
                summary = asyncio.run(run_live_text(args))
    except Exception as exc:
        print(f"[general-ability][error] {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print_summary(summary)
    return 0 if summary.get("ok") or args.allow_failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
