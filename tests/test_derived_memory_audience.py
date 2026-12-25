"""Trace synthetic, restricted text through real writers and two local prompt builders.

The Host and resolvers run offline with scripted model replies and synthetic
outcomes. A Goal-free observation has its own audience on the existing state.
Run with --runxfail to see the six unresolved disclosure failures.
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


async def _observe(state, audience, revision, *, propose_interest=False):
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
        if propose_interest:
            reply["self_memory_candidates"] = [{
                "kind": "interest", "text": INTEREST, "subject_refs": ["self:chromie"],
                "source_refs": request.source_refs,
            }]
        model = FakeOllama(reply)
        result = await SocialCognitionResolver(model, EmptyCatalog()).resolve(request)
        prompts["social_cognition"] = model.prompt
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
    first = await _observe(state, [OWNER], 1, propose_interest=True)
    assert all(FACT in prompt and INTEREST not in prompt for prompt in first.values())
    return state, INTEREST


async def _reflection():
    host, sid, response, execution = episode()[:4]
    state = host.conversation_state
    _record_source(state, sid)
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


class DerivedTextInBothPrompts(AssertionError):
    """Only the reproduced two-prompt exposure is an expected failure."""


restricted = pytest.mark.xfail(
    strict=True, raises=DerivedTextInBothPrompts,
    reason="Goal-free recall loses the source audience of a derived Memory entry",
)


@pytest.mark.asyncio
@pytest.mark.parametrize("writer", [_interest, _reflection], ids=["self-context", "reflection"])
@pytest.mark.parametrize("audience", [
    pytest.param([OWNER], id="owner"),
    pytest.param([], id="unknown", marks=restricted),
    pytest.param([GUEST], id="guest", marks=restricted),
    pytest.param([OWNER, GUEST], id="mixed", marks=restricted),
])
async def test_goal_free_derivation_respects_original_audience(writer, audience):
    state, derived = await writer()
    [entry] = [e for e in state._memory_store.snapshot() if e["text"] == derived]
    assert entry["persistence_policy"] == "ephemeral"
    prompts = await _observe(state, audience, 2)
    owner_only = audience == [OWNER]
    assert all((FACT in prompt) == owner_only for prompt in prompts.values())
    visible = [role for role, prompt in prompts.items() if derived in prompt]
    if not owner_only and visible == list(prompts):
        raise DerivedTextInBothPrompts(
            f"{entry['kind']} scope={entry['disclosure_scope']} grant={entry['audience_refs']} "
            f"audience={audience} original withheld, derived visible in {visible}"
        )
    assert visible == (list(prompts) if owner_only else [])
