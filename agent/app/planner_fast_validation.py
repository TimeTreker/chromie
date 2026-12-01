from __future__ import annotations

"""Fast-Planner-specific deterministic qualification and fail-safe mechanics.

This is an implementation layer of the single Planner authority, not another Planner.
"""

import copy
from dataclasses import dataclass, field
from decimal import Decimal
import json
import re
from typing import Any

from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import ValidationError as SchemaValidationError
from pydantic import ValidationError

from shared.chromie_contracts.core_interpretation import (
    CognitiveResponsibilityProposal,
    CognitiveWorkRequest,
    responsibility_binding_material_value,
)
from shared.chromie_contracts.memory import project_active_memory_for_role
from shared.chromie_contracts.user_turn import (
    canonical_literal_user_turn_source_span, resolve_user_turn_source_span,
    user_turn_source_span_contains,
)
from shared.chromie_contracts.plan import (
    argument_source_span,
    FastPlannerInputNeed,
    FastPlannerResponseNeed,
    FastPlannerUnavailableNeed,
    CanonicalPlan,
    FastPlannerAdvanceModelOutput,
    FastPlannerResponsibilityArgumentSource,
    FastPlannerSituationArgumentSource,
    FastPlannerProgressAct,
    PlannerInformationGap,
    responsibility_outcome_source_tokens,
    validate_acquisition_stage_isolation,
    validate_communicative_activity_identity,
)

from .capabilities.validator import validate_args_for_schema
from .planner_context import planner_goal_execution_requirements, situation_source_observations
from .planner_grounding import (
    _argument_realization_contract,
    _count_argument_names,
    _is_count_binding,
    _material_values_equal,
    count_binding_is_realized,
    literal_intent_argument,
    missing_argument_realizations,
    provider_resolves_required_source,
    semantic_numeric_values,
)
from .planner_model_contract import PlannerDTOContractError, PlannerTier
from .planner_validation import (
    fast_activity_execution_groups,
    information_acquisition_goal_ids,
    parallel_activity_contract_errors,
    parallel_plan_contract_errors,
    planner_contract_diagnostics,
)
from .prompt_projection import bounded_json


def _one_matching_branch(validator, branches, instance, _schema):
    matched = False
    for branch in branches:
        if next(validator.descend(instance, branch), None) is None:
            if matched:
                yield SchemaValidationError("Multiple branches matched")
                return
            matched = True
    if not matched:
        yield SchemaValidationError("No branch matched")


def _any_matching_branch(validator, branches, instance, _schema):
    for branch in branches:
        if next(validator.descend(instance, branch), None) is None:
            return
    yield SchemaValidationError("No branch matched")


_PlannerValidityChecker = validators.extend(
    Draft202012Validator, {"oneOf": _one_matching_branch, "anyOf": _any_matching_branch},
)


def validate_fast_work_schema(schema: dict[str, Any], raw: dict[str, Any]) -> None:
    """Check the complete contract before releasing Work; collect full diagnostics on rejection."""
    # For valid plans, most union alternatives fail. Their first error rules them
    # out without constructing a tree of every error in every nested alternative.
    if not _PlannerValidityChecker(schema).is_valid(raw):
        Draft202012Validator(schema).validate(raw)


class CapabilityArgumentValidationError(PlannerDTOContractError):
    def __init__(self, feedback: list[dict[str, Any]]) -> None:
        self.feedback = [dict(item) for item in feedback]
        super().__init__(
            json.dumps(
                self.feedback,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
        )


class AuthoritativeGroundingValidationError(ValueError):
    """Fast output contradicts or bypasses immutable Goal grounding."""


class FastAdvanceMechanicalSchedulingError(PlannerDTOContractError):
    """A timing label is mechanically unusable without changing its meaning."""


def fast_capability_acquires_information(definition: dict[str, Any]) -> bool:
    """Read the provider-owned purpose shared by Fast decoding and admission."""
    hints = definition.get("hints") if isinstance(definition, dict) else {}
    metadata = definition.get("metadata") if isinstance(definition, dict) else {}
    hints = hints if isinstance(hints, dict) else {}
    metadata = metadata if isinstance(metadata, dict) else {}
    resource_contract = hints.get("resource_contract")
    if not isinstance(resource_contract, dict) or not resource_contract:
        resource_contract = metadata.get("resource_contract")
    resource_contract = resource_contract if isinstance(resource_contract, dict) else {}
    provider_role = " ".join(str(resource_contract.get("provider_role") or "").strip().split())
    final_owner = " ".join(str(resource_contract.get("final_delivery_owner") or "").strip().split())
    plan_provides = {
        " ".join(str(value or "").strip().split())
        for value in resource_contract.get("plan_provides") or []
        if " ".join(str(value or "").strip().split())
    }
    return (
        provider_role == "acquire_information"
        or ("resource_acquired" in plan_provides and final_owner == "planner_communicative_activity")
    )


DECISION_ACTIVITY_ROLE = {"work": "capability", "answer": "complete_response",
                          "answer_from_perception": "complete_response", "clarify": "clarification"}
DECISION_DISPOSITION = {"work": "execute", "answer": "respond", "answer_from_perception": "respond",
                        "clarify": "clarify", "unavailable": "unavailable"}


def project_responsibility_decisions(
    output: FastPlannerAdvanceModelOutput,
    *,
    responsibility_refs: list[str],
) -> FastPlannerAdvanceModelOutput:
    """Bind each Responsibility decision to its Activities; nothing is rewritten.

    Each Work/clarification and each answer beside executable Work must have its
    primary authored Activity. Host cannot reconstruct an answer's position or
    timing from its decision. Speech-only answers and unavailable/perceived facts
    retain their deterministic projections; aggregate contradictions fail closed.
    """

    decisions = output.responsibility_decisions
    if not decisions:
        return output
    if set(decisions) != set(responsibility_refs):
        raise PlannerDTOContractError("Planner must decide every Responsibility exactly once")
    has_work = any(item.decision == "work" for item in decisions.values())
    if has_work and any(item.role == "complete_response" and "timing" not in item.model_fields_set
                        for item in output.activities):
        raise PlannerDTOContractError("An answer beside Work requires explicit timing")
    roles: dict[str, set[str]] = {}
    for activity in output.activities:
        for ref in activity.source_responsibility_refs:
            roles.setdefault(ref, set()).add(activity.role)
    activities = list(output.activities)
    for ref in responsibility_refs:
        item = decisions[ref]
        own = roles.get(ref, set())
        if item.decision == "unavailable":
            if own - {"unavailable"}:
                raise PlannerDTOContractError(
                    f"an unavailable Responsibility cannot also carry Work or a response: {ref}")
            if "unavailable" not in own:
                activities.append(FastPlannerUnavailableNeed(
                    role="unavailable", activity_id=f"unavailable-{ref}",
                    source_responsibility_refs=[ref], missing=list(item.missing)))
        elif item.decision == "answer_from_perception":
            if own - {"complete_response"}:
                raise PlannerDTOContractError(
                    f"an answer from perception cannot carry executable Work or clarification: {ref}")
            if "complete_response" in own:
                # The Planner owns position and timing; only the already-authored
                # observation citations are mechanically carried into its Need.
                activities = [activity.model_copy(update={
                    "situation_interpretation_refs": list(dict.fromkeys([
                        *activity.situation_interpretation_refs, *item.observed_refs]))})
                    if activity.role == "complete_response" and ref in activity.source_responsibility_refs
                    else activity for activity in activities]
            elif has_work:
                raise PlannerDTOContractError(
                    f"Responsibility {ref} requires its primary authored response beside Work")
            else:
                activities.append(FastPlannerResponseNeed(
                    role="complete_response", activity_id=f"response-{ref}",
                    source_responsibility_refs=[ref], situation_interpretation_refs=list(item.observed_refs),
                    rationale="Answered from the cited current perception."))
        elif item.decision == "answer" and "complete_response" not in own:
            if has_work:
                raise PlannerDTOContractError(f"Responsibility {ref} requires its primary authored response beside Work")
            activities.append(FastPlannerResponseNeed(
                role="complete_response", activity_id=f"response-{ref}",
                source_responsibility_refs=[ref],
                rationale="The Planner decided to answer this Responsibility."))
        elif DECISION_ACTIVITY_ROLE[item.decision] not in own:
            raise PlannerDTOContractError(
                f"Responsibility {ref} was decided {item.decision} without its Activity")
    kinds = {DECISION_DISPOSITION[decisions[ref].decision] for ref in responsibility_refs}
    implied = next(iter(kinds)) if len(kinds) == 1 else "mixed"
    if output.disposition != implied:
        raise PlannerDTOContractError(
            f"Planner disposition {output.disposition} contradicts its Responsibility decisions ({implied})")
    return output.model_copy(update={"activities": activities})


def normalize_fast_capability_activity_purpose(
    output: FastPlannerAdvanceModelOutput,
    *,
    capabilities: list[dict[str, Any]],
) -> FastPlannerAdvanceModelOutput:
    """Materialize provider-declared acquisition purpose without interpreting WHAT.

    Capability resource contracts already declare whether a selected provider only
    acquires information and leaves final delivery to later cognition.  Preserve an
    explicit compatible model value, reject an explicit contradiction, and fill an
    omitted value mechanically from that provider-owned contract.  Ordinary effect
    capabilities retain the model/default ``achieve_effect`` purpose.
    """

    by_id = {
        str(item.get("capability_id") or "").strip(): item
        for item in capabilities
        if isinstance(item, dict) and str(item.get("capability_id") or "").strip()
    }
    changed = False
    activities = []
    for activity in output.activities:
        if getattr(activity, "role", "") != "capability":
            activities.append(activity)
            continue
        definition = by_id.get(activity.capability_id) or {}
        declared_acquisition = fast_capability_acquires_information(definition)
        explicitly_authored = "step_purpose" in activity.model_fields_set
        if declared_acquisition:
            if explicitly_authored and activity.step_purpose != "acquire_information":
                raise PlannerDTOContractError(
                    "Planner step_purpose contradicts Capability resource contract: "
                    + activity.capability_id
                )
            description = " ".join(str(definition.get("description") or "").strip().split())
            expected = activity.expected_outcome or (
                f"Trusted result Evidence from {activity.capability_id} is available for Planner re-entry."
                if not description
                else f"Trusted result Evidence is available after: {description}"
            )
            activity = activity.model_copy(
                update={
                    "step_purpose": "acquire_information",
                    "expected_outcome": expected[:500],
                }
            )
            changed = True
        elif explicitly_authored and activity.step_purpose == "acquire_information":
            raise PlannerDTOContractError(
                "Planner marked a Capability as information acquisition without "
                "a provider-declared acquisition contract: " + activity.capability_id
            )
        elif activity.deferred_requirement:
            # Only a read leaves a decision for re-entry; an effect waits on it (deferred).
            raise PlannerDTOContractError(
                "Planner put a deferred requirement on a non-acquisition Capability: "
                + activity.capability_id
            )
        activities.append(activity)
    validate_deferred_activities(activities)
    return output.model_copy(update={"activities": activities}) if changed else output


def validate_deferred_activities(activities: list[Any]) -> None:
    """A deferred effect waits only on reads of its own Responsibility (owner choice B).

    The model plans "read, then act on the result" in one Plan; the effect is held, never
    started, and the evidence re-entry decides it. Nothing is rewritten here.
    """
    by_id = {activity.activity_id: activity for activity in activities
             if getattr(activity, "role", "") == "capability"}
    for activity in by_id.values():
        if not activity.deferred:
            continue
        if activity.step_purpose != "achieve_effect" or not activity.depends_on:
            raise PlannerDTOContractError(
                "a deferred Activity is an effect that waits on a read: " + activity.activity_id)
        for ref in activity.depends_on:
            read = by_id.get(ref)
            if (read is None or read.step_purpose != "acquire_information" or read.deferred
                    or not set(activity.source_responsibility_refs) <= set(read.source_responsibility_refs)):
                raise PlannerDTOContractError(
                    "a deferred Activity waits only on reads of its own Responsibility: "
                    f"{activity.activity_id} -> {ref}")
    # GA may merge distinct refs later, but Work citing the same ref already
    # belongs to the same Goal(s). Check before publishing the provisional Plan.
    try:
        validate_acquisition_stage_isolation([
            (activity.source_responsibility_refs, activity.step_purpose)
            for activity in activities if activity.role == "capability" and not activity.deferred
        ])
    except ValueError as exc:
        raise PlannerDTOContractError(str(exc)) from exc
    if any(activity.deferred for activity in by_id.values()) and any(
        activity.role in {"complete_response", "clarification"} and activity.timing == "sequential"
        for activity in activities
    ):
        raise PlannerDTOContractError("Ordered communication cannot bind to a deferred Work step")


def _contains_exact_material_value(container: Any, expected: Any) -> bool:
    """Return whether a declared structured realization conserves one UMI value.

    This is deliberately representation-only. The Capability owns which
    semantic binding may realize into which provider argument; trusted code only
    checks that the selected structured argument still contains the exact source
    value somewhere in that declared argument subtree.
    """

    if _material_values_equal(container, expected):
        return True
    if isinstance(container, dict):
        return any(_contains_exact_material_value(value, expected) for value in container.values())
    if isinstance(container, list):
        return any(_contains_exact_material_value(value, expected) for value in container)
    return False


def _unsegmented(text: str) -> bool:
    return any("㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿" for ch in text)


def _stands_in(value: str, text: str) -> bool:
    """The value as an independent token run of a same-script text ("Chong" never borrows "Chongqing")."""
    if _unsegmented(value):
        return value in text
    return re.search(
        r"(?<![0-9a-z])" + re.escape(value.casefold()) + r"(?![0-9a-z])", text.casefold()
    ) is not None


def _cited_span_supports_string(value: str, quote: str, witnesses: list[str] | None = None) -> bool:
    """Check a cited free-text value representationally, never semantically.

    A same-script value must appear in its cited span as an independent token run
    (so "Chong" or a sibling city cannot borrow a span). A cross-script rendering,
    such as a translated place name, cannot be checked against the span; with
    ``witnesses`` it must stand verbatim in one of those same-script trusted texts
    (the served outcomes, a kept fact). Live 2026-10-26: "unknown" cited from
    "明天早上上班要不要带伞？" was geocoded to Unknown, Bangladesh, and reported.
    """

    if _unsegmented(value) != _unsegmented(quote):
        return witnesses is None or any(_stands_in(value, text) for text in witnesses)
    return _stands_in(value, quote)


def _source_numbers(value: Any) -> set[Decimal]:
    """Collect the numbers a source value states, from text and structured leaves."""

    if isinstance(value, bool):
        return set()
    if isinstance(value, (int, float)):
        return {Decimal(str(value))}
    if isinstance(value, str):
        return {Decimal(item) for item in re.findall(r"\d+(?:\.\d+)?", value)}
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return {number for item in value for number in _source_numbers(item)}
    return set()


def _argument_derivation_contract(
    capability: dict[str, Any], parameter: str,
) -> dict[str, Any] | None:
    """Return a declared provider-local argument derivation, if any."""

    hints = capability.get("hints")
    if not isinstance(hints, dict):
        return None
    contracts = hints.get("argument_derivation")
    if not isinstance(contracts, dict):
        return None
    contract = contracts.get(parameter)
    return contract if isinstance(contract, dict) else None


def _drop_redundant_unbound_schema_default(
    args: dict[str, Any],
    *,
    parameter: str,
    parameter_schema: dict[str, Any],
    required_inputs: set[str],
) -> bool:
    """Remove only an exact optional default after semantic grounding found no owner.

    This is representation cleanup, not semantic repair. Callers reach this helper
    only after authoritative bindings, exact source spans and source-entailing literal
    mappings have failed to own the argument. Required inputs are never removed and a
    model-authored value that differs from the declared default remains visible so the
    normal fail-closed grounding error rejects it.
    """

    if parameter in required_inputs or parameter not in args:
        return False
    if "default" not in parameter_schema:
        return False
    if not _material_values_equal(args[parameter], parameter_schema["default"]):
        return False
    args.pop(parameter, None)
    return True


def _is_physical_resource_structured_realization(
    definition: dict[str, Any],
    parameter_schema: dict[str, Any],
) -> bool:
    """Recognize the typed resource boundary, never a capability-name pattern."""

    hints = definition.get("hints")
    scope = hints.get("semantic_scope") if isinstance(hints, dict) else None
    return (
        isinstance(scope, dict)
        and scope.get("responsibility_type") == "acquire_and_deliver_resource"
        and "physical_object" in set(scope.get("resource_kinds") or [])
        and parameter_schema.get("type") == "object"
    )


def planner_validation_error_items(
    exc: Exception,
    *,
    raw: Any,
    planner_tier: PlannerTier = "fast",
    expected_goal_ids_for_turn: list[str],
    include_canonical_plan_diagnostics: bool = True,
) -> list[dict[str, Any]]:
    if isinstance(exc, CapabilityArgumentValidationError):
        feedback = [dict(item) for item in exc.feedback]
    elif isinstance(exc, ValidationError):
        feedback = list(exc.errors(include_url=False))
    else:
        feedback = [{"type": type(exc).__name__, "message": str(exc)[:1000]}]
    if include_canonical_plan_diagnostics:
        feedback.extend(
            planner_contract_diagnostics(
                raw,
                planner_tier=planner_tier,
                expected_goal_ids_for_turn=expected_goal_ids_for_turn,
            )
        )
    unique: list[dict[str, Any]] = []
    seen: set[tuple[str, tuple[Any, ...]]] = set()
    for item in feedback:
        message = str(item.get("msg") or item.get("message") or "")
        if not message:
            message = json.dumps(
                item,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            )
        key = (
            message,
            tuple(item.get("loc") or []),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


@dataclass(frozen=True)
class FastPlanQualification:
    accepted: bool
    plan: CanonicalPlan
    reason: str = ""
    unresolved: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)
    # contract_failure fails closed; limitation is the Planner's own judgment that the
    # Goal cannot be met with this Plan, materialized as an honest unavailable outcome.
    path_classification: str = "contract_failure"


# The one Planner commits a Plan at the substantial band or above (the former Deep
# acceptance bar); below it the Planner itself judged the Goal unmet.
MINIMUM_PLAN_SATISFACTION = 0.75


def qualify_fast_canonical_plan(
    plan: CanonicalPlan,
    *,
    capability_payload: list[dict[str, Any]],
    expected_goal_ids_for_turn: list[str],
    authoritative_goals: list[dict[str, Any]],
    evidence_reentry_goal_ids: set[str],
    nonfulfilling_response_goal_ids: set[str] | None = None,
) -> FastPlanQualification:
    allowed = {item["capability_id"]: item for item in capability_payload}
    contract_schema = (
        "FastPlannerMultiGoalPlanOutput"
        if len(expected_goal_ids_for_turn) > 1
        else "FastPlannerModelOutput"
    )
    counts = {
        "authoritative_goal_count": len(expected_goal_ids_for_turn),
        "goal_outcome_count": len(plan.goal_outcomes),
        "executable_step_count": len(plan.steps),
    }

    def reject(
        reason: str,
        *,
        unresolved: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        limitation: bool = False,
    ) -> FastPlanQualification:
        return FastPlanQualification(
            accepted=False,
            plan=plan,
            reason=reason,
            unresolved=tuple(unresolved or []),
            metadata={**(metadata or {}), **counts},
            path_classification="limitation" if limitation else "contract_failure",
        )

    if expected_goal_ids_for_turn and set(plan.goal_ids) != set(expected_goal_ids_for_turn):
        return reject(
            "goal_ids_do_not_match_goal_association",
            metadata={
                "expected_goal_ids": expected_goal_ids_for_turn,
                "actual_goal_ids": list(plan.goal_ids),
            },
        )
    requires_confirmation = bool(plan.metadata.get("user_confirmation_required")) or any(
        allowed.get(step.capability_id, {}).get("requires_confirmation", False)
        for step in plan.steps
    )
    if requires_confirmation and not any(need.kind == "confirmation" for need in plan.communication_needs):
        return reject("confirmation_need_missing")
    _, requires_execution = planner_goal_execution_requirements([
        goal for goal in authoritative_goals
        if goal.get("goal_id") not in (nonfulfilling_response_goal_ids or set())
    ])
    if evidence_reentry_goal_ids == set(expected_goal_ids_for_turn):
        requires_execution = False
    if (
        requires_execution
        and plan.disposition not in {"clarify", "unavailable", "refused"}
        and not plan.steps
    ):
        return reject(
            "canonical_goal_requires_executable_step",
            metadata={"proposed_disposition": plan.disposition},
            limitation=True,
        )
    if plan.disposition == "unavailable":
        metadata = dict(plan.metadata)
        metadata.update(
            {
                "resolver": "fast_planner",
                "status": "unavailable",
                "authority": "advisory",
                "execution_allowed": False,
                "path_classification": "terminal",
                "common_capability_count": len(capability_payload),
                "contract_schema": contract_schema,
                "canonical_contract": "CanonicalPlan",
                **counts,
            }
        )
        return FastPlanQualification(True, plan.model_copy(update={"metadata": metadata}))
    if plan.disposition == "clarify":
        missing_satisfaction = [
            outcome.goal_id
            for outcome in plan.goal_outcomes
            if outcome.satisfaction is None
        ]
        if plan.goal_satisfaction is None or missing_satisfaction:
            return reject(
                "clarification_satisfaction_missing",
                unresolved=(missing_satisfaction or list(plan.unresolved)),
            )
    elif plan.coverage != "complete":
        return reject(
            "coverage_not_complete",
            unresolved=list(plan.unresolved),
            metadata={
                "proposed_coverage": plan.coverage,
                "proposed_confidence": plan.confidence,
            },
            limitation=True,
        )
    minimum_satisfaction = MINIMUM_PLAN_SATISFACTION
    acquisition_goals = information_acquisition_goal_ids(plan, capability_payload)
    control_response_goals = {
        outcome.goal_id for outcome in plan.goal_outcomes
        if outcome.disposition == "respond"
        and outcome.goal_id in (nonfulfilling_response_goal_ids or set())
    }
    achieving_dispositions = {"execute", "respond"}
    achieving_outcomes = [
        outcome
        for outcome in plan.goal_outcomes
        if outcome.disposition in achieving_dispositions
    ]
    all_outcomes_achieving = bool(plan.goal_outcomes) and len(achieving_outcomes) == len(
        plan.goal_outcomes
    )
    top_level_requires_exact_satisfaction = (
        plan.disposition in achieving_dispositions and not plan.goal_outcomes
    ) or all_outcomes_achieving
    if plan.goal_satisfaction is None or (
        top_level_requires_exact_satisfaction
        and plan.goal_satisfaction.score < minimum_satisfaction
        and not acquisition_goals
        and not control_response_goals
    ):
        return reject(
            "goal_satisfaction_below_commitment",
            unresolved=list(plan.unresolved),
            metadata={
                "proposed_goal_satisfaction": (
                    plan.goal_satisfaction.model_dump(mode="json")
                    if plan.goal_satisfaction
                    else None
                )
            },
            limitation=plan.goal_satisfaction is not None,
        )
    missing_outcome_satisfaction = [
        outcome.goal_id for outcome in plan.goal_outcomes if outcome.satisfaction is None
        and (outcome.disposition not in achieving_dispositions
             or (outcome.goal_id not in acquisition_goals and outcome.goal_id not in control_response_goals))
    ]
    if missing_outcome_satisfaction:
        return reject("per_goal_satisfaction_missing", unresolved=missing_outcome_satisfaction)
    inadequate_outcomes = [
        outcome.goal_id
        for outcome in achieving_outcomes
        if outcome.goal_id not in acquisition_goals
        and outcome.goal_id not in control_response_goals
        and outcome.satisfaction is not None
        and outcome.satisfaction.score < minimum_satisfaction
    ]
    if inadequate_outcomes:
        return reject(
            "per_goal_satisfaction_below_commitment",
            unresolved=inadequate_outcomes,
            limitation=True,
        )
    for step in plan.steps:
        if allowed.get(step.capability_id) is None:
            return reject(
                "step_not_in_executable_common_catalog",
                unresolved=[step.capability_id],
            )
    parallel_errors = parallel_plan_contract_errors(plan, capability_payload)
    if parallel_errors:
        return reject(
            "parallel_execution_contract_unavailable",
            unresolved=[str(item["type"]) for item in parallel_errors],
            metadata={
                "parallel_contract_errors": parallel_errors,
                "execution_allowed": False,
            },
        )
    metadata = dict(plan.metadata)
    metadata.update(
        {
            "resolver": "fast_planner",
            "status": "complete",
            "authority": "advisory",
            "common_capability_count": len(capability_payload),
            "contract_schema": contract_schema,
            "canonical_contract": "CanonicalPlan",
            "path_classification": "terminal",
            **counts,
        }
    )
    return FastPlanQualification(True, plan.model_copy(update={"metadata": metadata}))


def validate_fast_advance_output(
    output: FastPlannerAdvanceModelOutput,
    *,
    request: CognitiveWorkRequest,
    responsibilities: list[CognitiveResponsibilityProposal],
    capabilities: list[dict[str, Any]],
) -> None:
    responsibility_refs = [item.local_ref for item in responsibilities]
    if set(output.covered_responsibility_refs) != set(responsibility_refs):
        raise PlannerDTOContractError(
            "Planner must cover exactly the authoritative Responsibility refs"
        )
    by_ref = {item.local_ref: item for item in responsibilities}
    situation_observations = situation_source_observations(request.context)
    allowed = {item["capability_id"]: item for item in capabilities}

    unresolved_meaning = {
        " ".join(item.description.strip().split())
        for item in request.meaning_uncertainties
        if " ".join(item.description.strip().split())
    }
    clarification_activities = [item for item in output.activities if item.role == "clarification"]
    capability_activities = [item for item in output.activities if item.role == "capability"]
    if any(item.role in {"complete_response", "clarification"} and item.timing == "parallel"
           for item in output.activities):
        incompatible = [item.activity_id for item in capability_activities if not item.deferred and (
            allowed.get(item.capability_id, {}).get("can_run_parallel") is not True
            or allowed.get(item.capability_id, {}).get("parallel_metadata_declared") is not True
            or item.depends_on)]
        if incompatible:
            raise FastAdvanceMechanicalSchedulingError(
                "Concurrent communication requires independent provider-qualified Work: " + ", ".join(incompatible))
    if any(fast_capability_acquires_information(allowed.get(item.capability_id, {}))
           and not item.deferred_requirement for item in capability_activities):
        raise PlannerDTOContractError("Information acquisition must retain its remaining requested outcome")
    over_budget = [ref for ref in responsibility_refs
                   if sum(ref in item.source_responsibility_refs for item in capability_activities) > 4]
    if over_budget:
        raise PlannerDTOContractError(
            "Fast Work permits at most four executable Activities per Responsibility: " + ", ".join(over_budget))
    terminal_activities = [
        item for item in output.activities if item.role in {"capability", "complete_response"}
    ]
    # WorkDAG topology: an Activity depends only on earlier Capability Activities, so the
    # graph is acyclic by construction. Order and concurrency live in these edges.
    ancestors: dict[str, set[str]] = {}
    for activity in capability_activities:
        if activity.activity_id in ancestors:
            raise PlannerDTOContractError("Planner activity_id must be unique: " + activity.activity_id)
        unknown = [ref for ref in activity.depends_on if ref not in ancestors]
        if unknown:
            raise FastAdvanceMechanicalSchedulingError(
                "Planner depends_on must cite earlier Capability Activities: "
                f"{activity.activity_id} -> {','.join(unknown)}"
            )
        ancestors[activity.activity_id] = set(activity.depends_on).union(
            *(ancestors[ref] for ref in activity.depends_on)
        )
    # Deferred effects are held, never started, so they join no execution group.
    execution_groups = fast_activity_execution_groups(
        [item for item in capability_activities if not item.deferred], capabilities)
    group_of = {
        activity_id: index for index, group in enumerate(execution_groups) for activity_id in group
    }
    terminal_index = {id(activity): index for index, activity in enumerate(terminal_activities)}
    activity_indexes_by_ref: dict[str, list[int]] = {ref: [] for ref in responsibility_refs}
    terminal_by_ref: dict[str, list[Any]] = {ref: [] for ref in responsibility_refs}
    for activity_index, activity in enumerate(terminal_activities):
        for source_ref in activity.source_responsibility_refs:
            if source_ref not in activity_indexes_by_ref:
                continue
            activity_indexes_by_ref[source_ref].append(activity_index)
            terminal_by_ref[source_ref].append(activity)

    def sibling_refs(value: Any) -> list[str]:
        values = value if isinstance(value, list) else [value]
        return [str(item).strip() for item in values if str(item).strip() in by_ref]

    def precedes(first: Any, second: Any) -> bool:
        if first.role == "capability" and second.role == "capability":
            return first.activity_id in ancestors[second.activity_id]
        # Communication keeps list order with sequential timing relative to Work.
        return (
            terminal_index[id(first)] < terminal_index[id(second)]
            and getattr(first, "timing", "sequential") == "sequential"
            and getattr(second, "timing", "sequential") == "sequential"
        )

    def concurrent(first: Any, second: Any) -> bool:
        if first.role == "capability" and second.role == "capability":
            return group_of.get(first.activity_id, -1) == group_of.get(second.activity_id, -2)
        return getattr(first, "timing", "parallel") == "parallel" and getattr(
            second, "timing", "parallel"
        ) == "parallel"

    for source_ref, source in by_ref.items():
        for relation_name, forward in (
            ("before", True), ("precedes", True), ("after", False), ("follows", False),
        ):
            for target_ref in sibling_refs(source.bindings.get(relation_name)):
                first_ref, second_ref = (source_ref, target_ref) if forward else (target_ref, source_ref)
                if not all(
                    precedes(first, second)
                    for first in terminal_by_ref[first_ref]
                    for second in terminal_by_ref[second_ref]
                ):
                    raise FastAdvanceMechanicalSchedulingError(
                        "Planner dependencies contradict typed Responsibility order: "
                        f"{first_ref} must precede {second_ref}"
                    )
        for target_ref in sibling_refs(source.bindings.get("parallel_with")):
            if not all(
                concurrent(first, second)
                for first in terminal_by_ref[source_ref]
                for second in terminal_by_ref[target_ref]
            ):
                raise FastAdvanceMechanicalSchedulingError(
                    "Planner dependencies or Capability contracts contradict typed "
                    f"Responsibility concurrency: {source_ref} must run parallel with {target_ref}"
                )
    complete_response_activities = [
        item for item in output.activities if item.role == "complete_response"
    ]
    for activity in complete_response_activities:
        cited = set(activity.situation_interpretation_refs)
        if cited - set(situation_observations):
            raise AuthoritativeGroundingValidationError(
                "complete_response may cite only current established perception: "
                + ", ".join(sorted(cited - set(situation_observations)))
            )
    numeric_args_by_ref: dict[str, set[Decimal]] = {ref: set() for ref in responsibility_refs}
    for activity in capability_activities:
        activity_numbers = semantic_numeric_values(activity.args)
        for source_ref in activity.source_responsibility_refs:
            if source_ref in numeric_args_by_ref:
                numeric_args_by_ref[source_ref].update(activity_numbers)
    for source_ref, source in by_ref.items():
        owned_work = [
            (allowed.get(activity.capability_id, {}), activity.args)
            for activity in capability_activities
            if source_ref in activity.source_responsibility_refs
        ]
        for name, raw in source.bindings.items():
            binding = {**(raw if isinstance(raw, dict) else {}),
                       "value": responsibility_binding_material_value(raw)}
            if _is_count_binding(name, binding) and semantic_numeric_values(binding["value"]) and owned_work:
                if not count_binding_is_realized(name, binding, owned_work):
                    if not any(_count_argument_names(definition, name) for definition, _ in owned_work):
                        raise PlannerDTOContractError(
                            "Planner cannot validate repetition through an unrelated "
                            "numeric argument: Capability has no count input; "
                            f"source_ref={source_ref} binding={name}"
                        )
                    raise AuthoritativeGroundingValidationError(
                        "Planner numeric Capability input contradicts UMI binding: "
                        "owned work omitted the exact declared repetition value; "
                        f"source_ref={source_ref} binding={name}"
                    )
        required_numbers = semantic_numeric_values(source.bindings)
        missing_numbers = sorted(required_numbers - numeric_args_by_ref.get(source_ref, set()))
        if missing_numbers and any(
            source_ref in activity.source_responsibility_refs for activity in capability_activities
        ):
            raise PlannerDTOContractError(
                "Planner Capability args omitted explicit numeric "
                f"Responsibility bindings for {source_ref}: "
                + ",".join(str(value) for value in missing_numbers)
            )
    if output.disposition in {"execute", "respond", "clarify", "mixed"}:
        # A Host-bound limitation is its Responsibility's terminal outcome beside a
        # sibling's Work (live 2026-10-12: "wave, then make coffee" was rejected).
        terminal_roles = {"capability", "complete_response", "clarification", "unavailable"}
        terminal_refs = {
            source_ref
            for activity in output.activities
            if activity.role in terminal_roles
            for source_ref in activity.source_responsibility_refs
        }
        missing_terminal_refs = set(responsibility_refs) - terminal_refs
        if missing_terminal_refs:
            raise PlannerDTOContractError(
                "Planner must supply one terminal Activity for every "
                "authoritative Responsibility before claiming a terminal "
                "disposition; missing=" + ",".join(sorted(missing_terminal_refs))
            )
    if clarification_activities:
        unavailable_activities = [item for item in output.activities if item.role == "unavailable"]
        expected_disposition = (
            "mixed" if capability_activities or complete_response_activities or unavailable_activities
            else "clarify"
        )
        if output.disposition != expected_disposition:
            raise PlannerDTOContractError(
                "clarification disposition must be clarify when it is the only "
                "terminal work, or mixed beside independent Capability work, a complete response or a limitation"
            )
    all_gap_ids = [
        gap.gap_id for activity in clarification_activities for gap in activity.information_gaps
    ]
    if len(all_gap_ids) != len(set(all_gap_ids)):
        raise PlannerDTOContractError(
            "Planner InformationGap IDs must be unique across the Activity Plan"
        )
    for activity in output.activities:
        unknown_refs = set(activity.source_responsibility_refs) - set(by_ref)
        if unknown_refs:
            raise PlannerDTOContractError(
                "Planner Activity references unknown Responsibilities: "
                + ",".join(sorted(unknown_refs))
            )
        if activity.role == "clarification":
            if output.disposition not in {"clarify", "mixed"}:
                raise PlannerDTOContractError(
                    "a clarification Activity requires disposition=clarify or mixed"
                )
            for gap in activity.information_gaps:
                if gap.source_kind == "unresolved_meaning":
                    if gap.source_reference not in unresolved_meaning:
                        raise PlannerDTOContractError(
                            "semantic clarification must cite exact UMI unresolved "
                            f"meaning: {gap.source_reference!r}"
                        )
                    continue
                definition = allowed.get(gap.source_reference)
                if definition is None:
                    raise PlannerDTOContractError(
                        "execution-input clarification must cite an available "
                        f"Capability ID: {gap.source_reference!r}"
                    )
                input_schema = definition.get("input_schema") or {}
                properties = input_schema.get("properties") or {}
                required = set(input_schema.get("required") or [])
                bound_names = {
                    str(name)
                    for ref in activity.source_responsibility_refs
                    for name in by_ref[ref].bindings
                }
                for parameter in gap.required_for:
                    parameter_schema = properties.get(parameter)
                    if parameter not in required or not isinstance(parameter_schema, dict):
                        raise PlannerDTOContractError(
                            "execution-input clarification may name only required "
                            f"Capability inputs: {gap.source_reference}.{parameter}"
                        )
                    if "default" in parameter_schema:
                        raise PlannerDTOContractError(
                            "Planner cannot ask for an input with a Capability "
                            f"schema default: {gap.source_reference}.{parameter}"
                        )
                    if provider_resolves_required_source(definition, parameter):
                        raise PlannerDTOContractError(
                            "Planner cannot ask the user for a provider-resolved "
                            f"source: {gap.source_reference}.{parameter}"
                        )
                    if parameter in bound_names:
                        raise PlannerDTOContractError(
                            f"Planner cannot ask for an already-bound input: {parameter}"
                        )
        if activity.role != "capability":
            continue
        definition = allowed.get(activity.capability_id)
        if definition is None:
            raise PlannerDTOContractError(
                f"unknown or unavailable Capability {activity.capability_id!r}"
            )
        schema_errors = validate_args_for_schema(
            activity.args,
            definition.get("input_schema") or {},
        )
        if schema_errors:
            raise PlannerDTOContractError(
                json.dumps(
                    {
                        "activity_id": activity.activity_id,
                        "capability_id": activity.capability_id,
                        "invalid_args": schema_errors[:8],
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
        input_schema = definition.get("input_schema") or {}
        properties = input_schema.get("properties") or {}
        scoped_count_bindings: set[str] = set()
        scoped_count_parameters: set[str] = set()
        for source_ref in activity.source_responsibility_refs:
            if sum(source_ref in item.source_responsibility_refs for item in capability_activities) < 2:
                continue
            for name, raw in by_ref[source_ref].bindings.items():
                binding = {**(raw if isinstance(raw, dict) else {}),
                           "value": responsibility_binding_material_value(raw)}
                if not _is_count_binding(name, binding):
                    continue
                if count_binding_is_realized(name, binding, [(definition, activity.args)]):
                    continue
                scoped_count_parameters.update(_count_argument_names(definition, name))
                scoped_count_bindings.add(name)
                for parameter in _count_argument_names(definition, name):
                    if parameter not in activity.args:
                        continue
                    contract = properties.get(parameter) or {}
                    if parameter in activity.argument_sources or (
                        "default" in contract
                        and _material_values_equal(activity.args[parameter], contract["default"])
                    ):
                        continue
                    raise AuthoritativeGroundingValidationError(
                        "Planner sibling repetition requires its own source or Capability default: "
                        f"{activity.capability_id}.{parameter}"
                    )
        for source_ref in activity.source_responsibility_refs:
            missing = missing_argument_realizations(
                definition, activity.args,
                [name for name in by_ref[source_ref].bindings if name not in scoped_count_bindings],
            )
            if missing:
                raise AuthoritativeGroundingValidationError(
                    "Planner omitted declared argument realization: "
                    f"{activity.capability_id}; source_ref={source_ref}; "
                    + ",".join(missing)
                )
        # Numeric conservation must retain field identity. An unrelated argument
        # (for example intensity=1.0) cannot witness a requested count=1.
        # Check each source independently, including optional/defaulted inputs.
        for source_ref in activity.source_responsibility_refs:
            for name, raw_expected in by_ref[source_ref].bindings.items():
                if name in scoped_count_bindings:
                    continue
                expected = responsibility_binding_material_value(raw_expected)
                parameter_schema = properties.get(name)
                if (
                    isinstance(expected, bool)
                    or not isinstance(expected, (int, float))
                    or not isinstance(parameter_schema, dict)
                    or parameter_schema.get("type") not in ("number", "integer")
                ):
                    continue
                actual = activity.args.get(name)
                if (
                    isinstance(actual, bool)
                    or not isinstance(actual, (int, float))
                    or Decimal(str(actual)) != Decimal(str(expected))
                ):
                    raise AuthoritativeGroundingValidationError(
                        "Planner numeric Capability input contradicts UMI binding: "
                        f"{activity.capability_id}.{name}; source_ref={source_ref} "
                        f"expected={expected!r} actual={actual!r}"
                    )
        cited_quotes: dict[str, str] = {}
        for parameter, span in activity.argument_sources.items():
            if parameter not in activity.args:
                raise AuthoritativeGroundingValidationError(
                    "Planner argument source names a missing argument: "
                    f"{activity.activity_id}.{parameter}"
                )
            if isinstance(span, FastPlannerSituationArgumentSource):
                observed = situation_observations.get(span.situation_interpretation_ref)
                if observed is None or not provider_resolves_required_source(definition, parameter):
                    raise AuthoritativeGroundingValidationError(
                        "Planner Situation source must cite a current perception "
                        f"observation for a provider-owned source: {activity.activity_id}.{parameter}"
                    )
                # Where the resource is comes from that observation, so its numbers do.
                if not _source_numbers(activity.args[parameter]) <= _source_numbers(observed):
                    raise AuthoritativeGroundingValidationError(
                        "Planner Situation source contradicts its cited observation: "
                        f"{activity.activity_id}.{parameter}"
                    )
                continue
            source_text = request.original_user_text
            contextual = isinstance(span, FastPlannerResponsibilityArgumentSource)
            if contextual:
                if span.source_responsibility_ref not in activity.source_responsibility_refs:
                    raise AuthoritativeGroundingValidationError(
                        "Planner argument source must cite an owning Responsibility"
                    )
                source_text = by_ref[span.source_responsibility_ref].outcome
            try:
                quote = resolve_user_turn_source_span(source_text, argument_source_span(span))
                cited_quotes[parameter] = quote
            except ValueError as exc:
                raise AuthoritativeGroundingValidationError(
                    "Planner argument source must cite its immutable source: "
                    f"{activity.activity_id}.{parameter}"
                ) from exc
            if provider_resolves_required_source(definition, parameter):
                # A number perception reported and the cited words lack came from the
                # observation; attributing it to the person is false provenance.
                observed_numbers = {
                    number for value in situation_observations.values() for number in _source_numbers(value)
                }
                if (_source_numbers(activity.args[parameter]) & observed_numbers) - _source_numbers(quote):
                    raise AuthoritativeGroundingValidationError(
                        "Planner source attributes an observed value to the person's words; "
                        f"cite its Situation observation: {activity.activity_id}.{parameter}"
                    )
            if not quote.strip() or (not contextual and not any(
                by_ref[ref].source_evidence is not None
                and user_turn_source_span_contains(
                    by_ref[ref].source_evidence, span, source=source_text,
                )
                for ref in activity.source_responsibility_refs
            )):
                raise AuthoritativeGroundingValidationError(
                    "Planner argument source must stay inside an owning Responsibility source span: "
                    f"{activity.activity_id}.{parameter}"
                )
        required_inputs = set(input_schema.get("required") or [])
        authoritative_bindings = {
            str(name): responsibility_binding_material_value(value)
            for ref in activity.source_responsibility_refs
            for name, value in by_ref[ref].bindings.items()
            if name not in scoped_count_bindings
        }
        binding_grounded_parameters = set(authoritative_bindings)
        for binding_name in authoritative_bindings:
            realization = _argument_realization_contract(definition, binding_name)
            if isinstance(realization, dict):
                binding_grounded_parameters.update(
                    str(name) for name in realization.get("arguments") or []
                )
        falsely_cited = binding_grounded_parameters.intersection(activity.argument_sources)
        falsely_cited.difference_update(scoped_count_parameters)
        if falsely_cited:
            raise AuthoritativeGroundingValidationError(
                "Planner binding-grounded argument cannot cite the current UserTurn: "
                f"{activity.capability_id}; arguments={','.join(sorted(falsely_cited))}"
            )
        memory_parameters: set[str] = set()
        if activity.capability_id == "chromie.memory.retrieve_verified_tool_result":
            # The opaque evidence/tool identities come from trusted context,
            # never from the user's utterance. Validate the whole selected tuple
            # before accepting any of its arguments as grounded. Runtime still
            # checks freshness and returns the actual result after selection.
            index = request.context.get("verified_tool_memory_index")
            material = activity.args.get("material_args")
            matches = [
                item for item in (index if isinstance(index, list) else [])
                if isinstance(item, dict)
                and item.get("evidence_id") == activity.args.get("evidence_id")
                and item.get("tool_id") == activity.args.get("tool_id")
                and isinstance(item.get("request_args"), dict)
                and isinstance(material, dict) and material
                and all(
                    key in item["request_args"]
                    and _material_values_equal(value, item["request_args"][key])
                    for key, value in material.items()
                )
            ]
            if len(matches) != 1:
                raise AuthoritativeGroundingValidationError(
                    "verified-memory retrieval requires one exact trusted index match"
                )
            if any(
                name in authoritative_bindings
                and not _material_values_equal(value, authoritative_bindings[name])
                for name, value in material.items()
            ):
                raise AuthoritativeGroundingValidationError(
                    "verified-memory material arguments contradict UMI bindings"
                )
            memory_parameters = {"evidence_id", "tool_id", "material_args"}
        for parameter in sorted(required_inputs | set(activity.args)):
            parameter_schema = properties.get(parameter)
            if not isinstance(parameter_schema, dict):
                continue
            if parameter in memory_parameters:
                continue
            # Omitted unbound defaults are executable below Planner. A user/Goal
            # binding still owns WHAT even when the provider declares a default, so
            # Planner may neither omit nor replace that explicit semantic value.
            if (
                parameter not in activity.args
                and "default" in parameter_schema
                and parameter not in authoritative_bindings
            ):
                continue
            # target_ref is not authored from a UMI scalar binding.  UMI owns the
            # person/addressee meaning; the Planner realizes that meaning against
            # the Runtime's current trusted target evidence.  Validate the exact
            # opaque reference independently of a Capability's optional
            # argument_realization metadata so a valid live target does not look
            # like an invented required input.
            if parameter == "target_ref":
                target_context = request.context.get("planner_target_evidence_context")
                target_evidence = (
                    target_context.get("target_evidence")
                    if isinstance(target_context, dict)
                    else None
                )
                target = (
                    target_evidence.get("target")
                    if isinstance(target_evidence, dict) and target_evidence.get("available")
                    else None
                )
                expected_target_ref = str(
                    target.get("target_ref") if isinstance(target, dict) else ""
                ).strip()
                actual_target_ref = str(activity.args.get(parameter) or "").strip()
                if not expected_target_ref or actual_target_ref != expected_target_ref:
                    raise AuthoritativeGroundingValidationError(
                        "Planner target realization must copy exact "
                        "current trusted target evidence: "
                        f"{activity.capability_id}.{parameter}"
                    )
                continue
            realization_sources = [
                binding_name
                for binding_name in authoritative_bindings
                if (
                    realization := _argument_realization_contract(
                        definition,
                        binding_name,
                    )
                )
                is not None
                and parameter in {str(name) for name in realization.get("arguments") or []}
            ]
            if realization_sources:
                if _is_physical_resource_structured_realization(
                    definition,
                    parameter_schema,
                ):
                    actual_subtree = activity.args.get(parameter)
                    missing_sources = [
                        binding_name
                        for binding_name in realization_sources
                        if not _contains_exact_material_value(
                            actual_subtree,
                            authoritative_bindings[binding_name],
                        )
                    ]
                    if missing_sources:
                        raise AuthoritativeGroundingValidationError(
                            "Planner structured resource realization omitted "
                            "exact UMI bindings: "
                            f"{activity.capability_id}.{parameter}="
                            + ",".join(sorted(missing_sources))
                        )
                continue
            if provider_resolves_required_source(definition, parameter):
                source_value = activity.args.get(parameter)
                unresolved = source_value in ({"status": "unknown"}, {"status": "provider_resolved"})
                if not unresolved and parameter not in activity.argument_sources:
                    raise AuthoritativeGroundingValidationError(
                        "Planner unbound provider-resolved source must contain "
                        f"only its unresolved status: {activity.capability_id}.{parameter}"
                    )
                if unresolved and parameter in activity.argument_sources:
                    raise AuthoritativeGroundingValidationError(
                        "Planner unresolved provider source cannot claim a source citation"
                    )
                continue
            derivation = _argument_derivation_contract(definition, parameter)
            if derivation is not None:
                source_parameter = str(derivation.get("source_argument") or "").strip()
                if (
                    not source_parameter
                    or source_parameter == parameter
                    or source_parameter not in activity.args
                ):
                    raise AuthoritativeGroundingValidationError(
                        "Planner derived Capability input lacks its declared source "
                        f"argument: {activity.capability_id}.{parameter}"
                    )
                source_value = activity.args[source_parameter]
                source_schema = properties.get(source_parameter)
                source_is_grounded = False
                if source_parameter in authoritative_bindings:
                    expected = authoritative_bindings[source_parameter]
                    source_is_grounded = (
                        source_value == expected
                        or str(source_value).strip() == str(expected).strip()
                    )
                elif source_parameter in activity.argument_sources:
                    # Source spans were already checked against the immutable UserTurn.
                    source_is_grounded = True
                elif isinstance(source_schema, dict) and source_schema.get("type") == "string":
                    source_is_grounded = any(
                        literal_intent_argument(
                            source_value,
                            outcome=by_ref[ref].outcome,
                            source_text=request.original_user_text,
                        )
                        for ref in activity.source_responsibility_refs
                    )
                if not source_is_grounded:
                    raise AuthoritativeGroundingValidationError(
                        "Planner derived Capability input depends on an ungrounded "
                        f"source argument: {activity.capability_id}.{parameter}<-{source_parameter}"
                    )
                if (
                    bool(derivation.get("require_exact_source_value", True))
                    and not _contains_exact_material_value(
                        activity.args.get(parameter), source_value
                    )
                ):
                    raise AuthoritativeGroundingValidationError(
                        "Planner derived Capability input changed canonical source "
                        f"identity: {activity.capability_id}.{parameter}<-{source_parameter}"
                    )
                continue
            if parameter not in authoritative_bindings:
                if parameter in activity.argument_sources:
                    value = activity.args.get(parameter)
                    if (
                        fast_capability_acquires_information(definition)
                        and parameter_schema.get("type") == "string"
                        and not parameter_schema.get("enum")
                        and isinstance(value, str)
                        and not _cited_span_supports_string(value, cited_quotes[parameter], witnesses=[
                            *(by_ref[ref].outcome for ref in activity.source_responsibility_refs),
                            *person_told_memory_texts(request.context)])
                    ):
                        raise AuthoritativeGroundingValidationError(
                            "Planner cited span does not contain its string value: "
                            f"{activity.capability_id}.{parameter}"
                        )
                    continue
                # Planner owns HOW inside the selected Capability contract. UMI need
                # not duplicate an exact named value already in its complete outcome.
                # UserTurn-derived values may still prove provenance literally; raw
                # text alone must not lend a sibling's value to this Activity.
                if parameter_schema.get("type") == "string" and any(
                    literal_intent_argument(
                        activity.args.get(parameter),
                        outcome=by_ref[ref].outcome,
                        source_text=request.original_user_text,
                    )
                    for ref in activity.source_responsibility_refs
                ):
                    continue
                if (fast_capability_acquires_information(definition) and isinstance(activity.args.get(parameter), str)
                        and sum(activity.args[parameter] in text
                                for text in person_told_memory_texts(request.context)) == 1):
                    continue  # a fact the person told and Chromie keeps (owner decision 2026-10-26)
                if _drop_redundant_unbound_schema_default(
                    activity.args,
                    parameter=parameter,
                    parameter_schema=parameter_schema,
                    required_inputs=required_inputs,
                ):
                    continue
                if parameter not in required_inputs and "default" in parameter_schema:
                    # Optional defaults define the provider's omission behavior, not
                    # semantic ownership. A schema-valid explicit non-default value is
                    # a legitimate Planner HOW decision; exact redundant defaults are
                    # removed above so model-authored Work stays minimal.
                    continue
                raise AuthoritativeGroundingValidationError(
                    "Planner cannot invent an unbound Capability input before "
                    "canonical Goal grounding: "
                    f"{activity.capability_id}.{parameter}"
                )
            actual = activity.args.get(parameter)
            expected = authoritative_bindings[parameter]
            # Use the same material-value equivalence as canonical Goal
            # grounding; capitalization/whitespace must not change whether an
            # otherwise identical bound value is admitted at the earlier stage.
            if not _material_values_equal(actual, expected):
                raise AuthoritativeGroundingValidationError(
                    "Planner required Capability input contradicts UMI "
                    f"binding: {activity.capability_id}.{parameter}"
                )

    # WHAT uncertainty belongs to UMI. A terminal HOW result may preserve it in
    # clarification provenance, but cannot silently decide or discard it. Check
    # after individual gap validation so invented citations keep their diagnosis.
    if output.disposition in {"execute", "respond", "clarify", "mixed"}:
        cited_meaning = {
            gap.source_reference
            for activity in clarification_activities
            for gap in activity.information_gaps
            if gap.source_kind == "unresolved_meaning"
        }
        missing_meaning = unresolved_meaning - cited_meaning
        if missing_meaning:
            raise AuthoritativeGroundingValidationError(
                "Planner terminal work omitted UMI unresolved meaning: "
                + ",".join(sorted(missing_meaning))
            )
    blocked_refs = {
        ref for activity in clarification_activities
        for ref in activity.source_responsibility_refs
    }
    conflicting_refs = {
        ref for activity in terminal_activities
        for ref in activity.source_responsibility_refs if ref in blocked_refs
    }
    if conflicting_refs:
        raise AuthoritativeGroundingValidationError(
            "Planner cannot complete or execute a Responsibility blocked "
            "by its clarification: " + ",".join(sorted(conflicting_refs))
        )


def capability_argument_errors(
    plan: CanonicalPlan,
    capability_payload: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    allowed = {item["capability_id"]: item for item in capability_payload}
    errors: list[dict[str, Any]] = []
    for step in plan.steps:
        capability = allowed.get(step.capability_id)
        if capability is None:
            continue
        schema_errors = validate_args_for_schema(
            step.args,
            capability.get("input_schema") or {},
        )
        if schema_errors:
            errors.append(
                {
                    "type": "invalid_args",
                    "step_id": step.step_id,
                    "capability_id": step.capability_id,
                    "errors": schema_errors[:8],
                }
            )
    return errors


def validate_work_reuse_selection(
    output: Any,
    *,
    context: dict[str, Any] | None,
) -> None:
    """Validate explicit Planner reuse references without choosing reuse.

    Planner owns the semantic decision by either citing a supplied
    provisional Activity ID or omitting it. This check is deliberately
    mechanical: cited IDs must exist and the selected step must preserve
    the Activity's immutable Capability, arguments, and timing. The Host
    later validates canonical Goal ownership and live runtime state.
    """

    raw_activities = (context or {}).get("existing_work_activities")
    activities = (
        [item for item in raw_activities if isinstance(item, dict)]
        if isinstance(raw_activities, list)
        else []
    )
    by_id = {
        str(item.get("activity_id") or "").strip(): item
        for item in activities
        if str(item.get("activity_id") or "").strip()
    }
    cited: set[str] = set()
    for step in output.steps:
        activity_id = str(step.reuse_activity_id or "").strip()
        if not activity_id:
            continue
        if activity_id in cited:
            raise PlannerDTOContractError(f"reuse_activity_id is duplicated: {activity_id}")
        cited.add(activity_id)
        activity = by_id.get(activity_id)
        if activity is None:
            raise PlannerDTOContractError(
                f"reuse_activity_id was not supplied by Runtime: {activity_id}"
            )
        if step.capability_id != str(activity.get("capability_id") or ""):
            raise PlannerDTOContractError(f"reuse_activity_id {activity_id} changes capability_id")
        if step.args != dict(activity.get("args") or {}):
            raise PlannerDTOContractError(f"reuse_activity_id {activity_id} changes immutable args")

    cancelled = list(output.cancel_activity_ids)
    if len(cancelled) != len(set(cancelled)):
        raise PlannerDTOContractError("cancel_activity_ids must be unique")
    if set(cancelled) - set(by_id):
        raise PlannerDTOContractError("cancellation must cite supplied Runtime Activity IDs")
    if set(cancelled).intersection(cited):
        raise PlannerDTOContractError("one Activity cannot be both reused and cancelled")
    # Omission is NO_CHANGE. The Planner may reuse a subset and add Work;
    # cancellation is a separate explicit decision, never inferred from a new Plan.


def validated_fail_safe_progress(
    raw_output: Any,
    *,
    responsibility_refs: list[str],
) -> list[FastPlannerProgressAct]:
    """Retain independently valid, non-terminal progress from an invalid Plan.

    Progress carries no result, completion, Capability, or execution claim.  The
    invalid Plan wrapper and every terminal Activity remain discarded.  Exact
    duplicates are collapsed so one malformed model response cannot schedule
    repeated audible acknowledgements.
    """

    if not isinstance(raw_output, dict):
        return []
    allowed_refs = set(responsibility_refs)
    retained: list[FastPlannerProgressAct] = []
    seen: set[tuple[Any, ...]] = set()
    for candidate in raw_output.get("activities") or []:
        if not isinstance(candidate, dict) or candidate.get("role") != "progress":
            continue
        try:
            activity = FastPlannerProgressAct.model_validate(candidate)
        except ValidationError:
            continue
        refs = set(activity.source_responsibility_refs)
        if not refs or not refs.issubset(allowed_refs):
            continue
        key = (
            activity.progress_kind,
            activity.speech_act,
            activity.text,
            activity.timing,
            tuple(sorted(refs)),
        )
        if key in seen:
            continue
        seen.add(key)
        retained.append(activity)
    return retained


def _effective_idempotent_read_args(
    args: dict[str, Any],
    *,
    capability: dict[str, Any],
) -> dict[str, Any]:
    """Return provider-effective args for duplicate safe-read comparison.

    A side-effect-free idempotent Capability may expose optional schema defaults.
    Omitting such a field and spelling the exact default are the same provider read,
    even when one spelling was explicitly grounded by UMI and the other relies on the
    provider contract.  Apply defaults only to the comparison surface; do not mutate
    Planner-authored Work or fabricate provenance.
    """

    effective = copy.deepcopy(args)
    schema = capability.get("input_schema")
    properties = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(properties, dict):
        return effective
    for parameter, parameter_schema in properties.items():
        if parameter in effective or not isinstance(parameter_schema, dict):
            continue
        if "default" in parameter_schema:
            effective[parameter] = copy.deepcopy(parameter_schema["default"])
    return effective


def drop_repeated_identical_activities(
    output: FastPlannerAdvanceModelOutput,
) -> tuple[FastPlannerAdvanceModelOutput, list[dict[str, Any]]]:
    """An Activity listed twice, identical down to its activity_id, is one Activity.

    Live 2026-10-12 (ctl_weather_zh): the decoder repeated a complete weather read with
    the same activity_id and the turn failed closed. The identity already names one
    Activity, so the repeat is transport repetition, not a second decision. One
    activity_id with different content still fails closed in validation.
    """

    retained: list[Any] = []
    seen: set[str] = set()
    repairs: list[dict[str, Any]] = []
    for activity in output.activities:
        encoded = json.dumps(activity.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
        if encoded in seen:
            repairs.append({"normalization": "repeated_identical_activity_removed",
                            "activity_id": activity.activity_id})
            continue
        seen.add(encoded)
        retained.append(activity)
    if not repairs:
        return output, []
    return output.model_copy(update={"activities": retained}), repairs


def _read_state_snapshots(
    activities: list[Any], definitions: dict[str, dict[str, Any]],
) -> dict[str, frozenset[str] | None]:
    """The state-changing Activities each Activity waits for, directly or through others.

    Two identical idempotent reads observe the same state only when they wait for the same
    effects: idempotent means a repeat changes nothing, not that a read after an action sees
    what a read before it saw (review 2026-10-23: read → walk → read lost its second read).
    An Activity with an unknown dependency has no snapshot (None) and is never merged, so
    validation still rejects it.
    """

    snapshots: dict[str, frozenset[str] | None] = {}
    for activity in activities:
        dependencies = list(getattr(activity, "depends_on", None) or [])
        if any(ref not in snapshots or snapshots[ref] is None for ref in dependencies):
            snapshots[activity.activity_id] = None
            continue
        effects: set[str] = set()
        for ref in dependencies:
            effects |= snapshots[ref] or frozenset()
            if ref in definitions and definitions[ref].get("side_effect_free") is not True:
                effects.add(ref)
        snapshots[activity.activity_id] = frozenset(effects)
    return snapshots


def merge_identical_reads_across_responsibilities(
    output: FastPlannerAdvanceModelOutput,
    *,
    capabilities: list[dict[str, Any]],
) -> tuple[FastPlannerAdvanceModelOutput, list[dict[str, Any]]]:
    """One identical read serves every Responsibility that wrote it (owner decision 2026-10-23).

    Live 2026-10-22/23 (info_umbrella_zh): "明天北京会下雨吗？我要不要带伞？" planned a second,
    identical weather read for the umbrella question "using act_1's data"; it cited the first
    question's "北京" and Host rejected the turn. The count was a 0.27-nat near-tie and no
    model-input change moved it. Only an idempotent, side-effect-free Capability with
    byte-identical arguments that waits for the same state changes is merged: the earlier
    Activity keeps its provenance, serves the union of Responsibilities and is then validated
    like any authored Activity.
    """

    by_id = {str(item.get("capability_id") or ""): item for item in capabilities if isinstance(item, dict)}
    snapshots = _read_state_snapshots(output.activities, {
        activity.activity_id: by_id.get(getattr(activity, "capability_id", "")) or {}
        for activity in output.activities if activity.role == "capability"})
    retained: list[Any] = []
    first: dict[str, int] = {}
    removed: dict[str, str] = {}
    repairs: list[dict[str, Any]] = []
    for activity in output.activities:
        if activity.role == "capability" and any(ref in removed for ref in activity.depends_on):
            activity = activity.model_copy(update={"depends_on": list(dict.fromkeys(
                removed.get(ref, ref) for ref in activity.depends_on))})
        definition = by_id.get(getattr(activity, "capability_id", "")) or {}
        if activity.role != "capability" or not (
            definition.get("idempotent") is True and definition.get("side_effect_free") is True
        ):
            retained.append(activity)
            continue
        signature = json.dumps({"capability_id": activity.capability_id, "args": activity.args},
                               ensure_ascii=False, sort_keys=True)
        index = first.get(signature)
        if index is None or snapshots.get(activity.activity_id) is None or (
            snapshots[activity.activity_id] != snapshots.get(retained[index].activity_id)
        ):
            if index is None and snapshots.get(activity.activity_id) is not None:
                first[signature] = len(retained)
            retained.append(activity)
            continue
        twin = retained[index]
        refs = list(dict.fromkeys([*twin.source_responsibility_refs, *activity.source_responsibility_refs]))
        retained[index] = twin.model_copy(update={"source_responsibility_refs": refs})
        removed[activity.activity_id] = twin.activity_id
        repairs.append({"normalization": "identical_read_merged_across_responsibilities",
                        "retained_activity_id": twin.activity_id, "removed_activity_id": activity.activity_id,
                        "capability_id": activity.capability_id, "source_responsibility_refs": refs})
    if not repairs:
        return output, []
    # depends_on cites only earlier Activities, so every later dependent was remapped above.
    return output.model_copy(update={"activities": retained}), repairs


def reanchor_turn_citations_to_outcomes(
    output: FastPlannerAdvanceModelOutput, *, source: str,
    responsibilities: list[CognitiveResponsibilityProposal], capabilities: list[dict[str, Any]],
    earlier_talk: list[str],
) -> tuple[FastPlannerAdvanceModelOutput, list[dict[str, Any]]]:
    """Cite a resolved value where it is: the Responsibility outcome (owner decision 2026-10-23).

    Live 2026-10-23 (long_park_day_en): for "Will it rain there this afternoon?" UMI resolved
    "there" to Beijing in its outcome; the Planner wrote location "Beijing" but cited the turn's
    "there", and Host rejected the turn. The turn-versus-outcome choice was a 0.1-nat near-tie.
    Only an information read's free-text value whose cited turn words lack it, which occurs
    verbatim exactly once in an outcome of a Responsibility that Activity serves, and which
    the talk already said (this turn outside the cited span included: live 2026-10-27, "我明天要去广州
    出差，那边热不热？" cited "那边" for 广州), moves to that outcome span; the value is unchanged and
    validation follows. A read merged across Responsibilities serves outcomes that each state the
    value, so the first such outcome in the Activity's Responsibility order is cited (live 2026-10-27,
    "北京今天冷不冷？我出门要不要多穿点？": the merged read found 北京 in both outcomes, stayed on "今天冷",
    and asked where). A value that only the outcome holds would let UMI override the person's own words
    ("What is the weather in Paris?" with an outcome saying Chongqing still fails closed). An
    outcome citation whose tokens miss its value moves to that value's single verbatim run in the
    same outcome.
    """

    by_id = {str(item.get("capability_id") or ""): item for item in capabilities if isinstance(item, dict)}
    outcomes = {item.local_ref: item.outcome for item in responsibilities}
    activities: list[Any] = []
    repairs: list[dict[str, Any]] = []
    for activity in output.activities:
        definition = by_id.get(getattr(activity, "capability_id", "")) or {}
        if activity.role != "capability" or not activity.argument_sources or not fast_capability_acquires_information(definition):
            activities.append(activity)
            continue
        properties = (definition.get("input_schema") or {}).get("properties") or {}
        sources = dict(activity.argument_sources)
        for parameter, span in activity.argument_sources.items():
            value = activity.args.get(parameter)
            schema = properties.get(parameter) if isinstance(properties.get(parameter), dict) else {}
            if (isinstance(span, FastPlannerSituationArgumentSource)
                    or not isinstance(value, str) or schema.get("type") != "string" or schema.get("enum")):
                continue
            if isinstance(span, FastPlannerResponsibilityArgumentSource):
                # A cited outcome run that misses the value moves to the value's single verbatim run in
                # that same outcome; value and source stay the Planner's (live 2026-10-25: "上海" was
                # cited as r1.t1-r1.t2, which reads "答上", and the turn failed closed).
                outcome = outcomes.get(span.source_responsibility_ref, "")
                try:
                    quote = resolve_user_turn_source_span(outcome, span.local_span())
                except ValueError:
                    continue
                found = ([] if _cited_span_supports_string(value, quote)
                         else _verbatim_outcome_spans(span.source_responsibility_ref, outcome, value))
                normalization = "outcome_citation_reanchored_in_outcome"
            else:
                try:
                    quote = resolve_user_turn_source_span(source, span)
                except ValueError:
                    continue
                if _cited_span_supports_string(value, quote) or not any(value in text for text in earlier_talk):
                    continue
                found = next((runs for ref in activity.source_responsibility_refs if ref in outcomes
                              if len(runs := _verbatim_outcome_spans(ref, outcomes[ref], value)) == 1), [])
                normalization = "turn_citation_reanchored_to_outcome"
            if len(found) == 1:
                sources[parameter] = found[0]
                repairs.append({"normalization": normalization, "activity_id": activity.activity_id,
                                "parameter": parameter, "source_responsibility_ref": found[0].source_responsibility_ref})
        activities.append(activity.model_copy(update={"argument_sources": sources})
                          if sources != activity.argument_sources else activity)
    if not repairs:
        return output, []
    return output.model_copy(update={"activities": activities}), repairs


def person_told_memory_texts(context: dict[str, Any]) -> list[str]:
    """Lasting facts the person told Chromie that she keeps (owner decision 2026-10-26), as Planner Memory."""
    memory = context.get("session_memory")
    active = memory.get("active_memory") if isinstance(memory, dict) else None
    entries = active.get("entries") if isinstance(active, dict) else None
    # One fact per key: its working and long-term copies are the same fact (live 2026-10-27: both held 上海,
    # the rule asked for exactly one, and "那下班的时候呢？" failed closed).
    facts = {str(entry["key"]): str(entry.get("text") or "") for entry in reversed(project_active_memory_for_role(
        entries if isinstance(entries, list) else [], role="planner")) if entry.get("kind") == "fact" and entry.get("key")}
    return list(facts.values())


def reanchor_turn_citations_to_memory(
    output: FastPlannerAdvanceModelOutput, *, source: str, capabilities: list[dict[str, Any]],
    memory_texts: list[str],
) -> tuple[FastPlannerAdvanceModelOutput, list[dict[str, Any]]]:
    """Ground a value the person told in an earlier conversation in the fact Chromie keeps.

    Live 2026-10-26 (adult_umbrella_no_city_zh T5): in a later conversation "明天早上上班要不要带伞？"
    was planned for 上海 from the kept "用户在上海上班。", but the only citation the Planner can write
    is the turn, whose words lack it, and the turn failed closed. Only an information read's
    free-text value whose cited turn words lack it and which one kept fact holds verbatim loses
    that turn citation; validation then grounds it in that fact (Charter: Planner uses Memory as
    evidence for HOW). The value is unchanged.
    """

    by_id = {str(item.get("capability_id") or ""): item for item in capabilities if isinstance(item, dict)}
    activities: list[Any] = []
    repairs: list[dict[str, Any]] = []
    for activity in output.activities:
        definition = by_id.get(getattr(activity, "capability_id", "")) or {}
        if activity.role != "capability" or not activity.argument_sources or not fast_capability_acquires_information(definition):
            activities.append(activity)
            continue
        properties = (definition.get("input_schema") or {}).get("properties") or {}
        sources = dict(activity.argument_sources)
        for parameter, span in activity.argument_sources.items():
            value = activity.args.get(parameter)
            schema = properties.get(parameter) if isinstance(properties.get(parameter), dict) else {}
            if (isinstance(span, (FastPlannerSituationArgumentSource, FastPlannerResponsibilityArgumentSource))
                    or not isinstance(value, str) or schema.get("type") != "string" or schema.get("enum")):
                continue
            try:
                quote = resolve_user_turn_source_span(source, span)
            except ValueError:
                continue
            if not _cited_span_supports_string(value, quote) and sum(value in text for text in memory_texts) == 1:
                sources.pop(parameter)
                repairs.append({"normalization": "turn_citation_reanchored_to_memory",
                                "activity_id": activity.activity_id, "parameter": parameter})
        activities.append(activity.model_copy(update={"argument_sources": sources})
                          if sources != activity.argument_sources else activity)
    if not repairs:
        return output, []
    return output.model_copy(update={"activities": activities}), repairs


def clarify_ungrounded_information_inputs(
    output: FastPlannerAdvanceModelOutput, *, request: CognitiveWorkRequest,
    responsibilities: list[CognitiveResponsibilityProposal], capabilities: list[dict[str, Any]],
) -> tuple[FastPlannerAdvanceModelOutput, list[dict[str, Any]]]:
    """Ask for a required read input that no source states instead of reading an invented one.

    Live 2026-10-26 (adult_umbrella_no_city_zh): for "明天早上上班要不要带伞？" the Planner read the
    weather for "current_location" and, in a later conversation, for "unknown", which was geocoded
    to Unknown, Bangladesh, and reported as the person's weather. A required free-text input of an
    information read that neither its cited same-script words, the served outcomes nor a kept fact
    state becomes that input's question to the person, and the read's Responsibilities are decided
    clarify (a genuine user-resolvable clarification, never an invented value; the owner wants
    Chromie to ask where the person works). The value is never guessed or replaced.
    """

    by_id = {str(item.get("capability_id") or ""): item for item in capabilities if isinstance(item, dict)}
    by_ref = {item.local_ref: item for item in responsibilities}
    kept = person_told_memory_texts(request.context)
    depended = {key for activity in output.activities for key in getattr(activity, "depends_on", None) or []}
    gaps: dict[str, list[str]] = {}
    for activity in output.activities:
        definition = by_id.get(getattr(activity, "capability_id", "")) or {}
        refs = set(activity.source_responsibility_refs)
        if (activity.role != "capability" or not fast_capability_acquires_information(definition)
                or activity.activity_id in depended or not refs <= set(by_ref)
                or any(other is not activity and refs & set(other.source_responsibility_refs)
                       for other in output.activities)):
            continue
        input_schema = definition.get("input_schema") or {}
        properties = input_schema.get("properties") or {}
        bound = {name for ref in refs for name in by_ref[ref].bindings}
        witnesses = [*(by_ref[ref].outcome for ref in refs), *kept]
        for parameter in input_schema.get("required") or []:
            value, schema = activity.args.get(parameter), properties.get(parameter) or {}
            span = activity.argument_sources.get(parameter)
            if (parameter in bound or not isinstance(value, str) or schema.get("type") != "string"
                    or schema.get("enum") or "default" in schema or isinstance(span, FastPlannerSituationArgumentSource)):
                continue
            if span is None:
                grounded = any(_stands_in(value, text) for text in [*witnesses, request.original_user_text])
            else:
                text = (by_ref[span.source_responsibility_ref].outcome
                        if isinstance(span, FastPlannerResponsibilityArgumentSource) and span.source_responsibility_ref in by_ref
                        else request.original_user_text)
                try:
                    quote = resolve_user_turn_source_span(text, argument_source_span(span))
                except ValueError:
                    continue  # a malformed citation stays a validation failure
                grounded = _cited_span_supports_string(value, quote, witnesses=witnesses)
            if not grounded:
                gaps.setdefault(activity.activity_id, []).append(str(parameter))
    if not gaps:
        return output, []
    activities: list[Any] = []
    clarified_refs: set[str] = set()
    for activity in output.activities:
        if activity.activity_id not in gaps:
            activities.append(activity)
            continue
        clarified_refs |= set(activity.source_responsibility_refs)
        activities.append(FastPlannerInputNeed(
            role="clarification", activity_id="clarify_" + activity.activity_id,
            source_responsibility_refs=list(activity.source_responsibility_refs),
            information_gaps=[PlannerInformationGap(
                gap_id=f"{activity.activity_id}:{parameter}", required_for=[parameter],
                description=(f"{parameter} for {activity.capability_id} is stated by neither the person, "
                             "the conversation nor what Chromie keeps"),
                preferred_resolution="ask_user", source_kind="execution_input",
                source_reference=activity.capability_id,
                resolution_sources_considered=["authoritative_context", "capability_schema"],
            ) for parameter in gaps[activity.activity_id]]))
    decisions = {ref: (decision.model_copy(update={"decision": "clarify", "missing": []})
                       if ref in clarified_refs else decision)
                 for ref, decision in output.responsibility_decisions.items()}
    roles = {activity.role for activity in activities}
    disposition = "clarify" if roles == {"clarification"} else "mixed"
    repairs = [{"normalization": "ungrounded_input_clarified", "activity_id": key, "parameters": value}
               for key, value in gaps.items()]
    return output.model_copy(update={"activities": activities, "responsibility_decisions": decisions,
                                     "disposition": disposition}), repairs


def _verbatim_outcome_spans(ref: str, outcome: str, value: str) -> list[FastPlannerResponsibilityArgumentSource]:
    """Every outcome token run whose text is exactly ``value``."""
    tokens = responsibility_outcome_source_tokens(ref, outcome)
    spans = []
    for index, first in enumerate(tokens):
        for last in tokens[index:]:
            text = outcome[first["start"]:last["end"]]
            if text == value:
                spans.append(FastPlannerResponsibilityArgumentSource(
                    source_responsibility_ref=ref, source_start_token_ref=first["ref"], source_end_token_ref=last["ref"]))
            if len(text) >= len(value):
                break
    return spans


def collapse_redundant_idempotent_read_activities(
    output: FastPlannerAdvanceModelOutput,
    *,
    capabilities: list[dict[str, Any]],
) -> tuple[FastPlannerAdvanceModelOutput, list[dict[str, Any]]]:
    """Collapse semantically identical provider reads without changing Work.

    Only a Capability whose authoritative catalog contract is both idempotent and
    side-effect-free is eligible. Two Activities are duplicates when the same
    Capability and Responsibility ownership resolve to the same effective provider
    arguments after declared optional defaults are applied. Argument-source provenance
    and dependencies have already been validated before this function and are not
    execution identity: a repeated idempotent read returns the same result whenever it
    runs, so two paths to it must not cause duplicate I/O. Distinct effective arguments,
    ownership, or any effectful/non-idempotent Work remain untouched. A dependency on a
    removed duplicate names its retained twin.
    """

    by_id = {
        str(item.get("capability_id") or ""): item
        for item in capabilities
        if isinstance(item, dict) and str(item.get("capability_id") or "")
    }
    snapshots = _read_state_snapshots(output.activities, {
        activity.activity_id: by_id.get(getattr(activity, "capability_id", "")) or {}
        for activity in output.activities if activity.role == "capability"})
    retained: list[Any] = []
    seen: dict[str, str] = {}
    removed: dict[str, str] = {}
    repairs: list[dict[str, Any]] = []
    for activity in output.activities:
        if activity.role != "capability":
            retained.append(activity)
            continue
        if any(ref in removed for ref in activity.depends_on):
            activity = activity.model_copy(update={"depends_on": list(dict.fromkeys(
                removed.get(ref, ref) for ref in activity.depends_on
            ))})
        definition = by_id.get(activity.capability_id) or {}
        if not (definition.get("idempotent") is True and definition.get("side_effect_free") is True):
            retained.append(activity)
            continue
        signature = json.dumps(
            {
                "capability_id": activity.capability_id,
                "effective_args": _effective_idempotent_read_args(
                    activity.args, capability=definition
                ),
                "source_responsibility_refs": sorted(activity.source_responsibility_refs),
                # A read after a state change is a different read (review 2026-10-23).
                "waits_for_effects": sorted(snapshots.get(activity.activity_id) or ()),
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        retained_id = seen.get(signature)
        if retained_id is None:
            seen[signature] = activity.activity_id
            retained.append(activity)
            continue
        removed[activity.activity_id] = retained_id
        repairs.append(
            {
                "normalization": "duplicate_idempotent_read_activity_removed",
                "retained_activity_id": retained_id,
                "removed_activity_id": activity.activity_id,
                "capability_id": activity.capability_id,
                "source_responsibility_refs": sorted(activity.source_responsibility_refs),
            }
        )
    if not repairs:
        return output, []
    # depends_on cites only earlier Activities, so every dependent was remapped above.
    return output.model_copy(update={"activities": retained}), repairs


def canonicalize_fast_argument_source_spans(
    output: FastPlannerAdvanceModelOutput, *, source: str,
    responsibilities: list[CognitiveResponsibilityProposal] | None = None,
) -> FastPlannerAdvanceModelOutput:
    """Mechanically minimize unique literal provenance inside model-selected spans."""

    activities: list[Any] = []
    for activity in output.activities:
        if activity.role != "capability" or not activity.argument_sources:
            activities.append(activity)
            continue
        outcomes = {item.local_ref: item.outcome for item in responsibilities or []}
        narrowed = {}
        for parameter, span in activity.argument_sources.items():
            if isinstance(span, FastPlannerSituationArgumentSource):
                narrowed[parameter] = span
                continue
            contextual = isinstance(span, FastPlannerResponsibilityArgumentSource)
            span_source = outcomes[span.source_responsibility_ref] if contextual else source
            narrowed_span = canonical_literal_user_turn_source_span(
                span_source, argument_source_span(span), activity.args.get(parameter)
            )
            prefix = f"{span.source_responsibility_ref}." if contextual else ""
            narrowed[parameter] = (FastPlannerResponsibilityArgumentSource(
                source_start_token_ref=prefix + narrowed_span.source_start_token_ref,
                source_end_token_ref=prefix + narrowed_span.source_end_token_ref,
                source_responsibility_ref=span.source_responsibility_ref,
            ) if contextual else narrowed_span)
        activities.append(activity.model_copy(update={"argument_sources": narrowed}))
    return output.model_copy(update={"activities": activities})
