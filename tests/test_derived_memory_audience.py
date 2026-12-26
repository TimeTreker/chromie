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
from agent.app.remote_disclosure import disclose_request_context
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


async def _observe(
    state, audience, revision, *, interest=None, reset_during_call=False, during_social=None,
    model_factory=FakeOllama, disclosure="full",
):
    observation = goal_free_observation(revision=revision, audience_refs=audience)
    prompts = {}

    async def activate(_session, *, request, **kwargs):
        request = disclose_request_context(request, policy=disclosure, purpose="cognitive_activation")
        model = model_factory(activation_for(request, "social_cognition").model_dump(mode="json"))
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
        model = model_factory(reply)
        result = await SocialCognitionResolver(model, EmptyCatalog(), disclosure=disclosure).resolve(request)
        prompts["social_cognition"] = model.prompt
        if reset_during_call:
            state.start_new_conversation(reason="idle")
        if during_social:
            assert during_social()
        return result

    await _run_observation(state, observation, activate, social)
    assert list(prompts) == ["activation", "social_cognition"]
    return prompts


async def _run_observation(state, observation, activate, social, *, mind=None):
    opportunity = derive_situation_revision_opportunity(observation)
    assert opportunity is not None
    host = bare_voice_assistant()
    host.conversation_state = state
    host.agent_client = SimpleNamespace(resolve_cognitive_activation=activate, resolve_social_cognition=social)
    host.cognitive_runtime_policy = CognitiveRuntimePolicy(mode="apply", planner_timeout_ms=3000)
    host.cognitive_runtime = SimpleNamespace(interaction_ledger=None)
    host.sessions = SimpleNamespace(current_sid=None)
    host.mind = mind if mind is not None else SimpleNamespace(context=dict)
    host.session_log = lambda *_args, **_kwargs: None
    host.get_http_session = lambda: asyncio.sleep(0, result=object())
    result = await resolve_goal_free_situation_response(
        host, observation=observation, opportunity=opportunity, session_id=None, language="en",
    )
    assert result is None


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


def _change(state, *, key="workshop", replacement=None, edit_sid="withdraw"):
    from shared.chromie_contracts.social_cognition import SocialPersonalFact

    [source] = [e for e in state.session_memory()["active_memory"]["entries"] if e.get("key") == key]
    words = replacement or "Please withdraw that fact."
    state.record_user_turn(edit_sid, words)
    write = state.personal_fact_writer(edit_sid, state.conversation_id, {source["id"]: source})
    assert write is not None
    return write(SocialPersonalFact(
        stated=replacement is not None, update="correct" if replacement else "withdraw",
        target_id=source["id"], text=replacement, source_quote=words, source_responsibility_refs=["r1"],
    ))


@pytest.mark.asyncio
@pytest.mark.parametrize("writer", [_interest, _reflection], ids=["self-context", "reflection"])
@pytest.mark.parametrize("replacement", [None, "My workshop is now in York."])
async def test_fact_change_retires_derivative_and_later_paraphrase(writer, replacement):
    state, derived = await writer()
    paraphrase = "Draw that workshop entrance."
    independent = "Practice perspective using a cube."
    first = await _observe(state, [OWNER], 2, interest=paraphrase)
    assert all(derived in prompt for prompt in first.values())
    state.record_cognitive_self_context([{
        "kind": "interest", "text": independent, "source_refs": ["drawing-exercise"],
    }], sid="drawing-lesson")
    assert _change(state, replacement=replacement)
    rows = state._memory_store.snapshot()
    assert all(e["text"] not in (FACT, derived, paraphrase) for e in rows)
    after = await _observe(state, [OWNER], 3)
    for prompt in after.values():
        assert all(text not in prompt for text in (FACT, derived, paraphrase))
        assert independent in prompt
        assert (replacement or "withdrew") in prompt


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["withdraw", "correct", "replace", "forget", "clear"])
@pytest.mark.parametrize("external", [False, True])
async def test_profile_change_retires_working_copy_on_first_read(tmp_path, operation, external):
    def manager():
        state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile")
        state.speaker_person_refs = [OWNER]
        return state

    state = manager()
    _record_source(state, "owner-turn")
    await _observe(state, [OWNER], 1, interest=INTEREST)
    assert INTEREST in state.session_memory()["memory_summary"]
    assert INTEREST not in (tmp_path / "profile").read_text()
    edit = manager() if external else state
    if operation in ("correct", "withdraw"):
        assert _change(edit, replacement="I work in York." if operation == "correct" else None)
    elif operation == "replace":
        edit.record_personal_fact(sid="next", key="workshop", text="I work in York.")
    elif operation == "clear":
        assert edit.clear_durable_memory() == 1
    else:
        assert edit.forget_durable_memory(key="workshop") == 1
    assert INTEREST not in state.session_memory()["memory_summary"]
    assert not any(row["text"] == INTEREST for row in state._memory_store.snapshot())
    after = await _observe(state, [OWNER], 2)
    assert all(FACT not in prompt and INTEREST not in prompt for prompt in after.values())


@pytest.mark.asyncio
async def test_failed_withdrawal_preserves_source_and_derivative(tmp_path, monkeypatch):
    state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile")
    _record_source(state, "owner-turn")
    await _observe(state, [OWNER], 1, interest=INTEREST)

    def fail():
        raise OSError("disk unavailable")

    monkeypatch.setattr(state._durable_memory, "persist", fail)
    with pytest.raises(OSError, match="disk unavailable"):
        _change(state)
    after = await _observe(state, [OWNER], 2)
    assert all(FACT in prompt and INTEREST in prompt for prompt in after.values())


@pytest.mark.asyncio
@pytest.mark.parametrize("first", ["left", "right"])
async def test_independent_support_survives_until_last_source_is_withdrawn(first):
    # Two evidence-bound episodes independently reached the same lesson.
    # Their source IDs and lifetimes must remain separable after deduplication.
    state = ConversationStateManager()
    state.speaker_person_refs = [OWNER]
    lesson = "Practice drawing the horizon."
    for name in ("left", "right"):
        state.record_personal_fact(sid=name, key=name, text=f"Private study {name}.")
        state.apply_semantic_task_operations_atomically([{
            "operation_id": "create-" + name, "operation": "create",
            "goal": {"goal_id": name, "description": "Draw.", "source_text": "Draw."},
        }], sid=name, user_text="Draw.")
        task = state._task_context_by_goal_id(name)
        task["evidence_summary"] = {"execution_outcome": {
            "outcome_id": "result-" + name, "turn_id": "turn-" + name, "status": "failed",
        }}
        result = state.apply_reflection_resolution({
            "opportunity_id": "reflect-" + name, "goal_ids": [name],
            "evidence_refs": ["result-" + name], "reason_codes": ["failed"],
            "actions": ["propose_memory"],
            "memory_candidates": [{"scope": "session", "kind": "calibration", "text": lesson}],
        }, sid=name)
        assert result[0]["memory_promoted"] == 1
    assert len([row for row in state._memory_store.snapshot() if row["text"] == lesson]) == 1
    assert _change(state, key=first)
    other = "right" if first == "left" else "left"
    [kept] = [row for row in state._memory_store.snapshot() if row["text"] == lesson]
    assert kept["source_sids"] == [other]
    assert kept["source_turn_ids"] == ["turn-" + other]
    owner = await _observe(state, [OWNER], 2)
    guest = await _observe(state, [GUEST], 3)
    assert all(lesson in prompt for prompt in owner.values())
    assert all(lesson not in prompt for prompt in guest.values())
    assert _change(state, key=other, edit_sid="withdraw-second")
    assert lesson not in state.session_memory()["memory_summary"]


@pytest.mark.asyncio
async def test_stale_interest_cannot_restore_withdrawn_fact():
    state = ConversationStateManager()
    _record_source(state, "owner-turn")
    await _observe(state, [OWNER], 1, interest=INTEREST, during_social=lambda: _change(state))
    assert not any(row["text"] == INTEREST for row in state._memory_store.snapshot())


@pytest.mark.asyncio
@pytest.mark.parametrize("when", ["planning", "reflection"])
async def test_stale_reflection_cannot_restore_withdrawn_fact(when):
    host, sid, response, execution = episode()[:4]
    state = host.conversation_state
    _record_source(state, sid)
    response.metadata["user_turn_envelope"]["normalized_input"]["text"] += " " + FACT
    model = FakeOllama({
        "actions": ["propose_memory"],
        "memory_candidates": [{"scope": "session", "kind": "experience", "text": LESSON}],
    })

    async def plan(**kwargs):
        if when == "planning":
            assert _change(state)

    async def reflect(_session, *, request, **kwargs):
        reply = await ReflectionResolver(model).resolve(request)
        assert _change(state)
        return reply

    host._plan_evidence_bound_capability_result_response = plan
    host.agent_client.resolve_reflection = reflect
    await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4, provider_status=None,
    )
    await asyncio.gather(*host.active_cognitive_runtime_tasks)
    assert model.calls == (when == "reflection")
    assert "reflection_state_results" not in response.metadata
    assert "withdrew" in state.session_memory()["memory_summary"]
    assert not any(row["text"] == LESSON for row in state._memory_store.snapshot())


@pytest.mark.asyncio
async def test_withdrawing_one_of_two_inputs_retires_joint_support_only():
    state = ConversationStateManager()
    _record_source(state, "private")
    state.record_personal_fact(sid="other", key="drawing", text="I use pencil.")
    both = await _observe(state, [OWNER], 1, interest=INTEREST)
    assert all(FACT in prompt and "I use pencil." in prompt for prompt in both.values())
    assert _change(state)
    after = await _observe(state, [OWNER], 2)
    assert all("I use pencil." in p and INTEREST not in p for p in after.values())


@pytest.mark.asyncio
async def test_later_derivative_keeps_independent_evidence_and_retires_with_last_source():
    state = ConversationStateManager()
    state.speaker_person_refs = [OWNER]
    shared = "Practice drawing straight lines."
    next_step = "Try a perspective study."
    for sid in ("first", "second"):
        state.record_cognitive_self_context(
            [{"kind": "interest", "text": shared, "source_refs": ["observation-" + sid]}],
            sid=sid, source_audience=frozenset([OWNER]),
        )
    first = await _observe(state, [OWNER], 1, interest=next_step)
    assert all(shared in p for p in first.values())
    # The facts from these turns arrive after the two independent observations.
    for sid in ("first", "second"):
        state.record_personal_fact(sid=sid, key=sid, text="Workshop " + sid)
    assert _change(state, key="first")
    [kept] = [e for e in state._memory_store.snapshot() if e["text"] == shared]
    assert kept["source_ref_ids"] == ["observation-second"]
    assert kept["source_sids"] == ["second"]
    after = await _observe(state, [OWNER], 2)
    assert all(shared in p and next_step in p and "observation-first" not in p for p in after.values())
    assert _change(state, key="second", edit_sid="last-change")
    assert all(e["text"] not in (shared, next_step) for e in state._memory_store.snapshot())


@pytest.mark.asyncio
async def test_profile_withdrawal_reaches_descendant_after_intermediate_eviction(tmp_path):
    state = ConversationStateManager(
        durable_memory_enabled=True, durable_memory_path=tmp_path / "profile", max_memory_entries=1,
    )
    _record_source(state, "owner-turn")
    await _observe(state, [OWNER], 1, interest=INTEREST)
    await _observe(state, [OWNER], 2, interest="Draw its roof.")
    assert [e["text"] for e in state._memory_store.snapshot()] == ["Draw its roof."]
    assert state.forget_durable_memory(key="workshop") == 1
    assert not state._memory_store.snapshot()


@pytest.mark.asyncio
async def test_source_expiry_limits_later_interest_even_after_queue_eviction():
    from orchestrator.runtime.memory import now_ms

    state = ConversationStateManager(max_memory_entries=1)
    expiry = now_ms() + 60000
    state._memory_store.add(MemoryEntry(
        scope="session", kind="fact", text=FACT, disclosure_scope="shared_with_audience",
        subject_refs=[OWNER], audience_refs=[OWNER], expires_ms=expiry,
    ))
    await _observe(state, [OWNER], 1, interest=INTEREST)
    [interest] = state._memory_store.snapshot()
    assert interest["text"] == INTEREST and interest["expires_ms"] == expiry
    state._memory_store.prune_expired(now=expiry + 1)
    assert state._memory_store.snapshot() == []


@pytest.mark.asyncio
async def test_another_person_forgetting_the_same_key_keeps_owner_derivative(tmp_path):
    profile = tmp_path / "profile"
    state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=profile)
    other = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=profile)
    other.speaker_person_refs = [GUEST]
    other.record_personal_fact(sid="same-sid", key="workshop", text="Different workshop.")
    _record_source(state, "same-sid")
    await _observe(state, [OWNER], 1, interest=INTEREST)
    assert other.forget_durable_memory(key="workshop") == 1
    after = await _observe(state, [OWNER], 2)
    assert all(FACT in p and INTEREST in p for p in after.values())


@pytest.mark.asyncio
async def test_external_forget_during_social_call_blocks_late_write(tmp_path):
    profile = tmp_path / "profile"
    state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=profile)
    other = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=profile)
    other.speaker_person_refs = [OWNER]
    _record_source(state, "owner-turn")
    await _observe(state, [OWNER], 1, interest=INTEREST,
                   during_social=lambda: other.forget_durable_memory(key="workshop"))
    assert not state._memory_store.snapshot()


@pytest.mark.asyncio
async def test_repeated_claim_cannot_become_its_own_independent_support():
    state, text = await _interest()
    await _observe(state, [OWNER], 2, interest=text)
    assert _change(state)
    assert not any(row["text"] == text for row in state._memory_store.snapshot())


def test_private_relationship_proposal_is_retired_with_its_source():
    state = ConversationStateManager()
    _record_source(state, "owner-turn")
    support = []
    state.activated_memory_context(audience_refs=[OWNER], capture_support=support)
    [experience] = state.record_cognitive_relational_experience([{
        "text": "A visit to Indigo Annex 72.", "subject_refs": [OWNER], "source_refs": ["arrival"],
    }], support=tuple(support))
    assert experience["disclosure_scope"] == "private"
    assert _change(state)
    assert not any(row["id"] == experience["id"] for row in state._memory_store.snapshot())


@pytest.mark.asyncio
async def test_missing_authority_cannot_invalidate_supported_derivatives(tmp_path):
    state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile")
    _record_source(state, "owner-turn")
    await _observe(state, [OWNER], 1, interest=INTEREST)
    state.speaker_person_refs = []
    assert state.clear_durable_memory() == 0
    assert state.forget_durable_memory(key="workshop") == 0
    after = await _observe(state, [OWNER], 2)
    assert all(FACT in p and INTEREST in p for p in after.values())


@pytest.mark.asyncio
@pytest.mark.parametrize("independent", [False, True])
async def test_turn_support_survives_task_eviction_before_fact_admission(independent):
    state = ConversationStateManager(max_memory_entries=2)
    state.speaker_person_refs = [OWNER]
    technique = "Use a ruler to draw straight lines."
    exercise = "Practice drawing lines with a ruler."
    task = {"task_context_patch": {"goal": technique}}
    state.record_user_turn("source", FACT + " " + technique, metadata=task)
    if independent:
        state.record_user_turn("lesson", technique, metadata=task)
    before = await _observe(state, [OWNER], 1, interest=exercise)
    assert all(technique in prompt for prompt in before.values())
    # A delayed personal fact from that turn displaces the original task copy.
    state.record_personal_fact(sid="source", key="workshop", text=FACT)
    assert [row["kind"] for row in state._memory_store.snapshot()] == ["interest", "fact"]
    assert _change(state)
    after = await _observe(state, [OWNER], 2)
    for prompt in after.values():
        assert FACT not in prompt
        assert (exercise in prompt) == independent
