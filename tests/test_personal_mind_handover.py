"""Offline Stage 1 handovers. Both recipients are in-process test doubles.

The Host, Memory, Social Cognition, inference runtime and Basalt serializer
are real. No model weights, service, playback, tool or profile is involved.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from agent.app.clients.model_client_factory import build_model_client
from agent.app.settings import Settings
from agent.app.social_cognition import SocialCognitionResolver
from orchestrator.runtime import memory
from orchestrator.runtime.mind import MindManager
from orchestrator.runtime.situation import build_trusted_goal_free_situation_observation
from shared.chromie_contracts.situation import SituationInterpretation, SituationSourceRef
from tests.test_derived_memory_audience import _run_observation
from tests.test_personal_mind_continuity import (
    BOOK, PAUSE, PROGRESS, SELF, SKETCHES, START, _entry, _fresh, _read, _save,
)
from tests.test_situational_cognition import EmptyCatalog, activation_for

CASES = Path(__file__).with_name("fixtures") / "personal_mind"
DECISIONS = {"original": START, "pause": PAUSE}
PROGRESS_ID = _entry("experience", PROGRESS, SKETCHES).id
CHOICE_ID = _entry("choice", PAUSE.text, [PAUSE.source]).id
PUBLIC = "The gallery opens at noon."
REPLY = {"disposition": "silence", "activities": [], "reason_summary": "No interruption needed."}


def _scene():
    source = SituationSourceRef(
        kind="perception", reference_id="gallery-window-7", owner="trusted_scene_adapter",
    )
    return build_trusted_goal_free_situation_observation(
        context={}, turn_id="scene-7", source_id=source.owner, source_revision=7,
        source=source, audience_refs=[SELF], interpretations=[SituationInterpretation(
            interpretation_id="light-7", subject_ref="place:gallery", relation="light",
            value="afternoon sun", epistemic_status="established",
            relevance_goal_ids=[], source_refs=[source.reference_id],
        )],
    )


def _prepare(path, case):
    assert case["training_eligible"] is False
    assert _save(path, None)
    for source in case["history"]:
        assert _save(path, DECISIONS[source])
    if case["withdraw"]:
        source = DECISIONS[case["withdraw"]].source
        assert source in path.read_text()
        _read(path, withdraw=source)
        assert source not in path.read_text()


def _check_disclosure(packet, policy, expected):
    # Check the whole payload including system text, references and Schema,
    # even when the provider only wants to count tokens before generation.
    body = json.dumps(packet, ensure_ascii=False)
    assert PUBLIC in body and "gallery-window-7" in body
    assert (CHOICE_ID in body) == (policy == "full" and expected is not None), "unexpected choice identifier"
    for marker in (PROGRESS_ID, PROGRESS, BOOK, *SKETCHES):
        assert (marker in body) == (policy == "full"), "unexpected sketch visibility"
    for decision in DECISIONS.values():
        for marker in (decision.source, decision.text):
            assert (marker in body) == (policy == "full" and decision == expected), "unexpected choice visibility"


@pytest.mark.parametrize("leak", [PROGRESS_ID, CHOICE_ID, PROGRESS, SKETCHES[0], PAUSE.text, PAUSE.source])
def test_public_only_guard_rejects_private_metadata_and_text(leak):
    packet = {"messages": [{"content": PUBLIC + " gallery-window-7"}]}
    _check_disclosure(packet, "public_only", PAUSE)
    packet["response_format"] = {"description": leak}
    with pytest.raises(AssertionError, match="unexpected"):
        _check_disclosure(packet, "public_only", PAUSE)


async def _visit(path, recipient, policy, expected, observation, monkeypatch):
    state = _fresh(path)
    state._memory_store.add(memory.MemoryEntry(
        scope="session", kind="note", text=PUBLIC, disclosure_scope="public",
    ))
    before = state._memory_store.snapshot()
    endpoint = f"http://{recipient}.invalid/v1"
    settings = Settings(remote_inference_disclosure=policy, inference={
        "backends": {"local": {"type": "basalt", "endpoint": endpoint}},
        "models": {"social_cognition": {"backend": "local", "model": recipient}},
    })
    client = build_model_client(
        model=recipient, timeout_ms=10000, purpose="social_cognition", service_settings=settings,
    )
    receipts = []
    client.record = receipts.append
    calls = []
    counts = []
    activations = []

    async def send(_client, request, **kwargs):
        # Never delegate to a real transport. Unexpected paths fail closed.
        if request.method == "GET" and str(request.url) == endpoint + "/models":
            return httpx.Response(200, request=request, json={
                "data": [{"id": recipient, "meta": {"n_ctx": 32768}}],
            })
        assert request.method == "POST"
        packet = json.loads(request.content)
        assert packet["model"] == recipient
        _check_disclosure(packet, policy, expected)
        if str(request.url) == endpoint + "/messages/count_tokens":
            counts.append(packet["messages"])
            return httpx.Response(200, request=request, json={"input_tokens": 3000})
        assert str(request.url) == endpoint + "/chat/completions"
        assert not calls and not packet["stream"]
        assert packet["response_format"]["type"] == "json_schema"
        calls.append(packet)
        return httpx.Response(200, request=request, json={
            "choices": [{"message": {"content": json.dumps(REPLY)}, "finish_reason": "stop"}],
        })

    async def activate(_session, *, request, **kwargs):
        # The test supplies the existing opportunity. No extra model call.
        activations.append(request.request_id)
        return activation_for(request, "social_cognition")

    async def social(_session, *, request, **kwargs):
        resolver = SocialCognitionResolver(client, EmptyCatalog(), disclosure=policy)
        resolution = await resolver.resolve(request)
        assert resolution.model_call_count == 1 and resolution.disposition == "silence"
        assert resolution.snapshot_digest == request.snapshot_digest()
        return resolution

    with monkeypatch.context() as scoped:
        scoped.setattr(httpx.AsyncClient, "send", send)
        await _run_observation(state, observation, activate, social, mind=MindManager())
    assert activations == [f"activation:{observation.observation_id}"]
    [packet] = calls
    [receipt] = receipts
    assert receipt.state == "completed" and receipt.model == recipient
    assert receipt.role == "social_cognition" and receipt.output_events == 1
    assert receipt.backend == "basalt" and receipt.turn_id == observation.observation_id
    assert not counts or counts == [packet["messages"]]
    assert state._memory_store.snapshot() == before
    assert not state.active_goal_snapshots()
    state.start_new_conversation(reason="explicit_new_session")
    assert not state._memory_store.entries()
    return {"packet": packet, "receipt": asdict(receipt), "policy": policy, "scripted_reply": REPLY}


@pytest.mark.asyncio
async def test_handover_preserves_only_authorized_context(tmp_path, monkeypatch):
    # Freeze source dates so arrival order and the clock cannot distinguish
    # two otherwise identical states, in particular unknown and withdrawn.
    monkeypatch.setattr(memory, "time", SimpleNamespace(time=lambda: 1_800_000_000.0))
    cases = {p.stem: json.loads(p.read_text()) for p in sorted(CASES.glob("*.json"))}
    assert set(cases) == {"unknown", "active", "paused", "withdrawn"}
    observation = _scene()
    full = {}
    redacted = []
    for name, case in cases.items():
        path = tmp_path / f"{name}.json"
        _prepare(path, case)
        saved = path.read_bytes()
        expected = DECISIONS[case["expected"]] if case["expected"] else None
        for middle in ("full", "public_only"):
            visits = []
            for recipient, policy in (("original", "full"), ("replacement", middle), ("original", "full")):
                visits.append(await _visit(path, recipient, policy, expected, observation, monkeypatch))
                assert path.read_bytes() == saved
            (tmp_path / f"{name}-{middle}.json").write_text(json.dumps(visits, ensure_ascii=False))
            first, second, last = (visit["packet"] for visit in visits)
            assert first == last
            if middle == "full":
                assert first == {**second, "model": "original"}
                full[name] = first
            else:
                assert first == full[name]
                redacted.append(second)
    assert full["unknown"] == full["withdrawn"]
    assert full["active"] != full["paused"]
    assert len(redacted) == 4 and all(packet == redacted[0] for packet in redacted)
