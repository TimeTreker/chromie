from __future__ import annotations

import pytest

from orchestrator.runtime.situation import build_social_perception_situation_observation
from shared.chromie_contracts.situation import SituationSourceRef
from shared.chromie_contracts.social_world import (
    TrustedPersonPresence,
    TrustedSocialPerceptionObservation,
)


def perception(*, audience=None, status="resolved", confidence=0.94):
    source = SituationSourceRef(
        kind="perception", reference_id="camera-frame-7", owner="trusted_presence_adapter"
    )
    return TrustedSocialPerceptionObservation(
        observation_id="social-frame-7",
        source_id="trusted_presence_adapter",
        source_revision=7,
        source_refs=[source],
        people=[
            TrustedPersonPresence(
                subject_ref="person:dad" if status == "resolved" else "candidate:track-4",
                presence="entered",
                identity_status=status,
                identity_confidence=confidence,
                epistemic_status="established" if status == "resolved" else "provisional",
                source_refs=[source.reference_id],
            )
        ],
        audience_refs=audience or [],
    )


def test_trusted_social_perception_projects_source_truth_without_behavior() -> None:
    observed = perception(audience=["person:dad", "self:chromie"])
    situation = build_social_perception_situation_observation(observed)

    assert situation.goal_ids == []
    assert situation.projection.audience_refs == ["person:dad", "self:chromie"]
    values = {(item.relation, item.value) for item in situation.projection.interpretations}
    assert ("social.presence", "entered") in values
    assert ("social.identity_resolution", "resolved:0.940") in values
    assert all("greet" not in item.relation for item in situation.projection.interpretations)


def test_uncertain_identity_stays_candidate_in_situation() -> None:
    situation = build_social_perception_situation_observation(
        perception(status="candidate", confidence=0.41)
    )
    subject_refs = {item.subject_ref for item in situation.projection.interpretations}
    assert subject_refs == {"candidate:track-4"}
    assert any(item.value == "candidate:0.410" for item in situation.projection.interpretations)


def test_audience_must_come_from_present_source_truth() -> None:
    with pytest.raises(ValueError, match="audience refs"):
        perception(audience=["person:someone-not-observed", "self:chromie"])


@pytest.mark.parametrize("case", ["candidate", "stale", "partial", "contradictory"])
def test_incomplete_or_uncertain_presence_never_unlocks_restricted_memory(case):
    observed = perception(audience=["person:dad"])
    person = observed.people[0]
    guest = person.model_copy(update={"subject_ref": "person:guest"})
    people = {
        "candidate": [person.model_copy(update={"identity_status": "candidate"})],
        "stale": [person.model_copy(update={"epistemic_status": "stale"})],
        "partial": [person, guest],
        "contradictory": [person, person.model_copy(update={"presence": "left"})],
    }[case]
    observation = TrustedSocialPerceptionObservation.model_validate({**observed.model_dump(), "people": people})
    scene = build_social_perception_situation_observation(observation)
    assert scene.projection.audience_refs == []
    assert scene.projection.interpretations


@pytest.mark.parametrize("invalid", [["person:dad", ""], "person:dad", [1], ["person:dad "]])
def test_incomplete_audience_identifiers_are_not_normalized_into_a_disclosure_grant(invalid):
    with pytest.raises(ValueError, match="audience refs"):
        perception(audience=invalid)


def participant_dialogue(path, speaker, people):
    from orchestrator.runtime.conversation_state import ConversationStateManager

    observed = perception()
    entries = [observed.people[0].model_copy(update={"subject_ref": person}) for person in people]
    observation = TrustedSocialPerceptionObservation.model_validate({
        **observed.model_dump(), "people": entries, "audience_refs": people,
    })
    return ConversationStateManager.for_participants(
        observation=observation, speaker_ref=speaker, durable_memory_enabled=True,
        durable_memory_path=path,
    )


def test_trusted_speaker_is_independent_of_audience_and_accounts_do_not_share_history(tmp_path):
    from functools import partial
    from shared.chromie_contracts.memory import role_memory_entries

    state = partial(participant_dialogue, tmp_path / "profile")

    def save(manager, fact):
        manager.record_accepted_user_turn("source", fact)
        manager.record_interaction_response("source", {"metadata": {"memory_updates": [
            {"type": "personal_fact", "key": "seat", "text": fact},
        ]}})

    first, second = "person:a", "person:b"
    together = state(first, [second, first])
    save(together, "prefers shade")
    assert together.resolved_speaker() == first
    assert together.session_memory()["active_memory"]["entries"] == []
    assert together.snapshot()["durable_profile_memory"]["entries"] == []
    alone = state(second, [second])
    assert alone.get_history() == []
    save(alone, "prefers sunlight")
    for person, expected in ((first, "prefers shade"), (second, "prefers sunlight")):
        reloaded = state(person, [person])
        assert not reloaded.get_history()
        for role in ("umi", "ga", "planner"):
            [row] = role_memory_entries(reloaded.snapshot(), role=role)
            assert row["text"] == expected and row["subject_refs"] == [person]
    for unresolved in (state(None, [first]), state(second, [first]), state(first, [first, second])):
        assert unresolved.session_memory()["active_memory"]["entries"] == []
    assert state(None, [first]).clear_durable_memory() == 0
    assert state(first, [first]).clear_durable_memory() == 1
    assert "prefers sunlight" in state(second, [second]).session_memory()["memory_summary"]


def test_missing_or_candidate_identity_never_defaults_to_the_primary_account(tmp_path):
    from orchestrator.runtime.conversation_state import ConversationStateManager

    for observation in (None, perception(audience=["candidate:track-4"], status="candidate")):
        state = ConversationStateManager.for_participants(
            observation=observation, speaker_ref="candidate:track-4",
            durable_memory_enabled=True, durable_memory_path=tmp_path / "profile",
        )
        assert state.resolved_speaker() is None
        state.record_interaction_response("unknown", {"metadata": {"memory_updates": [
            {"type": "personal_fact", "key": "temperature", "text": "cool"},
        ]}})
        assert not (tmp_path / "profile").exists()


def test_session_preference_cannot_bypass_audience_or_survive_a_new_conversation():
    from orchestrator.runtime.conversation_state import ConversationStateManager

    observed = perception(audience=["person:dad"])
    state = ConversationStateManager.for_participants(observation=observed, speaker_ref="person:dad")
    state.record_interaction_response("one", {"metadata": {"memory_updates": [
        {"type": "memory_entry", "value": {"kind": "preference", "scope": "session", "text": "language"}},
    ]}})
    assert state.session_memory()["active_memory"]["entries"][0]["text"] == "language"
    assert not state.activated_memory_context(audience_refs=["person:guest"])["entries"]
    state.start_new_conversation(reason="idle")
    assert state.resolved_speaker() is None
    assert state.session_memory()["active_memory"]["entries"] == []


def test_scoped_participants_do_not_restore_unowned_persistent_goals():
    from orchestrator.runtime.conversation_state import ConversationStateManager

    with pytest.raises(ValueError, match="persistent Goals"):
        ConversationStateManager.for_participants(
            observation=perception(audience=["person:dad"]), speaker_ref="person:dad", task_store_enabled=True,
        )
