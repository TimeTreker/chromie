"""Terminal Evidence reaches Social Cognition directly (owner decision 3).

SC is the interface between the user and Chromie. A result the person asked for must not
be dropped because Activation or the Planner chose no next Work, and the Planner
path must not cause a second SC communication for the same Evidence.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from orchestrator.orchestrator import VoiceAssistant
from orchestrator.runtime.response_plan import build_social_interaction_response
from shared.chromie_contracts.execution_outcome import (
    ExecutionEvidence,
    ExecutionOutcomeBundle,
    GoalExecutionOutcome,
    ModelObservation,
)
from shared.chromie_contracts.interaction import InteractionResponse
from shared.chromie_contracts.plan import (
    CanonicalPlan,
    CanonicalPlanStep,
    canonical_plan_fingerprint,
)
from shared.chromie_contracts.social_cognition import SocialCognitionResolution
from shared.chromie_contracts.tool_result import canonical_value_sha256
from tests.voice_assistant_test_support import bare_voice_assistant

GOAL = "goal-weather"
WEATHER = {"condition": "light rain", "temperature_c": 14}


def _plan(capability_id: str = "chromie.weather.lookup") -> CanonicalPlan:
    return CanonicalPlan(
        plan_id="weather-plan", planner_tier="fast", disposition="execute",
        coverage="complete", confidence=0.95, goal_ids=[GOAL],
        steps=[CanonicalPlanStep(step_id="lookup", capability_id=capability_id,
                                 args={}, source_goal_ids=[GOAL])],
    )


def _bundle(plan: CanonicalPlan, *, status: str = "completed") -> ExecutionOutcomeBundle:
    data = WEATHER if plan.steps[0].capability_id == "chromie.weather.lookup" else {"count": 1}
    observation = ModelObservation(
        status="available", data=data, schema_validated=True,
        output_sha256=canonical_value_sha256(data), output_size_bytes=len(str(data)),
    ) if status == "completed" else None
    step = plan.steps[0]
    return ExecutionOutcomeBundle(
        outcome_id="outcome-weather", turn_id="turn-weather", interaction_id="weather",
        canonical_plan_id=plan.plan_id, canonical_plan_fingerprint=canonical_plan_fingerprint(plan),
        canonical_goal_ids=[GOAL], aggregate_status=status,
        evidence=[ExecutionEvidence(
            evidence_id="weather-result", request_id="request-weather", step_id=step.step_id,
            capability_id=step.capability_id, source_goal_ids=[GOAL], status=status,
            reported_status=status, observation=observation,
            reason_code=None if status == "completed" else "provider_failed",
        )],
        goal_outcomes=[GoalExecutionOutcome(
            goal_id=GOAL, status=status, step_ids=[step.step_id], evidence_ids=["weather-result"],
            completed_step_ids=[step.step_id] if status == "completed" else [],
            unresolved_step_ids=[] if status == "completed" else [step.step_id],
            reason_codes=[] if status == "completed" else ["provider_failed"],
        )],
    )


def _source(output_mode: str = "information", text: str = "What's the weather?") -> InteractionResponse:
    return InteractionResponse(interaction_id="weather", status="ok", metadata={
        "language": "en-US",
        "user_turn_envelope": {"turn_id": "turn-weather",
                               "normalized_input": {"text": text, "language": "en-US"}},
        "user_meaning_interpretation": {"responsibilities": [{
            "local_ref": "r-weather", "outcome": text,
            "confidence": 1.0}]},
        "goal_association": {"associations": [], "new_goals": [{
            "goal_id": GOAL, "source_responsibility_refs": ["r-weather"]}]},
    })


class _Runtime:
    interaction_ledger = None

    def __init__(self) -> None:
        self.requests: list = []

    async def resolve_social_interaction(self, _session, *, request, **_kwargs):
        self.requests.append(request)
        return object(), InteractionResponse(interaction_id="sc-result", status="ok")


def _assistant(planner_result):
    assistant = bare_voice_assistant()
    assistant.session_log = lambda *_args, **_kwargs: None
    assistant.cognitive_runtime = _Runtime()
    assistant.playback_delivery = SimpleNamespace(playback_generation=0)
    assistant.get_http_session = AsyncMock(return_value=object())
    assistant._outcome_response_is_stale = lambda **_kwargs: False
    assistant._planner_state_reentry_response = AsyncMock(return_value=planner_result)
    return assistant


def _run(assistant, plan, bundle, source):
    return asyncio.run(assistant._plan_evidence_bound_capability_result_response(
        source_response=source, bundle=bundle, plan=plan, session_id="session"))


def test_requested_answer_reaches_sc_when_planner_activation_chooses_none() -> None:
    plan = _plan()
    assistant = _assistant(None)

    response = _run(assistant, plan, _bundle(plan), _source())

    assert response is not None and response.interaction_id == "sc-result"
    assistant._planner_state_reentry_response.assert_awaited_once()
    [request] = assistant.cognitive_runtime.requests
    assert request.trigger == "evidence"
    assert request.goal_ids == [GOAL]
    assert request.evidence_refs == ["weather-result"]
    assert request.source_turn["turn_id"] == "turn-weather"
    assert [item.local_ref for item in request.responsibilities] == ["r-weather"]
    [need] = request.communication_needs
    assert (need.owner, need.kind) == ("runtime", "result")
    assert need.source_goal_ids == [GOAL]
    assert need.source_responsibility_refs == ["r-weather"]
    assert need.facts["status"] == "completed"
    assert need.facts["required_result_update"] is True
    assert need.after_step_ids == ["lookup"]
    [evidence] = request.context["trusted_terminal_evidence"]
    assert evidence["evidence_id"] == "weather-result"
    assert evidence["data"] == WEATHER


def test_planner_communication_is_the_only_sc_communication() -> None:
    plan = _plan()
    planner_response = InteractionResponse(interaction_id="planner-result", status="ok")
    assistant = _assistant(planner_response)

    response = _run(assistant, plan, _bundle(plan), _source())

    assert response is planner_response
    assert assistant.cognitive_runtime.requests == []


def test_successful_body_work_reaches_sc_for_optional_communication() -> None:
    plan = _plan("soridormi.blink_eyes")
    assistant = _assistant(None)

    response = _run(assistant, plan, _bundle(plan), _source("body_action", "Blink."))

    assert response is not None
    [request] = assistant.cognitive_runtime.requests
    assert request.communication_needs[0].facts["result_kind"] == "requested_work"


def test_sc_owns_how_the_requested_result_is_said() -> None:
    plan = _plan()
    assistant = _assistant(None)
    _run(assistant, plan, _bundle(plan), _source())
    [request] = assistant.cognitive_runtime.requests
    need = request.communication_needs[0]
    result = SocialCognitionResolution(
        request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
        disposition="communicate", model_call_count=1,
        reason_summary="The person asked for the weather.",
        need_outcomes={need.need_id: "covered"},
        activities=[{"activity_id": "weather-answer", "text": "It's 14 degrees with light rain.",
                     "function": "respond", "truth_stage": "post_evidence",
                     "delivery_phase": need.delivery_phase, "source_goal_ids": [GOAL],
                     "source_responsibility_refs": ["r-weather"],
                     "evidence_refs": ["weather-result"], "addressed_need_ids": [need.need_id]}],
    )
    result.validate_request(request)

    response = build_social_interaction_response(
        request, result, session_id="session", interaction_context=None,
    )

    assert [item.text for item in response.speech] == ["It's 14 degrees with light rain."]


def test_failed_requested_result_cannot_be_silently_dropped_by_sc() -> None:
    plan = _plan()
    assistant = _assistant(None)
    _run(assistant, plan, _bundle(plan, status="failed"), _source())
    [request] = assistant.cognitive_runtime.requests
    need = request.communication_needs[0]
    assert need.facts["status"] == "failed"
    silence = SocialCognitionResolution(
        request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
        disposition="silence", model_call_count=1, reason_summary="Nothing to add.",
        need_outcomes={need.need_id: "pending"},
    )

    with pytest.raises(ValueError, match="terminal Work failure"):
        silence.validate_request(request)


def _pending_answer():
    from orchestrator.runtime.planner_advance_projection import canonical_plan_from_fast_advance
    from shared.chromie_contracts.goal import GoalAssociationResolution
    from shared.chromie_contracts.plan import FastPlannerAdvance

    text = "Blink, then let me know when you're done."
    source = _source(text=text)
    [responsibility] = source.metadata["user_meaning_interpretation"]["responsibilities"]
    refs = [responsibility["local_ref"]]
    association = GoalAssociationResolution(
        turn_id="turn-weather", resolution_status="resolved", confidence=1.0,
        new_goals=[dict(goal_id=GOAL, source_responsibility_refs=refs,
                        description=responsibility["outcome"], source_text=text)],
    )
    advance = FastPlannerAdvance(
        turn_id=association.turn_id, disposition="execute", coverage="complete",
        confidence=1.0, covered_responsibility_refs=refs, activities=[
            dict(activity_id="effect", role="capability", capability_id="soridormi.blink_eyes",
                 args={}, depends_on=[], source_responsibility_refs=refs),
            dict(activity_id="answer", role="complete_response", source_responsibility_refs=refs,
                 timing="sequential", rationale="Report the result of the preceding action."),
        ],
    )
    plan = canonical_plan_from_fast_advance(advance=advance, association=association, user_text=text)
    source.metadata.update(
        canonical_plan=plan.model_dump(mode="json"), canonical_plan_id=plan.plan_id,
        canonical_plan_fingerprint=canonical_plan_fingerprint(plan), turn_id="turn-weather",
        pending_communication_need_ids=[plan.communication_needs[0].need_id],
    )
    return plan, source


@pytest.mark.parametrize("receipt", ["played", "interrupted", "replaced_plan", "different_evidence"])
def test_pending_answer_survives_work_until_its_own_playback(receipt):
    from orchestrator.runtime.capability_runtime import CapabilityRuntimeResult
    from orchestrator.runtime.conversation_state import ConversationStateManager
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from shared.chromie_contracts.interaction import CapabilityRequest, CapabilityResult
    from tests.cognitive_work_test_support import mock_completed_speech_ledger

    plan, source = _pending_answer()
    bundle = _bundle(plan)
    source.capabilities.append(CapabilityRequest(
        request_id="request-weather", capability_id=plan.steps[0].capability_id,
        args={}, metadata={"source_goal_ids": [GOAL]},
    ))
    state = ConversationStateManager(base_conversation_id="effect-and-report")
    text = source.metadata["user_turn_envelope"]["normalized_input"]["text"]
    state.apply_semantic_task_operations_atomically([{
        "operation_id": "create", "operation": "create", "goal": {
            "goal_id": GOAL, "description": text, "source_text": text,
            "source_responsibility_refs": ["r-weather"],
        },
    }], sid="session", user_text=text)
    state.record_interaction_response("session", source)
    state.record_execution_outcome_bundle(bundle, sid="session")
    state.reconcile_execution_outcome_responsibilities(bundle, sid="session")
    assert state.active_goal_snapshots()[0]["responsibility_status"] == "open"
    assistant = _assistant(None)

    async def resolve(_session, *, request, **kwargs):
        [need] = request.communication_needs
        result = SocialCognitionResolution(
            request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
            disposition="communicate", model_call_count=1, reason_summary="The effect is verified.",
            need_outcomes={need.need_id: "covered"},
            activities=[{"activity_id": "report", "text": "Done.", "function": "inform",
                         "truth_stage": "post_evidence", "source_goal_ids": [GOAL],
                         "source_responsibility_refs": ["r-weather"], "evidence_refs": ["weather-result"],
                         "addressed_need_ids": [need.need_id]}],
        )
        return result, build_social_interaction_response(request, result, session_id="session", interaction_context=None)

    assistant.cognitive_runtime.resolve_social_interaction = AsyncMock(side_effect=resolve)
    response = _run(assistant, plan, bundle, source)
    assistant.cognitive_runtime.resolve_social_interaction.assert_awaited_once()
    [released] = assistant.cognitive_runtime.resolve_social_interaction.await_args.kwargs["request"].communication_needs
    assert released.need_id == plan.communication_needs[0].need_id
    assert released.delivery_phase == "immediate" and released.after_step_ids == ["effect"]
    [dependency] = released.facts["completed_work_dependencies"]
    assert dependency["evidence_id"] == "weather-result"
    assert dependency["source_plan_fingerprint"] == canonical_plan_fingerprint(plan)
    assert "completed_work_dependencies" not in plan.communication_needs[0].facts
    assert not response.capabilities
    assert response.speech[0].metadata["communication_completion_goal_ids"] == [GOAL]
    assert plan.communication_needs[0].delivery_phase == "final"
    assert state.active_goal_snapshots()
    execution = CapabilityRuntimeResult(
        interaction_id=response.interaction_id, status="completed", results=[CapabilityResult(
            request_id=response.speech[0].id, capability_id="chromie.speak", status="completed",
            output={"scheduled": True},
        )],
    )
    context = state._task_context_by_goal_id(GOAL)
    if receipt == "replaced_plan":
        context["metadata"]["communication_plan_id"] = "replacement"
    if receipt == "different_evidence":
        context["evidence_summary"]["execution_outcome"]["evidence_ids"] = ["other"]
    played = receipt != "interrupted"
    runtime = InteractionRuntimeCoordinator(
        lambda _: {}, speech_delivery_waiter=AsyncMock(return_value=played),
        interaction_ledger=mock_completed_speech_ledger(response, execution, session_id="session"),
        communicative_goal_completion_recorder=lambda sid, goals, proof:
            state.reconcile_communicative_goal_completion(sid, goals, metadata=proof),
    )
    assert asyncio.run(runtime.record_social_delivery(response, execution, session_id="session")) is played
    assert bool(state.active_goal_snapshots()) == (receipt != "played")
    if receipt != "played":
        assert "communicative_completion" not in context["evidence_summary"]


@pytest.mark.parametrize("missing", ["pending", "qualified", "completed", "selected", "full_work"])
def test_pending_answer_does_not_consume_unrelated_or_unsettled_work(missing):
    from orchestrator.runtime.planner_reentry import pending_terminal_answers

    plan, source = _pending_answer()
    bundle = _bundle(plan, status="failed" if missing == "completed" else "completed")
    if missing == "pending":
        source.metadata["pending_communication_need_ids"] = []
    if missing == "qualified":
        bundle.evidence[0].metadata["completion_qualification_required"] = True
    if missing == "full_work":
        bundle.goal_outcomes[0].acquisition_step_ids = ["effect"]
    selected = set() if missing == "selected" else {"weather-result"}
    assert pending_terminal_answers(source, plan, bundle, selected) == []


def test_released_answer_cannot_hide_an_independent_failure():
    plan, source = _pending_answer()
    plan.goal_ids.append("other")
    plan.goal_outcomes = []  # Use the Plan-wide execute disposition for both Goals.
    plan.steps.append(CanonicalPlanStep(
        step_id="lookup", capability_id="chromie.weather.lookup", args={}, source_goal_ids=["other"],
    ))
    source.metadata.update(canonical_plan=plan.model_dump(mode="json"),
                           canonical_plan_fingerprint=canonical_plan_fingerprint(plan))
    source.metadata["goal_association"]["new_goals"].append(
        {"goal_id": "other", "source_responsibility_refs": ["r-other"]})
    source.metadata["user_meaning_interpretation"]["responsibilities"].append(
        {"local_ref": "r-other", "outcome": "Check the weather.", "confidence": 1.0})
    bundle = _bundle(plan)
    bundle.canonical_goal_ids.append("other")
    bundle.aggregate_status = "partial"
    bundle.evidence.append(ExecutionEvidence(
        evidence_id="failure", request_id="other-request", step_id="lookup",
        capability_id="chromie.weather.lookup", source_goal_ids=["other"],
        status="failed", reported_status="failed", reason_code="provider_failed",
    ))
    bundle.goal_outcomes.append(GoalExecutionOutcome(
        goal_id="other", status="failed", step_ids=["lookup"], evidence_ids=["failure"],
        unresolved_step_ids=["lookup"], reason_codes=["provider_failed"],
    ))
    assistant = _assistant(None)
    _run(assistant, plan, bundle, source)
    [request] = assistant.cognitive_runtime.requests
    answer, failure = request.communication_needs
    assert answer.need_id == plan.communication_needs[0].need_id
    assert failure.source_goal_ids == ["other"]
    assert failure.source_responsibility_refs == ["r-other"]
    assert failure.after_step_ids == ["lookup"]
    assert request.context["work_result"]["status"] == "partial"
    assert failure.facts["status"] == "failed"


def test_pending_answer_rejects_another_execution_identity():
    from orchestrator.runtime.planner_reentry import pending_terminal_answers

    plan, source = _pending_answer()
    bundle = _bundle(plan)
    bundle.interaction_id = "different-interaction"
    with pytest.raises(ValueError, match="does not match the executed plan"):
        pending_terminal_answers(source, plan, bundle, {"weather-result"})
