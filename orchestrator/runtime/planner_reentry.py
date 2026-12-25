"""Pure Host policy for Planner re-entry from trusted runtime Evidence.

This module does not decide Goal meaning, author speech, invoke Planner, or mutate
Runtime. It projects and validates the immutable provenance that the Host must
supply when a meaningful runtime transition reactivates the existing Planner.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from shared.chromie_contracts.core_interpretation import (
    CognitiveResponsibilityProposal,
)
from shared.chromie_contracts.execution_outcome import (
    ExecutionEvidence, ExecutionOutcomeBundle, aggregate_execution_status,
    goal_completion_qualification_summary,
)
from shared.chromie_contracts.interaction import InteractionResponse
from shared.chromie_contracts.plan import CanonicalPlan, SocialCommunicationNeed, canonical_plan_fingerprint
from shared.chromie_contracts.tool_result import ToolResultEvidence


def _normalized_text(value: object) -> str:
    return " ".join(str(value or "").strip().split())


def reentry_answer_dependencies(
    plan: CanonicalPlan, source: CanonicalPlan, evidence_refs: set[str],
) -> dict[str, list[dict[str, Any]]]:
    """Project only dependencies already proved by the Planner's scoped result.

    A respond decision can discharge an earlier read. A proposal for more
    Work, a limitation or an unrelated answer cannot substitute for it.
    """
    answered = {
        item.goal_id for item in plan.goal_outcomes
        if item.disposition == "respond" and item.coverage == "complete"
        and item.satisfaction and item.goal_id in item.satisfaction.satisfied_goal_ids
        and not item.satisfaction.unmet_requirements and not item.satisfaction.unmet_goal_ids
    }
    if not answered or plan.time_conditions:
        return {}
    fingerprint = canonical_plan_fingerprint(source)
    bindings = {}
    for need in plan.communication_needs:
        if (need.owner != "planner" or need.kind != "answer" or need.reference_id != plan.plan_id
                or not need.source_goal_ids or not answered.issuperset(need.source_goal_ids)):
            continue
        dependencies = need.facts.get("completed_work_dependencies") or []
        if dependencies and all(
            item.get("source_plan_id") == source.plan_id and item.get("source_plan_fingerprint") == fingerprint
            and item.get("status") == "completed" and item.get("evidence_id") in evidence_refs
            and set(need.source_goal_ids) <= set(item.get("source_goal_ids") or [])
            for item in dependencies
        ):
            bindings[need.need_id] = [
                {"step_id": item["step_id"], "evidence_id": item["evidence_id"],
                 "goal_ids": list(need.source_goal_ids)} for item in dependencies
            ]
    return bindings


def pending_terminal_answers(
    source: InteractionResponse, plan: CanonicalPlan, bundle: ExecutionOutcomeBundle,
    selected_evidence_ids: set[str],
) -> list[SocialCommunicationNeed]:
    """Release only the original pending answers whose ordered Work has settled.

    The final SC turn has no executable steps of its own. Keep the original
    Need and prerequisite identities, changing only when it can be spoken.
    """
    pending = source.metadata.get("pending_communication_need_ids")
    if not pending:
        return []
    if (source.interaction_id != bundle.interaction_id
            or source.metadata.get("canonical_plan_id") != plan.plan_id
            or bundle.canonical_plan_id != plan.plan_id
            or source.metadata.get("canonical_plan_fingerprint") != bundle.canonical_plan_fingerprint
            or canonical_plan_fingerprint(plan) != bundle.canonical_plan_fingerprint):
        raise ValueError("pending communication does not match the executed plan")

    settled = set()
    for outcome in bundle.goal_outcomes:
        if (outcome.status != "completed" or outcome.unresolved_step_ids
                or outcome.requires_planner_continuation or not outcome.evidence_ids
                or not selected_evidence_ids.issuperset(outcome.evidence_ids)):
            continue
        qualification = goal_completion_qualification_summary(bundle, outcome)
        if not qualification["required"] or qualification["established"]:
            settled.add(outcome.goal_id)
    steps = {step.step_id: step for step in plan.steps}
    completed_steps = {
        item.step_id: {
            "step_id": item.step_id, "evidence_id": item.evidence_id,
            "source_goal_ids": list(item.source_goal_ids), "status": item.status,
            "source_plan_id": plan.plan_id, "source_plan_fingerprint": bundle.canonical_plan_fingerprint,
        }
        for item in bundle.evidence
        if item.evidence_id in selected_evidence_ids and item.status == "completed"
        and item.source_goal_ids and settled.issuperset(item.source_goal_ids)
        and item.step_id in steps and steps[item.step_id].capability_id == item.capability_id
        and set(steps[item.step_id].source_goal_ids) == set(item.source_goal_ids)
    }
    return [
        need.model_copy(deep=True, update={
            "delivery_phase": "immediate",
            "facts": {**need.facts, "completed_work_dependencies": [
                completed_steps[key] for key in need.after_step_ids
            ]},
        })
        for need in plan.communication_needs
        if need.need_id in pending and need.owner == "planner" and need.kind == "answer"
        and need.reference_id == plan.plan_id and need.delivery_phase == "final"
        and need.after_step_ids and not need.before_step_ids
        and need.source_goal_ids and settled.issuperset(need.source_goal_ids)
        and completed_steps.keys() >= set(need.after_step_ids)
    ]


def terminal_result_waits_for_batch_closure(
    *,
    source_capability_count: int,
    status: str,
    evidence: ExecutionEvidence | None = None,
) -> bool:
    """Wait only while a successful result still lacks its committed qualification.

    Provider progress and failures retain their existing immediate path. A completed
    provider event alone proves no outcome: exact closure must validate its observation
    and establish its committed completion policy. Independent qualified results need
    not wait for unrelated siblings. Missing provider postconditions still wait for the
    aggregate closure that collects them, including for a single body Capability.
    """

    if source_capability_count < 1 or _normalized_text(status) != "completed":
        return False
    return not (
        evidence is not None
        and evidence.status == "completed"
        and evidence.observation is not None
        and evidence.observation.status == "available"
        and evidence.observation.schema_validated
        and evidence.completion_qualification is not None
        and evidence.completion_qualification.status == "established"
    )


def execution_outcome_user_text(
    source_response: InteractionResponse,
    plan: object,
) -> str:
    """Recover the immutable originating user text for result-bound cognition."""

    metadata = (
        source_response.metadata
        if isinstance(source_response.metadata, dict)
        else {}
    )
    envelope = metadata.get("user_turn_envelope")
    original_input = (
        envelope.get("original_input")
        if isinstance(envelope, dict)
        else None
    )
    normalized_input = (
        envelope.get("normalized_input")
        if isinstance(envelope, dict)
        else None
    )
    if isinstance(original_input, dict):
        original_text = original_input.get("text")
        normalized_text = (
            normalized_input.get("text")
            if isinstance(normalized_input, dict)
            else None
        )
        if (
            isinstance(original_text, str)
            and original_text
            and (
                not isinstance(normalized_text, str)
                or _normalized_text(original_text)
                == _normalized_text(normalized_text)
            )
        ):
            return original_text
    if isinstance(normalized_input, dict):
        text = str(normalized_input.get("text") or "").strip()
        if text:
            return text
    return str(getattr(plan, "goal_summary", "") or "").strip()


def incremental_execution_outcome_truth(
    *,
    evidence: ExecutionEvidence,
    plan: CanonicalPlan,
) -> dict[str, Any]:
    """Project current execution truth for one terminal Evidence re-entry.

    Incremental re-entry occurs before the complete outcome bundle exists.  The
    Host can nevertheless project the exact terminal step, the still-unresolved
    sibling steps of each scoped Goal, and the already-mechanical completion
    qualification.  This supplies facts only; Planner remains the sole owner of
    user-visible wording and any next Work.
    """

    plan_steps = {step.step_id: step for step in plan.steps}
    source_step = plan_steps.get(evidence.step_id)
    if source_step is None:
        raise ValueError("incremental Evidence step is absent from source Plan")
    if not set(evidence.source_goal_ids).issubset(source_step.source_goal_ids):
        raise ValueError("incremental Evidence Goal binding differs from source Plan")

    required = evidence.metadata.get("completion_qualification_required") is True
    qualification = evidence.completion_qualification
    qualification_summary = {
        "required": required,
        "established": bool(required)
        and qualification is not None
        and qualification.status == "established",
        "qualifications": (
            [
                {
                    "evidence_id": evidence.evidence_id,
                    "status": (
                        qualification.status
                        if qualification is not None
                        else "unknown"
                    ),
                    "claim": (
                        qualification.claim if qualification is not None else ""
                    ),
                    "reason_codes": (
                        list(qualification.reason_codes)
                        if qualification is not None
                        else [
                            str(
                                evidence.metadata.get(
                                    "completion_evidence_gate_reason"
                                )
                                or "completion_qualification_missing"
                            )
                        ]
                    ),
                }
            ]
            if required
            else []
        ),
    }

    goal_outcomes: list[dict[str, Any]] = []
    for goal_id in evidence.source_goal_ids:
        step_ids = [
            step.step_id for step in plan.steps if goal_id in step.source_goal_ids
        ]
        if evidence.step_id not in step_ids:
            raise ValueError(
                "incremental Evidence references a Goal not bound to its source step"
            )
        unresolved_step_ids = [
            step_id for step_id in step_ids if step_id != evidence.step_id
        ]
        statuses = [evidence.status, *("not_run" for _ in unresolved_step_ids)]
        goal_outcomes.append(
            {
                "goal_id": goal_id,
                "status": aggregate_execution_status(statuses),
                "reason_codes": (
                    [str(evidence.reason_code)] if evidence.reason_code else []
                ),
                "evidence_ids": [evidence.evidence_id],
                "completed_step_ids": (
                    [evidence.step_id] if evidence.status == "completed" else []
                ),
                "unresolved_step_ids": unresolved_step_ids,
                "requires_planner_continuation": any(
                    step.step_purpose == "acquire_information"
                    for step in plan.steps if goal_id in step.source_goal_ids
                ) or any(
                    item.goal_id == goal_id and item.satisfaction is not None
                    and (item.satisfaction.unmet_requirements
                         or goal_id in item.satisfaction.unmet_goal_ids)
                    for item in plan.goal_outcomes
                ),
                "completion_qualification": qualification_summary,
            }
        )

    observation = evidence.observation
    return {
        "outcome_id": f"incremental:{evidence.evidence_id}",
        "aggregate_status": aggregate_execution_status(
            [item["status"] for item in goal_outcomes]
        ),
        "goal_outcomes": goal_outcomes,
        "evidence": [
            {
                "evidence_id": evidence.evidence_id,
                "capability_id": evidence.capability_id,
                "source_goal_ids": list(evidence.source_goal_ids),
                "status": evidence.status,
                "reason_code": str(evidence.reason_code or ""),
                "observation_status": (
                    observation.status if observation is not None else "none"
                ),
                "provider_retryability": dict(
                    evidence.metadata.get("provider_retryability") or {}
                ),
            }
        ],
    }


def terminal_evidence_relevance(
    *,
    source_response: InteractionResponse,
    evidence: ExecutionEvidence,
    goal_bindings: Sequence[Mapping[str, Any]],
) -> tuple[bool, str]:
    """Check that terminal Evidence still belongs to current open Responsibility.

    The Evidence remains valid history even when this check fails. The result only
    governs whether that historical fact may authorize a new Planner decision now.
    """

    metadata = (
        source_response.metadata
        if isinstance(source_response.metadata, dict)
        else {}
    )
    expected_plan_id = str(metadata.get("canonical_plan_id") or "").strip()
    expected_fingerprint = str(
        metadata.get("canonical_plan_fingerprint") or ""
    ).strip()
    if not expected_plan_id or not expected_fingerprint:
        return False, "source_plan_binding_missing"

    bindings = {
        str(item.get("goal_id") or "").strip(): item
        for item in goal_bindings
        if str(item.get("goal_id") or "").strip()
    }
    if evidence.reason_code == "value_judgment_declined":
        # Value Judgment decided not to act and SC already declined; a re-plan would
        # route around that authority (VALUE-JUDGMENT-001).
        return False, "value_judgment_declined"
    if not evidence.source_goal_ids:
        return False, "source_goal_binding_missing"
    for goal_id in evidence.source_goal_ids:
        binding = bindings.get(goal_id)
        if not binding or binding.get("found") is not True:
            return False, "goal_binding_missing"
        if str(binding.get("responsibility_status") or "") != "open":
            return False, "goal_responsibility_terminal"
        if str(binding.get("canonical_plan_id") or "") != expected_plan_id:
            return False, "canonical_plan_superseded"
        if (
            str(binding.get("canonical_plan_fingerprint") or "")
            != expected_fingerprint
        ):
            return False, "canonical_plan_superseded"
        request_ids = {
            str(item).strip()
            for item in binding.get("request_ids") or ()
            if str(item).strip()
        }
        if evidence.request_id not in request_ids:
            return False, "request_binding_superseded"
    return True, "current"



def provider_state_relevance(
    *,
    source_response: InteractionResponse,
    request_id: str,
    source_goal_ids: Sequence[str],
    goal_bindings: Sequence[Mapping[str, Any]],
) -> tuple[bool, str]:
    """Check that a live provider-state event still belongs to current Work.

    Provider progress is observational Runtime state, not completion Evidence.  It may
    reactivate Planner only while the originating request is still bound to the same
    open Responsibility and canonical Plan.
    """

    normalized_request_id = str(request_id or "").strip()
    normalized_goal_ids = [
        str(value).strip() for value in source_goal_ids if str(value).strip()
    ]
    if not normalized_request_id or not normalized_goal_ids:
        return False, "source_binding_missing"
    metadata = (
        source_response.metadata
        if isinstance(source_response.metadata, dict)
        else {}
    )
    expected_plan_id = str(metadata.get("canonical_plan_id") or "").strip()
    expected_fingerprint = str(
        metadata.get("canonical_plan_fingerprint") or ""
    ).strip()
    if not expected_plan_id or not expected_fingerprint:
        return False, "source_plan_binding_missing"

    bindings = {
        str(item.get("goal_id") or "").strip(): item
        for item in goal_bindings
        if str(item.get("goal_id") or "").strip()
    }
    for goal_id in normalized_goal_ids:
        binding = bindings.get(goal_id)
        if not binding or binding.get("found") is not True:
            return False, "goal_binding_missing"
        if str(binding.get("responsibility_status") or "") != "open":
            return False, "goal_responsibility_terminal"
        if str(binding.get("canonical_plan_id") or "") != expected_plan_id:
            return False, "canonical_plan_superseded"
        if (
            str(binding.get("canonical_plan_fingerprint") or "")
            != expected_fingerprint
        ):
            return False, "canonical_plan_superseded"
        request_ids = {
            str(item).strip()
            for item in binding.get("request_ids") or ()
            if str(item).strip()
        }
        if normalized_request_id not in request_ids:
            return False, "request_binding_superseded"
    return True, "current"


def fresh_capability_state_projection(
    capability_ids: Sequence[str],
    *,
    capability_definition: Callable[[str], Any],
) -> list[dict[str, Any]]:
    """Project fresh provider/catalog truth for restored Goal re-entry.

    This is mechanical catalog observation only. It neither chooses a Capability
    nor decides whether the restored Goal should resume, change, speak, or wait.
    """

    projection: list[dict[str, Any]] = []
    for capability_id in dict.fromkeys(
        str(item).strip() for item in capability_ids if str(item).strip()
    ):
        try:
            definition = capability_definition(capability_id)
        except ValueError:
            projection.append(
                {
                    "capability_id": capability_id,
                    "known": False,
                    "available": False,
                    "unavailable_reason": "not_in_fresh_registry",
                }
            )
            continue
        projection.append(
            {
                "capability_id": capability_id,
                "known": True,
                "available": bool(definition.available),
                "provider_id": definition.provider_id,
                "version": definition.version,
                **(
                    {"unavailable_reason": definition.unavailable_reason}
                    if definition.unavailable_reason
                    else {}
                ),
            }
        )
    return projection


def meaningful_provider_state(
    progress: Mapping[str, Any],
) -> dict[str, Any]:
    """Project only provider state transitions worth waking cognition for.

    Percent/heartbeat churn is intentionally ignored.  Runtime may publish progress
    frequently; Planner should wake only for explicit state/phase changes, waiting or
    blocked conditions, degradation, or member-state changes.
    """

    if not isinstance(progress, Mapping):
        return {}
    projected: dict[str, Any] = {}
    quiet_statuses = {"", "accepted", "scheduled", "running", "in_progress"}
    for key in ("status", "state", "phase", "condition", "waiting_for"):
        value = progress.get(key)
        if value is None:
            continue
        text = _normalized_text(value)
        if not text:
            continue
        if key in {"status", "state"} and text.lower() in quiet_statuses:
            continue
        projected[key] = text
    for key in ("blocked", "degraded", "paused", "recovering"):
        if progress.get(key) is True:
            projected[key] = True
    member_status = progress.get("member_status")
    if isinstance(member_status, Mapping):
        meaningful_members = {
            str(member_id): _normalized_text(status)
            for member_id, status in member_status.items()
            if _normalized_text(status).lower() not in quiet_statuses
        }
        if meaningful_members:
            projected["member_status"] = meaningful_members
    return projected

def project_retained_responsibility(
    record: Mapping[str, Any], *, goals: Sequence[Mapping[str, Any]],
) -> CognitiveResponsibilityProposal:
    """Read an exact retained source without rewriting its canonical Goal.

    Historical classification fields may leave the re-entry view only when the
    bound typed Goal still owns those constraints and its immutable source record
    exactly matches. Fresh UMI admission never uses this projection.
    """
    retired = {"output_mode", "body_effect_family", "continuity_scope"}
    if not retired.intersection(record):
        return CognitiveResponsibilityProposal.model_validate(record)
    for goal in goals:
        metadata = goal.get("metadata") or {}
        if (not isinstance(metadata, dict)
                or record.get("local_ref") not in (goal.get("source_responsibility_refs") or [])
                or metadata.get("goal_materialization_owner") != "trusted_runtime_from_umi"
                or record.get("output_mode") != metadata.get("output_mode")
                or record.get("body_effect_family") is not None
                and record["body_effect_family"] not in (metadata.get("body_effect_families") or [])
                or not isinstance(record.get("value_review"), bool)):
            continue
        if any(source.get("origin") == "umi" and source.get("responsibility") == record
               for source in metadata.get("requirement_sources") or [] if isinstance(source, dict)):
            return CognitiveResponsibilityProposal.model_validate({
                key: value for key, value in record.items() if key not in retired})
    raise ValueError("Historical Responsibility requires its exact retained typed Goal provenance")


def retained_responsibility_records(records: Any, *, goal: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Project valid retained sources; leave invalid ones for caller rejection/logging."""
    rows = [dict(item) for item in records if isinstance(item, dict)] if isinstance(records, list) else []
    try:
        return [project_retained_responsibility(item, goals=[goal]).model_dump(mode="json")
                if {"output_mode", "body_effect_family", "continuity_scope"}.intersection(item)
                else item for item in rows]
    except (TypeError, ValueError):
        return rows


def planner_reentry_responsibilities(
    *,
    source_response: InteractionResponse,
    goal_ids: Sequence[str],
) -> list[CognitiveResponsibilityProposal]:
    """Select the originating UMI Responsibilities bound to the re-entered Goals.

    Missing provenance returns an empty list. A runtime callback must never invent a
    replacement Responsibility merely to keep cognition moving.
    """

    metadata = (
        source_response.metadata
        if isinstance(source_response.metadata, dict)
        else {}
    )
    raw_interpretation = metadata.get("user_meaning_interpretation")
    responsibilities = (
        raw_interpretation.get("responsibilities")
        if isinstance(raw_interpretation, dict)
        else []
    )
    normalized_goal_ids = {str(goal_id).strip() for goal_id in goal_ids if str(goal_id).strip()}
    association = metadata.get("goal_association") or {}
    if not isinstance(association, dict):
        association = {}
    retained_goals = [goal for goal in association.get("new_goals") or []
                      if isinstance(goal, dict) and goal.get("goal_id") in normalized_goal_ids]
    parsed: dict[str, CognitiveResponsibilityProposal] = {}
    for item in responsibilities if isinstance(responsibilities, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            responsibility = project_retained_responsibility(item, goals=retained_goals)
        except (TypeError, ValueError):
            continue
        parsed[responsibility.local_ref] = responsibility
    if not parsed:
        return []

    normalized_goal_ids = {
        str(goal_id).strip() for goal_id in goal_ids if str(goal_id).strip()
    }
    wanted_refs: set[str] = set()
    association = metadata.get("goal_association")
    if isinstance(association, dict):
        for item in association.get("associations") or []:
            if not isinstance(item, dict):
                continue
            target_goal_ids = {
                str(value).strip()
                for value in item.get("target_goal_ids") or []
                if str(value).strip()
            }
            if target_goal_ids.intersection(normalized_goal_ids):
                wanted_refs.update(
                    str(value).strip()
                    for value in item.get("source_responsibility_refs") or []
                    if str(value).strip()
                )
        for item in association.get("new_goals") or []:
            if not isinstance(item, dict):
                continue
            if str(item.get("goal_id") or "").strip() not in normalized_goal_ids:
                continue
            wanted_refs.update(
                str(value).strip()
                for value in item.get("source_responsibility_refs") or []
                if str(value).strip()
            )

    if wanted_refs:
        return [
            value
            for key, value in parsed.items()
            if key in wanted_refs
        ]
    if len(parsed) == 1 and len(normalized_goal_ids) == 1:
        # One Responsibility and one Goal have no association ambiguity. This is
        # identity normalization over supplied UMI evidence, not new semantics.
        return list(parsed.values())
    return []


def planner_reentry_repeats_completed_activity(
    *,
    source_response: InteractionResponse,
    plan: CanonicalPlan,
    extra_context: Mapping[str, Any] | None,
    evidence: Sequence[ToolResultEvidence],
) -> bool:
    """Return true when a re-entry Plan repeats the exact terminal Activity."""

    completed_request_ids: set[str] = set()
    context = extra_context if isinstance(extra_context, Mapping) else {}
    terminal_request_id = str(context.get("terminal_request_id") or "").strip()
    if terminal_request_id and evidence and evidence[0].status == "completed":
        completed_request_ids.add(terminal_request_id)
    bundle = context.get("execution_outcome_bundle")
    if isinstance(bundle, dict):
        for item in bundle.get("evidence") or []:
            if not isinstance(item, dict) or item.get("status") != "completed":
                continue
            request_id = str(item.get("request_id") or "").strip()
            if request_id:
                completed_request_ids.add(request_id)
    if not completed_request_ids:
        return False

    completed = [
        request
        for request in source_response.capabilities
        if request.request_id in completed_request_ids
    ]
    for step in plan.steps:
        for request in completed:
            source_goal_ids = {
                str(value).strip()
                for value in request.metadata.get("source_goal_ids") or []
                if str(value).strip()
            }
            if (
                step.capability_id == request.capability_id
                and step.args == request.args
                and set(step.source_goal_ids) == source_goal_ids
            ):
                return True
    return False
