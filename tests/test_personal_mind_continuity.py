"""Stage 1 fixture only. No runtime writer, autonomous decision or profile grant.

The test supplies decisions and their predecessor IDs. Only this module saves
and restores the isolated fixture. Disk replacement, Memory entry round trips,
keyed updates and audience filtering use the existing implementations.
"""
from __future__ import annotations

import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pytest

from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory import MemoryEntry, MemoryStore
from shared.chromie_runtime.atomic_files import atomic_write_json


BOOK = "book:city"
SKETCHES = ["sketch:1", "sketch:2", "sketch:3"]
SELF = "self:chromie"


@dataclass(frozen=True)
class Decision:
    source: str
    direction: Literal["continue", "paused"]
    replaces: str | None = None


START = Decision("choice:original", "continue")
PAUSE = Decision("choice:pause", "paused", replaces=START.source)
RESUME = Decision("choice:resume", "continue", replaces=PAUSE.source)


def _entry(kind, text, sources):
    return MemoryEntry(
        scope="session", kind=kind, key=BOOK, text=text,
        subject_refs=[SELF], source_ref_ids=sources,
        disclosure_scope="shared_with_audience", audience_refs=[SELF],
    )


def _restore(path: Path, store: MemoryStore):
    rows = json.loads(path.read_text(encoding="utf-8"))
    store.replace(MemoryEntry(**row) for row in rows)


def _save(path: Path, decision: Decision | None, *, busy=False):
    """Only the test author supplies choices. A calendar observation has no such authority."""
    store = MemoryStore()
    if path.exists():
        _restore(path, store)
    else:
        store.add(_entry("experience", "Three city sketches completed", SKETCHES))
    if busy:
        store.add(_entry("situation", "No time today", ["calendar:busy"]))
        assert any(row["kind"] == "situation" for row in store.prompt_entries(audience_refs=[SELF]))
    if decision is not None:
        prior = [e for e in store.entries() if e.kind == "choice" and e.key == BOOK]
        if prior:
            [current] = prior
            if current.source_ref_ids != [decision.replaces]:
                return False
        elif decision.replaces is not None:
            return False
        store.add(_entry("choice", decision.direction, [decision.source]))
    # The fixture grants retention only for the sketches and explicit decisions.
    retained = [row for row in store.snapshot() if row["kind"] in {"choice", "experience"}]
    atomic_write_json(path, retained, mode=0o600)
    return True


def _revisit(path: Path):
    # The only cross-process input is the test file. Never enable a user
    # profile or a persistent Goal to carry personal state across conversations.
    state = ConversationStateManager()
    assert not state.durable_memory_enabled and not state.task_store_enabled
    assert not state._memory_store.entries()
    _restore(path, state._memory_store)
    result = state.activated_memory_context(
        activation_texts=["city sketch", SKETCHES[0]], audience_refs=[SELF],
    )
    entries = result["entries"]
    [progress] = [row for row in entries if row["kind"] == "experience"]
    assert progress["source_ref_ids"] == SKETCHES
    assert all(row["key"] == BOOK and row["kind"] != "situation" for row in entries)
    assert not state.activated_memory_context(audience_refs=[])["entries"]
    assert not state.active_goal_snapshots()
    state.start_new_conversation(reason="idle")
    assert not state.activated_memory_context(audience_refs=[SELF])["entries"]
    return [(row["text"], row["source_ref_ids"]) for row in entries if row["kind"] == "choice"]


def _check_across_restart(path: Path, expected: Decision | None):
    choices = [] if expected is None else [(expected.direction, [expected.source])]
    assert _revisit(path) == choices
    with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as pool:
        assert pool.submit(_revisit, path).result(timeout=30) == choices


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
    assert _save(path, None, busy=True)
    _check_across_restart(path, prior)


def test_e_explicit_resume_supersedes_pause_even_if_the_pause_arrives_late(tmp_path):
    path = tmp_path / "sketches.json"
    assert _save(path, START)
    assert _save(path, PAUSE)
    assert _revisit(path) == [("paused", [PAUSE.source])]
    assert _save(path, RESUME)
    assert not _save(path, PAUSE)
    _check_across_restart(path, RESUME)
