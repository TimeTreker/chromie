from __future__ import annotations

import json
import stat
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from orchestrator.runtime.conversation_state import ConversationStateManager
from shared.chromie_contracts.memory import MemoryUpdateProposal


class DurableProfileMemoryTests(unittest.TestCase):
    def test_contract_requires_explicit_consent_key_and_retention(self) -> None:
        with self.assertRaises(ValidationError):
            MemoryUpdateProposal.model_validate(
                {
                    "scope": "profile",
                    "kind": "preference",
                    "key": "tea",
                    "text": "The user prefers jasmine tea.",
                    "persistence_policy": "durable_with_explicit_consent",
                }
            )
        proposal = MemoryUpdateProposal.model_validate(
            {
                "scope": "profile",
                "kind": "preference",
                "key": "tea",
                "text": "The user prefers jasmine tea.",
                "persistence_policy": "durable_with_explicit_consent",
                "consent_basis": "explicit_current_turn",
                "retention_days": 365,
            }
        )
        self.assertEqual(proposal.operation, "remember")

    def test_profile_memory_survives_session_reset_and_reloads(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            manager = ConversationStateManager(
                durable_memory_enabled=True,
                durable_memory_path=path,
            )
            manager.record_interaction_response(
                "sid-1",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "extracted_memory",
                            "key": "tea_preference",
                            "value": {
                                "scope": "profile",
                                "kind": "preference",
                                "key": "tea_preference",
                                "text": "The user prefers jasmine tea without sugar.",
                                "persistence_policy": "durable_with_explicit_consent",
                                "consent_basis": "explicit_current_turn",
                                "retention_days": 365,
                                "confidence": 0.96,
                            },
                        }
                    ]}
                },
            )
            self.assertTrue(path.is_file())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            manager.start_new_conversation(reason="explicit_reset")
            durable = manager.session_memory()["durable_profile_memory"]["entries"]
            self.assertEqual(durable[0]["key"], "tea_preference")

            restored = ConversationStateManager(
                durable_memory_enabled=True,
                durable_memory_path=path,
            )
            self.assertIn(
                "jasmine tea",
                restored.session_memory()["memory_summary"],
            )
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(
                payload["entries"][0]["consent_basis"],
                "explicit_current_turn",
            )

    def test_relational_memory_does_not_piggyback_on_profile_durability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            manager = ConversationStateManager(
                durable_memory_enabled=True,
                durable_memory_path=path,
            )
            manager.record_interaction_response(
                "sid-social",
                {
                    "metadata": {
                        "memory_updates": [
                            {
                                "type": "extracted_memory",
                                "value": {
                                    "scope": "profile",
                                    "kind": "person_relationship",
                                    "key": "anna_relationship",
                                    "text": "Anna is Chromie's friend.",
                                    "relation": "friend",
                                    "subject_refs": ["person:anna"],
                                    "disclosure_scope": "public",
                                    "persistence_policy": "durable_with_explicit_consent",
                                    "consent_basis": "explicit_current_turn",
                                    "retention_days": 365,
                                },
                            }
                        ]
                    }
                },
            )

            # PSM-2 deliberately keeps relational Memory out of the owner-profile
            # durable channel until principal/privacy/deletion policy is qualified.
            self.assertEqual(
                manager.session_memory()["durable_profile_memory"]["entries"],
                [],
            )
            self.assertFalse(path.exists())

    def test_explicit_forget_and_clear_are_durable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            manager = ConversationStateManager(
                durable_memory_enabled=True,
                durable_memory_path=path,
            )
            for key in ("one", "two"):
                manager.record_interaction_response(
                    "sid",
                    {
                        "metadata": {"memory_updates": [
                            {
                                "type": "extracted_memory",
                                "key": key,
                                "value": {
                                    "scope": "profile",
                                    "kind": "fact",
                                    "key": key,
                                    "text": f"Profile fact {key}.",
                                    "persistence_policy": "durable_with_explicit_consent",
                                    "consent_basis": "explicit_current_turn",
                                    "retention_days": 30,
                                },
                            }
                        ]}
                    },
                )
            manager.record_interaction_response(
                "sid",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "durable_memory_forget",
                            "key": "one",
                            "value": {
                                "operation": "forget",
                                "scope": "profile",
                                "kind": "fact",
                                "key": "one",
                                "text": "Forget profile fact one.",
                                "persistence_policy": "durable_with_explicit_consent",
                                "consent_basis": "explicit_current_turn",
                            },
                        }
                    ]}
                },
            )
            self.assertEqual(
                [item["key"] for item in manager.snapshot()["durable_profile_memory"]["entries"]],
                ["two"],
            )
            manager.record_interaction_response(
                "sid",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "durable_memory_clear",
                            "value": {
                                "operation": "clear_profile",
                                "scope": "profile",
                                "kind": "note",
                                "text": "Clear all saved profile memory.",
                                "persistence_policy": "durable_with_explicit_consent",
                                "consent_basis": "explicit_current_turn",
                            },
                        }
                    ]}
                },
            )
            self.assertEqual(
                manager.snapshot()["durable_profile_memory"]["entries"],
                [],
            )

    def test_forget_without_retained_consent_evidence_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            manager = ConversationStateManager(
                durable_memory_enabled=True,
                durable_memory_path=path,
            )
            manager.record_interaction_response(
                "sid",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "extracted_memory",
                            "value": {
                                "scope": "profile",
                                "kind": "fact",
                                "key": "keep",
                                "text": "Keep this fact.",
                                "persistence_policy": "durable_with_explicit_consent",
                                "consent_basis": "explicit_current_turn",
                                "retention_days": 30,
                            },
                        }
                    ]}
                },
            )
            manager.record_interaction_response(
                "sid",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "durable_memory_forget",
                            "key": "keep",
                            "value": {
                                "operation": "forget",
                                "scope": "profile",
                                "kind": "fact",
                                "key": "keep",
                                "text": "Forget this fact.",
                                "persistence_policy": "durable_with_explicit_consent",
                            },
                        }
                    ]}
                },
            )
            self.assertEqual(
                [
                    item["key"]
                    for item in manager.snapshot()["durable_profile_memory"]["entries"]
                ],
                ["keep"],
            )

    def test_enabled_store_rejects_profile_entry_without_current_turn_consent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            manager = ConversationStateManager(
                durable_memory_enabled=True,
                durable_memory_path=path,
            )
            manager.record_interaction_response(
                "sid",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "extracted_memory",
                            "value": {
                                "scope": "profile",
                                "kind": "fact",
                                "key": "missing-consent",
                                "text": "This must not be persisted.",
                                "persistence_policy": "durable_with_explicit_consent",
                                "retention_days": 30,
                            },
                        }
                    ]}
                },
            )
            self.assertFalse(path.exists())
            self.assertEqual(
                manager.snapshot()["durable_profile_memory"]["entries"],
                [],
            )

    def test_disabled_profile_memory_never_writes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            manager = ConversationStateManager(
                durable_memory_enabled=False,
                durable_memory_path=path,
            )
            manager.record_interaction_response(
                "sid",
                {
                    "metadata": {"memory_updates": [
                        {
                            "type": "extracted_memory",
                            "value": {
                                "scope": "profile",
                                "kind": "fact",
                                "key": "secret",
                                "text": "A durable fact.",
                                "persistence_policy": "durable_with_explicit_consent",
                                "retention_days": 30,
                            },
                        }
                    ]}
                },
            )
            self.assertFalse(path.exists())
            self.assertEqual(manager.snapshot()["durable_profile_memory"]["entries"], [])


def _updates(*items: dict) -> dict:
    return {"metadata": {"memory_updates": list(items)}}


class PersonalFactTests(unittest.TestCase):
    """Owner decisions 2026-10-26/27: a fact a person tells about their life is kept the way a friend
    remembers, without asking, and belongs to that person."""

    FACT = {"type": "personal_fact", "key": "workplace", "text": "The person works in Shanghai."}

    def manager(self, directory: str, *, enabled: bool = True) -> ConversationStateManager:
        return ConversationStateManager(
            durable_memory_enabled=enabled, durable_memory_path=Path(directory) / "profile.json",
        )

    @staticmethod
    def kept(manager: ConversationStateManager) -> list[dict]:
        return [entry for entry in manager.session_memory()["active_memory"]["entries"]
                if entry.get("key") == "workplace"]

    def test_a_told_fact_is_kept_for_that_person_across_conversations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = self.manager(directory)
            manager.record_interaction_response("sid-1", _updates(self.FACT))
            [kept] = manager.snapshot()["durable_profile_memory"]["entries"]
            self.assertEqual((kept["key"], kept["text"], kept["consent_basis"], kept["audience_refs"]),
                             ("workplace", "The person works in Shanghai.", "volunteered_current_turn",
                              ["person:primary"]))
            manager.start_new_conversation(reason="test")
            reloaded = self.manager(directory)
            [entry] = self.kept(reloaded)
            self.assertEqual(entry["memory_tier"], "long_term")
            self.assertIn("umi", entry["cognitive_roles"])
            # Another person's conversation never sees it.
            reloaded.speaker_person_refs = ["person:dad"]
            self.assertEqual(self.kept(reloaded), [])

    def test_a_changed_fact_replaces_the_kept_one(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = self.manager(directory)
            for text in ("The person works in Shanghai.", "The person works in Hangzhou."):
                manager.record_interaction_response("sid", _updates({**self.FACT, "text": text}))
            [kept] = manager.snapshot()["durable_profile_memory"]["entries"]
            self.assertEqual(kept["text"], "The person works in Hangzhou.")

    def test_two_people_can_update_and_forget_the_same_attribute_independently(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            first, second = self.manager(directory), self.manager(directory)
            second.speaker_person_refs = ["person:second"]
            for state, text in [(first, "I work in Leeds."), (second, "I work in Bath.")]:
                state.record_interaction_response("source", _updates({**self.FACT, "text": text}))
            self.assertEqual(["I work in Leeds."], [v["text"] for v in self.kept(first)])
            self.assertEqual(["I work in Bath."], [v["text"] for v in self.kept(second)])
            self.assertEqual(2, len({v["id"] for v in self.manager(directory)._durable_memory.snapshot()}))
            self.assertEqual(1, second.forget_durable_memory(key="workplace"))
            self.assertEqual(["I work in Leeds."], [v["text"] for v in self.kept(self.manager(directory))])
            self.assertEqual([], self.kept(second))

    def test_clear_preserves_another_person_and_correction_preserves_a_legacy_identifier(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = self.manager(directory)
            state.record_interaction_response("old", _updates(self.FACT))
            path = Path(directory) / "profile.json"
            payload = json.loads(path.read_text())
            payload["entries"][0]["id"] = "old-profile-id"
            path.write_text(json.dumps(payload))
            state.record_interaction_response("new", _updates({**self.FACT, "text": "I moved."}))
            self.assertEqual(["old-profile-id"], [e["id"] for e in self.kept(state)])
            state.speaker_person_refs = ["person:second"]
            state.record_interaction_response("theirs", _updates({**self.FACT, "text": "I work in Bath."}))
            self.assertEqual(1, state.clear_durable_memory())
            self.assertEqual(["I moved."], [e["text"] for e in self.kept(self.manager(directory))])

    def test_an_unresolved_speaker_cannot_clear_a_persons_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = self.manager(directory)
            state.record_interaction_response("source", _updates(self.FACT))
            state.speaker_person_refs = ["person:first", "person:second"]
            self.assertEqual(0, state.clear_durable_memory())
            self.assertEqual(0, state.forget_durable_memory(key="workplace"))
            self.assertEqual(1, len(self.kept(self.manager(directory))))

    def test_a_failed_disk_write_does_not_appear_as_a_successful_update(self) -> None:
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            state = self.manager(directory)
            state.record_interaction_response("initial", _updates(self.FACT))
            with patch("orchestrator.runtime.memory.atomic_write_json", side_effect=OSError), self.assertRaises(OSError):
                state.record_interaction_response("correction", _updates({**self.FACT, "text": "I moved."}))
            self.assertEqual([self.FACT["text"]], [r["text"] for r in state._durable_memory.snapshot()])

    def test_without_profile_memory_it_lasts_for_the_conversation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = self.manager(directory, enabled=False)
            manager.record_interaction_response("sid", _updates(self.FACT))
            self.assertEqual([entry["memory_tier"] for entry in self.kept(manager)], ["working"])
            self.assertFalse((Path(directory) / "profile.json").exists())



def _preference(text):
    return _updates({"type": "extracted_memory", "value": {
        "scope": "profile", "kind": "preference", "key": "temperature", "text": text,
        "persistence_policy": "durable_with_explicit_consent", "consent_basis": "explicit_current_turn",
        "retention_days": 30,
    }})


def test_explicit_preferences_require_one_speaker(tmp_path):
    for speakers in ([], ["person:a", "person:b"], [""]):
        state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile")
        state.speaker_person_refs = speakers
        state.record_interaction_response("ambiguous", _preference("unknown person's preference"))
        assert state._durable_memory.snapshot() == []


def test_explicit_preferences_with_same_key_are_private_after_restart(tmp_path):
    def manager(person):
        state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile")
        state.speaker_person_refs = [person]
        return state

    manager("person:a").record_interaction_response("first", _preference("cooler"))
    manager("person:b").record_interaction_response("second", _preference("warmer"))
    for person, own, other in (("person:a", "cooler", "warmer"), ("person:b", "warmer", "cooler")):
        state = manager(person)
        context = state.session_memory()
        assert own in context["memory_summary"]
        assert other not in json.dumps(context)
        assert own not in json.dumps(state.activated_memory_context(audience_refs=[person, "person:guest"]))
    assert manager("person:b").forget_durable_memory(key="temperature") == 1
    assert "cooler" in manager("person:a").session_memory()["memory_summary"]


def test_legacy_profile_requires_primary_audience_and_keeps_id_on_update(tmp_path):
    path = tmp_path / "profile"
    old = _preference("historical")["metadata"]["memory_updates"][0]["value"]
    path.write_text(json.dumps({"schema_version": 1, "entries": [{**old, "id": "historical-id"}]}))
    before = path.read_bytes()
    state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    assert path.read_bytes() == before
    assert "historical" in state.session_memory()["memory_summary"]
    for audience in ([], ["person:guest"], ["person:primary", "person:guest"]):
        assert "historical" not in json.dumps(state.activated_memory_context(audience_refs=audience))
    state.record_interaction_response("correction", _preference("updated"))
    [row] = state._durable_memory.snapshot()
    assert (row["id"], row["text"]) == ("historical-id", "updated")


def test_model_supplied_identity_cannot_choose_a_profile(tmp_path):
    state = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile")
    forged = _preference("forged")
    forged["metadata"]["memory_updates"][0]["value"].update(
        relation="self_fact", subject_refs=["person:guest"], audience_refs=["person:guest"],
        source_person_refs=["person:guest"], disclosure_scope="shared_with_audience",
    )
    state.record_interaction_response("forged", forged)
    assert state._durable_memory.snapshot() == []



def test_restarted_recall_under_pressure_expiry_and_mixed_audience(tmp_path, monkeypatch):
    from functools import partial
    from orchestrator.runtime import memory
    from shared.chromie_contracts.memory import role_memory_entries
    from tests.test_social_world_ingress import participant_dialogue

    open_dialogue = partial(participant_dialogue, tmp_path / "profile")
    now = memory.now_ms()
    monkeypatch.setattr(memory, "now_ms", lambda: now)
    people = ["person:a", "person:b"]
    for index, person in enumerate(people):
        state = open_dialogue(person, [person])
        for key, text in [("seat", "座椅加热"), ("tea", "green tea"),
                          *[(f"note_{n}", f"unrelated {n}") for n in range(14)]]:
            response = _preference(f"{person} {text}")
            response["metadata"]["memory_updates"][0]["value"].update(key=key, retention_days=index + 1)
            state.record_interaction_response(key, response)

    for person in people:
        for cue, key in (("座椅", "seat"), ("tea", "tea")):
            for audience in ([person], people):
                session = open_dialogue(person, audience).session_memory(current_text=cue)
                for role in ("umi", "ga", "planner"):
                    rows = role_memory_entries({"session_memory": session}, role=role)
                    if len(audience) > 1:
                        assert rows == []
                    else:
                        assert rows[0]["key"] == key
                        assert all(item["subject_refs"] == [person] for item in rows)

    now += 86400000
    assert open_dialogue(people[0], [people[0]]).session_memory()["active_memory"]["entries"] == []
    assert open_dialogue(people[1], [people[1]]).session_memory()["active_memory"]["entries"]
    now += 86400000
    assert open_dialogue(people[1], [people[1]]).session_memory()["active_memory"]["entries"] == []
    assert json.loads((tmp_path / "profile").read_text())["entries"] == []


def test_full_profile_preserves_other_people_and_permits_updates_and_deletion(tmp_path):
    path = tmp_path / "profile"

    def manager(person):
        state = ConversationStateManager(
            durable_memory_enabled=True, durable_memory_path=path, durable_memory_max_entries=1,
        )
        state.speaker_person_refs = [person]
        return state

    manager("person:a").record_interaction_response("first", _preference("cooler"))
    before = path.read_bytes()
    second = manager("person:b")
    second.record_interaction_response("second", _preference("warmer"))
    assert path.read_bytes() == before
    assert second.snapshot()["durable_profile_memory"]["last_error"] == "profile_capacity_reached"
    assert second.clear_durable_memory() == 0
    first = manager("person:a")
    first.record_interaction_response("correction", _preference("even cooler"))
    assert "even cooler" in first.session_memory()["memory_summary"]
    assert first.clear_durable_memory() == 1
    second.record_interaction_response("retry", _preference("warmer"))
    assert "warmer" in second.session_memory()["memory_summary"]
    assert second.snapshot()["durable_profile_memory"]["last_error"] is None


def test_lowering_profile_capacity_does_not_rewrite_or_truncate_other_owners(tmp_path):
    path = tmp_path / "profile"
    manager = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path)
    for person in ("person:a", "person:b"):
        manager.speaker_person_refs = [person]
        manager.record_interaction_response(person, _preference(person))
    before = path.read_bytes()
    smaller = ConversationStateManager(
        durable_memory_enabled=True, durable_memory_path=path, durable_memory_max_entries=1,
    )
    assert path.read_bytes() == before
    assert smaller.snapshot()["durable_profile_memory"]["entries"] == []
    assert smaller.snapshot()["durable_profile_memory"]["last_error"]
    assert path.read_bytes() == before


def test_overflowing_profile_batch_is_atomic_and_expiry_releases_space(tmp_path, monkeypatch):
    from orchestrator.runtime import memory

    now = memory.now_ms()
    monkeypatch.setattr(memory, "now_ms", lambda: now)
    path = tmp_path / "profile"
    profile = memory.ProtectedDurableMemoryStore(enabled=True, path=path, max_entries=1)

    def fact(person, text):
        return memory.person_fact_entry(
            person_ref=person, key="language", text=text, sid="turn", durable=True,
        )

    original = fact("person:a", "first")
    assert profile.add_many([original]) == 1
    before = path.read_bytes()
    assert profile.add_many([fact("person:a", "change"), fact("person:b", "new")]) == 0
    assert profile.snapshot()[0]["text"] == "first"
    assert path.read_bytes() == before
    assert not profile.add_if_current(fact("person:b", "new"), profile.revision())
    now = original.expires_ms
    assert profile.add_many([fact("person:b", "new")]) == 1
    assert [row["text"] for row in profile.snapshot()] == ["new"]


if __name__ == "__main__":
    unittest.main()
