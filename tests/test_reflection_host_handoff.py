"""Real aggregate closure and owned Reflection lifecycle with controlled model waits."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from agent.app.reflection import ReflectionResolver
from orchestrator.runtime.capability_runtime import CapabilityRuntimeResult
from orchestrator.runtime.mind import MindManager
from orchestrator.runtime.shutdown_lifecycle import shutdown_voice_assistant
from shared.chromie_contracts.interaction import CapabilityResult
from shared.chromie_contracts.execution_outcome import ExecutionOutcomeBundle
from shared.chromie_contracts.reflection import ReflectionResolution
from tests.test_cognitive_turn_loop_closure import (
    CognitiveTurnLoopClosureTests, _Runtime, _plan, _response,
)
from orchestrator.runtime import cognitive_outcome_host


def episode(timeout_ms=125000, perspective='Curiosity deserves patient attention.'):
    plan = _plan(); response = _response(plan)
    execution = CapabilityRuntimeResult(interaction_id=response.interaction_id, status='failed', results=[
        CapabilityResult(request_id='request-first', capability_id='chromie.test.first',
                         provider_id='test.provider', status='failed', reason_code='provider_failed'),
        CapabilityResult(request_id='request-second', capability_id='chromie.test.second',
                         provider_id='test.provider', status='completed', output={'user_summary': 'Second completed.'}),
    ])
    host, sid, _ = CognitiveTurnLoopClosureTests()._assistant(_Runtime(execution), response)
    host.cognitive_runtime_policy = SimpleNamespace(deliberative_timeout_ms=timeout_ms)
    mind = MindManager().context()
    mind['worldview']['household_perspectives'] = [perspective]
    mind['private_session_payload'] = 'PRIVATE_MARKER_MUST_NOT_TRANSFER'
    host.mind = SimpleNamespace(context=lambda: mind)
    started, release, exited = asyncio.Event(), asyncio.Event(), asyncio.Event()
    requests, planner_calls, ordering = [], [], []

    async def reflect(session, *, request, **kwargs):
        requests.append(request); ordering.append('reflection_started'); started.set()
        try:
            await release.wait()
            return ReflectionResolution(opportunity_id=request.opportunity.opportunity_id,
                goal_ids=request.opportunity.goal_ids, evidence_refs=request.opportunity.evidence_refs,
                reason_codes=request.opportunity.reason_codes, actions=['replan'],
                reason_summary='Recorded diagnostic proposal, never a second result review.')
        finally:
            exited.set()

    async def session():
        return None

    async def result_planner(**kwargs):
        ordering.append('planner_started'); planner_calls.append(kwargs)
        ordering.append('planner_finished'); return None

    host.agent_client = SimpleNamespace(resolve_reflection=reflect)
    host.get_http_session = session
    host._outcome_response_is_stale = lambda **kwargs: False
    host._plan_evidence_bound_capability_result_response = result_planner
    return host, sid, response, execution, started, release, exited, requests, planner_calls, ordering


async def start_episode(values):
    host, sid, response, execution, started, *_ = values
    result = await asyncio.wait_for(host._close_cognitive_execution(response=response,
        execution=execution, session_id=sid, generation=4, provider_status=None), 2)
    await asyncio.wait_for(started.wait(), 2)
    assert result == 'planner_reentry_unavailable'
    return list(host.active_cognitive_runtime_tasks)


@pytest.mark.parametrize('perspective', ['Curiosity deserves patient attention.', 'Consider how choices affect others.'])
def test_ready_result_precedes_blocked_reflection_and_mind_crosses_real_request(perspective):
    async def run():
        values = episode(perspective=perspective)
        host, _, response, _, _, release, _, requests, planner_calls, ordering = values
        tasks = await start_episode(values)
        assert ordering == ['planner_started', 'planner_finished', 'reflection_started']
        assert len(planner_calls) == 1 and not tasks[0].done()
        request = requests[0]
        assert perspective in str(request.context['mind'])
        assert 'PRIVATE_MARKER' not in str(request.context['mind'])
        prompt = ReflectionResolver(None)._prompt(request, request.opportunity)
        assert perspective in prompt
        assert 'worldview/values JSON:\nnull' not in prompt
        state = host.conversation_state
        cognitive_outcome_host.schedule_outcome_reflection(host, response=response, plan=_plan(),
            origin=(state, state.conversation_id, state.resolved_speaker(), state.memory_withdrawal_revision),
            bundle=ExecutionOutcomeBundle.model_validate(request.context['execution_outcome_bundle']),
            opportunities=[request.opportunity], session_id=values[1], generation=4)
        await asyncio.sleep(0)
        assert len(requests) == 1 and len(host.active_cognitive_runtime_tasks) == 1
        release.set(); await asyncio.gather(*tasks); await asyncio.sleep(0)
        assert len(planner_calls) == 1
        assert not host.active_cognitive_runtime_tasks
        assert response.metadata['reflection_state_results']
        assert all(not row['applied'] for row in response.metadata['reflection_state_results'])
        assert 'reflection_advisories' not in str(planner_calls)
    asyncio.run(run())


@pytest.mark.asyncio
@pytest.mark.parametrize("proposal", ["none", "lesson", "missing_action", "unrequested_correction"])
async def test_reflection_applies_only_a_complete_proposal_after_result_planning(proposal):
    """A candidate alone cannot authorize a write. Invalid advice rejects the whole reply."""
    from pydantic import ValidationError
    from tests.model_fakes import FakeOllama

    host, sid, response, execution, *_, planner_calls, ordering = episode()
    state = host.conversation_state
    state.speaker_person_refs = ["person:owner"]
    lesson = "For this exercise, matching pairs use blue and different pairs use green."
    report = "Check failed." if proposal == "none" else f"Check failed. {lesson}"
    execution.results[0].output = {"user_summary": report}
    raw: dict[str, object] = {
        "actions": ["propose_memory"] if proposal in ("lesson", "unrequested_correction") else [],
        "memory_candidates": [] if proposal == "none" else [{"text": lesson}],
    }
    if proposal == "unrequested_correction":
        raw.update(actions=["propose_memory", "clarify"], correction_text="I will use this convention.")
    model = FakeOllama(raw)
    rejected = []

    async def reflect(session, *, request, **kwargs):
        ordering.append("reflection_started")
        try:
            return await ReflectionResolver(model).resolve(request)
        except ValidationError as exc:
            rejected.extend(error["msg"] for error in exc.errors())
            raise

    host.agent_client.resolve_reflection = reflect
    result = await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4, provider_status=None,
    )
    await asyncio.wait_for(asyncio.gather(*host.active_cognitive_runtime_tasks), 2)

    assert result == "planner_reentry_unavailable"
    assert ordering == ["planner_started", "planner_finished", "reflection_started"]
    assert model.calls == len(planner_calls) == 1
    assert (lesson in model.prompt) == (proposal != "none")
    entries = [entry for entry in state._memory_store.entries() if entry.kind == "experience"]
    if proposal in ("missing_action", "unrequested_correction"):
        [reason] = rejected
        required = "propose_memory" if proposal == "missing_action" else "correct_user"
        assert required in reason
        assert "reflection_resolutions" not in response.metadata
        assert "reflection_state_results" not in response.metadata
        assert not entries
        return

    assert not rejected
    [applied] = response.metadata["reflection_state_results"]
    assert applied["goal_id"] == "goal-first"
    assert applied["memory_promoted"] == len(entries) == int(proposal == "lesson")
    if entries:
        [entry] = entries
        assert entry.text == lesson
        assert entry.audience_refs == ["person:owner"]
        assert entry.persistence_policy == "ephemeral" and entry.expires_ms


@pytest.mark.asyncio
async def test_result_planning_cannot_rebind_reflection_to_a_new_speaker():
    host, sid, response, execution, _, release, _, requests, *_ = episode()
    state = host.conversation_state
    state.speaker_person_refs = ["person:owner"]
    release.set()

    async def plan(**kwargs):
        state.speaker_person_refs = ["person:guest"]

    host._plan_evidence_bound_capability_result_response = plan
    result = await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4, provider_status=None,
    )
    await asyncio.gather(*host.active_cognitive_runtime_tasks)
    assert result == "planner_reentry_unavailable"
    assert response.metadata["cognitive_opportunities"]
    assert not requests
    assert "reflection_state_results" not in response.metadata


@pytest.mark.parametrize('ending', ['cancel', 'timeout', 'shutdown', 'stale', 'speaker', 'manager', 'terminal'])
def test_background_reflection_expires_drains_and_cannot_reopen_goal(ending):
    async def run():
        values = episode(timeout_ms=30 if ending == 'timeout' else 125000)
        host, _, response, _, _, release, exited, requests, planner_calls, _ = values
        tasks = await start_episode(values)
        goal = host.conversation_state._task_context_by_goal_id(requests[0].opportunity.goal_ids[0])
        if ending == 'cancel':
            for task in tasks: task.cancel()
        elif ending == 'shutdown':
            host.sessions = None
            host.playback_delivery.playback_start_waiters = {}
            async def close_output(): return None
            await shutdown_voice_assistant(host, close_output_stream=close_output)
        elif ending == 'stale':
            host.playback_delivery.playback_generation += 1; release.set()
        elif ending == 'speaker':
            host.conversation_state.speaker_person_refs = ['person:guest']
            release.set()
        elif ending == 'manager':
            from copy import copy
            host.conversation_state = copy(host.conversation_state)
            release.set()
        elif ending == 'terminal':
            host.conversation_state._set_goal_responsibility_status(goal, 'satisfied', source='trusted_delivery')
            release.set()
        await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 2)
        await asyncio.sleep(0)
        assert exited.is_set() and not host.active_cognitive_runtime_tasks
        assert len(planner_calls) == 1
        if ending == 'terminal':
            assert host.conversation_state._goal_responsibility_status(goal) == 'satisfied'
            assert response.metadata['reflection_state_results'][0]['rejected_actions'] == ['replan']
        else:
            assert 'reflection_state_results' not in response.metadata
    asyncio.run(run())


def test_an_error_planning_the_result_is_told_not_silent():
    """Owner 2026-10-15: any error after Work gives at least one operational notice."""
    async def run():
        values = episode()
        host, sid, response, execution = values[:4]
        delivered = []

        async def failing_result(**kwargs):
            raise RuntimeError('result planning failed')

        async def deliver(final_response, *, session_id):
            delivered.append(final_response); return 'applied'

        host._plan_evidence_bound_capability_result_response = failing_result
        host._apply_planner_reentry_response = deliver
        result = await asyncio.wait_for(host._close_cognitive_execution(response=response,
            execution=execution, session_id=sid, generation=4, provider_status=None), 2)
        assert result == 'applied'
        [notice] = delivered
        assert [item.text for item in notice.speech] == ["I ran into a problem and couldn't complete that."]
        assert notice.metadata['semantic_failure_stage'] == 'cognitive_outcome_response'
    asyncio.run(run())


@pytest.mark.asyncio
@pytest.mark.parametrize("sibling_pending", [False, True])
@pytest.mark.parametrize("overlapping_turn", [False, True])
async def test_rejected_terminal_decision_not_replayed_by_closure(sibling_pending, overlapping_turn):
    plan = _plan()
    response = _response(plan)
    execution = CapabilityRuntimeResult(
        interaction_id=response.interaction_id, status="completed",
        results=[
            CapabilityResult(
                request_id=f"request-{name}", capability_id=f"chromie.test.{name}",
                provider_id="test.provider", status="completed",
                output={"user_summary": f"{name} completed."},
            )
            for name in ("first", "second")
        ],
    )
    host, sid, recorder = CognitiveTurnLoopClosureTests()._assistant(_Runtime(execution), response)
    closure = cognitive_outcome_host.cognitive_turn_closure_adapter(host)
    reported, succeeded = execution.results
    failed_evidence = closure.build_terminal_evidence(response=response, result=reported, session_id=sid)
    sibling_evidence = closure.build_terminal_evidence(response=response, result=succeeded, session_id=sid)
    assert failed_evidence is not None and sibling_evidence is not None
    if not sibling_pending:
        response.metadata["incremental_planner_reentry_evidence_ids"] = [sibling_evidence.evidence_id]
    planner_calls = []
    deliveries = []

    async def reenter(**kwargs):
        refs = kwargs["evidence_refs"]
        planner_calls.append(refs)
        if failed_evidence.evidence_id in refs:
            raise ValueError("Rejected decision")
        assert refs == [sibling_evidence.evidence_id]
        return host._host_speech_response("The second result is ready.", style="brief")

    async def deliver(final_response, *, session_id):
        assert session_id == sid
        deliveries.append(final_response)
        return "speech_runtime_completed"

    host._planner_state_reentry_response = reenter
    host._apply_planner_reentry_response = deliver
    await host._reenter_cognition_for_terminal_capability(
        response=response, result=reported, session_id=sid, generation=4,
    )
    if overlapping_turn:
        new_sid = host.sessions.create()
        host.sessions.state[new_sid]["done_logged"] = True
        host.playback_delivery.playback_generation += 1
    result = await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4,
        provider_status=None,
    )
    assert result == "speech_runtime_completed"
    assert planner_calls == [[failed_evidence.evidence_id]] + (
        [[sibling_evidence.evidence_id]] if sibling_pending else []
    )
    assert len(deliveries) == 1 + int(sibling_pending)
    notice = deliveries[0]
    assert notice.metadata["semantic_failure_stage"] == "fast_planner_evidence_reentry"
    assert notice.metadata["semantic_failure_class"] == "ValueError"
    assert not notice.capabilities
    assert [item.text for item in notice.speech] == ["I ran into a problem and couldn't complete that."]
    assert len(recorder.outcomes) == 1
    if overlapping_turn:
        assert all(item.metadata["deferred_outcome_delivery"]["origin_session_id"] == sid for item in deliveries)
