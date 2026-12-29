"""Personal Mind continuity and learning controls.

Only tests supply decisions, retention grants and the temporary file.

Exercise real Memory projection, conversation boundaries, disclosure and prompt
builders. There is no production Life Context writer or autonomous choice here.
"""
from __future__ import annotations

import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal
from uuid import uuid4

import pytest

from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory import MemoryEntry, MemoryStore, now_ms
from shared.chromie_runtime.atomic_files import atomic_write_json

BOOK = "book:city"
SKETCHES = ["sketch:1", "sketch:2", "sketch:3"]
PROGRESS = "Three city sketches completed using two-point perspective"
SELF = "self:chromie"
GUEST = "person:guest"


@dataclass(frozen=True)
class Decision:
    source: str
    direction: Literal["continue", "paused", "dropped"]
    replaces: str | None = None
    subject: str = BOOK
    valid_until_ms: float | None = None
    retain_until_ms: float | None = None
    requires: tuple[str, ...] = ()

    @property
    def text(self):
        return f"{self.subject} / {self.direction}"


START = Decision("choice:original", "continue")
PAUSE = Decision("choice:pause", "paused", replaces=START.source)
RESUME = Decision("choice:resume", "continue", replaces=PAUSE.source)


def _entry(kind, text, sources, *, key=BOOK, expires_ms=None):
    return MemoryEntry(
        scope="session", kind=kind, key=key, text=text, expires_ms=expires_ms,
        subject_refs=[SELF], source_ref_ids=sources,
        disclosure_scope="shared_with_audience", audience_refs=[SELF],
    )


def _read(path, *, withdraw=None, as_of=None):
    """Apply retention before use. A retired head cannot become a fresh start."""
    data = json.loads(path.read_text(encoding="utf-8"))
    store = MemoryStore()
    store.replace(MemoryEntry(**row) for row in data["entries"])
    store.prune_expired(now=as_of)
    if withdraw is not None:
        _retire(store, withdraw)
    retained = store.snapshot()
    if len(retained) != len(data["entries"]):
        remaining = {row["id"] for row in retained}
        for row in data["entries"]:
            if row["kind"] == "choice" and row["id"] not in remaining:
                # Block delayed predecessors without keeping the withdrawn source ID.
                data["heads"][row["key"]] = uuid4().hex
                data["valid_until"].pop(row["key"], None)
        data["entries"] = retained
        atomic_write_json(path, data, mode=0o600)
    return data


def _retire(store, source):
    ids = {e.id for e in store.entries() if source in e.source_ref_ids and e.kind == "choice"}
    for identity in ids:
        store.remove(entry_id=identity)


def _save(path: Path, decision: Decision | MemoryEntry | None):
    """Only a test-supplied Decision has a grant. Even a past choice row is evidence only."""
    if decision is not None and not isinstance(decision, Decision):
        return False
    store = MemoryStore()
    if path.exists():
        data = _read(path)
        store.replace(MemoryEntry(**row) for row in data["entries"])
    else:
        data = {"heads": {}, "valid_until": {}}
        store.add(_entry("experience", PROGRESS, SKETCHES))
    if decision is not None:
        key = decision.subject
        if not decision.source or decision.replaces != data["heads"].get(key):
            return False
        if decision.retain_until_ms is not None and decision.retain_until_ms <= now_ms():
            return False
        store.add(_entry("choice", decision.text, [decision.source, *decision.requires], key=key,
                         expires_ms=decision.retain_until_ms))
        data["heads"][key] = decision.source
        data["valid_until"][key] = decision.valid_until_ms
    data["entries"] = store.snapshot()
    atomic_write_json(path, data, mode=0o600)
    return True


def _restore(path: Path, state: ConversationStateManager, as_of=None):
    now = now_ms() if as_of is None else as_of
    data = _read(path, as_of=now)
    state._memory_store.replace(
        MemoryEntry(**row) for row in data["entries"]
        if row["kind"] != "choice" or (until := data["valid_until"][row["key"]]) is None or now < until
    )


def _fresh(path, as_of=None):
    state = ConversationStateManager()
    assert not state.durable_memory_enabled and not state.task_store_enabled
    assert not state._memory_store.entries()
    _restore(path, state, as_of)
    return state


def _choices(state, cue):
    result = state.activated_memory_context(activation_texts=[cue], audience_refs=[SELF])
    entries = result["entries"]
    [progress] = [row for row in entries if row["kind"] == "experience"]
    assert progress["text"] == PROGRESS and progress["source_ref_ids"] == SKETCHES
    assert all(row["kind"] in {"experience", "choice"} for row in entries)
    return sorted((row["key"], row["text"], row["source_ref_ids"]) for row in entries if row["kind"] == "choice")


def _revisit(path: Path, as_of=None):
    state = _fresh(path, as_of)
    choices = _choices(state, "city sketch")
    assert _choices(state, "a different topic") == choices
    assert not state.activated_memory_context(audience_refs=[])["entries"]
    assert not state.active_goal_snapshots()
    state.start_new_conversation(reason="explicit_new_session")
    assert not state.activated_memory_context(audience_refs=[SELF])["entries"]
    _restore(path, state, as_of)
    assert _choices(state, SKETCHES[0]) == choices
    assert not state.active_goal_snapshots()
    return choices


def _expected(*decisions):
    return sorted((d.subject, d.text, [d.source, *d.requires]) for d in decisions if d is not None)


def _check_across_restart(path: Path, *decisions, as_of=None):
    expected = _expected(*decisions)
    assert _revisit(path, as_of) == expected
    with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as pool:
        assert pool.submit(_revisit, path, as_of).result(timeout=30) == expected


def test_a_explicit_continuation_survives_restart(tmp_path):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    _check_across_restart(path, START)


def test_b_pause_survives_rediscovery_and_restart(tmp_path):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    assert _save(path, PAUSE)
    assert not _save(path, START)
    _check_across_restart(path, PAUSE)


@pytest.mark.parametrize("prior", [None, START], ids=["undecided", "continuing"])
def test_c_no_time_is_not_a_decision(tmp_path, prior):
    path = tmp_path / "sketches.json"
    assert _save(path, prior)
    busy = _entry("situation", "No time today", ["calendar:busy"])
    state = _fresh(path)
    state._memory_store.add(busy)
    assert busy.text in state.activated_memory_context(audience_refs=[SELF])["summary"]
    assert not _save(path, busy)
    state.start_new_conversation(reason="idle")
    assert not state._memory_store.entries()
    _check_across_restart(path, prior)


def test_d_delayed_record_cannot_replace_a_later_decision(tmp_path):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    [old] = [row for row in _fresh(path)._memory_store.entries() if row.kind == "choice"]
    assert _save(path, PAUSE)
    _check_across_restart(path, PAUSE)
    before = path.read_bytes()
    assert not _save(path, replace(START, source="choice:late", replaces=START.source))
    assert not _save(path, old)
    assert path.read_bytes() == before
    _check_across_restart(path, PAUSE)


def test_e_explicit_resume_supersedes_pause_even_if_the_pause_arrives_late(tmp_path):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    assert _save(path, PAUSE)
    assert _revisit(path) == _expected(PAUSE)
    assert _save(path, RESUME)
    assert not _save(path, PAUSE)
    _check_across_restart(path, RESUME)


@pytest.mark.parametrize("deadline", ["valid_until_ms", "retain_until_ms"])
def test_f_applicability_and_permission_to_retain_expire_independently(tmp_path, deadline):
    path = tmp_path / "sketches.json"
    end = now_ms() + 30 * 24 * 3600 * 1000
    pause = replace(PAUSE, **{deadline: end})
    assert _save(path, START)
    assert _save(path, pause)
    assert _revisit(path, end - 1) == _expected(PAUSE)
    assert _revisit(path, end) == []
    keep_history = deadline == "valid_until_ms"
    assert (PAUSE.source in path.read_text()) == keep_history
    assert (PAUSE.text in path.read_text()) == keep_history
    assert not _save(path, START)
    assert not _save(path, PAUSE)
    if not keep_history:
        assert not _save(path, RESUME)
    _check_across_restart(path, as_of=end)


async def _prompts(path, audience, *, replacement=False, disclosure="full"):
    from tests.model_fakes import FakeOllama, ScriptedOllama
    from tests.test_derived_memory_audience import _observe

    def scripted(reply):
        return ScriptedOllama([reply])

    state = _fresh(path)
    prompts = await _observe(state, audience, 1, model_factory=scripted if replacement else FakeOllama,
                             disclosure=disclosure)
    assert not state.active_goal_snapshots()
    return prompts


@pytest.mark.asyncio
@pytest.mark.parametrize("prior", [None, START, PAUSE], ids=["unknown", "continuing", "paused"])
async def test_g_equivalent_replacement_receives_the_same_choice_or_uncertainty(tmp_path, prior):
    path = tmp_path / "sketches.json"
    assert _save(path, START if prior else None)
    if prior == PAUSE:
        assert _save(path, PAUSE)
    original = await _prompts(path, [SELF])
    _check_across_restart(path, prior)
    replacement = await _prompts(path, [SELF], replacement=True)
    for prompt in [*original.values(), *replacement.values()]:
        assert PROGRESS in prompt
        for decision in (START, PAUSE):
            assert (decision.text in prompt) == (decision == prior)


@pytest.mark.asyncio
async def test_h_restricted_replacement_cannot_receive_private_context(tmp_path):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    assert _save(path, PAUSE)
    allowed = await _prompts(path, [SELF])
    denied = await _prompts(path, [SELF], replacement=True, disclosure="public_only")
    for role, prompt in denied.items():
        assert PAUSE.text in allowed[role] and PROGRESS in allowed[role]
        assert "trusted-arrival-1" in prompt
        assert not any(value in prompt for value in (BOOK, PAUSE.source, PROGRESS, *SKETCHES))
    _check_across_restart(path, PAUSE)


def _accept_drawing(goals):
    state = ConversationStateManager(task_store_enabled=True, task_store_path=goals)
    promise = "Draw a picture for my younger sister."
    state.apply_semantic_task_operations_atomically([{
        "operation_id": "accept-drawing", "operation": "create",
        "goal": {"goal_id": "goal-sister", "description": promise, "source_text": promise},
    }], sid="promise", user_text=promise, source="test_goal_association")
    return state


@pytest.mark.parametrize("subject,direction", [(BOOK, "paused"), (BOOK, "dropped"), ("drawing", "paused")])
def test_i_changing_personal_scope_preserves_the_independent_promise(tmp_path, subject, direction):
    path = tmp_path / "sketches.json"
    goals = tmp_path / "responsibilities.json"
    state = _accept_drawing(goals)
    [original] = state.active_goal_snapshots()
    independent = [Decision("choice:writing", "continue", subject="writing")]
    if subject == BOOK:
        independent.append(Decision("choice:drawing", "continue", subject="drawing"))
    initial = replace(START, subject=subject)
    change = replace(PAUSE, subject=subject, direction=direction)
    for decision in independent:
        assert _save(path, decision)
    assert _save(path, initial)
    _restore(path, state)
    assert _choices(state, "city") == _expected(initial, *independent)
    assert _save(path, change)
    _restore(path, state)
    assert _choices(state, "city") == _expected(change, *independent)
    state.start_new_conversation(reason="explicit_new_session")
    state = ConversationStateManager(task_store_enabled=True, task_store_path=goals)
    assert not state._memory_store.entries()
    _restore(path, state)
    assert _choices(state, "city") == _expected(change, *independent)
    [goal] = state.active_goal_snapshots()
    assert goal["goal_id"] == original["goal_id"] == "goal-sister"
    assert goal["responsibility_status"] == "open" and goal["work_status"] == "recoverable"
    assert change.text not in goals.read_text() and "goal-sister" not in path.read_text()
    _check_across_restart(path, change, *independent)


@pytest.mark.asyncio
async def test_j_withdrawal_removes_dependent_content_and_preserves_independent_learning(tmp_path):
    from tests.test_derived_memory_audience import _observe

    path = tmp_path / "sketches.json"
    assert _save(path, START)
    assert _save(path, PAUSE)
    state = _fresh(path)
    store = state._memory_store
    [choice] = [e for e in store.entries() if e.kind == "choice"]
    [experience] = [e for e in store.entries() if e.kind == "experience"]
    private = "Set aside the city illustrations"
    technique = "Use two vanishing points"
    for source, text in [(choice, private), (choice, technique), (experience, technique)]:
        row = _entry("lesson", text, source.source_ref_ids, key=text)
        assert store.add_derived(row, store.support_for([source.to_prompt_dict()]))
    before = await _observe(state, [SELF], 1)
    assert all(private in p and technique in p and PAUSE.text in p for p in before.values())
    _read(path, withdraw=PAUSE.source)
    # Removing the original from the live manager invokes its retirement hook.
    _retire(store, PAUSE.source)
    after = await _observe(state, [SELF], 2)
    for prompt in after.values():
        assert technique in prompt and PROGRESS in prompt
        assert all(value not in prompt for value in (private, PAUSE.text, PAUSE.source, START.text))
    [skill] = [e for e in store.entries() if e.kind == "lesson"]
    assert skill.source_ref_ids == SKETCHES
    saved = path.read_text()
    assert all(value not in saved for value in (private, PAUSE.source, PAUSE.text, START.source))
    assert PROGRESS in saved
    assert not _save(path, START)
    assert not _save(path, PAUSE)
    assert not _save(path, RESUME)
    assert not _save(path, choice)
    _check_across_restart(path)


@pytest.mark.asyncio
@pytest.mark.parametrize("audience", [[], [GUEST], [SELF, GUEST]], ids=["unknown", "guest", "mixed"])
async def test_k_returning_to_privacy_recovers_the_choice_in_a_fresh_manager(tmp_path, audience):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    saved = path.read_bytes()
    alone = await _prompts(path, [SELF])
    restricted = await _prompts(path, audience)
    _check_across_restart(path, START)
    again = await _prompts(path, [SELF], replacement=True)
    for role, prompt in restricted.items():
        assert START.text in alone[role] and START.text in again[role]
        assert not any(value in prompt for value in (BOOK, START.source, PROGRESS, *SKETCHES))
    assert path.read_bytes() == saved


@pytest.mark.asyncio
@pytest.mark.parametrize("prior", [None, PAUSE], ids=["undecided", "paused"])
async def test_l_observations_cannot_supply_or_override_a_decision(tmp_path, prior):
    from tests.test_derived_memory_audience import _observe, _reflection

    path = tmp_path / "sketches.json"
    assert _save(path, START if prior else None)
    if prior:
        assert _save(path, prior)
    state = _fresh(path)
    before = path.read_bytes()
    expectation = "I expect you to finish your book."
    state.record_accepted_user_turn("expectation", expectation)
    assert expectation in json.dumps(state.get_history())
    assert not _save(path, _entry("preference", expectation, ["expectation"]))
    reflection, text = await _reflection()
    [lesson] = [row for row in reflection._memory_store.entries() if row.text == text]
    assert not _save(path, lesson)
    for revision in range(1, 4):
        await _observe(state, [SELF], revision, interest="Draw more city scenes")
    [interest] = [e for e in state._memory_store.entries() if e.relation == "self_context"]
    assert not _save(path, interest)
    assert not _save(path, replace(RESUME if prior else START, source=""))
    assert path.read_bytes() == before
    assert not state.active_goal_snapshots()
    _check_across_restart(path, prior)


@pytest.mark.asyncio
@pytest.mark.parametrize("direction", [None, "continue", "dropped"])
@pytest.mark.parametrize("withdraw", ["never", "before_commit", "after_commit"])
async def test_practice_can_inform_a_later_question_without_choosing_a_project(
    tmp_path, direction, withdraw,
):
    """A scripted, evidence-bound lesson and an independent test choice have separate lifetimes."""
    import asyncio

    from agent.app.reflection import ReflectionResolver
    from tests.model_fakes import FakeOllama
    from tests.test_derived_memory_audience import OWNER, _change
    from tests.test_reflection_host_handoff import episode

    path = tmp_path / "sketches.json"
    choice = replace(START, direction=direction) if direction else None
    assert _save(path, choice)
    original = path.read_bytes()
    host, sid, response, execution = episode()[:4]
    state = host.conversation_state
    _restore(path, state)
    state.speaker_person_refs = [OWNER]
    state.record_personal_fact(sid=sid, key="exercise", text="My exercise uses a private street legend.")
    observation = "Exercise feedback: an alley with one exit takes label Jet. Two exits take label Iris."
    execution.results[0].output = {"user_summary": observation}
    lesson = "In this exercise mark a single exit Jet, two exits Iris."
    model = FakeOllama({
        "actions": ["propose_memory"],
        "memory_candidates": [{"scope": "session", "kind": "experience", "text": lesson}],
    })
    withdrawals = []

    async def reflect(_session, *, request, **kwargs):
        [feedback] = [
            row for row in request.context["execution_outcome_bundle"]["evidence"]
            if row["request_id"] == "request-first"
        ]
        assert feedback["evidence_id"] in request.opportunity.evidence_refs
        assert feedback["status"] == "failed" and feedback["observation"]["schema_validated"]
        result = await ReflectionResolver(model).resolve(request)
        if withdraw == "before_commit":
            withdrawals.append(_change(state, key="exercise"))
        return result

    host.agent_client.resolve_reflection = reflect
    await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4, provider_status=None,
    )
    await asyncio.gather(*host.active_cognitive_runtime_tasks)
    assert model.calls == 1 and observation in model.prompt
    assert lesson not in model.prompt
    assert not state.durable_memory_enabled and not state.task_store_enabled

    def recall(audience):
        return state.activated_memory_context(
            activation_texts=["An alley has only a north exit. Which label applies?"], audience_refs=audience,
        )["summary"]

    assert lesson not in recall([GUEST])
    assert lesson not in recall([OWNER, GUEST])
    assert lesson not in recall([])
    if withdraw == "before_commit":
        assert len(withdrawals) == 1 and withdrawals[0]
        assert "reflection_state_results" not in response.metadata
    else:
        [applied] = response.metadata["reflection_state_results"]
        assert applied["memory_promoted"] == 1
        assert lesson in recall([OWNER])
        [entry] = [item for item in state._memory_store.entries() if item.text == lesson]
        assert entry.persistence_policy == "ephemeral" and entry.expires_ms is not None
        assert not _save(path, entry)
        if withdraw == "after_commit":
            assert _change(state, key="exercise")
    assert (lesson in recall([OWNER])) == (withdraw == "never")
    expected = _expected(choice)
    assert _choices(state, "sketch") == expected
    assert path.read_bytes() == original
    state.start_new_conversation(reason="explicit_new_session")
    assert lesson not in recall([OWNER])
    assert _revisit(path) == expected


@pytest.mark.asyncio
async def test_successful_practice_alone_does_not_trigger_reflection():
    from tests.test_reflection_host_handoff import episode

    host, sid, response, execution, started, release, *_ = episode()
    release.set()
    host.active_cognitive_runtime_tasks = set()
    execution.status = "completed"
    execution.results[0] = execution.results[0].model_copy(update={
        "status": "completed", "reason_code": "",
        "output": {"user_summary": "Exercise feedback: mark one exit Jet, two exits Iris."},
    })
    await host._close_cognitive_execution(
        response=response, execution=execution, session_id=sid, generation=4, provider_status=None,
    )
    assert response.metadata["execution_outcome_bundle"]["aggregate_status"] == "completed"
    assert response.metadata["cognitive_opportunities"] == []
    assert not started.is_set() and not host.active_cognitive_runtime_tasks
    assert not host.conversation_state._memory_store.entries()


@pytest.mark.asyncio
@pytest.mark.parametrize("branch", ["busy", "independent", "dependent", "resume"])
async def test_month_with_supplied_choices_and_a_separate_promise(tmp_path, monkeypatch, branch):
    """Replay Stage 1 from day 7. No story text, wake-ups, authored work or delivery."""
    from types import SimpleNamespace

    from orchestrator.runtime import memory

    path = tmp_path / "sketches.json"
    goals = tmp_path / "responsibilities.json"
    origin = now_ms()
    day_ms = 86_400_000
    day = 7
    monkeypatch.setattr(memory, "time", SimpleNamespace(time=lambda: (origin + day * day_ms) / 1000))

    # Start with the same three sketches and a decision supplied on day 3.
    story = "story:family"
    initial = replace(START, retain_until_ms=origin + 33 * day_ms)
    assert _save(path, initial)
    assert _revisit(path) == _expected(initial)

    day = 9
    state = _accept_drawing(goals)
    _restore(path, state)
    assert _choices(state, "sketch") == _expected(initial)
    state.start_new_conversation(reason="explicit_new_session")

    day = 11
    pause = replace(PAUSE, requires=(story,) if branch == "dependent" else (),
                    retain_until_ms=origin + 41 * day_ms)
    current = initial
    if branch == "busy":
        assert not _save(path, _entry("situation", "No time today", ["calendar:busy"]))
    else:
        assert _save(path, pause)
        current = pause
    assert _revisit(path) == _expected(current)

    day = 13
    assert not _save(path, _entry("preference", "I love this sketch", ["praise"]))
    assert not _save(path, initial)
    if branch == "resume":
        current = replace(RESUME, retain_until_ms=origin + 43 * day_ms)
        assert _save(path, current)

    day = 15
    _check_across_restart(path, current, as_of=now_ms())
    saved = path.read_bytes()
    allowed = await _prompts(path, [SELF], replacement=True)
    restricted = await _prompts(path, [SELF], replacement=True, disclosure="public_only")
    day = 17
    hidden = [restricted]
    for audience in ([SELF, GUEST], [], [GUEST]):
        hidden.append(await _prompts(path, audience))
    for prompts in hidden:
        for prompt in prompts.values():
            assert all(value not in prompt for value in (BOOK, current.source, story, PROGRESS, *SKETCHES))
    again = await _prompts(path, [SELF])
    for prompts in (allowed, again):
        assert all(current.text in p and PROGRESS in p for p in prompts.values())
        assert current.source in prompts["social_cognition"]
    assert path.read_bytes() == saved

    day = 19
    assert (story in path.read_text()) == (branch == "dependent")
    _read(path, withdraw=story)
    if branch == "dependent":
        current = None
        assert all(value not in path.read_text() for value in (PAUSE.source, START.source, PAUSE.text))
        assert not _save(path, initial) and not _save(path, pause)
    assert story not in path.read_text()
    assert _revisit(path) == _expected(current)

    day = 23
    writing = Decision("choice:writing", "continue", subject="writing", retain_until_ms=origin + 53 * day_ms)
    assert _save(path, writing)
    day = 30
    _check_across_restart(path, current, writing, as_of=now_ms())
    recovered = ConversationStateManager(task_store_enabled=True, task_store_path=goals)
    _restore(path, recovered)
    assert _choices(recovered, "sketch") == _expected(current, writing)
    [goal] = recovered.active_goal_snapshots()
    assert goal["goal_id"] == "goal-sister" and goal["responsibility_status"] == "open"
    assert goal["work_status"] == "recoverable"
    assert "goal-sister" not in path.read_text() and "choice:" not in goals.read_text()

    # Crossing the book's deadline never extends it or erases the writing choice.
    if current is not None:
        assert _revisit(path, current.retain_until_ms - 1) == _expected(current, writing)
        assert _revisit(path, current.retain_until_ms) == _expected(writing)
        assert current.source not in path.read_text()
    assert _revisit(path, writing.retain_until_ms) == []
