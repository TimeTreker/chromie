from __future__ import annotations
from orchestrator.runtime.cognitive_runtime import (
    GoalDrivenRuntimeCoordinator,
    CognitiveRuntimePolicy,
)
from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator


import asyncio
import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from tests.cognitive_activation_support import allow_activation

from orchestrator.orchestrator import VoiceAssistant
from orchestrator.runtime.planner_reentry import incremental_execution_outcome_truth
from shared.chromie_contracts.core_interpretation import (
    CognitiveResponsibilityProposal,
)
from shared.chromie_contracts.execution_outcome import (
    ExecutionEvidence,
    ExecutionOutcomeBundle,
    GoalExecutionOutcome,
)
from shared.chromie_contracts.interaction import InteractionResponse, InteractionSpeech
from shared.chromie_contracts.plan import (
    CanonicalPlan,
    CanonicalPlanStep,
    ExecuteGoalPlanOutcome,
    GoalSatisfactionAssessment,
    RespondGoalPlanOutcome,
    canonical_plan_fingerprint,
)
from shared.chromie_contracts.situation import CognitiveOpportunity
from shared.chromie_contracts.tool_result import (
    ToolResultEvidence,
    canonical_value_sha256,
)
from tests.voice_assistant_test_support import bare_voice_assistant


def _work_result(plan):
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    data = plan.model_dump(mode="json")
    data["response_text"] = ""
    data["communication_needs"] = [SocialCommunicationNeed(
        need_id="answer:" + goal_id, owner="planner", kind="answer",
        reference_id=plan.plan_id, source_goal_ids=[goal_id],
        facts={"rationale": "Re-entry Work requests communication of retained evidence."},
    ).model_dump(mode="json") for goal_id in plan.goal_ids]
    for outcome in data["goal_outcomes"]:
        outcome["response_text"] = ""
    return CanonicalPlan.model_validate(data)


async def _social_result(request, plan):
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    return SocialCognitionResolution(
        request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
        disposition="communicate", model_call_count=1,
        reason_summary="Independent SC fixture communicates the retained evidence.",
        need_outcomes={need.need_id: "covered" for need in request.communication_needs},
        activities=[{"activity_id": "sc-answer", "text": plan.response_text,
            "function": "respond", "truth_stage": "context_grounded",
            "source_goal_ids": plan.goal_ids, "evidence_refs": request.evidence_refs,
            "addressed_need_ids": [need.need_id for need in request.communication_needs]}],
    )


@pytest.mark.parametrize("failure_kind", ["returned", "raised", "goal_scope", "invalid_model_dto"])
def test_reentry_retains_failure_without_delegation_or_commit(failure_kind):
    from orchestrator.runtime.cognitive_runtime import CognitiveStageFailure

    goal_id = "goal-weather"
    source_plan = CanonicalPlan(
        plan_id="weather-read", planner_tier="fast", disposition="unavailable",
        coverage="uncertain", confidence=0.0, goal_ids=[goal_id],
        unresolved=["source evidence is still pending"],
        metadata={"path_classification": "terminal"},
    )
    failure = source_plan.model_copy(update={
        "metadata": {"path_classification": "contract_failure",
                     "failure_class": "required_context_over_budget",
                     "failure_domain": "prompt_projection",
                     "retryable": False, "execution_allowed": False},
    })
    if failure_kind == "goal_scope":
        failure = source_plan.model_copy(update={"goal_ids": ["foreign-goal"]})
    client = SimpleNamespace(
        resolve_cognitive_activation=AsyncMock(side_effect=allow_activation),
        resolve_plan=AsyncMock(return_value=failure),
    )
    selected = client.resolve_plan
    if failure_kind == "raised":
        selected.side_effect = TimeoutError("transport deadline")
    if failure_kind == "invalid_model_dto":
        from agent.app.planner import PlannerResolver
        from agent.app.planner_model_contract import PlannerEvidenceReentryModelOutput
        from pydantic import ValidationError

        # Replay the recorded Pydantic failure through the real Fast resolver and
        # Host join. A transport-shaped mock Plan cannot test misclassification.
        with pytest.raises(ValidationError) as invalid:
            PlannerEvidenceReentryModelOutput.model_validate({
                "goal_decisions": [{
                    "goal_id": goal_id, "next_action": "respond",
                    "satisfaction_status": "substantial", "satisfaction_score": 1.0,
                    "evidence_refs": ["weather-result"],
                }],
                "new_work": [], "confidence": 1.0, "plan_relation": "exact",
                "user_confirmation_required": False,
            })
        model = SimpleNamespace(generate=AsyncMock(side_effect=invalid.value))
        catalog = SimpleNamespace(prompt_entries=AsyncMock(return_value=[]))
        resolver = PlannerResolver(model, catalog)

        async def resolve_invalid(_session, *, request, **_kwargs):
            return await resolver.resolve(request)

        selected.side_effect = resolve_invalid
    assistant = bare_voice_assistant()
    assistant.agent_client = client
    assistant.cognitive_runtime_policy = CognitiveRuntimePolicy(mode="apply")
    adapter = CanonicalPlanRuntimeAdapter(InteractionRuntimeCoordinator(lambda _args: {"scheduled": True}))
    adapter.build_planner_owned_response = AsyncMock()
    assistant.cognitive_runtime = GoalDrivenRuntimeCoordinator(
        agent_client=client, adapter=adapter, policy=assistant.cognitive_runtime_policy,
    )
    assistant.sessions = SimpleNamespace(record_cognitive_stage=Mock())
    assistant.session_log = Mock()
    assistant.build_context = lambda _sid: {"history": []}
    assistant.get_http_session = AsyncMock(return_value=object())
    source = InteractionResponse(interaction_id="weather", metadata={
        "user_meaning_interpretation": {"responsibilities": [{"local_ref": "r-weather",
            "outcome": "Check the weather.",  "confidence": 1.0}]},
        "goal_association": {"associations": [], "new_goals": [{"goal_id": goal_id,
            "source_responsibility_refs": ["r-weather"], "source_text": "Check the weather."}]},
    })
    expected_error = {
        "returned": CognitiveStageFailure, "raised": TimeoutError,
        "goal_scope": ValueError, "invalid_model_dto": CognitiveStageFailure,
    }[failure_kind]
    with pytest.raises(expected_error):
        asyncio.run(_planner_evidence_reentry(
            assistant, source_response=source, canonical_plan=source_plan,
            user_request="Check the weather.", language="en-US", goal_ids=[goal_id],
            evidence=[ToolResultEvidence(evidence_id="weather-result", tool_id="chromie.weather.lookup",
                                        status="completed", data={}, output_sha256=canonical_value_sha256({}))],
            session_id="session", phase="post_execution",
        ))
    # One Planner pass; a failure is retained and never delegated or repaired.
    assert client.resolve_plan.await_count == 1
    adapter.build_planner_owned_response.assert_not_awaited()
    stages = [call.kwargs for call in assistant.sessions.record_cognitive_stage.call_args_list]
    assert stages[-1]["status"] == "failed"
    assert stages[-1]["stage"] == "fast_planner_evidence_reentry"
    assert stages[-1]["errors"]
    assert stages[0]["metadata"]["planner_pass"] == "fast"
    assert "wording_owner" not in stages[0]["metadata"]


async def _planner_evidence_reentry(
    assistant: VoiceAssistant,
    *,
    source_response: InteractionResponse,
    canonical_plan: CanonicalPlan,
    user_request: str,
    language: str,
    goal_ids: list[str],
    evidence: list[ToolResultEvidence],
    session_id: str | None,
    phase: str,
):
    evidence_refs = [item.evidence_id for item in evidence]
    return await assistant._planner_state_reentry_response(
        source_response=source_response,
        canonical_plan=canonical_plan,
        user_request=user_request,
        language=language,
        goal_ids=goal_ids,
        evidence_goal_ids=goal_ids,
        evidence_refs=evidence_refs,
        session_id=session_id,
        phase=phase,
        context_updates={
            "trusted_terminal_evidence": [
                item.model_dump(mode="json") for item in evidence
            ],
            "result_evidence_refs": evidence_refs,
            "result_evidence_reentry": {
                "phase": phase,
                "source_goal_ids": goal_ids,
                "evidence_refs": evidence_refs,
                "planner_authority": "planner",
            },
        },
        fast_workflow_stage="fast_planner_evidence_reentry",
        response_source="fast_planner_evidence_reentry",
        repeat_check_evidence=evidence,
    )


class PlannerEvidenceReentryContractTests(unittest.TestCase):
    def test_incremental_truth_marks_one_completed_step_of_multi_step_goal_partial(self) -> None:
        goal_id = "goal-compound"
        plan = CanonicalPlan(
            plan_id="compound",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=1.0,
            goal_ids=[goal_id],
            steps=[
                CanonicalPlanStep(
                    step_id="first",
                    capability_id="chromie.test.first",
                    args={},
                    source_goal_ids=[goal_id],
                ),
                CanonicalPlanStep(
                    step_id="second",
                    capability_id="chromie.test.second",
                    args={},
                    source_goal_ids=[goal_id],
                ),
            ],
            goal_outcomes=[
                ExecuteGoalPlanOutcome(
                    goal_id=goal_id,
                    disposition="execute",
                    coverage="complete",
                    step_ids=["first", "second"],
                )
            ],
            goal_satisfaction=GoalSatisfactionAssessment(
                score=1.0,
                status="exact",
                satisfied_goal_ids=[goal_id],
            ),
        )
        truth = incremental_execution_outcome_truth(
            evidence=ExecutionEvidence(
                evidence_id="first-result",
                request_id="first-request",
                step_id="first",
                capability_id="chromie.test.first",
                source_goal_ids=[goal_id],
                status="completed",
                reported_status="completed",
            ),
            plan=plan,
        )

        self.assertEqual(truth["aggregate_status"], "partial")
        self.assertEqual(truth["goal_outcomes"][0]["status"], "partial")
        self.assertEqual(
            truth["goal_outcomes"][0]["unresolved_step_ids"], ["second"]
        )

    def test_terminal_evidence_is_digest_bound(self) -> None:
        data = {"location": "重庆", "rain_probability": 10}
        evidence = ToolResultEvidence(
            evidence_id="weather-result",
            tool_id="chromie.weather.lookup",
            status="completed",
            data=data,
            output_sha256=canonical_value_sha256(data),
        )
        self.assertEqual(evidence.evidence_id, "weather-result")

    def test_host_reentry_uses_fast_planner_and_preserves_goal_binding(self) -> None:
        goal_id = "goal-weather"
        satisfaction = GoalSatisfactionAssessment(
            score=1.0,
            status="exact",
            satisfied_goal_ids=[goal_id],
        )
        replanned = CanonicalPlan(
            plan_id="result-answer",
            planner_tier="fast",
            disposition="respond",
            coverage="complete",
            confidence=0.98,
            goal_ids=[goal_id],
            response_text="上午不会下雨。",
            goal_outcomes=[
                RespondGoalPlanOutcome(
                    goal_id=goal_id,
                    disposition="respond",
                    coverage="complete",
                    response_text="上午不会下雨。",
                    satisfaction=satisfaction,
                )
            ],
            goal_satisfaction=satisfaction,
        )
        original = CanonicalPlan(
            plan_id="weather-read",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=0.98,
            goal_ids=[goal_id],
            steps=[
                CanonicalPlanStep(
                    step_id="lookup",
                    capability_id="chromie.weather.lookup",
                    args={"location": "重庆"},
                    source_goal_ids=[goal_id],
                )
            ],
        )

        class Client:
            async def resolve_cognitive_activation(self, session, *, request, timeout_ms):
                return await allow_activation(session, request=request, timeout_ms=timeout_ms)
            async def resolve_social_cognition(self, session, *, request, **kwargs):
                return await _social_result(request, replanned)
            request = None

            async def resolve_plan(self, _session, *, request, timeout_ms):
                self.request = request
                return _work_result(replanned)

        class Adapter(CanonicalPlanRuntimeAdapter):
            context = None
            async def build_social_cognition_response(self, **_kwargs):
                self.context = _kwargs.get("context")
                return InteractionResponse(
                    interaction_id="answer",
                    status="ok",
                    speech=[InteractionSpeech(text="上午不会下雨。")],
                )

        assistant = bare_voice_assistant()
        assistant.agent_client = Client()
        assistant.cognitive_runtime_policy = SimpleNamespace(planner_timeout_ms=3000)
        assistant.cognitive_runtime = GoalDrivenRuntimeCoordinator(
            agent_client=assistant.agent_client,
            adapter=Adapter(InteractionRuntimeCoordinator(lambda _args: {"scheduled": True})),
            policy=CognitiveRuntimePolicy(mode="apply"),
        )
        assistant.session_log = lambda *_args, **_kwargs: None
        assistant.build_context = lambda _sid: {"history": []}

        async def get_session():
            return object()

        assistant.get_http_session = get_session
        data = {"location": "重庆", "rain_probability": 10}
        evidence = ToolResultEvidence(
            evidence_id="weather-result",
            tool_id="chromie.weather.lookup",
            status="completed",
            data=data,
            output_sha256=canonical_value_sha256(data),
        )
        source = InteractionResponse(
            interaction_id="weather",
            status="ok",
            metadata={
                "user_turn_envelope": {
                    "schema_version": 1,
                    "turn_id": "turn-weather-and-blink",
                    "session_id": "session",
                    "conversation_id": "conversation-weather",
                    "channel": "text",
                    "received_at": "2026-09-17T08:00:00+00:00",
                    "original_input": {
                        "text": "  今天上午会下雨吗？然后眨两次眼。  "
                    },
                    "normalized_input": {
                        "text": "今天上午会下雨吗？然后眨两次眼。",
                        "language": "zh-CN",
                    },
                    "quality": {
                        "source": "text",
                        "usable": True,
                        "asr_confidence": None,
                        "reason": "",
                    },
                    "reflex": {
                        "language": "zh-CN",
                    },
                    "attention": {
                        "disposition": "admit",
                        "source": "test.attention",
                        "confidence": 1.0,
                        "reason": "",
                    },
                    "context_refs": [],
                    "admission": "admit",
                },
                "user_meaning_interpretation": {
                    "responsibilities": [
                        {
                            "local_ref": "weather-result",
                            "outcome": "Determine whether rain is expected this morning.",
                            "bindings": {},

                            "confidence": 1.0,
                        },
                        {
                            "local_ref": "blink-result",
                            "outcome": "Blink twice.",
                            "bindings": {"count": 2},

                            "confidence": 1.0,
                        }
                    ]
                },
                "goal_association": {
                    "associations": [],
                    "new_goals": [
                        {
                            "goal_id": goal_id,
                            "source_responsibility_refs": ["weather-result"],
                            "source_text": "Check the weather and blink twice.",
                        },
                        {
                            "goal_id": "goal-excluded-blink",
                            "source_responsibility_refs": ["blink-result"],
                            "source_text": "Check the weather and blink twice.",
                        }
                    ],
                },
            },
        )

        response = asyncio.run(
            _planner_evidence_reentry(assistant,
                source_response=source,
                canonical_plan=original,
                user_request="今天上午会下雨吗？",
                language="zh-CN",
                goal_ids=[goal_id],
                evidence=[evidence],
                session_id="session",
                phase="post_execution",
            )
        )

        self.assertIsNotNone(response)
        assert response is not None
        self.assertEqual(response.speech[0].metadata["truth_stage"], "post_evidence")
        self.assertEqual(response.speech[0].metadata["evidence_refs"], ["weather-result"])
        request = assistant.agent_client.request
        self.assertEqual(request.planner_reentry_scope.goal_ids, (goal_id,))
        self.assertEqual(
            request.planner_reentry_scope.trigger,
            "post_execution",
        )
        self.assertEqual(
            request.planner_reentry_scope.source_plan_id,
            original.plan_id,
        )
        self.assertEqual(request.context["result_evidence_reentry"]["source_goal_ids"], [goal_id])
        self.assertEqual(request.context["trusted_terminal_evidence"][0]["evidence_id"], "weather-result")
        self.assertEqual(
            [
                item["local_ref"]
                for item in request.context["core_interpretation"]["responsibilities"]
            ],
            ["weather-result"],
        )
        self.assertEqual(
            [
                item["goal_id"]
                for item in request.context["goal_association_resolution"]["new_goals"]
            ],
            [goal_id],
        )
        self.assertNotIn(
            "source_text",
            request.context["goal_association_resolution"]["new_goals"][0],
        )
        self.assertEqual(
            request.text,
            "Determine whether rain is expected this morning.",
        )
        self.assertNotIn("user_turn_envelope", request.context)
        self.assertNotIn("user_turn_envelope", assistant.cognitive_runtime.adapter.context)
        source_provenance = request.context["source_turn_provenance"]
        exact_source = "  今天上午会下雨吗？然后眨两次眼。  "
        self.assertEqual(source_provenance["original_text"], exact_source)
        self.assertEqual(
            source_provenance["original_text_sha256"],
            hashlib.sha256(exact_source.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(
            source_provenance["authority"],
            "read_only_source_provenance",
        )

        assistant.playback_delivery.turn_speech_events = {
            "session": [
                {
                    "event_id": "speech-event-existing",
                    "session_id": "session",
                    "status": "playback_started",
                    "text": "上午不会下雨。",
                }
            ]
        }
        duplicate = asyncio.run(
            _planner_evidence_reentry(assistant,
                source_response=source,
                canonical_plan=original,
                user_request="今天上午会下雨吗？",
                language="zh-CN",
                goal_ids=[goal_id],
                evidence=[evidence],
                session_id="session",
                phase="post_execution",
            )
        )
        self.assertIsNotNone(duplicate)
        assert duplicate is not None
        self.assertEqual([speech.text for speech in duplicate.speech], ["上午不会下雨。"])


    def test_non_evidence_time_opportunity_can_reenter_without_false_post_evidence_truth(self) -> None:
        goal_id = "goal-reminder"
        satisfaction = GoalSatisfactionAssessment(
            score=1.0,
            status="exact",
            satisfied_goal_ids=[goal_id],
        )
        replanned = CanonicalPlan(
            plan_id="reminder-due-response",
            planner_tier="fast",
            disposition="respond",
            coverage="complete",
            confidence=0.98,
            goal_ids=[goal_id],
            response_text="It is time.",
            goal_outcomes=[
                RespondGoalPlanOutcome(
                    goal_id=goal_id,
                    disposition="respond",
                    coverage="complete",
                    response_text="It is time.",
                    satisfaction=satisfaction,
                )
            ],
            goal_satisfaction=satisfaction,
        )

        class Client:
            async def resolve_cognitive_activation(self, session, *, request, timeout_ms):
                return await allow_activation(session, request=request, timeout_ms=timeout_ms)
            async def resolve_social_cognition(self, session, *, request, **kwargs):
                return await _social_result(request, replanned)
            request = None

            async def resolve_plan(self, _session, *, request, timeout_ms):
                self.request = request
                return _work_result(replanned)

        class Adapter(CanonicalPlanRuntimeAdapter):
            async def build_social_cognition_response(self, **_kwargs):
                return InteractionResponse(
                    interaction_id="reminder-due",
                    status="ok",
                    speech=[InteractionSpeech(text="It is time.")],
                )

        assistant = bare_voice_assistant()
        assistant.agent_client = Client()
        assistant.cognitive_runtime_policy = SimpleNamespace(
            planner_timeout_ms=3000,
        )
        assistant.cognitive_runtime = GoalDrivenRuntimeCoordinator(
            agent_client=assistant.agent_client,
            adapter=Adapter(InteractionRuntimeCoordinator(lambda _args: {"scheduled": True})),
            policy=CognitiveRuntimePolicy(mode="apply"),
        )
        assistant.session_log = lambda *_args, **_kwargs: None
        assistant.build_context = lambda _sid: {"history": []}
        assistant._cognitive_core_authority_context = (
            lambda context, **_kwargs: context
        )

        async def get_session():
            return object()

        assistant.get_http_session = get_session
        opportunity = CognitiveOpportunity.create(
            trigger="time_condition",
            goal_ids=[goal_id],
            reason_codes=["planner_time_condition"],
            recommended_cognition="fast",
        )
        responsibility = CognitiveResponsibilityProposal(
            local_ref="resp-reminder",
            outcome="Remind the user at the requested time.",

            confidence=1.0,
        )

        response = asyncio.run(
            assistant._planner_state_reentry_response(
                source_response=None,
                canonical_plan=None,
                user_request="Remind me later.",
                language="en-US",
                goal_ids=[goal_id],
                evidence_goal_ids=[],
                evidence_refs=[],
                session_id=None,
                phase="time_condition_reentry",
                context_updates={
                    "cognitive_opportunity": opportunity.prompt_projection(),
                    "time_condition": {"condition_id": "condition-reminder"},
                },
                fast_workflow_stage="fast_planner_time_condition_reentry",
                response_source="fast_planner_time_condition_reentry",
                responsibilities_override=[responsibility],
            )
        )

        self.assertIsNotNone(response)
        assert response is not None
        self.assertEqual(
            response.metadata["planner_state_reentry_ref"],
            opportunity.opportunity_id,
        )
        self.assertEqual(response.metadata["evidence_refs"], [])
        self.assertNotIn("truth_stage", response.speech[0].metadata)
        self.assertNotIn("evidence_refs", response.speech[0].metadata)
        self.assertEqual(
            assistant.agent_client.request.context["cognitive_opportunity"]["trigger"],
            "time_condition",
        )

    def test_slow_situation_opportunity_reaches_the_one_planner_once(self) -> None:
        goal_id = "goal-recover"
        satisfaction = GoalSatisfactionAssessment(
            score=1.0,
            status="exact",
            satisfied_goal_ids=[goal_id],
        )
        replanned = CanonicalPlan(
            plan_id="recover-response",
            planner_tier="fast",
            disposition="respond",
            coverage="complete",
            confidence=0.98,
            goal_ids=[goal_id],
            response_text="I need to revise the approach.",
            goal_outcomes=[
                RespondGoalPlanOutcome(
                    goal_id=goal_id,
                    disposition="respond",
                    coverage="complete",
                    response_text="I need to revise the approach.",
                    satisfaction=satisfaction,
                )
            ],
            goal_satisfaction=satisfaction,
        )

        class Client:
            async def resolve_cognitive_activation(self, session, *, request, timeout_ms):
                return await allow_activation(session, request=request, timeout_ms=timeout_ms)
            async def resolve_social_cognition(self, session, *, request, **kwargs):
                return await _social_result(request, replanned)
            fast_calls = 0

            async def resolve_plan(self, _session, *, request, timeout_ms):
                self.fast_calls += 1
                self.request = request
                return _work_result(replanned)

        class Adapter(CanonicalPlanRuntimeAdapter):
            async def build_social_cognition_response(self, **_kwargs):
                return InteractionResponse(
                    interaction_id="recover",
                    status="ok",
                    speech=[InteractionSpeech(text="I need to revise the approach.")],
                )

        assistant = bare_voice_assistant()
        assistant.agent_client = Client()
        assistant.cognitive_runtime_policy = SimpleNamespace(
            planner_timeout_ms=3000,
        )
        assistant.cognitive_runtime = GoalDrivenRuntimeCoordinator(
            agent_client=assistant.agent_client,
            adapter=Adapter(InteractionRuntimeCoordinator(lambda _args: {"scheduled": True})),
            policy=CognitiveRuntimePolicy(mode="apply"),
        )
        assistant.session_log = lambda *_args, **_kwargs: None
        assistant.build_context = lambda _sid: {"history": []}
        assistant._cognitive_core_authority_context = (
            lambda context, **_kwargs: context
        )

        async def get_session():
            return object()

        assistant.get_http_session = get_session
        opportunity = CognitiveOpportunity.create(
            trigger="situation_revision",
            goal_ids=[goal_id],
            reason_codes=["trusted_situation_revision"],
            recommended_cognition="slow",
        )
        responsibility = CognitiveResponsibilityProposal(
            local_ref="resp-recover",
            outcome="Continue the responsibility safely after the blockage.",

            confidence=1.0,
        )

        response = asyncio.run(
            assistant._planner_state_reentry_response(
                source_response=None,
                canonical_plan=None,
                user_request="Keep going when you can.",
                language="en-US",
                goal_ids=[goal_id],
                evidence_goal_ids=[],
                evidence_refs=[],
                session_id=None,
                phase="situation_revision_reentry",
                context_updates={
                    "cognitive_opportunity": opportunity.prompt_projection(),
                },
                fast_workflow_stage="fast_planner_situation_revision_reentry",
                response_source="planner_situation_revision_reentry",
                responsibilities_override=[responsibility],
            )
        )

        self.assertIsNotNone(response)
        self.assertEqual(assistant.agent_client.fast_calls, 1)
        self.assertEqual(
            assistant.agent_client.request.context["cognitive_opportunity"][
                "recommended_cognition"
            ],
            "slow",
        )

    def test_aggregate_reentry_exposes_failed_terminal_truth_without_host_wording(self) -> None:
        goal_id = "goal-motion"
        original = CanonicalPlan(
            plan_id="motion-plan",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=0.98,
            goal_ids=[goal_id],
            steps=[
                CanonicalPlanStep(
                    step_id="move",
                    capability_id="soridormi.motion.walk",
                    args={"duration_s": 1},
                    source_goal_ids=[goal_id],
                )
            ],
        )
        bundle = ExecutionOutcomeBundle(
            outcome_id="outcome-motion-failed",
            turn_id="turn-motion",
            interaction_id="interaction-motion",
            canonical_plan_id=original.plan_id,
            canonical_plan_fingerprint=canonical_plan_fingerprint(original),
            canonical_goal_ids=[goal_id],
            aggregate_status="failed",
            evidence=[
                ExecutionEvidence(
                    evidence_id="motion-failed",
                    request_id="request-motion",
                    step_id="move",
                    capability_id="soridormi.motion.walk",
                    source_goal_ids=[goal_id],
                    status="failed",
                    reported_status="failed",
                    reason_code="provider_failed",
                )
            ],
            goal_outcomes=[
                GoalExecutionOutcome(
                    goal_id=goal_id,
                    status="failed",
                    step_ids=["move"],
                    evidence_ids=["motion-failed"],
                    unresolved_step_ids=["move"],
                    reason_codes=["provider_failed"],
                )
            ],
        )
        source = InteractionResponse(
            interaction_id="interaction-motion",
            status="ok",
            metadata={
                "language": "zh-CN",
                "user_turn_envelope": {
                    "normalized_input": {
                        "text": "往前走一下",
                        "language": "zh-CN",
                    }
                },
            },
        )
        captured: dict[str, object] = {}

        assistant = bare_voice_assistant()
        assistant.session_log = lambda *_args, **_kwargs: None

        async def capture(**kwargs):
            captured.update(kwargs)
            return InteractionResponse(interaction_id="planner-result", status="ok")

        assistant._planner_state_reentry_response = capture
        response = asyncio.run(
            assistant._plan_evidence_bound_capability_result_response(
                source_response=source,
                bundle=bundle,
                plan=original,
                session_id="session",
            )
        )

        self.assertIsNotNone(response)
        evidence = captured["repeat_check_evidence"]
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0].status, "failed")
        self.assertEqual(evidence[0].data, {})
        truth = captured["context_updates"]["trusted_execution_outcome"]
        self.assertEqual(truth["aggregate_status"], "failed")
        self.assertEqual(truth["goal_outcomes"][0]["status"], "failed")
        self.assertNotIn("speech", truth)

    def test_a_failed_reentry_tells_the_person_instead_of_ending_silently(self) -> None:
        """Live 2026-10-12: three re-entries were rejected after the Work finished or
        failed, and the person heard only "Got it."."""
        from orchestrator.runtime.cognitive_runtime import CognitiveStageFailure

        goal_id = "goal-motion"
        plan = CanonicalPlan(
            plan_id="motion-plan", planner_tier="fast", disposition="execute", coverage="complete",
            confidence=0.98, goal_ids=[goal_id],
            steps=[CanonicalPlanStep(step_id="move", capability_id="soridormi.motion.walk",
                                     args={"duration_s": 1}, source_goal_ids=[goal_id])],
        )
        bundle = ExecutionOutcomeBundle(
            outcome_id="outcome-motion", turn_id="turn-motion", interaction_id="interaction-motion",
            canonical_plan_id=plan.plan_id, canonical_plan_fingerprint=canonical_plan_fingerprint(plan),
            canonical_goal_ids=[goal_id], aggregate_status="failed",
            evidence=[ExecutionEvidence(
                evidence_id="motion-failed", request_id="request-motion", step_id="move",
                capability_id="soridormi.motion.walk", source_goal_ids=[goal_id], status="failed",
                reported_status="failed", reason_code="provider_failed")],
            goal_outcomes=[GoalExecutionOutcome(
                goal_id=goal_id, status="failed", step_ids=["move"], evidence_ids=["motion-failed"],
                unresolved_step_ids=["move"], reason_codes=["provider_failed"])],
        )
        source = InteractionResponse(interaction_id="interaction-motion", status="ok", metadata={
            "language": "zh-CN",
            "user_turn_envelope": {"normalized_input": {"text": "往前走一下", "language": "zh-CN"}},
        })
        assistant = bare_voice_assistant()
        assistant.session_log = lambda *_args, **_kwargs: None

        def respond_with(error, outcome=bundle):
            async def reenter(**_kwargs):
                raise error
            assistant._planner_state_reentry_response = reenter
            return asyncio.run(assistant._plan_evidence_bound_capability_result_response(
                source_response=source, bundle=outcome, plan=plan, session_id="session"))

        rejected = CognitiveStageFailure("fast_planner_evidence_reentry", {
            "failure_class": "structured_output_validation", "error": "lacks verified completed Work"})
        response = respond_with(rejected)
        self.assertEqual([item.text for item in response.speech], ["我在报告执行结果时遇到了问题。"])
        self.assertEqual(response.metadata["effect_execution"], "failed")
        self.assertEqual(response.metadata["semantic_failure_stage"], "fast_planner_evidence_reentry")
        # Any error after Work is told, not only cognition failures (owner, 2026-10-15;
        # live: a Host contract error after a completed weather read was silent).
        contract = respond_with(ValueError("SC projection changed exact words, scope or delivery order"))
        self.assertEqual([item.text for item in contract.speech], ["我在报告执行结果时遇到了问题。"])
        self.assertEqual(contract.metadata["semantic_failure_stage"], "fast_planner_evidence_reentry")
        self.assertEqual(contract.metadata["semantic_failure_class"], "ValueError")

        completed = bundle.model_dump()
        completed["aggregate_status"] = "completed"
        completed["evidence"][0].update(status="completed", reported_status="completed", reason_code="completed")
        completed["goal_outcomes"][0].update(status="completed", completed_step_ids=["move"], unresolved_step_ids=[], reason_codes=["completed"])
        after_success = respond_with(ValueError("truncated result notification"), ExecutionOutcomeBundle.model_validate(completed))
        self.assertEqual(after_success.metadata["effect_execution"], "completed")
        self.assertEqual(after_success.speech[0].text, contract.speech[0].text)

    def test_aggregate_reentry_excludes_already_consumed_sibling_evidence_and_goal(self) -> None:
        first_goal = "goal-walk"
        second_goal = "goal-blink"
        original = CanonicalPlan(
            plan_id="compound-plan",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=0.98,
            goal_ids=[first_goal, second_goal],
            steps=[
                CanonicalPlanStep(
                    step_id="walk",
                    capability_id="soridormi.walk_forward",
                    args={"duration_s": 1},
                    source_goal_ids=[first_goal],
                ),
                CanonicalPlanStep(
                    step_id="blink",
                    capability_id="soridormi.blink_eyes",
                    args={"count": 2},
                    source_goal_ids=[second_goal],
                ),
            ],
            goal_outcomes=[
                ExecuteGoalPlanOutcome(
                    goal_id=first_goal,
                    disposition="execute",
                    coverage="complete",
                    step_ids=["walk"],
                ),
                ExecuteGoalPlanOutcome(
                    goal_id=second_goal,
                    disposition="execute",
                    coverage="complete",
                    step_ids=["blink"],
                ),
            ],
            goal_satisfaction=GoalSatisfactionAssessment(
                score=1.0,
                status="exact",
                satisfied_goal_ids=[first_goal, second_goal],
            ),
        )
        evidence_rows = [
            ExecutionEvidence(
                evidence_id="walk-failed",
                request_id="request-walk",
                step_id="walk",
                capability_id="soridormi.walk_forward",
                source_goal_ids=[first_goal],
                status="failed",
                reported_status="failed",
                reason_code="provider_failed",
            ),
            ExecutionEvidence(
                evidence_id="blink-failed",
                request_id="request-blink",
                step_id="blink",
                capability_id="soridormi.blink_eyes",
                source_goal_ids=[second_goal],
                status="failed",
                reported_status="failed",
                reason_code="provider_failed",
            ),
        ]
        bundle = ExecutionOutcomeBundle(
            outcome_id="outcome-compound",
            turn_id="turn-compound",
            interaction_id="interaction-compound",
            canonical_plan_id=original.plan_id,
            canonical_plan_fingerprint=canonical_plan_fingerprint(original),
            canonical_goal_ids=[first_goal, second_goal],
            aggregate_status="failed",
            evidence=evidence_rows,
            goal_outcomes=[
                GoalExecutionOutcome(
                    goal_id=first_goal,
                    status="failed",
                    step_ids=["walk"],
                    evidence_ids=["walk-failed"],
                    unresolved_step_ids=["walk"],
                    reason_codes=["provider_failed"],
                ),
                GoalExecutionOutcome(
                    goal_id=second_goal,
                    status="failed",
                    step_ids=["blink"],
                    evidence_ids=["blink-failed"],
                    unresolved_step_ids=["blink"],
                    reason_codes=["provider_failed"],
                ),
            ],
        )
        source = InteractionResponse(
            interaction_id="interaction-compound",
            status="ok",
            metadata={
                "language": "en-US",
                "incremental_planner_reentry_evidence_ids": ["walk-failed"],
                "user_turn_envelope": {
                    "normalized_input": {
                        "text": "Walk, then blink twice.",
                        "language": "en-US",
                    }
                },
            },
        )
        captured: dict[str, object] = {}
        assistant = bare_voice_assistant()
        assistant.session_log = lambda *_args, **_kwargs: None

        async def capture(**kwargs):
            captured.update(kwargs)
            return InteractionResponse(interaction_id="planner-result", status="ok")

        assistant._planner_state_reentry_response = capture
        response = asyncio.run(
            assistant._plan_evidence_bound_capability_result_response(
                source_response=source,
                bundle=bundle,
                plan=original,
                session_id="session",
            )
        )

        self.assertIsNotNone(response)
        self.assertEqual(captured["goal_ids"], [second_goal])
        self.assertEqual(captured["evidence_refs"], ["blink-failed"])
        context = captured["context_updates"]
        self.assertEqual(
            [item["evidence_id"] for item in context["trusted_execution_outcome"]["evidence"]],
            ["blink-failed"],
        )
        self.assertEqual(
            [item["goal_id"] for item in context["trusted_execution_outcome"]["goal_outcomes"]],
            [second_goal],
        )
        self.assertEqual(
            [item["evidence_id"] for item in context["execution_outcome_bundle"]["evidence"]],
            ["blink-failed"],
        )

    def test_host_reentry_fails_closed_without_originating_responsibility(self) -> None:
        goal_id = "goal-weather"
        original = CanonicalPlan(
            plan_id="weather-read",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=0.98,
            goal_ids=[goal_id],
            steps=[
                CanonicalPlanStep(
                    step_id="lookup",
                    capability_id="chromie.weather.lookup",
                    args={"location": "重庆"},
                    source_goal_ids=[goal_id],
                )
            ],
        )

        class Client:
            async def resolve_cognitive_activation(self, session, *, request, timeout_ms):
                return await allow_activation(session, request=request, timeout_ms=timeout_ms)
            async def resolve_social_cognition(self, session, *, request, **kwargs):
                return await _social_result(request, original)
            called = False

            async def resolve_plan(self, _session, *, request, timeout_ms):
                self.called = True
                raise AssertionError("Planner must not run without Responsibility provenance")

        assistant = bare_voice_assistant()
        assistant.agent_client = Client()
        assistant.session_log = lambda *_args, **_kwargs: None

        def unexpected_context(_sid):
            raise AssertionError("Host must reject before rebuilding Planner context")

        assistant.build_context = unexpected_context
        data = {"location": "重庆", "rain_probability": 10}
        evidence = ToolResultEvidence(
            evidence_id="weather-result",
            tool_id="chromie.weather.lookup",
            status="completed",
            data=data,
            output_sha256=canonical_value_sha256(data),
        )
        source = InteractionResponse(
            interaction_id="weather",
            status="ok",
            metadata={
                "goal_association": {
                    "associations": [],
                    "new_goals": [
                        {
                            "goal_id": goal_id,
                            "source_responsibility_refs": ["weather-result"],
                        }
                    ],
                }
            },
        )

        response = asyncio.run(
            _planner_evidence_reentry(assistant,
                source_response=source,
                canonical_plan=original,
                user_request="今天上午会下雨吗？",
                language="zh-CN",
                goal_ids=[goal_id],
                evidence=[evidence],
                session_id="session",
                phase="post_execution",
            )
        )

        self.assertIsNone(response)
        self.assertFalse(assistant.agent_client.called)


if __name__ == "__main__":
    unittest.main()


class SocialSpeechAuthorityTests(unittest.IsolatedAsyncioTestCase):
    async def test_host_preserves_sc_delta_after_successful_body_and_sibling_speech(self):
        from orchestrator.runtime.interaction_ledger import InteractionLedger
        for wording in ("I blinked twice.", "Correction: that earlier answer was incomplete.", "A joke."):
            with self.subTest(wording=wording):
                goal_id = "goal-body"
                original = CanonicalPlan(plan_id="mixed", planner_tier="fast", disposition="mixed", coverage="complete",
                    confidence=1.0, goal_ids=[goal_id, "goal-chat"],
                    steps=[CanonicalPlanStep(step_id="blink", capability_id="soridormi.blink_eyes", args={"count": 2}, source_goal_ids=[goal_id])],
                    goal_outcomes=[ExecuteGoalPlanOutcome(goal_id=goal_id, disposition="execute", coverage="complete", step_ids=["blink"]),
                        RespondGoalPlanOutcome(goal_id="goal-chat", disposition="respond", coverage="complete", response_text="A joke.")])
                replanned = CanonicalPlan(plan_id="body-result", planner_tier="fast", disposition="respond", coverage="complete",
                    confidence=1.0, goal_ids=[goal_id], response_text=wording,
                    goal_outcomes=[RespondGoalPlanOutcome(goal_id=goal_id, disposition="respond", coverage="complete", response_text=wording)])
                class Client:
                    async def resolve_cognitive_activation(self, session, *, request, timeout_ms):
                        return await allow_activation(session, request=request, timeout_ms=timeout_ms)
                    async def resolve_social_cognition(self, session, *, request, **kwargs):
                        return await _social_result(request, replanned)
                    request = None
                    async def resolve_plan(self, _session, *, request, timeout_ms):
                        self.request = request
                        return _work_result(replanned)
                class Adapter(CanonicalPlanRuntimeAdapter):
                    async def build_social_cognition_response(self, **kwargs):
                        return InteractionResponse(interaction_id="body-result", speech=[InteractionSpeech(text=wording,
                            metadata={"communicative_activity_ids": ["activity-new"], "turn_id": "turn"})])
                assistant = bare_voice_assistant()
                assistant.agent_client = Client()
                assistant.cognitive_runtime_policy = SimpleNamespace(planner_timeout_ms=3000)
                ledger = InteractionLedger()
                assistant.cognitive_runtime = GoalDrivenRuntimeCoordinator(agent_client=assistant.agent_client,
                    adapter=Adapter(InteractionRuntimeCoordinator(lambda _args: {"scheduled": True})),
                    policy=CognitiveRuntimePolicy(mode="apply"), interaction_ledger=ledger)
                assistant.session_log = lambda *args, **kwargs: None
                assistant.build_context = lambda _sid: {"history": []}
                async def session():
                    return object()
                assistant.get_http_session = session
                delivered = dict(event_id="speech-sibling", session_id="sid", turn_id="turn", source_goal_ids=["goal-chat"],
                    text="A joke.", status="playback_completed", communicative_activity_ids=["activity-old"])
                assistant.playback_delivery.turn_speech_events["sid"] = [delivered]
                ledger.record_playback_event(delivered)
                source = InteractionResponse(interaction_id="mixed", metadata={"turn_id": "turn",
                    "user_meaning_interpretation": {"responsibilities": [{"local_ref": "r1", "outcome": "Blink twice.",
                        "bindings": {"count": 2},  "confidence": 1.0}]},
                    "goal_association": {"associations": [], "new_goals": [
                        {"goal_id": goal_id, "source_responsibility_refs": ["r1"], "metadata": {"output_mode": "body_action"}},
                        {"goal_id": "goal-chat", "source_responsibility_refs": ["r2"], "metadata": {"output_mode": "speech"}}]}})
                evidence = ToolResultEvidence(evidence_id="blink-result", tool_id="soridormi.blink_eyes", status="completed",
                    data={}, output_sha256=canonical_value_sha256({}))
                response = await _planner_evidence_reentry(assistant, source_response=source, canonical_plan=original,
                    user_request="Blink twice and tell a joke.", language="en-US", goal_ids=[goal_id], evidence=[evidence],
                    session_id="sid", phase="post_execution")
                self.assertIsNotNone(response)
                self.assertEqual([s.text for s in response.speech], [wording])
                context = assistant.agent_client.request.context["interaction_context"]
                self.assertEqual(context["goal_ids"], [goal_id])
                self.assertEqual(context["already_spoken"][0]["text"], "A joke.")
                self.assertEqual(list(assistant.agent_client.request.planner_reentry_scope.goal_ids), [goal_id])


@pytest.mark.asyncio
async def test_agent_session_releases_idle_connections_before_the_agent_closes_them() -> None:
    """Live 2026-10-12: a Value Judgment request reused a pooled socket the Agent's
    uvicorn had closed after its 5 s keep-alive (ServerDisconnectedError), and the
    harmless request was declined as unjudgeable."""
    from uvicorn.config import Config

    assistant = bare_voice_assistant()
    assistant.http_session = None
    session = await assistant.get_http_session()
    try:
        assert session.connector._keepalive_timeout < Config("app.main:app").timeout_keep_alive
    finally:
        await session.close()


@pytest.mark.parametrize("outcome", [
    "帮我记一下，要买鸡蛋和面包。", "告诉我现在的时间。", "请眨眼两次。"])
@pytest.mark.parametrize("prohibited", [False, True])
@pytest.mark.parametrize("status", ["completed", "failed"])
def test_all_requested_terminal_work_evidence_reaches_social_cognition(outcome, prohibited, status):
    """SC decides whether successful Work needs words; unhandled Evidence is never
    suppressed using a UMI output category. Failed Work still requires notification.
    """
    from orchestrator.runtime.planner_reentry_host import requested_result_evidence_social_response

    resolve = AsyncMock(return_value=(None, "told"))
    host = SimpleNamespace(
        cognitive_runtime=SimpleNamespace(resolve_social_interaction=resolve, interaction_ledger=None),
        playback_delivery=SimpleNamespace(playback_generation=0), get_http_session=AsyncMock(return_value=object()),
        session_log=Mock(), _outcome_response_is_stale=lambda **_kwargs: False)
    source = InteractionResponse(interaction_id="keep", metadata={
        "user_turn_envelope": {
            "turn_id": "source-turn", "normalized_input": {"text": outcome},
            "admission": "reflex_and_admit" if prohibited else "admit",
            "reflex": {"action": "interrupt", "should_speak": False},
        },
        "user_meaning_interpretation": {"responsibilities": [{"local_ref": "r1",
            "outcome": outcome, "confidence": 1.0}]},
        "goal_association": {"associations": [], "new_goals": [{"goal_id": "goal-keep",
            "source_responsibility_refs": ["r1"], "source_text": "帮我记一下，要买鸡蛋和面包。"}]},
    })
    plan = CanonicalPlan(plan_id="keep", planner_tier="fast", disposition="execute", coverage="complete",
                         confidence=1.0, goal_ids=["goal-keep"], steps=[CanonicalPlanStep(
                             step_id="mem", capability_id="chromie.memory.keep", args={}, source_goal_ids=["goal-keep"])])
    data = {"kept": status == "completed", "key": "shopping_list", "text": "要买鸡蛋和面包。", "kept_for": "for_now"}
    response = asyncio.run(requested_result_evidence_social_response(
        host, source_response=source, plan=plan, session_id="s", language="zh-CN",
        user_request="帮我记一下，要买鸡蛋和面包。", goal_ids=["goal-keep"], extra_context={},
        evidence=[ToolResultEvidence(evidence_id="kept", tool_id="chromie.memory.keep", status=status,
                                     data=data, output_sha256=canonical_value_sha256(data))]))
    assert response == "told"
    [need] = resolve.await_args.kwargs["request"].communication_needs
    assert need.kind == "result" and need.facts["result_kind"] == "requested_work"
    request = resolve.await_args.kwargs["request"]
    assert request.context["user_turn_envelope"] == source.metadata["user_turn_envelope"]
    assert need.facts["status"] == status
