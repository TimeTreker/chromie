from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace

import pytest

from orchestrator.orchestrator import VoiceAssistant
from orchestrator.runtime.cognitive_gateway import CognitiveGateway
from orchestrator.runtime.cognitive_runtime import CognitiveRuntimeResolution
from shared.chromie_contracts.goal import GoalAssociationResolution
from shared.chromie_contracts.core_interpretation import CoreInterpretationResult
from shared.chromie_contracts.user_turn import AttentionReviewResult
from shared.chromie_contracts.interaction import InteractionResponse
from tests.voice_assistant_test_support import bare_voice_assistant


def _core_and_envelope(text: str, *, sid: str, language: str = "en-US"):
    gateway = CognitiveGateway()
    capture = gateway.capture(
        text,
        session_id=sid,
        conversation_id=f"conversation-{sid}",
        channel="text",
        language=language,
    )
    snapshot = gateway.assemble_context(capture, {})
    envelope = gateway.admit_attention(
        capture,
        snapshot,
        AttentionReviewResult(
            turn_id=capture.turn_id,
            session_id=capture.session_id,
            context_digest=snapshot.digest,
            disposition="admit",
            speech_act="request",
            confidence=1.0,
            source="test",
            reason="orchestrator runtime test input",
        ),
    )
    core = CoreInterpretationResult(
        turn_id=envelope.turn_id,
        session_id=envelope.session_id,
        confidence=0.95,
        language=language,
        responsibilities=[
            {
                "local_ref": "r1",
                "outcome": text,
                "bindings": {},
                "confidence": 0.95,
            }
        ],
    )
    return core, envelope


class _State:
    def __init__(self):
        self.user_turns = []
        self.agent_results = []

    def record_user_turn(self, *args, **kwargs):
        self.user_turns.append((args, kwargs))

    def record_interaction_response(self, *args, **kwargs):
        self.agent_results.append((args, kwargs))

    def active_task_snapshots(self):
        return []


class _InteractionRuntime:
    def __init__(self):
        from orchestrator.runtime.capability_runtime import CapabilityRuntime, CapabilityDefinitionRegistry
        self.runtime = CapabilityRuntime(CapabilityDefinitionRegistry())
        self.prepared = []

    def prepare_response(self, response, *, session_id):
        self.prepared.append((response, session_id))
        return response


class OrchestratorCognitiveRuntimeTests(unittest.TestCase):
    def test_execution_policy_is_not_observed_robot_availability(self):
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                assistant = bare_voice_assistant()
                assistant.action_dry_run = dry_run
                assistant.is_playing_audio = False
                assistant.playback_delivery.playback_generation = 0
                assistant.conversation_state = SimpleNamespace(
                    snapshot=lambda *, current_text=None: {"history": [{"role": "user", "text": "hello"}]},
                    active_goal_snapshots=lambda *, limit=None: [],
                )
                assistant.mind = SimpleNamespace(context=lambda: {})
                assistant._interaction_engagement_context = lambda *a, **k: {}

                context = assistant.build_context("availability-probe")
                self.assertNotIn("robot_state", context)
                self.assertEqual(context["history"], [{"role": "user", "text": "hello"}])
                self.assertEqual(assistant.action_dry_run, dry_run)

    @staticmethod
    def _assistant(resolution: CognitiveRuntimeResolution):
        assistant = bare_voice_assistant()
        assistant.cognitive_runtime_mode = "apply"
        assistant.enable_agent = True
        assistant.enable_interaction_response = True
        assistant.conversation_state = _State()
        assistant.interaction_runtime = _InteractionRuntime()
        assistant.cognitive_evidence = type("Evidence", (), {"record": lambda *args, **kwargs: None})()
        assistant.session_log = lambda *args, **kwargs: None
        assistant._experience_context = lambda **kwargs: {"source": "test"}
        assistant._apply_cognitive_goal_state = lambda *args, **kwargs: []
        assistant._record_cognitive_runtime_evidence = lambda *args, **kwargs: None
        assistant._launch_interaction_calls = []
        assistant._launch_interaction = lambda *args, **kwargs: assistant._launch_interaction_calls.append((args, kwargs))
        assistant._auxiliary_schedule_calls = []

        class _CognitiveRuntime:
            def schedule_social_expression(self, *args, **kwargs):
                if not assistant._launch_interaction_calls:
                    raise AssertionError(
                        "auxiliary Activity was scheduled before primary launch"
                    )
                assistant._auxiliary_schedule_calls.append((args, kwargs))

        assistant.cognitive_runtime = _CognitiveRuntime()

        async def run_pipeline(*args, **kwargs):
            return resolution

        async def confirm(*args, **kwargs):
            return False

        assistant._run_cognitive_runtime_pipeline = run_pipeline
        assistant._stage_interaction_confirmation = confirm
        return assistant

    def test_stale_host_publication_preserves_current_and_unrelated_plans(self):
        async def run():
            # SC may await after reservation while another same-Goal Plan wins.
            runtime = _InteractionRuntime().runtime
            responses = {}
            for sid, goals in (("old", ["shared"]),
                               ("new", ["shared"]), ("other", ["independent"])):
                snapshot = await runtime.planning_state_snapshot(goals, sid)
                guard = await runtime.reserve_planning_submission(
                    snapshot, covered_goal_ids=snapshot["goal_ids"], plan_id=sid, fingerprint=sid, prepared_activity_ids=[],
                )
                responses[sid] = InteractionResponse(
                    interaction_id=sid, speech=[{"text": sid}], metadata={
                        "canonical_plan_id": sid, "canonical_plan_fingerprint": sid,
                        "planning_commit": guard,
                    },
                )
            for sid in ("old", "new", "other"):
                resolution = CognitiveRuntimeResolution(
                    mode="apply", status="applied", interaction_response=responses[sid],
                )
                assistant = self._assistant(resolution)
                assistant.interaction_runtime.runtime = runtime
                assistant.sessions = SimpleNamespace(state={sid: {"llm_done": False}})
                done = []
                assistant.maybe_session_done = done.append
                confirmations = []

                async def confirm(*args, **kwargs):
                    confirmations.append(sid)
                    return sid == "old"

                assistant._stage_interaction_confirmation = confirm
                core, envelope = _core_and_envelope(sid, sid=sid)
                self.assertTrue(await assistant._try_apply_cognitive_runtime(
                    object(), user_text=sid, session_id=sid, context={},
                    core_interpretation=core, core_interpretation_latency_ms=1,
                    turn_envelope=envelope,
                ))
                if sid == "old":
                    self.assertEqual(assistant._launch_interaction_calls, [])
                    self.assertEqual(assistant.conversation_state.agent_results, [])
                    self.assertTrue(assistant.sessions.state[sid]["llm_done"])
                    self.assertEqual(done, [sid])
                    self.assertEqual(confirmations, [])
                    self.assertEqual(assistant.sessions.state[sid]["planning_submission_status"], "stale")
                else:
                    self.assertEqual(len(assistant._launch_interaction_calls), 1)
                    self.assertEqual(len(assistant.conversation_state.agent_results), 1)
                    self.assertEqual(done, [])
                    self.assertEqual(confirmations, [sid])
            # Dropping the obsolete proposal grants no cancellation,
            # completion, or version changes to the separate independent Goal.
            current = await runtime.planning_state_snapshot(["independent"], "probe")
            self.assertEqual(current["commit_versions"]["goal:independent"], 1)

        asyncio.run(run())

    def test_plan_expiring_during_confirmation_lookup_never_opens_old_token(self):
        async def run():
            runtime = _InteractionRuntime().runtime
            snapshot = await runtime.planning_state_snapshot(["shared"], "old")
            guard = await runtime.reserve_planning_submission(snapshot, covered_goal_ids=["shared"],
                plan_id="old", fingerprint="old", prepared_activity_ids=[])
            response = InteractionResponse(metadata={"planning_commit": guard,
                "canonical_plan_id": "old", "canonical_plan_fingerprint": "old"})
            assistant = self._assistant(CognitiveRuntimeResolution(
                mode="apply", status="applied", interaction_response=response))
            assistant.interaction_runtime.runtime = runtime
            assistant.sessions = SimpleNamespace(state={"old": {"llm_done": False}})
            done = []
            tokens = []
            assistant.maybe_session_done = done.append
            assistant.confirmation_dialogue = SimpleNamespace(begin=lambda *a, **k: tokens.append(True))
            del assistant._stage_interaction_confirmation

            async def confirmation_ids(_response):
                newer = await runtime.planning_state_snapshot(["shared"], "new")
                await runtime.reserve_planning_submission(newer, covered_goal_ids=["shared"],
                    plan_id="new", fingerprint="new", prepared_activity_ids=[])
                return {"old-request"}

            assistant.interaction_runtime.confirmation_request_ids = confirmation_ids
            core, envelope = _core_and_envelope("old", sid="old")
            self.assertTrue(await assistant._try_apply_cognitive_runtime(
                object(), user_text="old", session_id="old", context={}, core_interpretation=core,
                core_interpretation_latency_ms=1, turn_envelope=envelope))
            self.assertEqual(tokens, [])
            self.assertEqual(assistant._launch_interaction_calls, [])
            self.assertEqual(done, ["old"])
            self.assertTrue(assistant.sessions.state["old"]["llm_done"])

        asyncio.run(run())

    def test_stale_resolution_closes_without_new_failure_speech(self):
        resolution = CognitiveRuntimeResolution(mode="apply", status="skipped", metadata={
            "host_commit_status": "rejected_stale", "planning_submission_rejection": {
                "reason": "stale_planning_submission", "expected_versions": {"goal:g": 1},
                "current_versions": {"goal:g": 2}, "execution_allowed": False,
            },
        })
        assistant = self._assistant(resolution)
        assistant.sessions = SimpleNamespace(state={"old": {"llm_done": False}})
        done = []
        assistant.maybe_session_done = done.append
        core, envelope = _core_and_envelope("old request", sid="old")
        self.assertTrue(asyncio.run(assistant._try_apply_cognitive_runtime(
            object(), user_text="old request", session_id="old", context={},
            core_interpretation=core, core_interpretation_latency_ms=1, turn_envelope=envelope,
        )))
        self.assertEqual(done, ["old"])
        self.assertEqual(assistant._launch_interaction_calls, [])
        self.assertEqual(assistant.conversation_state.agent_results, [])
        self.assertEqual(assistant.conversation_state.user_turns[0][1]["metadata"]["planning_submission_status"], "stale")

    def test_applied_resolution_uses_trusted_prepare_and_launch(self):
        response = InteractionResponse(
            speech=[{"text": "你好。", "timing": "immediate"}],
            metadata={"source": "goal_driven_cognitive_runtime"},
        )
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="applied",
            interaction_response=response,
            timings_ms={"total": 12.0},
        )
        assistant = self._assistant(resolution)
        core, turn_envelope = _core_and_envelope("你好。", sid="sid", language="zh-CN")

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="你好。",
                session_id="sid",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=turn_envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        self.assertEqual(len(assistant.interaction_runtime.prepared), 1)
        self.assertEqual(len(assistant.conversation_state.user_turns), 1)
        self.assertEqual(len(assistant.conversation_state.agent_results), 1)
        self.assertEqual(len(assistant._launch_interaction_calls), 1)
        self.assertEqual(assistant._auxiliary_schedule_calls, [])
        prepared_response = assistant.interaction_runtime.prepared[0][0]
        self.assertEqual(prepared_response.metadata["turn_id"], "sid")
        self.assertEqual(
            prepared_response.metadata["user_turn_envelope_schema_version"],
            1,
        )
        self.assertEqual(
            prepared_response.metadata["user_turn_envelope"]["turn_id"],
            "sid",
        )
        recorded_metadata = assistant.conversation_state.user_turns[0][1][
            "metadata"
        ]
        self.assertEqual(
            recorded_metadata["user_turn_envelope"]["turn_id"],
            "sid",
        )

    def test_already_dispatched_social_only_response_closes_session(self):
        response = InteractionResponse(
            speech=[{"text": "Hi!", "timing": "immediate"}],
            metadata={
                "source": "goal_driven_cognitive_runtime",
                "presentation_already_dispatched": True,
            },
        )
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="applied",
            interaction_response=response,
            timings_ms={"total": 20.0},
        )
        assistant = self._assistant(resolution)
        assistant.sessions = SimpleNamespace(
            state={
                "sid-social-only": {
                    "llm_done": False,
                    "response_chars": 0,
                }
            }
        )
        done_calls = []
        assistant.maybe_session_done = lambda sid: done_calls.append(sid)
        core, envelope = _core_and_envelope(
            "hello", sid="sid-social-only", language="en-US"
        )

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="hello",
                session_id="sid-social-only",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        state = assistant.sessions.state["sid-social-only"]
        self.assertTrue(state["llm_done"])
        self.assertEqual(state["response_chars"], len("Hi!"))
        self.assertEqual(done_calls, ["sid-social-only"])
        self.assertEqual(assistant._launch_interaction_calls, [])
        self.assertEqual(len(assistant.conversation_state.agent_results), 1)

    def test_apply_uses_responsibility_only_core_and_defers_first_wording_to_planner(self):
        response = InteractionResponse(
            speech=[{"text": "北京今天没有雨。", "timing": "after_capabilities"}],
            metadata={"source": "goal_driven_cognitive_runtime"},
        )
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="applied",
            interaction_response=response,
            timings_ms={"total": 68000.0},
        )
        assistant = self._assistant(resolution)
        events = []

        async def run_pipeline(*args, **kwargs):
            del args, kwargs
            events.append("runtime_started")
            return resolution

        assistant._run_cognitive_runtime_pipeline = run_pipeline
        self.assertFalse(hasattr(assistant, "_schedule_fast" + "_first_response"))
        core, envelope = _core_and_envelope(
            "今天北京下雨了没有？", sid="sid-weather", language="zh-CN"
        )
        core = CoreInterpretationResult.model_validate(
            {
                **core.model_dump(mode="json"),
                "responsibilities": [
                    {
                        "local_ref": "weather",
                        "outcome": "Tell whether it is raining in Beijing today.",
                        "confidence": 0.95,
                    }
                ],
            }
        )

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="今天北京下雨了没有？",
                session_id="sid-weather",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=1400.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        self.assertEqual(events, ["runtime_started"])
        self.assertTrue(assistant._launch_interaction_calls[0][1]["reset_playback"])

    def test_active_named_goal_cancel_fails_closed_before_state_mutation(self):
        assistant = bare_voice_assistant()

        class State:
            max_pending_tasks = 8
            apply_calls = 0

            def active_goal_snapshots(self, *, limit):
                return [
                    {
                        "goal_id": "goal-delivery",
                        "status": "running",
                        "metadata": {
                            "interaction_id": "interaction-delivery",
                            "canonical_plan_id": "plan-delivery",
                            "canonical_plan_fingerprint": "fingerprint-delivery",
                            "remaining_request_ids": ["deliver-request"],
                        },
                    }
                ]

            def apply_goal_association_resolution(self, *args, **kwargs):
                self.apply_calls += 1
                return []

        assistant.conversation_state = State()
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="applied",
            goal_association=GoalAssociationResolution(
                resolution_status="resolved",
                turn_id="turn-cancel-delivery",
                associations=[
                    {
                        "association_id": "assoc-cancel-delivery",
                        "relationship": "cancel",
                        "target_goal_ids": ["goal-delivery"],
                        "confidence": 0.95,
                    }
                ],
                confidence=0.95,
            ),
        )
        with self.assertRaisesRegex(
            ValueError,
            "active_goal_cancellation_requires_runtime_dispatch",
        ):
            assistant._apply_cognitive_goal_state(
                resolution,
                session_id="sid-cancel",
                user_text="Cancel the delivery.",
            )
        self.assertEqual(assistant.conversation_state.apply_calls, 0)

    def test_active_named_goal_cancel_returns_truthful_safe_response(self):
        response = InteractionResponse(
            speech=[{"text": "Cancelled.", "timing": "immediate"}],
            metadata={"source": "goal_driven_cognitive_runtime"},
        )
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="applied",
            interaction_response=response,
            goal_association=GoalAssociationResolution(
                resolution_status="resolved",
                turn_id="turn-cancel-delivery",
                associations=[
                    {
                        "association_id": "assoc-cancel-delivery",
                        "relationship": "cancel",
                        "target_goal_ids": ["goal-delivery"],
                        "confidence": 0.95,
                    }
                ],
                confidence=0.95,
            ),
        )
        assistant = self._assistant(resolution)

        class State(_State):
            max_pending_tasks = 8

            def __init__(self):
                super().__init__()
                self.apply_calls = 0

            def active_goal_snapshots(self, *, limit):
                return [
                    {
                        "goal_id": "goal-delivery",
                        "status": "running",
                        "metadata": {
                            "interaction_id": "interaction-delivery",
                            "canonical_plan_id": "plan-delivery",
                            "canonical_plan_fingerprint": (
                                "fingerprint-delivery"
                            ),
                            "remaining_request_ids": ["deliver-request"],
                        },
                    }
                ]

            def apply_goal_association_resolution(self, *args, **kwargs):
                self.apply_calls += 1
                return []

        state = State()
        assistant.conversation_state = state
        del assistant._apply_cognitive_goal_state
        core, envelope = _core_and_envelope("Cancel the delivery.", sid="sid-cancel")

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="Cancel the delivery.",
                session_id="sid-cancel",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())

        self.assertEqual(state.apply_calls, 0)
        self.assertEqual(len(state.agent_results), 1)
        safe_response = state.agent_results[0][0][1]
        self.assertEqual(
            safe_response.metadata["source"],
            "host_goal_cancellation_operational_fail_safe",
        )
        self.assertIn("don't assume it stopped", safe_response.speech[0].text)
        self.assertEqual(
            safe_response.metadata["goal_cancellation_evidence"]["status"],
            "not_cancelled",
        )
        self.assertEqual(len(assistant._launch_interaction_calls), 1)
        recorded_resolution = state.user_turns[0][1]["metadata"][
            "cognitive_runtime_resolution"
        ]
        self.assertEqual(recorded_resolution["status"], "error")
        self.assertEqual(
            recorded_resolution["metadata"]["host_commit_status"],
            "rejected",
        )

    def test_chat_apply_needs_no_legacy_route_label(self):
        response = InteractionResponse(
            speech=[{"text": "Could you clarify?", "timing": "immediate"}],
            metadata={"source": "goal_driven_cognitive_runtime"},
        )
        resolution = CognitiveRuntimeResolution(
            mode="apply", status="applied", interaction_response=response
        )
        assistant = self._assistant(resolution)
        core, envelope = _core_and_envelope(
            "Please help me work this out.", sid="sid-chat"
        )

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="Please help me work this out.",
                session_id="sid-chat",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        self.assertEqual(len(assistant.interaction_runtime.prepared), 1)

    def test_host_has_no_post_response_social_attention_bridge(self):
        assistant = bare_voice_assistant()
        self.assertFalse(hasattr(assistant, "_queue_response_social_attention"))

    def test_confirmation_held_primary_does_not_schedule_auxiliary_activity(self):
        response = InteractionResponse(
            speech=[{"text": "Please confirm.", "timing": "immediate"}],
            requires_confirmation=True,
            metadata={"source": "goal_driven_cognitive_runtime"},
        )
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="applied",
            interaction_response=response,
        )
        assistant = self._assistant(resolution)

        async def hold_confirmation(*args, **kwargs):
            return True

        assistant._stage_interaction_confirmation = hold_confirmation
        core, envelope = _core_and_envelope("Please do it.", sid="sid-confirm")

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="Please do it.",
                session_id="sid-confirm",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        self.assertEqual(assistant._launch_interaction_calls, [])
        self.assertEqual(assistant._auxiliary_schedule_calls, [])

    def test_cognitive_failure_uses_deterministic_fail_closed_response(self):
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="error",
            fallback_reason="foreground_deadline_exceeded",
            timings_ms={"total": 15.0},
        )
        assistant = self._assistant(resolution)
        async def settle(*args, **kwargs):
            return True

        core, envelope = _core_and_envelope("眨眼。", sid="sid", language="zh-CN")

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="眨眼。",
                session_id="sid",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        self.assertEqual(len(assistant.conversation_state.user_turns), 1)
        self.assertEqual(len(assistant.conversation_state.agent_results), 1)
        safe_response = assistant.conversation_state.agent_results[0][0][1]
        self.assertEqual(
            safe_response.metadata["source"],
            "host_cognitive_core_exception_safe_fallback",
        )
        self.assertEqual(
            safe_response.speech[0].text,
            "我这边刚才出了点问题，没能把这件事完成。",
        )
        self.assertEqual(safe_response.metadata["effect_execution"], "not_authorized")
        self.assertEqual(len(assistant._launch_interaction_calls), 1)


    def test_cognitive_failure_preserves_early_speech_and_dispatches_failure_notice(self):
        resolution = CognitiveRuntimeResolution(
            mode="apply",
            status="error",
            fallback_reason="foreground_deadline_exceeded",
            timings_ms={"total": 15000.0},
            metadata={
                "failure_stage": "cognitive_runtime_foreground",
                "failure_class": "foreground_deadline_exceeded",
            },
        )
        assistant = self._assistant(resolution)
        event = assistant._register_turn_speech_event(
            session_id="sid-timeout",
            turn_id="sid-timeout",
            generation=2,
            orders=[4],
            text="好，我去看看。",
            stage="fast_first",
            purpose="acknowledge_and_check",
            communicative_activity_ids=["progress_weather"],
        )
        assert event is not None
        event["status"] = "playback_started"
        core, envelope = _core_and_envelope(
            "查一下天气。", sid="sid-timeout", language="zh-CN"
        )

        async def run():
            handled = await assistant._try_apply_cognitive_runtime(
                object(),
                user_text="查一下天气。",
                session_id="sid-timeout",
                context={"history": []},
                core_interpretation=core,
                core_interpretation_latency_ms=10.0,
                turn_envelope=envelope,
            )
            self.assertTrue(handled)

        asyncio.run(run())
        self.assertEqual(len(assistant._launch_interaction_calls), 1)
        self.assertFalse(assistant._launch_interaction_calls[0][1]["reset_playback"])
        self.assertEqual(len(assistant.conversation_state.agent_results), 1)
        recorded_response = assistant.conversation_state.agent_results[0][0][1]
        self.assertTrue(recorded_response.speech)
        self.assertEqual(recorded_response.metadata["semantic_status"], "failed")
        self.assertEqual(recorded_response.capabilities, [])


def test_planner_failure_preserves_delivered_sc_and_finishes_as_failed():
    from orchestrator.runtime.session import SessionTracker

    response = InteractionResponse(
        speech=[{"text": "Hello!", "timing": "immediate"}],
        metadata={"presentation_already_dispatched": True, "semantic_owner": "social_cognition"},
    )
    assistant = OrchestratorCognitiveRuntimeTests._assistant(CognitiveRuntimeResolution(
        mode="apply", status="error", interaction_response=response,
        fallback_reason="direction provenance missing",
        metadata={"failure_stage": "fast_planner", "failure_class": "fast_stream_contract_invalid"},
    ))
    assistant.sessions = SessionTracker(enabled=False)
    sid = assistant.sessions.create()
    state = assistant.sessions.state[sid]
    state.update(scheduled_tts=1, played_tts=1)
    core, envelope = _core_and_envelope("Hello, then turn left.", sid=sid, language="en-US")
    asyncio.run(assistant._try_apply_cognitive_runtime(
        object(), user_text=envelope.original_input.text, session_id=sid, context={},
        core_interpretation=core, core_interpretation_latency_ms=1, turn_envelope=envelope,
    ))
    assert not assistant._launch_interaction_calls
    assert len(assistant.conversation_state.agent_results) == 1
    recorded = assistant.conversation_state.agent_results[0][0][1]
    assert recorded == response
    assert state["llm_done"] and state["done_logged"]
    assert state["response_chars"] == len("Hello!")
    assert state["workflow_report"]["termination_state"] == "failed"
    assert assistant.conversation_state.user_turns[0][1]["metadata"]["semantic_status"] == "failed"


@pytest.mark.parametrize("early_status", ["scheduled", "playback_started", "playback_completed"])
@pytest.mark.parametrize("silence", [False, True])
def test_failure_after_sc_reaches_session_terminal_without_resetting_audio(early_status, silence):
    from orchestrator.runtime.session import SessionTracker
    from scripts.chromie_psm_live_text_console import _wait_for_session_done

    async def run():
        assistant = OrchestratorCognitiveRuntimeTests._assistant(CognitiveRuntimeResolution(
            mode="apply", status="error",
            fallback_reason="goal_association:structured_output_validation",
            metadata={"failure_stage": "goal_association", "failure_class": "structured_output_validation"},
        ))
        assistant.sessions = SessionTracker(enabled=False)
        sid = assistant.sessions.create()
        assistant.playback_delivery.playback_generation = 2
        state = assistant.sessions.state[sid]
        state.update(scheduled_tts=1, played_tts=int(early_status == "playback_completed"))
        event = assistant._register_turn_speech_event(
            session_id=sid, turn_id=sid, generation=2, orders=[0],
            text="Hello! I'd be happy to check that for you.",
            stage="social_cognition", purpose="acknowledge",
            communicative_activity_ids=["greet_user"],
        )
        event["status"] = early_status
        submitted = []
        consumed = asyncio.Event()
        release = asyncio.Event()

        async def submit(response, **kwargs):
            submitted.append(response)
            assert not response.capabilities
            return SimpleNamespace(source_response=response, runtime_response=response,
                                   receipt=None, immediate_execution=None)

        async def consume(dispatch, **kwargs):
            consumed.set()
            await release.wait()
            state["scheduled_tts"] += len(dispatch.runtime_response.speech)
            state["played_tts"] = state["scheduled_tts"]

        async def reset():
            pytest.fail("failure delivery must not reset existing SC playback")

        assistant.interaction_runtime.submit_response = submit
        assistant._consume_detached_non_cognitive_dispatch = consume
        assistant.reset_playback_ordering = reset
        assistant._launch_interaction = VoiceAssistant._launch_interaction.__get__(assistant)
        core, envelope = _core_and_envelope(
            "hello, what's the weather today in chongqing?", sid=sid
        )
        context = {}
        if silence:
            context["user_turn_envelope"] = {
                "admission": "reflex_and_admit",
                "reflex": {"action": "interrupt", "should_speak": False},
            }
        await assistant._try_apply_cognitive_runtime(
            object(), user_text=envelope.original_input.text, session_id=sid,
            context=context, core_interpretation=core, turn_envelope=envelope,
            core_interpretation_latency_ms=8910.0,
        )
        await asyncio.sleep(0)
        assert submitted, "SC acknowledgement must not suppress terminal failure dispatch"
        assert bool(submitted[0].speech) is not silence
        await asyncio.wait_for(consumed.wait(), 1)
        assert not state["llm_done"]
        assert not state["done_logged"]
        release.set()
        await asyncio.gather(*list(assistant.active_cognitive_runtime_tasks))
        await _wait_for_session_done(assistant, sid, 0.2, lambda: None)
        assert state["done_logged"]
        assert not state["interrupted"]
        assert assistant.playback_delivery.playback_generation == 2

    asyncio.run(run())




if __name__ == "__main__":
    unittest.main()
