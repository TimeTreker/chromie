from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import re
from collections import Counter
from typing import Any

from pydantic import ValidationError
from .planner_grounding import _goal_binding_map
from .planner_model_contract import is_planner_step_capability

from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest, PlannerReentryScope
from shared.chromie_contracts.control import GoalCancellationEvidence
from shared.chromie_contracts.execution_outcome import ExecutionEvidence, ExecutionOutcomeBundle
from shared.chromie_contracts.goal import ActiveGoalSnapshot, GoalAssociationResolution
from shared.chromie_contracts.memory import role_memory_entries
from shared.chromie_contracts.plan import OTHER_ANSWER_SOURCE, PERCEIVED_ANSWER_SOURCE
from shared.chromie_contracts.interaction import (
    MEDIA_CAPABILITY_IDS,
    reject_forbidden_low_level_fields,
)
from shared.chromie_contracts.situation import CognitiveOpportunity, SituationProjection, trusted_target_evidence
from shared.chromie_contracts.social_cognition import SOCIAL_SKILL_CONTEXT_KEY
from shared.chromie_contracts.tool_result import ToolResultEvidence


def goal_association_prompt_projection(
    context: dict[str, Any] | None,
    *,
    goal_ids: tuple[str, ...] | list[str] | None = None,
) -> dict[str, Any]:
    """Return the closed Goal Association projection permitted in prompts.

    The maintained runtime may supply either a validated ``GoalAssociationResolution``
    or its serialized context dictionary.  The dictionary path uses the same explicit
    allowlist without inventing missing fields or accepting diagnostic metadata.
    """

    raw = (context or {}).get("goal_association_resolution")
    if raw is None:
        return {}
    if isinstance(raw, GoalAssociationResolution):
        return raw.prompt_projection()
    if not isinstance(raw, dict):
        raise ValueError("goal_association_resolution must be an object")

    top_level_keys = (
        "schema_version",
        "turn_id",
        "confidence",
        "reason_summary",
    )
    association_keys = (
        "schema_version",
        "association_id",
        "relationship",
        "target_goal_ids",
        "confidence",
        "reason_summary",
        "ambiguity_summary",
        "goal_update",
        "resolved_gap_ids",
    )
    goal_keys = (
        "schema_version",
        "goal_id",
        "version",
        "description",
        "source_text",
        "beneficiary",
        "object",
        "constraints",
        "success_criteria",
        "resource_responsibility",
    )
    projection = {key: copy.deepcopy(raw[key]) for key in top_level_keys if key in raw}
    projection["associations"] = [
        {key: copy.deepcopy(item[key]) for key in association_keys if key in item}
        for item in raw.get("associations") or []
        if isinstance(item, dict)
    ]
    goals: list[dict[str, Any]] = []
    for item in raw.get("new_goals") or []:
        if not isinstance(item, dict):
            continue
        goal = {key: copy.deepcopy(item[key]) for key in goal_keys if key in item}
        metadata = item.get("metadata")
        projected_metadata = (
            {
                key: copy.deepcopy(metadata[key])
                for key in (
                    "output_mode",
                    "media_operation",
                    "requirement_sources",
                )
                if key in metadata
            }
            if isinstance(metadata, dict)
            else {}
        )
        if projected_metadata:
            goal["metadata"] = projected_metadata
        goals.append(goal)
    projection["new_goals"] = goals
    referent_keys = (
        "schema_version",
        "referent_id",
        "entity_type",
        "canonical_value",
        "aliases",
        "scope_kind",
        "scope_ids",
        "status",
        "confidence",
        "source_turn_id",
        "source_goal_ids",
        "supersedes_referent_ids",
        "reason_summary",
    )
    update_keys = (
        "operation",
        "target_referent_ids",
        "confidence",
        "reason_summary",
    )
    referent_updates: list[dict[str, Any]] = []
    for item in raw.get("referent_updates") or []:
        if not isinstance(item, dict):
            continue
        update = {key: copy.deepcopy(item[key]) for key in update_keys if key in item}
        referent = item.get("referent")
        if isinstance(referent, dict):
            update["referent"] = {
                key: copy.deepcopy(referent[key]) for key in referent_keys if key in referent
            }
        referent_updates.append(update)
    projection["referent_updates"] = referent_updates
    resolved_reference_keys = (
        "surface_form",
        "entity_type",
        "resolved_value",
        "source",
        "referent_id",
        "confidence",
        "reason_summary",
    )
    projection["resolved_references"] = [
        {key: copy.deepcopy(item[key]) for key in resolved_reference_keys if key in item}
        for item in raw.get("resolved_references") or []
        if isinstance(item, dict)
    ]
    if goal_ids is not None:
        allowed = {
            " ".join(str(goal_id or "").strip().split())
            for goal_id in goal_ids
            if " ".join(str(goal_id or "").strip().split())
        }
        scoped_associations: list[dict[str, Any]] = []
        for item in projection["associations"]:
            target_goal_ids = [
                goal_id
                for value in item.get("target_goal_ids") or []
                if (goal_id := " ".join(str(value or "").strip().split())) in allowed
            ]
            goal_update = item.get("goal_update")
            update_goal_id = (
                " ".join(str(goal_update.get("goal_id") or "").strip().split())
                if isinstance(goal_update, dict)
                else ""
            )
            if not target_goal_ids and update_goal_id not in allowed:
                continue
            scoped = copy.deepcopy(item)
            scoped["target_goal_ids"] = target_goal_ids
            if update_goal_id and update_goal_id not in allowed:
                scoped.pop("goal_update", None)
            scoped_associations.append(scoped)
        projection["associations"] = scoped_associations
        projection["new_goals"] = [
            item
            for item in projection["new_goals"]
            if " ".join(str(item.get("goal_id") or "").strip().split()) in allowed
        ]
        projection["referent_updates"] = [
            item
            for item in projection["referent_updates"]
            if isinstance(item.get("referent"), dict)
            and allowed.intersection(
                " ".join(str(value or "").strip().split())
                for value in item["referent"].get("source_goal_ids") or []
            )
        ]
        projection["resolved_references"] = []
    serialized = json.dumps(
        projection,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    if len(serialized) > 65_536:
        raise ValueError("Goal Association prompt projection exceeds 65536 UTF-8 bytes")
    return projection


def gap_answered_goal_ids(context: dict[str, Any] | None) -> set[str]:
    """Goals whose open input gap Goal Association found answered by the current turn."""
    return {str(goal_id) for item in goal_association_prompt_projection(context).get("associations") or []
            if item.get("resolved_gap_ids") for goal_id in item.get("target_goal_ids") or []}


def expected_goal_ids(context: dict[str, Any] | None) -> list[str]:
    """Return the ordered canonical goal IDs accepted by Goal Association."""

    association = (context or {}).get("goal_association_resolution")
    if not isinstance(association, dict):
        return []

    ordered: list[str] = []
    seen: set[str] = set()

    def add(value: Any) -> None:
        text = " ".join(str(value or "").strip().split())
        if text and text not in seen:
            seen.add(text)
            ordered.append(text)

    for item in association.get("associations") or []:
        if not isinstance(item, dict):
            continue
        for goal_id in item.get("target_goal_ids") or []:
            add(goal_id)
    for item in association.get("new_goals") or []:
        if isinstance(item, dict):
            add(item.get("goal_id"))
    return ordered


def fast_goal_continuity_projection(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Preserve retained Goal meaning before concurrent association commits.

    Snapshot diagnostics and task implementation identity are not planning inputs.
    Keep complete semantic Goals, lifecycle state and gaps, including recent Goals;
    do not choose between versions or reinterpret UMI's explicit target IDs here.
    """

    snapshots: list[dict[str, Any]] = []
    for source in ("active_goal_snapshots", "recent_goal_snapshots"):
        raw = context.get(source) or []
        if not isinstance(raw, list):
            raise ValueError(f"{source} must be a list")
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError(f"{source} entries must be objects")
            snapshots.append({
                key: copy.deepcopy(item[key])
                for key in (
                    "goal_id", "goal_version", "responsibility_status", "work_status",
                    "goal", "open_information_gaps", "last_user_update", "updated_ms",
                )
                if key in item
            })
    return snapshots


def canonical_goal_grounding(
    context: dict[str, Any] | None,
    *,
    retained_goal_ids: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """Build a compact immutable grounding block for planner prompts.

    Goal Association owns which goals exist. Planners receive only those IDs and
    their human-facing semantics; internal implementation concepts are omitted.
    """

    context = context or {}
    association = context.get("goal_association_resolution")
    active = [
        *(context.get("active_goal_snapshots") or []),
        *(context.get("recent_goal_snapshots") or []),
    ]
    active_by_id: dict[str, dict[str, Any]] = {}
    for item in active:
        if not isinstance(item, dict):
            continue
        goal_id = " ".join(str(item.get("goal_id") or "").strip().split())
        goal = item.get("goal") if isinstance(item.get("goal"), dict) else {}
        if goal_id:
            active_by_id[goal_id] = {
                "goal_id": goal_id,
                "description": goal.get("description") or item.get("last_user_update") or "",
                "source_text": goal.get("source_text") or item.get("last_user_update") or "",
                "constraints": goal.get("constraints") or {},
                "success_criteria": goal.get("success_criteria") or [],
                "object": goal.get("object") or {},
                **(
                    {"resource_responsibility": goal["resource_responsibility"]}
                    if isinstance(goal.get("resource_responsibility"), dict)
                    and goal["resource_responsibility"]
                    else {}
                ),
                "metadata": goal.get("metadata") or {},
            }

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(association, dict):
        for item in association.get("associations") or []:
            if not isinstance(item, dict):
                continue
            for raw_id in item.get("target_goal_ids") or []:
                goal_id = " ".join(str(raw_id or "").strip().split())
                if goal_id and goal_id not in seen:
                    seen.add(goal_id)
                    result.append(active_by_id.get(goal_id, {"goal_id": goal_id}))
        for item in association.get("new_goals") or []:
            if not isinstance(item, dict):
                continue
            goal_id = " ".join(str(item.get("goal_id") or "").strip().split())
            if not goal_id or goal_id in seen:
                continue
            seen.add(goal_id)
            result.append(
                {
                    "goal_id": goal_id,
                    "description": item.get("description") or "",
                    "source_text": item.get("source_text") or "",
                    "constraints": item.get("constraints") or {},
                    "success_criteria": item.get("success_criteria") or [],
                    "object": item.get("object") or {},
                    **(
                        {"resource_responsibility": item["resource_responsibility"]}
                        if isinstance(item.get("resource_responsibility"), dict)
                        and item["resource_responsibility"]
                        else {}
                    ),
                    "metadata": item.get("metadata") or {},
                }
            )
    for goal_id in retained_goal_ids:
        if goal_id not in seen:
            result.append(active_by_id[goal_id])
            seen.add(goal_id)
    return result


def _goal_output_mode(goal: dict[str, Any]) -> str:
    metadata = goal.get("metadata")
    if not isinstance(metadata, dict):
        return ""
    return str(metadata.get("output_mode") or "").strip()


def planner_response_goal_ids(
    authoritative_goals: list[dict[str, Any]],
) -> set[str]:
    """Return Goals whose requested WHAT is ordinary authored speech."""

    return {
        goal_id
        for goal in authoritative_goals
        if isinstance(goal, dict)
        and (goal_id := " ".join(str(goal.get("goal_id") or "").strip().split()))
        and _goal_output_mode(goal) == "speech"
    }


def planner_effectful_goal_ids(
    authoritative_goals: list[dict[str, Any]],
) -> set[str]:
    """Return WHAT modalities that cannot be completed by ordinary response text.

    This is a Planner-side projection from canonical human-outcome modality, not a
    Goal-Association execution declaration. Information is deliberately excluded:
    Planner may answer it from supplied trusted context/evidence or may plan fresh
    acquisition when the current state requires that.
    """

    effect_modes = {
        "other",
        "styled_speech",
        "recitation",
        "singing",
        "humming",
        "nonverbal_vocalization",
        "body_action",
        "media_playback",
        "stateful_effect",
    }
    return {
        goal_id
        for goal in authoritative_goals
        if isinstance(goal, dict)
        and (goal_id := " ".join(str(goal.get("goal_id") or "").strip().split()))
        and _goal_output_mode(goal) in effect_modes
    }


def planner_goal_execution_requirements(
    authoritative_goals: list[dict[str, Any]],
) -> tuple[bool, bool]:
    """Derive only decoder shape that follows mechanically from canonical WHAT.

    Ordinary speech-only Goals need no Capability surface. A durable/future
    ``stateful_effect`` cannot be satisfied by saying something now, so its planner
    schema requires an executable or explicit blocked outcome. Information remains a
    mixed case: current trusted context may already satisfy it, otherwise Planner may
    select fresh information Work.
    """

    goal_ids = {
        goal_id
        for goal in authoritative_goals
        if isinstance(goal, dict)
        and (goal_id := " ".join(str(goal.get("goal_id") or "").strip().split()))
    }
    response_goal_ids = planner_response_goal_ids(authoritative_goals)
    stateful_goal_ids = {
        goal_id
        for goal in authoritative_goals
        if isinstance(goal, dict)
        and (goal_id := " ".join(str(goal.get("goal_id") or "").strip().split()))
        and _goal_output_mode(goal) == "stateful_effect"
    }
    response_only = bool(goal_ids) and goal_ids.issubset(response_goal_ids)
    requires_execution = bool(stateful_goal_ids)
    return response_only, requires_execution


def recoverable_result_reentry_goal_ids(
    context: dict[str, Any] | None,
) -> frozenset[str]:
    """Find exact result-reentry Goals whose failed safe read may be retried.

    Both independent Runtime facts must agree: trusted provider outcome marks the
    exact failed Capability retryable, and an active task binding marks its exact
    request recoverable and safe-read. Missing or contradictory fields fail closed.
    This opens an execution choice for Planner; it does not select the Capability.
    """

    context = context or {}
    outcome = context.get("trusted_execution_outcome")
    if not isinstance(outcome, dict):
        return frozenset()
    retryable_by_capability: dict[str, set[str]] = {}
    for item in outcome.get("evidence") or []:
        if not isinstance(item, dict) or item.get("status") != "failed":
            continue
        retryability = item.get("provider_retryability")
        if not isinstance(retryability, dict) or not (
            retryability.get("recoverable") is True and retryability.get("retryable") is True
        ):
            continue
        capability_id = " ".join(str(item.get("capability_id") or "").strip().split())
        if not capability_id:
            continue
        retryable_by_capability.setdefault(capability_id, set()).update(
            " ".join(str(value or "").strip().split())
            for value in item.get("source_goal_ids") or []
            if " ".join(str(value or "").strip().split())
        )

    recoverable: set[str] = set()
    for task in context.get("active_task_snapshots") or []:
        if not isinstance(task, dict) or task.get("status") != "recoverable":
            continue
        metadata = task.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        binding = metadata.get("execution_binding")
        if not isinstance(binding, dict) or binding.get("retryable_safe_read") is not True:
            continue
        recoverable_request_ids = {
            " ".join(str(value or "").strip().split())
            for value in binding.get("recoverable_request_ids") or []
            if " ".join(str(value or "").strip().split())
        }
        for planned in binding.get("planned_capabilities") or []:
            if not isinstance(planned, dict):
                continue
            request_id = " ".join(str(planned.get("request_id") or "").strip().split())
            capability_id = " ".join(str(planned.get("capability_id") or "").strip().split())
            if (
                request_id not in recoverable_request_ids
                or planned.get("retryable_safe_read") is not True
                or str(planned.get("safety_class") or "").strip() != "safe_read"
            ):
                continue
            planned_goal_ids = {
                " ".join(str(value or "").strip().split())
                for value in planned.get("source_goal_ids") or []
                if " ".join(str(value or "").strip().split())
            }
            recoverable.update(planned_goal_ids & retryable_by_capability.get(capability_id, set()))
    return frozenset(recoverable)


def planner_provider_vocal_goal_ids(
    authoritative_goals: list[dict[str, Any]],
) -> set[str]:
    """Return requested vocal-performance Goals requiring exact provider evidence."""

    provider_vocal_modes = {
        "styled_speech",
        "recitation",
        "singing",
        "humming",
        "nonverbal_vocalization",
    }
    return {
        goal_id
        for goal in authoritative_goals
        if isinstance(goal, dict)
        and (goal_id := " ".join(str(goal.get("goal_id") or "").strip().split()))
        and _goal_output_mode(goal) in provider_vocal_modes
    }


def planner_provider_media_goal_operations(
    authoritative_goals: list[dict[str, Any]],
) -> dict[str, str]:
    """Preserve retained media operations; new intent leaves selection to Planner."""

    result: dict[str, str] = {}
    for goal in authoritative_goals:
        if not isinstance(goal, dict):
            continue
        goal_id = " ".join(str(goal.get("goal_id") or "").strip().split())
        metadata = goal.get("metadata")
        operation = (
            str(metadata.get("media_operation") or "").strip() if isinstance(metadata, dict) else ""
        )
        if goal_id and _goal_output_mode(goal) == "media_playback":
            if operation and operation != "none" and operation not in MEDIA_CAPABILITY_IDS:
                raise ValueError(f"unsupported retained media_operation: {goal_id}")
            result[goal_id] = operation or "none"
    return result


def provider_media_goal_ids_without_capability(
    authoritative_goals: list[dict[str, Any]],
    loaded_capability_ids: set[str],
) -> set[str]:
    """Media Goals whose exact operation (any media operation when unknown) has no loaded
    Capability. The Planner reports such a Goal unavailable; it never plays another way."""

    return {
        goal_id
        for goal_id, operation in planner_provider_media_goal_operations(authoritative_goals).items()
        if not loaded_capability_ids.intersection(
            MEDIA_CAPABILITY_IDS.values() if operation == "none" else [MEDIA_CAPABILITY_IDS[operation]]
        )
    }


def result_evidence_reentry_goal_ids(
    context: dict[str, Any] | None,
) -> set[str]:
    """Return Goals bound to Host-admitted terminal tool Evidence.

    This boundary validates the immutable evidence DTO and its correlation refs;
    it never interprets result content or decides response wording.  It gives the
    same Planner that requested the work permission to answer the exact Goals
    after Trusted Capability Runtime has returned their evidence.
    """

    if not isinstance(context, dict):
        return set()
    reentry = context.get("result_evidence_reentry")
    raw_evidence = context.get("trusted_terminal_evidence")
    if not isinstance(reentry, dict) or not isinstance(raw_evidence, list):
        return set()
    try:
        evidence = [ToolResultEvidence.model_validate(item) for item in raw_evidence]
    except (ValidationError, ValueError, TypeError):
        return set()
    if not evidence:
        return set()
    evidence_ids = {item.evidence_id for item in evidence}
    referenced_ids = {
        normalized
        for value in reentry.get("evidence_refs") or []
        if (normalized := " ".join(str(value or "").strip().split()))
    }
    if referenced_ids and not referenced_ids.issubset(evidence_ids):
        return set()
    return {
        normalized
        for value in reentry.get("source_goal_ids") or []
        if (normalized := " ".join(str(value or "").strip().split()))
    }


def acquisition_source_goal_ids(context: dict[str, Any] | None) -> set[str]:
    """Identify prior acquisition ownership without interpreting its result."""
    current = context or {}
    if not current.get("result_evidence_reentry"):
        return set()
    plan = current.get("canonical_plan_resolution") or {}
    return {
        goal_id for step in plan.get("steps") or []
        if step.get("step_purpose") == "acquire_information"
        for goal_id in step.get("source_goal_ids") or []
    }


def completed_work_step_evidence(
    context: dict[str, Any] | None, *, reentry_scope: PlannerReentryScope | None,
) -> dict[str, dict[str, Any]]:
    """Bind already-finished ordering dependencies, never infer Goal success.

    Exact source-Plan/Goal/step correlations and matching terminal observations
    discharge an AFTER edge. Incremental closure supplies its original typed
    Evidence; it must not fabricate a complete bundle or sibling terminal states.
    """
    if reentry_scope is None:
        return {}
    current = context or {}
    try:
        raw_bundle = current.get("execution_outcome_bundle")
        if raw_bundle is not None:
            bundle = ExecutionOutcomeBundle.model_validate(raw_bundle)
            source_plan_id = bundle.canonical_plan_id
            source_fingerprint = bundle.canonical_plan_fingerprint
            evidence = bundle.evidence
        else:
            incremental = current.get("incremental_terminal_evidence")
            if not isinstance(incremental, dict) or reentry_scope.trigger != "capability_result_reentry":
                return {}
            source_plan_id = incremental.get("source_plan_id")
            source_fingerprint = incremental.get("source_plan_fingerprint")
            evidence = [ExecutionEvidence.model_validate(incremental.get("evidence"))]
        terminal = {item.evidence_id: item for raw in current.get("trusted_terminal_evidence") or []
                    for item in [ToolResultEvidence.model_validate(raw)]}
    except (ValidationError, ValueError, TypeError):
        return {}
    plan = current.get("canonical_plan_resolution") or {}
    if not isinstance(plan, dict) or (
        source_plan_id != reentry_scope.source_plan_id
        or source_fingerprint != reentry_scope.source_plan_fingerprint
        or plan.get("plan_id") != source_plan_id
    ):
        return {}
    steps = {step["step_id"]: step for step in plan.get("steps") or []
             if isinstance(step, dict) and step.get("step_id")}
    refs, goals = set(reentry_scope.evidence_refs), set(reentry_scope.goal_ids)
    proved = {}
    for item in evidence:
        step, observed = steps.get(item.step_id), terminal.get(item.evidence_id)
        if not step or observed is None or item.observation is None:
            continue
        if (
            item.status != "completed" or item.evidence_id not in refs
            or not set(item.source_goal_ids).issubset(goals)
            or set(step.get("source_goal_ids") or []) != set(item.source_goal_ids)
            or step.get("capability_id") != item.capability_id
            or observed.tool_id != item.capability_id or observed.status != item.status
            or item.observation.status != "available" or not item.observation.schema_validated
            or observed.data != item.observation.data
            or observed.output_sha256 != item.observation.output_sha256
            or (raw_bundle is None and item.metadata.get("completion_qualification_required") is True
                and (item.completion_qualification is None
                     or item.completion_qualification.status != "established"))
        ):
            continue
        proved[item.step_id] = {
            "step_id": item.step_id, "evidence_id": item.evidence_id,
            "source_goal_ids": list(item.source_goal_ids), "status": item.status,
            "source_plan_id": source_plan_id,
            "source_plan_fingerprint": source_fingerprint,
        }
    return proved


def completed_acquisition_goal_ids(
    context: dict[str, Any] | None,
    *,
    reentry_scope: PlannerReentryScope | None,
) -> set[str]:
    """Release only exact source acquisition Goals for the next Planner decision.

    Status, source Plan, step ownership, and bounded observation must all agree.
    This establishes availability of Evidence, never the meaning of a predicate.
    The ordinary re-entry guard still checks live state and rejects replay.
    """
    current = context or {}
    source_goals = acquisition_source_goal_ids(current)
    if not source_goals or reentry_scope is None:
        return set()
    if current.get("execution_outcome_bundle") is None:
        proved = completed_work_step_evidence(current, reentry_scope=reentry_scope)
        plan = current.get("canonical_plan_resolution") or {}
        return {
            goal_id for goal_id in source_goals & set(reentry_scope.goal_ids)
            if (steps := [step for step in plan.get("steps") or []
                          if goal_id in (step.get("source_goal_ids") or [])])
            and all(step.get("step_purpose") == "acquire_information"
                    and step.get("step_id") in proved for step in steps)
        }
    try:
        bundle = ExecutionOutcomeBundle.model_validate(current.get("execution_outcome_bundle"))
        terminal = {
            item.evidence_id: item
            for raw in current.get("trusted_terminal_evidence") or []
            for item in [ToolResultEvidence.model_validate(raw)]
        }
    except (ValidationError, ValueError, TypeError):
        return set()
    plan = current.get("canonical_plan_resolution") or {}
    if (
        bundle.canonical_plan_id != reentry_scope.source_plan_id
        or bundle.canonical_plan_fingerprint != reentry_scope.source_plan_fingerprint
        or plan.get("plan_id") != bundle.canonical_plan_id
    ):
        return set()
    refs = set(reentry_scope.evidence_refs)
    completed: set[str] = set()
    for outcome in bundle.goal_outcomes:
        if outcome.goal_id not in source_goals or outcome.status != "completed":
            continue
        steps = [step for step in plan.get("steps") or []
                 if outcome.goal_id in (step.get("source_goal_ids") or [])]
        step_ids = {step.get("step_id") for step in steps}
        if (
            not step_ids or set(outcome.acquisition_step_ids) != step_ids
            or set(outcome.step_ids) != step_ids
            or any(step.get("step_purpose") != "acquire_information" for step in steps)
        ):
            continue
        evidence = [item for item in bundle.evidence if item.evidence_id in outcome.evidence_ids]
        if {item.step_id for item in evidence} != step_ids:
            continue
        if all(
            item.status == "completed"
            and item.evidence_id in refs
            and item.evidence_id in terminal
            and terminal[item.evidence_id].status == item.status
            and terminal[item.evidence_id].tool_id == item.capability_id
            and item.observation is not None
            and item.observation.status == "available"
            and item.observation.schema_validated
            and terminal[item.evidence_id].data == item.observation.data
            and terminal[item.evidence_id].output_sha256 == item.observation.output_sha256
            and any(step.get("step_id") == item.step_id
                    and step.get("capability_id") == item.capability_id for step in steps)
            for item in evidence
        ):
            completed.add(outcome.goal_id)
    return completed & set(reentry_scope.goal_ids)


def goal_cancellation_evidence_reentry_goal_ids(
    context: dict[str, Any] | None,
) -> set[str]:
    """Return Goals bound to Host-admitted cancellation control Evidence.

    The cancellation mechanism owns only the factual transition. This helper
    validates the bounded Evidence and grants the existing Planner permission to
    communicate from that state; it does not interpret the result itself.
    """

    if not isinstance(context, dict):
        return set()
    reentry = context.get("goal_cancellation_reentry")
    raw_evidence = context.get("trusted_goal_cancellation_evidence")
    if not isinstance(reentry, dict) or not isinstance(raw_evidence, list):
        return set()
    try:
        evidence = [GoalCancellationEvidence.model_validate(item) for item in raw_evidence]
    except (ValidationError, ValueError, TypeError):
        return set()
    if not evidence:
        return set()
    evidence_ids = {item.evidence_id for item in evidence}
    referenced_ids = {
        normalized
        for value in reentry.get("evidence_refs") or []
        if (normalized := " ".join(str(value or "").strip().split()))
    }
    if referenced_ids and not referenced_ids.issubset(evidence_ids):
        return set()
    evidence_goal_ids = {goal_id for item in evidence for goal_id in item.target_goal_ids}
    requested_goal_ids = {
        normalized
        for value in reentry.get("source_goal_ids") or []
        if (normalized := " ".join(str(value or "").strip().split()))
    }
    if requested_goal_ids and not requested_goal_ids.issubset(evidence_goal_ids):
        return set()
    return requested_goal_ids or evidence_goal_ids


def goal_cancellation_evidence_sibling_goal_ids(
    context: dict[str, Any] | None,
) -> set[str]:
    """Return still-open sibling Goals named by admitted cancellation Evidence.

    A shared stop can halt a coaffected sibling's Work, and a revoked multi-Goal
    confirmation releases its preserved Goals. Both stay open, so the same
    cancellation Evidence may re-enter the Planner for them as ordinary Goals,
    not as cancellation targets.
    """

    if not isinstance(context, dict) or not goal_cancellation_evidence_reentry_goal_ids(
        context
    ):
        return set()
    evidence = [
        GoalCancellationEvidence.model_validate(item)
        for item in context.get("trusted_goal_cancellation_evidence") or []
    ]
    target_goal_ids = {goal_id for item in evidence for goal_id in item.target_goal_ids}
    return {
        goal_id
        for item in evidence
        for goal_id in (*item.coaffected_goal_ids, *item.released_confirmation_goal_ids)
    } - target_goal_ids


@dataclass(frozen=True)
class PlannerGoalContext:
    """One immutable Goal/evidence projection shared by every Planner pass.

    The semantic meaning of the current Goal set, cancellation Evidence, and
    terminal-result re-entry must not drift between pass-specific resolver code.
    """

    expected_goal_ids: tuple[str, ...]
    authoritative_goals: tuple[dict[str, Any], ...]
    cancellation_reentry_goal_ids: frozenset[str]
    result_reentry_goal_ids: frozenset[str]
    response_goal_ids: tuple[str, ...]
    response_only: bool
    requires_execution: bool
    future_goal_times: tuple[tuple[str, int], ...] = ()


def goal_readiness_times(goals: list[dict[str, Any]] | tuple[dict[str, Any], ...]) -> dict[str, int]:
    """Read exact typed readiness instants without interpreting time semantics.

    This does not interpret deadlines, prose, or provider due-time arguments.
    A timer for monitoring already-running Work has no such readiness binding.
    """
    result: dict[str, int] = {}
    for goal in goals:
        binding = _goal_binding_map(goal).get("ready_at")
        if not binding:
            continue
        value = binding.get("value")
        if not isinstance(value, str):
            raise ValueError("ready_at must be an explicit timezone-qualified timestamp")
        ready = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if ready.tzinfo is None:
            raise ValueError("ready_at requires an explicit timezone")
        due_ms = int(ready.timestamp() * 1000)
        result[str(goal["goal_id"])] = due_ms
    return result


def future_goal_readiness_times(goals: list[dict[str, Any]] | tuple[dict[str, Any], ...]) -> dict[str, int]:
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    return {goal_id: due_ms for goal_id, due_ms in goal_readiness_times(goals).items() if due_ms > now_ms}


def planner_goal_context(
    context: dict[str, Any] | None,
    *,
    reentry_scope: PlannerReentryScope | None = None,
) -> PlannerGoalContext:
    """Project canonical Goal/evidence truth once for either Planner depth.

    Result-Evidence re-entry deliberately re-opens the executable catalog rather
    than forcing a response-only callback: after trusted state changes, the same
    Planner may answer, plan genuinely new follow-up Work, clarify, wait, or do
    nothing.  The Host's re-entry guard rejects replay of the completed Work.
    """

    current = context if isinstance(context, dict) else {}
    full_expected = tuple(expected_goal_ids(current))
    full_goals = canonical_goal_grounding(current)
    if reentry_scope is not None and current.get("goal_association_resolution") is None:
        # A trusted state wake continues already-owned Goals. It is not a new
        # user turn or a fresh GA decision, including after task-store restore.
        opportunity = CognitiveOpportunity.model_validate(current.get("cognitive_opportunity"))
        if (
            not reentry_scope.opportunity_id
            or opportunity.opportunity_id != reentry_scope.opportunity_id
            or set(opportunity.goal_ids) != set(reentry_scope.goal_ids)
        ):
            raise ValueError("Retained Goal re-entry requires an exact trusted opportunity")
        retained: dict[str, dict[str, Any]] = {}
        for item in current.get("active_goal_snapshots") or []:
            if not isinstance(item, dict) or item.get("goal_id") not in reentry_scope.goal_ids:
                continue
            snapshot = ActiveGoalSnapshot.model_validate(item)
            if (
                snapshot.goal_id in retained
                or snapshot.goal.goal_id != snapshot.goal_id
                or snapshot.responsibility_status != "open"
                or snapshot.goal.responsibility_status != "open"
            ):
                raise ValueError("Retained Goal re-entry requires one current open snapshot per Goal")
            retained[snapshot.goal_id] = item
        if set(retained) != set(reentry_scope.goal_ids):
            raise ValueError("Retained Goal re-entry lacks an exact current Goal snapshot")
        full_expected = reentry_scope.goal_ids
        full_goals = canonical_goal_grounding(
            {**current, "active_goal_snapshots": list(retained.values()), "recent_goal_snapshots": []},
            retained_goal_ids=full_expected,
        )
    cancellation_goal_ids = frozenset(goal_cancellation_evidence_reentry_goal_ids(current))
    result_goal_ids = frozenset(result_evidence_reentry_goal_ids(current))
    if reentry_scope is not None:
        expected = tuple(reentry_scope.goal_ids)
        unknown = set(expected) - set(full_expected)
        if unknown:
            raise ValueError(
                "Planner re-entry scope references Goals absent from Goal Association: "
                + ",".join(sorted(unknown))
            )
        goals_by_id = {
            " ".join(str(goal.get("goal_id") or "").strip().split()): goal
            for goal in full_goals
            if isinstance(goal, dict)
        }
        missing_grounding = set(expected) - set(goals_by_id)
        if missing_grounding:
            raise ValueError(
                "Planner re-entry scope lacks canonical Goal grounding: "
                + ",".join(sorted(missing_grounding))
            )
        goals = [goals_by_id[goal_id] for goal_id in expected]
        scope_ids = frozenset(expected)
        if reentry_scope.trigger in {
            "capability_result_reentry",
            "post_execution",
        }:
            if result_goal_ids != scope_ids:
                raise ValueError(
                    "Planner result-Evidence re-entry context does not match typed scope"
                )
            result_goal_ids = scope_ids
            cancellation_goal_ids = frozenset()
        elif reentry_scope.trigger == "goal_cancellation_reentry":
            # Targets are reported as cancelled; coaffected or released siblings
            # named by the same Evidence stay ordinary open Goals in scope.
            sibling_goal_ids = goal_cancellation_evidence_sibling_goal_ids(current)
            if not cancellation_goal_ids or not scope_ids <= (
                cancellation_goal_ids | sibling_goal_ids
            ):
                raise ValueError("Planner cancellation re-entry context does not match typed scope")
            cancellation_goal_ids = cancellation_goal_ids & scope_ids
            result_goal_ids = frozenset()
        else:
            cancellation_goal_ids = frozenset()
            result_goal_ids = frozenset()
    else:
        expected = full_expected
        goals = full_goals
    response_only, requires_execution = planner_goal_execution_requirements(goals)
    future_times = future_goal_readiness_times(goals)
    for goal_id in cancellation_goal_ids:
        future_times.pop(goal_id, None)
    response_goal_ids = set(planner_response_goal_ids(goals)) | set(cancellation_goal_ids)
    response_goal_ids.update(future_times)

    if cancellation_goal_ids:
        _, requires_execution = planner_goal_execution_requirements([
            goal for goal in goals if goal.get("goal_id") not in cancellation_goal_ids
        ])
        if set(cancellation_goal_ids) == set(expected):
            response_only = True

    if result_goal_ids and set(result_goal_ids) == set(expected):
        recoverable_goal_ids = set(recoverable_result_reentry_goal_ids(context)) & set(
            result_goal_ids
        )
        response_only = False
        requires_execution = bool(recoverable_goal_ids)
        response_goal_ids = (
            set(expected) - recoverable_goal_ids
            - completed_acquisition_goal_ids(current, reentry_scope=reentry_scope)
        )

    if future_times:
        # Preserve catalog availability; only the explicitly future Goal's Work
        # is withheld. Ready independent siblings retain their normal contract.
        _, requires_execution = planner_goal_execution_requirements([
            goal for goal in goals
            if goal.get("goal_id") not in set(future_times) | cancellation_goal_ids
        ])
        response_goal_ids.update(future_times)

    return PlannerGoalContext(
        expected_goal_ids=expected,
        authoritative_goals=tuple(goals),
        cancellation_reentry_goal_ids=cancellation_goal_ids,
        result_reentry_goal_ids=result_goal_ids,
        response_goal_ids=tuple(sorted(response_goal_ids)),
        response_only=response_only,
        requires_execution=requires_execution,
        future_goal_times=tuple(sorted(future_times.items())),
    )


def situation_prompt_projection(context: dict[str, Any] | None) -> dict[str, Any]:
    """Return only a validated bounded Situation projection for model prompts."""

    current = context if isinstance(context, dict) else {}
    raw = current.get("situation")
    if not isinstance(raw, dict):
        return {}
    try:
        return SituationProjection.model_validate(raw).prompt_projection()
    except ValidationError:
        return {}


def situation_source_observations(context: dict[str, Any] | None) -> dict[str, str]:
    """Return citable current perception interpretations by ID.

    Only established interpretations grounded entirely in perception can say where
    an unstated resource is. The decoder offers these IDs and Host admits only them.
    """

    raw = (context if isinstance(context, dict) else {}).get("situation")
    if not isinstance(raw, dict):
        return {}
    try:
        situation = SituationProjection.model_validate(raw)
    except ValidationError:
        return {}
    perception_refs = {item.reference_id for item in situation.source_refs if item.kind == "perception"}
    return {
        item.interpretation_id: item.value
        for item in situation.interpretations
        if item.epistemic_status == "established" and set(item.source_refs) <= perception_refs
    }



def recent_dialogue_prompt_projection(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep exact prior surface dialogue and its provenance, without retired labels."""

    records: list[dict[str, Any]] = []
    for item in history[-6:]:
        role = str(item.get("role") or "").strip().lower()
        text = item.get("text")
        if role not in {"user", "assistant"} or not isinstance(text, str) or not text.strip():
            continue
        metadata = item.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        if role == "user" and metadata.get("cognitive_gateway_admission") == "suppress":
            continue
        record: dict[str, Any] = {"role": role, "text": text}
        for name in ("sid", "ts_ms", "conversation_id"):
            if name in item:
                record[name] = copy.deepcopy(item[name])
        record["metadata"] = {
            name: copy.deepcopy(metadata[name])
            for name in (
                "source", "turn_id", "fast_activity_id", "delivery_role", "speech_act",
                "truth_stage", "evidence_bound", "phase", "source_goal_ids",
                "source_responsibility_refs", "canonical_plan_id", "cognitive_gateway_admission",
            )
            if name in metadata
        }
        records.append(record)
    return records


NO_SUPPORTING_RECORD = "no_supplied_record_establishes_this_answer"


@dataclass
class PlannerFactSources:
    """Request-local names for records already visible to this Planner invocation."""

    descriptions: dict[str, Any]
    observation_ids: dict[str, str]
    context_ids: dict[str, str]

    @classmethod
    def from_request(cls, request: CognitiveWorkRequest) -> PlannerFactSources:
        descriptions: dict[str, Any] = {}
        context_ids: dict[str, str] = {}
        dialogue = recent_dialogue_prompt_projection(request.history)
        for i, row in enumerate((r for r in dialogue if r["role"] == "user"), 1):
            key = f"dialogue{i}"
            descriptions[key] = row["text"]
            context_ids[key] = str(row.get("sid") or "")
        for i, entry in enumerate(role_memory_entries(request.context, role="planner"), 1):
            key = f"memory{i}"
            descriptions[key] = entry["text"]
            context_ids[key] = str(entry.get("id") or "")
        allowed = situation_source_observations(request.context)
        observation_ids = {}
        for i, entry in enumerate(situation_prompt_projection(request.context).get("interpretations", []), 1):
            ref = entry["interpretation_id"]
            if ref in allowed:
                key = f"observation{i}"
                descriptions[key] = {"property": entry["relation"], "value": entry["value"]}
                observation_ids[key] = ref
        return cls(descriptions, observation_ids, context_ids)

    def restore_decisions(self, raw: dict[str, Any]) -> dict[str, list[str]]:
        """Restore canonical fields from wire-validated choices; retain known context source IDs."""
        context_sources = {}
        for ref, decision in raw.get("responsibility_decisions", {}).items():
            selected = decision.pop("supporting_facts", None)
            if selected is None:
                continue
            observed = [self.observation_ids[key] for key in selected if key in self.observation_ids]
            if observed and decision["decision"] == "answer":
                decision["decision"] = "answer_from_perception"
            decision["observed_refs"] = observed
            decision["answer_source"] = PERCEIVED_ANSWER_SOURCE if observed else OTHER_ANSWER_SOURCE
            sources = [self.context_ids[key] for key in selected if self.context_ids.get(key)]
            if sources:
                context_sources[ref] = sources
        return context_sources


def evidence_bound_dialogue(
    context: dict[str, Any] | None,
    *,
    fallback_history: list[dict[str, Any]] | None = None,
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Return delivered, Host-marked post-execution speech for Goal continuity."""

    context = context or {}
    history = context.get("history")
    if not isinstance(history, list):
        history = fallback_history if isinstance(fallback_history, list) else []
    out: list[dict[str, Any]] = []
    for item in history:
        if not isinstance(item, dict) or item.get("role") != "assistant":
            continue
        metadata = item.get("metadata")
        if not isinstance(metadata, dict):
            continue
        if (
            metadata.get("evidence_bound") is not True
            or str(metadata.get("source") or "").strip()
            != "evidence_bound_tool_result_interpretation"
        ):
            continue
        text = str(item.get("text") or "")
        if not text.strip():
            continue
        out.append(
            {
                "text": text,
                "source_goal_ids": [
                    normalized
                    for value in metadata.get("source_goal_ids") or []
                    if (normalized := " ".join(str(value or "").strip().split()))
                ],
                "canonical_plan_id": str(metadata.get("canonical_plan_id") or ""),
                "source": "evidence_bound_tool_result_interpretation",
            }
        )
    return out[-max(1, int(limit)) :]


def planner_context_capability_eligible(item: Any, context: dict[str, Any]) -> bool:
    """Honor provider-declared nonempty Planner context prerequisites.

    This is a catalog projection guard, not semantic capability selection. A
    Capability that can operate only over already-supplied trusted context must
    not be advertised when that context is absent, because the Planner may not
    invent future Evidence to satisfy the prerequisite.
    """

    hints = getattr(item, "hints", None) or {}
    requirements = hints.get("planner_context_requirements")
    if not isinstance(requirements, dict):
        return True
    required_nonempty = requirements.get("nonempty") or []
    if not isinstance(required_nonempty, list):
        return False
    return all(bool(context.get(str(key))) for key in required_nonempty)


def fast_capability_payload(item: Any, *, include_side_effect_free: bool = False) -> dict[str, Any]:
    """Project one catalog entry onto the Planner's read-only capability surface."""

    payload = {
        "capability_id": item.capability_id,
        "description": item.description,
        "input_schema": item.input_schema,
        "requires_confirmation": item.requires_confirmation,
        "execution_constraints": dict(item.execution_constraints),
        "can_run_parallel": item.can_run_parallel,
        "parallel_metadata_declared": item.parallel_metadata_declared,
        "exclusive_group": item.exclusive_group,
        "resource_claims": list(item.resource_claims),
        "effects": list(item.effects),
        "safety_class": item.safety_class,
        "behavior_domains": list(item.behavior_domains),
        "hints": dict(item.hints),
    }
    if include_side_effect_free:
        payload["idempotent"] = bool(getattr(item, "idempotent", False))
        payload["side_effect_free"] = bool(getattr(item, "side_effect_free", False))
    return payload


def cancellation_capability_facts(entries: list[Any]) -> list[dict[str, Any]]:
    """Catalog truth for control reporting, without granting executable scope."""
    return [
        {
            "capability_id": item.capability_id,
            "description": item.description,
            "available": item.available,
            "interaction_executable": item.interaction_executable,
        }
        for item in entries
    ]


def auxiliary_social_capability_payloads(entries: list[Any]) -> list[dict[str, Any]]:
    """Project catalog-qualified social-expression candidates for Social Cognition.

    This is a read-only catalog filter. It never grants Planner authority over an
    optional expression. Social Cognition alone decides whether a candidate belongs
    in a communicative act; Runtime still validates and executes the exact proposal.
    Explicit behavior-domain and parallel-safety declarations prevent Social
    Cognition from borrowing an arbitrary body Capability for expression.
    """

    projected: list[dict[str, Any]] = []
    for item in entries:
        domains = {
            str(value).strip().lower()
            for value in (getattr(item, "behavior_domains", None) or [])
            if str(value).strip()
        }
        if (
            not getattr(item, "available", False)
            or not getattr(item, "interaction_executable", False)
            or "social_attention" not in domains
            or bool(getattr(item, "requires_confirmation", False))
            or getattr(item, "can_run_parallel", None) is not True
            or not bool(getattr(item, "parallel_metadata_declared", False))
        ):
            continue
        input_schema = getattr(item, "input_schema", None)
        if not isinstance(input_schema, dict):
            continue
        try:
            reject_forbidden_low_level_fields(input_schema)
            constraints = getattr(item, "execution_constraints", None) or {}
            reject_forbidden_low_level_fields(constraints)
        except ValueError:
            continue
        projected.append(
            {
                "capability_id": str(item.capability_id),
                "description": str(item.description),
                "when_not_to_use": (getattr(item, "hints", None) or {}).get("when_not_to_use", ""),
                "execution_constraints": copy.deepcopy(constraints),
                "input_schema": copy.deepcopy(input_schema),
                "can_run_parallel": True,
                "parallel_metadata_declared": True,
                "exclusive_group": getattr(item, "exclusive_group", None),
                "resource_claims": list(getattr(item, "resource_claims", None) or []),
                "behavior_domains": list(item.behavior_domains),
            }
        )
    return projected


def trusted_target_prompt_context(context: dict[str, Any]) -> dict[str, Any]:
    """Project only trusted target-realization evidence for Planner HOW.

    Person/addressee meaning remains UMI-owned WHAT. Planner may receive only the
    opaque current target reference needed to realize a provider-declared target
    argument; social style, recent expressions, and optional-expression candidates
    are intentionally absent from this projection.
    """

    return {"target_evidence": trusted_target_evidence(context)}


def trusted_target_ref(context: dict[str, Any]) -> str:
    """The one current trusted target a provider target argument must copy, or ""."""

    target_context = context.get("planner_target_evidence_context")
    evidence = target_context.get("target_evidence") if isinstance(target_context, dict) else None
    target = evidence.get("target") if isinstance(evidence, dict) and evidence.get("available") else None
    return str(target.get("target_ref") or "").strip() if isinstance(target, dict) else ""


def realizable_with_current_target(item: Any, target_ref: str) -> bool:
    """A Capability whose required target can only be copied from trusted target evidence
    is unavailable while no such evidence exists (live 2026-10-13: with no trusted
    target, "转过来看着我" was planned with a scene object's id and Host rejected it)."""

    schema = getattr(item, "input_schema", None)
    required = schema.get("required") or [] if isinstance(schema, dict) else []
    return bool(target_ref) or "target_ref" not in required


def auxiliary_social_prompt_context(
    context: dict[str, Any],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return bounded scene/style/history input owned by Social Cognition."""

    mind = context.get("mind")
    raw_style = mind.get("social_interaction_style") if isinstance(mind, dict) else None
    style = (
        {
            key: raw_style[key]
            for key in ("expressiveness", "repetition_guidance", "restraint")
            if key in raw_style
        }
        if isinstance(raw_style, dict) and raw_style.get("owner_approved") is True
        else {}
    )
    target_evidence = trusted_target_prompt_context(context)["target_evidence"]
    recent = [
        {
            key: item[key]
            for key in (
                "capability_id",
                "semantic_args",
                "social_function",
                "anchor_id",
                "execution_claim",
            )
            if key in item
        }
        for item in (context.get("recent_auxiliary_behavior_evidence") or [])[-12:]
        if isinstance(item, dict)
    ]
    skill = context.get(SOCIAL_SKILL_CONTEXT_KEY)
    return {
        "eligible_capabilities": candidates,
        "target_evidence": target_evidence,
        "social_interaction_style": style,
        "recent_auxiliary_behavior_evidence": recent,
        **({SOCIAL_SKILL_CONTEXT_KEY: {key: value for key, value in skill.items() if key != "available"}}
           if isinstance(skill, dict) and skill.get("available") is True else {}),
    }


async def fast_capability_context(catalog: Any, request: CognitiveWorkRequest, loaded_ids: tuple[str, ...] = ()):
    """Keep the available library index and retrieve exact selected contracts.

    This read-only lookup never chooses a capability, changes a Plan, or grants
    runtime permission. The model may request one bounded detail batch before
    authoring its complete planning decision.
    """
    context = request.context if isinstance(request.context, dict) else {}
    common = [
        item for item in await catalog.prompt_entries(scope="common", refresh=False)
        if is_planner_step_capability(item.capability_id)
        and planner_context_capability_eligible(item, context)
    ]
    entries = [
        item for item in await catalog.prompt_entries(scope="index", refresh=False)
        if is_planner_step_capability(item.capability_id)
        and planner_context_capability_eligible(item, context)
    ]
    by_id = {item.capability_id: item for item in entries}
    if len(loaded_ids) != len(set(loaded_ids)) or any(key not in by_id for key in loaded_ids):
        raise ValueError("Capability lookup requires unique exact current catalog IDs")
    request = request.model_copy(deep=True)
    request.context["capability_index"] = [
        {"capability_id": item.capability_id, "description": item.description,
         "available": item.available, "interaction_executable": item.interaction_executable,
         "requires_confirmation": item.requires_confirmation,
         "restricted": item.prompt_tier_locked,
         "when_to_use": item.hints.get("when_to_use", ""),
         "when_not_to_use": item.hints.get("when_not_to_use", "")}
        for item in entries
    ]
    request.context["capability_details_loaded"] = list(loaded_ids)
    merged = {item.capability_id: item for item in common}
    merged.update({key: by_id[key] for key in loaded_ids if not by_id[key].prompt_tier_locked})
    return request, list(merged.values()), entries


_LIBRARY_SEARCH_STOP_WORDS = frozenset(
    "a an and are as at be by for from in into is it its of on one or that the this to with".split()
)


def _library_search_stem(word: str) -> str:
    """Light English suffix folding so "sing" meets a declared "singing" mode."""
    for suffix in ("ing", "ed", "s"):
        if word.endswith(suffix) and not word.endswith("ss") and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _library_search_terms(text: str) -> list[str]:
    # Consume the possessive with its owner so unrelated contracts cannot match on "s".
    words = re.findall(r"([a-z]+)(?:['’]s\b)?", text.lower().replace("_", " "))
    return [_library_search_stem(word) for word in words if word not in _LIBRARY_SEARCH_STOP_WORDS]


def _contract_enum_vocabulary(schema: Any, limit: int = 64) -> list[str]:
    """String enum values a contract declares for its arguments (its own vocabulary)."""
    found: list[str] = []
    stack = [schema]
    while stack and len(found) < limit:
        node = stack.pop()
        if isinstance(node, dict):
            found.extend(value for value in node.get("enum") or [] if isinstance(value, str))
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return found[:limit]


def search_capability_library(
    needs: list[str], entries: list[Any], *, loaded_ids: set[str], per_need: int = 3, limit: int = 8,
) -> list[str]:
    """Rank unloaded library contracts against the Planner's own unmet-need wording.

    BM25 over each contract's ID, description, when-to-use text and declared argument enum
    values (for example a vocal provider's supported modes). Retrieval only
    decides which contracts the Planner reads next; it never chooses what executes.
    Restricted, unavailable and non-executable entries are never returned.
    """
    candidates = [
        item for item in entries
        if item.capability_id not in loaded_ids and item.available and item.interaction_executable
        and not item.prompt_tier_locked and is_planner_step_capability(item.capability_id)
    ]
    documents = [_library_search_terms(" ".join((
        item.capability_id, item.description or "", str((item.hints or {}).get("when_to_use") or ""),
        *_contract_enum_vocabulary(item.input_schema),
    ))) for item in candidates]
    if not documents:
        return []
    average = sum(map(len, documents)) / len(documents) or 1.0
    frequency = Counter(term for document in documents for term in set(document))
    found: list[str] = []
    for need in needs:
        terms = _library_search_terms(need)
        scored = []
        for item, document in zip(candidates, documents):
            counts = Counter(document)
            score = sum(
                math.log(1 + (len(documents) - frequency[term] + 0.5) / (frequency[term] + 0.5))
                * counts[term] * 2.5 / (counts[term] + 1.5 * (0.25 + 0.75 * len(document) / average))
                for term in terms if term in counts
            )
            if score > 0:
                scored.append((-score, item.capability_id))
        for _, capability_id in sorted(scored)[:per_need]:
            if capability_id not in found:
                found.append(capability_id)
    return found[:limit]
