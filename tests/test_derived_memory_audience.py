"""Trace synthetic, restricted text through real writers and two local prompt builders.

The Host and resolvers run offline with scripted model replies and synthetic
outcomes. A Goal-free observation has its own audience on the existing state.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from agent.app.cognitive_activation import CognitiveActivationResolver
from agent.app.reflection import ReflectionResolver
from agent.app.social_cognition import SocialCognitionResolver
from orchestrator.runtime.cognitive_runtime import CognitiveRuntimePolicy
from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory import MemoryEntry, inherited_memory_audience
from orchestrator.runtime.situation import (
    derive_situation_revision_opportunity,
    resolve_goal_free_situation_response,
)
from tests.model_fakes import FakeOllama
from tests.test_reflection_host_handoff import episode
from tests.test_situational_cognition import EmptyCatalog, activation_for, goal_free_observation
from tests.voice_assistant_test_support import bare_voice_assistant

OWNER = "person:owner"
GUEST = "person:guest"
FACT = "My workshop is in Indigo Annex 72."
INTEREST = "Explore the owner's Indigo Annex 72 workshop."
LESSON = "Check access to the owner's Indigo Annex 72 workshop before retrying."


def _record_source(state, sid):
    state.speaker_person_refs = [OWNER]
    state.record_personal_fact(sid=sid, key="workshop", text=FACT)
    [source] = [e for e in state.session_memory()["active_memory"]["entries"] if e["text"] == FACT]
    assert source["disclosure_scope"] == "shared_with_audience"
    assert source["audience_refs"] == [OWNER]


async def _observe(state, audience, revision, *, interest=None, reset_during_call=False):
    observation = goal_free_observation(revision=revision, audience_refs=audience)
    opportunity = derive_situation_revision_opportunity(observation)
    assert opportunity is not None
    prompts = {}

    async def activate(_session, *, request, **kwargs):
        model = FakeOllama(activation_for(request, "social_cognition").model_dump(mode="json"))
        result = await CognitiveActivationResolver(model).resolve(request)
        prompts["activation"] = model.prompt
        return result

    async def social(_session, *, request, **kwargs):
        reply = {"disposition": "silence", "activities": [], "reason_summary": "No speech needed."}
        if interest:
            reply["self_memory_candidates"] = [{
                "kind": "interest", "text": interest, "subject_refs": ["self:chromie"],
                "source_refs": request.source_refs,
            }]
        model = FakeOllama(reply)
        result = await SocialCognitionResolver(model, EmptyCatalog()).resolve(request)
        prompts["social_cognition"] = model.prompt
        if reset_during_call:
            state.start_new_conversation(reason="idle")
        return result

    host = bare_voice_assistant()
    host.conversation_state = state
    host.agent_client = SimpleNamespace(resolve_cognitive_activation=activate, resolve_social_cognition=social)
    host.cognitive_runtime_policy = CognitiveRuntimePolicy(mode="apply", planner_timeout_ms=3000)
    host.cognitive_runtime = SimpleNamespace(interaction_ledger=None)
    host.sessions = SimpleNamespace(current_sid=None)
    host.mind = SimpleNamespace(context=dict)
    host.session_log = lambda *_args, **_kwargs: None
    host.get_http_session = lambda: asyncio.sleep(0, result=object())
    result = await resolve_goal_free_situation_response(
        host, observation=observation, opportunity=opportunity, session_id=None, language="en",
    )
    assert result is None
    assert list(prompts) == ["activation", "social_cognition"]
    return prompts


async def _interest():
    state = ConversationStateManager()
    _record_source(state, "owner-turn")
    first = await _observe(state, [OWNER], 1, interest=INTEREST)
    assert all(FACT in prompt and INTEREST not in prompt for prompt in first.values())
    return state, INTEREST


async def _reflection(*, known_speaker=True):
    host, sid, response, execution = episode()[:4]
    state = host.conversation_state
    if known_speaker:
        _record_source(state, sid)
    else:
        state.speaker_person_refs = []
    # Reflection sees the owner's original turn, not a lookup of the profile.
    response.metadata["user_turn_envelope"]["normalized_input"]["text"] += " " + FACT
    model = FakeOllama({
        "actions": ["propose_memory"],
        "memory_candidates": [{"scope": "session", "kind": "experience", "text": LESSON}],
    })

    async def reflect(_session, *, request, **kwargs):
        return await ReflectionResolver(model).resolve(request)

    host.agent_client.resolve_reflection = reflect
    await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4, provider_status=None,
    )
    await asyncio.gather(*host.active_cognitive_runtime_tasks)
    assert model.calls == 1 and FACT in model.prompt and LESSON not in model.prompt
    assert any(row["memory_promoted"] for row in response.metadata["reflection_state_results"])
    return state, LESSON


@pytest.mark.asyncio
@pytest.mark.parametrize("writer", [_interest, _reflection], ids=["self-context", "reflection"])
@pytest.mark.parametrize("audience", [
    pytest.param([OWNER], id="owner"),
    pytest.param([], id="unknown"),
    pytest.param([GUEST], id="guest"),
    pytest.param([OWNER, GUEST], id="mixed"),
])
async def test_goal_free_derivation_respects_original_audience(writer, audience):
    state, derived = await writer()
    [entry] = [e for e in state._memory_store.snapshot() if e["text"] == derived]
    assert entry["persistence_policy"] == "ephemeral"
    prompts = await _observe(state, audience, 2)
    owner_only = audience == [OWNER]
    assert all((FACT in prompt) == owner_only for prompt in prompts.values())
    assert all((derived in prompt) == owner_only for prompt in prompts.values())
    assert entry["disclosure_scope"] == "shared_with_audience"
    assert entry["audience_refs"] == [OWNER]


@pytest.mark.asyncio
async def test_interest_inherits_intersection_of_selected_sources_across_derivations():
    state = ConversationStateManager(max_memory_entries=2)
    friend = "person:friend"
    for text, grant in (("Shared workshop.", [OWNER, friend, GUEST]), (FACT, [friend, OWNER])):
        state._memory_store.add(MemoryEntry(
            scope="session", kind="fact", text=text, subject_refs=[OWNER],
            disclosure_scope="shared_with_audience", audience_refs=grant,
        ))
    first = await _observe(state, [OWNER], 1, interest=INTEREST)
    assert all(FACT in prompt and "Shared workshop." in prompt for prompt in first.values())
    # Exercise a second derivation after normal queue eviction. Only the
    # interest can convey the original restrictions to the next proposal.
    state._memory_store.add(MemoryEntry(scope="session", kind="note", text="A sunny day."))
    second = "Sketch the workshop."
    again = await _observe(state, [friend], 2, interest=second)
    for prompt in again.values():
        assert INTEREST in prompt and FACT not in prompt and "Shared workshop." not in prompt
    for audience, visible in (([OWNER, friend], True), ([GUEST], False), ([], False)):
        prompts = await _observe(state, audience, 3)
        assert all((second in prompt) == visible for prompt in prompts.values())


@pytest.mark.asyncio
async def test_unrelated_hidden_fact_does_not_restrict_an_independent_interest():
    state = ConversationStateManager()
    _record_source(state, "owner-turn")
    drawing = "Try drawing a blue sky."
    first = await _observe(state, [GUEST], 1, interest=drawing)
    assert all(FACT not in prompt for prompt in first.values())
    later = await _observe(state, [], 2)
    assert all(drawing in prompt and FACT not in prompt for prompt in later.values())


@pytest.mark.asyncio
async def test_unknown_speaker_does_not_create_a_public_lesson():
    state, derived = await _reflection(known_speaker=False)
    [entry] = [e for e in state._memory_store.snapshot() if e["text"] == derived]
    assert entry["disclosure_scope"] == "unknown"
    for audience in ([], [OWNER], [GUEST]):
        prompts = await _observe(state, audience, 2)
        assert all(derived not in prompt for prompt in prompts.values())


@pytest.mark.asyncio
async def test_late_interest_is_discarded_after_conversation_reset():
    state = ConversationStateManager()
    _record_source(state, "owner-turn")
    first = await _observe(state, [OWNER], 1, interest=INTEREST, reset_during_call=True)
    assert all(FACT in prompt for prompt in first.values())
    assert state._memory_store.snapshot() == []


@pytest.mark.parametrize("other", [
    {"disclosure_scope": "private"},
    {"disclosure_scope": "unknown"},
    {"disclosure_scope": "shared_with_audience", "audience_refs": [GUEST]},
    {"disclosure_scope": "shared_with_audience", "audience_refs": [OWNER, ""]},
])
def test_no_common_grant_cannot_become_unrestricted_self_context(other):
    owner_only = {"disclosure_scope": "shared_with_audience", "audience_refs": [OWNER]}
    grant = inherited_memory_audience([owner_only, other, {"disclosure_scope": "public"}])
    assert grant == frozenset()
    state = ConversationStateManager()
    state.record_cognitive_self_context(
        [{"kind": "interest", "text": INTEREST, "disclosure_scope": "public", "audience_refs": [GUEST]}],
        source_audience=grant,
    )
    assert not state._memory_store.snapshot()
