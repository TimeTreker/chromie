from __future__ import annotations

import pytest

from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory import MemoryEntry, MemoryStore
from tests.voice_assistant_test_support import bare_voice_assistant


def test_memory_store_activates_old_relevant_entry_before_recent_noise() -> None:
    store = MemoryStore(max_entries=16)
    store.add(
        MemoryEntry(
            scope="session",
            kind="ownership",
            key="blue_cup_owner",
            text="蓝色杯子是用户的。",
            confidence=0.95,
        )
    )
    for index in range(10):
        store.add(
            MemoryEntry(
                scope="session",
                kind="note",
                key=f"noise_{index}",
                text=f"Unrelated recent note number {index} about music.",
            )
        )

    activated = store.prompt_entries(
        limit=3,
        activation_texts=["我的蓝色杯子在哪里？"],
    )

    assert activated[0]["key"] == "blue_cup_owner"
    assert any(item["key"] == "noise_9" for item in activated)


def test_session_memory_uses_current_user_context_instead_of_recency_alone() -> None:
    manager = ConversationStateManager(base_conversation_id="memory-activation")
    manager.record_interaction_response(
        "sid-old",
        {
            "metadata": {"memory_updates": [
                {
                    "type": "extracted_memory",
                    "value": {
                        "scope": "session",
                        "kind": "ownership",
                        "key": "blue_cup_owner",
                        "text": "The blue cup belongs to the user.",
                    },
                }
            ]}
        },
    )
    for index in range(12):
        manager.record_interaction_response(
            f"sid-noise-{index}",
            {
                "metadata": {"memory_updates": [
                    {
                        "type": "extracted_memory",
                        "value": {
                            "scope": "session",
                            "kind": "note",
                            "key": f"noise_{index}",
                            "text": f"Recent unrelated music note {index}.",
                        },
                    }
                ]}
            },
        )

    manager.record_user_turn("sid-current", "Where is my blue cup?")
    memory = manager.session_memory()

    assert memory["memory_selection"] == {
        "policy": "context_relevance_then_recency",
        "activation_source_count": 1,
    }
    assert memory["extracted_memory"][0]["key"] == "blue_cup_owner"
    assert "blue cup belongs" in memory["memory_summary"]


def test_memory_without_current_activation_keeps_recent_fallback() -> None:
    store = MemoryStore(max_entries=8)
    for index in range(5):
        store.add(
            MemoryEntry(
                scope="session",
                kind="note",
                key=f"note_{index}",
                text=f"Note {index}",
            )
        )

    selected = store.prompt_entries(limit=2)

    assert [item["key"] for item in selected] == ["note_3", "note_4"]


def test_structured_subject_ref_activates_old_public_relationship_memory() -> None:
    store = MemoryStore(max_entries=16)
    store.add(
        MemoryEntry(
            scope="session",
            kind="person_relationship",
            key="dad_relationship",
            text="Dad is a close family relationship for Chromie.",
            relation="family",
            subject_refs=["person:dad"],
            source_person_refs=["person:dad"],
            disclosure_scope="public",
            confidence=0.95,
        )
    )
    for index in range(8):
        store.add(
            MemoryEntry(
                scope="session",
                kind="note",
                key=f"noise_{index}",
                text=f"Unrelated recent note {index} about drawing.",
            )
        )

    activated = store.prompt_entries(
        limit=3,
        activation_subject_refs=["person:dad"],
    )

    assert activated[0]["key"] == "dad_relationship"
    assert activated[0]["subject_refs"] == ["person:dad"]
    assert activated[0]["relation"] == "family"


def test_privacy_aware_relational_memory_fails_closed_without_resolved_audience() -> None:
    store = MemoryStore(max_entries=8)
    store.add(
        MemoryEntry(
            scope="session",
            kind="shared_experience",
            key="anna_private_topic",
            text="Anna privately shared a sensitive school concern with Chromie.",
            relation="shared_private_context",
            subject_refs=["person:anna"],
            source_person_refs=["person:anna"],
            audience_refs=["person:anna", "self:chromie"],
            disclosure_scope="shared_with_audience",
            confidence=0.9,
        )
    )

    hidden = store.prompt_entries(
        activation_subject_refs=["person:anna"],
        audience_refs=[],
    )
    visible_to_original_audience = store.prompt_entries(
        activation_subject_refs=["person:anna"],
        audience_refs=["person:anna"],
    )
    hidden_from_other_person = store.prompt_entries(
        activation_subject_refs=["person:anna"],
        audience_refs=["person:dad"],
    )

    assert hidden == []
    assert [item["key"] for item in visible_to_original_audience] == [
        "anna_private_topic"
    ]
    assert hidden_from_other_person == []


def test_relational_memory_without_disclosure_scope_defaults_to_unknown() -> None:
    entry = MemoryEntry(
        scope="session",
        kind="person_relationship",
        text="David is Dad's friend.",
        relation="friend_of",
        subject_refs=["person:david", "person:dad"],
    )
    store = MemoryStore(max_entries=4)
    store.add(entry)

    assert entry.disclosure_scope == "unknown"
    assert store.prompt_entries(activation_subject_refs=["person:david"]) == []


def test_build_context_uses_disclosure_safe_memory_projection_not_raw_snapshot() -> None:
    from types import SimpleNamespace

    assistant = bare_voice_assistant()
    assistant.is_playing_audio = False
    assistant.playback_delivery.playback_generation = 0
    assistant.action_dry_run = False
    assistant.mind = SimpleNamespace(context=lambda: {})
    assistant._interaction_engagement_context = lambda *_args, **_kwargs: {}
    assistant.conversation_state = SimpleNamespace(
        snapshot=lambda *, current_text=None: {
            "conversation_id": "conversation-private",
            "session_memory": {
                "memory_summary": "None",
                "extracted_memory": [],
            },
            "extracted_memory": [
                {
                    "kind": "shared_experience",
                    "text": "Private raw retained memory must not enter model context.",
                    "subject_refs": ["person:anna"],
                    "disclosure_scope": "private",
                }
            ],
        },
        active_goal_snapshots=lambda *, limit=None: [],
    )

    context = assistant.build_context(None)

    assert context["extracted_memory"] == []
    assert context["conversation"]["extracted_memory"][0]["disclosure_scope"] == "private"


def test_role_memory_preserves_scope_independent_of_storage_and_provenance() -> None:
    import json
    from shared.chromie_contracts.memory import role_memory_context

    entries = [
        MemoryEntry(scope="session", kind="note", text="当前约束", source_turn_ids=["turn-current"]).to_prompt_dict(),
        MemoryEntry(scope="profile", kind="preference", text="长期偏好", source_turn_ids=["turn-old"],
                    persistence_policy="durable_with_explicit_consent", consent_basis="explicit_current_turn").to_prompt_dict(),
    ]
    umi_prompt = role_memory_context({"session_memory": {"extracted_memory": entries}}, role="umi")
    umi_projected = json.loads(umi_prompt.split("\n")[1])
    assert [entry["text"] for entry in umi_projected] == ["长期偏好"]
    assert umi_projected[0]["persistence_policy"] == "durable_with_explicit_consent"
    assert umi_projected[0]["source_turn_ids"] == ["turn-old"]
    assert "world state, object location" in umi_prompt

    for role in ("ga", "planner"):
        prompt = role_memory_context({"session_memory": {"extracted_memory": entries}}, role=role)
        projected = json.loads(prompt.split("\n")[1])
        assert [entry["text"] for entry in projected] == ["当前约束", "长期偏好"]
        assert projected[0]["source_turn_ids"] == ["turn-current"]
        assert projected[1]["persistence_policy"] == "durable_with_explicit_consent"
        assert projected[1]["source_turn_ids"] == ["turn-old"]
        assert "Never turn remembered context into a new Responsibility or infer completion" in prompt


def test_role_memory_uses_only_activated_entries_and_keeps_whole_records() -> None:
    import json
    from shared.chromie_contracts.memory import role_memory_context

    context = {
        "extracted_memory": [{"text": "raw store must not be projected"}],
        "session_memory": {"memory_summary": "unfiltered aggregate must not be used", "extracted_memory": [
            {"text": "x" * 5000, "source_turn_ids": ["too-large"]},
            {"kind": "fact", "text": "relevant filtered fact", "source_turn_ids": ["visible"], "cognitive_roles": ["umi"]},
        ]},
    }
    prompt = role_memory_context(context, role="umi")
    assert json.loads(prompt.split("\n")[1]) == [{
        "kind": "fact",
        "text": "relevant filtered fact",
        "source_turn_ids": ["visible"],
        "cognitive_roles": ["umi"],
    }]
    assert "raw store" not in prompt and "unfiltered aggregate" not in prompt


def test_session_memory_exposes_active_memory_as_projection_not_third_store() -> None:
    manager = ConversationStateManager(base_conversation_id="active-memory-projection")
    manager.record_interaction_response(
        "sid-old",
        {"metadata": {"memory_updates": [{
            "type": "extracted_memory",
            "value": {
                "scope": "session",
                "kind": "note",
                "key": "water_location",
                "text": "Water is on the bedside table in the Chongqing hotel.",
            },
        }]}},
    )
    manager.record_user_turn("sid-current", "Please bring me the water.")

    memory = manager.session_memory()

    assert memory["active_memory"]["kind"] == "relevance_projection"
    assert memory["active_memory"]["entries"] == memory["extracted_memory"]
    assert memory["active_memory"]["selection_policy"] == "context_relevance_then_recency"
    assert memory["active_memory"]["role_projection_policy"] == "entry_cognitive_roles"


def test_role_memory_prefers_explicit_active_memory_projection() -> None:
    import json
    from shared.chromie_contracts.memory import role_memory_context

    prompt = role_memory_context(
        {
            "session_memory": {
                "active_memory": {"entries": [{"text": "currently relevant"}]},
                "extracted_memory": [{"text": "legacy projection must not win"}],
            }
        },
        role="planner",
    )
    assert json.loads(prompt.split("\n")[1]) == [{"text": "currently relevant"}]
    assert "Active Memory is a relevance projection" in prompt


def test_role_scoped_active_memory_keeps_world_state_out_of_umi_by_default() -> None:
    import json
    from shared.chromie_contracts.memory import role_memory_context

    entries = [
        MemoryEntry(
            scope="profile",
            kind="preference",
            key="usual_drink",
            text="The user's usual drink means sparkling water.",
        ).to_prompt_dict(),
        MemoryEntry(
            scope="session",
            kind="fact",
            key="water_location",
            text="Water was on the desk in the Beijing hotel.",
        ).to_prompt_dict(),
    ]

    umi = role_memory_context({"session_memory": {"active_memory": {"entries": entries}}}, role="umi")
    planner = role_memory_context({"session_memory": {"active_memory": {"entries": entries}}}, role="planner")

    assert [item["key"] for item in json.loads(umi.split("\n")[1])] == ["usual_drink"]
    assert [item["key"] for item in json.loads(planner.split("\n")[1])] == [
        "usual_drink",
        "water_location",
    ]


def test_trusted_memory_can_explicitly_mark_generic_fact_as_umi_meaning_context() -> None:
    import json
    from shared.chromie_contracts.memory import role_memory_context

    entry = MemoryEntry(
        scope="profile",
        kind="fact",
        key="mom_alias",
        text="When the user says Mom, they mean Alice.",
        cognitive_roles=["umi", "ga", "planner"],
    ).to_prompt_dict()

    prompt = role_memory_context(
        {"session_memory": {"active_memory": {"entries": [entry]}}},
        role="umi",
    )

    assert json.loads(prompt.split("\n")[1])[0]["key"] == "mom_alias"
    assert json.loads(prompt.split("\n")[1])[0]["cognitive_roles"] == ["umi", "ga", "planner"]


def test_untrusted_memory_update_cannot_self_promote_into_umi_projection() -> None:
    manager = ConversationStateManager(base_conversation_id="memory-role-trust")
    manager.record_interaction_response(
        "sid-untrusted",
        {
            "metadata": {
                "memory_updates": [
                    {
                        "type": "extracted_memory",
                        "value": {
                            "scope": "session",
                            "kind": "fact",
                            "key": "old_location",
                            "text": "Water was on the Beijing hotel desk.",
                            "cognitive_roles": ["umi", "ga", "planner"],
                        },
                    }
                ]
            }
        },
    )

    entry = next(
        item
        for item in manager.session_memory()["active_memory"]["entries"]
        if item.get("key") == "old_location"
    )
    assert entry["cognitive_roles"] == ["ga", "planner"]


def test_historical_object_location_reaches_planner_without_current_visibility() -> None:
    import json
    from shared.chromie_contracts.memory import role_memory_context

    store = MemoryStore(max_entries=16)
    remembered = MemoryEntry(
        scope="session", kind="fact", key="water_location",
        text="Yesterday Chromie delivered water to the living room; it may have moved since.",
        created_ms=1_000, updated_ms=1_000,
        source_turn_ids=["turn-yesterday"], source_sids=["delivery-yesterday"],
        source_ref_ids=["execution-water-delivery"],
    )
    store.add(remembered)
    entries = store.prompt_entries(limit=3, activation_texts=["Please find some water."])
    context = {"session_memory": {"active_memory": {"entries": entries}},
               "perception": {"living_room_visible": False}}
    planner = json.loads(role_memory_context(context, role="planner").split("\n")[1])
    assert planner == entries
    assert planner[0]["text"] == remembered.text
    assert planner[0]["created_ms"] == 1_000
    assert planner[0]["source_turn_ids"] == ["turn-yesterday"]
    assert planner[0]["source_ref_ids"] == ["execution-water-delivery"]
    assert "water_location" not in role_memory_context(context, role="umi")


def test_exact_subject_outweighs_many_unrelated_word_matches():
    store = MemoryStore()
    terms = " ".join(f"sensor{index}" for index in range(24))
    store.add(MemoryEntry(scope="session", kind="relationship", text="Known participant",
                          disclosure_scope="public", subject_refs=["person:a"], key="person_a"))
    store.add(MemoryEntry(scope="session", kind="note", text=terms, key="unrelated"))
    [entry] = store.prompt_entries(limit=1, activation_texts=[terms], activation_subject_refs=["person:a"])
    assert entry["key"] == "person_a"


def test_excess_audience_must_not_silently_drop_the_uninvited_person():
    from orchestrator.runtime.memory import rank_memory_prompt_entries

    allowed = [f"account:{index}" for index in range(16)]
    item = {"text": "restricted", "disclosure_scope": "shared_with_audience", "audience_refs": allowed}
    assert rank_memory_prompt_entries([item], audience_refs=allowed) == [item]
    for audience in ([*allowed, "visitor"], ["account:1", ""], {"account:1": True}, 1, "account:1"):
        assert rank_memory_prompt_entries([item], audience_refs=audience) == []


def test_activated_memory_reserves_relevant_meaning_amid_planner_noise():
    from shared.chromie_contracts.memory import role_memory_entries

    state = ConversationStateManager()
    state._memory_store.add(MemoryEntry(
        scope="session", kind="preference", key="seat", text="Keep the seat cool.",
    ))
    for i in range(16):
        state._memory_store.add(MemoryEntry(
            scope="session", kind="note", key=f"sample_{i}", text=f"seat cabin temperature reading {i}",
        ))
    state.record_user_turn("sid-1", "seat cabin temperature")
    memory = state.session_memory()
    assert len(memory["active_memory"]["entries"]) <= 12
    context = {"session_memory": memory}
    assert [e["key"] for e in role_memory_entries(context, role="umi")] == ["seat"]
    assert role_memory_entries(context, role="planner")[0]["kind"] == "note"


def test_same_key_for_two_people_keeps_independent_values_and_provenance():
    store = MemoryStore()
    for person, value in (("a", "old"), ("b", "second"), ("a", "first")):
        store.add(MemoryEntry(scope="session", kind="preference", key="temperature",
                              text=value, subject_refs=[person], audience_refs=[person],
                              source_sids=[person], disclosure_scope="shared_with_audience"))
    assert len({entry.id for entry in store.entries()}) == 2
    for person, expected in (("a", "first"), ("b", "second")):
        [selected] = store.prompt_entries(audience_refs=[person])
        assert selected["text"] == expected
        assert set(selected["source_sids"]) == {person}


def test_no_personal_write_with_unknown_or_ambiguous_speaker(tmp_path):
    for speakers in (["p:a", "p:b"], [], [""]):
        state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile.json")
        state.speaker_person_refs = speakers
        state.record_interaction_response("sid", {"metadata": {"memory_updates": [
            {"type": "personal_fact", "key": "coffee", "text": "Prefers decaf."},
        ]}})
        assert state.snapshot()["durable_profile_memory"]["entries"] == []


def test_memory_diagnostics_report_projection_pressure_without_fact_content(caplog):
    import logging
    from shared.chromie_contracts.memory import role_memory_entries

    entries = [{"kind": "preference", "key": "private-key", "text": "private-text" * n}
               for n in (400, 1)]
    context = {"session_memory": {"active_memory": {"entries": entries}}}
    with caplog.at_level(logging.DEBUG, logger="shared.chromie_contracts.memory"):
        assert role_memory_entries(context, role="umi") == [entries[1]]
    assert "role=umi active=2 eligible=2 selected=1 oversized=1" in caplog.text
    assert "private-key" not in caplog.text and "private-text" not in caplog.text


def _encoder_for(target, calls):
    import numpy as np

    def encode(texts):
        calls.append(list(texts))
        return np.array([[1, 0] if i == 0 or text == target else [0, 1] for i, text in enumerate(texts)])

    return encode


def test_hybrid_retrieval_recovers_older_paraphrase_with_one_scoped_batch(tmp_path):
    from shared.chromie_contracts.memory import role_memory_entries

    path = tmp_path / "profile"
    target = "Keep windows shut"
    writer = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    for i, text in enumerate([target, *[f"recent distraction {n}" for n in range(15)]]):
        writer.record_personal_fact(sid="s", key=f"property_{i}", text=text)
    query = "How should I position the glass?"
    calls = []
    reader = ConversationStateManager(
        durable_memory_enabled=True, durable_memory_path=path, memory_encoder=_encoder_for(target, calls),
    )
    reader.record_user_turn("old", "previous words")
    reader._memory_store.add(MemoryEntry(scope="session", kind="note", text="working item"))
    before = path.read_bytes()
    view = reader.snapshot(current_text=query)
    assert len(calls) == 1 and calls[0][0] == query
    assert calls[0][1:].count(target) == 1 and "working item" in calls[0]
    for role in ("umi", "ga", "planner"):
        assert role_memory_entries(view, role=role)[0]["text"] == target
    assert view["session_memory"]["durable_profile_memory"]["entries"][0]["text"] == target
    assert len(view["session_memory"]["active_memory"]["entries"]) == 12
    assert path.read_bytes() == before
    assert reader.session_memory()["recent_user_request"] == "previous words"
    assert calls[-1][0] == "previous words"
    lexical = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    assert target not in lexical.session_memory(current_text=query)["memory_summary"]


def test_semantic_candidates_are_filtered_before_encoding_and_rebuilt_after_mutations(tmp_path, monkeypatch):
    from orchestrator.runtime import memory

    now = memory.now_ms()
    monkeypatch.setattr(memory, "now_ms", lambda: now)
    path = tmp_path / "profile"
    calls = []
    state = ConversationStateManager(
        durable_memory_enabled=True, durable_memory_path=path, memory_encoder=_encoder_for("corrected", calls),
    )
    owner = "person:primary"
    state.record_personal_fact(sid="turn", key="topic", text="withdrawn")
    state._memory_store.add(MemoryEntry(scope="session", kind="note", text="secret", disclosure_scope="private"))
    state._memory_store.add(MemoryEntry(scope="session", kind="note", text="old", expires_ms=now - 1))
    for audience in ([], ["person:b"], [owner, "person:b"]):
        assert not state.activated_memory_context(activation_texts=["signal"], audience_refs=audience)["entries"]
    assert calls == []
    state.session_memory(current_text="question")
    assert calls.pop() == ["question", "withdrawn"]
    writer = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    writer.record_personal_fact(sid="correction", key="topic", text="corrected")
    state.activated_memory_context(activation_texts=["observation"], audience_refs=[owner])
    assert calls.pop() == ["observation", "corrected"]
    assert writer.forget_durable_memory(key="topic") == 1
    state.session_memory(current_text="trigger")
    writer.record_personal_fact(sid="new", key="topic", text="expiring")
    now += 366 * 86400000
    state.session_memory(current_text="trigger")
    assert calls == []


def test_hybrid_keeps_subject_key_and_role_precedence():
    from shared.chromie_contracts.memory import role_memory_entries

    calls = []
    state = ConversationStateManager(memory_encoder=_encoder_for("high cosine", calls))
    store = state._memory_store
    store.add(MemoryEntry(scope="session", kind="preference", key="loudness", text="low"))
    store.add(MemoryEntry(scope="session", kind="note", text="observed", subject_refs=["person:a"],
                          disclosure_scope="public"))
    for i in range(16):
        store.add(MemoryEntry(scope="session", kind="note", key=f"other_{i}", text="high cosine"))
    entries = state.activated_memory_context(activation_texts=["loudness"], activation_subject_refs=["person:a"])
    assert [r["text"] for r in entries["entries"][:3]] == ["observed", "low", "high cosine"]
    session = state.session_memory(current_text="question")
    assert role_memory_entries({"session_memory": session}, role="umi") == []
    session = state.session_memory(current_text="loudness")
    assert role_memory_entries({"session_memory": session}, role="umi")[0]["text"] == "low"


def test_unusable_embedding_batch_exactly_restores_lexical_result_without_private_logging(caplog):
    import numpy as np

    def unavailable(_):
        raise RuntimeError("private model payload")

    state = ConversationStateManager()
    for text in ("direct match", "sensitive", "noise"):
        state._memory_store.add(MemoryEntry(scope="session", kind="note", text=text))
    expected = state.session_memory(current_text="direct")
    for invalid in (unavailable, lambda _: np.ones((3, 4)), lambda _: np.ones(4), lambda _: np.zeros((4, 2)),
                    lambda _: np.full((4, 2), np.nan), lambda _: np.full((4, 2), np.inf)):
        state.memory_encoder = invalid
        assert state.session_memory(current_text="direct") == expected
    assert caplog.text.count("memory_semantic_fallback") == 6
    assert "private model payload" not in caplog.text and "sensitive" not in caplog.text


def test_hybrid_no_cue_and_over_capacity_skip_encoding(caplog):
    calls = []
    state = ConversationStateManager(max_memory_entries=100, memory_encoder=_encoder_for("first", calls))
    for i in range(97):
        state._memory_store.add(MemoryEntry(scope="session", kind="note", text=f"record {i}"))
    assert state.session_memory()["active_memory"]["entries"][-1]["text"] == "record 96"
    assert state.session_memory(current_text="record 23")["active_memory"]["entries"][0]["text"] == "record 23"
    assert not calls and "reason=capacity" in caplog.text


def test_cosine_floor_rejects_weak_hits_and_is_scale_independent():
    import numpy as np
    from orchestrator.runtime.memory_embeddings import semantic_scores

    rows = [{"text": "marginal"}, {"text": "relevant"}, {"text": "opposite"}]
    vectors = np.array([[3, 0], [48, 88], [6, 8], [-2, 0]])
    assert semantic_scores(lambda _: vectors, "cue", rows) == [0.0, 0.6, 0.0]


def test_correction_or_expiry_during_encoding_cannot_reappear_in_snapshot(tmp_path, monkeypatch, caplog):
    import json
    import numpy as np
    from orchestrator.runtime import memory

    path = tmp_path / "profile"
    now = memory.now_ms()
    monkeypatch.setattr(memory, "now_ms", lambda: now)
    writer = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    writer.record_personal_fact(sid="s", key="location", text="superseded value")
    calls = []

    def correct_during_batch(texts):
        nonlocal now
        calls.append(len(texts))
        writer.record_personal_fact(sid="s2", key="location", text="corrected value")
        now += 20
        return np.ones((len(texts), 2))

    state = ConversationStateManager(
        durable_memory_enabled=True, durable_memory_path=path, memory_encoder=correct_during_batch,
    )
    state._memory_store.add(MemoryEntry(scope="session", kind="note", text="expired value", expires_ms=now + 10))
    snapshot = json.dumps(state.snapshot(current_text="location"))
    assert calls == [3]
    assert "superseded value" not in snapshot and "expired value" not in snapshot
    assert "corrected value" in snapshot
    assert "reason=candidates_changed" in caplog.text


def test_offline_retrieval_comparison_keeps_fallback_separate_from_matching(tmp_path):
    from benchmarks.modules.memory_retrieval import measure

    calls = []
    sample = {
        "queries": [["fixture", "folded blanket", "blanket", None, "something warm"]],
        "distractors": [f"other {i}" for i in range(14)],
        "unrelated": ["test control"],
    }
    report = measure(tmp_path / "profile", sample, "newest", _encoder_for("folded blanket", calls))
    assert report["restricted_checks"] == 4
    assert len(calls) == 6
    for role in ("umi", "ga", "planner"):
        keyword = report["metrics"]["keyword"]["paraphrase"][role]
        assert keyword["matched"] == 0 and keyword["selected"] == 2
        assert report["metrics"]["hybrid"]["paraphrase"][role]["matched"] == 2
        assert report["metrics"]["hybrid"]["unrelated"][role]["any_match"] == 2


def _batch_encoder():
    import numpy as np
    from orchestrator.runtime.memory_embeddings import LocalMemoryEncoder

    class Batches(LocalMemoryEncoder):
        def __init__(self):
            self.calls = []

        def __call__(self, texts):
            self.calls.append(tuple(texts))
            # Vary each row with its batch neighbours, like quantized inference.
            rows = []
            for start in range(0, len(texts), 8):
                group = texts[start:start + 8]
                seed = sum(sum(map(ord, text)) for text in group)
                rows.extend([[seed % 11 + 1, sum(map(ord, text)) % 13] for text in group])
            return np.asarray(rows)

    return Batches()


def test_cache_keeps_query_batch_intact_and_invalidates_on_store_and_identity_changes(tmp_path, monkeypatch):
    from orchestrator.runtime import memory

    now = memory.now_ms()
    monkeypatch.setattr(memory, "now_ms", lambda: now)
    encoder = _batch_encoder()
    path = tmp_path / "profile"
    state = ConversationStateManager(memory_encoder=encoder, durable_memory_enabled=True, durable_memory_path=path)
    writer = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    for index in range(16):
        writer.record_personal_fact(sid="s", key=f"key_{index}", text=f"fact {index}")

    def read(query, rows):
        count = len(encoder.calls)
        result = state.session_memory(current_text=query)
        assert [len(call) for call in encoder.calls[count:]] == rows
        return result

    first = read("cold", [17])
    assert read("cold", []) == first
    warm = read("different words", [8])
    assert encoder.calls[-1][1:] == encoder.calls[0][1:8]
    reference = ConversationStateManager(memory_encoder=_batch_encoder(), durable_memory_enabled=True,
                                         durable_memory_path=path)
    assert warm == reference.session_memory(current_text="different words")
    assert [v.shape for v in state._vectors._batches.values()] == [(8, 2), (1, 2)]
    assert all(not v.flags.writeable and v.base is None for v in state._vectors._batches.values())
    writer.record_personal_fact(sid="s", key="key_12", text="replacement")
    read("different words", [16])
    assert "replacement" in encoder.calls[-1] and "fact 12" not in encoder.calls[-1]
    writer.forget_durable_memory(key="key_12")
    read("different words", [16])
    assert "replacement" not in encoder.calls[-1]
    state._memory_store.add(MemoryEntry(scope="session", kind="note", text="temporary", expires_ms=now + 10))
    assert state._vectors._projection is None
    read("different words", [9])
    now += 11
    read("different words", [8])
    state.speaker_person_refs = ["person:guest"]
    assert not read("different words", [])["extracted_memory"]
    assert state._vectors._projection is None
    state.speaker_person_refs = ["person:primary"]
    read("different words", [16])
    state.start_new_conversation(reason="test")
    assert state._vectors._projection is None
    read("different words", [16])
    encoder = _batch_encoder()
    state.memory_encoder = encoder
    read("different words", [16])
    state.clear_durable_memory()
    assert state._vectors._projection is None
    assert not read("different words", [])["extracted_memory"]


def test_cache_separates_identical_public_rows_by_audience_and_encoder_contract():
    state = ConversationStateManager()
    for i in range(12):
        state._memory_store.add(MemoryEntry(scope="session", kind="note", text=f"visible {i}", disclosure_scope="public"))
    encoder = _batch_encoder()
    state.memory_encoder = encoder
    for audience in (["person:a"], ["person:a"], ["person:b"], [], ["person:a"]):
        state.activated_memory_context(activation_texts=["signal"], audience_refs=audience)
    assert [len(call) for call in encoder.calls] == [13, 13, 13, 13]
    calls = []
    state.memory_encoder = _encoder_for("visible 1", calls)
    for cue in ("one", "one", "two"):
        state.session_memory(current_text=cue)
    assert [len(call) for call in calls] == [13, 13]


def test_async_retrieval_rechecks_profile_and_conversation_after_worker_returns(tmp_path, caplog):
    import asyncio
    import threading
    import numpy as np

    async def run():
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        release = threading.Event()
        main_thread = threading.get_ident()
        path = tmp_path / "profile"
        writer = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
        writer.record_personal_fact(sid="s", key="preference", text="old preference")

        def blocked(texts):
            assert threading.get_ident() != main_thread
            loop.call_soon_threadsafe(entered.set)
            assert release.wait(3)
            return np.ones((len(texts), 2))

        state = ConversationStateManager(memory_encoder=blocked, durable_memory_enabled=True, durable_memory_path=path)
        for reset in (False, True):
            release.clear()
            entered.clear()
            task = asyncio.create_task(state.prepare_memory(current_text="cue"))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                if reset:
                    state.start_new_conversation(reason="changed")
                else:
                    writer.record_personal_fact(sid="s2", key="preference", text="new preference")
            finally:
                release.set()
            assert await task is not reset
            assert state._vectors._projection is None
            summary = state.session_memory(current_text="cue")["memory_summary"]
            assert "new preference" in summary and "old preference" not in summary

    asyncio.run(run())
    assert "reason=candidates_changed" in caplog.text


def test_async_timeout_and_busy_paths_are_lexical_without_late_publication(monkeypatch, caplog):
    import asyncio
    import threading
    import numpy as np
    from orchestrator.runtime import memory_embeddings

    async def run():
        calls = []
        release = threading.Event()

        def blocked(texts):
            calls.append(len(texts))
            assert release.wait(3)
            return np.ones((len(texts), 2))

        state = ConversationStateManager()
        state._memory_store.add(MemoryEntry(scope="session", kind="note", text="private payload"))
        expected = state.session_memory(current_text="cue")
        state.memory_encoder = blocked
        monkeypatch.setattr(memory_embeddings, "_RETRIEVAL_TIMEOUT", 0.02)
        try:
            assert await state.prepare_memory(current_text="cue")
            assert await state.prepare_memory(current_text="next")
            assert state.session_memory(current_text="cue") == expected
            job = state._vectors._pending
        finally:
            release.set()
        await asyncio.wait_for(job, 2)
        assert state._vectors._projection is None and calls == [2]
        monkeypatch.setattr(memory_embeddings, "_RETRIEVAL_TIMEOUT", 1)
        assert await state.prepare_memory(current_text="cue")
        assert state._vectors._projection is not None and calls == [2, 2]

    asyncio.run(run())
    assert "reason=timeout" in caplog.text and "reason=busy" in caplog.text
    assert "private payload" not in caplog.text


def test_routed_turn_cancellation_during_encoding_releases_admission_and_discards_scores():
    import asyncio
    import threading
    from unittest.mock import AsyncMock
    import numpy as np

    async def run():
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        release = threading.Event()

        def blocked(texts):
            loop.call_soon_threadsafe(entered.set)
            assert release.wait(3)
            return np.ones((len(texts), 2))

        host = bare_voice_assistant()
        state = ConversationStateManager(memory_encoder=blocked)
        state._memory_store.add(MemoryEntry(scope="session", kind="note", text="existing"))
        host.conversation_state = state
        host.get_http_session = AsyncMock(return_value=object())
        host.session_log = lambda *args: None
        lifecycle = host.input_turn_lifecycle
        task = asyncio.create_task(host.handle_routed_text("What did I say earlier?", "one", channel="text"))
        lifecycle.register_turn(task, "one")
        try:
            await asyncio.wait_for(entered.wait(), 2)
            job = state._vectors._pending
            assert lifecycle.admission_lock.locked()
            assert lifecycle.request_turn_cancellation(excluding=None, cancel_all=True, reason="stop") == ("one",)
            await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 1)
            assert task.cancelled() and not lifecycle.admission_lock.locked()
        finally:
            release.set()
            lifecycle.unregister_turn(task)
        await asyncio.wait_for(job, 2)
        assert state.get_history() == [] and state._vectors._projection is None

    asyncio.run(run())


def test_async_scoring_matches_full_batches_and_survives_malformed_warm_results(tmp_path, caplog):
    import asyncio
    from benchmarks.modules.memory_retrieval import measure

    sample = {
        "queries": [["example", "left side", "left", "which side", "where to sit"]],
        "distractors": [f"other {i}" for i in range(14)],
        "unrelated": ["independent question"],
    }
    encoder = _batch_encoder()
    with asyncio.Runner() as runner:
        report = measure(tmp_path / "profile", sample, "oldest", encoder, runner=runner)
    assert report["latency"]["async_reuse"]["n"] == 8
    assert [len(call) for call in encoder.calls].count(8) == 6

    async def run():
        import numpy as np

        class InvalidWarm(type(encoder)):
            def __call__(self, texts):
                if texts[0] == "second":
                    return np.full((len(texts), 2), np.nan)
                return super().__call__(texts)

        state = ConversationStateManager()
        for i in range(12):
            state._memory_store.add(MemoryEntry(scope="session", kind="note", text=f"item {i}"))
        lexical = state.session_memory(current_text="second")
        model = InvalidWarm()
        state.memory_encoder = model
        assert await state.prepare_memory(current_text="first")
        assert await state.prepare_memory(current_text="second")
        assert state.session_memory(current_text="second") == lexical
        assert state._vectors._projection is None
        assert await state.prepare_memory(current_text="third")
        assert [len(call) for call in model.calls] == [13, 13]

    asyncio.run(run())
    assert "reason=ValueError" in caplog.text


def test_incremental_scoring_matches_full_after_disjoint_edits_and_reordering():
    from orchestrator.runtime.memory import MemoryPromptBuilder
    from orchestrator.runtime.memory_embeddings import semantic_scores

    encoder = _batch_encoder()
    state = ConversationStateManager(memory_encoder=encoder, max_memory_entries=48)
    store = state._memory_store
    for i in range(48):
        store.add(MemoryEntry(scope="session", kind="note", key=f"k{i}", text=f"value {i}"))

    def compare(expected):
        encoder.calls.clear()
        session = state.session_memory(current_text="same query")
        _, visible = MemoryPromptBuilder.eligible(store, state._durable_memory, state._dialogue_audience())
        assert [len(call) for call in encoder.calls] == [expected]
        assert state._vectors._projection.scores == semantic_scores(_batch_encoder(), "same query", visible)
        reference = ConversationStateManager(memory_encoder=_batch_encoder(), max_memory_entries=48)
        reference._memory_store.replace(store.entries())
        assert reference.session_memory(current_text="same query") == session

    compare(49)
    for i in (8, 9, 32):
        store.add(MemoryEntry(scope="session", kind="note", key=f"k{i}", text=f"edited {i}"))
    compare(24)
    assert encoder.calls[-1][8:10] == ("value 7", "edited 8")
    assert encoder.calls[-1][16:18] == ("value 31", "edited 32")
    # The same ordered batch can move as a unit, but its score moves with it.
    rows = store.entries()
    store.replace(rows[:7] + rows[15:23] + rows[7:15] + rows[23:])
    compare(8)
    store.add(MemoryEntry(scope="session", kind="note", key="new", text="evicts first"))
    compare(49)
    store.remove(key="new")
    compare(8)


def test_incremental_release_on_correction_removal_expiry_and_reset(monkeypatch):
    import weakref
    from orchestrator.runtime import memory

    now = memory.now_ms()
    monkeypatch.setattr(memory, "now_ms", lambda: now)
    state = ConversationStateManager(memory_encoder=_batch_encoder(), max_memory_entries=40)
    store = state._memory_store
    for i in range(39):
        store.add(MemoryEntry(scope="session", kind="note", key=f"k{i}", text=f"value {i}",
                              expires_ms=now + 10 if i == 18 else None))
    state.session_memory(current_text="cue")
    blocks = [weakref.ref(block) for block in state._vectors._batches.values()]
    assert len(blocks) == 4
    store.add(MemoryEntry(scope="session", kind="note", key="k8", text="corrected"))
    assert [b() is None for b in blocks] == [True, False, False, False]
    store.remove(key="k28")
    assert [b() is None for b in blocks] == [True, False, True, False]
    now += 11
    store.prune_expired()
    assert [b() is None for b in blocks] == [True, True, True, False]
    state.start_new_conversation(reason="test")
    assert all(b() is None for b in blocks)


@pytest.mark.parametrize("durable", [False, True])
@pytest.mark.parametrize("operation", ["correct", "withdraw"])
def test_delivered_fact_update_retires_cached_batch_and_fallback_cue(tmp_path, durable, operation):
    import weakref
    from shared.chromie_contracts.social_cognition import SocialPersonalFact

    encoder = _batch_encoder()
    state = ConversationStateManager(
        memory_encoder=encoder, durable_memory_enabled=durable, durable_memory_path=tmp_path / "profile.json",
    )
    for i in range(23):
        state.record_personal_fact(sid=f"original-{i}", key=f"slot{i}", text=f"synthetic value {i}")
    active = state.session_memory(current_text="slot10")["active_memory"]["entries"]
    target = next(row for row in active if row["key"] == "slot10")
    blocks = [weakref.ref(block) for block in state._vectors._batches.values()]
    correcting = operation == "correct"
    words = "I now prefer a blue cabin." if correcting else "Please withdraw that record."
    state.record_user_turn("edit", words)
    write = state.personal_fact_writer("edit", state.conversation_id, {target["id"]: target})
    proposal = SocialPersonalFact(
        stated=correcting, update=operation, target_id=target["id"], source_quote=words,
        text=words if correcting else None, source_responsibility_refs=["r1"],
    )
    assert write(proposal)
    assert not write(proposal)
    assert [block() is None for block in blocks] == [True, False]
    assert not state._dialogue_query(None)
    state.session_memory(current_text="slot10")
    assert len(encoder.calls[-1]) == 16
    assert "synthetic value 10" not in encoder.calls[-1]


def test_incremental_cache_invalidates_before_concurrent_replacement_can_publish():
    import asyncio
    import threading

    async def run():
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        release = threading.Event()

        class Slow(type(_batch_encoder())):
            def __call__(self, texts):
                if texts[0] == "waiting":
                    loop.call_soon_threadsafe(entered.set)
                    assert release.wait(3)
                return super().__call__(texts)

        encoder = Slow()
        state = ConversationStateManager(memory_encoder=encoder, max_memory_entries=40)
        store = state._memory_store
        for i in range(39):
            store.add(MemoryEntry(scope="session", kind="note", key=f"k{i}", text=f"value {i}"))
        await state.prepare_memory(current_text="initial")
        store.add(MemoryEntry(scope="session", kind="note", key="k9", text="first edit"))
        task = asyncio.create_task(state.prepare_memory(current_text="waiting"))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            store.add(MemoryEntry(scope="session", kind="note", key="k29", text="newer edit"))
        finally:
            release.set()
        assert await task
        assert state._vectors._projection is None
        assert len(state._vectors._batches) == 2
        await state.prepare_memory(current_text="retry from caller")
        assert [len(call) for call in encoder.calls] == [40, 16, 24]
        assert "first edit" in encoder.calls[-1] and "newer edit" in encoder.calls[-1]
        assert "value 29" not in encoder.calls[-1]

    asyncio.run(run())


def test_incremental_benchmark_requires_real_batch_savings_and_counts_shifted_rows():
    import asyncio
    import json
    from benchmarks.modules.memory_retrieval import DATA, _updates

    with asyncio.Runner() as runner:
        results = _updates(json.loads(DATA.read_bytes()), _batch_encoder(), runner, 30)
    assert results["correct_middle"]["encoded_rows"] == [16]
    assert results["append"]["encoded_rows"] == [16]
    assert results["remove_last"]["encoded_rows"] == [15]
    assert results["rotate_first"]["encoded_rows"] == [31]
    assert results["rotate_first"]["total_rows"] == [31]
    assert all(case["incremental"]["n"] == 20 for case in results.values())
