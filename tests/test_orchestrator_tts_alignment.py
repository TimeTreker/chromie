from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import MethodType
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

for module_name in ("aiohttp", "numpy", "sounddevice", "websockets"):
    if module_name not in sys.modules:
        sys.modules[module_name] = types.ModuleType(module_name)
if "scipy" not in sys.modules:
    scipy = types.ModuleType("scipy")
    scipy.signal = types.ModuleType("signal")  # type: ignore[attr-defined]
    sys.modules["scipy"] = scipy
    sys.modules["scipy.signal"] = scipy.signal  # type: ignore[attr-defined]

from orchestrator.orchestrator import VoiceAssistant
from tests.voice_assistant_test_support import bare_voice_assistant
import orchestrator.orchestrator as orchestrator_module
from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.cognitive_gateway import CognitiveGateway
from orchestrator.runtime.interaction_coordinator import CapabilityInteractionDispatch
from orchestrator.runtime.host_settings import HostSettingsSnapshot
from orchestrator.runtime.mind import MindManager
from orchestrator.runtime.session import SessionTracker
from orchestrator.runtime.capability_runtime import CapabilityRuntimeResult
from orchestrator.runtime.observability_recording import record_execution_experience_safely
from orchestrator.runtime.playback_transport import transport_for as playback_transport_for
import orchestrator.runtime.playback_transport as playback_transport_module
from shared.chromie_contracts.mind import default_mind_profile
from shared.chromie_contracts.interaction import InteractionResponse, CapabilityResult
from shared.chromie_contracts.reflex import CancellationDispatchReceipt
from orchestrator.runtime import cognitive_outcome_host
from orchestrator.runtime import routed_turn_host
from orchestrator.runtime import runtime_ready_greeting
from orchestrator.runtime import tts_text


def _admitted_reply(assistant, text, *, sid="reply", conversation=None):
    gateway = CognitiveGateway()
    capture = gateway.capture(
        text, session_id=sid, conversation_id=conversation or assistant.conversation_state.conversation_id,
    )
    return gateway.for_direct(capture, source="test", reason="addressed")


async def _play_confirmation(
    assistant, prompt, sid, *, complete=True, interaction_id=None, event_text=None, old_token=False,
):
    speech, = prompt.speech
    playback = assistant.playback_delivery
    metadata = {**speech.metadata, "session_id": sid}
    if old_token:
        metadata["confirmation_id"] = "old"
    assistant.schedule_tts_text = AsyncMock(return_value={
        "scheduled": True, "generation": 1, "order": 1, "orders": [1, 2],
    })
    assistant.wait_for_playback_start = AsyncMock(return_value=True)
    receipt = await assistant._schedule_interaction_speech({
        "text": event_text or speech.text, "metadata": metadata,
    })
    for order in (1, 2):
        key = dict(session_id=sid, generation=1, order=order)
        playback.update_turn_speech_event_for_playback(**key, started=True, reason="started")
        playback.complete_turn_speech_order(
            **key, completed=order == 1 or complete, reason="test_playback",
        )
    execution = CapabilityRuntimeResult(
        interaction_id=interaction_id or prompt.interaction_id, status="completed",
        results=[CapabilityResult(
            request_id=speech.id, capability_id="chromie.speak", status="completed",
            output=receipt,
        )],
    )
    return await cognitive_outcome_host.record_successfully_delivered_speech(
        assistant, prompt, execution, session_id=sid, log_event="confirmation_playback",
    )


class OrchestratorTtsAlignmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation_requires_the_matching_completed_question_before_the_reply(self):
        for case in (
            "queued", "interrupted", "wrong_receipt", "different_speech", "old_token", "early_reply",
            "other_conversation", "other_input", "other_session", "no_envelope", "delivered",
        ):
            with self.subTest(case=case):
                host = bare_voice_assistant()
                host.session_log = Mock()
                host.confirmation_dialogue = orchestrator_module.ConfirmationDialogue()
                host.conversation_state = ConversationStateManager(base_conversation_id="owner")
                host.interaction_runtime = Mock(confirmation_request_ids=AsyncMock(return_value={"take"}))
                host._launch_interaction = Mock()
                host._resolve_pending_confirmation_meaning = AsyncMock(return_value="confirm")
                work = InteractionResponse(
                    capabilities=[{
                        "request_id": "take", "capability_id": "soridormi.acquire_and_deliver_resource",
                        "requires_confirmation": True, "metadata": {"source_goal_ids": ["g1"]},
                    }],
                    metadata={"confirmation_prompt": "Shall I bring that to you?"},
                )
                await host._stage_interaction_confirmation(work, "question", language="en-US")
                prompt = host._launch_interaction.call_args.args[0]
                host._launch_interaction.reset_mock()
                early = _admitted_reply(host, "Sure")
                if case != "queued":
                    await _play_confirmation(
                        host, prompt, "question", complete=case != "interrupted",
                        interaction_id="unrelated" if case == "wrong_receipt" else None,
                        event_text="Something else." if case == "different_speech" else None,
                        old_token=case == "old_token",
                    )
                reply = _admitted_reply(
                    host, "Something else" if case == "other_input" else "Sure",
                    sid="other" if case == "other_session" else "reply",
                    conversation="other" if case == "other_conversation" else None,
                )
                if case == "early_reply":
                    reply = early
                elif case == "no_envelope":
                    reply = None
                await host._handle_confirmation_reply("Sure", "reply", turn_envelope=reply)
                if case == "delivered":
                    host._resolve_pending_confirmation_meaning.assert_awaited_once()
                    host._launch_interaction.assert_called_once_with(work, "reply", confirmed_request_ids={"take"})
                    self.assertFalse(await host._handle_confirmation_reply("Sure", "again"))
                else:
                    host._launch_interaction.assert_not_called()
                    host._resolve_pending_confirmation_meaning.assert_not_awaited()

    async def test_confirmation_replaced_during_goal_association_cannot_authorize_either_request(self):
        host = bare_voice_assistant()
        host.session_log = Mock()
        host.confirmation_dialogue = orchestrator_module.ConfirmationDialogue()
        host.conversation_state = ConversationStateManager(base_conversation_id="owner")
        host.interaction_runtime = Mock(confirmation_request_ids=AsyncMock(return_value={"take"}))
        host._launch_interaction = Mock()
        work = InteractionResponse(
            capabilities=[{
                "request_id": "take", "capability_id": "soridormi.acquire_and_deliver_resource",
                "requires_confirmation": True, "args": {"recipient": "A"},
            }],
            metadata={"confirmation_prompt": "Shall I bring it over?"},
        )
        await host._stage_interaction_confirmation(work, "question", language="en-US")
        prompt = host._launch_interaction.call_args.args[0]
        await _play_confirmation(host, prompt, "question")
        reply = _admitted_reply(host, "Sure")

        async def replace_question(*args, **kwargs):
            work.capabilities[0].args["recipient"] = "B"
            await host._stage_interaction_confirmation(work, "replacement", language="en-US")
            return "confirm"

        host._launch_interaction.reset_mock()
        host._resolve_pending_confirmation_meaning = AsyncMock(side_effect=replace_question)
        await host._handle_confirmation_reply("Sure", "reply", turn_envelope=reply)
        host._launch_interaction.assert_called_once()
        replacement = host._launch_interaction.call_args.args[0]
        pending = host.confirmation_dialogue.pending
        self.assertEqual(replacement.metadata["confirmation_id"], pending.confirmation_id)
        self.assertIsNone(pending.prompt_delivered_at)
        self.assertEqual(pending.response.capabilities[0].args["recipient"], "B")

    async def test_dispatch_reset_preserves_current_audio_and_its_release_identity(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=False)
        sid = assistant.sessions.create()
        assistant.ensure_playback_worker = Mock()
        assistant.session_log = Mock()
        transport = playback_transport_for(assistant)
        with patch.object(transport, "synthesize_one", AsyncMock()):
            first = await assistant.schedule_tts_sentence("I'll check.", sid)
            pending = await assistant.schedule_tts_sentence("I have the first result.", sid)
            playback = assistant.playback_delivery
            first_key = dict(generation=first["generation"], order=first["order"], session_id=sid)
            pending_key = dict(generation=pending["generation"], order=pending["order"], session_id=sid)
            playback.complete_turn_speech_order(**first_key, completed=True, reason="playback_completed")
            await playback.playback_queue.put((
                pending["generation"], pending["order"], b"pcm", 24000, sid, None,
            ))

            await assistant.reset_playback_ordering()
            final = await assistant.schedule_tts_sentence("And here is the final result.", sid)

            self.assertEqual(playback.playback_queue.qsize(), 1)
            self.assertFalse(await playback.wait_for_playback_release(**pending_key, timeout_s=0.001))
            self.assertEqual(final["generation"], first["generation"])
            self.assertGreater(final["order"], pending["order"])
            final_key = dict(generation=final["generation"], order=final["order"], session_id=sid)
            self.assertFalse(await playback.wait_for_playback_release(**final_key, timeout_s=0.001))
            playback.complete_turn_speech_order(**final_key, completed=True, reason="playback_completed")
            self.assertTrue(await playback.wait_for_playback_release(**final_key, timeout_s=0.001))

    async def test_late_worker_completion_cannot_advance_the_new_session_cursor(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=False)
        assistant.ensure_playback_worker = Mock()
        assistant.session_log = Mock()
        playback = assistant.playback_delivery
        transport = playback_transport_for(assistant)
        old_started = asyncio.Event()
        finish_old = asyncio.Event()
        played = []

        async def play_order(generation, order, _audio, _rate, sid, _skip):
            played.append((generation, order, sid))
            if generation == 0:
                old_started.set()
                await finish_old.wait()
            return True

        with (
            patch.object(transport, "synthesize_one", AsyncMock()),
            patch.object(transport, "play_one_order", play_order),
        ):
            old_sid = assistant.sessions.create()
            old = await assistant.schedule_tts_sentence("Old turn.", old_sid)
            await playback.playback_queue.put((old["generation"], old["order"], b"pcm", 24000, old_sid, None))
            worker = asyncio.create_task(transport.playback_worker())
            try:
                await asyncio.wait_for(old_started.wait(), timeout=1)
                with patch.object(orchestrator_module, "schedule_accelerator_sample"):
                    new_sid = assistant.create_session()
                new_generation = playback.playback_generation
                self.assertGreater(new_generation, old["generation"])
                new = await assistant.schedule_tts_sentence("New turn.", new_sid)
                self.assertEqual(new["generation"], new_generation)
                await playback.playback_queue.put((new["generation"], new["order"], b"pcm", 24000, new_sid, None))
                finish_old.set()
                await playback.playback_queue.put((None,))
                await asyncio.wait_for(worker, timeout=1)
                self.assertEqual(played, [(0, 0, old_sid), (1, 0, new_sid)])
                self.assertFalse(await playback.wait_for_playback_release(
                    generation=0, order=0, session_id=old_sid, timeout_s=0.001,
                ))
            finally:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)

    async def test_rendered_speech_history_reuses_the_exact_playback_words(self) -> None:
        from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
        from orchestrator.runtime.interaction_ledger import InteractionLedger

        for original in ("**Hello there.**", " - Hello there . ", "**" + "Hello there. " * 30 + "**"):
            with self.subTest(original=original[:30]):
                assistant = bare_voice_assistant()
                ledger = InteractionLedger()
                assistant.playback_delivery.interaction_event_sink = ledger.record_playback_event
                assistant.session_log = MethodType(lambda self, *args: None, assistant)
                scheduled = []

                async def schedule(self, text, session_id):
                    scheduled.append(text)
                    return {"scheduled": True, "generation": 1, "order": 1, "orders": [1, 2]}

                assistant.schedule_tts_text = MethodType(schedule, assistant)
                state = ConversationStateManager(turn_max_text_chars=80)
                state.record_accepted_user_turn("sid", "Please answer")
                coordinator = InteractionRuntimeCoordinator(
                    assistant._schedule_interaction_speech, interaction_ledger=ledger,
                    speech_delivery_waiter=assistant.playback_delivery.wait_for_speech_completion,
                    communicative_delivery_recorder=lambda sid, text, metadata: state.record_assistant_turn(
                        sid, text, metadata=metadata),
                )
                metadata = {"session_id": "sid", "turn_id": "turn", "wording_owner": "social_cognition",
                            "communicative_activity_ids": ["answer"], "truth_stages": ["context_grounded"]}
                rendered = assistant.normalize_tts_candidate(original)
                for text in (original, rendered):
                    receipt = await assistant._schedule_interaction_speech({"text": text, "metadata": metadata})
                    for order in (1, 2):
                        assistant.playback_delivery.complete_turn_speech_order(
                            generation=1, order=order, session_id="sid", completed=True, reason="completed")
                    response = InteractionResponse(interaction_id="reply", speech=[{
                        "id": "speech", "text": text, "metadata": metadata}])
                    execution = CapabilityRuntimeResult(interaction_id="reply", status="completed", results=[
                        CapabilityResult(request_id="speech", capability_id="chromie.speak",
                                         status="completed", output=receipt)])
                    self.assertTrue(await coordinator.record_social_delivery(response, execution, session_id="sid"))
                history = [row for row in state.get_history() if row["role"] == "assistant"]
                self.assertEqual(len(history), 1)
                self.assertEqual(history[0]["text"], state._compact_text(rendered))
                self.assertEqual(len(scheduled), 1)
                # Validate full immutable words before history's length compaction.
                with self.assertRaisesRegex(ValueError, "wording"):
                    await assistant._schedule_interaction_speech(
                        {"text": rendered + " Changed words.", "metadata": metadata})

    async def test_same_activity_reuses_equivalent_single_and_list_truth_stages(self) -> None:
        for stage in ("pre_evidence", "context_grounded", "post_evidence"):
            for singular_first in (True, False):
                with self.subTest(stage=stage, singular_first=singular_first):
                    assistant = bare_voice_assistant()
                    assistant.normalize_tts_candidate = MethodType(lambda self, text: text.strip(), assistant)
                    assistant.session_log = MethodType(lambda self, *args: None, assistant)
                    scheduled = []

                    async def schedule(self, text, session_id):
                        scheduled.append(text)
                        return {"scheduled": True, "generation": 1, "orders": [1]}

                    assistant.schedule_tts_text = MethodType(schedule, assistant)
                    singular, plural = {"truth_stage": stage}, {"truth_stages": [stage]}
                    first, second = (singular, plural) if singular_first else (plural, singular)
                    metadata = {"session_id": "sid", "turn_id": "turn",
                                "communicative_activity_ids": ["same-act"]}
                    await assistant._schedule_interaction_speech({"text": "Which one?", "metadata": {**metadata, **first}})
                    assistant.playback_delivery.complete_turn_speech_order(
                        generation=1, order=1, session_id="sid", completed=True, reason="completed")
                    reused = await assistant._schedule_interaction_speech(
                        {"text": "Which one?", "metadata": {**metadata, **second}})
                    self.assertTrue(reused["reused"])
                    self.assertEqual(scheduled, ["Which one?"])
                    event = assistant.playback_delivery.turn_speech_events["sid"][0]
                    for key, value in first.items():
                        self.assertEqual(event[key], value)
                    # Neither conflicting redundant fields nor losing a known stage
                    # may pass as an equivalent representation of this Activity.
                    for invalid in ({}, {"truth_stage": stage, "truth_stages": ["unknown"]}):
                        with self.assertRaisesRegex(ValueError, "truth"):
                            await assistant._schedule_interaction_speech(
                                {"text": "Which one?", "metadata": {**metadata, **invalid}})

    async def test_sc_truth_survives_speech_registration_playback_and_ledger(self) -> None:
        from orchestrator.runtime.interaction_ledger import InteractionLedger
        from shared.chromie_contracts.social_cognition import SocialCognitionRequest, earlier_speech_replies
        from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

        for truth_stage, stages, progress_kind, grounded in (
            ("pre_evidence", [], "check_information", False),
            ("context_grounded", [], None, True),
            ("post_evidence", [], None, True),
            (None, ["context_grounded", "pre_evidence"], "think", False),
            (None, [], None, False),
        ):
            with self.subTest(truth_stage=truth_stage, stages=stages):
                assistant = bare_voice_assistant()
                ledger = InteractionLedger()
                assistant.playback_delivery.interaction_event_sink = ledger.record_playback_event
                assistant.normalize_tts_candidate = MethodType(lambda self, text: text.strip(), assistant)
                assistant.session_log = MethodType(lambda self, *args: None, assistant)

                async def scheduled(self, text, session_id):
                    return {"scheduled": True, "generation": 1, "orders": [1]}

                assistant.schedule_tts_text = MethodType(scheduled, assistant)
                facts = {**({"truth_stage": truth_stage} if truth_stage else {}),
                         **({"truth_stages": stages} if stages else {}),
                         **({"progress_kind": progress_kind} if progress_kind else {})}
                args = {"text": "I heard you.", "metadata": {"session_id": "sid", "turn_id": "turn",
                    "wording_owner": "social_cognition", "communicative_activity_ids": ["act"],
                    "source_responsibility_refs": ["r1"], "speech_act": "acknowledge", **facts}}
                scheduled_result = await assistant._schedule_interaction_speech(args)
                context = ledger.context("sid", turn_id="turn")
                for key, value in facts.items():
                    self.assertEqual(context.pending_speech[0]["metadata"].get(key), value)
                self.assertEqual(context.already_spoken, [])
                assistant.playback_delivery.update_turn_speech_event_for_playback(
                    generation=1, order=1, session_id="sid", started=True, reason="start")
                self.assertEqual(ledger.context("sid", turn_id="turn").already_spoken, [])
                assistant.playback_delivery.complete_turn_speech_order(
                    generation=1, order=1, session_id="sid", completed=True, reason="completed")
                delivered = ledger.context("sid", turn_id="turn").model_dump(mode="json")
                for key, value in facts.items():
                    self.assertEqual(delivered["already_spoken"][0]["metadata"].get(key), value)
                request = SocialCognitionRequest(request_id="later", trigger="goal_state", source_refs=["turn"],
                    responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome="Reply", confidence=1)],
                    context={"interaction_context": delivered})
                self.assertEqual(earlier_speech_replies(request), {"act": {"r1"}} if grounded else {})
                prior = request.model_copy(update={"context": {"interaction_context": {
                    "prior_delivered_speech": delivered["already_spoken"]}}})
                self.assertEqual(earlier_speech_replies(prior), {})
                explicit_reuse = {**args, "metadata": {**args["metadata"],
                    "reuse_current_turn_speech": True, "reused_speech_generation": 1,
                    "reused_speech_orders": [1], "reused_speech_event_id": scheduled_result["speech_event_id"]}}
                reused = await assistant._schedule_interaction_speech(explicit_reuse)
                self.assertTrue(reused["reused"])
                with self.assertRaisesRegex(ValueError, "truth"):
                    await assistant._schedule_interaction_speech({**explicit_reuse, "metadata": {
                        **explicit_reuse["metadata"], "truth_stage": "post_evidence" if truth_stage != "post_evidence" else "pre_evidence"}})
                with self.assertRaisesRegex(ValueError, "truth"):
                    await assistant._schedule_interaction_speech({**args, "metadata": {
                        **args["metadata"], "truth_stage": "post_evidence" if truth_stage != "post_evidence" else "pre_evidence"}})

    @staticmethod
    def _configure_model_generation(assistant: VoiceAssistant) -> None:
        assistant.host_settings = HostSettingsSnapshot.from_env(
            project_root=Path("/tmp"),
            environ={},
        )

    async def test_fast_first_speech_enters_current_turn_context_only_after_playback(self) -> None:
        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.turn_speech_events = {}
        assistant.playback_delivery.turn_speech_event_by_playback_key = {}
        assistant.normalize_tts_candidate = MethodType(
            lambda self, text: " ".join(str(text).strip().split()),
            assistant,
        )
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )
        key = assistant.playback_start_key(3, 7, "sid-fast")
        assistant.playback_delivery.playback_start_waiters[key] = asyncio.get_running_loop().create_future()

        event = assistant._register_turn_speech_event(session_id='sid-fast', generation=3, orders=[7], text='好呀，我帮你看看。', stage='fast_first', purpose='acknowledge_and_check', commitment='checking_only', fast_activity_id='progress_weather')

        self.assertIsNotNone(event)
        self.assertEqual(assistant._delivered_turn_speech_events("sid-fast"), [])
        assistant.resolve_playback_start_waiter(
            3,
            7,
            "sid-fast",
            started=True,
            reason="playback_start",
        )
        self.assertEqual(assistant._delivered_turn_speech_events("sid-fast"), [])
        assistant.playback_delivery.complete_turn_speech_order(generation=3, order=7, session_id="sid-fast", completed=True, reason="completed")
        delivered = assistant._delivered_turn_speech_events("sid-fast")
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0]["status"], "playback_completed")
        self.assertEqual(delivered[0]["text"], "好呀，我帮你看看。")
        self.assertEqual(delivered[0]["fast_activity_id"], "progress_weather")

    async def test_failure_experience_recovers_user_text_from_accepted_dialogue(self) -> None:
        assistant = bare_voice_assistant()
        assistant.conversation_state = ConversationStateManager(enabled=True)
        assistant.conversation_state.record_accepted_user_turn(
            "sid-failure",
            "帮我找重庆龙兴天街附近好吃的地方。",
            metadata={"source": "cognitive_gateway_admitted_dialogue"},
        )
        captured: list[InteractionResponse] = []

        class Recorder:
            def record_interaction(self, *, response, **kwargs):
                del kwargs
                captured.append(response)
                return None

        assistant.experience = Recorder()
        assistant.episode_recorder = Recorder()
        assistant.mind = types.SimpleNamespace(profile=default_mind_profile())
        assistant.sessions = types.SimpleNamespace(
            interaction_session_capture_reference=lambda sid: None,
            update_trace_correlations=lambda *args, **kwargs: None,
            attach_episode_evidence=lambda *args, **kwargs: None,
        )
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )
        response = InteractionResponse(
            status="error",
            speech=[],
            capabilities=[],
            metadata={"source": "test_failure"},
        )

        assistant._record_experience(
            response=response,
            execution=None,
            session_id="sid-failure",
            errors=["semantic failure"],
        )

        self.assertEqual(len(captured), 2)
        for recorded in captured:
            context = recorded.metadata["experience_context"]
            self.assertEqual(
                context["user_text"],
                "帮我找重庆龙兴天街附近好吃的地方。",
            )
            self.assertEqual(
                context["conversation_id"],
                assistant.conversation_state.conversation_id,
            )

    @staticmethod
    def _configure_startup_greeting(
        assistant: VoiceAssistant,
        resolve: Any,
        *,
        enable_agent: bool = True,
    ) -> list[dict[str, Any]]:
        """Wire the Host greeting path to a fake Social Cognition client."""
        assistant.runtime_ready_greeting_text = ""
        assistant.runtime_ready_greeting_fallback_text = "我醒啦，今天也一起开心吧！"
        assistant.runtime_ready_greeting_language = "zh-CN"
        assistant.runtime_ready_greeting_generation_timeout_ms = 1000
        assistant.enable_agent = enable_agent
        assistant.mind = types.SimpleNamespace(
            context=lambda: {"owner_approved": True, "identity": {"name": "Chromie"}}
        )
        assistant.normalize_tts_candidate = MethodType(
            lambda self, text: str(text).strip(),
            assistant,
        )
        assistant.is_valid_tts_text = MethodType(
            lambda self, text: bool(str(text).strip()),
            assistant,
        )
        calls: list[dict[str, Any]] = []

        class AgentClient:
            async def resolve_startup_greeting(
                self, session: Any, *, request: Any, timeout_ms: int,
            ) -> Any:
                calls.append({"session": session, "request": request, "timeout_ms": timeout_ms})
                return await resolve(request)

        assistant.agent_client = AgentClient()

        async def get_http_session(self: VoiceAssistant) -> str:
            del self
            return "session"

        assistant.get_http_session = MethodType(get_http_session, assistant)
        return calls

    @staticmethod
    def _startup_resolution(request: Any, disposition: str, text: str = "") -> Any:
        from shared.chromie_contracts.social_cognition import SocialStartupGreetingResolution

        return SocialStartupGreetingResolution(
            request_id=request.request_id,
            disposition=disposition,
            text=text,
            reason_summary="test",
            model_call_count=1,
        )

    async def test_runtime_ready_greeting_is_authored_by_social_cognition(self) -> None:
        assistant = bare_voice_assistant()

        async def resolve(request: Any) -> Any:
            return self._startup_resolution(request, "communicate", "早上好，我醒啦！")

        calls = self._configure_startup_greeting(assistant, resolve)

        text, source = await assistant._generate_runtime_ready_greeting()

        self.assertEqual((text, source), ("早上好，我醒啦！", "social_cognition"))
        self.assertEqual(len(calls), 1)
        request = calls[0]["request"]
        self.assertEqual(calls[0]["timeout_ms"], 1000)
        self.assertEqual(request.language, "zh-CN")
        self.assertEqual(request.max_chars, 24)
        self.assertEqual(request.context["mind"]["identity"]["name"], "Chromie")
        self.assertIn(
            request.local_time["local_period"],
            {"morning", "midday", "afternoon", "evening", "late_night"},
        )
        self.assertFalse(hasattr(assistant, "_runtime_ready_greeting_prompt"))

    def test_runtime_ready_greeting_clock_facts_follow_the_grounded_local_period(self) -> None:
        local_tz = timezone(timedelta(hours=8))
        morning = runtime_ready_greeting.runtime_ready_greeting_time_context(
            datetime(2026, 8, 1, 7, 30, tzinfo=local_tz)
        )
        evening = runtime_ready_greeting.runtime_ready_greeting_time_context(
            datetime(2026, 8, 1, 19, 0, tzinfo=local_tz)
        )

        self.assertEqual(morning["local_period"], "morning")
        self.assertEqual(morning["utc_offset"], "+08:00")
        self.assertEqual(evening["local_period"], "evening")

    async def test_runtime_ready_greeting_respects_social_cognition_silence(self) -> None:
        assistant = bare_voice_assistant()

        async def resolve(request: Any) -> Any:
            return self._startup_resolution(request, "silence")

        self._configure_startup_greeting(assistant, resolve)

        text, source = await assistant._generate_runtime_ready_greeting()

        self.assertEqual((text, source), ("", "social_cognition:silence"))

    async def test_runtime_ready_greeting_plays_configured_owner_text_without_cognition(self) -> None:
        assistant = bare_voice_assistant()

        async def resolve(request: Any) -> Any:
            raise AssertionError("configured text needs no Social Cognition call")

        calls = self._configure_startup_greeting(assistant, resolve)
        assistant.runtime_ready_greeting_text = "嗨，我醒啦！"

        text, source = await assistant._generate_runtime_ready_greeting()

        self.assertEqual((text, source), ("嗨，我醒啦！", "configured"))
        self.assertEqual(calls, [])

    async def test_runtime_ready_greeting_rejects_incomplete_social_text_and_falls_back(self) -> None:
        assistant = bare_voice_assistant()

        async def resolve(request: Any) -> Any:
            return self._startup_resolution(request, "communicate", "六点半啦，我困了，你吃晚")

        self._configure_startup_greeting(assistant, resolve)

        text, source = await assistant._generate_runtime_ready_greeting()

        self.assertEqual((text, source), ("我醒啦，今天也一起开心吧！", "fallback"))

    async def test_runtime_ready_greeting_falls_back_when_social_cognition_fails(self) -> None:
        assistant = bare_voice_assistant()

        async def resolve(request: Any) -> Any:
            raise RuntimeError("Agent Social Cognition startup greeting HTTP 503")

        self._configure_startup_greeting(assistant, resolve)

        text, source = await assistant._generate_runtime_ready_greeting()

        self.assertEqual((text, source), ("我醒啦，今天也一起开心吧！", "fallback"))

    async def test_runtime_ready_greeting_without_agent_never_authors_words(self) -> None:
        assistant = bare_voice_assistant()

        async def resolve(request: Any) -> Any:
            raise AssertionError("no Agent means no Social Cognition call")

        calls = self._configure_startup_greeting(assistant, resolve, enable_agent=False)
        assistant.runtime_ready_greeting_fallback_text = ""

        text, source = await assistant._generate_runtime_ready_greeting()

        self.assertEqual((text, source), ("", "unavailable"))
        self.assertEqual(calls, [])

    async def test_runtime_ready_greeting_plays_before_live_microphone_turns(self) -> None:
        assistant = bare_voice_assistant()
        assistant.runtime_ready_greeting_enabled = True
        assistant.runtime_ready_greeting_speech_enabled = True
        assistant.runtime_ready_greeting_text = ""
        assistant.runtime_ready_greeting_timeout_ms = 1000
        assistant.audio_input_mode = "device"
        assistant.audio_output_mode = "device"
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.next_playback_order = 0
        scheduled_texts: list[tuple[str, str | None]] = []

        assistant.normalize_tts_candidate = MethodType(
            lambda self, text: str(text).strip(),
            assistant,
        )
        assistant.is_valid_tts_text = MethodType(
            lambda self, text: bool(str(text).strip()),
            assistant,
        )

        async def generate_runtime_ready_greeting(
            self: VoiceAssistant,
        ) -> tuple[str, str]:
            del self
            return "嗨，我醒啦！", "social_cognition"

        assistant._generate_runtime_ready_greeting = MethodType(
            generate_runtime_ready_greeting,
            assistant,
        )

        async def schedule_tts_text(
            self: VoiceAssistant,
            text: str,
            session_id: str | None,
        ) -> dict[str, Any]:
            scheduled_texts.append((text, session_id))
            key = self.playback_start_key(0, 0, session_id)
            waiter = asyncio.get_running_loop().create_future()
            self.playback_delivery.playback_start_waiters[key] = waiter

            async def complete() -> None:
                await asyncio.sleep(0)
                waiter.set_result(True)
                self.playback_delivery.next_playback_order = 1

            asyncio.create_task(complete())
            return {
                "scheduled": True,
                "generation": 0,
                "order": 0,
                "last_order": 0,
            }

        assistant.schedule_tts_text = MethodType(schedule_tts_text, assistant)

        await assistant._announce_runtime_ready()

        self.assertEqual(
            scheduled_texts,
            [("嗨，我醒啦！", None)],
        )
        self.assertEqual(assistant.playback_delivery.next_playback_order, 1)

    async def test_runtime_ready_greeting_is_skipped_for_injected_audio(self) -> None:
        assistant = bare_voice_assistant()
        assistant.runtime_ready_greeting_enabled = True
        assistant.runtime_ready_greeting_speech_enabled = True
        assistant.runtime_ready_greeting_text = ""
        assistant.runtime_ready_greeting_timeout_ms = 1000
        assistant.audio_input_mode = "stdin"
        assistant.audio_output_mode = "discard"
        scheduled = False
        generated = False

        async def generate_runtime_ready_greeting(
            self: VoiceAssistant,
        ) -> tuple[str, str]:
            del self
            nonlocal generated
            generated = True
            return "嗨，我醒啦！", "social_cognition"

        async def schedule_tts_text(
            self: VoiceAssistant,
            text: str,
            session_id: str | None,
        ) -> dict[str, Any]:
            del self, text, session_id
            nonlocal scheduled
            scheduled = True
            return {"scheduled": True}

        assistant._generate_runtime_ready_greeting = MethodType(
            generate_runtime_ready_greeting,
            assistant,
        )
        assistant.schedule_tts_text = MethodType(schedule_tts_text, assistant)

        await assistant._announce_runtime_ready()

        self.assertFalse(generated)
        self.assertFalse(scheduled)

    async def test_multi_goal_confirmation_denial_closes_all_scoped_goals(self) -> None:
        assistant = bare_voice_assistant()
        assistant.confirmation_dialogue = orchestrator_module.ConfirmationDialogue(
            ttl_s=20.0
        )
        assistant.conversation_state = ConversationStateManager(
            base_conversation_id="orchestrator-confirm-denied"
        )
        assistant.conversation_state.apply_goal_association_resolution({'resolution_status': 'resolved', 'turn_id': 'turn-confirm-denied', 'new_goals': [{'goal_id': 'goal-walk', 'description': 'Walk forward.', 'source_text': 'Walk forward.'}, {'goal_id': 'goal-blink', 'description': 'Blink.', 'source_text': 'Blink.'}], 'confidence': 0.95, 'reason_summary': 'Two independent actions.'}, sid='sid-confirm', user_text='Walk and blink.', atomic=True)
        launched: list[tuple[InteractionResponse, set[str] | None]] = []

        class _Runtime:
            async def confirmation_request_ids(
                self,
                response: InteractionResponse,
            ) -> set[str]:
                return {request.request_id for request in response.capabilities}


        def session_log(
            self: VoiceAssistant,
            sid: str | None,
            message: str,
            *args: Any,
        ) -> None:
            del self, sid, message, args

        def launch_interaction(
            self: VoiceAssistant,
            response: InteractionResponse,
            session_id: str | None,
            *,
            confirmed_request_ids: set[str] | None = None,
            reset_playback: bool = True,
            mark_session_done: bool = True,
        ) -> None:
            del self, session_id, reset_playback, mark_session_done
            launched.append((response, confirmed_request_ids))

        assistant.interaction_runtime = _Runtime()
        assistant.session_log = MethodType(session_log, assistant)
        assistant._launch_interaction = MethodType(launch_interaction, assistant)
        async def resolve_confirmation(
            self: VoiceAssistant,
            user_text: str,
            *,
            session_id: str,
            pending: Any,
        ) -> str:
            del self, user_text, session_id, pending
            return "reject"

        assistant._resolve_pending_confirmation_meaning = MethodType(
            resolve_confirmation,
            assistant,
        )
        natural_prompt = (
            "I can't do those actions together yet, but I can walk first and "
            "blink next. Is that okay? Say “yes” and I’ll get started!"
        )
        response = InteractionResponse(
            interaction_id="interaction-confirm-denied",
            capabilities=[
                {
                    "request_id": "walk-1",
                    "capability_id": "soridormi.walk_forward",
                    "metadata": {"source_goal_ids": ["goal-walk"]},
                },
                {
                    "request_id": "blink-1",
                    "capability_id": "soridormi.blink_eyes",
                    "metadata": {"source_goal_ids": ["goal-blink"]},
                },
            ],
            metadata={
                "planning_result": "composed_plan",
                "semantic_plan_confirmation_required": True,
                "confirmation_prompt": natural_prompt,
            },
        )

        self.assertTrue(
            await assistant._stage_interaction_confirmation(
                response,
                "sid-confirm",
                language="en-US",
            )
        )
        pending = assistant.confirmation_dialogue.pending
        assert pending is not None
        self.assertEqual(pending.prompt, natural_prompt)
        self.assertEqual(launched[0][0].speech[0].text, natural_prompt)
        self.assertEqual(
            [
                item["work_status"]
                for item in assistant.conversation_state.active_goal_snapshots()
            ],
            ["awaiting_confirmation", "awaiting_confirmation"],
        )
        self.assertEqual(await _play_confirmation(assistant, launched[0][0], "sid-confirm"), 1)
        assistant.cognitive_runtime = Mock()
        assistant.cognitive_runtime.start_state_interaction = AsyncMock()
        assistant.get_http_session = AsyncMock(return_value=object())
        assistant.build_context = Mock(return_value={})
        self.assertTrue(await assistant._handle_confirmation_reply(
            "no", "reply", turn_envelope=_admitted_reply(assistant, "no"),
        ))
        self.assertEqual(
            [
                item["responsibility_status"]
                for item in assistant.conversation_state.active_goal_snapshots()
            ],
            ["open", "open"],
        )
        self.assertEqual(
            [
                item["status"]
                for item in assistant.conversation_state.snapshot()["task_contexts"]
            ],
            ["cancelled", "cancelled"],
        )
        # Only the question went through the Host launch path. SC receives a
        # closed result on the reply turn, without executable requests.
        self.assertEqual(len(launched), 1)
        assistant.cognitive_runtime.start_state_interaction.assert_awaited_once()
        event = assistant.cognitive_runtime.start_state_interaction.call_args.kwargs
        self.assertEqual(event["work_request"].sid, "reply")
        self.assertEqual(event["trigger"], "work_state")
        self.assertEqual(event["source_refs"], [pending.confirmation_id])
        need, = event["communication_needs"]
        self.assertEqual(set(need.source_goal_ids), {"goal-walk", "goal-blink"})
        self.assertEqual(need.reference_id, pending.confirmation_id)
        self.assertEqual((need.owner, need.kind), ("runtime", "result"))
        self.assertEqual(need.facts["confirmation_decision"], "denied")
        self.assertEqual(need.facts["declined_capabilities"], ["soridormi.walk_forward", "soridormi.blink_eyes"])
        self.assertIsNone(assistant.confirmation_dialogue.pending)

    async def test_multi_goal_confirmation_approval_schedules_all_scoped_goals(self) -> None:
        assistant = bare_voice_assistant()
        assistant.confirmation_dialogue = orchestrator_module.ConfirmationDialogue(
            ttl_s=20.0
        )
        assistant.conversation_state = ConversationStateManager(
            base_conversation_id="orchestrator-confirm-approved"
        )
        assistant.conversation_state.apply_goal_association_resolution({'resolution_status': 'resolved', 'turn_id': 'turn-confirm-approved', 'new_goals': [{'goal_id': 'goal-walk', 'description': 'Walk forward.', 'source_text': 'Walk forward.'}, {'goal_id': 'goal-blink', 'description': 'Blink.', 'source_text': 'Blink.'}], 'confidence': 0.95, 'reason_summary': 'Two independent actions.'}, sid='sid-confirm', user_text='Walk and blink.', atomic=True)
        launched: list[tuple[InteractionResponse, set[str] | None]] = []

        class _Runtime:
            async def confirmation_request_ids(
                self,
                response: InteractionResponse,
            ) -> set[str]:
                return {request.request_id for request in response.capabilities}


        def session_log(
            self: VoiceAssistant,
            sid: str | None,
            message: str,
            *args: Any,
        ) -> None:
            del self, sid, message, args

        def launch_interaction(
            self: VoiceAssistant,
            response: InteractionResponse,
            session_id: str | None,
            *,
            confirmed_request_ids: set[str] | None = None,
            reset_playback: bool = True,
            mark_session_done: bool = True,
        ) -> None:
            del self, session_id, reset_playback, mark_session_done
            launched.append((response, confirmed_request_ids))

        assistant.interaction_runtime = _Runtime()
        assistant.session_log = MethodType(session_log, assistant)
        assistant._launch_interaction = MethodType(launch_interaction, assistant)
        async def resolve_confirmation(
            self: VoiceAssistant,
            user_text: str,
            *,
            session_id: str,
            pending: Any,
        ) -> str:
            del self, user_text, session_id, pending
            return "confirm"

        assistant._resolve_pending_confirmation_meaning = MethodType(
            resolve_confirmation,
            assistant,
        )
        response = InteractionResponse(
            interaction_id="interaction-confirm-approved",
            capabilities=[
                {
                    "request_id": "walk-1",
                    "capability_id": "soridormi.walk_forward",
                    "metadata": {"source_goal_ids": ["goal-walk"]},
                },
                {
                    "request_id": "blink-1",
                    "capability_id": "soridormi.blink_eyes",
                    "metadata": {"source_goal_ids": ["goal-blink"]},
                },
            ],
            metadata={
                "planning_result": "composed_plan",
                "semantic_plan_confirmation_required": True,
                "confirmation_prompt": "I can walk and blink. Should I do that now?",
                "confirmation_prompt_source": "planner_wording_runtime_validated",
            },
        )

        self.assertTrue(
            await assistant._stage_interaction_confirmation(
                response,
                "sid-confirm",
                language="en-US",
            )
        )
        self.assertEqual(await _play_confirmation(assistant, launched[0][0], "sid-confirm"), 1)
        self.assertTrue(await assistant._handle_confirmation_reply(
            "yes", "reply", turn_envelope=_admitted_reply(assistant, "yes"),
        ))

        self.assertEqual(
            [
                item["work_status"]
                for item in assistant.conversation_state.active_goal_snapshots()
            ],
            ["scheduled", "scheduled"],
        )
        self.assertEqual(len(launched), 2)
        self.assertEqual(launched[-1][1], {"walk-1", "blink-1"})


    async def test_stale_session_cannot_reserve_a_playback_order(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        stale_session_id = assistant.sessions.create()
        current_session_id = assistant.sessions.create()
        assistant.playback_delivery.order_lock = asyncio.Lock()
        assistant.playback_delivery.synthesis_order = 1
        assistant.playback_delivery.playback_generation = 7
        assistant.playback_delivery.order_session_id = current_session_id
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.tts_text_by_generation = {}
        scheduled: list[tuple[int, str | None, str]] = []

        def session_log(
            self: VoiceAssistant,
            sid: str | None,
            message: str,
            *args: Any,
        ) -> None:
            self.sessions.log(sid, message, *args)

        async def synthesize_one(
            self: VoiceAssistant,
            text: str,
            order: int,
            session_id: str | None,
            generation: int,
        ) -> None:
            del self, generation
            scheduled.append((order, session_id, text))

        assistant.session_log = MethodType(session_log, assistant)
        playback_transport_for(assistant).synthesize_one = MethodType(
            synthesize_one, playback_transport_for(assistant)
        )
        assistant.ensure_playback_worker = MethodType(
            lambda self: None,
            assistant,
        )

        stale = await assistant.schedule_tts_sentence(
            "late speech from the old turn",
            stale_session_id,
        )
        current = await assistant.schedule_tts_sentence(
            "current turn speech",
            current_session_id,
        )
        pending = list(assistant.playback_delivery.active_synthesis_tasks)
        if pending:
            await asyncio.gather(*pending)

        self.assertEqual(stale, {"scheduled": False, "reason": "stale_playback"})
        self.assertTrue(current["scheduled"])
        self.assertEqual(current["order"], 1)
        self.assertEqual(assistant.playback_delivery.synthesis_order, 2)
        self.assertEqual(
            scheduled,
            [(1, current_session_id, "current turn speech")],
        )








    def test_immediate_planner_speech_host_check_is_transport_only(self) -> None:
        self.assertEqual(
            routed_turn_host.safe_immediate_route_speech("I finished it."),
            "I finished it.",
        )
        self.assertIsNone(
            routed_turn_host.safe_immediate_route_speech("soridormi.walk_forward")
        )


    async def test_interaction_speech_reuses_existing_turn_audio_without_resynthesis(self) -> None:
        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.turn_speech_events = {}
        assistant.playback_delivery.turn_speech_event_by_playback_key = {}
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )
        event = assistant._register_turn_speech_event(session_id='sid-reuse', generation=0, orders=[5], text='好，我帮你查一下。', stage='fast_first', purpose='acknowledge_and_check', commitment='checking_only')
        self.assertIsNotNone(event)
        assert event is not None
        event["status"] = "playback_started"

        async def fail_if_resynthesized(
            self: VoiceAssistant, text: str, session_id: str | None
        ) -> dict[str, Any]:
            del self, text, session_id
            raise AssertionError("reused speech must not schedule TTS again")

        assistant.schedule_tts_text = MethodType(
            fail_if_resynthesized,
            assistant,
        )
        result = await assistant._schedule_interaction_speech(
            {
                "text": "好，我帮你查一下。",
                "metadata": {
                    "session_id": "sid-reuse",
                    "reuse_current_turn_speech": True,
                    "reused_speech_event_id": event["event_id"],
                    "reused_speech_generation": 0,
                    "reused_speech_orders": [5],
                    "wait_for_playback_start": True,
                },
            }
        )

        self.assertTrue(result["scheduled"])
        self.assertTrue(result["reused"])
        self.assertTrue(result["playback_started"])
        self.assertEqual(result["order"], 5)

    async def test_started_reused_speech_drops_late_optional_prepared_member(self) -> None:
        from orchestrator.runtime.scheduler import (
            CoordinatedStart,
            CoordinatedStartError,
            ExecutionStart,
            current_execution_start,
        )

        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.turn_speech_events = {}
        assistant.playback_delivery.turn_speech_event_by_playback_key = {}
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )
        event = assistant._register_turn_speech_event(
            session_id="sid-prepared-reuse",
            generation=3,
            orders=[7],
            text="Summer is lovely.",
            stage="social_stream",
            purpose="respond",
        )
        assert event is not None
        event["status"] = "playback_started"

        group = CoordinatedStart({"voice", "body"}, {"body"})
        body_wait = asyncio.create_task(group.ready("body"))
        await asyncio.sleep(0)
        token = current_execution_start.set(ExecutionStart(group, "voice"))
        try:
            result = await assistant._schedule_interaction_speech(
                {
                    "text": "Summer is lovely.",
                    "metadata": {
                        "session_id": "sid-prepared-reuse",
                        "reuse_current_turn_speech": True,
                        "reused_speech_event_id": event["event_id"],
                        "reused_speech_generation": 3,
                        "reused_speech_orders": [7],
                        "wait_for_playback_start": True,
                    },
                }
            )
        finally:
            current_execution_start.reset(token)

        self.assertTrue(result["playback_started"])
        self.assertIn("voice", group.ready_members)
        self.assertIn("body", group.dropped)
        with self.assertRaisesRegex(
            CoordinatedStartError,
            "optional_member_not_ready_at_start",
        ):
            await body_wait

    async def test_same_communicative_activity_auto_reuses_audio_without_transport_identity(self) -> None:
        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.turn_speech_events = {}
        assistant.playback_delivery.turn_speech_event_by_playback_key = {}
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )
        event = assistant._register_turn_speech_event(
            session_id="sid-semantic-reuse",
            turn_id="turn-semantic-reuse",
            generation=4,
            orders=[8],
            text="好，我去看看。",
            stage="fast_first",
            purpose="acknowledge_and_check",
            communicative_activity_ids=["activity-weather-check"],
        )
        self.assertIsNotNone(event)
        assert event is not None
        event["status"] = "playback_started"

        async def fail_if_resynthesized(
            self: VoiceAssistant, text: str, session_id: str | None
        ) -> dict[str, Any]:
            del self, text, session_id
            raise AssertionError("same Communicative Activity must not synthesize twice")

        assistant.schedule_tts_text = MethodType(fail_if_resynthesized, assistant)
        result = await assistant._schedule_interaction_speech(
            {
                "text": "好，我去看看。",
                "metadata": {
                    "session_id": "sid-semantic-reuse",
                    "turn_id": "turn-semantic-reuse",
                    "communicative_activity_ids": ["activity-weather-check"],
                    "wait_for_playback_start": True,
                },
            }
        )

        self.assertTrue(result["scheduled"])
        self.assertTrue(result["reused"])
        self.assertTrue(result["playback_started"])
        self.assertEqual(result["speech_event_id"], event["event_id"])
        self.assertEqual(result["generation"], 4)
        self.assertEqual(result["orders"], [8])

    async def test_undelivered_fast_communicative_act_is_fulfilled_once_by_reused_stage(self) -> None:
        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.turn_speech_events = {}
        assistant.playback_delivery.turn_speech_event_by_playback_key = {}
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )
        event = assistant._register_turn_speech_event(session_id='sid-fallback', generation=2, orders=[5], text='好，我帮你查一下。', stage='fast_first', purpose='acknowledge_and_check', commitment='checking_only')
        self.assertIsNotNone(event)
        assert event is not None
        event["status"] = "not_delivered"
        scheduled_texts: list[str] = []

        async def schedule_fallback(
            self: VoiceAssistant, text: str, session_id: str | None
        ) -> dict[str, Any]:
            scheduled_texts.append(text)
            key = self.playback_start_key(3, 6, session_id)
            waiter = asyncio.get_running_loop().create_future()
            waiter.set_result(True)
            self.playback_delivery.playback_start_waiters[key] = waiter
            return {
                "scheduled": True,
                "generation": 3,
                "order": 6,
                "orders": [6],
            }

        assistant.schedule_tts_text = MethodType(schedule_fallback, assistant)
        result = await assistant._schedule_interaction_speech(
            {
                "text": "好，我帮你查一下。",
                "metadata": {
                    "session_id": "sid-fallback",
                    "phase": "immediate",
                    "speech_act": "acknowledge_and_check",
                    "commitment_state": "evaluating",
                    "reuse_current_turn_speech": True,
                    "reused_speech_event_id": event["event_id"],
                    "reused_speech_generation": 2,
                    "reused_speech_orders": [5],
                    "wait_for_playback_start": True,
                },
            }
        )

        self.assertEqual(scheduled_texts, ["好，我帮你查一下。"])
        self.assertTrue(result["scheduled"])
        self.assertFalse(result["reused"])
        self.assertTrue(result["playback_started"])
        self.assertEqual(
            result["fallback_for_undelivered_speech_event_id"],
            event["event_id"],
        )

    def test_cognitive_core_exception_does_not_semantically_classify_embodied_text(self) -> None:
        assistant = bare_voice_assistant()

        response = assistant._cognitive_core_exception_safe_response(
            "Please walk ahead quickly for 10 minutes.",
            context={},
        )

        self.assertIsNotNone(response)
        assert response is not None
        self.assertEqual(
            response.speech[0].text,
            "I ran into a problem and couldn't complete that.",
        )
        self.assertEqual(
            response.metadata["source"],
            "host_cognitive_core_exception_safe_fallback",
        )

    def test_cognitive_core_exception_on_plain_text_does_not_create_second_semantic_authority(self) -> None:
        assistant = bare_voice_assistant()

        response = assistant._cognitive_core_exception_safe_response(
            "Tell me a quick joke.",
            context={},
        )

        self.assertEqual(
            response.speech[0].text,
            "I ran into a problem and couldn't complete that.",
        )
        self.assertEqual(response.metadata["effect_execution"], "not_authorized")
        self.assertFalse(response.metadata["semantic_fallback"])

    def test_cognitive_core_exception_diagnostic_mode_speaks_recorded_failure(
        self,
    ) -> None:
        assistant = bare_voice_assistant()
        assistant.failure_speech_mode = "diagnostic"

        response = assistant._cognitive_core_exception_safe_response(
            "nod your head 6 times",
            context={},
            failure_stage="fast_planner_stream",
            failure_class="stream_transport_invalid",
            failure_error=(
                "fast_planner_stream:stream_transport_invalid:"
                "SGLang stream ended without a finish_reason"
            ),
        )

        self.assertEqual(
            response.speech[0].text,
            "I ran into a problem and couldn't complete that.",
        )
        self.assertEqual(
            response.metadata["semantic_failure_stage"],
            "fast_planner_stream",
        )
        self.assertEqual(
            response.metadata["semantic_failure_class"],
            "stream_transport_invalid",
        )
        self.assertEqual(
            response.metadata["semantic_failure_error"],
            "fast_planner_stream:stream_transport_invalid:"
            "SGLang stream ended without a finish_reason",
        )
        self.assertNotIn("planner", response.speech[0].text.lower())
        self.assertNotIn("stream transport invalid", response.speech[0].text)
        self.assertNotIn("SGLang", response.speech[0].text)
        self.assertNotIn("finish_reason", response.speech[0].text)
        self.assertNotIn("{", response.speech[0].text)
        self.assertNotIn("HTTP", response.speech[0].text)
        self.assertEqual(response.metadata["effect_execution"], "not_authorized")
        self.assertFalse(response.metadata["semantic_fallback"])

    def test_cognitive_failure_metadata_is_recorded_as_experience_error(self) -> None:
        assistant = bare_voice_assistant()
        response = assistant._cognitive_core_exception_safe_response(
            "你好。",
            failure_stage="user_meaning_interpretation",
            failure_class="InterpretationUnavailableError",
            failure_error="invalid deep interpretation",
        )
        captured: dict[str, Any] = {}

        assistant._prepared_interaction_response_for_record = MethodType(
            lambda self, response, *, session_id, confirmed_request_ids: response,
            assistant,
        )
        assistant._record_experience = MethodType(
            lambda self, **kwargs: captured.update(kwargs),
            assistant,
        )
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )

        record_execution_experience_safely(
            response=response,
            execution=CapabilityRuntimeResult(
                interaction_id=response.interaction_id,
                status="completed",
            ),
            session_id="sid-greeting",
            confirmed_request_ids=None,
            prepare_response=assistant._prepared_interaction_response_for_record,
            record_experience=assistant._record_experience,
            session_log=assistant.session_log,
        )

        self.assertEqual(response.metadata["semantic_status"], "failed")
        self.assertEqual(
            captured["errors"],
            [
                "user_meaning_interpretation:InterpretationUnavailableError: "
                "invalid deep interpretation"
            ],
        )

    def test_cognitive_core_exception_chinese_fallback_is_natural_and_fail_closed(self) -> None:
        assistant = bare_voice_assistant()

        response = assistant._cognitive_core_exception_safe_response(
            "前面有一瓶水，你帮我拿过来好吗？",
            context={},
        )

        self.assertEqual(
            response.speech[0].text,
            "我这边刚才出了点问题，没能把这件事完成。",
        )
        self.assertNotIn("执行任何操作", response.speech[0].text)
        self.assertNotIn("处理好你的请求", response.speech[0].text)
        self.assertEqual(response.metadata["effect_execution"], "not_authorized")
        self.assertFalse(response.metadata["semantic_fallback"])


    async def test_input_barge_in_does_not_cancel_body_before_routing(self) -> None:
        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.pending_audio = {0: (0, b"audio", 48000, "old-sid", None)}
        assistant.playback_delivery.playback_queue = asyncio.Queue()
        assistant.playback_delivery.next_playback_order = 4
        assistant.playback_delivery.synthesis_order = 7
        logs: list[str] = []
        aborts = 0

        class _Runtime:
            cancel_calls = 0

            async def cancel_scope(self, directive: Any) -> Any:
                self.cancel_calls += 1
                return CancellationDispatchReceipt(
                    source_turn_id=directive.source_turn_id,
                    requested_scope=directive.requested_scope,
                    effective_scope=directive.requested_scope,
                )

        async def abort_output_stream(self: VoiceAssistant) -> None:
            nonlocal aborts
            aborts += 1

        def session_log(self: VoiceAssistant, sid: str | None, message: str, *args: Any) -> None:
            logs.append(message % args)

        assistant.interaction_runtime = _Runtime()
        playback_transport_for(assistant).abort_output_stream = MethodType(
            abort_output_stream, playback_transport_for(assistant)
        )
        assistant.session_log = MethodType(session_log, assistant)
        assistant.active_interaction_task = asyncio.create_task(asyncio.sleep(60))
        synthesis_task = asyncio.create_task(asyncio.sleep(60))
        assistant.playback_delivery.active_synthesis_tasks.add(synthesis_task)
        await assistant.playback_delivery.playback_queue.put((0, 0, b"queued", 48000, "old-sid", None))

        try:
            await assistant.interrupt_output(new_session_id="new-sid")
            await asyncio.sleep(0)

            self.assertEqual(assistant.playback_delivery.playback_generation, 1)
            self.assertEqual(assistant.playback_delivery.pending_audio, {})
            self.assertTrue(assistant.playback_delivery.playback_queue.empty())
            self.assertEqual(assistant.playback_delivery.next_playback_order, 0)
            self.assertEqual(assistant.playback_delivery.synthesis_order, 0)
            self.assertEqual(aborts, 1)
            self.assertTrue(synthesis_task.cancelled())
            self.assertFalse(assistant.active_interaction_task.cancelled())
            self.assertEqual(assistant.interaction_runtime.cancel_calls, 0)
            self.assertEqual(logs, ["interrupt_previous_audio_done: playback_generation=1"])
        finally:
            assistant.active_interaction_task.cancel()
            synthesis_task.cancel()
            await asyncio.gather(
                assistant.active_interaction_task,
                synthesis_task,
                return_exceptions=True,
            )

    async def test_final_deep_thought_response_can_keep_ack_playback_queue(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        reset_calls = 0
        done_calls = 0

        async def reset_playback_ordering(self: VoiceAssistant) -> None:
            nonlocal reset_calls
            reset_calls += 1

        def session_log(self: VoiceAssistant, sid: str | None, message: str, *args: Any) -> None:
            self.sessions.log(sid, message, *args)

        def maybe_session_done(self: VoiceAssistant, sid: str | None) -> None:
            nonlocal done_calls
            done_calls += 1

        class _Runtime:
            async def submit_response(
                self,
                response: InteractionResponse,
                *,
                session_id: str | None,
                confirmed_request_ids: set[str] | None = None,
            ) -> CapabilityInteractionDispatch:
                del session_id, confirmed_request_ids
                execution = CapabilityRuntimeResult(
                    interaction_id=response.interaction_id,
                    status="completed",
                )
                return CapabilityInteractionDispatch(
                    source_response=response,
                    runtime_response=response,
                    receipt=None,
                    immediate_execution=execution,
                    preexecuted_results=[],
                    preexecuted_traces=[],
                )

            async def wait_dispatch(
                self,
                dispatch: CapabilityInteractionDispatch,
            ) -> CapabilityRuntimeResult:
                assert dispatch.immediate_execution is not None
                return dispatch.immediate_execution

        async def consume_non_cognitive(
            self: VoiceAssistant,
            dispatch: CapabilityInteractionDispatch,
            **kwargs: Any,
        ) -> CapabilityRuntimeResult:
            del kwargs
            return await self.interaction_runtime.wait_dispatch(dispatch)

        assistant.reset_playback_ordering = MethodType(reset_playback_ordering, assistant)
        assistant.session_log = MethodType(session_log, assistant)
        assistant.maybe_session_done = MethodType(maybe_session_done, assistant)
        assistant.interaction_runtime = _Runtime()
        assistant.playback_delivery.playback_generation = 0
        assistant.active_cognitive_runtime_tasks = {}
        assistant._consume_detached_non_cognitive_dispatch = MethodType(
            consume_non_cognitive, assistant
        )
        response = InteractionResponse(speech=[{"text": "Here is the plan."}])

        await assistant._dispatch_detached_interaction(
            response, session_id, confirmed_request_ids=None,
            reset_playback=False, mark_session_done=True,
        )
        await asyncio.gather(*list(assistant.active_cognitive_runtime_tasks))
        await assistant._dispatch_detached_interaction(
            response, session_id, confirmed_request_ids=None,
            reset_playback=True, mark_session_done=True,
        )
        await asyncio.gather(*list(assistant.active_cognitive_runtime_tasks))

        self.assertEqual(reset_calls, 1)
        self.assertEqual(done_calls, 2)

    async def test_session_completion_waits_for_detached_speech_delivery(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        release_delivery = asyncio.Event()
        consumer_started = asyncio.Event()

        class _Runtime:
            async def submit_response(
                self,
                response: InteractionResponse,
                *,
                session_id: str | None,
                confirmed_request_ids: set[str] | None = None,
            ) -> CapabilityInteractionDispatch:
                del session_id, confirmed_request_ids
                return CapabilityInteractionDispatch(
                    source_response=response,
                    runtime_response=response,
                    receipt=None,
                    immediate_execution=CapabilityRuntimeResult(
                        interaction_id=response.interaction_id,
                        status="completed",
                    ),
                    preexecuted_results=[],
                    preexecuted_traces=[],
                )

        async def consume_non_cognitive(
            self: VoiceAssistant,
            dispatch: CapabilityInteractionDispatch,
            **kwargs: Any,
        ) -> CapabilityRuntimeResult:
            del kwargs
            consumer_started.set()
            await release_delivery.wait()
            assert dispatch.immediate_execution is not None
            return dispatch.immediate_execution

        assistant.interaction_runtime = _Runtime()
        assistant.playback_delivery.playback_generation = 0
        assistant.active_cognitive_runtime_tasks = {}
        assistant.reset_playback_ordering = MethodType(
            lambda self: asyncio.sleep(0), assistant
        )
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: self.sessions.log(sid, message, *args),
            assistant,
        )
        assistant._consume_detached_non_cognitive_dispatch = MethodType(
            consume_non_cognitive, assistant
        )

        await assistant._dispatch_detached_interaction(
            InteractionResponse(speech=[{"text": "Here is the answer."}]),
            session_id,
            confirmed_request_ids=None,
            reset_playback=False,
            mark_session_done=True,
        )
        await consumer_started.wait()

        self.assertFalse(assistant.sessions.state[session_id]["llm_done"])
        release_delivery.set()
        await asyncio.gather(*list(assistant.active_cognitive_runtime_tasks))
        self.assertTrue(assistant.sessions.state[session_id]["llm_done"])

    async def test_nonterminal_interaction_does_not_mark_session_done(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        done_calls = 0

        def session_log(self: VoiceAssistant, sid: str | None, message: str, *args: Any) -> None:
            self.sessions.log(sid, message, *args)

        def maybe_session_done(self: VoiceAssistant, sid: str | None) -> None:
            nonlocal done_calls
            done_calls += 1

        class _Runtime:
            async def submit_response(
                self,
                response: InteractionResponse,
                *,
                session_id: str | None,
                confirmed_request_ids: set[str] | None = None,
            ) -> CapabilityInteractionDispatch:
                del session_id, confirmed_request_ids
                execution = CapabilityRuntimeResult(
                    interaction_id=response.interaction_id,
                    status="completed",
                )
                return CapabilityInteractionDispatch(
                    source_response=response, runtime_response=response, receipt=None,
                    immediate_execution=execution, preexecuted_results=[], preexecuted_traces=[],
                )

            async def wait_dispatch(
                self, dispatch: CapabilityInteractionDispatch
            ) -> CapabilityRuntimeResult:
                assert dispatch.immediate_execution is not None
                return dispatch.immediate_execution

        async def consume_non_cognitive(
            self: VoiceAssistant, dispatch: CapabilityInteractionDispatch, **kwargs: Any
        ) -> CapabilityRuntimeResult:
            del kwargs
            return await self.interaction_runtime.wait_dispatch(dispatch)

        assistant.session_log = MethodType(session_log, assistant)
        assistant.maybe_session_done = MethodType(maybe_session_done, assistant)
        assistant.interaction_runtime = _Runtime()
        assistant.playback_delivery.playback_generation = 0
        assistant.active_cognitive_runtime_tasks = {}
        assistant._consume_detached_non_cognitive_dispatch = MethodType(
            consume_non_cognitive, assistant
        )

        await assistant._dispatch_detached_interaction(
            InteractionResponse(
                capabilities=[{"capability_id": "soridormi.express_attention"}],
            ),
            session_id,
            confirmed_request_ids=None,
            reset_playback=False,
            mark_session_done=False,
        )
        await asyncio.gather(*list(assistant.active_cognitive_runtime_tasks))

        self.assertEqual(done_calls, 0)
        self.assertFalse(assistant.sessions.state[session_id]["llm_done"])

    async def test_scheduled_confirmation_without_playback_is_not_history(
        self,
    ) -> None:
        assistant = bare_voice_assistant()
        recorded: list[InteractionResponse] = []

        class _ConversationState:
            def record_interaction_response(
                self,
                sid: str | None,
                response: InteractionResponse,
                *,
                bind_planned_execution: bool = True,
            ) -> None:
                del sid, bind_planned_execution
                recorded.append(response)

        assistant.conversation_state = _ConversationState()
        assistant.session_log = lambda *args, **kwargs: None
        response = assistant._host_speech_response(
            "Please confirm.",
            style="confirm",
        )
        execution = CapabilityRuntimeResult(
            interaction_id=response.interaction_id,
            status="completed",
            results=[
                CapabilityResult(
                    request_id=response.speech[0].id,
                    capability_id="chromie.speak",
                    status="completed",
                    output={"scheduled": True},
                )
            ],
        )

        delivered = await cognitive_outcome_host.record_successfully_delivered_speech(
            assistant,
            response,
            execution,
            session_id="sid-confirmation-failed",
            log_event="test_confirmation_history",
        )

        self.assertEqual(delivered, 0)
        self.assertEqual(recorded, [])

    async def test_interaction_speech_can_wait_until_playback_starts(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        assistant.playback_delivery.order_lock = asyncio.Lock()
        assistant.playback_delivery.synthesis_order = 0
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.tts_text_chunking_enabled = True
        assistant.tts_chunk_chars = 80
        assistant.tts_min_chunk_chars = 40
        assistant.tts_flush_chars = 160

        def session_log(self: VoiceAssistant, sid: str | None, message: str, *args: Any) -> None:
            self.sessions.log(sid, message, *args)

        async def synthesize_one(
            self: VoiceAssistant,
            text: str,
            order: int,
            session_id: str | None,
            generation: int,
        ) -> None:
            del text
            await asyncio.sleep(0)
            self.host.resolve_playback_start_waiter(
                generation,
                order,
                session_id,
                started=True,
                reason="test_playback_start",
            )

        assistant.session_log = MethodType(session_log, assistant)
        playback_transport_for(assistant).synthesize_one = MethodType(
            synthesize_one, playback_transport_for(assistant)
        )

        result = await assistant._schedule_interaction_speech(
            {
                "text": "La la, walking with you.",
                "metadata": {
                    "session_id": session_id,
                    "wait_for_playback_start": True,
                    "playback_start_timeout_ms": 500,
                },
            }
        )

        self.assertTrue(result["scheduled"])
        self.assertTrue(result["playback_started"])
        self.assertEqual(result["order"], 0)
        self.assertEqual(assistant.playback_delivery.playback_start_waiters, {})

    async def test_playback_barrier_timeout_cancels_all_late_audio_chunks(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        assistant.playback_delivery.order_lock = asyncio.Lock()
        assistant.playback_delivery.synthesis_order = 0
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.cancelled_playback_orders = set()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_chunk_chars = 20
        assistant.tts_min_chunk_chars = 1
        assistant.tts_flush_chars = 160
        played: list[int] = []

        def session_log(self: VoiceAssistant, sid: str | None, message: str, *args: Any) -> None:
            self.sessions.log(sid, message, *args)

        async def synthesize_one(
            self: VoiceAssistant,
            text: str,
            order: int,
            sid: str | None,
            generation: int,
        ) -> None:
            del self, text, order, sid, generation

        async def play_audio(
            self: VoiceAssistant,
            audio: bytes,
            source_rate: int | None,
            generation: int,
            sid: str | None,
        ) -> None:
            del self, audio, source_rate, generation, sid
            played.append(1)

        assistant.session_log = MethodType(session_log, assistant)
        playback_transport_for(assistant).synthesize_one = MethodType(
            synthesize_one, playback_transport_for(assistant)
        )
        playback_transport_for(assistant).play_audio = MethodType(
            play_audio, playback_transport_for(assistant)
        )

        result = await assistant._schedule_interaction_speech(
            {
                "text": "First chunk. Second chunk. Third chunk.",
                "metadata": {
                    "session_id": session_id,
                    "wait_for_playback_start": True,
                    "playback_start_timeout_ms": 1,
                },
            }
        )
        pending = list(assistant.playback_delivery.active_synthesis_tasks)
        if pending:
            await asyncio.gather(*pending)

        self.assertFalse(result["playback_started"])
        self.assertEqual(result["cancelled_orders"], result["orders"])
        self.assertEqual(
            assistant.sessions.state[session_id]["skipped_tts"],
            len(result["orders"]),
        )

        for order in result["orders"]:
            consumed = await playback_transport_for(assistant).play_one_order(
                result["generation"],
                order,
                b"\x00\x00" * 100,
                24000,
                session_id,
            )
            self.assertTrue(consumed)
        self.assertEqual(played, [])
        self.assertEqual(assistant.playback_delivery.cancelled_playback_orders, set())

    async def test_interaction_speech_splits_long_text_into_ordered_chunks(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        assistant.playback_delivery.order_lock = asyncio.Lock()
        assistant.playback_delivery.synthesis_order = 0
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.tts_text_chunking_enabled = True
        assistant.tts_chunk_chars = 20
        assistant.tts_min_chunk_chars = 1
        assistant.tts_flush_chars = 160
        seen: list[tuple[int, str]] = []

        def session_log(self: VoiceAssistant, sid: str | None, message: str, *args: Any) -> None:
            self.sessions.log(sid, message, *args)

        async def synthesize_one(
            self: VoiceAssistant,
            text: str,
            order: int,
            session_id: str | None,
            generation: int,
        ) -> None:
            seen.append((order, text))
            if order == 0:
                self.host.resolve_playback_start_waiter(
                    generation,
                    order,
                    session_id,
                    started=True,
                    reason="test_playback_start",
                )
            await asyncio.sleep(0)

        assistant.session_log = MethodType(session_log, assistant)
        playback_transport_for(assistant).synthesize_one = MethodType(
            synthesize_one, playback_transport_for(assistant)
        )

        result = await assistant._schedule_interaction_speech(
            {
                "text": "First chunk. Second chunk. Third chunk.",
                "metadata": {
                    "session_id": session_id,
                    "wait_for_playback_start": True,
                    "playback_start_timeout_ms": 500,
                },
            }
        )
        pending = list(assistant.playback_delivery.active_synthesis_tasks)
        if pending:
            await asyncio.gather(*pending)

        self.assertTrue(result["scheduled"])
        self.assertTrue(result["playback_started"])
        self.assertEqual(result["chunks"], 3)
        self.assertEqual(result["orders"], [0, 1, 2])
        self.assertEqual(
            seen,
            [
                (0, "First chunk."),
                (1, "Second chunk."),
                (2, "Third chunk."),
            ],
        )

    async def test_interaction_speech_registers_delivered_turn_evidence(self) -> None:
        assistant = bare_voice_assistant()
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.turn_speech_events = {}
        assistant.playback_delivery.turn_speech_event_by_playback_key = {}
        assistant.normalize_tts_candidate = MethodType(
            lambda self, text: " ".join(str(text).strip().split()),
            assistant,
        )
        assistant.session_log = MethodType(
            lambda self, sid, message, *args: None,
            assistant,
        )

        async def schedule(
            self: VoiceAssistant,
            text: str,
            session_id: str | None,
        ) -> dict[str, Any]:
            self.playback_delivery.playback_start_waiters[
                self.playback_start_key(4, 9, session_id)
            ] = asyncio.get_running_loop().create_future()
            return {
                "scheduled": True,
                "generation": 4,
                "order": 9,
                "orders": [9],
                "chunks": 1,
            }

        assistant.schedule_tts_text = MethodType(schedule, assistant)
        result = await assistant._schedule_interaction_speech(
            {
                "text": "The Moon reflects sunlight.",
                "metadata": {
                    "session_id": "sid-final",
                    "turn_id": "turn-final",
                    "phase": "final",
                    "speech_act": "result",
                    "delivery_role": "response",
                    "commitment_state": "completed",
                    "source_goal_ids": ["goal-moon"],
                    "canonical_plan_id": "plan-moon",
                    "canonical_plan_fingerprint": "fingerprint-moon",
                    "claims": ["result"],
                    "must_not_claim_completion": False,
                },
            }
        )

        self.assertIsNotNone(result.get("speech_event_id"))
        self.assertEqual(assistant._delivered_turn_speech_events("sid-final"), [])
        assistant.resolve_playback_start_waiter(
            4,
            9,
            "sid-final",
            started=True,
            reason="playback_start",
        )
        self.assertEqual(assistant._delivered_turn_speech_events("sid-final"), [])
        assistant.playback_delivery.complete_turn_speech_order(generation=4, order=9, session_id="sid-final", completed=True, reason="completed")
        delivered = assistant._delivered_turn_speech_events("sid-final")
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0]["text"], "The Moon reflects sunlight.")
        self.assertEqual(delivered[0]["stage"], "final")
        self.assertEqual(delivered[0]["purpose"], "result")
        self.assertEqual(delivered[0]["commitment"], "completed")
        self.assertEqual(delivered[0]["turn_id"], "turn-final")
        self.assertEqual(delivered[0]["source_goal_ids"], ["goal-moon"])
        self.assertEqual(delivered[0]["canonical_plan_id"], "plan-moon")
        self.assertEqual(
            delivered[0]["canonical_plan_fingerprint"],
            "fingerprint-moon",
        )
        self.assertEqual(delivered[0]["claims"], ["result"])
        self.assertFalse(delivered[0]["must_not_claim_completion"])

    async def test_single_tts_worker_pipelines_next_chunk_during_playback(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        assistant.playback_delivery.order_lock = asyncio.Lock()
        assistant.playback_delivery.synthesis_order = 0
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_queue = asyncio.Queue()
        assistant.playback_delivery.playback_task = None
        assistant.playback_delivery.pending_audio = {}
        assistant.playback_delivery.next_playback_order = 0
        assistant.playback_delivery.synthesis_semaphore = asyncio.Semaphore(1)
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 40
        assistant.tts_chunk_chars = 80
        assistant.tts_min_chunk_chars = 40
        assistant.tts_flush_chars = 160
        assistant.tts_url = "ws://tts"
        assistant.speaker_id = "default"
        assistant.tts_ws_retries = 1
        assistant.tts_ws_retry_delay_ms = 0
        assistant.default_tts_rate = 44100
        assistant.output_rate = 44100
        assistant.is_playing_audio = False
        assistant.save_audio_enabled = False

        events: list[tuple[str, int]] = []
        first_playback_started = asyncio.Event()
        second_request_started = asyncio.Event()

        def session_log(
            self: VoiceAssistant,
            sid: str | None,
            message: str,
            *args: Any,
        ) -> None:
            self.sessions.log(sid, message, *args)

        def maybe_session_done(self: VoiceAssistant, sid: str | None) -> None:
            self.sessions.maybe_done(sid)

        def save_audio(
            self: VoiceAssistant,
            data: bytes,
            prefix: str,
            session_id: str | None = None,
        ) -> None:
            del self, data, prefix, session_id

        async def play_audio(
            self: VoiceAssistant,
            audio_bytes: bytes,
            source_rate: int | None,
            generation: int,
            sid: str | None,
        ) -> None:
            del audio_bytes, source_rate, generation, sid
            order = self.host.playback_delivery.next_playback_order
            events.append(("playback_start", order))
            if order == 0:
                first_playback_started.set()
                await asyncio.wait_for(second_request_started.wait(), timeout=1.0)
            await asyncio.sleep(0)
            events.append(("playback_end", order))

        class _FakeTtsWebSocket:
            def __init__(self) -> None:
                self._messages: list[str | bytes] = []

            async def send(self, payload: str) -> None:
                data = json.loads(payload)
                order = int(str(data["request_id"]).rsplit("-", 1)[-1])
                events.append(("tts_request", order))
                if order == 1:
                    second_request_started.set()
                self._messages = [
                    json.dumps({"type": "start", "sample_rate": 44100}),
                    b"\x00\x00" * 441,
                    json.dumps({"type": "end"}),
                ]

            def __aiter__(self) -> "_FakeTtsWebSocket":
                return self

            async def __anext__(self) -> str | bytes:
                if not self._messages:
                    raise StopAsyncIteration
                await asyncio.sleep(0)
                return self._messages.pop(0)

        class _FakeConnect:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                del args, kwargs
                self.ws = _FakeTtsWebSocket()

            async def __aenter__(self) -> _FakeTtsWebSocket:
                return self.ws

            async def __aexit__(
                self,
                exc_type: type[BaseException] | None,
                exc: BaseException | None,
                tb: object | None,
            ) -> None:
                del exc_type, exc, tb

        original_connect = getattr(playback_transport_module.websockets, "connect", None)
        playback_transport_module.websockets.connect = _FakeConnect  # type: ignore[attr-defined]
        assistant.session_log = MethodType(session_log, assistant)
        assistant.maybe_session_done = MethodType(maybe_session_done, assistant)
        assistant.save_audio = MethodType(save_audio, assistant)
        playback_transport_for(assistant).play_audio = MethodType(
            play_audio, playback_transport_for(assistant)
        )

        try:
            scheduled = await assistant.schedule_tts_text(
                "Okay. I will explain the next safe step.",
                session_id,
            )
            await asyncio.wait_for(first_playback_started.wait(), timeout=1.0)
            await asyncio.wait_for(second_request_started.wait(), timeout=1.0)
            pending = list(assistant.playback_delivery.active_synthesis_tasks)
            if pending:
                await asyncio.gather(*pending)
            await assistant.playback_delivery.playback_queue.put((None, None, None, None, None, None))
            if assistant.playback_delivery.playback_task is not None:
                await asyncio.wait_for(assistant.playback_delivery.playback_task, timeout=1.0)
        finally:
            if original_connect is None:
                delattr(playback_transport_module.websockets, "connect")
            else:
                playback_transport_module.websockets.connect = original_connect

        self.assertTrue(scheduled["scheduled"])
        self.assertEqual(scheduled["chunks"], 2)
        self.assertLess(
            events.index(("tts_request", 1)),
            events.index(("playback_end", 0)),
        )

    async def test_provider_pcm_starts_playback_before_stream_end(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_queue = asyncio.Queue()
        assistant.playback_delivery.playback_task = None
        assistant.playback_delivery.pending_audio = {}
        assistant.playback_delivery.next_playback_order = 0
        assistant.playback_delivery.synthesis_semaphore = asyncio.Semaphore(1)
        assistant.tts_url = "ws://tts"
        assistant.speaker_id = "default"
        assistant.tts_ws_retries = 1
        assistant.tts_ws_retry_delay_ms = 0
        assistant.default_tts_rate = 24000
        assistant.output_rate = 24000
        assistant.is_playing_audio = False
        assistant.save_audio_enabled = False

        playback_started = asyncio.Event()
        provider_allowed_to_end = asyncio.Event()
        played_chunks: list[bytes] = []

        def session_log(
            self: VoiceAssistant,
            sid: str | None,
            message: str,
            *args: Any,
        ) -> None:
            self.sessions.log(sid, message, *args)

        def maybe_session_done(self: VoiceAssistant, sid: str | None) -> None:
            self.sessions.maybe_done(sid)

        def save_audio(
            self: VoiceAssistant,
            data: bytes,
            prefix: str,
            session_id: str | None = None,
        ) -> None:
            del self, data, prefix, session_id

        async def play_audio(
            self: VoiceAssistant,
            audio_bytes: bytes,
            source_rate: int | None,
            generation: int,
            sid: str | None,
        ) -> None:
            del self, source_rate, generation, sid
            played_chunks.append(audio_bytes)
            playback_started.set()
            provider_allowed_to_end.set()

        class _StreamingTtsWebSocket:
            def __init__(self) -> None:
                self._index = 0

            async def send(self, payload: str) -> None:
                del payload

            def __aiter__(self) -> "_StreamingTtsWebSocket":
                return self

            async def __anext__(self) -> str | bytes:
                self._index += 1
                if self._index == 1:
                    return json.dumps({"type": "start", "sample_rate": 24000})
                if self._index == 2:
                    return b"\x01\x00" * 240
                if self._index == 3:
                    await asyncio.wait_for(provider_allowed_to_end.wait(), timeout=1.0)
                    return b"\x02\x00" * 240
                if self._index == 4:
                    return json.dumps({"type": "end"})
                raise StopAsyncIteration

        class _FakeConnect:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                del args, kwargs
                self.ws = _StreamingTtsWebSocket()

            async def __aenter__(self) -> _StreamingTtsWebSocket:
                return self.ws

            async def __aexit__(
                self,
                exc_type: type[BaseException] | None,
                exc: BaseException | None,
                tb: object | None,
            ) -> None:
                del exc_type, exc, tb

        original_connect = getattr(playback_transport_module.websockets, "connect", None)
        playback_transport_module.websockets.connect = _FakeConnect  # type: ignore[attr-defined]
        assistant.session_log = MethodType(session_log, assistant)
        assistant.maybe_session_done = MethodType(maybe_session_done, assistant)
        assistant.save_audio = MethodType(save_audio, assistant)
        playback_transport_for(assistant).play_audio = MethodType(
            play_audio, playback_transport_for(assistant)
        )

        assistant.ensure_playback_worker()
        synthesis = asyncio.create_task(
            playback_transport_for(assistant).synthesize_one(
                "Stream this sentence.", 0, session_id, 0
            )
        )
        try:
            await asyncio.wait_for(playback_started.wait(), timeout=1.0)
            self.assertFalse(synthesis.done())
            await asyncio.wait_for(synthesis, timeout=1.0)
            await assistant.playback_delivery.playback_queue.put((None, None, None, None, None, None))
            if assistant.playback_delivery.playback_task is not None:
                await asyncio.wait_for(assistant.playback_delivery.playback_task, timeout=1.0)
        finally:
            if original_connect is None:
                delattr(playback_transport_module.websockets, "connect")
            else:
                playback_transport_module.websockets.connect = original_connect

        self.assertEqual(len(played_chunks), 2)
        self.assertEqual(
            assistant.sessions.state[session_id]["played_tts"],
            1,
        )

    async def test_provider_error_before_pcm_uses_bounded_websocket_retry(self) -> None:
        assistant = bare_voice_assistant()
        assistant.sessions = SessionTracker(enabled=True)
        session_id = assistant.sessions.create()
        assistant.playback_delivery.playback_generation = 0
        assistant.playback_delivery.playback_start_waiters = {}
        assistant.playback_delivery.active_synthesis_tasks = set()
        assistant.playback_delivery.playback_queue = asyncio.Queue()
        assistant.playback_delivery.playback_task = None
        assistant.playback_delivery.pending_audio = {}
        assistant.playback_delivery.next_playback_order = 0
        assistant.playback_delivery.synthesis_semaphore = asyncio.Semaphore(1)
        assistant.tts_url = "ws://tts"
        assistant.speaker_id = "default"
        assistant.tts_ws_retries = 2
        assistant.tts_ws_retry_delay_ms = 0
        assistant.default_tts_rate = 24000
        assistant.output_rate = 24000
        assistant.save_audio_enabled = False

        attempts = 0

        class _RetryTtsWebSocket:
            def __init__(self, attempt: int) -> None:
                self._messages: list[str | bytes] = (
                    [json.dumps({"type": "error", "message": "stale worker"})]
                    if attempt == 1
                    else [
                        json.dumps({"type": "start", "sample_rate": 24000}),
                        b"\x01\x00" * 240,
                        json.dumps({"type": "end"}),
                    ]
                )

            async def send(self, payload: str) -> None:
                del payload

            def __aiter__(self) -> "_RetryTtsWebSocket":
                return self

            async def __anext__(self) -> str | bytes:
                if not self._messages:
                    raise StopAsyncIteration
                return self._messages.pop(0)

        class _FakeConnect:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                nonlocal attempts
                del args, kwargs
                attempts += 1
                self.ws = _RetryTtsWebSocket(attempts)

            async def __aenter__(self) -> _RetryTtsWebSocket:
                return self.ws

            async def __aexit__(
                self,
                exc_type: type[BaseException] | None,
                exc: BaseException | None,
                tb: object | None,
            ) -> None:
                del exc_type, exc, tb

        original_connect = getattr(playback_transport_module.websockets, "connect", None)
        playback_transport_module.websockets.connect = _FakeConnect  # type: ignore[attr-defined]
        try:
            await playback_transport_for(assistant).synthesize_one(
                "Retry this sentence.", 0, session_id, 0
            )
        finally:
            if original_connect is None:
                delattr(playback_transport_module.websockets, "connect")
            else:
                playback_transport_module.websockets.connect = original_connect

        self.assertEqual(attempts, 2)
        self.assertEqual(assistant.playback_delivery.playback_queue.qsize(), 1)

    async def test_tts_splitter_groups_tiny_fragments_without_swallowing_long_chunk(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_chunk_chars = 80
        assistant.tts_min_chunk_chars = 40
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "Too fast. Walking normally. "
            "La la, tiny steps and circuits bright, I am walking through the light."
        )

        self.assertEqual(
            chunks,
            [
                "Too fast.",
                "Walking normally. La la, tiny steps and circuits bright, I am walking through the light.",
            ],
        )

    def test_tts_splitter_preserves_fast_first_section(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 40
        assistant.tts_chunk_chars = 80
        assistant.tts_min_chunk_chars = 40
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "Okay. I will check the route, then I will explain the next safe step."
        )

        self.assertEqual(
            chunks,
            [
                "Okay.",
                "I will check the route, then I will explain the next safe step.",
            ],
        )

    def test_tts_splitter_allows_tiny_complete_first_sentence(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 8
        assistant.tts_chunk_chars = 40
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "Hello. I am doing well and ready to help."
        )

        self.assertEqual(
            chunks,
            [
                "Hello.",
                "I am doing well and ready to help.",
            ],
        )

    def test_tts_splitter_keeps_sentences_intact_below_service_limit(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 40
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            'I apologize, but your input "Yeah, so you guys" is incomplete. '
            "Could you please provide a full request or question so I can assist you?"
        )

        self.assertEqual(
            chunks,
            [
                'I apologize, but your input "Yeah, so you guys" is incomplete.',
                "Could you please provide a full request or question so I can assist you?",
            ],
        )

    def test_tts_splitter_does_not_split_ready_sentence_by_length(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 40
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "Hello! I am functioning correctly and ready to assist you. "
            "How can I help you today?"
        )

        self.assertEqual(
            chunks,
            [
                "Hello!",
                "I am functioning correctly and ready to assist you.",
                "How can I help you today?",
            ],
        )

    def test_tts_splitter_keeps_substantial_followup_sentences_separate(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 120
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "Hello! I am doing well, thank you for asking. "
            "I am ready to help you with whatever you need."
        )

        self.assertEqual(
            chunks,
            [
                "Hello!",
                "I am doing well, thank you for asking.",
                "I am ready to help you with whatever you need.",
            ],
        )

    def test_tts_splitter_uses_clause_boundaries_for_long_sentence(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 120
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "I can help you practice English, check simple ideas, plan small tasks, "
            "and keep you company while we work."
        )

        self.assertEqual(
            chunks,
            [
                "I can help you practice English,",
                "check simple ideas, plan small tasks,",
                "and keep you company while we work.",
            ],
        )

    def test_tts_splitter_splits_chinese_sentences_without_spaces(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 40
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(assistant, "你好。我可以帮你。")

        self.assertEqual(chunks, ["你好。", "我可以帮你。"])

    def test_tts_splitter_chunks_long_chinese_weather_reply_for_earlier_audio(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 120
        assistant.tts_cjk_chunk_chars = 36
        assistant.tts_min_chunk_chars = 20
        assistant.tts_cjk_min_chunk_chars = 8
        assistant.tts_flush_chars = 160
        assistant.tts_max_text_chars = 220

        text = (
            "北京今天雷雨伴冰雹，当前约31℃，最高31℃、最低25℃，"
            "体感约37℃，降水概率最高约100%，风速约5公里每小时。"
        )
        chunks = tts_text.split_tts_text(assistant, text)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 36 for chunk in chunks))
        self.assertEqual("".join(chunks), text)

    def test_tts_splitter_keeps_compact_chinese_weather_answer_in_one_request(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 16
        assistant.tts_chunk_chars = 120
        assistant.tts_cjk_chunk_chars = 36
        assistant.tts_min_chunk_chars = 20
        assistant.tts_cjk_min_chunk_chars = 8
        assistant.tts_flush_chars = 160
        assistant.tts_max_text_chars = 220

        text = "很热，重庆现在约37℃，体感42℃，最高39℃。"

        self.assertEqual(tts_text.split_tts_text(assistant, text), [text])

    def test_failure_speech_contract_rejects_incomplete_sentence(self) -> None:
        assistant = bare_voice_assistant()
        assistant.normalize_tts_candidate = MethodType(
            lambda self, text: " ".join(str(text).strip().split()),
            assistant,
        )
        assistant.is_valid_tts_text = MethodType(
            lambda self, text: bool(str(text).strip()),
            assistant,
        )

        with self.assertRaisesRegex(RuntimeError, "incomplete sentence"):
            assistant._validate_spoken_text_contract(
                "I understood what you need, but I couldn't get it ready this",
                purpose="cognitive failure response",
                max_chars=72,
                one_sentence=True,
                require_terminal_punctuation=True,
                language="en-US",
            )

    def test_tts_splitter_does_not_make_tiny_fragment_without_sentence_boundary(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 8
        assistant.tts_chunk_chars = 40
        assistant.tts_min_chunk_chars = 20
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "I am doing well and ready to help."
        )

        self.assertEqual(chunks, ["I am doing well and ready to help."])

    def test_tts_splitter_does_not_split_one_medium_sentence_for_first_chunk(self) -> None:
        assistant = bare_voice_assistant()
        assistant.tts_text_chunking_enabled = True
        assistant.tts_first_chunk_chars = 40
        assistant.tts_chunk_chars = 80
        assistant.tts_min_chunk_chars = 40
        assistant.tts_flush_chars = 160

        chunks = tts_text.split_tts_text(
            assistant,
            "I will explain the route carefully without creating another section."
        )

        self.assertEqual(
            chunks,
            ["I will explain the route carefully without creating another section."],
        )


if __name__ == "__main__":
    unittest.main()


class SpeechIdentitySubmissionTests(unittest.IsolatedAsyncioTestCase):
    def make_assistant(self):
        assistant = bare_voice_assistant()
        assistant.session_log = lambda *args, **kwargs: None
        assistant.normalize_tts_candidate = lambda text: " ".join(text.split())
        calls = []
        async def schedule(text, sid):
            order = len(calls)
            calls.append((text, sid))
            await asyncio.sleep(0)
            return {"scheduled": True, "generation": 1, "order": order, "orders": [order], "chunks": 1}
        assistant.schedule_tts_text = schedule
        return assistant, calls

    @staticmethod
    def args(activity="activity-a", text="Okay.", turn="turn"):
        return {"text": text, "metadata": {"session_id": "sid", "turn_id": turn, "communicative_activity_ids": [activity]}}

    async def test_concurrent_same_activity_only_schedules_once(self):
        assistant, calls = self.make_assistant()
        first, second = await asyncio.gather(assistant._schedule_interaction_speech(self.args()),
            assistant._schedule_interaction_speech(self.args()))
        self.assertEqual(len(calls), 1)
        self.assertEqual(first["orders"], second["orders"])
        self.assertEqual(first["speech_event_id"], second["speech_event_id"])

    async def test_same_words_with_distinct_activity_or_turn_are_not_removed(self):
        assistant, calls = self.make_assistant()
        for args in (self.args(), self.args(activity="activity-b"), self.args(turn="turn-2")):
            await assistant._schedule_interaction_speech(args)
        self.assertEqual(len(calls), 3)
        self.assertEqual([text for text, sid in calls], ["Okay."] * 3)

    async def test_same_activity_with_changed_text_rejects_before_synthesis(self):
        assistant, calls = self.make_assistant()
        await assistant._schedule_interaction_speech(self.args())
        with self.assertRaisesRegex(ValueError, "wording"):
            await assistant._schedule_interaction_speech(self.args(text="Cancel that."))
        self.assertEqual(len(calls), 1)

    async def test_failed_activity_wording_cannot_change_before_retry(self):
        assistant, calls = self.make_assistant()
        await assistant._schedule_interaction_speech(self.args())
        assistant.playback_delivery.complete_turn_speech_order(generation=1, order=0,
            session_id="sid", completed=False, reason="failed")
        with self.assertRaisesRegex(ValueError, "wording"):
            await assistant._schedule_interaction_speech(self.args(text="Cancel that."))
        self.assertEqual(len(calls), 1)
        await assistant._schedule_interaction_speech(self.args())
        self.assertEqual(len(calls), 2)

    async def test_interrupted_activity_is_not_automatically_replayed(self):
        assistant, calls = self.make_assistant()
        await assistant._schedule_interaction_speech(self.args())
        lifecycle = assistant.playback_delivery
        lifecycle.update_turn_speech_event_for_playback(generation=1, order=0,
            session_id="sid", started=True, reason="started")
        lifecycle.complete_turn_speech_order(generation=1, order=0,
            session_id="sid", completed=False, reason="interrupted")
        result = await assistant._schedule_interaction_speech(self.args())
        self.assertTrue(result["reused"])
        self.assertEqual(result["status"], "playback_interrupted")
        self.assertEqual(len(calls), 1)

    async def test_completed_activity_reuses_delivery_after_transport_invalidation(self):
        assistant, calls = self.make_assistant()
        playback = assistant.playback_delivery
        playback.playback_generation = 1
        args = self.args()
        await assistant._schedule_interaction_speech(args)
        playback.complete_turn_speech_order(
            generation=1, order=0, session_id="sid", completed=True, reason="playback_completed",
        )
        playback.begin_new_generation()

        args["metadata"]["wait_for_voice_release"] = True
        reused = await assistant._schedule_interaction_speech(args)
        self.assertTrue(reused["reused"])
        self.assertTrue(reused["voice_released"])
        self.assertEqual(len(calls), 1)

    async def test_detached_playback_preserves_original_speech_owner(self):
        assistant, calls = self.make_assistant()
        args = self.args()
        args["metadata"].update(session_id=None, origin_session_id="sid")
        result = await assistant._schedule_interaction_speech(args)
        waiter = asyncio.create_task(assistant.playback_delivery.wait_for_speech_completion("sid", result))
        await asyncio.sleep(0)
        self.assertFalse(waiter.done())
        assistant.playback_delivery.complete_turn_speech_order(generation=1, order=0,
            session_id=None, completed=True, reason="completed")
        self.assertTrue(await waiter)
        repeated = await assistant._schedule_interaction_speech(args)
        self.assertTrue(repeated["reused"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(assistant._delivered_turn_speech_events("sid")), 1)
