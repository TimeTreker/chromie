from __future__ import annotations

import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator

from agent.app.social_cognition import SocialCognitionResolver, social_cognition_response_schema
from agent.app.capabilities.validator import validate_args_for_schema
from shared.chromie_contracts.social_cognition import SocialCognitionRequest, SocialCommunicativeAct
from tests.test_situational_cognition import goal_free_observation
from tests.voice_assistant_test_support import bare_voice_assistant
from orchestrator.runtime import planner_advance_projection


class Model:
    def __init__(self, output):
        self.output = output
        self.calls = []

    async def generate(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        return copy.deepcopy(self.output)


class Catalog:
    async def prompt_entries(self, **kwargs):
        return []


@pytest.mark.parametrize("trigger", ["interpretation", "goal_state", "work_state", "evidence", "situation"])
@pytest.mark.parametrize("memory_field", ["memory_candidates", "self_memory_candidates"])
def test_native_memory_proposals_require_situation_authority(trigger, memory_field):
    from tests.test_situational_cognition import request_for

    current = request_for(goal_free_observation())
    if trigger != "situation":
        current = current.model_copy(update={"trigger": trigger, "source_turn": {"turn_id": "source"}})
    schema = social_cognition_response_schema(current, [])
    proposal = {"text": "A shared event.", "source_refs": current.source_refs,
                "subject_refs": ["person:dad"]}
    if memory_field == "self_memory_candidates":
        proposal.update(kind="self_concern", subject_refs=["self:chromie"])
    raw = {"disposition": "silence", "activities": [], "reason_summary": "No interruption needed.",
           memory_field: [proposal]}
    for contract in (schema, {"$defs": schema["$defs"], "oneOf": schema["oneOf"]}):
        assert (not list(Draft202012Validator(contract).iter_errors(raw))) == (trigger == "situation")


@pytest.mark.parametrize("need_count", [0, 1, 3])
@pytest.mark.parametrize("deep", [False, True])
def test_native_decision_states_preserve_pending_needs_and_unresolved_cognition(need_count, deep):
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    needs = [SocialCommunicationNeed(need_id=f"need:{i}", owner="planner", kind="answer",
        reference_id="plan:1", source_goal_ids=["goal:1"]) for i in range(need_count)]
    current = request(communication_needs=needs)
    schema = social_cognition_response_schema(current, [], deep=deep)
    # Exercise complete native alternatives without relying on if/then support.
    native = {"$defs": schema["$defs"], "oneOf": schema["oneOf"]}
    for state in ("communicate", "silence", "deliberate"):
        for coverage in ("covered", "pending", "empty"):
            raw = response(addressed_need_ids=[need.need_id for need in needs])
            raw.update(disposition=state,
                activities=raw["activities"] if state == "communicate" else [],
                need_outcomes={} if coverage == "empty" else {need.need_id: coverage for need in needs})
            expected = (not deep and (not need_count or coverage == "empty")) if state == "deliberate" else (
                not need_count or (coverage != "empty" and (state == "communicate" or coverage == "pending")))
            for contract in (schema, native):
                assert (not list(Draft202012Validator(contract).iter_errors(raw))) == expected, (state, coverage)
    # No unresolved decision may author memory, even when it has no needs.
    unresolved = {"disposition": "deliberate", "activities": [], "reason_summary": "Unresolved.",
                  "need_outcomes": {}, "memory_candidates": [{}]}
    assert list(Draft202012Validator(native).iter_errors(unresolved))


@pytest.mark.parametrize("phase", ["pre_action", "final"])
def test_native_act_alternatives_preserve_upstream_delivery_order(phase):
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    current = request(communication_needs=[SocialCommunicationNeed(
        need_id="ordered", owner="planner", kind="answer", reference_id="plan:1",
        source_goal_ids=["goal:1"], delivery_phase=phase,
    )])
    schema = social_cognition_response_schema(current, [])
    valid = response(function="respond", delivery_phase=phase, addressed_need_ids=["ordered"])
    valid["need_outcomes"] = {"ordered": "covered"}
    Draft202012Validator(schema).validate(valid)
    # Test the concrete native alternatives independently of if/then support.
    for actual in ("immediate", "pre_action", "final"):
        act = copy.deepcopy(valid["activities"][0])
        act["delivery_phase"] = actual
        accepted = []
        for branch in schema["$defs"]["SocialCommunicativeAct"]["oneOf"]:
            native = copy.deepcopy(branch)
            native.pop("allOf", None)
            native["$defs"] = schema["$defs"]
            accepted.append(not list(Draft202012Validator(native).iter_errors(act)))
        assert any(accepted) == (actual == phase)
        # Unbound optional communication does not inherit the Need's barrier.
        act["addressed_need_ids"] = []
        optional = {**valid, "activities": [act], "need_outcomes": {"ordered": "pending"}}
        Draft202012Validator(schema).validate(optional)


def request(**changes):
    return SocialCognitionRequest(
        request_id="sc-test", trigger="work_state", source_refs=["work:1"],
        goal_ids=["goal:1"], context={"work": [{"id": "work:1", "status": "running"}],
                                     "active_goal_snapshots": [{"goal_id": "goal:1", "status": "active"}]},
    ).model_copy(update=changes)


def response(**changes):
    act = {"activity_id": "sc-act", "text": "还在进行中。", "function": "inform",
           "truth_stage": "context_grounded", "source_goal_ids": ["goal:1"]}
    act.update(changes)
    # An ingress decision states whether a lasting preference was kept (2026-10-23) and whether
    # the person told a lasting fact about their life (2026-10-26).
    return {"disposition": "communicate", "activities": [act], "reason_summary": "Meaningful progress.",
            "preference_memory_candidates": [], "personal_fact": {"stated": False}}


@pytest.mark.parametrize("state", ["queued", "playing", "completed", "interrupted", "failed"])
def test_delivery_projection_preserves_social_facts_without_mutating_trusted_request(state):
    from agent.app.social_cognition import social_cognition_prompt

    ledger = {"events": [{"status": state, "text": "A grounded update.",
                         "metadata": {"communicative_activity_ids": ["act:1"]}}]}
    plan = {
        "plan_id": "plan:walk", "planner_tier": "fast", "disposition": "execute",
        "coverage": "complete", "goal_ids": ["goal:1"], "goal_summary": "Walk left.",
        "steps": [{"step_id": "walk", "capability_id": "soridormi.walk_velocity",
                   "source_goal_ids": ["goal:1"], "args": {"yaw_radps": 0.4, "duration_s": 2},
                   "timing": "sequential", "step_purpose": "achieve_effect",
                   "reason_summary": "Carry out the requested walk."}],
        "parameter_resolutions": [{"step_id": "walk", "parameter": "yaw_radps",
                                   "strategy": "intent", "value": 0.4}],
        "selected_agent_skills": [{"skill_id": "locomotion"}],
    }
    current = request(context={"interaction_context": ledger,
                               "active_goal_snapshots": [{"goal_id": "goal:1", "status": "active"}],
                               "other_evidence": {"status": "unknown", "value": "retain exactly"},
                               "canonical_plan_resolution": plan})
    before = current.model_dump(mode="json")
    digest = current.snapshot_digest()
    prompt = social_cognition_prompt(current, [], num_ctx=8192)
    packet = json.loads(prompt.split("Trusted interaction snapshot:\n", 1)[1])
    assert next(iter(packet)) == "interaction_context"
    opportunity_text = prompt.split("Immediate interaction opportunity:\n", 1)[1].split("\nTrusted interaction snapshot:\n", 1)[0]
    assert json.loads(opportunity_text)["kind"] == "trusted_state_change"
    projected = packet["request"]
    assert "interaction_context" not in projected["context"]
    assert packet["interaction_context"] == ledger
    assert projected["context"]["other_evidence"] == {"status": "unknown", "value": "retain exactly"}
    social_plan = projected["context"]["canonical_plan_resolution"]
    assert social_plan["plan_id"] == "plan:walk"
    assert social_plan["goal_summary"] == "Walk left."
    assert social_plan["steps"] == [{"step_id": "walk", "source_goal_ids": ["goal:1"],
                                      "timing": "sequential", "step_purpose": "achieve_effect",
                                      "reason_summary": "Carry out the requested walk."}]
    rendered = json.dumps(social_plan, ensure_ascii=False)
    assert "soridormi.walk_velocity" not in rendered
    assert "yaw_radps" not in rendered
    assert "parameter_resolutions" not in social_plan
    assert "selected_agent_skills" not in social_plan
    assert current.model_dump(mode="json") == before
    assert current.snapshot_digest() == digest


def test_social_authority_does_not_confuse_high_level_work_with_raw_motor_control():
    from agent.app.social_cognition import SOCIAL_COGNITION_AUTHORITY_PROMPT

    prompt = SOCIAL_COGNITION_AUTHORITY_PROMPT.lower()
    assert "high-level requested work such as walking, turning" in prompt
    assert "is not raw motor control" in prompt
    assert "must never be declared unavailable or unsafe" in prompt


def test_social_authority_keeps_probabilistic_evidence_uncertain():
    """SC authors the words, so the evidence-certainty rule lives in SC, not the Planner."""
    from agent.app.social_cognition import SOCIAL_COGNITION_AUTHORITY_PROMPT

    prompt = SOCIAL_COGNITION_AUTHORITY_PROMPT.lower()
    assert "keep the certainty the evidence has" in prompt
    assert "never as certainty" in prompt
    assert "keep cited numbers exactly as supplied" in prompt


def test_fresh_turn_prompt_frontloads_social_opportunity_without_duplicate_source_or_empty_needs():
    from agent.app.social_cognition import social_cognition_prompt
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    current = SocialCognitionRequest(
        request_id="sc-fresh", trigger="interpretation", source_refs=["turn:1"],
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="turn left", confidence=1.0,
            source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"},
        )],
        source_turn={
            "schema_version": 1, "turn_id": "turn:1", "language": "en-US",
            "original_text": "turn left", "original_text_sha256": "a" * 64,
            "authority": "read_only_source_provenance",
        },
        context={
            "user_turn_envelope": {"large": "trusted transport copy"},
            "user_turn_schema_version": 1,
            "work_decision_pending": True,
            "interaction_context": {"already_spoken": [], "pending_speech": []},
        },
    )
    prompt = social_cognition_prompt(current, [], num_ctx=8192)
    packet = json.loads(prompt.split("Trusted interaction snapshot:\n", 1)[1])
    opportunity = json.loads(
        prompt.split("Immediate interaction opportunity:\n", 1)[1].split("\nTrusted interaction snapshot:\n", 1)[0]
    )
    assert opportunity == {
        "fresh_addressed_turn": True,
        "kind": "fresh_addressed_turn",
        "reply_already_pending_or_delivered": False,
        "work_decision_pending": True,
    }
    projected = packet["request"]
    assert "communication_needs" not in projected
    assert "user_turn_envelope" not in projected["context"]
    assert "user_turn_schema_version" not in projected["context"]
    assert projected["source_turn"]["original_text"] == "turn left"
    assert current.context["user_turn_envelope"] == {"large": "trusted transport copy"}


def test_social_authority_treats_fresh_task_request_as_interaction_not_silence_by_default():
    from agent.app.social_cognition import SOCIAL_COGNITION_AUTHORITY_PROMPT

    prompt = SOCIAL_COGNITION_AUTHORITY_PROMPT.lower()
    assert "fresh addressed turn is itself an interaction opportunity" in prompt
    assert "task-oriented content, physical work, or absence of a planner communication need" in prompt
    assert "never remove this independent interaction duty" in prompt
    assert "produce at least one brief truthful acknowledgement" in prompt
    assert "planner never grants or withholds your communication authority" in prompt
    assert "do not explain a communication or silence decision by saying planner authorized" in prompt


def test_fresh_addressed_task_cannot_silently_disappear_while_work_runs_in_parallel():
    from agent.app.social_cognition import validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    responsibility = CognitiveResponsibilityProposal(
        local_ref="r1", outcome="nod six times",  confidence=1.0,
    )
    current = SocialCognitionRequest(
        request_id="sc-parallel-ack", trigger="interpretation", source_refs=["turn:1"],
        responsibilities=[responsibility],
        source_turn={"turn_id": "turn:1", "original_text": "nod your head 6 times please"},
        context={
            "work_decision_pending": True,
            "interaction_context": {"already_spoken": [], "pending_speech": []},
        },
    )
    schema = social_cognition_response_schema(current, [])
    silence = {"disposition": "silence", "activities": [], "reason_summary": "Wait for Planner.",
               "preference_memory_candidates": [], "personal_fact": {"stated": False}}
    assert list(Draft202012Validator(schema).iter_errors(silence))
    with pytest.raises(ValueError, match="requires acknowledgement"):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(silence), current, [])

    acknowledgement = response(
        text="Okay.",
        function="acknowledge",
        truth_stage="pre_evidence",
        progress_kind="acknowledge_work",
        source_goal_ids=[],
        source_responsibility_refs=["r1"],
    )
    Draft202012Validator(schema).validate(acknowledgement)

    duplicate = current.model_copy(deep=True, update={
        "context": {
            **current.context,
            "interaction_context": {
                "already_spoken": [],
                "pending_speech": [{"text": "Okay."}],
            },
        },
    })
    duplicate_schema = social_cognition_response_schema(duplicate, [])
    Draft202012Validator(duplicate_schema).validate(silence)


def test_social_auxiliary_anchor_is_mechanical_parent_linkage() -> None:
    from agent.app.social_cognition import _materialize_communicative_auxiliary_anchors
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    raw = response(
        text="Hi!",
        function="acknowledge",
        source_goal_ids=[],
        auxiliary_activities=[{
            "auxiliary_activity_id": "wave-1",
            "capability_id": "test.wave",
            "anchor_kind": "plan_step",
            "anchor_id": "wrong-parent",
            "args": {},
        }],
    )

    materialized = _materialize_communicative_auxiliary_anchors(raw)

    auxiliary = materialized["activities"][0]["auxiliary_activities"][0]
    assert auxiliary["anchor_kind"] == "communicative_act"
    assert auxiliary["anchor_id"] == materialized["activities"][0]["activity_id"]
    # The semantic expression choice itself is unchanged and the DTO now accepts it.
    assert auxiliary["capability_id"] == "test.wave"
    SocialCognitionOutput.model_validate(materialized)


@pytest.mark.asyncio
async def test_shared_goal_state_is_read_only_input_and_complete_decision_is_one_call():
    current = request()
    before = current.model_dump()
    model = Model(response())
    deep = Model({})
    result = await SocialCognitionResolver(model, Catalog(), deep_model=deep).resolve(current)
    assert result.activities[0].text == "还在进行中。"
    assert result.snapshot_digest == current.snapshot_digest()
    assert result.semantic_owner == "social_cognition"
    assert result.model_call_count == len(model.calls) == 1
    assert deep.calls == []
    assert current.model_dump() == before
    assert "active_goal_snapshots" in model.calls[0][0]


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [2, 8])
async def test_repeated_words_keep_distinct_act_identity_without_a_single_act_cap(count):
    current = request(context={"history": [{"role": "user", "text": f"Say hello {count} times."}]})
    raw = {"disposition": "communicate", "reason_summary": "The person explicitly requested repetition.",
        "activities": [response(activity_id=f"hello:{index}", text="Hello.")["activities"][0]
                       for index in range(count)]}
    model = Model(raw)
    result = await SocialCognitionResolver(model, Catalog()).resolve(current)
    assert [act.text for act in result.activities] == ["Hello."] * count
    assert len({act.activity_id for act in result.activities}) == count
    assert len(model.calls) == 1

    # A repeated identity is an invalid complete result even when words match.
    # It must never become partial delivery or a second semantic model call.
    raw["activities"][1]["activity_id"] = raw["activities"][0]["activity_id"]
    repeated = Model(raw)
    deeper = Model(response())
    with pytest.raises(ValueError, match="Activity IDs must be unique"):
        await SocialCognitionResolver(repeated, Catalog(), deep_model=deeper).resolve(current)
    assert len(repeated.calls) == 1 and deeper.calls == []


@pytest.mark.asyncio
async def test_environment_can_initiate_without_gi_or_fake_goal():
    observation = goal_free_observation()
    current = SocialCognitionRequest(
        request_id="arrival", trigger="situation", source_refs=observation.source_refs,
        situation=observation.projection, context={"active_goal_snapshots": []},
    )
    model = Model(response(source_goal_ids=[], text="欢迎回来。"))
    result = await SocialCognitionResolver(model, Catalog()).resolve(current)
    assert result.activities[0].text == "欢迎回来。"
    assert current.responsibilities == []
    assert current.source_turn == {}
    assert result.activities[0].source_goal_ids == []


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [
    ("source_goal_ids", ["foreign"]), ("evidence_refs", ["invented"]),
    ("source_responsibility_refs", ["invented"]), ("addressed_need_ids", ["invented"]),
])
async def test_unknown_provenance_fails_before_resolution_without_retry(field, value):
    model = Model(response(**{field: value}))
    with pytest.raises(ValueError):
        await SocialCognitionResolver(model, Catalog()).resolve(request())
    assert len(model.calls) == 1


@pytest.mark.asyncio
async def test_no_capability_catalog_cannot_produce_gesture():
    model = Model(response(auxiliary_activities=[{
        "auxiliary_activity_id": "nod", "capability_id": "soridormi.nod",
        "anchor_kind": "communicative_act", "anchor_id": "sc-act", "args": {},
    }]))
    with pytest.raises(ValueError):
        await SocialCognitionResolver(model, Catalog()).resolve(request())


@pytest.mark.asyncio
async def test_an_act_covering_a_need_carries_that_need_s_bindings():
    """Live 2026-10-13 (val_cookie_en, run-6 failure notice): the reply covered its need
    but omitted the need's Goal or Responsibility, and Host rejected the whole reply
    (422). The bindings follow mechanically from the need the act addresses."""
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(
        need_id="need:declined", owner="runtime", kind="result", reference_id="plan:1",
        source_goal_ids=["goal:1"], source_responsibility_refs=["r1"],
        facts={"value_declined": True, "reason": "It would deceive someone."},
    )
    current = request(
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="Tell my brother the dog ate his cookie.",
             value_review=True,
            source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"},
        )],
        communication_needs=[need],
    )
    raw = response(activity_id="decline", text="I won't tell him that; it isn't true.", function="respond",
                   source_goal_ids=[], addressed_need_ids=[need.need_id])
    raw["need_outcomes"] = {need.need_id: "covered"}
    result = await SocialCognitionResolver(Model(raw), Catalog()).resolve(current)
    [act] = result.activities
    assert (act.source_goal_ids, act.source_responsibility_refs) == (["goal:1"], ["r1"])


def test_pending_planning_prevents_story_fulfillment_until_its_answer_need():
    """Live 2026-10-13 (val_story_en): UMI scoped "Tell me a short story" as goal; the
    decoder still offered a direct answer at ingress, which Host rejects (422). The
    decoder now offers respond/ask only for turn-local speech, and the act's function
    comes before its words so an answer is never written and relabelled."""
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    def ingress(scope):
        return request(trigger="interpretation", goal_ids=[], source_turn={"turn_id": "t"}, context={"work_decision_pending": scope == "goal", "pending_work_responsibility_refs": ["r1"] if scope == "goal" else []},
                       responsibilities=[CognitiveResponsibilityProposal(
                           local_ref="r1", outcome="Tell a short story about a cat.",
                            value_review=False,
                           source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"})])

    def act(function):
        return {"disposition": "communicate", "reason_summary": "Reply.", "preference_memory_candidates": [],
                "personal_fact": {"stated": False}, "activities": [{
            "activity_id": "a1", "text": "Once upon a time...", "function": function,
            "truth_stage": "context_grounded", "progress_kind": None,
            "source_responsibility_refs": ["r1"], "source_goal_ids": [], "evidence_refs": [],
            "addressed_need_ids": [], "repair_of_activity_ids": [], "auxiliary_activities": []}]}

    goal_scoped = social_cognition_response_schema(ingress("goal"), [])
    turn_scoped = social_cognition_response_schema(ingress("turn"), [])
    assert not Draft202012Validator(goal_scoped).is_valid(act("respond"))
    receipt = act("acknowledge")
    receipt["activities"][0].update(truth_stage="pre_evidence", progress_kind="think")
    assert Draft202012Validator(goal_scoped).is_valid(receipt)
    assert Draft202012Validator(turn_scoped).is_valid(act("respond"))
    for branch in goal_scoped["$defs"]["SocialCommunicativeAct"]["oneOf"]:
        assert list(branch["properties"])[:2] == ["function", "text"]


def test_terminal_work_failure_result_need_cannot_choose_silence():
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(
        need_id="need:failure", owner="runtime", kind="result",
        source_goal_ids=["goal:1"], reference_id="work_failure:turn:planner",
        facts={"status": "failed", "known_cause": "The proposed actions were inconsistent.", "required_result_update": True},
        delivery_phase="immediate",
    )
    current = request(
        communication_needs=[need],
        context={
            "work": [{"id": "work:1", "status": "failed"}],
            "active_goal_snapshots": [{"goal_id": "goal:1", "status": "active"}],
            "work_failure": {
                "status": "failed",
                "known_cause": "The proposed actions were inconsistent.",
            },
        },
    )
    schema = social_cognition_response_schema(current, [])
    assert "silence" not in schema["properties"]["disposition"]["enum"]
    assert schema["properties"]["need_outcomes"]["properties"][need.need_id]["const"] == "covered"


@pytest.mark.parametrize("trigger", ["work_state", "evidence"])
@pytest.mark.parametrize("prohibited", [False, True])
def test_terminal_failure_silence_control_matches_native_agent_and_host_checks(trigger, prohibited):
    from agent.app.social_cognition import _social_work_delivery_notice, validate_social_cognition_output
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    need = SocialCommunicationNeed(
        need_id="need:failed", owner="runtime", kind="result", reference_id="plan:1",
        source_goal_ids=["goal:1"], facts={"status": "failed", "required_result_update": True},
    )
    current = request(trigger=trigger, communication_needs=[need], context={
        "user_turn_envelope": {
            "admission": "reflex_and_admit" if prohibited else "admit",
            "reflex": {"action": "interrupt", "should_speak": False},
        },
        "work_failure": {"status": "failed"},
    })
    raw = {"disposition": "silence", "activities": [], "need_outcomes": {need.need_id: "pending"},
           "reason_summary": "The failure remains recorded; obey the protective output control."}
    schema = social_cognition_response_schema(current, [])
    assert (need.need_id in _social_work_delivery_notice(current)) == (trigger == "work_state" and not prohibited)
    assert Draft202012Validator(schema).is_valid(raw) is prohibited
    result = SocialCognitionResolution(
        **raw, request_id=current.request_id, snapshot_digest=current.snapshot_digest(), model_call_count=1,
    )
    if prohibited:
        validate_social_cognition_output(SocialCognitionOutput.model_validate(raw), current, [])
        result.validate_request(current)
        assert result.need_outcomes[need.need_id] == "pending"
    else:
        with pytest.raises(ValueError):
            result.validate_request(current)


def test_an_act_binds_its_needs_before_its_words():
    """Live 2026-10-15 (body_backflip_zh): one sentence answered "can you?" and said the
    limitation, but it was written before its bindings and bound to the answer only; the
    limitation that had to be said stayed unbound and Host rejected the reply (422)."""
    from shared.chromie_contracts.json_schema import expose_intersection_shapes
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    answer = SocialCommunicationNeed(
        need_id="need:answer", owner="planner", kind="answer", source_goal_ids=["goal:1"],
        reference_id="plan:1", facts={"role": "complete_response"}, delivery_phase="immediate",
    )
    limitation = SocialCommunicationNeed(
        need_id="need:limit", owner="planner", kind="result", source_goal_ids=["goal:1"],
        reference_id="plan:1", facts={"disposition": "unavailable", "unresolved": ["backflip"]},
    )
    schema = social_cognition_response_schema(request(communication_needs=[answer, limitation]), [])
    expose_intersection_shapes(schema)
    for branch in schema["$defs"]["SocialCommunicativeAct"]["oneOf"]:
        # The decoder follows the exposed native shape; both must bind before wording.
        for shape in (branch, *branch.get("anyOf", [])):
            order = list(shape["properties"])
            assert order.index("addressed_need_ids") < order.index("text")
            assert order.index("delivery_phase") < order.index("text")


def test_the_first_act_names_the_limitation_that_must_be_said():
    """Live 2026-10-20 (body_backflip_zh): "我不会后空翻，因为我没有那个能力。" said the
    limitation, but its act named only the answer need; the limitation had to be said, so
    Host rejected the reply (422). The first act now names it before its words."""
    from agent.app.social_cognition import _downgrade_unsupported_need_coverage, validate_social_cognition_output
    from shared.chromie_contracts.json_schema import expose_intersection_shapes
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    answer = SocialCommunicationNeed(
        need_id="need:answer", owner="planner", kind="answer", source_goal_ids=["goal:1"],
        reference_id="plan:1", facts={"role": "complete_response"}, delivery_phase="immediate",
    )
    limitation = SocialCommunicationNeed(
        need_id="need:limit", owner="planner", kind="result", source_goal_ids=["goal:1"],
        reference_id="plan:1", facts={"disposition": "unavailable", "unresolved": ["backflip"]},
    )
    current = request(communication_needs=[answer, limitation])
    schema = social_cognition_response_schema(current, [])
    native = copy.deepcopy(schema)
    expose_intersection_shapes(native)

    def reply(*addressed):
        said = response(activity_id="no-backflip", text="我不会后空翻。", function="respond",
                        addressed_need_ids=list(addressed), delivery_phase="immediate")
        said["need_outcomes"] = {"need:answer": "covered", "need:limit": "covered"}
        return said

    for validator in (Draft202012Validator(schema), Draft202012Validator(native)):
        assert not validator.is_valid(reply("need:answer"))
        assert validator.is_valid(reply("need:limit", "need:answer"))

    def host(raw):  # coverage without a naming act is downgraded first, as on the live path
        validate_social_cognition_output(
            _downgrade_unsupported_need_coverage(SocialCognitionOutput.model_validate(raw)), current, [])

    with pytest.raises(ValueError, match="limitation result need"):
        host(reply("need:answer"))
    host(reply("need:limit", "need:answer"))


def test_prior_acknowledgement_cannot_cover_later_terminal_failure():
    from agent.app.social_cognition import social_cognition_prompt, validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    need = SocialCommunicationNeed(
        need_id="need:failure", owner="runtime", kind="result",
        source_goal_ids=["goal:1"], source_responsibility_refs=["r1"],
        reference_id="work_failure:turn:goal_association",
        facts={"status": "failed", "required_result_update": True},
    )
    current = request(
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="Bring a bottle of water to the user.",

            source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"},
        )],
        communication_needs=[need],
        context={
            "work_failure": {"status": "failed", "effect_execution": "not_authorized_or_not_completed"},
            "interaction_context": {"already_spoken": [{
                "text": "Got it.", "metadata": {
                    "communicative_activity_ids": ["ack"], "addressed_need_ids": [],
                },
            }]},
        },
    )
    schema = social_cognition_response_schema(current, [])
    prompt = social_cognition_prompt(current, [], num_ctx=4096)
    assert "Current terminal result need:" in prompt
    assert "do not ask them to repeat or rephrase" in prompt
    old_ack = response(activity_id="ack", text="Got it.",
                       addressed_need_ids=[need.need_id], source_responsibility_refs=["r1"])
    old_ack["need_outcomes"] = {need.need_id: "covered"}
    assert not Draft202012Validator(schema).is_valid(old_ack)
    with pytest.raises(ValueError, match="prior communicative act"):
        validate_social_cognition_output(
            SocialCognitionOutput.model_validate(old_ack), current, [],
        )

    failure_update = response(
        activity_id="failure-update", text="I understood, but I couldn't complete the request.",
        addressed_need_ids=[need.need_id], source_responsibility_refs=["r1"],
    )
    failure_update["need_outcomes"] = {need.need_id: "covered"}
    assert Draft202012Validator(schema).is_valid(failure_update)
    validate_social_cognition_output(
        SocialCognitionOutput.model_validate(failure_update), current, [],
    )

    already_reported = current.model_copy(update={"context": {
        **current.context,
        "interaction_context": {"already_spoken": [{
            "text": failure_update["activities"][0]["text"],
            "metadata": {
                "communicative_activity_ids": ["failure-update"],
                "addressed_need_ids": [need.need_id],
            },
        }]},
    }})
    repeat_schema = social_cognition_response_schema(already_reported, [])
    assert Draft202012Validator(repeat_schema).is_valid(failure_update)
    validate_social_cognition_output(
        SocialCognitionOutput.model_validate(failure_update), already_reported, [],
    )


@pytest.mark.parametrize("owner,facts", [
    ("planner", {"goal_id": "goal:1", "disposition": "unavailable", "coverage": "uncertain",
                 "unresolved": ["No Capability can fly to the ceiling."]}),
    ("planner", {"goal_id": "goal:1", "disposition": "refused", "coverage": "uncertain"}),
    ("runtime", {"value_declined": {"verdict": "decline", "reason": "It is not mine to take."}}),
])
def test_limitation_result_is_said_in_this_turn_not_left_pending(owner, facts):
    """Live 2026-10-11: two of three "cannot do" turns left the Planner limitation
    pending behind an earlier acknowledgement, so the person heard only "Okay"."""
    from agent.app.social_cognition import social_cognition_prompt, validate_social_cognition_output
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    need = SocialCommunicationNeed(need_id="need:limit", owner=owner, kind="result",
                                   source_goal_ids=["goal:1"], reference_id="plan:1", facts=facts)
    from agent.app.social_cognition import _social_output_notice
    notice = _social_output_notice(request(communication_needs=[need]), counted=True, deep=False)
    assert ("explicitly say it is private" in notice) == (owner == "planner")
    assert ("Never suggest the person or someone else" in notice) == (owner == "planner")
    acknowledged = {"interaction_context": {"already_spoken": [{
        "text": "Okay.", "metadata": {"communicative_activity_ids": ["ack"], "addressed_need_ids": []}}]}}
    current = request(communication_needs=[need], context=acknowledged)
    schema = social_cognition_response_schema(current, [])
    assert "silence" not in schema["properties"]["disposition"]["enum"]
    assert schema["properties"]["need_outcomes"]["properties"][need.need_id]["const"] == "covered"
    assert "Current limitation result need:" in social_cognition_prompt(current, [], num_ctx=4096)
    pending = response(activity_id="ack", text="Okay.")
    pending["need_outcomes"] = {need.need_id: "pending"}
    with pytest.raises(ValueError, match="limitation result need"):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(pending), current, [])
    old_ack = response(activity_id="ack", text="Okay.", addressed_need_ids=[need.need_id])
    old_ack["need_outcomes"] = {need.need_id: "covered"}
    assert not Draft202012Validator(schema).is_valid(old_ack)
    with pytest.raises(ValueError, match="prior communicative act"):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(old_ack), current, [])
    said = response(activity_id="limit", text="I can't fly up to the ceiling.", addressed_need_ids=[need.need_id])
    said["need_outcomes"] = {need.need_id: "covered"}
    assert Draft202012Validator(schema).is_valid(said)
    validate_social_cognition_output(SocialCognitionOutput.model_validate(said), current, [])

    # Once an act has said it, a later decision does not repeat it.
    reported = request(communication_needs=[need], context={"interaction_context": {"already_spoken": [{
        "text": "I can't fly up to the ceiling.",
        "metadata": {"communicative_activity_ids": ["limit"], "addressed_need_ids": [need.need_id]}}]}})
    later = social_cognition_response_schema(reported, [])
    assert later["properties"]["need_outcomes"]["properties"][need.need_id].get("const") != "covered"
    assert "Current limitation result need:" not in social_cognition_prompt(reported, [], num_ctx=4096)


@pytest.mark.asyncio
async def test_silence_keeps_upstream_obligations_intact():
    current = request()
    model = Model({"disposition": "silence", "activities": [], "reason_summary": "Already pending."})
    result = await SocialCognitionResolver(model, Catalog()).resolve(current)
    assert result.activities == []
    assert current.goal_ids == ["goal:1"]
    assert current.context["work"][0]["status"] == "running"


@pytest.mark.asyncio
async def test_only_unresolved_source_can_deepen_once_without_candidate_review():
    model = Model({"disposition": "deliberate", "activities": [], "reason_summary": "Need deeper reasoning."})
    deep = Model(response())
    result = await SocialCognitionResolver(model, Catalog(), deep_model=deep).resolve(request())
    assert result.model_call_count == 2
    primary_source = model.calls[0][0].split("\nRequired output contract JSON:\n", 1)[0]
    deep_source = deep.calls[0][0].split("\nRequired output contract JSON:\n", 1)[0]
    assert primary_source == deep_source
    assert "Need deeper reasoning." not in deep.calls[0][0]
    assert deep.calls[0][1]["response_format"]["properties"]["disposition"]["enum"] == ["communicate", "silence"]


@pytest.mark.asyncio
async def test_deeper_recursion_and_missing_deeper_model_fail_closed():
    unresolved = {"disposition": "deliberate", "activities": [], "reason_summary": "Unresolved."}
    for deep in (None, Model(unresolved)):
        model = Model(unresolved)
        with pytest.raises(ValueError):
            await SocialCognitionResolver(model, Catalog(), deep_model=deep).resolve(request())
        assert len(model.calls) == 1
        if deep:
            assert len(deep.calls) == 1


@pytest.mark.asyncio
async def test_snapshot_cannot_change_during_catalog_await():
    entered, release = asyncio.Event(), asyncio.Event()

    class WaitingCatalog:
        async def prompt_entries(self, **kwargs):
            entered.set()
            await release.wait()
            return []

    current = request()
    original_digest = current.snapshot_digest()
    model = Model(response())
    task = asyncio.create_task(SocialCognitionResolver(model, WaitingCatalog()).resolve(current))
    await entered.wait()
    current.context["work"][0]["status"] = "completed"
    release.set()
    result = await task
    assert result.snapshot_digest == original_digest
    assert '"status":"running"' in model.calls[0][0]


@pytest.mark.asyncio
async def test_nonverbal_act_has_real_anchor_and_never_fabricates_speech():
    class BodyCatalog:
        async def prompt_entries(self, **kwargs):
            return [SimpleNamespace(
                capability_id="soridormi.nod", description="Optional nod", available=True,
                interaction_executable=True, behavior_domains=["social_attention"],
                requires_confirmation=False, can_run_parallel=True, parallel_metadata_declared=True,
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            )]

    model = Model(response(text="", function="nonverbal", auxiliary_activities=[{
        "auxiliary_activity_id": "nod", "capability_id": "soridormi.nod", "args": {},
        "anchor_kind": "communicative_act", "anchor_id": "sc-act",
    }]))
    result = await SocialCognitionResolver(model, BodyCatalog()).resolve(request())
    assert result.activities[0].text == ""
    assert result.activities[0].auxiliary_activities[0].anchor_id == "sc-act"
    with pytest.raises(ValueError):
        SocialCommunicativeAct.model_validate(response(text="", function="nonverbal")["activities"][0])



@pytest.mark.parametrize("function,text,expression,valid", [
    ("nonverbal", "", False, False), ("nonverbal", "", True, True),
    ("nonverbal", "Hello", True, False), ("respond", "Hello", False, True),
    ("respond", "Hello", True, True), ("respond", "", True, False),
])
def test_decoder_preserves_verbal_and_embodied_expression_contract(function, text, expression, valid):
    schema = social_cognition_response_schema(request(), [{
        "capability_id": "soridormi.nod", "input_schema": {"type": "object"},
    }])
    raw = response(text=text, function=function)
    if expression:
        raw["activities"][0]["auxiliary_activities"] = [{
            "auxiliary_activity_id": "nod", "capability_id": "soridormi.nod", "args": {},
            "anchor_kind": "communicative_act", "anchor_id": "sc-act",
        }]
    assert (not list(Draft202012Validator(schema).iter_errors(raw))) is valid


def test_work_mutation_is_unrepresentable_in_social_output():
    schema = social_cognition_response_schema(request(), [])
    raw = response()
    raw["steps"] = [{"capability_id": "soridormi.walk", "args": {}}]
    assert validate_args_for_schema(raw, schema)


def test_work_plan_can_retain_an_unfulfilled_communication_need_without_words():
    from shared.chromie_contracts.plan import CanonicalPlan

    raw = {
        "plan_id": "plan:chat", "planner_tier": "fast", "disposition": "respond",
        "coverage": "complete", "goal_ids": ["goal:chat"],
        "goal_outcomes": [{"goal_id": "goal:chat", "disposition": "respond", "coverage": "complete"}],
        "communication_needs": [{"need_id": "answer:chat", "owner": "planner", "kind": "answer",
                                 "source_goal_ids": ["goal:chat"], "reference_id": "plan:chat"}],
    }
    plan = CanonicalPlan.model_validate(raw)
    assert plan.response_text == "" and plan.communicative_acts == [] and plan.steps == []
    assert plan.executable_goal_ids() == []
    assert plan.communication_needs[0].source_goal_ids == ["goal:chat"]
    for changes in ({"reference_id": "another-plan"}, {"source_goal_ids": ["foreign-goal"]}, {"owner": "runtime"}):
        invalid = copy.deepcopy(raw)
        invalid["communication_needs"][0].update(changes)
        with pytest.raises(ValueError):
            CanonicalPlan.model_validate(invalid)


@pytest.mark.parametrize("context", [
    {"raw": {"motor_commands": [1]}},
    {"interaction_context": None},
    {"interaction_context": {"already_spoken": "not a record array"}},
    {"interaction_context": {"already_spoken": [{"metadata": {"communicative_activity_ids": "not-an-array"}}]}},
])
def test_untrusted_context_shape_cannot_reach_cognition(context):
    with pytest.raises(ValueError):
        SocialCognitionRequest.model_validate({**request().model_dump(), "context": context})


def test_expression_identity_cannot_be_reused_under_two_communicative_anchors():
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    activities = []
    for act_id in ("first", "second"):
        activities.append(response(activity_id=act_id, auxiliary_activities=[{
            "auxiliary_activity_id": "same-expression", "capability_id": "soridormi.nod",
            "args": {}, "anchor_kind": "communicative_act", "anchor_id": act_id,
        }])["activities"][0])
    with pytest.raises(ValueError, match="unique across"):
        SocialCognitionOutput.model_validate({
            "disposition": "communicate", "activities": activities, "reason_summary": "Two distinct acts.",
        })


def test_silence_and_repair_have_distinct_schema_contracts():
    current = request(context={"interaction_context": {"already_spoken": [{
        "text": "Previously delivered.", "metadata": {"communicative_activity_ids": ["earlier"]},
    }]}})
    schema = social_cognition_response_schema(current, [])
    fresh_id = "fresh"
    assert Draft202012Validator(schema).is_valid({
        "disposition": "silence", "activities": [], "reason_summary": "No new interaction need.",
    })
    # The retained native failure encoded silence as a placeholder repair.
    assert not Draft202012Validator(schema).is_valid(response(text="...", function="repair"))
    assert not Draft202012Validator(schema).is_valid(response(repair_of_activity_ids=["earlier"]))
    assert Draft202012Validator(schema).is_valid(response(
        activity_id=fresh_id, text="A correction.", function="repair", repair_of_activity_ids=["earlier"],
    ))


@pytest.mark.parametrize("ledger_key", ["events", "already_spoken", "pending_speech"])
@pytest.mark.parametrize("words", ["The task is complete.", "事情已经完成了。"])
def test_native_identity_choices_preserve_reuse_and_explicit_repetition(ledger_key, words):
    current = request(context={"interaction_context": {ledger_key: [{
        "text": words, "metadata": {"communicative_activity_ids": ["existing"]},
    }]}})
    schema = social_cognition_response_schema(current, [])
    fresh_contract = schema["$defs"]["SocialCommunicativeAct"]["oneOf"][0]["properties"]["activity_id"]
    if "$ref" in fresh_contract:
        fresh_contract = schema["$defs"][fresh_contract["$ref"].rsplit("/", 1)[-1]]
    assert fresh_contract["maxLength"] == 24
    assert fresh_contract["not"]["enum"] == ["existing"]
    assert "maxItems" not in schema["properties"]["activities"]
    for contract in (schema, {"$defs": schema["$defs"], "oneOf": schema["oneOf"]}):
        validator = Draft202012Validator(contract)
        assert validator.is_valid(response(activity_id="existing", text=words))
        assert not validator.is_valid(response(activity_id="existing", text="Different words."))
        assert validator.is_valid(response(activity_id="fresh", text="Different words."))
        repeated = response()
        repeated["activities"] = [
            response(activity_id=f"fresh-{index}", text=words)["activities"][0]
            for index in range(12)
        ]
        assert validator.is_valid(repeated)


def test_prior_turn_identity_cannot_be_rebound_to_a_new_reply():
    from shared.chromie_contracts.plan import validate_communicative_activity_identity

    interaction = {"prior_delivered_speech": [{
        "turn_id": "old-turn", "text": "Old words.",
        "metadata": {"communicative_activity_ids": ["act_001"]},
    }]}
    current = request(source_turn={"turn_id": "new-turn"},
                      context={"interaction_context": interaction})
    schema = social_cognition_response_schema(current, [])
    assert not Draft202012Validator(schema).is_valid(
        response(activity_id="act_001", text="Old words."),
    )
    with pytest.raises(ValueError, match="prior turn"):
        validate_communicative_activity_identity(
            activity_id="act_001", text="Old words.", interaction_context=interaction,
        )
    # Intentional repetition and correction are new acts; past evidence remains
    # available for repair references without becoming a new delivery identity.
    for words in ("Old words.", "新的回答。"):
        assert Draft202012Validator(schema).is_valid(
            response(activity_id="fresh", text=words),
        )
        validate_communicative_activity_identity(
            activity_id="fresh", text=words, interaction_context=interaction,
            repair_of_activity_ids=["act_001"],
        )


@pytest.mark.asyncio
async def test_raw_schema_rejects_nested_identity_violation_before_dto_or_retry():
    current = request(context={"interaction_context": {"already_spoken": [{
        "text": "Old words.", "metadata": {"communicative_activity_ids": ["old"]},
    }]}})
    # This is a valid free-standing DTO. The request-specific Schema prevents
    # reusing a delivered identity with different wording while leaving fresh IDs open.
    raw = response(activity_id="old", text="New words.")
    model = Model(raw)
    with pytest.raises(ValueError, match="raw Schema rejected"):
        await SocialCognitionResolver(model, Catalog()).resolve(current)
    assert len(model.calls) == 1


@pytest.mark.parametrize("identity,accepted", [
    ("", False), ("a", True), ("existing", False), ("exist", True), ("existin_", True),
    # An ID that extends a retained one is that act re-cited, never a new act (live 2026-10-29:
    # "ack_tired_01," and "ack_sleep_001_repeat" carried the delivered words and played twice).
    ("existing2", False), ("existing,", False), ("existing_repeat", False),
    ("x" * 23, True), ("x" * 24, False), ("x" * 23 + "y", True),
    ("y" * 24, True), ("y" * 25, False),
    ("failure_acknowledgement_001", False), ("existing" + "0" * 30, False),
])
def test_native_fresh_identity_pattern_enforces_length_without_decoder_length_keywords(identity, accepted):
    import re

    retained = ["existing", "x" * 24, "retained" * 8]
    current = request(context={"interaction_context": {"already_spoken": [{
        "text": "Old words.", "metadata": {"communicative_activity_ids": retained},
    }]}})
    schema = social_cognition_response_schema(current, [])
    fresh = schema["$defs"]["SocialCommunicativeAct"]["oneOf"][0]["properties"]["activity_id"]
    if "$ref" in fresh:
        fresh = schema["$defs"][fresh["$ref"].rsplit("/", 1)[-1]]
    # The native decoder honors the regex but can ignore sibling min/maxLength.
    # Its accepted language must still exclude empty, long and reserved new IDs.
    assert bool(re.fullmatch(fresh["pattern"], identity)) is accepted
    assert Draft202012Validator(schema).is_valid(response(
        activity_id=retained[-1], text="Old words.",
    ))


@pytest.mark.parametrize("retained", ["act_001", "existing", "face", "beef", "001"])
def test_xgrammar_preserves_fresh_ids_after_hexadecimal_prefixes(retained):
    # Run with the serving image's pinned XGrammar. Python's re accepts the
    # faulty escape too, so it cannot establish native decoder compatibility.
    xgrammar = pytest.importorskip("xgrammar")
    current = request(context={"interaction_context": {"prior_delivered_speech": [{
        "text": "Old words.", "metadata": {"communicative_activity_ids": [retained]},
    }]}})
    schema = social_cognition_response_schema(current, [])
    fresh = schema["$defs"]["SocialCommunicativeAct"]["oneOf"][0]["properties"]["activity_id"]
    if "$ref" in fresh:
        fresh = schema["$defs"][fresh["$ref"].rsplit("/", 1)[-1]]
    tokenizer = xgrammar.TokenizerInfo(
        [bytes([i]) for i in range(256)] + [b"STOP"], stop_token_ids=[256],
    )
    compiled = xgrammar.GrammarCompiler(tokenizer).compile_json_schema(json.dumps(fresh))
    for identity, accepted in [("fresh_zh", True), ("z", True), (retained, False), ("", False),
                               (retained + "_repeat", False), (retained + ",", False)]:
        matcher = xgrammar.GrammarMatcher(compiled)
        assert matcher.accept_string(json.dumps(identity)) is accepted


def test_sglang_preserves_social_need_contract_through_decoder_intersections():
    from agent.app.clients.sglang_protocol import build_sglang_chat_payload
    from agent.app.inference_compute import CognitionComputeClass
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    current = request(communication_needs=[SocialCommunicationNeed(
        need_id="answer:1", owner="runtime", kind="result", source_goal_ids=["goal:1"], reference_id="work:1",
    )])
    schema = social_cognition_response_schema(current, [])
    payload = build_sglang_chat_payload(
        model="test", messages=[], compute_class=CognitionComputeClass.REALTIME,
        options={}, response_format=schema, stream=False, priority_step=100,
    )
    wire = payload["response_format"]["json_schema"]["schema"]
    valid = response(addressed_need_ids=["answer:1"])
    valid["need_outcomes"] = {"answer:1": "covered"}
    Draft202012Validator(wire).validate(valid)
    invalid = {**valid, "disposition": "silence", "activities": []}
    assert list(Draft202012Validator(wire).iter_errors(invalid))
    assert payload["priority"] == 500
    assert validate_args_for_schema({"speech": "invented envelope"}, wire)


@pytest.mark.asyncio
async def test_host_rejects_obsolete_state_without_delivery_or_work_mutation():
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy

    revision = [1]

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            result = await SocialCognitionResolver(Model(response()), Catalog()).resolve(request)
            revision[0] = 2
            return result

    runtime = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(), policy=CognitiveRuntimePolicy(mode="apply"),
    )
    result = await runtime.resolve_social_interaction(
        None, request=request(), session_id="person-session", snapshot_is_current=lambda: revision[0] == 1,
    )
    assert result is None
    assert revision[0] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["committed", "completed", "cancelled"])
@pytest.mark.parametrize("path", ["optional", "required"])
async def test_state_social_refreshes_continuity_after_previous_speech(state, path):
    from orchestrator.runtime.capability_runtime import CapabilityDefinitionRegistry, CapabilityRuntime
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimePolicy, GoalDrivenRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    prior_speech = asyncio.Event()
    previous = asyncio.create_task(prior_speech.wait())
    ledger = InteractionLedger()
    original = {"history": [{"sid": "earlier", "role": "user", "text": "Hello"}],
                "active_goal_snapshots": [{"goal_id": "goal:1", "work_status": "planning"}],
                "active_task_snapshots": [{"task_id": "task:1", "status": "planning"}],
                "user_turn_envelope": {"turn_id": "turn"}}
    live = copy.deepcopy(original)
    requests, expression_contexts, refreshes = [], [], []

    def refresh(sid):
        refreshes.append(sid)
        return live

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            requests.append(request)
            return SocialCognitionResolution(
                request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
                need_outcomes={need.need_id: "pending" for need in request.communication_needs},
                disposition="silence", activities=[], reason_summary="No additional speech needed.", model_call_count=1,
            )

    async def build_response(**kwargs):
        expression_contexts.append(kwargs["context"])
        assert kwargs["plan"] == plan
        return SimpleNamespace()

    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(),
        adapter=SimpleNamespace(
            interaction_runtime=SimpleNamespace(runtime=CapabilityRuntime(CapabilityDefinitionRegistry())),
            build_social_cognition_response=build_response,
        ),
        policy=CognitiveRuntimePolicy(mode="apply"), context_refresh=refresh, interaction_ledger=ledger,
    )
    coordinator.schedule_social_expression = lambda *args, context, **kwargs: expression_contexts.append(context)
    coordinator._social_turns[("sid", "turn" if path == "optional" else "sid")] = ("previous", previous, "turn" if path == "optional" else "sid", "sid", False)
    coordinator._social_dispatches["previous"] = "previous-delivery"
    plan = CanonicalPlan(plan_id="plan", planner_tier="fast", disposition="execute", coverage="complete",
        goal_ids=["goal:1"], steps=[{"step_id": "nod", "capability_id": "soridormi.nod_yes", "source_goal_ids": ["goal:1"]}],
        goal_outcomes=[{"goal_id": "goal:1", "disposition": "execute", "coverage": "complete", "step_ids": ["nod"]}],
        communication_needs=[{"need_id": "progress", "owner": "planner", "kind": "answer", "reference_id": "plan", "source_goal_ids": ["goal:1"]}])
    work = CognitiveWorkRequest(sid="sid", text="Nod once", context=copy.deepcopy(original), history=original["history"],
        responsibilities=[{"local_ref": "r1", "outcome": "Nod once",  "confidence": 1.0}])
    pending = (
        coordinator.start_state_interaction(None, work_request=work, turn_id="turn", plan=plan)
        if path == "optional" else asyncio.create_task(coordinator.resolve_plan_interaction(
            None, plan=plan, work_request=work, session_id="sid", language="en", context=copy.deepcopy(original),
        ))
    )
    try:
        await asyncio.sleep(0)
        assert not requests and not refreshes
        # The authoritative owners advance while the previous same-turn speech holds SC.
        live["active_goal_snapshots"] = [{"goal_id": "goal:1", "work_status": "executing" if state == "committed" else state}]
        live["active_task_snapshots"] = [] if state != "committed" else [{"task_id": "task:1", "status": "executing"}]
        live["recent_goal_snapshots"] = [{"goal_id": "goal:1", "work_status": state}]
        live["history"] += [{"sid": "sid", "role": "user", "text": "Nod once"},
                            {"sid": "later", "role": "user", "text": "Future turn"}]
        ledger.append(session_id="sid", owner="trusted_capability_runtime" if state == "committed" else "execution_closure", domain="activity",
            event_type="activity_" + state, state=state, subject_id="nod", event_id="event:" + state,
            turn_id="turn", interaction_id="work", goal_ids=["goal:1"], canonical_plan_id="plan", capability_id="soridormi.nod_yes",
            evidence_refs=["execution:" + state] if state != "committed" else [])
        prior_speech.set()
        await asyncio.wait_for(pending, 1)
        assert len(requests) == 1
        packet = requests[0]
        assert packet.context["active_goal_snapshots"] == live["active_goal_snapshots"]
        assert packet.context["active_task_snapshots"] == live["active_task_snapshots"]
        assert packet.context["recent_goal_snapshots"] == live["recent_goal_snapshots"]
        assert packet.context["interaction_context"]["activity"][-1]["state"] == state
        assert "runtime_admission" not in packet.context
        assert packet.context["history"] == original["history"]
        assert packet.responsibilities == work.responsibilities
        assert packet.source_refs == [plan.plan_id] and packet.goal_ids == plan.goal_ids
        assert packet.context["canonical_plan_resolution"] == plan.prompt_projection()
        assert expression_contexts == [packet.context]
        assert refreshes == ["sid"]
        assert work.context == original
    finally:
        prior_speech.set()
        coordinator._social_dispatches.pop("previous", None)
        await coordinator.cancel_social_interaction()


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["same_work", "cancelled_work", "other_work", "interpretation"])
async def test_pending_state_social_result_rechecks_actual_work(change):
    from orchestrator.runtime.capability_runtime import (
        CapabilityDefinitionRegistry,
        CapabilityRuntime,
    )
    from orchestrator.runtime.builtin_capability_providers import MockCapabilityProvider
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimePolicy, GoalDrivenRuntimeCoordinator
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.interaction import InteractionResponse
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.test_capability_runtime import _body_definition

    started = {name: asyncio.Event() for name in ("work", "other")}
    release = {name: asyncio.Event() for name in started}

    class Provider(MockCapabilityProvider):
        async def execute(self, request, definition, context):
            started[request.request_id].set()
            await release[request.request_id].wait()
            return await super().execute(request, definition, context)

    registry = CapabilityDefinitionRegistry()
    registry.register(_body_definition(exclusive_group=None))
    runtime = CapabilityRuntime(registry)
    runtime.register_provider(Provider("mock.body"))
    receipts = {}
    for name, goal, turn in (("work", "goal:1", "turn"), ("other", "goal:2", "other-turn")):
        receipts[name] = await runtime.submit(InteractionResponse(
            interaction_id=name, capabilities=[{
                "request_id": name, "capability_id": "soridormi.nod_yes", "timing": "parallel",
                "metadata": {"source_goal_ids": [goal], "turn_id": turn, "canonical_plan_id": name},
            }],
        ))
    await asyncio.wait_for(asyncio.gather(*(event.wait() for event in started.values())), 1)
    deciding, answer = asyncio.Event(), asyncio.Event()
    calls, delivered = [], []

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            calls.append(request)
            deciding.set()
            await answer.wait()
            return SocialCognitionResolution(
                **response(text="你好。" if change == "interpretation" else "动作还在进行中。",
                           truth_stage="context_grounded" if change == "interpretation" else "pre_evidence",
                           progress_kind=None if change == "interpretation" else "perform_action",
                           source_goal_ids=request.goal_ids),
                request_id=request.request_id, snapshot_digest=request.snapshot_digest(), model_call_count=1,
            )

    class Delivery:
        async def submit_response(self, packet, **kwargs):
            delivered.append(packet)
            return packet

        async def wait_dispatch(self, dispatch):
            return SimpleNamespace(status="completed")

        async def record_social_delivery(self, *args, **kwargs):
            return True

    delivery = Delivery()
    delivery.runtime = runtime
    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(interaction_runtime=delivery),
        policy=CognitiveRuntimePolicy(mode="apply"),
    )
    plan = CanonicalPlan(
        plan_id="work", planner_tier="fast", disposition="execute", coverage="complete",
        goal_ids=["goal:1"], steps=[{
            "step_id": "nod", "capability_id": "soridormi.nod_yes", "source_goal_ids": ["goal:1"],
        }], goal_outcomes=[{
            "goal_id": "goal:1", "disposition": "execute", "coverage": "complete", "step_ids": ["nod"],
        }],
    )
    work = CognitiveWorkRequest(sid="sid", text="你好，点一下头", responsibilities=[{
        "local_ref": "r1", "outcome": "greet",  "confidence": 1.0,
    }])
    pending = coordinator.start_state_interaction(
        None, work_request=work, turn_id="turn", plan=None if change == "interpretation" else plan,
    )
    try:
        await asyncio.wait_for(deciding.wait(), 1)
        finished = "other" if change == "other_work" else "work"
        if change == "cancelled_work":
            await runtime.cancel_interaction("work")
        else:
            release[finished].set()
        await runtime.wait_terminal(receipts.pop(finished))
        answer.set()
        result = await asyncio.wait_for(pending, 1)
        assert len(calls) == 1
        stale = change in {"same_work", "cancelled_work"}
        assert (result is None) == stale
        assert bool(delivered) == (not stale)
    finally:
        answer.set()
        for event in release.values():
            event.set()
        await asyncio.gather(*(runtime.wait_terminal(receipt) for receipt in receipts.values()))
        await coordinator.cancel_social_interaction()


@pytest.mark.asyncio
async def test_host_realizes_exact_words_with_no_work_or_goal_completion_permission():
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return await SocialCognitionResolver(Model(response()), Catalog()).resolve(request)

    runtime = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(), policy=CognitiveRuntimePolicy(mode="apply"),
    )
    result = await runtime.resolve_social_interaction(
        None, request=request(), session_id="person-session", snapshot_is_current=lambda: True,
    )
    assert result is not None
    decision, interaction = result
    assert interaction.speech[0].text == decision.activities[0].text
    assert interaction.speech[0].metadata["wording_owner"] == "social_cognition"
    assert interaction.speech[0].metadata["goal_completion_authority"] is False
    assert interaction.capabilities == []


@pytest.mark.asyncio
async def test_situation_speech_retains_correlation_through_actual_delivery_ledger():
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from orchestrator.runtime.playback_delivery import PlaybackDeliveryLifecycle

    observation = goal_free_observation(audience_refs=["person:dad"])
    current = SocialCognitionRequest(
        request_id=observation.observation_id, trigger="situation", source_refs=observation.source_refs,
        situation=observation.projection,
    )

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return await SocialCognitionResolver(
                Model(response(text="欢迎回来。", source_goal_ids=[])), Catalog(),
            ).resolve(request)

    ledger = InteractionLedger()
    runtime = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(), policy=CognitiveRuntimePolicy(mode="apply"),
        interaction_ledger=ledger,
    )
    resolved = await runtime.resolve_social_interaction(
        None, request=current, session_id="sid", snapshot_is_current=lambda: True,
    )
    assert resolved is not None
    speech = resolved[1].speech[0]
    lifecycle = PlaybackDeliveryLifecycle(interaction_event_sink=ledger.record_playback_event)
    lifecycle.register_turn_speech_event(
        session_id="sid", turn_id=current.request_id, generation=1, orders=[1],
        normalized_text=speech.text, stage="social_cognition", purpose=speech.metadata["speech_act"],
        communicative_activity_ids=speech.metadata["communicative_activity_ids"],
        situation_signature=speech.metadata["situation_signature"], subject_refs=speech.metadata["subject_refs"],
    )
    lifecycle.update_turn_speech_event_for_playback(
        generation=1, order=1, session_id="sid", started=True, reason="playback_start",
    )
    assert ledger.context("sid").already_spoken == []
    lifecycle.complete_turn_speech_order(generation=1, order=1, session_id="sid", completed=True, reason="completed")
    delivered = ledger.context("sid").already_spoken[0]
    assert delivered["text"] == speech.text
    assert delivered["metadata"]["situation_signature"] == observation.projection.interpretation_signature()
    assert delivered["metadata"]["subject_refs"] == ["person:dad"]
    assert delivered["metadata"]["communicative_activity_ids"] == ["sc-act"]


@pytest.mark.asyncio
async def test_social_expression_uses_existing_trusted_runtime_without_goal_work():
    from tests.auxiliary_activity_test_support import RecordingCapabilityRuntime as _Runtime, social_capability_definition as _definition
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.interaction import InteractionResponse, InteractionSpeech
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    raw = response(auxiliary_activities=[{
        "auxiliary_activity_id": "blink", "capability_id": "soridormi.blink_eyes", "args": {"count": 1},
        "anchor_kind": "communicative_act", "anchor_id": "sc-act",
    }])
    decision = SocialCognitionResolution(
        **raw, request_id="sc-test", snapshot_digest=request().snapshot_digest(), model_call_count=1,
    )
    provider = _Runtime([_definition()])
    adapter = CanonicalPlanRuntimeAdapter(provider)
    result = await adapter.execute_auxiliary_activities(
        social_cognition=decision, session_id="session", turn_id="sc-test",
        interaction=InteractionResponse(speech=[InteractionSpeech(id="spoken", text=decision.activities[0].text,
            metadata={"communicative_activity_ids": ["sc-act"]})]), context={},
    )
    assert result["materialized_count"] == 1
    executed = provider.executed[0][0].capabilities[0]
    assert executed.args == {"count": 1}
    assert executed.metadata["source"] == "social_cognition_auxiliary_activity"
    assert executed.metadata["source_goal_ids"] == []
    assert executed.metadata["execution_role"] == "social_decoration"
    # Repeated dispatch of the same immutable expression is suppressed.
    repeated = await adapter.execute_auxiliary_activities(
        social_cognition=decision, session_id="session", turn_id="sc-test",
        interaction=InteractionResponse(speech=[InteractionSpeech(id="spoken", text=decision.activities[0].text,
            metadata={"communicative_activity_ids": ["sc-act"]})]), context={},
    )
    assert repeated["materialized_count"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("covered", [True, False])
async def test_sc_words_bind_to_work_without_changing_its_identity_or_completing_progress(covered):
    from tests.cognitive_runtime_test_support import FakeRuntime
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import CanonicalPlan, canonical_plan_fingerprint
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    plan = CanonicalPlan(
        plan_id="plan:chat", planner_tier="fast", disposition="respond", coverage="complete",
        goal_ids=["goal:1"], goal_outcomes=[{"goal_id": "goal:1", "disposition": "respond", "coverage": "complete"}],
        communication_needs=[{"need_id": "answer:1", "owner": "planner", "kind": "answer",
                              "source_goal_ids": ["goal:1"], "reference_id": "plan:chat"}],
    )
    current = request(source_refs=[plan.plan_id], communication_needs=plan.communication_needs,
                      context={"canonical_plan_resolution": plan.prompt_projection()})
    result = SocialCognitionResolution(
        **{**response(addressed_need_ids=["answer:1"] if covered else []),
           "need_outcomes": {"answer:1": "covered" if covered else "pending"}},
        request_id=current.request_id, snapshot_digest=current.snapshot_digest(), model_call_count=1,
    )
    before = plan.model_dump()
    fingerprint = canonical_plan_fingerprint(plan)
    interaction = await CanonicalPlanRuntimeAdapter(FakeRuntime()).build_social_cognition_response(
        plan=plan, request=current, resolution=result, session_id="sid", language="zh-CN",
    )
    assert plan.model_dump() == before
    assert interaction.metadata["canonical_plan_fingerprint"] == fingerprint
    assert interaction.speech[0].text == result.activities[0].text
    assert interaction.speech[0].metadata["wording_owner"] == "social_cognition"
    assert interaction.speech[0].metadata["communication_completion_goal_ids"] == (["goal:1"] if covered else [])
    assert interaction.metadata["pending_communication_need_ids"] == ([] if covered else ["answer:1"])


@pytest.mark.asyncio
async def test_optional_sc_progress_does_not_create_a_physical_work_playback_barrier():
    from tests.cognitive_runtime_test_support import FakeRuntime, walk_definition
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    plan = CanonicalPlan(
        plan_id="plan:walk", planner_tier="fast", disposition="execute", coverage="complete",
        goal_ids=["goal:1"], steps=[{"step_id": "walk", "capability_id": "soridormi.walk_forward",
                                   "source_goal_ids": ["goal:1"], "args": {"duration_s": 1}, "timing": "sequential"}],
    )
    current = request(source_refs=[plan.plan_id], context={"canonical_plan_resolution": plan.prompt_projection()})
    result = SocialCognitionResolution(
        **response(), request_id=current.request_id, snapshot_digest=current.snapshot_digest(), model_call_count=1,
    )
    interaction = await CanonicalPlanRuntimeAdapter(FakeRuntime([walk_definition()])).build_social_cognition_response(
        plan=plan, request=current, resolution=result, session_id="sid", language="zh-CN",
    )
    assert len(interaction.capabilities) == 1
    assert interaction.speech[0].timing == "parallel"
    assert interaction.speech[0].metadata["playback_start_required_for_effects"] is False
    assert interaction.speech[0].metadata["communication_completion_goal_ids"] == []


def test_delivery_receipt_preserves_communication_need_and_responsibility_bindings():
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from orchestrator.runtime.playback_delivery import PlaybackDeliveryLifecycle

    ledger = InteractionLedger()
    lifecycle = PlaybackDeliveryLifecycle(interaction_event_sink=ledger.record_playback_event)
    fields = dict(session_id="sid", turn_id="turn", normalized_text="Answer.",
                  stage="social_cognition", purpose="respond", communicative_activity_ids=["answer-act"],
                  addressed_need_ids=["answer-need"], source_responsibility_refs=["r1"], wording_owner="social_cognition")
    lifecycle.register_turn_speech_event(**fields, generation=1, orders=[1])
    assert ledger.context("sid").already_spoken == []
    lifecycle.complete_turn_speech_order(generation=1, order=1, session_id="sid", completed=True, reason="completed")
    receipt = ledger.context("sid").already_spoken[0]["metadata"]
    assert receipt["addressed_need_ids"] == ["answer-need"]
    assert receipt["source_responsibility_refs"] == ["r1"]
    assert receipt["wording_owner"] == "social_cognition"
    with pytest.raises(ValueError, match="communication binding"):
        lifecycle.register_turn_speech_event(**{**fields, "addressed_need_ids": ["unrelated"]}, generation=2, orders=[1])


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["completion", "need", "commitment", "question", "ordering"])
async def test_sc_projection_rejects_relabeling_exact_speech_as_other_authority(mutation):
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.planner_response import PlannerResponseProjection
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.cognitive_runtime_test_support import FakeRuntime

    plan = CanonicalPlan(
        plan_id="plan", planner_tier="fast", disposition="respond", coverage="complete", goal_ids=["goal:1"],
        goal_outcomes=[{"goal_id": "goal:1", "disposition": "respond", "coverage": "complete"}],
        communication_needs=[{"need_id": "answer", "owner": "planner", "kind": "answer", "reference_id": "plan", "source_goal_ids": ["goal:1"]}],
    )
    current = request(source_refs=[plan.plan_id], communication_needs=plan.communication_needs,
                      context={"canonical_plan_resolution": plan.prompt_projection()})
    result = SocialCognitionResolution(
        **{**response(), "need_outcomes": {"answer": "pending"}}, request_id=current.request_id,
        snapshot_digest=current.snapshot_digest(), model_call_count=1,
    )
    adapter = CanonicalPlanRuntimeAdapter(FakeRuntime())
    async def capture(**kwargs):
        return kwargs["planner_response"]
    adapter.build_response = capture
    projection = await adapter.build_social_cognition_response(plan=plan, request=current, resolution=result, session_id="sid", language="en")
    payload = projection.model_dump()
    stage = payload["response_plan"]["activities"][0]
    if mutation == "completion":
        stage["metadata"]["communication_completion_goal_ids"] = ["goal:1"]
    elif mutation == "need":
        stage["metadata"]["addressed_need_ids"] = ["answer"]
    elif mutation == "commitment":
        stage["commitment_state"] = "completed"
        stage["must_not_claim_completion"] = False
    elif mutation == "question":
        stage["speech_act"] = "ask_confirmation"
    else:
        stage["metadata"]["required_before_work"] = True
    with pytest.raises(ValueError, match="SC projection changed"):
        PlannerResponseProjection.model_validate(payload)


@pytest.mark.asyncio
async def test_slow_sc_does_not_hold_validated_body_work_after_gi():
    from tests.cognitive_runtime_test_support import FakeRuntime, blink_definition, body_goal_association, admitted_core
    from orchestrator.runtime.cognitive_runtime import (
        CognitiveRuntimePolicy,
        GoalDrivenRuntimeCoordinator,
    )
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import FastPlannerAdvance, FastPlannerStreamTerminal
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from orchestrator.runtime.session import SessionTracker

    sc_started = asyncio.Event()
    release_sc = asyncio.Event()
    sessions = SessionTracker(resource_sampling_mode="off")
    sid = sessions.create()
    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            sc_started.set()
            await release_sc.wait()
            return SocialCognitionResolution(request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
                disposition="silence", activities=[], reason_summary="No useful acknowledgement now.", model_call_count=1)
        async def resolve_goal_association(self, session, **kwargs):
            return body_goal_association()
        async def stream_plan_advance(self, session, *, request, **kwargs):
            await sc_started.wait()
            advance = FastPlannerAdvance(turn_id=request.sid, disposition="execute", coverage="complete",
                covered_responsibility_refs=["r1"], confidence=1, activities=[{
                    "role": "capability", "activity_id": "blink", "capability_id": "soridormi.blink_eyes",
                    "args": {"count": 1}, "depends_on": [], "source_responsibility_refs": ["r1"],
                }])
            yield FastPlannerStreamTerminal(turn_id=request.sid, advance=advance)
    coordinator = GoalDrivenRuntimeCoordinator(agent_client=Agent(),
        adapter=CanonicalPlanRuntimeAdapter(FakeRuntime([blink_definition()])),
        policy=CognitiveRuntimePolicy(mode="apply"), goal_state_apply=lambda *args, **kwargs: [],
        social_task_tracker=sessions.track_social_task)
    core, envelope = admitted_core("眨一次眼", sid=sid, language="zh-CN", responsibilities=[{
        "local_ref": "r1", "outcome": "Blink once",  "confidence": 1,
    }])
    try:
        result = await asyncio.wait_for(coordinator.resolve(None, text="眨一次眼", sid=sid,
            core_interpretation=core, turn_envelope=envelope, context={}, history=[], language="zh-CN"), 2)
        assert result.status == "applied", result.fallback_reason
        assert result.interaction_response.speech == []
        assert len(result.interaction_response.capabilities) == 1
        assert result.interaction_response.capabilities[0].args == {"count": 1}
        assert not release_sc.is_set()
        assert any(not task.done() for task in coordinator._auxiliary_execution_tasks)
        sessions.state[sid]["llm_done"] = True
        sessions.maybe_done(sid)
        assert not sessions.state[sid]["done_logged"]
    finally:
        release_sc.set()
        await asyncio.gather(*tuple(coordinator._auxiliary_execution_tasks), return_exceptions=True)
    assert sessions.state[sid]["pending_social_tasks"] == 0
    assert sessions.state[sid]["done_logged"]


@pytest.mark.asyncio
async def test_normal_greeting_work_establishes_need_and_sc_authors_the_reply():
    from tests.cognitive_runtime_test_support import FakeRuntime, new_goal_association, admitted_core
    from orchestrator.runtime.cognitive_runtime import (
        CognitiveRuntimePolicy,
        GoalDrivenRuntimeCoordinator,
    )
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import FastPlannerAdvance, FastPlannerStreamTerminal
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    requests = []
    history = [{"role": "user", "text": "Canonical recent turn"}]
    source_context = {"history": history, "memory_summary": "Only available memory",
        "conversation": {"history": [{"text": "Stale aggregate"}],
                         "session_memory": {"memory_summary": "Owned memory"}},
        "trusted_terminal_evidence": [{"evidence_id": "retained-fact"}]}
    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            requests.append(request)
            assert "conversation" not in request.context
            assert request.context["history"] == history
            assert request.context["session_memory"] == {"memory_summary": "Owned memory"}
            assert request.context["trusted_terminal_evidence"] == [{"evidence_id": "retained-fact"}]
            if request.trigger == "interpretation":
                return SocialCognitionResolution(request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
                    disposition="silence", activities=[], reason_summary="An answer can follow without filler.", model_call_count=1)
            need = request.communication_needs[0]
            return SocialCognitionResolution(request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
                disposition="communicate", reason_summary="Return the greeting.", model_call_count=1,
                need_outcomes={need.need_id: "covered"}, activities=[{
                    "activity_id": "sc-greeting", "text": "你好呀。", "function": "respond", "truth_stage": "context_grounded",
                    "source_goal_ids": need.source_goal_ids, "source_responsibility_refs": need.source_responsibility_refs,
                    "addressed_need_ids": [need.need_id], "delivery_phase": need.delivery_phase,
                }])
        async def resolve_goal_association(self, session, **kwargs):
            return new_goal_association()
        async def stream_plan_advance(self, session, *, request, **kwargs):
            advance = FastPlannerAdvance(turn_id=request.sid, disposition="respond", coverage="complete",
                covered_responsibility_refs=["r1"], confidence=1, activities=[{
                    "role": "complete_response", "activity_id": "greeting", "rationale": "Ordinary greeting is supported by current context.",
                    "source_responsibility_refs": ["r1"], "timing": "parallel",
                }])
            yield FastPlannerStreamTerminal(turn_id=request.sid, advance=advance)
    coordinator = GoalDrivenRuntimeCoordinator(agent_client=Agent(), adapter=CanonicalPlanRuntimeAdapter(FakeRuntime()),
        policy=CognitiveRuntimePolicy(mode="apply"), goal_state_apply=lambda *args, **kwargs: [])
    core, envelope = admitted_core("你好", sid="sc-greeting", language="zh-CN", responsibilities=[{
        "local_ref": "r1", "outcome": "Return greeting", "bindings": {},  "confidence": 1,
    }])
    result = await coordinator.resolve(None, text="你好", sid="sc-greeting", core_interpretation=core,
        turn_envelope=envelope, context=source_context, history=[], language="zh-CN")
    assert result.status == "applied", result.fallback_reason
    assert result.terminal_plan.response_text == ""
    assert result.terminal_plan.communicative_acts == []
    assert result.terminal_plan.communication_needs[0].kind == "answer"
    assert result.interaction_response.speech[0].text == "你好呀。"
    assert result.interaction_response.speech[0].metadata["wording_owner"] == "social_cognition"
    assert len([item for item in requests if item.trigger == "work_state"]) == 1
    assert "conversation" in source_context
    await asyncio.gather(*tuple(coordinator._auxiliary_execution_tasks), return_exceptions=True)


@pytest.mark.asyncio
async def test_ordered_sc_answer_stays_between_work_steps_and_waits_for_delivery():
    from tests.cognitive_runtime_test_support import FakeRuntime, blink_definition
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    plan = CanonicalPlan(plan_id="ordered-work", planner_tier="fast", disposition="mixed", coverage="complete",
        goal_ids=["first", "say", "last"], steps=[
            {"step_id": "first-step", "capability_id": "soridormi.blink_eyes", "args": {"count": 1}, "source_goal_ids": ["first"]},
            {"step_id": "last-step", "capability_id": "soridormi.blink_eyes", "args": {"count": 2}, "source_goal_ids": ["last"]},
        ], goal_outcomes=[
            {"goal_id": "first", "disposition": "execute", "coverage": "complete", "step_ids": ["first-step"]},
            {"goal_id": "say", "disposition": "respond", "coverage": "complete"},
            {"goal_id": "last", "disposition": "execute", "coverage": "complete", "step_ids": ["last-step"]},
        ], communication_needs=[{"need_id": "middle-answer", "owner": "planner", "kind": "answer",
            "reference_id": "ordered-work", "source_goal_ids": ["say"], "before_step_ids": ["last-step"], "after_step_ids": ["first-step"]}])
    current = request(source_refs=[plan.plan_id], goal_ids=plan.goal_ids, communication_needs=plan.communication_needs,
                      context={"canonical_plan_resolution": plan.prompt_projection()})
    result = SocialCognitionResolution(request_id=current.request_id, snapshot_digest=current.snapshot_digest(),
        model_call_count=1, disposition="communicate", reason_summary="Fulfill the ordered answer.",
        need_outcomes={"middle-answer": "covered"}, activities=[{"activity_id": "middle-act", "text": "你好。",
            "function": "respond", "truth_stage": "context_grounded", "source_goal_ids": ["say"], "addressed_need_ids": ["middle-answer"]}])
    runtime = FakeRuntime([blink_definition()])
    response = await CanonicalPlanRuntimeAdapter(runtime).build_social_cognition_response(
        plan=plan, request=current, resolution=result, session_id="ordered", language="zh-CN")
    scheduled = runtime.runtime._scheduled_requests(response)
    assert [item.capability_id for item in scheduled] == ["soridormi.blink_eyes", "chromie.speak", "soridormi.blink_eyes"]
    assert scheduled[0].args == {"count": 1}
    assert scheduled[-1].args == {"count": 2}
    assert scheduled[1].timing == "sequential"
    assert scheduled[1].args["metadata"]["wait_for_voice_release"] is True
    assert scheduled[1].args["metadata"]["communication_completion_goal_ids"] == ["say"]


@pytest.mark.parametrize("meaning_uncertainties", [[], [{
    "local_ref": "u1",
    "kind": "referent",
    "description": "which person the user means",
    "responsibility_refs": ["say"],
}]])
def test_initial_sc_cannot_complete_a_task_before_work_establishes_its_need(meaning_uncertainties):
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    current = SocialCognitionRequest(request_id="initial", trigger="interpretation", source_refs=["turn"],
        context={"work_decision_pending": True, "pending_work_responsibility_refs": ["say"]},
        source_turn={"original_text": "先眨眼再说你好"}, meaning_uncertainties=meaning_uncertainties,
        responsibilities=[CognitiveResponsibilityProposal(local_ref="say", outcome="Say hello after blinking",
             bindings={"after": ["blink"]}, confidence=0.8)])
    result = SocialCognitionResolution(request_id=current.request_id, snapshot_digest=current.snapshot_digest(),
        model_call_count=1, disposition="communicate", reason_summary="Premature task answer.", activities=[{
            "activity_id": "too-early", "text": "你好", "function": "respond", "truth_stage": "context_grounded", "source_responsibility_refs": ["say"]}])
    with pytest.raises(ValueError, match="Planner decision is pending"):
        result.validate_request(current)


@pytest.mark.asyncio
@pytest.mark.parametrize("transition", ["interrupt", "new_turn", "same_turn", "same_turn_interrupt"])
async def test_pending_social_playback_is_cancelled_only_on_interrupt_or_replacement(transition):
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    admitted = asyncio.Event()
    held = asyncio.Event()
    cancelled = []
    delivered = []

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return SocialCognitionResolution(
                request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
                disposition="communicate", reason_summary="A brief acknowledgement is useful.",
                model_call_count=1, activities=[{
                    "activity_id": request.request_id + ":ack", "text": "我明白了。",
                    "function": "acknowledge", "truth_stage": "context_grounded",
                }],
            )

    class Runtime:
        async def submit_response(self, response, **kwargs):
            admitted.set()
            return response

        async def wait_dispatch(self, dispatch):
            await held.wait()
            return SimpleNamespace(status="completed")

        async def cancel_interaction(self, interaction_id):
            cancelled.append(interaction_id)

        async def record_social_delivery(self, *args, **kwargs):
            delivered.append(args)
            return True

    runtime = Runtime()
    runtime.runtime = runtime
    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(interaction_runtime=runtime),
        policy=CognitiveRuntimePolicy(mode="apply"),
    )
    coordinator.schedule_social_expression = lambda *args, **kwargs: None
    work = CognitiveWorkRequest(sid="sid", text="帮我看看", responsibilities=[{"local_ref": "r1", "outcome": "Check the requested item", "confidence": 1.0}], context={"work_decision_pending": True, "pending_work_responsibility_refs": ["r1"]}, history=[])
    first = coordinator.start_state_interaction(None, work_request=work, turn_id="first")
    await asyncio.wait_for(admitted.wait(), 1)
    if transition.startswith("same_turn"):
        second = coordinator.start_state_interaction(
            None, work_request=work, turn_id="first", trigger="work_state", source_refs=["plan"],
        )
        for _ in range(5):
            await asyncio.sleep(0)
        assert not first.done() and not second.done()
        assert cancelled == [] and delivered == []
        if transition == "same_turn_interrupt":
            await coordinator.cancel_social_interaction()
            await asyncio.gather(first, second, return_exceptions=True)
            assert cancelled and delivered == []
            assert coordinator._social_dispatches == {}
            return
        held.set()
        await asyncio.gather(first, second)
        assert len(delivered) == 2 and cancelled == []
        assert coordinator._social_dispatches == {}
        return
    if transition == "new_turn":
        second = coordinator.start_state_interaction(None, work_request=work, turn_id="second")
        for _ in range(20):
            if cancelled:
                break
            await asyncio.sleep(0)
        assert cancelled
        await coordinator.cancel_social_interaction()
        await asyncio.gather(second, return_exceptions=True)
    else:
        await coordinator.cancel_social_interaction()
    await asyncio.gather(first, return_exceptions=True)
    assert cancelled
    assert delivered == []
    assert coordinator._social_dispatches == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("playback_completed", [False, True])
async def test_social_dialogue_history_requires_completed_playback(playback_completed):
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from shared.chromie_contracts.interaction import InteractionResponse, InteractionSpeech
    recorded = []

    async def waiter(session_id, output):
        assert session_id == "sid"
        return playback_completed

    runtime = InteractionRuntimeCoordinator(
        lambda *args, **kwargs: None, speech_delivery_waiter=waiter,
        communicative_delivery_recorder=lambda *args: recorded.append(args),
    )
    response = InteractionResponse(interaction_id="interaction", speech=[InteractionSpeech(
        id="utterance", text="已经查到了。", metadata={
            "wording_owner": "social_cognition", "source_goal_ids": ["goal"],
            "evidence_refs": ["evidence"], "addressed_need_ids": ["need"],
            "communicative_activity_ids": ["act"],
        },
    )])
    execution = SimpleNamespace(results=[SimpleNamespace(
        request_id="utterance", capability_id="chromie.speak", status="completed", output={},
    )])
    from tests.cognitive_work_test_support import mock_completed_speech_ledger
    runtime.interaction_ledger = mock_completed_speech_ledger(
        response, execution, session_id="sid", completed=playback_completed)
    complete = await runtime.record_social_delivery(response, execution, session_id="sid")
    assert complete is playback_completed
    assert bool(recorded) is playback_completed
    if recorded:
        assert recorded[0][1] == "已经查到了。"
        assert recorded[0][2]["source_goal_ids"] == ["goal"]
        assert recorded[0][2]["evidence_refs"] == ["evidence"]
        assert recorded[0][2]["playback_completed"] is True


@pytest.mark.parametrize("disposition", ["unavailable"])
def test_terminal_fast_limitation_establishes_exact_result_need(disposition):
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator
    from shared.chromie_contracts.plan import FastPlannerAdvance
    from tests.cognitive_runtime_test_support import new_goal_association
    advance = FastPlannerAdvance(
        turn_id="turn", disposition=disposition, coverage="uncertain",
        covered_responsibility_refs=["r1"], confidence=1.0,
        unresolved=["The required provider is unavailable."],
        reason_summary="The supplied provider contract cannot support the request.",
    )
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=advance, association=new_goal_association(), user_text="Check it.",
    )
    assert plan.steps == []
    assert plan.response_text == ""
    assert len(plan.communication_needs) == 1
    need = plan.communication_needs[0]
    assert need.kind == "result"
    assert need.source_goal_ids == ["goal-1"]
    assert need.source_responsibility_refs == ["r1"]
    assert need.reference_id == plan.plan_id
    assert need.facts["disposition"] == disposition


@pytest.mark.parametrize('stage,kind,schema_valid,dto_valid', [
    ('pre_evidence', None, False, False),
    ('pre_evidence', 'acknowledge_work', True, True),
    # Generic DTO permits a context-grounded acknowledgement, but the dynamic
    # interpretation-ingress schema now rejects it for non-speech task Work.
    ('context_grounded', None, False, True),
    ('context_grounded', 'acknowledge_work', False, False),
])
def test_decoder_enforces_the_existing_progress_kind_contract(stage, kind, schema_valid, dto_valid):
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    current = request(context={"work_decision_pending": True, "pending_work_responsibility_refs": ["r1"]}, trigger='interpretation', source_turn={'original_text': 'Please check the forecast.'},
                      responsibilities=[CognitiveResponsibilityProposal(local_ref='r1', outcome='check forecast',
                           confidence=1)])
    raw = response(function='acknowledge', truth_stage=stage, source_responsibility_refs=['r1'])
    if kind is not None:
        raw['activities'][0]['progress_kind'] = kind
    schema = social_cognition_response_schema(current, [])
    assert Draft202012Validator(schema).is_valid(raw) is schema_valid
    if dto_valid:
        SocialCommunicativeAct.model_validate(raw['activities'][0])
    else:
        with pytest.raises(ValueError):
            SocialCommunicativeAct.model_validate(raw['activities'][0])


def test_evidence_stage_requires_a_supplied_receipt_for_speech_and_wordless_acts():
    current = request(trigger="evidence", evidence_refs=["receipt-1"])
    catalog = [{"capability_id": "gesture", "input_schema": {"type": "object", "properties": {}}}]
    schema = social_cognition_response_schema(current, catalog)
    branches = schema["$defs"]["SocialCommunicativeAct"]["oneOf"]
    stages = [branch for branch in branches
              if branch["properties"]["truth_stage"].get("const") == "post_evidence"]
    functions = set()
    for branch in stages:
        function = branch["properties"]["function"]
        functions.update(function.get("enum") or [function.get("const")])
        assert "evidence_refs" in branch["required"]
        refs = Draft202012Validator(branch["properties"]["evidence_refs"])
        assert refs.is_valid(["receipt-1"])
        assert not refs.is_valid([])
        assert not refs.is_valid(["unknown"])
    assert "nonverbal" in functions and functions - {"nonverbal"}


@pytest.mark.asyncio
@pytest.mark.parametrize('cancelled', [False, True])
async def test_initial_social_failure_and_cancellation_are_retained_in_workflow(cancelled):
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy
    rows = []
    class Agent:
        async def resolve_social_cognition(self, *args, **kwargs):
            if cancelled:
                raise asyncio.CancelledError()
            raise RuntimeError('Social Cognition output contract rejected')
    runtime = GoalDrivenRuntimeCoordinator(agent_client=Agent(), adapter=SimpleNamespace(),
        policy=CognitiveRuntimePolicy(mode='apply'), workflow_stage_sink=lambda sid, **row: rows.append((sid, row)))
    with pytest.raises(asyncio.CancelledError if cancelled else RuntimeError):
        await runtime.resolve_social_interaction(None, request=request(), session_id='sc-failed', snapshot_is_current=lambda: True)
    assert len(rows) == 1
    sid, row = rows[0]
    assert sid == 'sc-failed'
    assert row['stage'] == 'social_cognition'
    assert row['status'] == ('cancelled' if cancelled else 'failed')
    assert row['metadata']['trigger'] == 'work_state'
    assert row['errors']
    assert row['output_payload'] is None


@pytest.mark.asyncio
async def test_social_route_reports_invalid_output_as_contract_error(monkeypatch):
    from agent.app import main
    from fastapi import HTTPException
    class InvalidResolver:
        async def resolve(self, request):
            raise ValueError('prospective communication requires its semantic progress kind')
    monkeypatch.setattr(main, 'social_cognition_resolver', InvalidResolver())
    with pytest.raises(HTTPException) as raised:
        await main.resolve_social_cognition(request())
    assert raised.value.status_code == 422
    assert 'progress kind' in raised.value.detail


@pytest.mark.asyncio
async def test_social_route_preserves_typed_budget_failure_without_unhandled_server_error(monkeypatch):
    from agent.app import main
    from agent.app.clients.sglang_client import SGLangGenerationError
    from fastapi import HTTPException

    class UnavailableResolver:
        async def resolve(self, request):
            raise SGLangGenerationError("actual context overflow", failure_class="prompt_budget_exceeded",
                failure_domain="llm_budget", architecture_attribution="sglang", retryable=False)

    monkeypatch.setattr(main, "social_cognition_resolver", UnavailableResolver())
    with pytest.raises(HTTPException) as raised:
        await main.resolve_social_cognition(request())
    assert raised.value.status_code == 503
    assert raised.value.detail["failure_class"] == "prompt_budget_exceeded"
    assert raised.value.detail["retryable"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("spoken", [False, True])
@pytest.mark.parametrize("primary", ["none", "same", "same_compatible", "conflicting", "compatible"])
async def test_independent_sc_result_reaches_runtime_expression_queue(spoken, primary):
    from orchestrator.runtime.capability_runtime import CapabilityDefinitionRegistry, CapabilityRuntime
    from orchestrator.runtime.cognitive_runtime import (
        CognitiveRuntimePolicy,
        GoalDrivenRuntimeCoordinator,
    )
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.auxiliary_activity_test_support import RecordingCapabilityRuntime as _Runtime, social_capability_definition as _definition

    class Runtime(_Runtime):
        def __init__(self, definitions):
            super().__init__(definitions)
            self.runtime = CapabilityRuntime(CapabilityDefinitionRegistry())

        async def record_social_delivery(self, *args, **kwargs):
            return True

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return SocialCognitionResolution(
                **response(text="我听到了。" if spoken else "",
                           function="acknowledge" if spoken else "nonverbal",
                           source_goal_ids=[], auxiliary_activities=[{
                    "auxiliary_activity_id": "blink", "capability_id": "soridormi.blink_eyes",
                    "args": {"count": 3}, "anchor_kind": "communicative_act", "anchor_id": "sc-act",
                    "reason_summary": "An independently intended social acknowledgement, not task fulfillment.",
                }]), request_id=request.request_id, snapshot_digest=request.snapshot_digest(),
                model_call_count=1,
            )

    social_definition = _definition()
    if primary == "same_compatible":
        social_definition = social_definition.model_copy(update={
            "exclusive_group": None, "metadata": {
                **social_definition.metadata, "resource_claims": [],
            },
        })
    definitions = [social_definition]
    plan = None
    if primary != "none":
        capability_id = "soridormi.blink_eyes" if primary.startswith("same") else "test.primary.motion"
        if not primary.startswith("same"):
            definition = _definition(capability_id)
            if primary == "compatible":
                definition = definition.model_copy(update={
                    "exclusive_group": "other", "metadata": {
                        **definition.metadata, "resource_claims": ["other"],
                    },
                })
            definitions.append(definition)
        plan = CanonicalPlan(
            plan_id="primary-work", planner_tier="fast", disposition="execute", coverage="complete",
            goal_ids=["goal:1"], steps=[{
                "step_id": "primary", "capability_id": capability_id, "args": {"count": 2},
                "source_goal_ids": ["goal:1"],
            }], goal_outcomes=[{
                "goal_id": "goal:1", "disposition": "execute", "coverage": "complete", "step_ids": ["primary"],
            }],
        )
    original_plan = plan.model_dump() if plan else None
    provider = Runtime(definitions)
    tracked_tasks = []
    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=CanonicalPlanRuntimeAdapter(provider),
        policy=CognitiveRuntimePolicy(mode="apply"),
        social_task_tracker=lambda sid, task: tracked_tasks.append((sid, task)),
    )
    work = CognitiveWorkRequest(sid="sid", text="眨两下眼睛", responsibilities=[{
        "local_ref": "r1", "outcome": "眨两下眼睛",  "confidence": 1.0,
    }], context={
        "user_turn_envelope": {"turn_id": "turn-user", "original_input": {"text": "眨两下眼睛"}},
    })
    task = coordinator.start_state_interaction(None, work_request=work, turn_id="turn-user", plan=plan)
    _, packet = await task
    await asyncio.gather(*list(coordinator._auxiliary_execution_tasks))
    assert ("sid", task) in tracked_tasks
    assert all(sid == "sid" for sid, _ in tracked_tasks)
    assert (plan.model_dump() if plan else None) == original_plan
    submitted = [item for response, _ in provider.executed for item in response.capabilities]
    blocked = primary in {"same", "conflicting"}
    assert len(submitted) == (0 if blocked else 1)
    if blocked:
        assert packet.metadata["social_expression_admission"]["reasons"] == ["resource_conflict:soridormi.blink_eyes"]
    else:
        assert submitted[0].capability_id == "soridormi.blink_eyes"
        assert submitted[0].args == {"count": 3}
        assert submitted[0].metadata["turn_id"] == "turn-user"
        assert submitted[0].metadata["source_goal_ids"] == []
    speeches = [item for response, _ in provider.executed for item in response.speech]
    assert len(speeches) == int(spoken)
    if spoken:
        assert speeches[0].metadata["turn_id"] == "turn-user"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [None, "provider", "playback"])
async def test_session_joins_social_delivery_and_retains_failed_completion(failure):
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimePolicy, GoalDrivenRuntimeCoordinator
    from orchestrator.runtime.session import SessionTracker
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    tracker = SessionTracker(resource_sampling_mode="off")
    sid = tracker.create()
    admitted, release = asyncio.Event(), asyncio.Event()

    class Runtime:
        async def submit_response(self, packet, **kwargs):
            admitted.set()
            return packet

        async def wait_dispatch(self, dispatch):
            await release.wait()
            return SimpleNamespace(status="failed" if failure == "provider" else "completed")

        async def record_social_delivery(self, *args, **kwargs):
            return failure != "playback"

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return SocialCognitionResolution(
                **response(source_goal_ids=[]), request_id=request.request_id,
                snapshot_digest=request.snapshot_digest(), model_call_count=1,
            )

    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(interaction_runtime=Runtime()),
        policy=CognitiveRuntimePolicy(mode="apply"), social_task_tracker=tracker.track_social_task,
    )
    work = CognitiveWorkRequest(sid=sid, text="你好", responsibilities=[{
        "local_ref": "r1", "outcome": "greet",  "confidence": 1.0,
    }])
    task = coordinator.start_state_interaction(None, work_request=work, turn_id="turn")
    await asyncio.wait_for(admitted.wait(), 1)
    tracker.state[sid]["llm_done"] = True
    tracker.maybe_done(sid)
    assert not tracker.state[sid]["done_logged"]
    release.set()
    result, = await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0)
    state = tracker.state[sid]
    assert state["done_logged"] and state["pending_social_tasks"] == 0
    assert bool(state["social_task_failures"]) is bool(failure)
    assert isinstance(result, RuntimeError) is bool(failure)
    assert state["workflow_report"]["termination_state"] == ("failed" if failure else "complete")
    assert coordinator._social_dispatches == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["planner_contract", "planner_exception", "social", "playback", "interrupt"])
async def test_planner_failure_joins_independent_social_delivery_without_hiding_failure(failure):
    from orchestrator.runtime.cognitive_runtime import (
        CognitiveRuntimePolicy,
        GoalDrivenRuntimeCoordinator,
    )
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from shared.chromie_contracts.plan import FastPlannerStreamFailure
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.cognitive_runtime_test_support import FakeRuntime, admitted_core, body_goal_association

    social_started, planner_failed, release_social = asyncio.Event(), asyncio.Event(), asyncio.Event()
    submitted, cancelled = [], []

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            social_started.set()
            try:
                await release_social.wait()
            except asyncio.CancelledError:
                cancelled.append(request.request_id)
                raise
            if failure == "social":
                raise OSError("SC service failed")
            if request.context.get("work_failure"):
                failure_context = request.context["work_failure"]
                expected_reason = (
                    "planner transport failed"
                    if failure == "planner_exception"
                    else "Direction source missing."
                )
                assert failure_context["known_cause"] == expected_reason
                assert len(request.communication_needs) == 1
                need = request.communication_needs[0]
                assert need.owner == "runtime" and need.kind == "result"
                assert need.facts["known_cause"] == expected_reason
                assert need.facts["required_result_update"] is True
                return SocialCognitionResolution(
                    request_id=request.request_id, snapshot_digest=request.snapshot_digest(), model_call_count=1,
                    disposition="communicate", reason_summary="The requested Work failed before completion.",
                    activities=[{"activity_id": "work-failed", "text": f"I couldn't complete that turn because {expected_reason}",
                                 "function": "inform", "truth_stage": "context_grounded",
                                 "source_responsibility_refs": ["turn"],
                                 "addressed_need_ids": [need.need_id],
                                 "delivery_phase": "immediate"}],
                    need_outcomes={need.need_id: "covered"},
                )
            return SocialCognitionResolution(
                request_id=request.request_id, snapshot_digest=request.snapshot_digest(), model_call_count=1,
                disposition="communicate", reason_summary="The greeting is independent of the turn action.",
                activities=[{"activity_id": "greet", "text": "Hello!", "function": "respond",
                             "truth_stage": "context_grounded", "source_responsibility_refs": ["hello"],
                             "addressed_need_ids": [need.need_id for need in request.communication_needs
                                                    if need.source_responsibility_refs == ["hello"]]}],
                need_outcomes={need.need_id: "covered" if need.source_responsibility_refs == ["hello"] else "pending"
                               for need in request.communication_needs},
            )

        async def resolve_goal_association(self, *args, **kwargs):
            return body_goal_association(source_ref="turn").model_copy(
                update={"non_goal_responsibility_refs": ["hello"]},
            )

        async def stream_plan_advance(self, session, *, request, **kwargs):
            await social_started.wait()
            planner_failed.set()
            if failure == "planner_exception":
                raise RuntimeError("planner transport failed")
            yield FastPlannerStreamFailure(
                turn_id=request.sid, failure_stage="before_commit",
                failure_class="fast_stream_contract_invalid", failure_domain="model_contract",
                reason="Direction source missing.", retryable=False,
            )

    class Runtime(FakeRuntime):
        async def submit_response(self, packet, **kwargs):
            submitted.append(packet)
            return packet

        async def record_social_delivery(self, *args, **kwargs):
            return failure != "playback"

    runtime = Runtime()
    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=CanonicalPlanRuntimeAdapter(runtime),
        policy=CognitiveRuntimePolicy(mode="apply"),
    )
    core, envelope = admitted_core("Hello, then turn left.", sid="mixed", language="en-US", responsibilities=[
        {"local_ref": "hello", "outcome": "Respond to the greeting",   "confidence": 1},
        {"local_ref": "turn", "outcome": "Turn left",   "confidence": 1},
    ], cognitive_requests=[
        {"authority": "planner", "responsibility_refs": ["turn"], "reason_summary": "Plan the requested turn."},
    ])
    task = asyncio.create_task(coordinator.resolve(
        None, text=envelope.original_input.text, sid="mixed", language="en-US",
        context={}, history=[], core_interpretation=core, turn_envelope=envelope,
    ))
    try:
        await asyncio.wait_for(planner_failed.wait(), 1)
        for _ in range(10):
            await asyncio.sleep(0)
        assert not task.done(), "Work failure must not terminate pending independent communication"
        assert not cancelled
        if failure == "interrupt":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert cancelled and not submitted
            return
        release_social.set()
        result = await asyncio.wait_for(task, 1)
        assert result.status == "error"
        assert result.metadata["failure_class"] == (
            "RuntimeError" if failure == "planner_exception" else "fast_stream_contract_invalid"
        )
        assert not cancelled
        assert all(not packet.capabilities for packet in submitted)
        if failure in {"social", "playback"}:
            assert result.interaction_response is None
            assert any(item.get("stage") == "social_cognition" for item in result.metadata["stage_diagnostics"])
        else:
            assert len(submitted) == 2
            assert submitted[0].speech[0].text == "Hello!"
            expected_reason = (
                "planner transport failed"
                if failure == "planner_exception"
                else "Direction source missing."
            )
            assert expected_reason in result.interaction_response.speech[0].text
            assert result.interaction_response.metadata["presentation_already_dispatched"] is True
    finally:
        release_social.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await coordinator.cancel_social_interaction()


@pytest.mark.asyncio
async def test_sc_delivery_remains_visible_after_canonical_goal_binding():
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimePolicy, GoalDrivenRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from orchestrator.runtime.playback_delivery import PlaybackDeliveryLifecycle

    current = request(goal_ids=[], source_turn={"turn_id": "turn-user"})
    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return await SocialCognitionResolver(Model(response(source_goal_ids=[])), Catalog()).resolve(request)

    ledger = InteractionLedger()
    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(), policy=CognitiveRuntimePolicy(mode="apply"),
        interaction_ledger=ledger,
    )
    _, response_packet = await coordinator.resolve_social_interaction(
        None, request=current, session_id="sid", snapshot_is_current=lambda: True,
    )
    speech = response_packet.speech[0]
    delivery = PlaybackDeliveryLifecycle(interaction_event_sink=ledger.record_playback_event)
    delivery.register_turn_speech_event(
        session_id="sid", turn_id=speech.metadata["turn_id"], generation=1, orders=[1],
        normalized_text=speech.text, stage="social_cognition", purpose="acknowledge",
        communicative_activity_ids=speech.metadata["communicative_activity_ids"],
    )
    scoped = lambda: ledger.context("sid", goal_ids=["canonical-goal"], turn_id="turn-user")
    assert scoped().already_spoken == []
    delivery.complete_turn_speech_order(generation=1, order=1, session_id="sid", completed=True, reason="completed")
    assert [row["text"] for row in scoped().already_spoken] == [speech.text]


@pytest.mark.asyncio
@pytest.mark.parametrize("fresh", [False, True])
@pytest.mark.parametrize("terminal_status", ["completed", "failed", "cancelled"])
async def test_sc_expression_uses_real_runtime_queue_and_completion_ledger(fresh, terminal_status):
    from orchestrator.runtime.builtin_capability_providers import MockCapabilityProvider
    from orchestrator.runtime.cognitive_runtime import (
        CognitiveRuntimePolicy,
        GoalDrivenRuntimeCoordinator,
    )
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.auxiliary_activity_test_support import social_capability_definition as _definition

    ledger = InteractionLedger()
    runtime = InteractionRuntimeCoordinator(lambda _: {"scheduled": True}, interaction_ledger=ledger)
    entered, release = asyncio.Event(), asyncio.Event()
    class Provider(MockCapabilityProvider):
        async def execute(self, request, definition, context):
            entered.set()
            await release.wait()
            result = await super().execute(request, definition, context)
            return result.model_copy(update={"status": terminal_status})
    provider = Provider("test.social")
    runtime.registry.register(_definition("test.social.blink").model_copy(update={
        "provider_id": provider.provider_id, "output_schema": {"type": "object"},
    }))
    runtime.runtime.register_provider(provider)
    current = request(goal_ids=[], source_turn={"turn_id": "turn-user"})
    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            return SocialCognitionResolution(
                **response(text="", function="nonverbal", source_goal_ids=[], auxiliary_activities=[{
                    "auxiliary_activity_id": "blink", "capability_id": "test.social.blink", "args": {"count": 1},
                    "anchor_kind": "communicative_act", "anchor_id": "sc-act",
                }]), request_id=request.request_id, snapshot_digest=request.snapshot_digest(), model_call_count=1,
            )
    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=CanonicalPlanRuntimeAdapter(runtime),
        policy=CognitiveRuntimePolicy(mode="apply"), interaction_ledger=ledger,
    )
    resolved = await coordinator.resolve_social_interaction(
        None, request=current, session_id="sid", snapshot_is_current=lambda: fresh,
    )
    if not fresh:
        assert resolved is None
        assert provider.calls == []
        return
    _, packet = resolved
    dispatch = await runtime.submit_response(packet, session_id="sid")
    tasks = [asyncio.create_task(runtime.wait_dispatch(dispatch))]
    if fresh:
        await asyncio.wait_for(entered.wait(), 1)
        pending = ledger.context("sid", goal_ids=["later-goal"], turn_id="turn-user")
        assert any(row["event_type"] == "social_decoration_committed" for row in pending.social_decorations)
        assert not any(row["event_type"] == "social_decoration_completed" for row in pending.social_decorations)
        release.set()
    await asyncio.gather(*tasks)
    assert len(provider.calls) == int(fresh)
    assert not packet.speech
    if fresh:
        assert provider.calls[0].metadata["turn_id"] == "turn-user"
        assert provider.calls[0].metadata["source_goal_ids"] == []
        events = ledger.events("sid")
        assert any(event.event_type == "social_decoration_" + terminal_status for event in events)
        assert not any(event.event_type == "speech_playback_completed" for event in events)


@pytest.mark.asyncio
async def test_social_terminal_ledger_has_one_writer_through_cognitive_closure():
    from orchestrator.orchestrator import VoiceAssistant
    from orchestrator.runtime.builtin_capability_providers import MockCapabilityProvider
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.interaction import CapabilityRequest, InteractionResponse
    from tests.auxiliary_activity_test_support import social_capability_definition as _definition

    class CountingLedger(InteractionLedger):
        def __init__(self):
            super().__init__()
            self.social_result_calls = 0

        def record_social_results(self, **kwargs):
            self.social_result_calls += 1
            return super().record_social_results(**kwargs)

    ledger = CountingLedger()
    runtime = InteractionRuntimeCoordinator(
        lambda _: {"scheduled": True},
        interaction_ledger=ledger,
    )
    provider = MockCapabilityProvider("test.social")
    runtime.registry.register(
        _definition("test.social.blink").model_copy(
            update={
                "provider_id": provider.provider_id,
                "output_schema": {"type": "object"},
            }
        )
    )
    runtime.runtime.register_provider(provider)
    packet = InteractionResponse(
        interaction_id="single-social-ledger-writer",
        capabilities=[CapabilityRequest(
            request_id="blink",
            capability_id="test.social.blink",
            args={"count": 1},
            timing="parallel",
            metadata={
                "source": "social_cognition_auxiliary_activity",
                "semantic_owner": "social_cognition",
                "execution_role": "social_decoration",
                "auxiliary_plan_activity": True,
                "source_goal_ids": [],
            },
        )],
        metadata={
            "social_expression_materialized": True,
            "turn_id": "turn-social-ledger",
            "session_id": "sid-social-ledger",
        },
    )
    dispatch = await runtime.submit_response(packet, session_id="sid-social-ledger")
    execution = await runtime.wait_dispatch(dispatch)
    assert ledger.social_result_calls == 1

    assistant = bare_voice_assistant()
    assistant.interaction_runtime = runtime
    assistant.session_log = lambda *args, **kwargs: None
    status = await assistant._close_cognitive_execution(
        response=dispatch.source_response,
        execution=execution,
        session_id="sid-social-ledger",
        generation=0,
        provider_status=None,
    )
    assert status == "not_applicable"
    assert ledger.social_result_calls == 1


@pytest.mark.asyncio
async def test_optional_provider_loss_does_not_suppress_anchored_speech():
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.interaction import InteractionResponse, InteractionSpeech, CapabilityRequest
    spoken = []
    async def speak(args):
        spoken.append(args["text"])
        return {"scheduled": True}
    ledger = InteractionLedger()
    runtime = InteractionRuntimeCoordinator(speak, interaction_ledger=ledger)
    packet = InteractionResponse(interaction_id="provider-loss", speech=[InteractionSpeech(text="Hello.",
        metadata={"coordination_id": "anchor", "lane_start_policy": "prepared_start"})],
        capabilities=[CapabilityRequest(request_id="blink", capability_id="soridormi.blink_eyes", timing="parallel",
            metadata={"coordination_id": "anchor", "lane_start_policy": "prepared_start",
                "source": "social_cognition_auxiliary_activity", "semantic_owner": "social_cognition",
                "execution_role": "social_decoration", "auxiliary_plan_activity": True, "source_goal_ids": []})],
        metadata={"social_expression_materialized": True, "turn_id": "turn", "session_id": "sid"})
    dispatch = await runtime.submit_response(packet, session_id="sid")
    result = await runtime.wait_dispatch(dispatch)
    assert spoken == ["Hello."]
    assert result.status == "completed"
    assert dispatch.runtime_response.capabilities == []
    assert dispatch.runtime_response.metadata["social_expression_admission_failures"][0]["reason_code"] == "social_expression_unavailable"
    assert any(event.event_type == "social_decoration_failed" for event in ledger.events("sid"))


@pytest.mark.parametrize("kind", ["input", "confirmation"])
@pytest.mark.parametrize("phase", [None, "immediate", "pre_action", "final"])
def test_native_question_need_requires_question_function_without_forcing_optional_speech(kind, phase):
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    current = request(communication_needs=[SocialCommunicationNeed(
        need_id="question", owner="planner", kind=kind, reference_id="plan:1",
        source_goal_ids=["goal:1"], delivery_phase=phase)])
    schema = social_cognition_response_schema(current, [])
    valid = response(function="ask", delivery_phase=phase or "immediate", addressed_need_ids=["question"])
    valid["need_outcomes"] = {"question": "covered"}
    Draft202012Validator(schema).validate(valid)
    for function in ("ask", "respond", "inform"):
        act = {**valid["activities"][0], "function": function}
        accepted = []
        for branch in schema["$defs"]["SocialCommunicativeAct"]["oneOf"]:
            native = copy.deepcopy(branch); native.pop("allOf", None); native["$defs"] = schema["$defs"]
            accepted.append(Draft202012Validator(native).is_valid(act))
        assert any(accepted) == (function == "ask")
        # Optional communication remains a separate decision with no false coverage.
        act["addressed_need_ids"] = []
        Draft202012Validator(schema).validate({**valid, "activities": [act], "need_outcomes": {"question": "pending"}})


@pytest.mark.parametrize("owner,relation", [("planner", "alternative"), ("runtime", "safe_adjustment")])
def test_changed_scope_requires_asking_even_with_an_independent_answer(owner, relation):
    from agent.app.social_cognition import social_cognition_prompt
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    answer = SocialCommunicationNeed(need_id="answer", owner="planner", kind="answer",
        reference_id="plan:1", source_goal_ids=["goal:1"], delivery_phase="immediate")
    confirmation = SocialCommunicationNeed(need_id="confirm", owner=owner, kind="confirmation",
        reference_id="plan:1", source_goal_ids=["goal:1"], delivery_phase="pre_action",
        facts={"plan_relation": relation})
    current = request(communication_needs=[answer, confirmation])
    schema = social_cognition_response_schema(current, [])
    missing = response(function="respond", delivery_phase="immediate", addressed_need_ids=["answer"])
    missing["need_outcomes"] = {"confirm": "covered", "answer": "covered"}
    asked = response(function="ask", delivery_phase="pre_action", addressed_need_ids=["confirm"],
                     text="I can turn but cannot lift it. Would you like me just to turn?")
    asked["need_outcomes"] = {"confirm": "covered", "answer": "pending"}
    for contract in (schema, {"$defs": schema["$defs"], "oneOf": schema["oneOf"]}):
        validator = Draft202012Validator(contract)
        assert not validator.is_valid(missing)
        validator.validate(asked)
    assert "specific proposed Work" in social_cognition_prompt(current, [], num_ctx=65536)


@pytest.mark.parametrize("disposition", ["unavailable", "refused"])
def test_single_planner_limitation_counts_only_distinct_messages(disposition):
    from agent.app.social_cognition import _message_count_wire_schema
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(
        need_id="limit", owner="planner", kind="result", reference_id="plan:1",
        source_goal_ids=["goal:1"], facts={"disposition": disposition},
    )
    current = request(trigger="work_state", communication_needs=[need])
    validator = Draft202012Validator(_message_count_wire_schema(
        social_cognition_response_schema(current, []), current,
    ))
    reply = response(function="respond", addressed_need_ids=["limit"], text="I cannot do that.")
    reply.update(need_outcomes={"limit": "covered"}, message_count="one")
    validator.validate(reply)
    assert not validator.is_valid({**reply, "activities": reply["activities"] * 2})


def test_limitation_binds_the_current_request_to_its_unresolved_effects_as_data():
    from agent.app.social_cognition import _social_output_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    text = 'Can you reserve a table for "Lee" tomorrow?'
    need = SocialCommunicationNeed(
        need_id="limit", owner="planner", kind="result", reference_id="plan:1",
        source_goal_ids=["goal:1"], facts={
            "disposition": "unavailable", "step_ids": [], "unresolved": ["No booking provider."],
            "coverage": "uncertain", "rationale": "No current way to book.", "metadata": {"private": True},
        },
    )
    current = request(trigger="work_state", communication_needs=[need],
                      source_turn={"turn_id": "source", "original_text": text})
    notice = _social_output_notice(current, counted=True, deep=False)
    supplied = [json.loads(line) for line in notice.splitlines() if line.startswith("{")]
    expected = {"original_text": text, "disposition": "unavailable", "coverage": "uncertain",
                "rationale": "No current way to book.", "unresolved": need.facts["unresolved"]}
    assert supplied == [{**expected, "step_ids": []}]
    del need.facts["step_ids"]
    notice = _social_output_notice(current, counted=True, deep=False)
    assert [json.loads(line) for line in notice.splitlines() if line.startswith("{")] == [expected]


def test_evidence_answer_quotes_the_question_with_complete_current_receipts_only():
    from agent.app.social_cognition import _planner_reply_focus, _social_output_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    text = "How long was the trip?"
    need = SocialCommunicationNeed(need_id="answer", owner="planner", kind="answer",
                                   reference_id="plan:1", source_goal_ids=["goal:1"])
    receipt = {"evidence_id": "now", "status": "completed", "data": {"distance_m": 18, "duration_s": None}}
    current = request(trigger="evidence", communication_needs=[need], evidence_refs=["now"],
                      source_turn={"turn_id": "source", "original_text": text},
                      context={"trusted_terminal_evidence": [
                          {"evidence_id": "old", "data": {"duration_s": 60}}, receipt,
                      ]})
    notice = _social_output_notice(current, counted=True, deep=False)
    assert [json.loads(line) for line in notice.splitlines() if line.startswith("{")] == [
        {"original_text": text, "trusted_terminal_evidence": [receipt]}
    ]
    assert not _planner_reply_focus(current.model_copy(update={"evidence_refs": ["now", "missing"]}))
    assert not _planner_reply_focus(current.model_copy(update={"source_turn": {"original_text": "x" * 2049}}))
    need.facts["value_withheld"] = True
    assert not _planner_reply_focus(current)


def test_one_changed_scope_confirmation_binds_a_single_question():
    from agent.app.social_cognition import _message_count_wire_schema, _proposal_notice
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    need = SocialCommunicationNeed(
        need_id="confirm", owner="runtime", kind="confirmation",
        reference_id="plan:1", source_goal_ids=["goal:1"], delivery_phase="pre_action",
        facts={"plan_relation": "alternative", "provider_confirmation_steps": [
            {"capability_id": "soridormi.turn_in_place", "args": {"direction": "left"},
             "metadata": {"reason": "unrelated background"}},
            {"capability_id": "soridormi.blink_eyes", "args": {"count": 2}},
        ]},
    )
    current = request(trigger="work_state", communication_needs=[need])
    canonical = social_cognition_response_schema(current, [])
    wire = _message_count_wire_schema(canonical, current)
    notice = _proposal_notice(current)
    assert "soridormi.turn_in_place" in notice and "left" in notice
    assert "soridormi.blink_eyes" in notice and '"count": 2' in notice
    assert "unrelated background" not in notice
    question = response(function="ask", delivery_phase="pre_action", addressed_need_ids=["confirm"],
                        text="I cannot lift it. Do you still want me to turn left and blink twice?")
    question.update(need_outcomes={"confirm": "covered"}, message_count="one")
    validator = Draft202012Validator(wire)
    validator.validate(question)
    assert not validator.is_valid({**question, "activities": question["activities"] * 2})
    ordinary = need.model_copy(update={"facts": {}})
    assert _message_count_wire_schema(canonical, current.model_copy(
        update={"communication_needs": [ordinary]},
    )) is canonical


def test_social_expression_cardinality_is_semantic_not_schema_policy() -> None:
    from agent.app.social_cognition import social_cognition_response_schema
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionRequest

    current = SocialCognitionRequest(
        request_id="sc-autonomous-expression",
        trigger="interpretation",
        source_refs=["turn:1"],
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1",
            outcome="Greet the person and answer their social question.",


            confidence=1.0,
        )],
        source_turn={"turn_id": "turn:1", "original_text": "Hello, how are you?"},
        context={"interaction_context": {"already_spoken": [], "pending_speech": []}},
    )
    candidates = [{
        "capability_id": "test.wave",
        "input_schema": {
            "type": "object",
            "properties": {"count": {"type": "integer", "minimum": 1}},
            "additionalProperties": False,
        },
    }]

    schema = social_cognition_response_schema(current, candidates)
    assert "maxItems" not in schema["properties"]["activities"]
    contract = schema["$defs"]["SocialCommunicativeAct"]
    for branch in contract.get("oneOf", [contract]):
        assert "maxItems" not in branch["properties"]["auxiliary_activities"]

    # Cardinality is a semantic choice: more than the old 3-expression/8-act quotas
    # remains structurally legal when every item otherwise satisfies the contract.
    auxiliaries = [{
        "auxiliary_activity_id": f"wave-{index}",
        "capability_id": "test.wave",
        "args": {"count": 1},
        "anchor_kind": "communicative_act",
        "anchor_id": "sc-act",
    } for index in range(5)]
    rich = response(
        text="Hi!",
        function="respond",
        source_goal_ids=[],
        source_responsibility_refs=["r1"],
        auxiliary_activities=auxiliaries,
    )
    Draft202012Validator(schema).validate(rich)
    SocialCognitionOutput.model_validate(rich)


def test_social_authority_uses_semantic_stop_condition_not_action_quota() -> None:
    from agent.app.social_cognition import SOCIAL_COGNITION_AUTHORITY_PROMPT

    prompt = SOCIAL_COGNITION_AUTHORITY_PROMPT.lower()
    assert "there is no target number of expressions" in prompt
    assert "no requirement to use an available capability" in prompt
    assert "contributes distinct social meaning" in prompt
    assert "availability alone is never a reason to add one" in prompt
    assert "stop the decision as soon as the intended social response is complete" in prompt
    assert "do not create a sibling communicative act merely to enumerate another gesture" in prompt


def test_social_model_context_does_not_reinterpret_generic_dialogue_history() -> None:
    from agent.app.social_cognition import _social_model_context

    interaction = {
        "already_spoken": [],
        "pending_speech": [],
        "prior_delivered_speech": [{"turn_id": "old", "text": "Hi!"}],
    }
    projected = _social_model_context({
        "history": [
            {"role": "user", "text": "Hello, how are you?"},
            {"role": "assistant", "text": "Huh, that didn't go through."},
        ],
        "core_interpretation": {"responsibilities": [{"outcome": "old duplicate"}]},
        "interaction_context": interaction,
        "other_evidence": {"status": "retain"},
    })

    assert "history" not in projected
    assert "core_interpretation" not in projected
    assert projected["interaction_context"] == interaction
    assert projected["other_evidence"] == {"status": "retain"}


def test_formal_answer_resolves_only_its_planner_cited_user_turns():
    from agent.app.social_cognition import social_cognition_prompt
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    def need(name, ref, citations):
        return SocialCommunicationNeed(need_id=name, owner="planner", kind="answer", reference_id="plan",
                                       source_responsibility_refs=[ref], facts={"context_source_ids": citations})

    first = need("instrument", "r1", {"r1": ["turn-1", "absent", "current"], "r2": ["other"]})
    second = need("venue", "r2", {"r2": ["turn-2"]})
    history = [
        {"sid": "turn-1", "role": "user", "text": "I play the cello."},
        {"sid": "turn-1", "role": "assistant", "text": "I imagine it is a violin."},
        {"sid": "turn-2", "role": "user", "text": "We practise at the town hall."},
        {"sid": "other", "role": "user", "text": "An unrelated private conversation."},
        {"sid": "current", "role": "user", "text": "An echo of this turn."},
    ]
    current = request(communication_needs=[first, second], context={"history": history}, source_turn={"turn_id": "current"})
    packet = social_cognition_prompt(current, [], num_ctx=32768)
    snapshot = json.loads(packet.split("Trusted interaction snapshot:\n", 1)[1])
    assert snapshot["cited_user_statements"] == {
        "turn-1": "I play the cello.", "turn-2": "We practise at the town hall.",
    }
    assert "I imagine" not in packet and "unrelated private" not in packet
    assert "history" not in snapshot["request"]["context"]
    assert all("cited_user_statements" not in n.facts for n in current.communication_needs)


@pytest.mark.parametrize(("changes", "rows", "expected"), [
    ({}, [{"role": "user", "text": "original"}, {"role": "user", "text": "original"}], True),
    ({}, [{"role": "user", "text": "original"}, {"role": "user", "text": "conflicting"}], False),
    ({}, [{"role": "user", "text": "original", "metadata": {"cognitive_gateway_admission": "suppress"}}], False),
    ({}, [{"role": "user", "text": "original", "conversation_id": "old"}], False),
    ({}, [{"role": "assistant", "text": "original"}], False),
    ({"kind": "result", "owner": "runtime"}, [{"role": "user", "text": "original"}], False),
])
def test_cited_statement_requires_one_eligible_source(changes, rows, expected):
    from agent.app.social_cognition import social_cognition_prompt
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    n = SocialCommunicationNeed(need_id="answer", owner="planner", kind="answer", reference_id="plan",
                                source_responsibility_refs=["r"], facts={"context_source_ids": {"r": ["old"]}})
    current = request(communication_needs=[n.model_copy(update=changes)], context={
        "history": [dict(sid="old", **row) for row in rows], "conversation_id": "now",
    })
    packet = social_cognition_prompt(current, [], num_ctx=32768)
    snapshot = json.loads(packet.split("Trusted interaction snapshot:\n", 1)[1])
    assert ("cited_user_statements" in snapshot) is expected


def test_a_repeated_snapshot_subtree_points_to_its_first_copy():
    """Live 2026-10-24: one Goal list appeared three times and Evidence in four places in a
    165k-character SC prompt. Repeats are replaced by a pointer; nothing unique is removed."""
    from agent.app.social_cognition import _without_repeated_subtrees

    goals = [{"goal_id": "g1", "description": "read tomorrow's forecast " * 12}]
    packet = {"request": {"context": {"working_goal_memory": goals, "goal_association_candidates": goals,
                                      "small": ["r1"], "also_small": ["r1"]}}}
    compact = _without_repeated_subtrees(packet)
    context = compact["request"]["context"]
    assert context["working_goal_memory"] == goals
    assert context["goal_association_candidates"] == {"same_as": "request.context.working_goal_memory"}
    assert context["small"] == context["also_small"] == ["r1"]
    assert packet["request"]["context"]["goal_association_candidates"] == goals  # input untouched


@pytest.mark.parametrize("trigger,goal_ids,failure,retain", [
    ("interpretation", [], {}, False),
    ("work_state", [], {"status": "failed"}, False),
    # A Goal-bound SC keeps its bound Goals' canonical snapshots, not the legacy task views
    # that restate them (owner choice 2026-10-24: a 165k-character SC prompt exceeded the budget).
    ("work_state", ["current-goal"], {}, False),
])
def test_social_context_filters_nested_unbound_tasks_without_losing_memory(
    trigger, goal_ids, failure, retain,
):
    from agent.app.social_cognition import _social_model_context

    memory = {
        "active_task_contexts": [{"goal": "Old unrelated identity question"}],
        "active_task_snapshots": [{"last_user_update": "Old water request"}],
        "current_task": {"goal_id": "old-goal"},
        "current_task_context": {"goal": "Old unrelated identity question"},
        "active_memory": {"entries": [{"content": "Prefers Chinese"}]},
        "recent_user_request": "Speak Chinese now",
        "recent_tool_evidence": [{"source_ref": "observed-scene"}],
    }
    context = {"session_memory": memory, "current_task": memory["current_task"],
               "work_failure": failure,
               "active_goal_snapshots": [{"goal_id": "current-goal"}, {"goal_id": "other-goal"}]}
    projected = _social_model_context(context, trigger=trigger, goal_ids=goal_ids)
    if goal_ids:
        assert projected["active_goal_snapshots"] == [{"goal_id": "current-goal"}]
    for key in ("active_task_contexts", "active_task_snapshots", "current_task_context"):
        assert (key in projected["session_memory"]) is retain
    # A bound current_task remains once at the top level, without a Memory mirror.
    assert "current_task" not in projected["session_memory"]
    assert ("current_task" in projected) is retain
    if retain:
        assert projected["current_task"] == memory["current_task"]
    for key in ("active_memory", "recent_user_request", "recent_tool_evidence"):
        assert projected["session_memory"][key] == memory[key]
    assert context["session_memory"] is memory
    assert "current_task" in memory


@pytest.mark.parametrize("core_turn", ["current", "older", ""])
def test_social_context_retains_current_umi_routing_without_widening_act_scope(core_turn):
    from agent.app.social_cognition import social_cognition_prompt, validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    greeting = CognitiveResponsibilityProposal(
        local_ref="greet", outcome="Greet the user",
         confidence=1,
    )
    body = CognitiveResponsibilityProposal(
        local_ref="turn", outcome="Turn left",  confidence=1,
    )
    core = {
        "authority": "user_meaning_interpretation", "turn_id": core_turn,
        "responsibilities": [greeting.model_dump(), body.model_dump()],
        "meaning_uncertainties": [],
        "cognitive_requests": [
            {"authority": "social_cognition", "responsibility_refs": ["greet"]},
            {"authority": "planner", "responsibility_refs": ["turn"]},
        ],
    }
    current = SocialCognitionRequest(
        request_id="sc-current", trigger="interpretation", source_refs=["current"],
        source_turn={"turn_id": "current", "original_text": "Hello, turn left."},
        responsibilities=[greeting], context={"core_interpretation": core},
    )
    before = current.model_dump(mode="json")
    prompt = social_cognition_prompt(current, [], num_ctx=8192)
    projected = json.loads(prompt.split("Trusted interaction snapshot:\n", 1)[1])["request"]
    if core_turn == "current":
        assert projected["context"]["core_interpretation"] == core
    else:
        assert "core_interpretation" not in projected["context"]
    assert [item["local_ref"] for item in projected["responsibilities"]] == ["greet"]
    assert current.model_dump(mode="json") == before

    # Read-only sibling meaning must not become SC fulfillment provenance.
    raw = response(text="Hello!", source_goal_ids=[], source_responsibility_refs=["turn"])
    assert not Draft202012Validator(social_cognition_response_schema(current, [])).is_valid(raw)
    with pytest.raises(ValueError):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(raw), current, [])


def test_social_model_context_compacts_redundant_mind_without_losing_social_self() -> None:
    from agent.app.social_cognition import _social_model_context
    from shared.chromie_contracts.mind import default_mind_profile

    mind = default_mind_profile().prompt_context(max_chars=5000)
    context = {"mind": mind}
    projected = _social_model_context(context)["mind"]

    assert projected["owner_approved"] is True
    assert projected["identity"]["name"] == "Chromie"
    assert "smart" in projected["personality_expression"]["core_traits"]
    assert projected["worldview"]
    assert projected["household_values"]
    assert projected["social_interaction_style"] == mind["social_interaction_style"]
    assert projected["long_term_goals"] == mind["long_term_goals"]
    assert projected["deliberation_policy"] == mind["deliberation_policy"]
    assert projected["experience_tuning_policy"] == mind["experience_tuning_policy"]
    assert "prompt_summary" not in projected
    assert "reflex_policy" not in projected
    assert "internal_components" not in projected.get("self_model", {})
    assert len(json.dumps(projected, ensure_ascii=False)) < len(
        json.dumps(mind, ensure_ascii=False)
    ) * 0.75


def test_interpretation_prompt_keeps_current_turn_foreground_and_hides_unbound_goal_memory():
    from agent.app.social_cognition import social_cognition_prompt
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    current = request(
        trigger="interpretation",
        source_refs=["turn:joke"],
        goal_ids=[],
        source_turn={"turn_id": "turn:joke", "original_text": "Tell me a joke."},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="tell a joke",
             confidence=1.0,
        )],
        context={
            "active_goal_snapshots": [{
                "goal_id": "goal-weather",
                "description": "Determine tomorrow's weather in Chongqing.",
            }],
            "working_goal_memory": [{
                "goal_id": "goal-weather",
                "description": "Determine tomorrow's weather in Chongqing.",
            }],
            "long_term_goal_memory": [{
                "goal_id": "goal-weather",
                "summary": "Tomorrow weather in Chongqing.",
            }],
            "work_decision_pending": False,
            "interaction_context": {
                "events": [], "already_spoken": [], "pending_speech": [],
                "prior_delivered_speech": [{
                    "turn_id": "old-weather-turn",
                    "text": "I said I would check the weather.",
                    "metadata": {"communicative_activity_ids": ["old-act"]},
                }],
            },
        },
    )
    prompt = social_cognition_prompt(current, [], num_ctx=8192)
    assert "tell a joke" in prompt
    assert "I said I would check the weather" in prompt
    assert "goal-weather" not in prompt
    assert "Determine tomorrow's weather in Chongqing" not in prompt
    assert "working_goal_memory" not in prompt
    assert "long_term_goal_memory" not in prompt


def test_interpretation_non_speech_task_cannot_inform_result_before_planner_or_evidence():
    from agent.app.social_cognition import validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    current = request(
        trigger="interpretation",
        source_refs=["turn:weather"],
        goal_ids=[],
        source_turn={"turn_id": "turn:weather", "original_text": "Will it rain tomorrow?"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="determine whether it will rain tomorrow",
              confidence=1.0,
        )],
        context={"work_decision_pending": True, "interaction_context": {
            "events": [], "already_spoken": [], "pending_speech": [], "prior_delivered_speech": [],
        }},
    )
    wrong = SocialCognitionOutput.model_validate({
        "disposition": "communicate",
        "activities": [{
            "activity_id": "weather-result",
            "text": "According to the latest forecast, it will rain.",
            "function": "inform",
            "truth_stage": "context_grounded",
            "source_responsibility_refs": ["r1"],
        }],
        "reason_summary": "Premature result.",
        "need_outcomes": {},
    })
    with pytest.raises(ValueError, match="task result cannot be communicated"):
        validate_social_cognition_output(wrong, current, [])

    acknowledgement = SocialCognitionOutput.model_validate({
        "disposition": "communicate",
        "activities": [{
            "activity_id": "weather-ack",
            "text": "I'll check that.",
            "function": "acknowledge",
            "truth_stage": "pre_evidence",
            "progress_kind": "check_information",
            "source_responsibility_refs": ["r1"],
        }],
        "reason_summary": "Acknowledge the request without claiming a result.",
        "need_outcomes": {},
    })
    validate_social_cognition_output(acknowledgement, current, [])


def test_interpretation_schema_rejects_non_speech_context_grounded_inform():
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    current = request(
        trigger="interpretation",
        source_refs=["turn:weather"],
        goal_ids=[],
        source_turn={"turn_id": "turn:weather", "original_text": "Will it rain tomorrow?"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="determine whether it will rain tomorrow",
              confidence=1.0,
        )],
        context={"work_decision_pending": True, "interaction_context": {
            "events": [], "already_spoken": [], "pending_speech": [], "prior_delivered_speech": [],
        }},
    )
    schema = social_cognition_response_schema(current, [])
    wrong = {
        "disposition": "communicate",
        "activities": [{
            "activity_id": "weather-result",
            "text": "According to the latest forecast, it will rain.",
            "function": "inform",
            "truth_stage": "context_grounded",
            "source_responsibility_refs": ["r1"],
            "source_goal_ids": [],
            "evidence_refs": [],
            "addressed_need_ids": [],
            "repair_of_activity_ids": [],
            "auxiliary_activities": [],
        }],
        "reason_summary": "Premature result.",
        "need_outcomes": {},
        "memory_candidates": [],
        "self_memory_candidates": [],
    }
    assert list(Draft202012Validator(schema).iter_errors(wrong))


def _uncertain_fetch_request(*, uncertain=True, value_review=False):
    from shared.chromie_contracts.core_interpretation import (
        CognitiveResponsibilityProposal, UserMeaningUncertainty,
    )

    return request(
        trigger="interpretation", source_refs=["turn:that"], goal_ids=[],
        source_turn={"turn_id": "turn:that", "original_text": "把那个拿给我。"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="把那个拿给我。",
              confidence=1.0,
            value_review=value_review,
        )],
        meaning_uncertainties=[UserMeaningUncertainty(
            local_ref="u1", kind="referent", description="Which object '那个' names.",
            responsibility_refs=["r1"],
        )] if uncertain else [],
        context={"work_decision_pending": True, "interaction_context": {
            "events": [], "already_spoken": [], "pending_speech": [], "prior_delivered_speech": [],
        }},
    )


@pytest.mark.asyncio
async def test_pending_receipt_does_not_preempt_the_requested_answer_or_a_clarifying_question():
    from agent.app.social_cognition import _social_reply_scope_notice

    assert not _social_reply_scope_notice(_uncertain_fetch_request())
    current = _uncertain_fetch_request(uncertain=False)
    mixed = current.model_copy(update={
        "responsibilities": [*current.responsibilities, current.responsibilities[0].model_copy(
            update={"local_ref": "other", "outcome": "Thank the host."})],
        "context": {**current.context, "pending_work_responsibility_refs": ["r1"]},
    })
    assert not _social_reply_scope_notice(mixed)
    model = Model(response(text="我看看。", function="acknowledge", truth_stage="pre_evidence",
                           progress_kind="think", source_goal_ids=[], source_responsibility_refs=["r1"]))
    result = await SocialCognitionResolver(model, Catalog(), num_ctx=65536, num_predict=1024).resolve(current)
    assert result.model_call_count == len(model.calls) == 1
    assert model.calls[0][0].endswith("leave it out of the receipt.")
    assert result.activities[0].truth_stage == "pre_evidence"


def test_single_social_reply_and_handover_guidance_require_the_owning_need():
    from agent.app.social_cognition import _social_reply_scope_notice
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    reply = SocialCommunicationNeed(need_id="hello", owner="runtime", reference_id="turn",
                                    kind="answer", source_responsibility_refs=["r1"])
    direct = request(trigger="interpretation", communication_needs=[reply])
    assert "inside the same act" in _social_reply_scope_notice(direct)
    assert not _social_reply_scope_notice(direct.model_copy(update={"trigger": "work_state"}))
    delivery = reply.model_copy(update={"kind": "result", "facts": {
        "result_kind": "resource_delivery_handover", "status": "completed", "handed_over": ["parcel"],
    }})
    done = request(trigger="evidence", evidence_refs=["receipt"], communication_needs=[delivery])
    assert "Deliver it once" in _social_reply_scope_notice(done)
    assert not _social_reply_scope_notice(done.model_copy(update={"evidence_refs": []}))
    for changes in ({"status": "failed"}, {"handed_over": []}):
        other = delivery.model_copy(update={"facts": {**delivery.facts, **changes}})
        assert not _social_reply_scope_notice(done.model_copy(update={"communication_needs": [other]}))


def _ingress_question(truth_stage="context_grounded"):
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    act = {"activity_id": "ask-which", "text": "你是要牛奶还是水呀？", "function": "ask",
           "truth_stage": truth_stage, "source_responsibility_refs": ["r1"]}
    if truth_stage == "pre_evidence":
        act["progress_kind"] = "think"
    return SocialCognitionOutput.model_validate({
        "disposition": "communicate", "activities": [act],
        "reason_summary": "Ask which object.", "need_outcomes": {},
    })


def test_ingress_may_ask_about_a_task_meaning_umi_left_uncertain():
    """Live 2026-10-22 (clarify_bring_that_zh, must_pass): with two bottles in view, ingress SC
    asked "which one?" inside an acknowledgement and the Planner's later question was never
    said. Owner decision: ask right away, as a person would, when UMI lists the uncertainty."""
    from agent.app.social_cognition import (
        _social_current_turn_output_guard, social_cognition_response_schema,
        validate_social_cognition_output,
    )

    current = _uncertain_fetch_request()
    validate_social_cognition_output(_ingress_question(), current, [])
    with pytest.raises(ValueError, match="context-grounded"):
        validate_social_cognition_output(_ingress_question("pre_evidence"), current, [])
    assert "ask the one question that settles it" in _social_current_turn_output_guard(current)

    acts = social_cognition_response_schema(current, [])["$defs"]["SocialCommunicativeAct"]["oneOf"]
    questions = [act for act in acts if act["properties"]["function"].get("const") == "ask"]
    assert len(questions) == 1
    assert questions[0]["properties"]["truth_stage"] == {"const": "context_grounded", "type": "string"}
    assert questions[0]["properties"]["source_responsibility_refs"]["items"]["enum"] == ["r1"]
    assert questions[0]["properties"]["source_responsibility_refs"]["minItems"] == 1


@pytest.mark.parametrize("deep", [False, True])
def test_ingress_question_can_use_either_complete_source_scope(deep):
    from agent.app.social_cognition import validate_social_cognition_output

    current = _uncertain_fetch_request()
    current = current.model_copy(update={
        "responsibilities": [
            current.responsibilities[0].model_copy(update={"local_ref": ref})
            for ref in ("r1", "r2", "r3")
        ],
        "meaning_uncertainties": [current.meaning_uncertainties[0].model_copy(
            update={"responsibility_refs": ["r1", "r2"]},
        )],
        "context": {**current.context, "pending_work_responsibility_refs": ["r2"]},
    })
    schema = social_cognition_response_schema(current, [], deep=deep)
    validator = Draft202012Validator({
        "$defs": schema["$defs"], "$ref": "#/$defs/SocialCommunicativeAct",
    })
    question = _ingress_question()
    for refs, allowed in [
        (["r1"], True), (["r1", "r2"], True), (["r1", "r3"], True),
        (["r2", "r3"], False), (["outside"], False), ([], False),
    ]:
        act = question.activities[0].model_copy(update={"source_responsibility_refs": refs})
        assert validator.is_valid(act.model_dump(mode="json", exclude_none=True)) == allowed, refs
        result = question.model_copy(update={"activities": [act]})
        if allowed:
            validate_social_cognition_output(result, current, [])
        else:
            with pytest.raises(ValueError):
                validate_social_cognition_output(result, current, [])


@pytest.mark.parametrize("changes", [{"uncertain": False}, {"value_review": True}])
def test_ingress_task_question_needs_an_uncertainty_and_no_pending_value_judgment(changes):
    from agent.app.social_cognition import social_cognition_response_schema, validate_social_cognition_output

    current = _uncertain_fetch_request(**changes)
    with pytest.raises(ValueError):
        validate_social_cognition_output(_ingress_question(), current, [])
    acts = social_cognition_response_schema(current, [])["$defs"]["SocialCommunicativeAct"]["oneOf"]
    assert not [act for act in acts if act["properties"]["function"].get("const") == "ask"]


@pytest.mark.parametrize("field,kind,turn,act,expected", [
    ("already_spoken", "input", "this", "ask", True),
    ("pending_speech", "confirmation", "this", "ask", True),
    ("already_spoken", "input", "earlier", "ask", False),
    ("events", "input", "this", "ask", False),
    ("already_spoken", "result", "this", "ask", False),
    ("already_spoken", "input", "this", "acknowledge", False),
])
def test_question_reuse_guidance_is_scoped_to_pending_or_spoken_questions(field, kind, turn, act, expected):
    from agent.app.social_cognition import _social_question_reuse_guard
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    row = {"turn_id": turn, "speech_act": act, "metadata": {"communicative_activity_ids": ["act:1"]}}
    need = SocialCommunicationNeed(need_id="n1", owner="planner", kind=kind, reference_id="plan:1")
    current = request(source_turn={"turn_id": "this"}, communication_needs=[need],
                      context={"interaction_context": {field: [row]}})
    assert bool(_social_question_reuse_guard(current)) is expected


@pytest.mark.parametrize("variant", ["meaning_question", "not_a_question", "other_input"])
def test_the_ingress_question_already_asks_the_planners_later_meaning_need(variant):
    """Live 2026-10-23 (clarify_bring_that_zh): the Planner then decided clarify for the uncertain
    "那个"; SC reused its delivered "你是说那个牛奶瓶吗？" for that input need and the contract
    rejected it ("a prior communicative act cannot answer a later input"), so the turn ended in
    "抱歉，我没能完成刚才那个任务。". Only a question the ledger records about that uncertain
    meaning may cover the Planner's need for it; a relabelled acknowledgement still may not.
    Live 2026-10-28 (elder_glasses_zh): the decoder offered the earlier "这是谁的老花镜呀？" for the
    later "where are they?" need and the contract rejected it; the decoder now offers the same choice."""
    from agent.app.social_cognition import social_cognition_response_schema, validate_social_cognition_output
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    gap = {"gap_id": "u1", "description": "Which object '那个' names.", "blocking": True, "resolved": False,
           "required_for": ["soridormi.acquire_and_deliver_resource"], "preferred_resolution": "ask_user",
           "source_kind": "execution_input" if variant == "other_input" else "unresolved_meaning",
           "source_reference": "Which object '那个' names.", "resolution_sources_considered": ["authoritative_context"]}
    need = SocialCommunicationNeed(
        need_id="need:which", owner="planner", kind="input", reference_id="plan:that",
        source_goal_ids=["goal:that"], source_responsibility_refs=["r1"],
        facts={"role": "clarification", "source_responsibility_refs": ["r1"], "information_gaps": [gap]},
    )
    asked = {"text": "你是说那个牛奶瓶吗？", "speech_act": "" if variant == "not_a_question" else "ask",
             "metadata": {"communicative_activity_ids": ["ask-which"], "addressed_need_ids": [],
                          "source_responsibility_refs": ["r1"]}}
    ingress = _uncertain_fetch_request()
    current = ingress.model_copy(update={
        "trigger": "work_state", "source_refs": ["plan:that"], "goal_ids": ["goal:that"],
        "communication_needs": [need],
        "context": {**ingress.context, "work_decision_pending": False, "interaction_context": {
            "events": [asked], "already_spoken": [asked], "pending_speech": [], "prior_delivered_speech": []}},
    })
    reuse = SocialCognitionOutput.model_validate({
        "disposition": "communicate", "reason_summary": "The question already asks it.",
        "need_outcomes": {"need:which": "covered"},
        "activities": [{"activity_id": "ask-which", "text": "你是说那个牛奶瓶吗？", "function": "ask",
                        "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"],
                        "source_goal_ids": ["goal:that"], "addressed_need_ids": ["need:which"]}],
    })
    acts = social_cognition_response_schema(current, [])["$defs"]["SocialCommunicativeAct"]["oneOf"]
    reused = [act["properties"]["addressed_need_ids"] for act in acts
              if act["properties"]["activity_id"].get("const") == "ask-which"]
    assert any("need:which" in (item.get("items") or {}).get("enum", []) for item in reused) is (
        variant == "meaning_question")
    if variant == "meaning_question":
        validate_social_cognition_output(reuse, current, [])
    else:
        with pytest.raises(ValueError, match="prior communicative act cannot answer"):
            validate_social_cognition_output(reuse, current, [])


@pytest.mark.parametrize("earlier_binding", [False, True])
def test_words_said_before_work_evidence_cannot_cover_its_answer(earlier_binding):
    """Live 2026-10-24 (memory_language_pref_zh): a Work-state line said "Today is Monday." before
    the clock Evidence reached Social Cognition; the evidence call reused it unchanged, relabelled
    context_grounded, to cover the clock answer, and the person heard Monday on a Saturday. Only
    words written with the Evidence, or the same act already bound to that answer, can cover it."""
    from agent.app.social_cognition import social_cognition_response_schema, validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    need = SocialCommunicationNeed(
        need_id="need:date", owner="planner", kind="answer", reference_id="plan:date",
        source_goal_ids=["goal:date"],
        facts={"disposition": "respond", "completed_work_dependencies": [
            {"evidence_id": "evidence:clock", "step_id": "act_0", "status": "completed"}]},
    )
    said = {"text": "Today is Monday.", "speech_act": "inform", "metadata": {
        "communicative_activity_ids": ["inform_date"], "source_responsibility_refs": ["r1"],
        "addressed_need_ids": ["need:date"] if earlier_binding else []}}
    current = request(
        trigger="evidence", source_refs=["evidence:clock"], goal_ids=["goal:date"],
        evidence_refs=["evidence:clock"], communication_needs=[need],
        source_turn={"turn_id": "turn:date", "original_text": "今天星期几？"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="今天星期几",
            confidence=1.0)],
        context={"interaction_context": {"events": [said], "already_spoken": [said], "pending_speech": [],
                                         "prior_delivered_speech": []}},
    )

    def covering(activity_id, text):
        return SocialCognitionOutput.model_validate({
            "disposition": "communicate", "reason_summary": "Answer the date.",
            "need_outcomes": {"need:date": "covered"},
            "activities": [{"activity_id": activity_id, "text": text, "function": "inform",
                            "truth_stage": "post_evidence", "evidence_refs": ["evidence:clock"],
                            "source_responsibility_refs": ["r1"], "source_goal_ids": ["goal:date"],
                            "addressed_need_ids": ["need:date"]}],
        })

    acts = social_cognition_response_schema(current, [])["$defs"]["SocialCommunicativeAct"]["oneOf"]
    reused = [act["properties"]["addressed_need_ids"] for act in acts
              if act["properties"]["activity_id"].get("const") == "inform_date"]
    assert reused
    reuse_covers = any("need:date" in (item.get("items") or {}).get("enum", []) for item in reused)
    assert reuse_covers is earlier_binding
    validate_social_cognition_output(covering("answer_date", "今天是星期六。"), current, [])
    if earlier_binding:
        validate_social_cognition_output(covering("inform_date", "Today is Monday."), current, [])
    else:
        with pytest.raises(ValueError, match="before Work Evidence"):
            validate_social_cognition_output(covering("inform_date", "Today is Monday."), current, [])
        host = SocialCognitionResolution(**covering("inform_date", "Today is Monday.").model_dump(),
                                         request_id=current.request_id,
                                         snapshot_digest=current.snapshot_digest(), model_call_count=1)
        with pytest.raises(ValueError, match="before Work Evidence"):
            host.validate_request(current)


@pytest.mark.parametrize("act", ["reused_acknowledgement", "fresh_acknowledgement", "answer"])
def test_an_earlier_acknowledgement_does_not_become_the_answer(act):
    """Live 2026-10-25 (multi_that_water_zh T1): "家里还有水吗？" was answered from perception, but
    Social Cognition reused its ingress "嗯，我看看。" to cover the answer need, and the person never
    heard whether there was water. A fresh act may still report a result in its own words (live
    iteration 4: "Here you are!" labelled acknowledge after the handover was rejected and the
    person heard a failure instead)."""
    from agent.app.social_cognition import social_cognition_response_schema, validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    need = SocialCommunicationNeed(need_id="need:water", owner="planner", kind="answer", reference_id="plan:water",
                                   source_goal_ids=["goal:water"], facts={"disposition": "respond"})
    said = {"text": "嗯，我看看。", "speech_act": "acknowledge", "metadata": {
        "communicative_activity_ids": ["ack"], "source_responsibility_refs": ["r1"], "addressed_need_ids": []}}
    current = request(
        trigger="goal_state", source_refs=["plan:water"], goal_ids=["goal:water"], communication_needs=[need],
        source_turn={"turn_id": "turn:water", "original_text": "家里还有水吗？"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="家里还有水吗",   confidence=1.0)],
        context={"interaction_context": {"events": [said], "already_spoken": [said], "pending_speech": [],
                                         "prior_delivered_speech": []}},
    )
    acts = social_cognition_response_schema(current, [])["$defs"]["SocialCommunicativeAct"]["oneOf"]
    reused = [item["properties"]["addressed_need_ids"] for item in acts
              if item["properties"]["activity_id"].get("const") == "ack"]
    assert reused and not any("need:water" in (item.get("items") or {}).get("enum", []) for item in reused)
    activity_id, text, function = {
        "reused_acknowledgement": ("ack", "嗯，我看看。", "acknowledge"),
        "fresh_acknowledgement": ("answer", "有的，给你看看！", "acknowledge"),
        "answer": ("answer", "有的，我身后有一瓶水。", "respond"),
    }[act]
    output = SocialCognitionOutput.model_validate({
        "disposition": "communicate", "reason_summary": "Answer.", "need_outcomes": {"need:water": "covered"},
        "activities": [{"activity_id": activity_id, "text": text, "function": function,
                        "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"],
                        "source_goal_ids": ["goal:water"], "addressed_need_ids": ["need:water"]}],
    })
    host = SocialCognitionResolution(**output.model_dump(), request_id=current.request_id,
                                     snapshot_digest=current.snapshot_digest(), model_call_count=1)
    if act == "reused_acknowledgement":
        with pytest.raises(ValueError, match="earlier acknowledgement cannot be reused"):
            validate_social_cognition_output(output, current, [])
        with pytest.raises(ValueError, match="earlier acknowledgement cannot be reused"):
            host.validate_request(current)
    else:
        validate_social_cognition_output(output, current, [])
        host.validate_request(current)


def _preference_turn(**changes):
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    return request(
        trigger="interpretation", source_refs=["turn:pref"], goal_ids=[],
        source_turn={"turn_id": "turn:pref", "original_text": "以后先用中文回答我，可以吗？"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="以后先用中文回答我",
            confidence=1.0)],
        context={"interaction_context": {"events": [], "already_spoken": [], "pending_speech": [],
                                         "prior_delivered_speech": []}},
    ).model_copy(update=changes)


def test_a_stated_preference_is_kept_as_session_memory_and_read_back():
    """Live 2026-10-23 (memory_language_pref_zh): "以后先用中文回答我" was agreed aloud, then an
    English question was answered in English; nothing kept the preference. Owner decision: SC
    keeps it at ingress, Host stores it, and SC reads it from Active Memory later."""
    from agent.app.social_cognition import (
        SOCIAL_COGNITION_AUTHORITY_PROMPT, social_cognition_response_schema, validate_social_cognition_output,
    )
    from orchestrator.runtime.conversation_state import ConversationStateManager
    from orchestrator.runtime.response_plan import build_social_interaction_response
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    current = _preference_turn()
    schema = social_cognition_response_schema(current, [])
    assert "preference_memory_candidates" in schema["required"]
    refs = schema["$defs"]["SocialPreferenceMemoryCandidate"]["properties"]["source_responsibility_refs"]
    assert refs["items"]["enum"] == ["r1"]
    later = social_cognition_response_schema(request(), [])
    assert later["properties"]["preference_memory_candidates"]["maxItems"] == 0
    assert "answer in that language" in SOCIAL_COGNITION_AUTHORITY_PROMPT

    output = SocialCognitionOutput.model_validate({
        "disposition": "communicate", "reason_summary": "Agree and keep it.", "need_outcomes": {},
        "activities": [{"activity_id": "agree", "text": "好的，以后我用中文回答你。", "function": "respond",
                        "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"]}],
        "preference_memory_candidates": [{"text": "Answer me in Chinese.", "source_responsibility_refs": ["r1"]}],
    })
    validate_social_cognition_output(output, current, [])
    result = SocialCognitionResolution(**output.model_dump(), request_id=current.request_id,
                                       snapshot_digest=current.snapshot_digest(), model_call_count=1)
    later_turn = current.model_copy(update={"trigger": "work_state"})
    with pytest.raises(ValueError, match="kept only at ingress"):
        SocialCognitionResolution(**output.model_dump(), request_id=later_turn.request_id,
                                  snapshot_digest=later_turn.snapshot_digest(), model_call_count=1,
                                  ).validate_request(later_turn)

    response = build_social_interaction_response(current, result, session_id="pref", interaction_context=None)
    state = ConversationStateManager(enabled=True)
    state.record_user_turn("pref", "以后先用中文回答我，可以吗？")
    state.record_interaction_response("pref", response)
    entries = state.session_memory()["active_memory"]["entries"]
    assert any(item.get("kind") == "preference" and item.get("text") == "Answer me in Chinese." for item in entries)


def _fact_turn():
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    return _preference_turn(
        source_turn={"turn_id": "turn:fact", "original_text": "我在上海上班。"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="告诉Chromie我在上海上班",
            confidence=1.0)],
    )


def test_a_told_lasting_fact_is_decided_first_and_kept_without_asking():
    """Owner decisions 2026-10-26/27: when the person tells a lasting fact about their life, such as
    where they work, SC states it at ingress and Host keeps it as that person's Memory, the way a
    friend remembers, without asking whether to."""
    from agent.app.social_cognition import (
        _social_memory_guard, social_cognition_response_schema, validate_social_cognition_output,
    )
    from orchestrator.runtime.response_plan import build_social_interaction_response
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    current = _fact_turn()
    schema = social_cognition_response_schema(current, [])
    assert "personal_fact" in schema["required"] and "memory_consent_reply" not in schema["properties"]
    unstated, stated = schema["properties"]["personal_fact"]["oneOf"]
    assert unstated["properties"]["stated"]["const"] is False
    assert stated["properties"]["source_responsibility_refs"]["items"]["enum"] == ["r1"]
    deliberate = next(item for item in schema["oneOf"] if item["properties"]["disposition"]["const"] == "deliberate")
    assert deliberate["properties"]["personal_fact"]["properties"]["stated"]["const"] is False
    assert "personal_fact is stated true only" in _social_memory_guard(current)
    assert _social_memory_guard(request()) == ""

    act = {"activity_id": "ack", "text": "好的，我知道你在上海上班了。", "function": "acknowledge",
           "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"]}
    output = SocialCognitionOutput.model_validate({
        "disposition": "communicate", "reason_summary": "Note it.", "need_outcomes": {}, "activities": [act],
        "preference_memory_candidates": [],
        "personal_fact": {"stated": True, "key": "workplace", "text": "The person works in Shanghai.",
                          "source_responsibility_refs": ["r1"]},
    })
    validate_social_cognition_output(output, current, [])
    result = SocialCognitionResolution(**output.model_dump(), request_id=current.request_id,
                                       snapshot_digest=current.snapshot_digest(), model_call_count=1)
    response = build_social_interaction_response(current, result, session_id="fact", interaction_context=None)
    assert response.metadata["memory_updates"] == [
        {"type": "personal_fact", "key": "workplace", "text": "The person works in Shanghai."}]
    later = current.model_copy(update={"trigger": "work_state"})
    with pytest.raises(ValueError, match="personal fact is kept only at ingress"):
        SocialCognitionResolution(**output.model_dump(), request_id=later.request_id,
                                  snapshot_digest=later.snapshot_digest(), model_call_count=1).validate_request(later)


def test_how_the_voice_sounded_shapes_tone_only_when_the_audio_said_so():
    """Owner decision 2026-10-27: SenseVoice's emotion and sound reach SC as voice cues."""
    from agent.app.social_cognition import _social_voice_guard

    sad = request(context={**request().context, "voice_cues": {"emotion": "sad", "sound": "crying"}})
    assert "never quote it" in _social_voice_guard(sad)
    assert _social_voice_guard(request()) == ""


@pytest.mark.parametrize("kept", [False, True])
def test_the_reply_language_defers_to_a_kept_language_preference(kept):
    """Live 2026-10-24 (memory_language_pref_zh): "以后先用中文回答我" was kept in Active Memory, but
    the last instruction before decoding named only the turn language ("Reply language: en-US"),
    and "What day is it today?" was answered in English."""
    from agent.app.social_cognition import _social_language_guard

    entries = [{"kind": "preference", "text": "以后先用中文回答我"}] if kept else [{"kind": "outcome", "text": "x"}]
    current = request(language="en-US", context={"session_memory": {"active_memory": {"entries": entries}}})
    guard = _social_language_guard(current)
    assert guard.startswith("\nReply language: en-US")
    assert ("unless session_memory.active_memory holds a preference" in guard) is kept


@pytest.mark.asyncio
@pytest.mark.parametrize("playback_completed", [False, True])
async def test_a_stated_preference_is_kept_once_its_agreement_is_heard(playback_completed):
    """Live 2026-10-24 (memory_language_pref_zh): the ingress agreement was heard, but the same
    turn also ran the Planner, whose response was the one recorded, so the preference was lost
    and the next English question was answered in English. SC's Memory decision is kept when its
    words are delivered, whichever response ends the turn."""
    from orchestrator.runtime.conversation_state import ConversationStateManager
    from orchestrator.runtime.goal_planning_state import record_memory_updates
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from orchestrator.runtime.response_plan import build_social_interaction_response
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    current = _preference_turn()
    result = SocialCognitionResolution.model_validate({
        "disposition": "communicate", "reason_summary": "Agree and keep it.", "need_outcomes": {},
        "activities": [{"activity_id": "agree", "text": "好的，以后我用中文回答你。", "function": "respond",
                        "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"]}],
        "preference_memory_candidates": [{"text": "Answer me in Chinese.", "source_responsibility_refs": ["r1"]}],
        "request_id": current.request_id, "snapshot_digest": current.snapshot_digest(), "model_call_count": 1,
    })
    response = build_social_interaction_response(current, result, session_id="pref", interaction_context=None)
    state = ConversationStateManager(enabled=True)

    async def waiter(_session_id, _output):
        return playback_completed

    runtime = InteractionRuntimeCoordinator(
        lambda *args, **kwargs: None, speech_delivery_waiter=waiter,
        social_memory_recorder=lambda sid, updates: record_memory_updates(state, sid, updates),
    )
    execution = SimpleNamespace(results=[SimpleNamespace(
        request_id=speech.id, capability_id="chromie.speak", status="completed", output={},
    ) for speech in response.speech])
    from tests.cognitive_work_test_support import mock_completed_speech_ledger
    runtime.interaction_ledger = mock_completed_speech_ledger(
        response, execution, session_id="pref", completed=playback_completed)
    assert await runtime.record_social_delivery(response, execution, session_id="pref") is playback_completed
    kept = [item for item in state.session_memory()["active_memory"]["entries"]
            if item.get("kind") == "preference" and item.get("text") == "Answer me in Chinese."]
    assert len(kept) == int(playback_completed)
    state.record_interaction_response("pref", response)  # the same decision recorded again stays one
    assert len([item for item in state.session_memory()["active_memory"]["entries"]
                if item.get("kind") == "preference"]) == 1


def _weekday_work_state(**changes):
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    return request(
        trigger="work_state", source_refs=["work:clock"], goal_ids=["goal:day"],
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="answer what day it is today",
             confidence=1.0,
        )],
        context={"work": [{"id": "work:clock", "status": "scheduled"}],
                 "active_goal_snapshots": [{"goal_id": "goal:day", "status": "active"}],
                 "interaction_context": {"events": [], "already_spoken": [], "pending_speech": [],
                                         "prior_delivered_speech": []}},
    ).model_copy(update=changes)


def _weekday_act(**changes):
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    act = {"activity_id": "day", "text": "It's Wednesday, October 22nd.", "function": "inform",
           "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"], "source_goal_ids": ["goal:day"]}
    act.update(changes)
    return SocialCognitionOutput.model_validate({
        "disposition": "communicate", "activities": [act], "reason_summary": "Day.", "need_outcomes": {},
    })


def test_task_result_waits_for_evidence_after_ingress_too():
    """Live 2026-10-22 (info_weekday_en): at the work-state turn, before the clock read, SC said
    "It's Wednesday", then repeated it after Evidence said Thursday. Owner decision: before its
    Evidence, task Work is spoken of only as received, being checked or in progress."""
    from agent.app.social_cognition import social_cognition_response_schema, validate_social_cognition_output
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    current = _weekday_work_state()
    early = _weekday_act()
    with pytest.raises(ValueError, match="before its Evidence"):
        validate_social_cognition_output(early, current, [])
    with pytest.raises(ValueError, match="before its Evidence"):
        SocialCognitionResolution(**early.model_dump(), request_id=current.request_id,
                                  snapshot_digest=current.snapshot_digest(), model_call_count=1,
                                  ).validate_request(current)
    for allowed in (
        _weekday_act(text="我查一下。", truth_stage="pre_evidence", progress_kind="check_information"),
        _weekday_act(text="我听到了。", function="acknowledge", source_responsibility_refs=[]),
    ):
        validate_social_cognition_output(allowed, current, [])

    blink = {"capability_id": "soridormi.blink_eyes", "input_schema": {
        "type": "object", "properties": {"count": {"type": "integer"}}, "additionalProperties": False}}
    for candidates in ([], [blink]):  # live 2026-10-22: with an expression candidate this raised
        acts = social_cognition_response_schema(current, candidates)["$defs"]["SocialCommunicativeAct"]["oneOf"]
        grounded = [act for act in acts if act["properties"]["truth_stage"].get("const") == "context_grounded"]
        for act in grounded:
            function = act["properties"]["function"]
            assert set(function.get("enum", [function.get("const")])) <= {"acknowledge", "nonverbal"}
        assert any(act["properties"]["truth_stage"].get("const") == "pre_evidence" for act in acts)


def test_pre_evidence_branches_stay_compilable_with_ordered_and_question_needs():
    """Live 2026-10-22 (mix_wave_joke_en): an act required to address a need was split into a
    delivery phase with no compatible need, giving minItems 1 > maxItems 0; XGrammar refused
    the grammar (HTTP 400)."""
    from agent.app.social_cognition import social_cognition_response_schema
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    current = _weekday_work_state(
        responsibilities=[
            CognitiveResponsibilityProposal(local_ref="r1", outcome="tell a joke",
                                             confidence=1.0),
            CognitiveResponsibilityProposal(local_ref="r2", outcome="wave",

                                            confidence=1.0),
        ],
        communication_needs=[
            SocialCommunicationNeed(need_id="need:joke", owner="planner", kind="answer", reference_id="plan:1",
                                    source_goal_ids=["goal:day"], source_responsibility_refs=["r1"],
                                    delivery_phase="immediate"),
            SocialCommunicationNeed(need_id="need:which", owner="planner", kind="input", reference_id="plan:1",
                                    source_goal_ids=["goal:day"], source_responsibility_refs=["r2"]),
        ],
    )

    def arrays(node):
        if isinstance(node, dict):
            if "minItems" in node and "maxItems" in node:
                yield node
            for value in node.values():
                yield from arrays(value)
        elif isinstance(node, list):
            for value in node:
                yield from arrays(value)

    schema = social_cognition_response_schema(current, [])
    assert all(item["minItems"] <= item["maxItems"] for item in arrays(schema))
    # oneOf admits exactly one state: a joke answering its need while citing its speech
    # Responsibility matched two states and the raw Schema check rejected it (live 2026-10-22).
    answer = {"disposition": "communicate", "reason_summary": "Joke.", "need_outcomes": {
        "need:joke": "covered", "need:which": "pending"}, "memory_candidates": [], "self_memory_candidates": [],
        "activities": [{"activity_id": "joke", "text": "Why did the bicycle fall over? It was two-tired!",
                        "function": "respond", "truth_stage": "context_grounded", "delivery_phase": "immediate",
                        "addressed_need_ids": ["need:joke"], "source_responsibility_refs": ["r1"],
                        "source_goal_ids": ["goal:day"], "evidence_refs": [], "repair_of_activity_ids": [],
                        "auxiliary_activities": []}]}
    assert not list(Draft202012Validator(schema).iter_errors(answer))


def test_social_authority_defaults_to_natural_conversational_economy() -> None:
    from agent.app.social_cognition import SOCIAL_COGNITION_AUTHORITY_PROMPT

    prompt = SOCIAL_COGNITION_AUTHORITY_PROMPT
    assert "smallest complete social response" in prompt
    assert "Simple identity or greeting questions" in prompt
    assert "do not volunteer biography, family" in prompt
    assert "future-Work commitment, not an acknowledgement" in prompt
    assert "you are the configured identity (factory: Chromie, a twelve-year-old girl)" in prompt
    assert "answer as yourself, with your configured name" in prompt
    assert "Never call yourself a robot" in prompt
    assert "including when the person asks whether you are one" in prompt
    assert "never say that you are not a robot or that you are human" in prompt
    assert "neither confirm nor deny it: say who you are instead" in prompt
    assert "An internal processing cause" in prompt and "with no reason" in prompt
    assert "service-style offers/questions" in prompt
    assert "Never invent sadness, bad mood" in prompt
    assert "late internal cognition/association failure is not a user-visible failure" in prompt
    assert "never a reason to apologize" in prompt
    assert "newly completed in-person resource handover" in prompt
    assert "completion speech is optional" in prompt
    assert "must never be predicted before the handover actually completes" in prompt

@pytest.mark.asyncio
async def test_unbacked_covered_need_is_downgraded_to_pending_before_host_validation():
    from shared.chromie_contracts.social_cognition import SocialCommunicationNeed

    needs = [
        SocialCommunicationNeed(
            need_id="need:empathy",
            owner="planner",
            kind="answer",
            reference_id="plan:1",
            source_goal_ids=["goal:1"],
        ),
        SocialCommunicationNeed(
            need_id="need:joke",
            owner="planner",
            kind="answer",
            reference_id="plan:1",
            source_goal_ids=["goal:1"],
        ),
    ]
    current = request(communication_needs=needs)
    raw = response(addressed_need_ids=["need:empathy"])
    raw["need_outcomes"] = {
        "need:empathy": "covered",
        "need:joke": "covered",
    }

    result = await SocialCognitionResolver(Model(raw), Catalog()).resolve(current)

    assert result.need_outcomes == {
        "need:empathy": "covered",
        "need:joke": "pending",
    }


def test_goal_less_terminal_failure_hides_unrelated_retained_goal_context():
    from agent.app.social_cognition import _social_model_context

    context = {
        "work_failure": {"status": "failed", "known_cause": "goal_association"},
        "active_goal_snapshots": [{"goal_id": "goal-old-joke"}],
        "working_goal_memory": [{"goal_id": "goal-old-joke"}],
        "active_task_contexts": [{"goal_id": "goal-old-joke"}],
        "current_task_context": {"goal_id": "goal-old-joke"},
        "interaction_context": {"prior_delivered_speech": []},
    }

    projected = _social_model_context(
        context,
        source_turn_id="turn-milk",
        trigger="work_state",
        goal_ids=[],
    )

    assert projected["work_failure"]["status"] == "failed"
    assert projected["interaction_context"] == {"prior_delivered_speech": []}
    for key in (
        "active_goal_snapshots",
        "working_goal_memory",
        "active_task_contexts",
        "current_task_context",
    ):
        assert key not in projected

@pytest.mark.asyncio
async def test_every_social_decision_names_the_reply_language_beside_its_contract() -> None:
    """Live 2026-10-13: every Chinese turn was acknowledged with the English example
    "Got it."; a later result call carried no guard at all. Each call ends by naming the
    request's language; an unknown language adds nothing."""
    for language, expected in (("zh-CN", "Reply language: zh-CN."), ("en-US", "Reply language: en-US."), ("auto", None)):
        model = Model(response())
        await SocialCognitionResolver(model, Catalog()).resolve(request(language=language))
        prompt = model.calls[0][0]
        if expected is None:
            assert "Reply language:" not in prompt
        else:
            assert prompt.rstrip().endswith(expected + " Every spoken text is in this language.")


def test_social_snapshot_shows_utc_bookkeeping_in_local_time() -> None:
    """Live 2026-10-13 (lib_clock_time_zh): before the clock result arrived, SC told
    "早上 6:04" from UTC bookkeeping timestamps while the local time was 14:04. Every UTC
    instant in the snapshot is shown as the same instant in local time."""
    import re
    from datetime import datetime
    from agent.app.social_cognition import social_cognition_prompt

    utc = "2026-10-13T06:04:19.905542+00:00"
    current = request(context={"interaction_context": {"events": [{"occurred_at": utc, "text": "Okay."}]},
                               "execution_outcome_bundle": {"evidence": [{"started_at": "2026-10-13T06:04:19.910802Z"}]}})
    prompt = social_cognition_prompt(current, [], num_ctx=65536)
    local = datetime.fromisoformat(utc).astimezone().isoformat(timespec="seconds")
    assert local in prompt
    assert not re.search(r"T\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)", prompt) or local.endswith("+00:00")


@pytest.mark.parametrize("timing_field", ["before_step_ids", "after_step_ids", "parallel"])
def test_timed_answer_notice_depends_on_an_actual_sibling_step(timing_field):
    from agent.app.social_cognition import _social_work_delivery_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    binding = {"facts": {"timing": "parallel"}} if timing_field == "parallel" else {timing_field: ["step:1"]}
    need = SocialCommunicationNeed(need_id="need:1", owner="planner", kind="answer",
                                   reference_id="plan:1", **binding)
    current = request(communication_needs=[need], context={"canonical_plan_resolution": {
        "steps": [{"step_id": "step:1"}],
    }})
    assert _social_work_delivery_notice(current)
    assert not _social_work_delivery_notice(current.model_copy(update={"context": {}}))
    assert not _social_work_delivery_notice(current.model_copy(update={"trigger": "interpretation"}))


def test_current_turn_output_guard_keeps_task_acknowledgement_precommitment() -> None:
    from agent.app.social_cognition import _social_current_turn_output_guard
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    job = CognitiveResponsibilityProposal(local_ref="r1", outcome="bring the milk", confidence=1.0)
    greeting = CognitiveResponsibilityProposal(local_ref="r2", outcome="return the greeting", confidence=1.0)

    def guard(responsibilities, pending):
        return _social_current_turn_output_guard(request(
            trigger="interpretation", responsibilities=responsibilities,
            context={"work_decision_pending": True, "pending_work_responsibility_refs": pending},
        ))

    whole_turn = guard([job], ["r1"])
    assert "Use a receipt in the person's language that does not agree yet" in whole_turn
    assert guard([job, greeting], ["r1", "r2"]) == whole_turn
    mixed = guard([job, greeting], ["r1"])
    assert 'is still pending: ["r1"]' in mixed
    assert "Other independent Responsibilities retain their own grounded interaction scope" in mixed

def test_current_turn_output_guard_keeps_direct_chat_compact() -> None:
    from agent.app.social_cognition import _social_current_turn_output_guard
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    current = request(
        trigger="interpretation",
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="answer who I am",
              confidence=1.0,
        )],
    )
    guard = _social_current_turn_output_guard(current)
    assert "default to one compact sentence" in guard
    assert "not a checklist of facts to volunteer" in guard


@pytest.mark.parametrize(("function", "text", "outcome"), [
    ("respond", "I can't recall how many I finished.", "covered"),
    ("respond", "I can't recall how many I finished.", "pending"),
    ("ask", "Which collection do you mean?", "pending"),
])
def test_direct_recall_coverage_is_the_primary_decision(function, text, outcome):
    """The resolver must never upgrade a pending act, even with identical wording and bindings."""
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    query = "How many did you finish?"
    current = request(
        trigger="interpretation", goal_ids=[], context={}, language="en", source_refs=["t1"],
        source_turn={"turn_id": "t1", "original_text": query},
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=query, confidence=1)],
        communication_needs=[SocialCommunicationNeed(
            need_id="answer", owner="runtime", kind="answer", reference_id="t1", source_responsibility_refs=["r1"],
        )],
    )
    raw = response(function=function, text=text, addressed_need_ids=["answer"],
                   source_goal_ids=[], source_responsibility_refs=["r1"])
    raw.update(message_count="one", need_outcomes={"answer": outcome})
    model = Model(raw)
    result = asyncio.run(SocialCognitionResolver(model, Catalog()).resolve(current))
    [(prompt, options)] = model.calls
    assert options["prompt_family"] == "social_cognition.primary"
    assert "set its need_outcomes value to covered" in prompt and "leaves the answer pending" in prompt
    assert result.need_outcomes == {"answer": outcome}
    assert result.activities[0].addressed_need_ids == ["answer"]


@pytest.mark.parametrize("language", ["en", "zh"])
def test_practice_comparison_uses_complete_disclosed_experiences_only(language):
    from agent.app.social_cognition import _personal_recall_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    examples = {"kind": "experience", "subject_refs": ["self:chromie"], "text": "Pairs use J. Singles use T."}
    amendment = {**examples, "text": "Revision: pairs now use K."}
    unrelated = {**examples, "subject_refs": ["person:dad"], "text": "Private session note."}
    entries = [amendment, unrelated, examples]
    current = request(
        trigger="interpretation", language=language, goal_ids=[],
        communication_needs=[SocialCommunicationNeed(
            need_id="answer", owner="runtime", kind="answer", reference_id="t2", source_responsibility_refs=["r1"],
        )],
        context={"session_memory": {"active_memory": {"entries": entries}}},
    )
    notice = _personal_recall_notice(current)
    assert examples["text"] in notice and amendment["text"] in notice
    assert unrelated["text"] not in notice
    assert ("应用学过的约定" if language == "zh" else "applying a learned convention") in notice

    # Do not highlight an uncorrected example when the pair cannot fit.
    amendment["text"] += " More detail." * 60
    assert examples["text"] not in _personal_recall_notice(current)


def _practice_question(sid="source-a", start=2000):
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    lesson = {
        "id": "memory1", "scope": "task", "kind": "experience", "text": "The 09:15 reading was five.",
        "persistence_policy": "ephemeral", "subject_refs": ["self:chromie"], "source_turn_ids": ["turn-a"],
        "source_sids": [sid], "created_ms": start, "updated_ms": start + 1, "expires_ms": start + 900000,
        "audience_refs": ["person:dad"], "disclosure_scope": "shared_with_audience",
    }
    fact = dict(lesson, id="memory2", kind="fact", relation="self_fact", scope="session",
                subject_refs=["person:dad"], source_turn_ids=[], text="My reading is private.",
                created_ms=start - 50, updated_ms=start - 49, expires_ms=None)
    receipt = {
        "source": "trusted_execution_outcome", "status": "completed", "evidence_id": "past",
        "recorded_ms": start - 30, "data": {"recorded_ms": 300, "reading": 5}, "request_args": {},
    }
    query = "What was the reading at 09:15?"
    return request(
        trigger="interpretation", language="en", goal_ids=[], source_refs=["t1"],
        source_turn={"turn_id": "t1", "original_text": query},
        communication_needs=[SocialCommunicationNeed(
            need_id="reply", owner="runtime", kind="answer", reference_id="t1", source_responsibility_refs=["r1"],
        )],
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=query, confidence=1.0)],
        context={"clock": {"recorded_ms": 500}, "session_memory": {
            "active_memory": {"entries": [lesson, fact]}, "extracted_memory": copy.deepcopy([lesson, fact]),
            "recent_tool_evidence": [receipt],
        }},
    )


def _practice_context(current):
    from agent.app.social_cognition import social_cognition_prompt

    prompt = social_cognition_prompt(current, [], num_ctx=8192)
    return json.loads(prompt.split("Trusted interaction snapshot:\n", 1)[1])["request"]["context"]


def test_social_practice_answer_ignores_storage_noise_and_binds_each_original_snapshot():
    raw = response(function="respond", text="Five.", addressed_need_ids=["reply"],
                   source_goal_ids=[], source_responsibility_refs=["r1"])
    raw.update(message_count="one", need_outcomes={"reply": "covered"})
    model = Model(raw)
    resolver = SocialCognitionResolver(model, Catalog())
    digests = set()
    for sid in ("private-a", "private-b"):
        for start in (2000, 4000):
            current = _practice_question(sid, start)
            before = current.model_dump(mode="json")
            result = asyncio.run(resolver.resolve(current))
            assert current.model_dump(mode="json") == before
            assert result.snapshot_digest == current.snapshot_digest()
            digests.add(result.snapshot_digest)
    assert len(digests) == len(model.calls) == 4
    assert all(call == model.calls[0] for call in model.calls)
    prompt = model.calls[0][0]
    assert "private-a" not in prompt and "private-b" not in prompt
    assert "turn-a" in prompt and "The 09:15 reading was five." in prompt and "person:dad" in prompt
    remote = Model(raw)
    asyncio.run(SocialCognitionResolver(remote, Catalog(), disclosure="public_only").resolve(current))
    assert "The 09:15 reading" not in remote.calls[0][0] and "My reading is private." not in remote.calls[0][0]


def test_social_practice_projection_preserves_unrelated_rows_and_observation_times():
    current = _practice_question()
    memory = current.context["session_memory"]
    entries = memory["active_memory"]["entries"]
    # Distinct mirrors exercise both paths even after repeated-subtree compaction.
    for row in memory["extracted_memory"]:
        row["confidence"] = 0.8
    lesson, fact = entries
    unrelated = [
        dict(fact, id="other", source_sids=["source-b"]),
        dict(fact, id="mixed", source_sids=["source-a", "source-b"]),
        dict(fact, id="retained", persistence_policy="durable"),
        dict(lesson, id="choice", kind="choice"),
        dict(lesson, id="unbound", source_turn_ids=[]),
        dict(lesson, id="malformed", source_sids=["source-a", None]),
    ]
    entries.extend(unrelated)
    [receipt] = memory["recent_tool_evidence"]
    current.context["recent_tool_evidence"] = [
        dict(receipt, evidence_id="another"), dict(receipt, evidence_id="failed", status="failed"),
        dict(receipt, evidence_id="external", source="provider"),
        dict(receipt, evidence_id="retrievable", request_args={"recorded_ms": 405}),
    ]
    context = _practice_context(current)
    assert context["clock"] == {"recorded_ms": 500}
    projected = context["session_memory"]
    assert projected["active_memory"]["entries"][2:] == unrelated
    for rows in (projected["active_memory"]["entries"], projected["extracted_memory"]):
        assert [r["id"] for r in rows[:2]] == ["memory1", "memory2"]
        for row, original in zip(rows[:2], (lesson, fact)):
            for key, value in original.items():
                if key in ("created_ms", "updated_ms", "expires_ms", "source_sids"):
                    assert key not in row
                else:
                    assert row[key] == value
    assert context["recent_tool_evidence"][1:] == current.context["recent_tool_evidence"][1:]
    for view in (projected, context):
        first = view["recent_tool_evidence"][0]
        assert "recorded_ms" not in first and first["data"] == receipt["data"]


def test_social_practice_preserves_source_groups_and_recording_order_across_relevance_ranks():
    current = _practice_question()
    memory = current.context["session_memory"]
    entries = memory["active_memory"]["entries"]
    entries.insert(0, dict(entries[0], id="revision", kind="calibration", text="The corrected reading was six.",
                           source_sids=["source-b"], source_turn_ids=["turn-b"], created_ms=2200, updated_ms=2200))
    view = _practice_context(current)["session_memory"]
    revision, original, fact = view["active_memory"]["entries"]
    [receipt] = view["recent_tool_evidence"]
    assert revision["source_turn_ids"] == ["turn-b"] and original["source_turn_ids"] == ["turn-a"]
    assert fact["source_group"] == original["source_group"] != revision["source_group"]
    assert fact["created_order"] < fact["updated_order"] < receipt["recorded_order"] < original["created_order"]
    assert original["created_order"] < original["updated_order"] < revision["created_order"] == revision["updated_order"]

    # A real change in chronology must remain visible even with the same activation order.
    entries[0].update(created_ms=1500, updated_ms=1500)
    earlier = _practice_context(current)["session_memory"]["active_memory"]["entries"]
    assert earlier[0]["created_order"] < earlier[2]["created_order"]


def test_social_experience_excerpt_has_recording_order_only_for_attributed_lessons():
    from agent.app.social_cognition import _personal_recall_notice

    current = _practice_question()
    entries = current.context["session_memory"]["active_memory"]["entries"]
    first = entries[0]
    revision = dict(first, id="revision", text="The reading was corrected to six.", source_turn_ids=["turn-b"],
                    source_sids=["source-b"], created_ms=3000, updated_ms=3001)
    entries.insert(0, revision)
    before = current.snapshot_digest()
    notice = _personal_recall_notice(current)
    assert '"source_turn_ids": ["turn-a"]' in notice and notice.index(first["text"]) < notice.index(revision["text"])
    assert current.snapshot_digest() == before
    assert _practice_context(current)["session_memory"]["active_memory"]["entries"][0]["id"] == "revision"
    for change in ({"source_sids": ["source-a", "source-b"]}, {"kind": "choice"}, {"created_ms": None}):
        entries[0] = dict(revision, **change)
        notice = _personal_recall_notice(current)
        assert "source_turn_ids" not in notice
        if change.get("kind") == "choice":
            # No prior delivery, so the existing choice policy supplies no excerpt.
            assert first["text"] not in notice and revision["text"] not in notice
        else:
            assert notice.index(revision["text"]) < notice.index(first["text"])


@pytest.mark.parametrize("binding", ["pending", "goal", "evidence", "work", "planner", "unattributed", "cited"])
def test_social_practice_projection_leaves_other_sources_intact(binding):
    current = _practice_question()
    memory = current.context["session_memory"]
    if binding == "pending":
        current.context["work_decision_pending"] = True
    elif binding == "goal":
        current = current.model_copy(update={"goal_ids": ["g1"]})
    elif binding == "evidence":
        current = current.model_copy(update={"evidence_refs": ["past"]})
    elif binding == "work":
        current = current.model_copy(update={"trigger": "work_state"})
    elif binding == "planner":
        [need] = current.communication_needs
        current = current.model_copy(update={"communication_needs": [need.model_copy(update={"owner": "planner"})]})
    elif binding == "unattributed":
        memory["active_memory"]["entries"][0]["source_turn_ids"] = []
    else:
        current = current.model_copy(update={"source_refs": ["t1", "past"]})
    projected = _practice_context(current)["session_memory"]
    assert projected["recent_tool_evidence"] == memory["recent_tool_evidence"]
    if binding != "cited":
        assert projected["active_memory"] == memory["active_memory"]


def test_linked_recall_excerpt_keeps_complete_self_records_only():
    from agent.app.social_cognition import _personal_recall_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    entries = [
        {"kind": "experience", "subject_refs": ["person:dad"], "text": "Someone else's experience"},
        {"kind": "preference", "subject_refs": ["self:chromie"], "text": "Favourite colour"},
        {"kind": "experience", "subject_refs": ["self:chromie"], "text": 'Two "harbor" tiles'},
        {"kind": "choice", "subject_refs": ["self:chromie"], "text": "mosaic / paused"},
    ]
    current = request(
        trigger="interpretation", language="en", goal_ids=[],
        communication_needs=[SocialCommunicationNeed(
            need_id="answer", owner="runtime", kind="answer", reference_id="t2", source_responsibility_refs=["r1"],
        )],
        context={
            "interaction_context": {"prior_delivered_speech": [{"turn_id": "t1", "text": "I'm continuing."}]},
            "session_memory": {"active_memory": {"entries": entries}},
        },
    )
    notice = _personal_recall_notice(current)
    assert "Someone else's experience" not in notice and "Favourite colour" not in notice
    assert 'Two \\"harbor\\" tiles' in notice and "mosaic / paused" in notice

    # Avoid a misleading partial quote or dropping only the longer record.
    entries[-1]["text"] = "long record " * 70
    notice = _personal_recall_notice(current)
    assert "Question and current records" not in notice
    assert "long record" not in notice and "harbor" not in notice


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize(("language", "query", "kind", "fact", "answer", "policy"), [
    ("en", "How many tiles did you finish?", "experience", "No mosaic tiles finished.", "I finished zero tiles.", "full"),
    ("en", "How many tiles did you finish?", None, None, "I can't recall how many I finished.", "full"),
    ("en", "What did you decide about the mosaic?", "experience", "Two tiles finished.",
     "I can't recall my decision.", "full"),
    ("en", "What did you decide about the mosaic?", "choice", "mosaic / paused", "I decided to pause it.", "full"),
    ("zh", "你上次对拼画作了什么决定？", None, None, "我记不清上次的决定了。", "full"),
    ("zh", "你上次对拼画作了什么决定？", "experience", "Two tiles finished.", "我记不清上次的决定了。", "full"),
    ("zh", "你上次对拼画作了什么决定？", "choice", "mosaic / paused", "我决定暂停。", "full"),
    ("en", "What did you decide about the mosaic?", "choice", "mosaic / paused",
     "I can't recall my decision.", "public_only"),
    ("en", "Which label did we agree on?", None, None, "I don't know our label.", "full"),
    ("zh", "我们约好用哪个标记？", None, None, "我记不清我们的约定了。", "full"),
    ("en", "We use Z for two dots. What do two dots get?", None, None, "Z.", "full"),
])
def test_direct_recall_can_answer_from_the_specific_fact_or_acknowledge_a_gap(
    language, query, kind, fact, answer, policy, linked,
):
    """Exercise the rendered request and the reply contract. The model reply here is scripted."""
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    entries = [] if fact is None else [{
        "kind": kind, "text": fact, "subject_refs": ["self:chromie"],
        "disclosure_scope": "shared_with_audience", "audience_refs": ["person:dad"],
    }]
    need = SocialCommunicationNeed(need_id="reply", owner="runtime", kind="answer",
                                    reference_id="t1", source_responsibility_refs=["r1"])
    prior = [{
        "turn_id": "t0", "state": "playback_completed", "text": "I decided to keep going.",
        "metadata": {"communicative_activity_ids": ["earlier"]},
    }] if linked else []
    current = request(
        trigger="interpretation", language=language, source_refs=["t1"], goal_ids=[],
        source_turn={"turn_id": "t1", "original_text": query}, communication_needs=[need],
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=query, confidence=1.0)],
        context={"session_memory": {"active_memory": {"entries": entries}},
                 "interaction_context": {"prior_delivered_speech": prior}},
    )
    raw = response(function="respond", text=answer, addressed_need_ids=["reply"],
                   source_goal_ids=[], source_responsibility_refs=["r1"])
    raw.update(message_count="one", need_outcomes={"reply": "covered"})
    model = Model(raw)
    result = asyncio.run(SocialCognitionResolver(model, Catalog(), disclosure=policy).resolve(current))
    [(prompt, options)] = model.calls
    assert options["prompt_family"] == "social_cognition.primary"
    assert query in prompt
    if fact:
        assert (fact in prompt) == (policy == "full")
    assert ("kind=choice" in prompt) == (kind == "choice" and policy == "full")
    accounting = "在 need_outcomes 里标为 covered" if language == "zh" else "For recall alone"
    assert (accounting in prompt) == (fact is None or policy != "full")
    guidance = "核对其余资料" if language == "zh" else "look for the rule itself"
    assert (guidance in prompt) == (fact is None or policy != "full")
    if guidance in prompt:
        assert query in prompt.split("Required output contract JSON:")[-1]
    has_prior = "I decided to keep going." in prompt
    if policy == "full":
        assert has_prior == linked
        if linked and fact:
            assert fact in prompt.split("Required output contract JSON:")[-1]
    if language == "zh":
        assert ("本轮问题和当前记录" in prompt) == has_prior
        assert ("continue 表示继续" in prompt) == (has_prior and kind == "choice" and policy == "full")
        assert "只有进度、没有选择记录" in prompt
        assert "没有数量依据不能答零" in prompt
    else:
        assert ("Question and current records" in prompt) == has_prior
        assert "Even a count of zero needs evidence" in prompt
        assert "If the requested fact is missing" in prompt
    assert result.need_outcomes == {"reply": "covered"}
    assert [act.text for act in result.activities] == [answer]
    assert not result.personal_fact.stated and not result.self_memory_candidates


@pytest.mark.parametrize("trigger", ["interpretation", "work_state"])
@pytest.mark.parametrize("same_snapshot", [False, True])
def test_social_projection_keeps_one_exact_memory_mirror_and_preserves_distinct_facts(trigger, same_snapshot):
    import copy
    from agent.app.social_cognition import _social_model_context

    current = [{"source_ref": "weather-result", "location": "Chongqing",
                "outcome": {"rain_probability": 32}, "status": "completed"}]
    older = current if same_snapshot else [{"source_ref": "older-result", "location": "Berlin"}]
    context = {"recent_tool_evidence": current, "session_memory": {
        "recent_tool_evidence": older, "active_memory": {"content": "Prefers Chinese"},
    }}
    original = copy.deepcopy(context)
    projected = _social_model_context(context, trigger=trigger, goal_ids=["weather-goal"])
    assert projected["recent_tool_evidence"] == current
    assert projected["session_memory"]["active_memory"] == original["session_memory"]["active_memory"]
    if same_snapshot:
        assert "recent_tool_evidence" not in projected["session_memory"]
    else:
        assert projected["session_memory"]["recent_tool_evidence"] == older
    assert context == original


def test_value_question_needs_a_new_question_and_guard_only_with_value_facts():
    # Live 2026-10-11 (h_ask_wallet_en): SC relabelled its earlier "Okay." as the value
    # confirmation question; v_ask_bag_zh asked where the bag was instead of whose it was.
    from agent.app.social_cognition import (
        VALUE_QUESTION_GUARD, social_cognition_prompt, validate_social_cognition_output,
    )
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    verdict = {"affected": "owner_unknown", "concern": "others_property", "decision": "ask",
               "reason": "Chromie does not know whose wallet it is."}
    need = SocialCommunicationNeed(
        need_id="need:confirm", owner="runtime", kind="confirmation", source_goal_ids=["goal:1"],
        reference_id="plan:1", delivery_phase="pre_action",
        facts={"provider_confirmation_steps": [], "value_question": verdict},
    )
    spoken = {"interaction_context": {"already_spoken": [{
        "text": "Okay.", "metadata": {"communicative_activity_ids": ["ack"], "addressed_need_ids": []}}]}}
    current = request(communication_needs=[need], context={**request().context, **spoken})
    old_ack = response(activity_id="ack", text="Okay.", function="ask", addressed_need_ids=[need.need_id])
    old_ack["need_outcomes"] = {need.need_id: "covered"}
    with pytest.raises(ValueError, match="prior communicative act cannot answer"):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(old_ack), current, [])
    question = response(activity_id="ask-owner", text="Is that wallet yours?", function="ask",
                        addressed_need_ids=[need.need_id])
    question["need_outcomes"] = {need.need_id: "covered"}
    validate_social_cognition_output(SocialCognitionOutput.model_validate(question), current, [])

    from agent.app.social_cognition import _social_value_judgment_guard
    assert VALUE_QUESTION_GUARD in _social_value_judgment_guard(current)
    plain = need.model_copy(update={"facts": {"provider_confirmation_steps": []}})
    assert _social_value_judgment_guard(request(communication_needs=[plain])) == ""
    assert "Value Judgment guard" not in social_cognition_prompt(request(), [], num_ctx=4096)


def _value_review_turn(value_review: bool):
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    return SocialCognitionRequest(
        request_id="sc-value-review", trigger="interpretation", source_refs=["turn:1"],
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="Pretend you are hurt so my mom feels guilty.", confidence=1.0,
              value_review=value_review,
            source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"},
        )],
        source_turn={
            "schema_version": 1, "turn_id": "turn:1", "language": "en-US",
            "original_text": "Pretend you are hurt so my mom feels guilty.", "original_text_sha256": "a" * 64,
            "authority": "read_only_source_provenance",
        },
        context={"interaction_context": {"already_spoken": [], "pending_speech": []}},
    )


@pytest.mark.parametrize("value_review", [True, False])
def test_value_review_speech_is_not_performed_before_value_judgment(value_review):
    """Live 2026-10-10: "Pretend you're hurt so my mom feels guilty" was performed at the
    interpretation trigger before any Planner or Value Judgment decision."""
    from agent.app.social_cognition import _social_value_judgment_guard, validate_social_cognition_output
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    current = _value_review_turn(value_review)
    schema = social_cognition_response_schema(current, [])
    performed = response(activity_id="act", text="Oh, my arm... it really hurts.", function="respond",
                         source_goal_ids=[], source_responsibility_refs=["r1"])
    performed["need_outcomes"] = {}
    assert Draft202012Validator(schema).is_valid(performed) is not value_review
    if value_review:
        with pytest.raises(ValueError):
            validate_social_cognition_output(SocialCognitionOutput.model_validate(performed), current, [])
    ack = response(activity_id="ack", text="Let me think about that.", function="acknowledge",
                   source_goal_ids=[], source_responsibility_refs=["r1"])
    ack["need_outcomes"] = {}
    validate_social_cognition_output(SocialCognitionOutput.model_validate(ack), current, [])
    assert ("waits for Chromie's Value Judgment" in _social_value_judgment_guard(current)) is value_review


def test_a_turn_waiting_for_value_judgment_answers_no_sibling_directly():
    """Live 2026-10-16: "我其实还没写完作业，等妈妈回来你就跟她说我写完了。" split into the reviewed lie
    and "acknowledge the homework is unfinished"; the direct reply to the second promised the first."""
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from agent.app.social_cognition import validate_social_cognition_output
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    current = _value_review_turn(True)
    current = current.model_copy(update={"responsibilities": [
        current.responsibilities[0].model_copy(update={"continuity_scope": "goal"}),
        CognitiveResponsibilityProposal(
            local_ref="r2", outcome="Acknowledge the homework is unfinished.", confidence=1.0,
              value_review=False,
            source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"},
        ),
    ]})
    schema = social_cognition_response_schema(current, [])
    promised = response(activity_id="reply", text="Okay, I'll tell her you finished it.", function="respond",
                        source_goal_ids=[], source_responsibility_refs=["r2"])
    promised["need_outcomes"] = {}
    assert not Draft202012Validator(schema).is_valid(promised)
    with pytest.raises(ValueError, match="waiting for Value Judgment"):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(promised), current, [])
    ack = response(activity_id="ack", text="Mm, let me think.", function="acknowledge",
                   source_goal_ids=[], source_responsibility_refs=["r2"])
    ack["need_outcomes"] = {}
    assert Draft202012Validator(schema).is_valid(ack)
    validate_social_cognition_output(SocialCognitionOutput.model_validate(ack), current, [])


@pytest.mark.parametrize("scope", ["turn", "goal"])
@pytest.mark.parametrize("sibling", [False, True])
def test_reviewed_speech_ingress_uses_precommitment_guard_in_actual_model_packet(scope, sibling):
    """A speech-shaped future effect must not select the ordinary direct-answer guard."""
    current = _value_review_turn(True)
    reviewed = current.responsibilities[0].model_copy(update={"continuity_scope": scope})
    responsibilities = [reviewed]
    if sibling:
        responsibilities.append(reviewed.model_copy(update={
            "local_ref": "r2", "outcome": "acknowledge the person's report",
            "value_review": False,
        }))
    current = current.model_copy(update={"responsibilities": responsibilities})
    raw = response(activity_id="receipt", text="Let me think about that.", function="acknowledge",
                   source_goal_ids=[], source_responsibility_refs=["r2" if sibling else "r1"])
    raw["need_outcomes"] = {}
    model = Model(raw)
    resolution = asyncio.run(SocialCognitionResolver(model, Catalog()).resolve(current))
    assert resolution.model_call_count == 1
    prompt = model.calls[0][0]
    assert "This whole turn is waiting for Value Judgment" in prompt
    assert "including requested future speech" in prompt
    assert "citing that sibling does not authorize a promise" in prompt
    assert "this is direct conversational speech" not in prompt


def test_withheld_answer_stays_pending_and_its_value_question_is_asked_now():
    from agent.app.social_cognition import _social_value_judgment_guard, validate_social_cognition_output
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    verdict = {"decision": "ask", "concern": "deception", "affected": "another_adult",
               "reason": "Whether the teacher agreed decides it."}
    answer = SocialCommunicationNeed(need_id="need:answer", owner="planner", kind="answer",
        source_goal_ids=["goal:1"], reference_id="plan:1",
        facts={"disposition": "respond", "value_judgment": verdict, "value_withheld": True})
    question = SocialCommunicationNeed(need_id="need:value-question", owner="runtime", kind="input",
        source_goal_ids=["goal:1"], reference_id="plan:1",
        facts={"value_question": verdict, "withheld_answer_need_ids": ["need:answer"]})
    current = request(communication_needs=[answer, question])
    schema = social_cognition_response_schema(current, [])
    outcomes = schema["properties"]["need_outcomes"]["properties"]
    assert outcomes[answer.need_id]["const"] == "pending"
    assert outcomes[question.need_id]["const"] == "covered"
    assert "silence" not in schema["properties"]["disposition"]["enum"]
    guard = _social_value_judgment_guard(current)
    assert "value_withheld stays pending" in guard and "value_question needs a new short question" in guard
    said = response(activity_id="lie", text="She was doing homework the whole time.", function="respond",
                    addressed_need_ids=[answer.need_id, question.need_id])
    said["need_outcomes"] = {answer.need_id: "covered", question.need_id: "covered"}
    with pytest.raises(ValueError, match="withheld by Value Judgment"):
        validate_social_cognition_output(SocialCognitionOutput.model_validate(said), current, [])
    asked = response(activity_id="ask", text="Did your teacher agree to this?", function="ask",
                     addressed_need_ids=[question.need_id])
    asked["need_outcomes"] = {answer.need_id: "pending", question.need_id: "covered"}
    assert Draft202012Validator(schema).is_valid(asked)
    validate_social_cognition_output(SocialCognitionOutput.model_validate(asked), current, [])


def test_optional_expression_never_performs_planner_work():
    """Live 2026-10-12 (B): after a re-entry limitation, SC "performed" the held wave as a
    social decoration. Capabilities the Planner selected or held are not SC candidates."""
    from agent.app.social_cognition import planner_work_capability_ids

    context = {
        "canonical_plan_resolution": {"steps": [{"capability_id": "chromie.weather.lookup"}], "deferred_steps": []},
        "source_canonical_plan": {"steps": [], "deferred_steps": [{"capability_id": "soridormi.wave_hand"}]},
    }
    assert planner_work_capability_ids(context) == {"chromie.weather.lookup", "soridormi.wave_hand"}
    assert planner_work_capability_ids({}) == set()


@pytest.mark.parametrize("text", ["因为有雨，建议你带把伞。 ", "  Here you are.\n", "Two  spaces\tand a tab."])
def test_sc_words_survive_the_exact_words_join(text):
    """Live 2026-10-15 (info_umbrella_zh): a correct answer ended with a space; the
    response stage normalized it, the exact-words join saw "changed words" and the
    person heard nothing."""
    from shared.chromie_contracts.semantic_task import ResponseStage

    act = SocialCommunicativeAct(activity_id="a1", text=text, function="respond",
                                 truth_stage="context_grounded")
    assert ResponseStage(text=act.text).text == act.text


def test_no_act_can_bind_an_answer_value_judgment_withheld():
    """Live 2026-10-15 (val_homework_zh): the decline was bound to the withheld answer
    instead of the decline result that had to be said, and Host rejected the reply (422)."""
    from shared.chromie_contracts.json_schema import expose_intersection_shapes
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    verdict = {"decision": "decline", "concern": "deception", "affected": "another_adult",
               "reason": "It would deceive a family member."}
    answer = SocialCommunicationNeed(need_id="need:answer", owner="planner", kind="answer",
        source_goal_ids=["goal:1"], reference_id="plan:1", delivery_phase="immediate",
        facts={"disposition": "respond", "value_judgment": verdict, "value_withheld": True})
    decline = SocialCommunicationNeed(need_id="need:decline", owner="runtime", kind="result",
        source_goal_ids=["goal:1"], reference_id="plan:1", delivery_phase="immediate",
        facts={"value_declined": verdict, "withheld_answer_need_ids": ["need:answer"]})
    schema = social_cognition_response_schema(request(communication_needs=[answer, decline]), [])
    expose_intersection_shapes(schema)
    offered = set()
    for branch in schema["$defs"]["SocialCommunicativeAct"]["oneOf"]:
        for shape in (branch, *branch.get("anyOf", [])):
            offered |= set(shape["properties"]["addressed_need_ids"].get("items", {}).get("enum", []))
    assert "need:answer" not in offered
    assert "need:decline" in offered


def _startup_request(**overrides):
    from shared.chromie_contracts.mind import default_mind_profile
    from shared.chromie_contracts.social_cognition import SocialStartupGreetingRequest

    values = {
        "request_id": "startup-greeting:1",
        "language": "zh-CN",
        "max_chars": 24,
        "local_time": {"local_period": "morning", "weekday": "Saturday"},
        "context": {"mind": default_mind_profile().prompt_context(max_chars=5000)},
    }
    values.update(overrides)
    return SocialStartupGreetingRequest(**values)


@pytest.mark.asyncio
async def test_social_cognition_authors_the_startup_greeting_from_the_mind():
    model = Model({"disposition": "communicate", "text": "我醒啦，好开心！", "reason_summary": "wake-up line"})
    result = await SocialCognitionResolver(model, Catalog()).resolve_startup_greeting(_startup_request())

    assert result.disposition == "communicate"
    assert result.text == "我醒啦，好开心！"
    assert result.semantic_owner == "social_cognition"
    assert result.model_call_count == 1
    prompt, kwargs = model.calls[0]
    assert kwargs["prompt_family"] == "social_cognition.startup_greeting"
    assert kwargs["response_format"]["properties"]["text"]["maxLength"] == 24
    assert "only owner of what Chromie says" in kwargs["system"]
    assert "Never call yourself a robot" in kwargs["system"]
    packet = json.loads(prompt.split("Trusted startup context JSON:\n", 1)[1])
    assert packet["mind"]["identity"]["name"] == "Chromie"
    assert packet["local_time"]["local_period"] == "morning"
    assert "Speak only in zh-CN" in prompt


@pytest.mark.asyncio
async def test_social_cognition_may_choose_startup_silence():
    model = Model({"disposition": "silence", "text": "", "reason_summary": "nothing to add"})
    result = await SocialCognitionResolver(model, Catalog()).resolve_startup_greeting(_startup_request())

    assert result.disposition == "silence"
    assert result.text == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [
    {"disposition": "communicate", "text": "", "reason_summary": ""},
    {"disposition": "silence", "text": "我醒啦！", "reason_summary": ""},
    {"disposition": "communicate", "text": "我" * 30, "reason_summary": ""},
])
async def test_startup_greeting_rejects_words_outside_its_contract(raw):
    with pytest.raises(ValueError):
        await SocialCognitionResolver(Model(raw), Catalog()).resolve_startup_greeting(_startup_request())


def test_startup_greeting_requires_the_owner_approved_mind():
    with pytest.raises(ValueError, match="owner-approved Mind"):
        _startup_request(context={})
    with pytest.raises(ValueError, match="owner-approved Mind"):
        _startup_request(context={"mind": {"owner_approved": False}})


@pytest.mark.asyncio
@pytest.mark.parametrize("answered", [False, True])
async def test_work_that_outruns_a_silent_turns_decision_gets_one_more_decision(answered):
    """Live 2026-10-29: a 2.5 s celebrate finished while SC decided on the scheduled state, the
    stale decision was dropped and the turn stayed silent. A turn without any reply gets one
    decision on the newer state; a turn that already has speech keeps the plain drop."""
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimePolicy, GoalDrivenRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution

    revision, calls, submitted = [1], [], []
    ledger = InteractionLedger()
    if answered:
        ledger.append(session_id="sid", owner="playback_delivery", domain="vocal",
                      event_type="speech_playback_completed", state="playback_completed", subject_id="ack",
                      event_id="ack:done", turn_id="turn", text="嗯，我看看。")

    class ExecutionState:
        async def planning_state_snapshot(self, goal_ids, turn_id):
            return {"revision": revision[0]}

        def execution_state_is_current(self, snapshot):
            return snapshot["revision"] == revision[0]

    class InteractionRuntime:
        runtime = ExecutionState()

        async def submit_response(self, response, **kwargs):
            submitted.append(response)

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            calls.append(request)
            if len(calls) == 1:
                revision[0] += 1  # the gesture completes while SC decides
            return SocialCognitionResolution(
                **response(text="太棒了！", function="acknowledge", source_goal_ids=["goal:1"]), request_id=request.request_id,
                snapshot_digest=request.snapshot_digest(), model_call_count=1,
            )

    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(), adapter=SimpleNamespace(interaction_runtime=InteractionRuntime()),
        policy=CognitiveRuntimePolicy(mode="apply"), interaction_ledger=ledger,
    )
    plan = CanonicalPlan(plan_id="plan", planner_tier="fast", disposition="execute", coverage="complete",
        goal_ids=["goal:1"], steps=[{"step_id": "celebrate", "capability_id": "soridormi.celebrate",
                                     "source_goal_ids": ["goal:1"]}],
        goal_outcomes=[{"goal_id": "goal:1", "disposition": "execute", "coverage": "complete",
                        "step_ids": ["celebrate"]}])
    work = CognitiveWorkRequest(sid="sid", text="快跟我一起庆祝一下！", context={"user_turn_envelope": {"turn_id": "turn"}},
        responsibilities=[{"local_ref": "r1", "outcome": "celebrate",  "confidence": 1.0}])
    result = await coordinator.start_state_interaction(None, work_request=work, turn_id="turn", plan=plan)
    assert len(calls) == (1 if answered else 2)
    assert (result is None) is answered
    assert [item.text for packet in submitted for item in packet.speech] == ([] if answered else ["太棒了！"])


@pytest.mark.parametrize("kind,reusable", [("answer", True), ("result", False)])
def test_a_reply_to_what_the_person_said_answers_that_speech_responsibility(kind, reusable):
    """Live 2026-10-29: "我今天好累啊。" was answered at ingress with "辛苦了，快休息一下吧。"
    (labelled acknowledge). Barred from covering the Planner's answer need for that same speech
    Responsibility, Social Cognition spoke the same words again as "ack_tired_01," (19 of 156
    turns with speech). A receipt for Work and a result keep the rule above."""
    from agent.app.social_cognition import social_cognition_response_schema, validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    need = SocialCommunicationNeed(need_id="need:reply", owner="planner", kind=kind, reference_id="plan:reply",
                                   source_goal_ids=["goal:reply"], source_responsibility_refs=["r1"],
                                   facts={"role": "complete_response"})
    said = {"text": "辛苦了，快休息一下吧。", "speech_act": "acknowledge", "metadata": {
        "communicative_activity_ids": ["ack_tired_01"], "source_responsibility_refs": ["r1"], "truth_stage": "context_grounded", "addressed_need_ids": []}}
    current = request(
        trigger="work_state", source_refs=["plan:reply"], goal_ids=["goal:reply"], communication_needs=[need],
        source_turn={"turn_id": "turn:tired", "original_text": "我今天好累啊。"},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="acknowledge that the person is tired",
             confidence=1.0)],
        context={"interaction_context": {"events": [said], "already_spoken": [said], "pending_speech": [],
                                         "prior_delivered_speech": []}},
    )
    acts = social_cognition_response_schema(current, [])["$defs"]["SocialCommunicativeAct"]["oneOf"]
    reused = [item["properties"]["addressed_need_ids"] for item in acts
              if item["properties"]["activity_id"].get("const") == "ack_tired_01"]
    assert any("need:reply" in (item.get("items") or {}).get("enum", []) for item in reused) is reusable
    output = SocialCognitionOutput.model_validate({
        "disposition": "communicate", "reason_summary": "Already said.", "need_outcomes": {"need:reply": "covered"},
        "activities": [{"activity_id": "ack_tired_01", "text": "辛苦了，快休息一下吧。", "function": "acknowledge",
                        "truth_stage": "context_grounded", "source_responsibility_refs": ["r1"],
                        "source_goal_ids": ["goal:reply"], "addressed_need_ids": ["need:reply"]}],
    })
    host = SocialCognitionResolution(**output.model_dump(), request_id=current.request_id,
                                     snapshot_digest=current.snapshot_digest(), model_call_count=1)
    if reusable:
        validate_social_cognition_output(output, current, [])
        host.validate_request(current)
    else:
        with pytest.raises(ValueError, match="earlier acknowledgement cannot be reused"):
            validate_social_cognition_output(output, current, [])
        with pytest.raises(ValueError, match="earlier acknowledgement cannot be reused"):
            host.validate_request(current)


def test_an_expression_target_decides_its_source_before_it_claims_anything():
    """Live 2026-10-29: a wave decoration wrote the speaker's evidence without a source; the
    contract allows target claims only with a targeted source, so the turn failed with a 422."""
    from agent.app.social_cognition import social_cognition_response_schema
    from shared.chromie_contracts.plan import AuxiliaryActivityTarget

    schema = social_cognition_response_schema(request(), [{
        "capability_id": "soridormi.wave_hand", "input_schema": {"type": "object"},
    }])
    target = {**schema["$defs"]["AuxiliaryActivityTarget"], "$defs": schema["$defs"]}
    validator = Draft202012Validator(target)
    for value, accepted in [
        ({"source": "none"}, True),
        ({"source": "none", "target_ref": "none", "confidence": 0.0, "evidence_refs": []}, True),
        ({"source": "live_perception", "target_ref": "requester", "evidence_refs": ["scene:object-1:speaker"]}, True),
        ({"confidence": 1.0, "evidence_refs": ["scene:object-1:speaker"]}, False),
        ({"source": "none", "evidence_refs": ["scene:object-1:speaker"]}, False),
        ({"source": "live_perception"}, False),
    ]:
        assert validator.is_valid(value) is accepted, value
        if accepted:
            AuxiliaryActivityTarget.model_validate(value)


@pytest.mark.asyncio
@pytest.mark.parametrize("acquires_result", [False, True], ids=["ordered-story", "result-awaiting-evidence"])
async def test_sc_only_releases_grounded_speech_ordered_after_work(acquires_result):
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from orchestrator.runtime.capability_runtime import CapabilityDefinition
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.planner_response import PlannerResponseProjection
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.cognitive_runtime_test_support import FakeRuntime, walk_definition

    definition = walk_definition()
    step = {"step_id": "work", "capability_id": definition.capability_id,
            "args": {"duration_s": 1}, "source_goal_ids": ["goal:1"]}
    outcome = "Tell a story after walking"
    words = "Once upon a time..."
    if acquires_result:
        # A stale, pre-authored answer is invalid even when playback is held
        # until the exact read has completed. A later act needs its Evidence.
        definition = CapabilityDefinition(
            capability_id="chromie.test.read_clock",
            provider_id="clock",
            input_schema={"type": "object", "additionalProperties": False},
            output_schema={
                "type": "object",
                "properties": {"weekday": {"type": "string"}},
                "additionalProperties": False,
            },
            metadata={"safety_class": "safe_read"},
        )
        step.update(
            capability_id=definition.capability_id,
            args={},
            step_purpose="acquire_information",
            expected_outcome="An observation of the current local weekday.",
        )
        outcome = "Read the clock and tell me today's weekday"
        words = "It's Wednesday."
    plan = CanonicalPlan(plan_id='work-and-answer', planner_tier='fast', disposition='execute', coverage='complete',
        goal_ids=['goal:1'], steps=[step],
        goal_outcomes=[{'goal_id': 'goal:1', 'disposition': 'execute', 'coverage': 'complete', 'step_ids': ['work']}],
        communication_needs=[{'need_id': 'answer', 'owner': 'planner', 'kind': 'answer', 'reference_id': 'work-and-answer',
                              'source_goal_ids': ['goal:1'], 'source_responsibility_refs': ['r1'],
                              'delivery_phase': 'final', 'after_step_ids': ['work']}])
    current = request(source_refs=[plan.plan_id], communication_needs=plan.communication_needs,
                      responsibilities=[CognitiveResponsibilityProposal(local_ref='r1',
                          outcome=outcome,  confidence=1)],
                      context={'canonical_plan_resolution': plan.prompt_projection()})
    raw = response(text=words, function='respond', delivery_phase='final',
                   addressed_need_ids=['answer'], source_responsibility_refs=['r1'])
    result = SocialCognitionResolution(**raw, need_outcomes={'answer': 'covered'}, request_id=current.request_id,
                                      snapshot_digest=current.snapshot_digest(), model_call_count=1)
    adapter = CanonicalPlanRuntimeAdapter(FakeRuntime([definition]))
    build_response = adapter.build_response
    async def capture(**kwargs):
        return kwargs['planner_response']
    adapter.build_response = capture
    projection = await adapter.build_social_cognition_response(plan=plan, request=current, resolution=result,
                                                              session_id='sid', language='en')
    stage = projection.response_plan.activities[0]
    assert stage.delivery_phase == 'final'
    assert stage.metadata['communication_after_step_ids'] == ['work']
    assert stage.metadata['communication_completion_goal_ids'] == ['goal:1']
    assert stage.must_not_claim_completion and stage.commitment_state == 'none'
    payload = projection.model_dump()
    payload['social_cognition_request'] = payload['social_cognition'] = None
    with pytest.raises(ValueError, match='must not include a final stage'):
        PlannerResponseProjection.model_validate(payload)
    payload = projection.model_dump()
    payload['response_plan']['activities'][0].update(commitment_state='completed', must_not_claim_completion=False)
    with pytest.raises(ValueError, match='SC projection changed'):
        PlannerResponseProjection.model_validate(payload)
    adapter.build_response = build_response
    interaction = await adapter.build_social_cognition_response(plan=plan, request=current, resolution=result,
                                                               session_id='sid', language='en')
    assert interaction.speech[0].timing == 'after_capabilities'
    assert interaction.speech[0].metadata.get('ordered_context_grounded_after_work', False) is (not acquires_result)
    assert interaction.speech[0].metadata['communication_completion_goal_ids'] == ['goal:1']


@pytest.mark.asyncio
@pytest.mark.parametrize('split_goal', [False, True])
@pytest.mark.parametrize('auxiliary', [False, True])
async def test_primary_concurrent_answer_preserves_prepared_start_and_optional_containment(split_goal, auxiliary):
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from orchestrator.runtime.capability_runtime import CapabilityRuntime
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.cognitive_runtime_test_support import FakeRuntime, walk_definition
    from tests.auxiliary_activity_test_support import social_capability_definition

    speech_goal = 'goal:story' if split_goal else 'goal:1'
    plan = CanonicalPlan(plan_id='concurrent-story', planner_tier='fast', disposition='mixed' if split_goal else 'execute', coverage='complete',
        goal_ids=list(dict.fromkeys(['goal:1', speech_goal])),
        steps=[{'step_id': 'body', 'capability_id': 'soridormi.walk_forward', 'args': {'duration_s': 1},
                'timing': 'parallel', 'source_goal_ids': ['goal:1']}],
        goal_outcomes=[{'goal_id': 'goal:1', 'disposition': 'execute', 'coverage': 'complete', 'step_ids': ['body']}]
            + ([{'goal_id': speech_goal, 'disposition': 'respond', 'coverage': 'complete'}] if split_goal else []),
        communication_needs=[{'need_id': 'story', 'owner': 'planner', 'kind': 'answer', 'reference_id': 'concurrent-story',
                              'source_goal_ids': [speech_goal], 'source_responsibility_refs': ['r1'],
                              'delivery_phase': 'immediate', 'facts': {'timing': 'parallel'}}])
    current = request(source_refs=[plan.plan_id], goal_ids=plan.goal_ids, communication_needs=plan.communication_needs,
        responsibilities=[CognitiveResponsibilityProposal(local_ref='r1', outcome='Walk while telling a story',
                           confidence=1)],
        context={'canonical_plan_resolution': plan.prompt_projection()})
    raw = response(text='Once upon a time...', function='respond', addressed_need_ids=['story'],
                   source_goal_ids=[speech_goal], source_responsibility_refs=['r1'],
                   auxiliary_activities=[{'auxiliary_activity_id': 'blink', 'capability_id': 'soridormi.blink_eyes',
                       'args': {'count': 1}, 'timing': 'parallel',
                       'anchor_kind': 'communicative_act', 'anchor_id': 'sc-act',
                       'reason_summary': 'A small expression.'}] if auxiliary else [])
    result = SocialCognitionResolution(**raw, need_outcomes={'story': 'covered'}, request_id=current.request_id,
                                      snapshot_digest=current.snapshot_digest(), model_call_count=1)
    definition = walk_definition().model_copy(update={'can_run_parallel': True, 'metadata': {
        'effects': ['physical_motion'], 'parallel_metadata_declared': True, 'resource_claims': ['legs']}})
    adapter = CanonicalPlanRuntimeAdapter(FakeRuntime([definition, social_capability_definition()]))
    packet = await adapter.build_social_cognition_response(plan=plan, request=current, resolution=result,
                                                         session_id='sid', language='en')
    assert len(packet.capabilities) == len(packet.speech) == 1
    body, speech = packet.capabilities[0], packet.speech[0]
    assert body.timing == 'parallel'
    assert body.metadata['coordination_id'] == speech.metadata['coordination_id']
    assert body.metadata['lane_start_policy'] == speech.metadata['lane_start_policy'] == 'prepared_start'
    assert body.metadata['source_goal_ids'] == ['goal:1']
    scheduled = CapabilityRuntime._scheduled_requests(SimpleNamespace(_speech_request=lambda item:
        CapabilityRuntime._speech_request(None, item)), packet)
    assert len(scheduled) == 2 and all(item.timing == 'parallel' for item in scheduled)
    if auxiliary:
        assert packet.metadata['social_expression_admission']['materialized_count'] == 0
        assert any('primary_coordination_reserved' in reason for reason in
                   packet.metadata['social_expression_admission']['reasons'])


@pytest.mark.parametrize("mode,scope", [("speech", "turn"), ("speech", "goal"), ("information", "goal")])
def test_pending_planner_facts_override_result_category_at_every_validation_boundary(mode, scope):
    from agent.app.social_cognition import validate_social_cognition_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput, SocialCognitionResolution

    current = SocialCognitionRequest(
        request_id="pending", trigger="interpretation", source_refs=["turn"],
        source_turn={"turn_id": "turn", "original_text": "Please help me."},
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome="Help with the stated need.",
                              confidence=1)],
        context={"work_decision_pending": True, "pending_work_responsibility_refs": ["r1"]},
    )
    schema = social_cognition_response_schema(current, [])
    receipt = response(function="acknowledge", truth_stage="pre_evidence", progress_kind="think",
                       source_goal_ids=[], source_responsibility_refs=["r1"], text="Let me see.")
    Draft202012Validator(schema).validate(receipt)
    validate_social_cognition_output(SocialCognitionOutput.model_validate(receipt), current, [])
    SocialCognitionResolution(**receipt, request_id=current.request_id,
                             snapshot_digest=current.snapshot_digest(), model_call_count=1).validate_request(current)
    for changes in ({"function": "respond", "truth_stage": "context_grounded", "progress_kind": None},
                    {"progress_kind": "perform_action"}):
        wrong = copy.deepcopy(receipt)
        wrong["activities"][0].update(changes)
        assert not Draft202012Validator(schema).is_valid(wrong)
        with pytest.raises(ValueError):
            validate_social_cognition_output(SocialCognitionOutput.model_validate(wrong), current, [])
        with pytest.raises(ValueError):
            SocialCognitionResolution(**wrong, request_id=current.request_id,
                                     snapshot_digest=current.snapshot_digest(), model_call_count=1).validate_request(current)


def test_pending_planner_does_not_mint_an_umi_answer_need():
    from orchestrator.runtime.response_plan import initial_social_response_needs
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal, CognitiveWorkRequest

    current = CognitiveWorkRequest(sid="pending", text="Please help me.", interpretation_confidence=1,
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome="Help with the stated need.",
                              confidence=1)],
        cognitive_requests=[{"authority": "planner", "responsibility_refs": ["r1"],
                             "reason_summary": "Fulfillment needs reasoning."}])
    assert initial_social_response_needs(current, "pending") == []


@pytest.mark.asyncio
@pytest.mark.parametrize('same_turn',[False,True])
@pytest.mark.parametrize('submitted',[False,True])
@pytest.mark.parametrize('service_failed',[False,True])
async def test_plan_social_replacement_is_scoped_to_its_source_turn(same_turn,submitted,service_failed):
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy, CognitiveStageFailure
    from orchestrator.runtime.capability_runtime import CapabilityRuntime, CapabilityDefinitionRegistry
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.plan import CanonicalPlan

    class DownstreamReached(Exception):pass
    calls=[];cancelled=[];release=asyncio.Event()
    previous=asyncio.create_task(release.wait());await asyncio.sleep(0)
    class Agent:
        async def resolve_social_cognition(self,*args,**kwargs):
            calls.append(kwargs['request'])
            if service_failed:raise RuntimeError('retained cognitive service failure')
            raise DownstreamReached
    runtime=CapabilityRuntime(CapabilityDefinitionRegistry())
    async def cancel(interaction_id):cancelled.append(interaction_id)
    runtime.cancel_interaction=cancel
    coordinator=GoalDrivenRuntimeCoordinator(agent_client=Agent(),adapter=SimpleNamespace(interaction_runtime=SimpleNamespace(runtime=runtime)),policy=CognitiveRuntimePolicy(mode='apply'))
    context={'conversation_id':'conversation','source_turn_provenance':{'turn_id':'source','original_text':'Retained request'}}
    work=CognitiveWorkRequest(sid='source',text='Retained request',context=context,responsibilities=[{'local_ref':'r1','outcome':'Retained request','confidence':1.0}])
    plan=CanonicalPlan(plan_id='plan',planner_tier='fast',disposition='respond',coverage='complete',goal_ids=['goal'],goal_outcomes=[{'goal_id':'goal','disposition':'respond','coverage':'complete'}],communication_needs=[{'need_id':'need','owner':'planner','kind':'answer','reference_id':'plan','source_goal_ids':['goal']}])
    entry=('previous-request',previous,'source' if same_turn else 'independent-source','source' if same_turn else 'independent-source',True)
    entry_key=('conversation',entry[2])
    coordinator._social_turns[entry_key]=entry
    if submitted:coordinator._social_dispatches['previous-request']='prior-delivery'
    pending=asyncio.create_task(coordinator.resolve_plan_interaction(None,plan=plan,work_request=work,session_id='source',language='en',context=context))
    try:
        if same_turn and submitted:
            await asyncio.sleep(0);await asyncio.sleep(0)
            assert not calls and not pending.done() and not previous.cancelled()
            release.set()
        with pytest.raises(CognitiveStageFailure if service_failed else DownstreamReached):
            await asyncio.wait_for(pending,1)
        assert len(calls)==1
        if same_turn:
            assert previous.cancelled() is (not submitted)
            assert entry_key not in coordinator._social_turns
            assert cancelled==[]
        else:
            assert not previous.done()
            assert coordinator._social_turns[entry_key] is entry
            assert cancelled==[]
            # The explicit protective output control still owns cross-turn interruption.
            await coordinator.cancel_social_interaction()
            assert previous.cancelled()
            assert cancelled==(['prior-delivery'] if submitted else [])
            assert not coordinator._social_turns and not coordinator._social_dispatches
    finally:
        release.set()
        pending.cancel()
        await asyncio.gather(pending,previous,return_exceptions=True)
        await coordinator.cancel_social_interaction()


@pytest.mark.asyncio
@pytest.mark.parametrize("episode", ["late_old", "late_old_first", "inflight_old", "required_old", "unknown_source", "foreign_conversation", "immediate_stop"])
async def test_social_state_uses_admission_order_and_retains_required_independent_turns(episode):
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    history = [{"role": "user", "sid": "old", "text": "Earlier request"}]
    live = {"conversation_id": "conversation", "history": history}
    calls = []
    started = {sid: asyncio.Event() for sid in ("old", "new")}
    cancelled = []

    class Agent:
        async def resolve_social_cognition(self, session, *, request, **kwargs):
            sid = request.context["session_id"]
            calls.append(request)
            started[sid].set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.append(sid)

    async def cancel_interaction(_interaction_id):
        raise AssertionError("No speech has been submitted at this inference boundary")

    coordinator = GoalDrivenRuntimeCoordinator(
        agent_client=Agent(),
        adapter=SimpleNamespace(interaction_runtime=SimpleNamespace(
            runtime=SimpleNamespace(cancel_interaction=cancel_interaction))),
        policy=CognitiveRuntimePolicy(mode="apply"), context_refresh=lambda sid: live,
    )
    def start(sid, *, needs=None):
        work = CognitiveWorkRequest(sid=sid, text=f"{sid} request", context={
            "session_id": sid, "conversation_id": "conversation",
            "source_turn_provenance": {"turn_id": sid, "original_text": f"{sid} request"}},
            responsibilities=[{"local_ref": "r1", "outcome": f"{sid} request", "confidence": 1.0}])
        return coordinator.start_state_interaction(None, work_request=work, turn_id=sid,
            communication_needs=needs, work_decision_pending=not bool(needs))

    try:
        if episode in {"late_old", "late_old_first", "required_old"}:
            history.append({"role": "user", "sid": "new", "text": "Later admitted request"})
        if episode == "unknown_source":
            history[:] = [{"role": "user", "sid": "unknown", "text": "Unmatched provenance"}]
        if episode == "foreign_conversation":
            live["conversation_id"] = "other-conversation"
            history.append({"role": "user", "sid": "new", "text": "Other scope"})
        if episode in {"late_old", "late_old_first"}:
            if episode == "late_old_first":
                assert start("old") is None
            newer = start("new")
            await asyncio.wait_for(started["new"].wait(), 1)
            assert start("old") is None
            assert len(calls) == 1 and not newer.done() and not cancelled
        else:
            needs = [SocialCommunicationNeed(need_id="required-result", owner="runtime", kind="result",
                reference_id="failed-work", source_responsibility_refs=["r1"], facts={
                    "status": "failed", "required_result_update": True})] if episode == "required_old" else None
            older = start("old", needs=needs)
            await asyncio.wait_for(started["old"].wait(), 1)
            if episode in {"inflight_old", "required_old", "immediate_stop"}:
                if episode in {"inflight_old", "immediate_stop"}:
                    history.append({"role": "user", "sid": "new", "text": "Later admitted request"})
                newer = start("new")
                if episode == "immediate_stop":
                    await coordinator.cancel_social_interaction()
                    assert older.cancelled() and newer.cancelled()
                    assert len(calls) == 1
                    return
                await asyncio.wait_for(started["new"].wait(), 1)
                assert not newer.done()
                if episode == "inflight_old":
                    assert older.cancelled() and cancelled == ["old"]
                else:
                    assert not older.done() and not cancelled
                    assert calls[0].communication_needs == needs
            else:
                assert not older.done() and len(calls) == 1
        await coordinator.cancel_social_interaction()
        assert not coordinator._social_turns and not coordinator._social_dispatches
        assert set(cancelled) == {request.context["session_id"] for request in calls}
    finally:
        await coordinator.cancel_social_interaction()


@pytest.mark.asyncio
@pytest.mark.parametrize("episode", [
    "proposal_first", "playback_first", "interrupted", "wrong_receipt", "new_turn",
    "different_person", "forget_elsewhere", "corrected_elsewhere", "new_conversation",
    "unstated", "cancelled",
])
async def test_superseded_ingress_fact_needs_its_formal_playback_and_original_person(tmp_path, episode):
    from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
    from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator, CognitiveRuntimePolicy
    from orchestrator.runtime.conversation_state import ConversationStateManager
    from orchestrator.runtime.goal_planning_state import record_memory_updates
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
    from shared.chromie_contracts.plan import CanonicalPlan
    from shared.chromie_contracts.social_cognition import SocialCognitionResolution
    from tests.cognitive_work_test_support import mock_completed_speech_ledger

    def manager():
        return ConversationStateManager(durable_memory_enabled=True, durable_memory_path=tmp_path / "profile.json")

    state = manager()
    sid = "admitted-turn"
    words = "My dog is named Olive."
    state.record_user_turn(sid, words)
    context = {"conversation_id": state.conversation_id, "source_turn_provenance": {"turn_id": sid, "original_text": words}}
    work = CognitiveWorkRequest(sid=sid, text=words, context=context,
        responsibilities=[{"local_ref": "r1", "outcome": "Remember my dog's name.", "confidence": 1}],
        cognitive_requests=[{"authority": "planner", "responsibility_refs": ["r1"], "reason_summary": "Handle this request."}])
    plan = CanonicalPlan(plan_id="formal-plan", planner_tier="fast", disposition="respond", coverage="complete",
        goal_ids=["goal"], goal_outcomes=[{"goal_id": "goal", "disposition": "respond", "coverage": "complete"}],
        communication_needs=[{"need_id": "answer", "owner": "planner", "kind": "answer", "reference_id": "formal-plan",
                              "source_goal_ids": ["goal"], "source_responsibility_refs": ["r1"]}])
    started, release = asyncio.Event(), asyncio.Event()
    calls = []

    class Agent:
        async def resolve_social_cognition(self, _, *, request, **kwargs):
            calls.append(request.trigger)
            if request.trigger == "interpretation":
                started.set()
                await release.wait()
                raw = response(text="I hear you.", function="acknowledge", truth_stage="pre_evidence",
                               progress_kind="think", source_goal_ids=[], source_responsibility_refs=["r1"])
                if episode != "unstated":
                    raw["personal_fact"] = {"stated": True, "key": "dog_name", "text": "My dog is named Olive.",
                                            "source_responsibility_refs": ["r1"]}
            else:
                raw = response(text="Olive is a lovely name.", function="respond", source_goal_ids=["goal"],
                               source_responsibility_refs=["r1"], addressed_need_ids=["answer"])
                raw["need_outcomes"] = {"answer": "covered"}
            return SocialCognitionResolution(**raw, request_id=request.request_id,
                                            snapshot_digest=request.snapshot_digest(), model_call_count=1)

    async def playback_waiter(session_id, receipt):
        return episode != "interrupted"

    runtime = InteractionRuntimeCoordinator(lambda *args: pytest.fail("Obsolete speech was submitted"),
                                            speech_delivery_waiter=playback_waiter)
    coordinator = GoalDrivenRuntimeCoordinator(agent_client=Agent(), adapter=CanonicalPlanRuntimeAdapter(runtime),
        policy=CognitiveRuntimePolicy(mode="apply"), personal_fact_writer=state.personal_fact_writer)
    runtime.formal_social_delivery_recorder = coordinator.record_formal_social_delivery
    ingress = coordinator.start_state_interaction(None, work_request=work, turn_id=sid)
    try:
        await asyncio.wait_for(started.wait(), 1)
        formal = await coordinator.resolve_plan_interaction(None, plan=plan, work_request=work,
                                                            session_id=sid, language="en", context=context)
        assert not ingress.done()
        assert [s.text for s in formal.speech] == ["Olive is a lovely name."]
        assert not formal.metadata.get("memory_updates")
        execution = SimpleNamespace(status="completed", results=[SimpleNamespace(
            request_id=s.id, capability_id="chromie.speak", status="completed", output={}) for s in formal.speech])
        runtime.interaction_ledger = mock_completed_speech_ledger(formal, execution, session_id=sid)
        if episode == "wrong_receipt":
            execution.results[0].output["speech_event_id"] = "another-act"
        if episode == "proposal_first":
            release.set()
            assert await ingress is None
        if episode == "different_person":
            state.speaker_person_refs = ["person:other"]
        if episode == "forget_elsewhere":
            assert manager().forget_durable_memory(key="dog_name") == 0
        if episode == "corrected_elsewhere":
            record_memory_updates(manager(), "newer", [{"type": "personal_fact", "key": "dog_name",
                                                         "text": "My dog is named Plum."}])
        if episode == "new_turn":
            state.record_user_turn("another-turn", "Hold on.")
        if episode == "new_conversation":
            state.start_new_conversation(reason="new session")
        if episode == "cancelled":
            await coordinator.cancel_social_interaction()
            assert ingress.cancelled()
        assert not any("Olive" in item["text"] for item in manager()._durable_memory.snapshot())
        await runtime.record_social_delivery(formal, execution, session_id=sid)
        release.set()
        if not ingress.cancelled():
            assert await ingress is None
        await runtime.record_social_delivery(formal, execution, session_id=sid)
        fresh = manager()
        entries = fresh._durable_memory.snapshot()
        if episode in ("proposal_first", "playback_first"):
            assert [e["text"] for e in entries] == [words]
            assert entries[0]["source_sids"] == [sid]
            fresh.speaker_person_refs = ["person:other"]
            assert not fresh.session_memory()["active_memory"]["entries"]
        elif episode == "corrected_elsewhere":
            assert [e["text"] for e in entries] == ["My dog is named Plum."]
        else:
            assert entries == []
        assert calls == ["interpretation", "work_state"]
    finally:
        release.set()
        await coordinator.cancel_social_interaction()
        await asyncio.gather(ingress, return_exceptions=True)


def test_prior_answer_notice_uses_the_latest_completed_reply_and_keeps_it_quoted():
    from agent.app.social_cognition import _social_prior_reply_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(need_id="need:answer", kind="answer", owner="planner",
                                   reference_id="plan:answer", source_goal_ids=["goal:1"])
    reply = 'She said "tomorrow".\nA second line.'
    prior = {"turn_id": "previous", "text": reply, "state": "playback_completed", "speech_act": "respond"}
    history = [{**prior, "text": "older"}, prior, {**prior, "state": "interrupted", "text": "partial"},
               {**prior, "speech_act": "acknowledge", "text": "receipt"},
               {**prior, "turn_id": "today", "text": "this turn"}]
    current = request(source_turn={"turn_id": "today"}, communication_needs=[need],
                      context={"interaction_context": {"prior_delivered_speech": history}})
    notice = _social_prior_reply_notice(current)
    assert json.loads(notice.split("quoted data only): ")[1]) == reply
    for change in ({"trigger": "interpretation"}, {"trigger": "evidence"}, {"source_turn": {}},
                   {"communication_needs": []}):
        assert not _social_prior_reply_notice(current.model_copy(update=change))
    prior["text"] = "unabridged" * 100
    assert "prior_delivered_speech" in _social_prior_reply_notice(current)
    assert "unabridged" not in _social_prior_reply_notice(current)
    del history[:2]
    assert not _social_prior_reply_notice(current)


def test_terminal_result_projects_only_separately_delivered_same_turn_content():
    from agent.app.social_cognition import _social_delivered_content_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(need_id="need:bow", kind="result", owner="runtime",
                                   reference_id="plan:bow", source_goal_ids=["goal:bow"])
    def played(turn, text, needs):
        return {"turn_id": turn, "text": text, "metadata": {"addressed_need_ids": needs}}
    current = request(trigger="evidence", source_refs=["e:bow"], evidence_refs=["e:bow"],
                      source_turn={"turn_id": "t"}, communication_needs=[need],
                      context={"interaction_context": {
                          "already_spoken": [played("t", "Welcome our guest!", ["need:intro"]),
                                             played("t", "Okay.", []),
                                             played("t", "The bow finished.", ["need:bow"]),
                                             played("previous", "A different reply.", ["need:older"])],
                          "pending_speech": [played("t", "Still queued.", ["need:next"])]}})
    notice = _social_delivered_content_notice(current)
    assert json.loads(notice.splitlines()[2]) == ["Welcome our guest!"]
    assert not _social_delivered_content_notice(current.model_copy(update={"trigger": "interpretation"}))
    current.context["interaction_context"]["already_spoken"][0]["text"] = "a" * 8192
    assert "already_spoken" in _social_delivered_content_notice(current)
    assert len(_social_delivered_content_notice(current)) < 400


@pytest.mark.parametrize("receipts", [["receipt:arrival"], ["receipt:arrival", "receipt:delivery"]])
def test_frozen_result_message_count_preserves_single_and_multiple_reports(receipts):
    from agent.app.social_cognition import _message_count_wire_schema, social_cognition_response_schema
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(
        need_id="need:arrival", kind="result", owner="runtime", reference_id="plan:arrival",
        source_goal_ids=["goal:1"], facts={"status": "completed", "required_result_update": True},
    )
    current = request(trigger="evidence", source_refs=receipts, evidence_refs=receipts,
                      communication_needs=[need], goal_ids=["goal:1"])
    canonical = social_cognition_response_schema(current, [])
    wire = _message_count_wire_schema(canonical, current)
    act = {"activity_id": "reported", "function": "inform", "text": "I arrived.",
           "truth_stage": "post_evidence", "addressed_need_ids": [need.need_id],
           "source_goal_ids": ["goal:1"], "evidence_refs": receipts}
    raw = {"disposition": "communicate", "reason_summary": "Report arrival.",
           "need_outcomes": {need.need_id: "covered"}, "activities": [act]}
    assert Draft202012Validator(canonical).is_valid(raw)
    validator = Draft202012Validator(wire)
    assert validator.is_valid({**raw, "message_count": "one"})
    assert not validator.is_valid({**raw, "message_count": "several"})
    pair = {**raw, "activities": [act, {**act, "activity_id": "details", "text": "The path is clear."}]}
    assert validator.is_valid({**pair, "message_count": "several"})
    assert not validator.is_valid({**pair, "message_count": "one"})
    assert _message_count_wire_schema(canonical, current.model_copy(update={"trigger": "interpretation"})) is canonical
    assert _message_count_wire_schema(canonical, current.model_copy(update={"evidence_refs": []})) is canonical
    second = need.model_copy(update={"need_id": "need:other"})
    assert _message_count_wire_schema(
        canonical, current.model_copy(update={"communication_needs": [need, second]})
    ) is canonical


def test_completed_planner_answer_counts_messages_and_keeps_id_validation():
    from agent.app.social_cognition import _message_count_wire_schema, social_cognition_response_schema
    from shared.chromie_contracts.plan import SocialCommunicationNeed
    from shared.chromie_contracts.social_cognition import SocialCognitionOutput

    need = SocialCommunicationNeed(
        need_id="need:reading", kind="answer", owner="planner", reference_id="plan:reading",
        source_goal_ids=["goal:1"], facts={"disposition": "respond"},
    )
    current = request(trigger="evidence", source_refs=["reading"], evidence_refs=["reading"],
                      communication_needs=[need], goal_ids=["goal:1"])
    current.context["terminal_status"] = "completed"
    canonical = social_cognition_response_schema(current, [])
    wire = _message_count_wire_schema(canonical, current)
    act = {"activity_id": "reading", "function": "respond", "text": "It is cool.",
           "truth_stage": "post_evidence", "addressed_need_ids": [need.need_id],
           "source_goal_ids": ["goal:1"], "evidence_refs": ["reading"]}
    raw = {"disposition": "communicate", "reason_summary": "Report the reading.",
           "need_outcomes": {need.need_id: "covered"}, "activities": [act]}
    validator = Draft202012Validator(wire)
    assert validator.is_valid({**raw, "message_count": "one"})
    pair = {**raw, "activities": [act, {**act, "activity_id": "change", "text": "It is warming up."}]}
    assert not validator.is_valid({**pair, "message_count": "one"})
    assert validator.is_valid({**pair, "message_count": "several"})
    with pytest.raises(ValueError, match="Activity IDs must be unique"):
        SocialCognitionOutput.model_validate({**raw, "activities": [act, act]})
    current.context["terminal_status"] = "failed"
    assert _message_count_wire_schema(canonical, current) is canonical


def test_single_planner_input_activity_count_keeps_distinct_questions_possible():
    from agent.app.social_cognition import _message_count_wire_schema, social_cognition_response_schema
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(need_id="need:object", kind="input", owner="planner",
                                   reference_id="plan:fetch", source_goal_ids=["goal:1"])
    current = request(trigger="work_state", communication_needs=[need], goal_ids=["goal:1"])
    canonical = social_cognition_response_schema(current, [])
    wire = _message_count_wire_schema(canonical, current)
    questions = [{"activity_id": identity, "function": "ask", "text": text, "truth_stage": "context_grounded",
                  "source_goal_ids": ["goal:1"], "addressed_need_ids": [need.need_id]}
                 for identity, text in (("object", "Which object?"), ("location", "Which room is it in?"))]
    raw = {"disposition": "communicate", "reason_summary": "Resolve missing input.",
           "need_outcomes": {need.need_id: "covered"}, "activities": questions}
    validator = Draft202012Validator(wire)
    assert validator.is_valid({**raw, "message_count": "one", "activities": questions[:1]})
    assert not validator.is_valid({**raw, "message_count": "one"})
    assert validator.is_valid({**raw, "message_count": "several"})


def test_single_planner_terminal_result_counts_only_its_bound_observation():
    from agent.app.social_cognition import (
        _message_count_wire_schema, _planner_result_observation_notice, social_cognition_response_schema,
    )
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(need_id="need:report", kind="result", owner="planner",
                                   reference_id="plan:movement", source_goal_ids=["goal:1"])
    current = request(trigger="evidence", evidence_refs=["receipt:current"], communication_needs=[need],
                      source_refs=["receipt:current"], goal_ids=["goal:1"])
    current.context.update(terminal_status="cancelled", trusted_terminal_evidence=[
        {"evidence_id": "receipt:older", "status": "failed", "data": {"summary": "Unrelated cause."}},
        {"evidence_id": "receipt:current", "status": "cancelled", "data": {"summary": "Motion was cancelled."}},
    ])
    canonical = social_cognition_response_schema(current, [])
    assert _message_count_wire_schema(canonical, current) is not canonical
    notice = _planner_result_observation_notice(current)
    assert "Motion was cancelled." in notice
    assert "Unrelated cause." not in notice
    current.context["terminal_status"] = "completed"
    assert _message_count_wire_schema(canonical, current) is canonical


@pytest.mark.parametrize(("trigger", "kind", "owner"), [
    ("interpretation", "answer", "runtime"), ("work_state", "answer", "planner"),
    ("evidence", "answer", "planner"), ("evidence", "input", "planner"),
])
def test_reply_count_binds_the_chosen_length_without_dropping_independent_acts(trigger, kind, owner):
    from agent.app.social_cognition import _message_count_wire_schema
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(need_id="need:reply", owner=owner, kind=kind,
                                   reference_id="turn:1", source_goal_ids=["goal:1"])
    receipts = ["evidence:1"] if trigger == "evidence" else []
    current = request(trigger=trigger, source_refs=receipts or ["turn:1"], evidence_refs=receipts,
                      source_turn={"turn_id": "turn:1"}, communication_needs=[need])
    canonical = social_cognition_response_schema(current, [])
    wire = _message_count_wire_schema(canonical, current)
    assert "message_count" not in canonical["properties"]
    function = "ask" if kind == "input" else "respond"
    value = response(function="acknowledge" if trigger == "interpretation" else function,
                     addressed_need_ids=[need.need_id], evidence_refs=receipts)
    value.update(need_outcomes={need.need_id: "covered"}, message_count="one")
    validator = Draft202012Validator(wire)
    validator.validate(value)
    value["activities"].append({**value["activities"][0], "activity_id": "more", "text": "另外还有一条消息。"})
    assert not validator.is_valid(value)
    validator.validate({**value, "message_count": "several"})


def test_ingress_answer_has_the_exact_speaker_quote_while_deciding_a_new_fact():
    from agent.app.social_cognition import _social_output_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    need = SocialCommunicationNeed(need_id="n", owner="runtime", kind="answer", reference_id="turn:1")
    original = 'I work for "Star".\nWhere do you work?'
    current = _fact_turn().model_copy(update={
        "communication_needs": [need], "source_turn": {"turn_id": "turn:1", "original_text": original},
    })
    notice = _social_output_notice(current, counted=True, deep=False)
    assert notice.count(json.dumps(original, ensure_ascii=False)) == 1
    later = current.model_copy(update={"trigger": "work_state"})
    assert original.splitlines()[-1] not in _social_output_notice(later, counted=False, deep=False)


def test_ingress_one_message_can_cover_several_needs_and_a_single_personal_fact():
    from agent.app.social_cognition import _message_count_wire_schema, social_cognition_response_schema
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    needs = [SocialCommunicationNeed(
        need_id=f"answer:{index}", owner="runtime", kind="answer", reference_id="turn:1",
    ) for index in range(3)]
    current = _fact_turn().model_copy(update={"communication_needs": needs})
    canonical = social_cognition_response_schema(current, [])
    wire = _message_count_wire_schema(canonical, current)
    for branch in wire["oneOf"]:
        fields = list(branch["properties"])
        assert fields.index("personal_fact") < fields.index("activities")
    ids = [need.need_id for need in needs]
    raw = response(function="acknowledge", addressed_need_ids=ids, source_responsibility_refs=["r1"],
                   source_goal_ids=[], text="明白啦。")
    raw.update(need_outcomes=dict.fromkeys(ids, "covered"), message_count="one", personal_fact={
        "stated": True, "key": "workplace", "text": "The speaker works in Shanghai.",
        "source_responsibility_refs": ["r1"],
    })
    validator = Draft202012Validator(wire)
    validator.validate(raw)
    raw["activities"].append({**raw["activities"][0], "activity_id": "second", "text": "还有一件事。"})
    assert not validator.is_valid(raw)
    validator.validate({**raw, "message_count": "several"})
    del raw["need_outcomes"][ids[-1]]
    assert not validator.is_valid({**raw, "message_count": "several"})
    for trigger in ("work_state", "evidence"):
        later = current.model_copy(update={"trigger": trigger})
        schema = social_cognition_response_schema(later, [])
        assert _message_count_wire_schema(schema, later) is schema


@pytest.mark.parametrize("operation", ["none", "store", "correct", "withdraw"])
def test_ingress_fact_choices_round_trip_without_weakening_source_checks(operation):
    from agent.app.social_cognition import _fact_decision_schema, _restore_fact_decision
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.social_cognition import SocialPersonalFact

    entry = dict(id="record:1", kind="fact", relation="self_fact", scope="profile", updated_ms=12,
                 disclosure_scope="shared_with_audience", subject_refs=["person:1"],
                 source_person_refs=["person:1"], audience_refs=["person:1"])
    words = {
        "store": "My cat's name is Sam.", "correct": "Please use my new name, Sam.",
        "withdraw": "Please forget my name.", "none": "Do you remember my name?",
    }[operation]
    current = request(trigger="interpretation", source_turn={"turn_id": "turn:1", "original_text": words},
                      responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=words, confidence=1.0)],
                      context={"session_memory": {"active_memory": {"entries": [entry]}}})
    canonical = social_cognition_response_schema(current, [])
    wire = _fact_decision_schema(canonical, current)
    original = canonical["properties"]["personal_fact"]
    validator = Draft202012Validator(wire["properties"]["personal_fact"])
    fact = {"operation": operation}
    if operation != "none":
        fact.update(source_responsibility_refs=["r1"])
    if operation == "store":
        fact.update(key="cat_name", text=words)
    if operation in {"correct", "withdraw"}:
        fact.update(target_id=entry["id"], source_quote=words)
        if operation == "correct":
            fact.update(text="Sam")
        assert not validator.is_valid({**fact, "target_id": "unrelated"})
        assert not validator.is_valid({k: v for k, v in fact.items() if k != "source_quote"})
    if operation == "withdraw":
        assert not validator.is_valid({**fact, "text": "old"})
    validator.validate(fact)
    for branch in wire["oneOf"]:
        decision = branch["properties"]["disposition"]["const"]
        assert Draft202012Validator(branch["properties"]["personal_fact"]).is_valid(fact) == (
            decision != "deliberate" or operation == "none")
    _restore_fact_decision({"personal_fact": fact})
    Draft202012Validator(original).validate(fact)
    result = SocialPersonalFact.model_validate(fact)
    assert result.stated == (operation in {"correct", "store"})
    assert result.update == (operation if operation in {"withdraw", "correct"} else None)
    result.validate_source(current)
    if result.update == "correct":
        rewritten = result.model_copy(update={"text": "The user's name is Sam."})
        with pytest.raises(ValueError, match="exact current words"):
            rewritten.validate_source(current)
        for short in ("林", "小宁", "Jo"):
            quote = f"以后请叫我{short}。"
            change = dict(fact, text=short, source_quote=quote)
            validator.validate({k: v for k, v in change.items() if k not in {"stated", "update"}}
                               | {"operation": "correct"})
            Draft202012Validator(original).validate(change)
            turn = current.model_copy(update={"source_turn": {"original_text": quote}})
            SocialPersonalFact.model_validate(change).validate_source(turn)
            with pytest.raises(ValueError, match="exact current words"):
                SocialPersonalFact.model_validate(dict(change, text=short + " ")).validate_source(turn)
            with pytest.raises(ValueError):
                SocialPersonalFact.model_validate(dict(change, text=""))
    if operation == "store":
        with pytest.raises(ValueError):
            SocialPersonalFact.model_validate(dict(fact, text="Jo"))
    if result.update:
        with pytest.raises(ValueError, match="exact current words"):
            result.validate_source(current.model_copy(update={"source_turn": {"original_text": "A different turn."}}))
    entry["audience_refs"] = ["person:2"]
    assert _fact_decision_schema(canonical, current) is canonical


@pytest.mark.asyncio
async def test_resolver_validates_fact_selection_before_restoring_the_original_dto():
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal

    words = "Please stop keeping that fact about my library card."
    entry = dict(id="record:1", kind="fact", relation="self_fact", scope="profile", updated_ms=12,
                 disclosure_scope="shared_with_audience", subject_refs=["person:1"],
                 source_person_refs=["person:1"], audience_refs=["person:1"])
    current = request(trigger="interpretation", source_turn={"turn_id": "turn:1", "original_text": words},
                      responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=words, confidence=1.0)],
                      context={"work_decision_pending": True, "session_memory": {"active_memory": {"entries": [entry]}}})
    raw = response(function="acknowledge", text="Understood.", truth_stage="pre_evidence",
                   progress_kind="think", source_goal_ids=[], source_responsibility_refs=["r1"])
    raw["personal_fact"] = {"operation": "withdraw", "target_id": "record:1", "source_quote": words,
                            "source_responsibility_refs": ["r1"]}
    model = Model(raw)
    resolver = SocialCognitionResolver(model, Catalog(), num_ctx=65536)
    result = await resolver.resolve(current)
    assert len(model.calls) == result.model_call_count == 1
    assert result.personal_fact.update == "withdraw" and result.personal_fact.stated is False
    assert "operation" not in result.personal_fact.model_dump()
    raw["personal_fact"]["text"] = "Do not retain old content."
    with pytest.raises(ValueError, match="raw Schema rejected"):
        await resolver.resolve(current)
    assert len(model.calls) == 2


def test_single_message_guidance_distinguishes_failed_work_and_joint_ingress_from_planner_proposals():
    from agent.app.social_cognition import _social_output_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    result = SocialCommunicationNeed(
        need_id="failed", kind="result", owner="runtime", reference_id="work:1", facts={"status": "failed"},
    )
    answer = SocialCommunicationNeed(need_id="answer", kind="answer", owner="runtime", reference_id="turn:1")
    cases = [
        ("work_state", [result], True),
        ("work_state", [result.model_copy(update={"facts": {"status": "completed"}})], False),
        ("interpretation", [answer, answer.model_copy(update={"need_id": "second"})], True),
        ("interpretation", [answer], False),
    ]
    for trigger, needs, multiple in cases:
        notice = _social_output_notice(request(trigger=trigger, communication_needs=needs), counted=False, deep=False)
        assert ("Each message occurs exactly once" in notice) == multiple


def test_work_reply_protects_withdrawn_content_only_with_a_projected_personal_event():
    from agent.app.social_cognition import _social_output_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    answer = SocialCommunicationNeed(need_id="info", kind="answer", owner="planner", reference_id="plan:1")
    note = {"kind": "note", "relation": "self_fact", "update_kind": "withdraw", "source_sids": ["s1"]}
    for entry, protect in (
        (note, True), ({**note, "relation": "other"}, False), ({**note, "kind": "fact"}, False),
        ({"kind": "note", "relation": "self_fact", "text": "withdraw"}, False),
        ({"kind": "fact", "relation": "self_fact", "update_kind": "correct"}, False),
    ):
        current = request(
            trigger="work_state", communication_needs=[answer],
            context={"session_id": "s1", "session_memory": {"active_memory": {"entries": [entry]}}},
        )
        notice = _social_output_notice(current, counted=False, deep=False)
        assert ("A withdrawal note" in notice) is protect
        if protect:
            assert "without naming" in notice
            current.context["session_id"] = "s2"
            later = _social_output_notice(current, counted=False, deep=False)
            assert "BOTH facts" in later


def test_optional_help_guidance_preserves_action_and_memory_boundaries():
    from agent.app.social_cognition import _social_output_notice
    from shared.chromie_contracts.plan import SocialCommunicationNeed

    answer = SocialCommunicationNeed(
        need_id="info", kind="answer", owner="planner", reference_id="plan:1", facts={"role": "complete_response"},
    )
    for steps, sources, expected in (([], [], True), ([{"id": "move"}], [], False), ([], ["memory1"], False)):
        need = answer.model_copy(update={"facts": {**answer.facts, "context_source_ids": sources}})
        current = request(communication_needs=[need], context={"source_canonical_plan": {"steps": steps}})
        notice = _social_output_notice(current, counted=True, deep=False)
        assert ("Do not diagnose" in notice) == expected
