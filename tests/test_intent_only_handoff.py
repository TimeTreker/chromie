"""Owner-authorized intent/realization boundary, including the reported episode."""
import json
import copy

import pytest
from jsonschema import Draft202012Validator

from agent.app.cognitive_core.user_meaning_interpreter.model_interpreter import (
    UserMeaningInterpreter,
    _source_tokens,
)
from agent.app.cognitive_core.user_meaning_interpreter.schema import UserMeaningInterpretationRequest
from agent.app.capabilities.catalog import CatalogCapability
from agent.app.planner import PlannerResolver
from agent.app.planner_context import NO_SUPPORTING_RECORD, fast_capability_context
from agent.app.goal_association import GoalAssociationResolver
from orchestrator.runtime.cognitive_runtime import GoalDrivenRuntimeCoordinator
from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
from shared.chromie_contracts.plan import (
    FastPlannerStreamFailure, FastPlannerStreamTerminal,
)
from benchmarks.datasets.fast_planner_daily_life.qualification import declared_ability_needs, declared_activity_count, declared_ability_needs_text
from orchestrator.runtime import planner_advance_projection


EPISODES = [
    "walk ahead at 0.2 speed for 10 seconds and then nod your head twice, then turn left",
    "以0.2的速度向前走10秒，然后点头两次，再向左转",
    "Walk for ten seconds while singing, then look at me",
    "一边向前走一边唱歌，然后看着我",
    "Will it rain in Chongqing tomorrow morning?",
    "重庆明天早上会下雨吗？",
]



def source_span(text, excerpt):
    normalized = " ".join(str(text).strip().split())
    start = normalized.index(excerpt)
    end = start + len(excerpt)
    tokens = _source_tokens(normalized)
    covered = [item for item in tokens if item["start"] < end and item["end"] > start]
    assert covered and covered[0]["start"] == start and covered[-1]["end"] == end
    return {
        "source_start_token_ref": covered[0]["ref"],
        "source_end_token_ref": covered[-1]["ref"],
    }


def outcome_span(span, ref):
    """An outcome span in its Responsibility's token namespace ("r1.t0", ...)."""
    return {key: f"{ref}.{value}" for key, value in span.items()}


def source_spans(text, values):
    return {name: source_span(text, excerpt) for name, excerpt in values.items()}

def intent_result(text):
    tokens = _source_tokens(text)
    return {
        "confidence": 1.0,
        "responsibilities": [{
            "local_ref": "r1", "outcome": text, "confidence": 1.0,
             "value_review": False,
            "source_evidence": {
                "source_start_token_ref": tokens[0]["ref"],
                "source_end_token_ref": tokens[-1]["ref"],
            },
        }],
        "cognitive_requests": [
            {"authority": "goal_association", "responsibility_refs": ["r1"]},
            {"authority": "planner", "responsibility_refs": ["r1"]},
        ],
        "meaning_uncertainties": [],
    }


@pytest.mark.parametrize("text", EPISODES)
def test_complete_intent_needs_no_capability_fields(text):
    request = UserMeaningInterpretationRequest(text=text)
    schema = UserMeaningInterpreter._user_meaning_interpretation_response_schema(admitted_turn=text)
    result = intent_result(text)
    Draft202012Validator(schema).validate(_counted(result))
    decision = UserMeaningInterpreter._validate_interpretation_content(
        request, json.dumps(result), response_schema=schema,
    )
    assert decision.responsibilities[0].outcome == text
    assert not decision.responsibilities[0].bindings
    assert not decision.meaning_uncertainties


@pytest.mark.parametrize("value_review", [True, False, None])
def test_umi_speech_states_value_review(value_review):
    """Owner choice B (2026-10-12): UMI records whether requested speech would deceive."""
    text = "Tell my teacher I was ill."
    request = UserMeaningInterpretationRequest(text=text)
    schema = UserMeaningInterpreter._user_meaning_interpretation_response_schema(admitted_turn=text)
    result = intent_result(text)
    item = result["responsibilities"][0]
    if value_review is None:
        item.pop("value_review")
    else:
        item["value_review"] = value_review
    assert Draft202012Validator(schema).is_valid(_counted(result)) is (value_review is not None)
    if value_review is None:
        with pytest.raises(ValueError, match="value_review"):
            UserMeaningInterpreter._validate_interpretation_content(request, json.dumps(result), response_schema=schema)
        return
    decision = UserMeaningInterpreter._validate_interpretation_content(request, json.dumps(result), response_schema=schema)
    assert decision.responsibilities[0].value_review is value_review


@pytest.mark.parametrize("name,value", [
    ("binding_items", {"duration": "10 seconds"}),
    ("bindings", {}),
    ("bindings", {"count": 2}),
    ("bindings", {"source_location": "front table"}),
    ("bindings", {"capability_id": "test.walk"}),
    ("capability_id", "test.walk"),
    ("relationship", "new"),
    ("target_goal_ids", []),
])
def test_gi_rejects_downstream_authorship(name, value):
    text = EPISODES[0]
    result = intent_result(text)
    result["responsibilities"][0][name] = value
    with pytest.raises(ValueError):
        UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text=text), json.dumps(result),
        )


class Catalog:
    def __init__(self, entries):
        self.entries = entries

    async def prompt_entries(self, *, scope, refresh=False):
        return [item for item in self.entries if scope != "common" or item.prompt_tier == "common"]


@pytest.mark.asyncio
async def test_fast_library_index_excludes_provider_catalog_introspection_capabilities():
    action = CatalogCapability(
        capability_id="soridormi.turn_in_place", agent_id="capability_agent",
        description="Turn left or right", input_schema={
            "type": "object", "properties": {"direction": {"type": "string", "enum": ["left", "right"]}},
            "required": ["direction"], "additionalProperties": False,
        }, interaction_executable=True, prompt_tier="common", can_run_parallel=False,
        effects=["physical_motion"], hints={"semantic_type": "body_action"},
    )
    hidden_ids = [
        "soridormi.activity.get_capabilities",
        "soridormi.skill.list",
        "soridormi.skill.create_plan",
        "soridormi.skill.execute_plan",
        "soridormi.activity.compile",
        "soridormi.activity.execute",
        "soridormi.activity.status",
        "soridormi.motion.create_plan",
        "soridormi.motion.execute_plan",
    ]
    provider_internal = [
        CatalogCapability(
            capability_id=capability_id, agent_id="capability_agent",
            description="Provider-internal catalog or realization operation", input_schema={
                "type": "object", "properties": {}, "additionalProperties": False,
            }, interaction_executable=True, prompt_tier="rare", can_run_parallel=True,
            effects=["planning_only"], hints={"semantic_type": "provider_internal"},
        )
        for capability_id in hidden_ids
    ]
    current, common, entries = await fast_capability_context(
        Catalog([action, *provider_internal]), request_for("turn left"),
    )
    assert [item.capability_id for item in common] == ["soridormi.turn_in_place"]
    assert [item.capability_id for item in entries] == ["soridormi.turn_in_place"]
    assert [item["capability_id"] for item in current.context["capability_index"]] == [
        "soridormi.turn_in_place"
    ]


class Model:
    def __init__(self, replies):
        self.replies = list(replies)
        self.packets = []

    async def generate_stream(self, prompt, **kwargs):
        self.packets.append((str(prompt), kwargs))
        yield json.dumps(declared_ability_needs(self.replies.pop(0), kwargs.get("response_format")))

    async def generate(self, prompt, **kwargs):
        self.packets.append((str(prompt), kwargs))
        return declared_ability_needs(self.replies.pop(0), kwargs.get("response_format"))


def request_for(text):
    decision = UserMeaningInterpreter._validate_interpretation_content(
        UserMeaningInterpretationRequest(text=text), json.dumps(intent_result(text)),
    )
    return CognitiveWorkRequest(sid="intent-handoff", text=text,
        responsibilities=decision.responsibilities, interpretation_confidence=1.0)


def capability(name, properties, *, tier="common"):
    return CatalogCapability(
        capability_id="test." + name, agent_id="test", description=name,
        input_schema={"type": "object", "properties": properties,
                      "required": list(properties), "additionalProperties": False},
        interaction_executable=True, prompt_tier=tier, can_run_parallel=False,
        effects=["physical_motion"], hints={"semantic_type":"body_action"},
        parallel_metadata_declared=True,
    )


def work(activities):
    return {"responsibility_decisions": {"r1": {"decision": "work", "missing": []}},
        "disposition": "execute", "coverage": "complete",
        "covered_responsibility_refs": ["r1"], "activities": activities, "confidence": 1.0, "unresolved": [],
        "reason_summary": "Complete requested activities in source order."}


def host_work(activities):
    """The Host-side advance: Responsibility decisions are model output, not advance fields."""
    return {key: value for key, value in work(activities).items() if key != "responsibility_decisions"}


def _counted(payload):
    """A streamed Work output states its Activity count before the Activities (2026-10-14).

    Each work, clarify or unavailable decision also states whether the needed abilities
    fit (2026-10-23), false exactly for unavailable.
    """
    if isinstance(payload, dict) and "activities" in payload:
        payload = {"plan_relation": "exact", **payload}
    if isinstance(payload, dict) and isinstance(payload.get("responsibility_decisions"), dict):
        payload = {**payload, "responsibility_decisions": {
            ref: ({"needed_abilities_fit": item["decision"] != "unavailable", **item}
                  if isinstance(item, dict) and item.get("decision") in {"work", "clarify", "unavailable"}
                  and "needed_abilities_fit" not in item else item)
            for ref, item in payload["responsibility_decisions"].items()}}
    return declared_activity_count(payload, {"properties": {"activity_count": {}}})


def need(text, closest="none", fits=False, does="No loaded Capability realizes it."):
    return {"need": text, "closest_loaded": closest, "closest_loaded_does": does, "fits": fits}


def limitation_outcome(reason):
    return {"disposition": "unavailable", "coverage": "uncertain", "covered_responsibility_refs": ["r1"],
        "activities": [{"role": "unavailable", "activity_id": "limit", "source_responsibility_refs": ["r1"],
                        "missing": [reason]}],
        "confidence": 0.5, "unresolved": ["r1"], "reason_summary": reason}


def need_first_shapes(schema):
    return [shape for shape in (schema, *schema.get("oneOf", []), *schema.get("anyOf", []))
            if isinstance(shape, dict) and "properties" in shape]


def activity(name, args, sources):
    return {"role": "capability", "activity_id": name, "capability_id": "test." + name,
        "args": args, "argument_sources": sources, "depends_on": [],
        "source_responsibility_refs": ["r1"]}


@pytest.mark.asyncio
@pytest.mark.parametrize("padded", [False, True])
async def test_completion_report_follows_its_only_declared_effect(padded):
    request = request_for("Wave and let me know when you are done.")
    entries = [capability(name, {}) for name in ("wave", "stand")]
    report = {"role": "complete_response", "activity_id": "report",
              "source_responsibility_refs": ["r1"], "timing": "ordered_with_work",
              "rationale": "Report completion only after the wave."}
    steps = [activity("wave", {}, {}), report]
    if padded:
        steps.append(activity("stand", {}, {}))
    model = Model([{"ability_needs": [need("wave", "test.wave", True, "Wave a hand.")],
                    **work(steps)}])
    frames = [frame async for frame in PlannerResolver(model, Catalog(entries)).stream_advance(request)]
    assert len(model.packets) == len(frames) == 1
    prompt, _ = model.packets[0]
    reminder = prompt.split("Trusted source facts JSON:", 1)[1]
    outcome = reminder.split("Current assignment (quoted outcome): ", 1)[1].splitlines()[0]
    assert json.loads(outcome) == request.responsibilities[0].outcome
    if padded:
        assert isinstance(frames[0], FastPlannerStreamFailure)
        assert "test.stand" in str(frames[0])
    else:
        assert isinstance(frames[0], FastPlannerStreamTerminal)
        wave, completion = frames[0].advance.activities
        assert wave.capability_id == "test.wave"
        assert completion.role == "complete_response" and completion.timing == "sequential"


@pytest.mark.asyncio
async def test_compound_intent_becomes_three_grounded_activities_and_one_goal():
    request = request_for(EPISODES[0])
    entries = [
        capability("walk", {"speed": {"type": "number"}, "duration_s": {"type": "number"}}),
        capability("nod", {"count": {"type": "integer"}}),
        capability("turn", {"direction": {"type": "string"}}),
    ]
    activities = [
        activity("walk", {"speed": .2, "duration_s": 10}, source_spans(EPISODES[0], {"speed": "0.2 speed", "duration_s": "10 seconds"})),
        activity("nod", {"count": 2}, source_spans(EPISODES[0], {"count": "twice"})),
        activity("turn", {"direction": "left"}, source_spans(EPISODES[0], {"direction": "left"})),
    ]
    frames = [frame async for frame in PlannerResolver(Model([work(activities)]), Catalog(entries)).stream_advance(request)]
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    ga_reply = {"new_goals": [{"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []}], "cognitive_requests": [],
                "referent_updates": [], "resolved_references": [], "confidence": 1.0,
                "reason_summary": "New intent."}
    ga = Model([ga_reply])
    association = await GoalAssociationResolver(ga).resolve(request)
    Draft202012Validator(ga.packets[0][1]["response_format"]).validate(_counted(ga_reply))
    assert len(association.new_goals) == 1
    assert association.new_goals[0].description == EPISODES[0]
    assert "output_mode" not in association.new_goals[0].metadata
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=frames[0].advance, association=association, user_text=request.text,
    )
    assert [step.capability_id for step in plan.steps] == ["test.walk", "test.nod", "test.turn"]
    assert all(step.timing == "sequential" for step in plan.steps)
    assert [item.source_quote for item in plan.parameter_resolutions] == ["0.2 speed", "10 seconds", "twice", "left"]
    assert all(item.source_goal_ids == [association.new_goals[0].goal_id] for item in plan.parameter_resolutions)




@pytest.mark.asyncio
async def test_provider_resource_contract_materializes_information_acquisition_purpose():
    text = "Check the weather in Chongqing today."
    result = intent_result(text)
    result["responsibilities"][0]["outcome"] = "Provide today's weather for Chongqing."
    decision = UserMeaningInterpreter._validate_interpretation_content(
        UserMeaningInterpretationRequest(text=text), json.dumps(result),
    )
    request = CognitiveWorkRequest(
        sid="weather-acquisition-purpose",
        text=text,
        responsibilities=decision.responsibilities,
        interpretation_confidence=1.0,
    )
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup",
        agent_id="chromie.weather",
        description="Retrieve current weather or forecast data for a named place.",
        input_schema={
            "type": "object",
            "properties": {"location": {"type": "string"}},
            "required": ["location"],
            "additionalProperties": False,
        },
        interaction_executable=True,
        prompt_tier="common",
        can_run_parallel=True,
        side_effect_free=True,
        effects=["read_only", "external_read", "weather_lookup"],
        hints={
            "semantic_scope": {
                "responsibility_type": "acquire_and_deliver_resource",
                "resource_kinds": ["information"],
            },
            "resource_contract": {
                "provider_role": "acquire_information",
                "plan_requires": [],
                "plan_provides": ["resource_acquired"],
                "final_delivery_owner": "planner_communicative_activity",
            },
        },
        parallel_metadata_declared=True,
    )
    raw = work([{
        "role": "capability",
        "activity_id": "weather-read",
        "capability_id": "chromie.weather.lookup",
        "args": {"location": "Chongqing"},
        # A required free-text input cites its span even when copied literally.
        "argument_sources": {"location": {"source_start_token_ref": "t4",
                                          "source_end_token_ref": "t4"}},
        "depends_on": [],
        "source_responsibility_refs": ["r1"],
        "reason_summary": "Acquire fresh weather Evidence before answering.",
    }])
    frames = [
        frame async for frame in PlannerResolver(Model([raw]), Catalog([weather])).stream_advance(request)
    ]
    assert isinstance(frames[0], FastPlannerStreamTerminal), frames[0]
    activity = frames[0].advance.activities[0]
    assert activity.step_purpose == "acquire_information"
    assert activity.expected_outcome


@pytest.mark.asyncio
@pytest.mark.parametrize("sources, accepted", [
    ({}, False),
    ({"location": {"source_start_token_ref": "t2", "source_end_token_ref": "t3"}}, True),
])
async def test_translated_required_location_must_cite_its_source_span(sources, accepted):
    # Retained live turn (2026-10-08): "今天北京下雨了没有？" planned location
    # "Beijing" without a span; the decoder admitted it and Host rejected it later.
    text = "今天北京下雨了没有？"
    result = intent_result(text)
    result["responsibilities"][0]["outcome"] = "告诉用户北京今天有没有下雨"
    decision = UserMeaningInterpreter._validate_interpretation_content(
        UserMeaningInterpretationRequest(text=text), json.dumps(result, ensure_ascii=False),
    )
    request = CognitiveWorkRequest(sid="weather-location-span", text=text,
        responsibilities=decision.responsibilities, interpretation_confidence=1.0)
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather",
        description="Retrieve current weather or forecast data for a named place.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}},
                      "required": ["location"], "additionalProperties": False},
        interaction_executable=True, prompt_tier="common", can_run_parallel=True,
        side_effect_free=True, effects=["read_only", "external_read", "weather_lookup"],
        hints={"semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                  "resource_kinds": ["information"]},
               "resource_contract": {"provider_role": "acquire_information", "plan_requires": [],
                                     "plan_provides": ["resource_acquired"],
                                     "final_delivery_owner": "planner_communicative_activity"}},
        parallel_metadata_declared=True,
    )
    raw = work([{"role": "capability", "activity_id": "weather-read",
                 "capability_id": "chromie.weather.lookup", "args": {"location": "Beijing"},
                 "argument_sources": sources, "depends_on": [],
                 "source_responsibility_refs": ["r1"],
                 "reason_summary": "Acquire fresh weather Evidence before answering."}])
    model = Model([raw])
    frames = [frame async for frame in
              PlannerResolver(model, Catalog([weather])).stream_advance(request)]
    assert isinstance(frames[0], FastPlannerStreamTerminal) is accepted, frames[0]
    # The constrained decoder itself must exclude the unspanned value, not only Host.
    decoder_schema = model.packets[0][1]["response_format"]
    errors = list(Draft202012Validator(decoder_schema).iter_errors(declared_ability_needs(raw, decoder_schema)))
    assert (not errors) is accepted, errors[:1]

@pytest.mark.asyncio
@pytest.mark.parametrize("fault", [None, "no_match", "unloaded_cite", "second_unmet", "invented_quote"])
async def test_unmet_need_searches_library_then_plans_once(fault):
    request = request_for("turn left by 45 degrees")
    entry = capability("turn", {"rotation_degrees": {"type": "number", "maximum": 90}}, tier="rare")
    first = {"ability_needs": [need("turn the body in place by an angle")],
             **limitation_outcome("No loaded Capability turns the body.")}
    final = work([activity("turn", {"rotation_degrees": 45}, source_spans("turn left by 45 degrees", {"rotation_degrees": "45 degrees"}))])
    if fault == "no_match":
        first["ability_needs"] = [need("open the kitchen window")]
    elif fault == "unloaded_cite":
        first["ability_needs"] = [need("turn the body in place by an angle", "test.turn", True, "Turn in place.")]
    elif fault == "second_unmet":
        final = {"ability_needs": [need("turn the body in place by an angle")],
                 **limitation_outcome("Still no fitting Capability.")}
    elif fault == "invented_quote":
        final["activities"][0]["argument_sources"]["rotation_degrees"] = {"source_start_token_ref": "t999", "source_end_token_ref": "t999"}
    model = Model([first, final])
    frames = [frame async for frame in PlannerResolver(model, Catalog([entry])).stream_advance(request)]
    first_schema = model.packets[0][1]["response_format"]
    for shape in need_first_shapes(first_schema):
        assert next(iter(shape["properties"])) == "ability_needs"
        needs = shape["properties"]["ability_needs"]
        if "$ref" in needs:
            assert first_schema["$defs"][needs["$ref"].rsplit("/", 1)[1]]["items"]["properties"]["closest_loaded"]["enum"] == ["none"]
        else:
            assert shape["properties"]["disposition"]["enum"] == ["respond"]
            validator = Draft202012Validator(needs)
            assert validator.is_valid([])
            assert not validator.is_valid([need("perform the requested effect")])
    assert "test.turn" in model.packets[0][0]
    assert "rotation_degrees" not in model.packets[0][0]
    if fault in {"no_match", "unloaded_cite"}:
        assert len(model.packets) == 1
        if fault == "no_match":
            assert isinstance(frames[0], FastPlannerStreamTerminal)
            assert frames[0].advance.disposition == "unavailable"
            assert frames[0].advance.metadata["capability_detail_lookups"] == 0
        else:
            assert isinstance(frames[0], FastPlannerStreamFailure)
        return
    assert len(model.packets) == 2
    assert "rotation_degrees" in model.packets[1][0]
    assert request.text in model.packets[1][0]
    if fault == "invented_quote":
        assert isinstance(frames[0], FastPlannerStreamFailure)
        return
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    metadata = frames[0].advance.metadata
    assert metadata["semantic_result_call_count"] == 1
    assert metadata["capability_detail_lookups"] == 1
    assert metadata["ability_need_search"] == {"unmet_needs": ["turn the body in place by an angle"],
                                              "loaded_capability_ids": ["test.turn"]}
    if fault == "second_unmet":
        assert frames[0].advance.disposition == "unavailable"
    else:
        assert frames[0].advance.activities[0].capability_id == "test.turn"


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["nod your head twice", "点头两次"])
async def test_body_intent_cannot_be_completed_by_a_zero_work_response(text):
    reply = work([{"role": "complete_response", "activity_id": "reply",
                   "source_responsibility_refs": ["r1"], "timing": "parallel",
                   "rationale": "The response completes the task."}])
    reply["disposition"] = "respond"
    model = Model([reply])
    frames = [frame async for frame in PlannerResolver(model, Catalog([])).stream_advance(request_for(text))]
    assert len(frames) == 1
    assert isinstance(frames[0], FastPlannerStreamFailure)
    assert len(model.packets) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("name,value", [
    ("output_mode", "speech"), ("bindings", []), ("resource_kind", "physical_object"),
    ("resource_responsibility", {}), ("description", "Only reply"),
])
async def test_ga_cannot_reauthor_intent_or_execution_fields(name, value):
    candidate = {"source_responsibility_refs": ["r1"], "related_goal_ids": [],
                 "supersedes_goal_ids": [], name: value}
    model = Model([{"decision": "create_goals", "new_goals": [candidate],
                   "referent_updates": [], "resolved_references": [],
                   "confidence": 1.0, "reason_summary": "A new goal."}])
    result = await GoalAssociationResolver(model).resolve(request_for("nod your head twice"))
    assert result.resolution_status == "fail_closed"
    assert not result.new_goals
    assert len(model.packets) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", [None, "foreign_quote", "wrong_instant", "missing_zone", "invalid_date", "missing_clock"])
async def test_planner_owns_new_future_readiness_without_gi_time_fields(fault):
    from pathlib import Path
    from datetime import datetime
    due = "2099-09-04T19:00:00+08:00"
    text = "Nod twice at " + due
    request = request_for(text)
    ga_reply = {"new_goals": [{"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []}], "cognitive_requests": [],
                "confidence": 1.0, "referent_updates": [], "resolved_references": [],
                "reason_summary": "New intent."}
    ga = Model([ga_reply])
    association = await GoalAssociationResolver(ga).resolve(request)
    Draft202012Validator(ga.packets[0][1]["response_format"]).validate(_counted(ga_reply))
    assert association.resolution_status == "resolved", association.metadata
    goal_id = association.new_goals[0].goal_id
    assert not association.new_goals[0].object.get("bindings")
    request.context["goal_association_resolution"] = association.model_dump(mode="json")
    raw = json.loads((Path(__file__).resolve().parents[1] / "benchmarks/integration/scenarios/workflow-delayed.json").read_text())["model_steps"][2]["response"]
    raw = json.loads(json.dumps(raw).replace("${goal}", goal_id))
    raw.pop("goal_satisfaction", None)  # Retired from the stored reply: Host folds it from the per-Goal judgment.
    condition = raw["time_conditions"][0]
    condition["source_quote"] = due
    condition["due_at_ms"] = int(datetime.fromisoformat(due).timestamp() * 1000)
    if fault == "foreign_quote":
        condition["source_quote"] = "at midnight"
    elif fault == "wrong_instant":
        condition["due_at_ms"] += 1000
    elif fault == "missing_zone":
        condition["source_quote"] = due[:19]
    elif fault == "invalid_date":
        condition["source_quote"] = "2099-02-30T19:00:00+08:00"
    elif fault == "missing_clock":
        condition["source_quote"] = "Nod twice"
    model = Model([raw])
    plan = await PlannerResolver(model, Catalog([])).resolve(request)
    assert not plan.steps
    assert len(model.packets) == 1
    if fault:
        assert plan.metadata.get("failure_class"), plan.model_dump()
    else:
        assert plan.disposition == "respond", plan.model_dump()
        assert not plan.metadata.get("failure_class"), plan.model_dump()
        assert plan.time_conditions[0].source_quote == due
        assert plan.goal_outcomes[0].satisfaction.unmet_goal_ids == [goal_id]
        schema = model.packets[0][1]["response_format"]
        Draft202012Validator(schema).validate(declared_ability_needs(raw, schema))


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", [None, "early_work", "false_fulfillment", "foreign_quote", "duplicate_timer"])
async def test_new_future_goal_preserves_independent_ready_work(fault, tmp_path):
    from pathlib import Path
    from agent.app.planner_model_contract import PlannerModelOutput

    due = "2099-09-04T19:00:00+08:00"
    request = request_for("Nod twice at " + due)
    request.responsibilities.append(request_for("Blink three times now").responsibilities[0].model_copy(
        update={"local_ref": "r2"}))
    request.text += "; blink three times now"
    ga_reply = {"new_goals": [{"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []}, {"source_responsibility_refs": ["r2"], "related_goal_ids": [], "supersedes_goal_ids": []}], "cognitive_requests": [],
                "confidence": 1.0, "referent_updates": [], "resolved_references": [],
                "reason_summary": "Two independent intentions."}
    ga = Model([ga_reply])
    association = await GoalAssociationResolver(ga).resolve(request)
    Draft202012Validator(ga.packets[0][1]["response_format"]).validate(_counted(ga_reply))
    assert association.resolution_status == "resolved", association.metadata
    request.context["goal_association_resolution"] = association.model_dump(mode="json")
    future, ready = [goal.goal_id for goal in association.new_goals]
    raw = json.loads((Path(__file__).resolve().parents[1] / "benchmarks/integration/scenarios/workflow-delayed.json").read_text())["model_steps"][2]["response"]
    raw = json.loads(json.dumps(raw).replace("${goal}", future))
    raw.pop("ability_needs", None)  # The resolver removes the need-first prefix before DTO validation.
    raw.pop("goal_satisfaction", None)  # Retired from the stored reply: Host folds it from the per-Goal judgment.
    raw.update(disposition="mixed", steps=[{"step_id": "blink-now", "capability_id": "test.blink",
        "args": {"count": 3}, "depends_on": [], "source_goal_ids": [ready]}])
    raw["parameter_resolutions"] = [{"step_id": "blink-now", "parameter": "count",
        "strategy": "semantic_realization", "value": 3, "source_quote": "three times",
        "source_goal_ids": [ready], "confidence": 1.0, "blocking": False}]
    raw["time_conditions"][0]["source_quote"] = due
    raw["goal_outcomes"][ready] = {"disposition": "execute", "coverage": "complete", "step_ids": ["blink-now"],
        "satisfaction": {"score": 1.0, "status": "exact", "satisfied_goal_ids": [ready],
                         "unmet_goal_ids": [], "unmet_requirements": [], "rationale": "Immediate action."}}
    if fault == "early_work":
        raw["steps"][0]["source_goal_ids"].append(future)
    elif fault == "false_fulfillment":
        raw["goal_outcomes"][future]["satisfaction"].update(score=1.0, status="exact",
            satisfied_goal_ids=[future], unmet_goal_ids=[], unmet_requirements=[])
    elif fault == "foreign_quote":
        raw["time_conditions"][0]["source_quote"] = "at midnight"
    elif fault == "duplicate_timer":
        raw["time_conditions"].append(copy.deepcopy(raw["time_conditions"][0]))
    raw = PlannerModelOutput.model_validate(raw).model_dump(mode="json")
    model = Model([raw])
    plan = await PlannerResolver(model, Catalog([capability("blink", {"count": {"type": "integer", "minimum": 1}})])).resolve(request)
    assert len(model.packets) == 1
    if fault:
        assert not plan.steps and plan.metadata.get("failure_class"), plan.model_dump()
    else:
        schema = model.packets[0][1]["response_format"]
        Draft202012Validator(schema).validate(declared_ability_needs(raw, schema))
        assert plan.disposition == "mixed", plan.model_dump()
        assert [step.source_goal_ids for step in plan.steps] == [[ready]]
        assert [condition.goal_id for condition in plan.time_conditions] == [future]
        assert plan.goal_outcomes[0].satisfaction.unmet_goal_ids == [future]
        from orchestrator.runtime.capability_runtime import CapabilityDefinition
        from orchestrator.runtime.builtin_capability_providers import (
            MockCapabilityProvider,
            LocalSpeechCapabilityProvider,
            local_speech_definition,
        )
        from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
        from orchestrator.runtime.conversation_state import ConversationStateManager
        from tests.cognitive_runtime_test_support import FakeRuntime
        from tests.capability_runtime_test_support import submit_and_wait_terminal
        from tests.cognitive_work_test_support import social_fixture_response

        runtime = FakeRuntime([CapabilityDefinition(capability_id="test.blink", provider_id="mock",
            output_schema={"type": "object", "additionalProperties": False, "required": ["args"],
                "properties": {"args": {"type": "object", "additionalProperties": False,
                    "properties": {"count": {"type": "integer"}}, "required": ["count"]}}},
            input_schema={"type": "object", "properties": {"count": {"const": 3}}, "required": ["count"]}),
            local_speech_definition()])
        provider = MockCapabilityProvider()
        runtime.runtime.register_provider(provider)
        runtime.runtime.register_provider(LocalSpeechCapabilityProvider(
            lambda _args: {"played": True, "playback_started": True, "voice_released": True}))
        response = await social_fixture_response(CanonicalPlanRuntimeAdapter(runtime),
            plan=plan, session_id=request.sid, language="en-US",
            text="The nod is scheduled for the requested time.")
        response.metadata["user_meaning_interpretation"] = {
            "responsibilities": [item.model_dump(mode="json") for item in request.responsibilities]}
        path = tmp_path / "goals.json"
        manager = ConversationStateManager(task_store_enabled=True, task_store_path=path)
        manager.apply_goal_association_resolution(association.model_dump(mode="json"),
            sid=request.sid, user_text=request.text, atomic=True)
        manager.record_interaction_response(request.sid, response)
        result = await submit_and_wait_terminal(runtime.runtime, response)
        assert result.status == "completed"
        assert [(call.capability_id, call.args) for call in provider.calls] == [("test.blink", {"count": 3})]
        for speech in response.speech:
            manager.update_pending_task_status_for_request_id(request_id=speech.id, status="completed")
        assert manager._goal_responsibility_status(manager._task_context_by_goal_id(future)) == "open"
        assert manager.persist_task_contexts()
        restored = ConversationStateManager(task_store_enabled=True, task_store_path=path)
        due_ms = plan.time_conditions[0].due_at_ms
        assert restored.due_time_condition_opportunities(now_ms=due_ms - 1) == []
        wake = restored.due_time_condition_opportunities(now_ms=due_ms)
        assert [item["condition"]["goal_id"] for item in wake] == [future]
        assert restored.due_time_condition_opportunities(now_ms=due_ms + 1) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("available,locked", [(False, False), (True, True)])
async def test_index_visibility_does_not_authorize_unavailable_or_locked_work(available, locked):
    entry = capability("turn", {"rotation_degrees": {"type": "number"}}, tier="rare")
    entry = entry.model_copy(update={"available": available, "prompt_tier_locked": locked})
    first = {"ability_needs": [need("turn the body in place by an angle")],
             **limitation_outcome("No loaded Capability turns the body.")}
    model = Model([first])
    frames = [frame async for frame in PlannerResolver(model, Catalog([entry])).stream_advance(
        request_for("turn left by 45 degrees"))]
    assert len(model.packets) == 1
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    assert not [item for item in frames[0].advance.activities if item.role == "capability"]
    assert frames[0].advance.metadata["capability_detail_lookups"] == 0


@pytest.mark.asyncio
async def test_canonical_fast_need_search_retains_original_intent_and_one_semantic_result():
    from tests.planner_test_support import execute_step, execute_outcome, exact_satisfaction, multi_goal_plan
    request = request_for("turn left by 45 degrees")
    request.context["goal_association_resolution"] = {"new_goals": [{
        "goal_id": "g", "description": request.text, "metadata": {"output_mode": "body_action"},
        "source_responsibility_refs": ["r1"],
    }]}
    entry = capability("turn", {"rotation_degrees": {"type": "number"}}, tier="rare")
    raw = multi_goal_plan(disposition="execute", coverage="complete", goal_summary=request.text,
        steps=[execute_step("turn", "test.turn", {"rotation_degrees":45}, ["g"], "Perform the requested turn.")],
        goal_outcomes={"g":execute_outcome("g",["turn"],"Execute the requested turn.")},
         parameter_resolutions=[{
            "step_id":"turn","parameter":"rotation_degrees","value":45,"strategy":"semantic_realization",
            "source_goal_ids":["g"],"source_quote":"45 degrees","confidence":1.,"blocking":False,
            "rationale":"Realize the exact requested rotation."}])
    raw.update(time_conditions=[], cancel_activity_ids=[])
    first = {"ability_needs": [need("turn the body in place by an angle")], **raw}
    model = Model([first, raw])
    plan = await PlannerResolver(model,Catalog([entry])).resolve(request)
    assert plan.disposition == "execute", plan.metadata
    assert len(model.packets) == 2
    for packet in model.packets:
        assert request.text in packet[0]
        for shape in need_first_shapes(packet[1]["response_format"]):
            assert next(iter(shape["properties"])) == "ability_needs"
    second = model.packets[1][1]["response_format"]
    Draft202012Validator(second).validate(declared_ability_needs(raw, second))
    assert "rotation_degrees" not in model.packets[0][0]
    assert "rotation_degrees" in model.packets[1][0]
    assert plan.metadata["capability_detail_lookups"] == 1
    assert plan.metadata["semantic_result_call_count"] == 1
    assert plan.metadata["ability_need_search"]["loaded_capability_ids"] == ["test.turn"]


@pytest.mark.parametrize("typed", [False, True])
def test_intent_update_preserves_or_rejects_retained_constraints_atomically(typed):
    from shared.chromie_contracts.semantic_task import SemanticGoal, semantic_goal_fingerprint, apply_goal_meaning_update
    goal = SemanticGoal(goal_id="g",description="Nod twice",source_text="Nod twice",success_criteria=["Nod twice"],
        metadata={"output_mode":"body_action"} if typed else {},
        object={"bindings":{"count":{"entity_type":"count","value":2}}} if typed else {})
    before = goal.model_dump()
    update = {"base_goal_fingerprint":semantic_goal_fingerprint(goal),"replace_requirement_indices":[0],
        "source_turn_id":"correction", "source_responsibilities":intent_result("Nod three times")["responsibilities"],
        "binding_changes":[]}
    if typed:
        with pytest.raises(ValueError,match="explicitly sourced replacement"):
            apply_goal_meaning_update(goal,update)
    else:
        updated = apply_goal_meaning_update(goal,update)
        assert updated.description == "Nod three times" and updated.version == goal.version + 1
    assert goal.model_dump() == before


@pytest.mark.parametrize("foreign", [False, True])
def test_fast_quote_binding_includes_exact_retained_goal_owner(foreign):
    from shared.chromie_contracts.goal import GoalAssociationResolution
    from shared.chromie_contracts.plan import FastPlannerAdvance
    association = GoalAssociationResolution(turn_id="t",resolution_status="resolved",confidence=1.,
        associations=[{"association_id":"a","relationship":"continue","source_responsibility_refs":["r1"],
                       "target_goal_ids":["retained"],"confidence":1.}])
    advance = FastPlannerAdvance(turn_id="t",**host_work([activity("nod",{"count":2},source_spans("Nod twice", {"count":"twice"}))]))
    kwargs = dict(advance=advance,association=association,user_text="Nod twice",
        retained_goals=[{"goal_id":"retained","goal":{
            "goal_id":"other" if foreign else "retained","description":"Nod twice"}}])
    if foreign:
        with pytest.raises(ValueError,match="no exact canonical Goal owner"):
            planner_advance_projection.canonical_plan_from_fast_advance(**kwargs)
    else:
        plan = planner_advance_projection.canonical_plan_from_fast_advance(**kwargs)
        assert plan.parameter_resolutions[0].source_goal_ids == ["retained"]


def test_intent_only_numeric_activity_requires_provenance_at_decoder():
    from agent.app.planner_schema import fast_streaming_advance_response_schema
    request = request_for("walk for ten seconds")
    catalog = capability("walk", {"duration_s":{"type":"number"}})
    schema = fast_streaming_advance_response_schema(["r1"],responsibilities=request.responsibilities,
        capabilities=[catalog.model_dump(mode="json")])
    raw = work([activity("walk",{"duration_s":10},source_spans("walk for ten seconds", {"duration_s":"ten seconds"}))])
    validator = Draft202012Validator(schema)
    validator.validate(_counted(raw))
    del raw['activities'][0]['argument_sources']
    assert list(validator.iter_errors(_counted(raw)))


def test_intent_only_structured_activity_requires_provenance_at_decoder():
    from agent.app.planner_schema import fast_streaming_advance_response_schema

    text = (
        "There is one bottle of milk in front of you about 50m ahead, "
        "please bring it to me quickly"
    )
    request = request_for(text)
    catalog = capability("delivery", {
        "resource": {"type": "object"},
        "source": {"type": "object"},
        "recipient": {"type": "object"},
    })
    schema = fast_streaming_advance_response_schema(
        ["r1"],
        responsibilities=request.responsibilities,
        capabilities=[catalog.model_dump(mode="json")],
        source_token_refs=[item["ref"] for item in _source_tokens(text)],
    )
    raw = work([activity(
        "delivery",
        {
            "resource": {"description": "one bottle of milk"},
            "source": {"description": "in front of you about 50m ahead"},
            "recipient": {"description": "me"},
        },
        source_spans(text, {
            "resource": "one bottle of milk",
            "source": "in front of you about 50m ahead",
            "recipient": "me",
        }),
    )])
    validator = Draft202012Validator(schema)
    validator.validate(_counted(raw))

    del raw["activities"][0]["argument_sources"]
    errors = list(validator.iter_errors(_counted(raw)))
    assert errors


def test_optional_numeric_arguments_expose_sources_without_requiring_defaults():
    from agent.app.planner_schema import fast_streaming_advance_response_schema
    from agent.app.planner_fast_validation import validate_fast_advance_output
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput
    request = request_for("walk for ten seconds")
    catalog = capability("walk", {"duration_s":{"type":"number", "default":2}})
    catalog.input_schema["required"] = []
    capabilities = [catalog.model_dump(mode="json")]
    schema = fast_streaming_advance_response_schema(["r1"], responsibilities=request.responsibilities,
        capabilities=capabilities)
    validator = Draft202012Validator(schema)
    raw = work([activity("walk", {"duration_s":10}, source_spans("walk for ten seconds", {"duration_s":"ten seconds"}))])
    validator.validate(_counted(raw))
    validate_fast_advance_output(FastPlannerAdvanceModelOutput.model_validate(raw), request=request,
        responsibilities=request.responsibilities, capabilities=capabilities)
    del raw["activities"][0]["argument_sources"]
    # Without UserTurn provenance this same schema-valid value is a Planner-owned
    # HOW choice, not a claim that the person supplied the parameter.
    validator.validate(_counted(raw))
    validate_fast_advance_output(FastPlannerAdvanceModelOutput.model_validate(raw), request=request,
        responsibilities=request.responsibilities, capabilities=capabilities)
    # Omitting an optional input still permits the provider's authoritative default.
    raw["activities"][0]["args"] = {}
    validator.validate(_counted(raw))
    validate_fast_advance_output(FastPlannerAdvanceModelOutput.model_validate(raw), request=request,
        responsibilities=request.responsibilities, capabilities=capabilities)


def test_provider_style_defaults_keep_one_compact_capability_contract():
    from agent.app.clients.sglang_protocol import build_sglang_chat_payload
    from agent.app.inference_compute import CognitionComputeClass
    from agent.app.planner_fast_validation import validate_fast_advance_output
    from agent.app.planner_schema import fast_streaming_advance_response_schema
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    text = "nod your head 5 times"
    request = CognitiveWorkRequest(
        sid="provider-style-nod-defaults",
        text=text,
        responsibilities=[{
            "local_ref": "r1",
            "outcome": text,
            "bindings": {"count": 5},


            "confidence": 1.0,
            "source_evidence": source_span(text, text),
        }],
        interpretation_confidence=1.0,
    )
    entry = capability("nod", {
        "count": {"type": "integer", "minimum": 2, "maximum": 8, "default": 2},
        "amplitude": {
            "type": "string",
            "enum": ["small", "medium"],
            "default": "small",
        },
        "duration_s": {
            "type": "number",
            "minimum": 1,
            "maximum": 10,
            "default": 4,
        },
    })
    entry.input_schema["required"] = []
    from agent.app.planner_schema import fast_advance_response_schema

    canonical_schema = fast_advance_response_schema(
        ["r1"],
        responsibilities=request.responsibilities,
        capabilities=[entry.model_dump(mode="json")],
    )
    assert len(canonical_schema["$defs"]["FastPlannerCapabilityActivity"]["oneOf"]) == 1

    schema = fast_streaming_advance_response_schema(
        ["r1"],
        responsibilities=request.responsibilities,
        capabilities=[entry.model_dump(mode="json")],
    )
    validator = Draft202012Validator(schema)
    count_only = work([activity("nod", {"count": 5}, {})])
    exact_defaults = work([activity(
        "nod",
        {"count": 5, "amplitude": "small", "duration_s": 4},
        {},
    )])
    planner_override = work([activity(
        "nod",
        {"count": 5, "amplitude": "medium", "duration_s": 5},
        {},
    )])
    validator.validate(_counted(count_only))
    validator.validate(_counted(exact_defaults))
    validator.validate(_counted(planner_override))
    capabilities = [entry.model_dump(mode="json")]
    for raw in (count_only, planner_override):
        validate_fast_advance_output(
            FastPlannerAdvanceModelOutput.model_validate(raw),
            request=request,
            responsibilities=request.responsibilities,
            capabilities=capabilities,
        )

    normalized_defaults = FastPlannerAdvanceModelOutput.model_validate(exact_defaults)
    validate_fast_advance_output(
        normalized_defaults,
        request=request,
        responsibilities=request.responsibilities,
        capabilities=capabilities,
    )
    assert normalized_defaults.activities[0].args == {"count": 5}

    # SGLang sees the same compact action template instead of the 2^N expansion.
    wire = build_sglang_chat_payload(
        model="fixed",
        messages=[],
        compute_class=CognitionComputeClass.INTERACTIVE,
        options={},
        response_format=schema,
        stream=True,
        priority_step=100,
    )["response_format"]["json_schema"]["schema"]
    wire_validator = Draft202012Validator(wire)
    wire_validator.validate(_counted(count_only))
    wire_validator.validate(_counted(planner_override))


def test_fast_argument_source_cannot_escape_owning_responsibility_span():
    from agent.app.planner_fast_validation import validate_fast_advance_output
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    text = "walk for ten seconds then nod twice"
    walk_span = source_span(text, "walk for ten seconds")
    nod_span = source_span(text, "nod twice")
    request = CognitiveWorkRequest(
        sid="intent-handoff", text=text, interpretation_confidence=1.0,
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="walk for ten seconds",
            confidence=1.0, source_evidence=walk_span,
        )],
    )
    entry = capability("walk", {"duration_s": {"type": "number"}})
    raw = work([activity("walk", {"duration_s": 10}, {"duration_s": nod_span})])
    with pytest.raises(ValueError, match="owning Responsibility source span"):
        validate_fast_advance_output(
            FastPlannerAdvanceModelOutput.model_validate(raw), request=request,
            responsibilities=request.responsibilities,
            capabilities=[entry.model_dump(mode="json")],
        )


def test_optional_argument_citations_follow_native_argument_order():
    from agent.app.planner_schema import fast_streaming_advance_response_schema

    request = request_for("Walk at 0.2 speed for ten seconds")
    entry = capability("walk", {"vx_mps": {"type": "number", "default": .12},
                                "duration_s": {"type": "number", "default": 2}})
    entry.input_schema["required"] = []
    schema = fast_streaming_advance_response_schema(["r1"],
        responsibilities=request.responsibilities, capabilities=[entry.model_dump(mode="json")])
    contracts = []

    def visit(node):
        if isinstance(node, dict):
            fields = node.get("properties", {})
            if "args" in fields and "argument_sources" in fields:
                contracts.append(fields)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(schema)
    assert contracts
    for fields in contracts:
        # Ordered native object grammar cannot revisit an earlier optional key.
        assert list(fields["argument_sources"]["properties"]) == list(fields["args"]["properties"])
    raw = work([activity("walk", {"duration_s": 10, "vx_mps": .2},
                         source_spans("Walk at 0.2 speed for ten seconds", {"duration_s": "ten seconds", "vx_mps": "0.2 speed"}))])
    Draft202012Validator(schema).validate(_counted(raw))


def test_fast_argument_source_canonicalization_minimizes_unique_literal_only() -> None:
    from agent.app.planner_fast_validation import canonicalize_fast_argument_source_spans
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    raw = work([activity(
        "turn", {"direction": "left"},
        {"direction": {
            "source_start_token_ref": "t0",
            "source_end_token_ref": "t3",
        }},
    )])
    output = FastPlannerAdvanceModelOutput.model_validate(raw)
    narrowed = canonicalize_fast_argument_source_spans(
        output, source="please turn left now"
    )
    span = narrowed.activities[0].argument_sources["direction"]
    assert span.source_start_token_ref == "t2"
    assert span.source_end_token_ref == "t2"


@pytest.mark.asyncio
async def test_unfit_loaded_capability_leads_to_library_search_not_substitution():
    text = "wave your hand"
    request = request_for(text)
    walk = CatalogCapability(
        capability_id="test.walk", agent_id="test", description="Walk forward.",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        interaction_executable=True, prompt_tier="common", can_run_parallel=False,
        effects=["physical_motion"], hints={"semantic_type": "body_action"},
        parallel_metadata_declared=True,
    )
    wave = CatalogCapability(
        capability_id="test.wave", agent_id="test", description="Wave one hand.",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        interaction_executable=True, prompt_tier="rare", can_run_parallel=True,
        effects=["physical_motion"], hints={"semantic_type": "body_action"},
        parallel_metadata_declared=True,
    )
    first = {"ability_needs": [need("wave one hand", "test.walk", False, "Walk forward.")],
             **work([activity("walk", {}, {})])}
    model = Model([first, work([activity("wave", {}, {})])])
    frames = [frame async for frame in PlannerResolver(model, Catalog([walk, wave])).stream_advance(request)]
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    assert len(model.packets) == 2
    first_prompt = model.packets[0][0]
    assert "test.walk" in first_prompt and "test.wave" in first_prompt
    assert "closest_loaded_does" in first_prompt
    assert "test.wave" in model.packets[1][0]
    assert frames[0].advance.activities[0].capability_id == "test.wave"
    assert frames[0].advance.metadata["ability_needs"][0]["closest_loaded"] == "test.walk"


@pytest.mark.asyncio
@pytest.mark.parametrize("text,outcome,place", [
    ("Bring it to me.", "Bring the milk from the front table about 50 meters away to me.", "front table about 50 meters away"),
    ("把它拿给我。", "把前方约50米桌上的牛奶拿给我。", "前方约50米桌上"),
])
@pytest.mark.parametrize("fault", [None, "unknown_owner", "unknown_token", "missing_citation"])
async def test_planner_cites_contextual_source_without_umi_bindings(text, outcome, place, fault):
    request = request_for(text)
    request.responsibilities[0] = request.responsibilities[0].model_copy(update={"outcome": outcome})
    entry = capability("deliver", {"source": {
        "type": "object", "properties": {
            "status": {"type": "string", "enum": ["known", "unknown", "provider_resolved"]},
            "description": {"type": "string"},
        }, "required": ["status"], "additionalProperties": False,
    }})
    entry = entry.model_copy(update={"hints": {
        "semantic_type": "body_action", "semantic_scope": {"source_resolution": "provider_owned"},
        "resource_contract": {"provider_owns": ["source_resolution", "perception"]},
    }})
    # Outcome tokens live in their Responsibility's namespace ("r1.t0", ...).
    citation = {**{key: "r1." + ref for key, ref in source_span(outcome, place).items()},
                "source_responsibility_ref": "r1"}
    if fault == "unknown_owner":
        citation["source_responsibility_ref"] = "r2"
    if fault == "unknown_token":
        citation["source_end_token_ref"] = "r1.t999"
    sources = {} if fault == "missing_citation" else {"source": citation}
    # The place is cited, never retyped: trusted code keeps the exact quote.
    raw = work([activity("deliver", {"source": {"status": "known"}}, sources)])
    model = Model([raw])
    frames = [frame async for frame in PlannerResolver(model, Catalog([entry])).stream_advance(request)]
    assert len(model.packets) == 1
    if fault:
        assert isinstance(frames[0], FastPlannerStreamFailure)
        return
    assert isinstance(frames[0], FastPlannerStreamTerminal), frames[0]
    assert request.responsibilities[0].bindings == {}
    ga = Model([{"new_goals": [{"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []}],
                "cognitive_requests": [], "referent_updates": [], "resolved_references": [],
                "confidence": 1.0, "reason_summary": "New complete request."}])
    association = await GoalAssociationResolver(ga).resolve(request)
    assert association.new_goals[0].description == outcome
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=frames[0].advance, association=association, user_text=text,
        responsibilities=request.responsibilities,
    )
    resolution = plan.parameter_resolutions[0]
    assert resolution.source_quote == place
    assert resolution.source_goal_ids == [association.new_goals[0].goal_id]
    assert plan.steps[0].args["source"] == {"status": "known"}
    from agent.app.planner_validation import validate_user_supplied_parameter_provenance
    validate_user_supplied_parameter_provenance(
        plan,
        authoritative_goals=[goal.model_dump() for goal in association.new_goals],
    )


def test_canonical_binding_rejects_context_citation_from_sibling_requirement():
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.goal import GoalAssociationResolution
    from shared.chromie_contracts.plan import FastPlannerAdvance
    from shared.chromie_contracts.semantic_task import SemanticGoal
    first = CognitiveResponsibilityProposal(local_ref="r1", outcome="Bring milk", confidence=1.)
    sibling = CognitiveResponsibilityProposal(local_ref="r2", outcome="Visit the living room", confidence=1.)
    advance = FastPlannerAdvance(turn_id="t", **host_work([
        activity("deliver", {"source": {"status": "provider_resolved", "description": "living room"}}, {
            "source": {**outcome_span(source_span(sibling.outcome, "living room"), "r2"), "source_responsibility_ref": "r2"},
        }),
    ]))
    association = GoalAssociationResolution(turn_id="t", resolution_status="resolved", confidence=1., new_goals=[
        SemanticGoal(goal_id="g1", source_responsibility_refs=["r1"], description=first.outcome, source_text="Do it."),
        SemanticGoal(goal_id="g2", source_responsibility_refs=["r2"], description=sibling.outcome, source_text="Do it."),
    ])
    with pytest.raises(ValueError, match="exact accepted Responsibility owner"):
        planner_advance_projection.canonical_plan_from_fast_advance(
            advance=advance, association=association, user_text="Do it.", responsibilities=[first, sibling],
        )


SEEN_WATER = "scene-1:object-0"
SEEN_JUICE = "scene-1:object-1"


def observed_scene():
    from shared.chromie_contracts.situation import (
        SituationInterpretation, SituationProjection, SituationSourceRef,
    )

    def seen(ref, value, status):
        return SituationInterpretation(interpretation_id=ref, subject_ref="sim-object:" + ref,
            relation="scene.simulated_object", value=value, epistemic_status=status,
            source_refs=["scene-1"])

    return SituationProjection.create(turn_id="intent-handoff", source_refs=[
        SituationSourceRef(kind="perception", reference_id="scene-1", owner="soridormi")], interpretations=[
        seen(SEEN_WATER, "bottle of water, 4.039 meters behind Chromie (simulated)", "established"),
        seen(SEEN_JUICE, "bottle of juice, 2 meters ahead of Chromie (simulated)", "provisional"),
    ]).model_dump(mode="json")


def provider_source_capability():
    entry = capability("deliver", {"source": {
        "type": "object", "properties": {
            "status": {"type": "string", "enum": ["known", "unknown", "provider_resolved"]},
            "description": {"type": "string"},
            "bindings": {"type": "object"},
        }, "required": ["status"], "additionalProperties": False,
    }, "speed": {"type": "number"}}).model_copy(update={"hints": {
        "semantic_type": "body_action", "semantic_scope": {"source_resolution": "provider_owned"},
        "resource_contract": {"provider_owns": ["source_resolution", "perception"]},
    }})
    entry.input_schema["required"] = ["source"]
    return entry


@pytest.mark.asyncio
@pytest.mark.parametrize("source, cite, decoder_ok, host_ok", [
    ({"status": "known"}, None, False, False),  # retained live "sure" turn, 2026-10-07/08
    ({"status": "known"}, "span", True, True),  # the person said where
    ({"status": "unknown"}, "span", False, False),
    ({"status": "provider_resolved"}, None, True, True),
    ({"status": "provider_resolved"}, "span", False, False),  # bare provider_resolved is unresolved
    # Never retype a place: live 2026-10-09 copied observed distances into source and
    # cited the person's "sure"/"bring" for them.
    ({"status": "known", "description": "front table about 50 meters away"}, "span", False, False),
    ({"status": "known", "description": "front table about 50 meters away"}, None, False, False),
    ({"status": "known"}, SEEN_WATER, True, True),  # seen, not said: cite the observation
    ({"status": "provider_resolved"}, SEEN_WATER, False, False),
    ({"status": "known", "description": "4.039 meters behind Chromie"}, SEEN_WATER, False, False),
    ({"status": "known", "bindings": {"distance": 4.039, "direction": "behind"}}, SEEN_WATER, False, False),
    ({"status": "known"}, SEEN_JUICE, False, False),  # provisional observations are not citable
])
async def test_decoder_offers_only_legal_provider_source_shapes(source, cite, decoder_ok, host_ok):
    # Native decoders ignore if/then, so the old schema let the model claim a known
    # water source without any evidence; Host then rejected the whole plan.
    outcome = "Bring the milk from the front table about 50 meters away to me."
    request = request_for("Bring it to me.")
    request.responsibilities[0] = request.responsibilities[0].model_copy(update={"outcome": outcome})
    request.context["situation"] = observed_scene()
    citation = (
        {**outcome_span(source_span(outcome, "front table about 50 meters away"), "r1"), "source_responsibility_ref": "r1"}
        if cite == "span" else {"situation_interpretation_ref": cite} if cite else None
    )
    raw = work([activity("deliver", {"source": source}, {"source": citation} if citation else {})])
    model = Model([raw])
    frames = [frame async for frame in PlannerResolver(
        model, Catalog([provider_source_capability()])).stream_advance(request)]
    def native(schema):
        # What a native structured decoder enforces: conditionals are ignored.
        if isinstance(schema, dict):
            return {key: native(value) for key, value in schema.items()
                    if key not in {"if", "then", "else", "not"}}
        return [native(item) for item in schema] if isinstance(schema, list) else schema

    from agent.app.clients.sglang_protocol import build_sglang_chat_payload
    from agent.app.inference_compute import CognitionComputeClass

    # Judge the projected payload the decoder receives, not the canonical schema.
    payload = build_sglang_chat_payload(
        model="fixed", messages=[], compute_class=CognitionComputeClass.INTERACTIVE,
        options=None, response_format=model.packets[0][1]["response_format"],
        stream=True, priority_step=1,
    )
    sent = declared_ability_needs(raw, model.packets[0][1]["response_format"])
    errors = list(Draft202012Validator(native(payload["response_format"]["json_schema"]["schema"])).iter_errors(sent))
    assert (not errors) is decoder_ok, errors[:1]
    assert isinstance(frames[0], FastPlannerStreamTerminal) is host_ok, frames[0]


def test_situation_cited_source_is_recorded_as_observed_context():
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.goal import GoalAssociationResolution
    from shared.chromie_contracts.plan import FastPlannerAdvance
    from shared.chromie_contracts.semantic_task import SemanticGoal
    from agent.app.planner_validation import validate_user_supplied_parameter_provenance
    owner = CognitiveResponsibilityProposal(local_ref="r1", outcome="Bring me some water", confidence=1.)
    advance = FastPlannerAdvance(turn_id="t", **host_work([activity(
        "deliver", {"source": {"status": "known", "description": "4.039 meters behind Chromie"}},
        {"source": {"situation_interpretation_ref": SEEN_WATER}},
    )]))
    association = GoalAssociationResolution(turn_id="t", resolution_status="resolved", confidence=1., new_goals=[
        SemanticGoal(goal_id="g1", source_responsibility_refs=["r1"], description=owner.outcome, source_text="sure"),
    ])
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=advance, association=association, user_text="sure", responsibilities=[owner],
    )
    # Never presented as words the person said.
    [resolution] = plan.parameter_resolutions
    assert (resolution.strategy, resolution.source_quote) == ("observed_context", "")
    assert resolution.rationale == f"situation_interpretation_ref={SEEN_WATER}"
    assert resolution.source_goal_ids == ["g1"]
    validate_user_supplied_parameter_provenance(
        plan, authoritative_goals=[goal.model_dump() for goal in association.new_goals],
    )


def test_host_admits_situation_citation_only_for_a_provider_owned_source():
    from agent.app.planner_fast_validation import validate_fast_advance_output
    from agent.app.planner_fast_validation import AuthoritativeGroundingValidationError
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    request = request_for("Bring it to me fast.")
    request.context["situation"] = observed_scene()
    capabilities = [provider_source_capability().model_dump(mode="json")]
    def validate(args, sources):
        output = FastPlannerAdvanceModelOutput.model_validate(work([activity("deliver", args, sources)]))
        validate_fast_advance_output(output, request=request,
            responsibilities=request.responsibilities, capabilities=capabilities)

    validate({"source": {"status": "known", "description": "4.039 meters behind"}},
             {"source": {"situation_interpretation_ref": SEEN_WATER}})
    with pytest.raises(AuthoritativeGroundingValidationError, match="provider-owned source"):
        validate({"source": {"status": "provider_resolved"}, "speed": 4.039},
                 {"speed": {"situation_interpretation_ref": SEEN_WATER}})
    with pytest.raises(AuthoritativeGroundingValidationError, match="provider-owned source"):
        validate({"source": {"status": "known", "description": "2 meters ahead"}},
                 {"source": {"situation_interpretation_ref": SEEN_JUICE}})
    request.context.pop("situation")
    with pytest.raises(AuthoritativeGroundingValidationError, match="provider-owned source"):
        validate({"source": {"status": "known", "description": "4.039 meters behind"}},
                 {"source": {"situation_interpretation_ref": SEEN_WATER}})


def test_host_rejects_observed_values_cited_to_the_persons_words():
    from agent.app.planner_fast_validation import (
        AuthoritativeGroundingValidationError, validate_fast_advance_output,
    )
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    text = "Sure, bring it from fifty meters away."
    request = request_for(text)
    request.context["situation"] = observed_scene()
    capabilities = [provider_source_capability().model_dump(mode="json")]
    def validate(source, excerpt):
        output = FastPlannerAdvanceModelOutput.model_validate(work([activity(
            "deliver", {"source": source}, {"source": source_span(text, excerpt)})]))
        validate_fast_advance_output(output, request=request,
            responsibilities=request.responsibilities, capabilities=capabilities)

    # Live 2026-10-09: the observed 4.039 m was cited to the person's "bring".
    with pytest.raises(AuthoritativeGroundingValidationError, match="observed value"):
        validate({"status": "known", "description": "4.039 meters behind Chromie"}, "Sure")
    # A spoken number word that perception did not report stays the Planner's mapping.
    validate({"status": "known", "bindings": {"distance": 50}}, "fifty meters away")


def perceived_answer(selected, decision, authored=False):
    basis = {"supporting_facts": selected} if selected is not None else {}
    return {"responsibility_decisions": {"r1": {**basis, "decision": decision, "missing": []}},
        "disposition": "respond", "coverage": "complete", "covered_responsibility_refs": ["r1"],
        "activities": [{"role": "complete_response", "activity_id": "answer_water",
                        "source_responsibility_refs": ["r1"],
                        "rationale": "r1 is answered by the observed bottle of water."}] if authored else [],
        "confidence": 1.0, "unresolved": [], "reason_summary": "Answer from what Chromie sees."}


@pytest.mark.asyncio
@pytest.mark.parametrize("seen, selected, decision, authored, decoder_ok, host_ok", [
    (True, ["observation1"], "answer_from_perception", False, True, True),
    (True, [], "answer_from_perception", False, False, False),
    (True, ["observation2"], "answer_from_perception", False, False, False),  # provisional
    (False, ["observation1"], "answer_from_perception", False, False, False),
    (True, [NO_SUPPORTING_RECORD], "answer", False, False, False),  # ordinary answer needs its delivery activity
    (True, ["observation1"], "answer_from_perception", True, False, False),  # Host writes it
    (True, [NO_SUPPORTING_RECORD, "observation1"], "answer_from_perception", False, False, False),
    (True, None, "answer_from_perception", False, False, False),
])
async def test_information_already_perceived_is_answered_from_the_cited_observation(
    seen, selected, decision, authored, decoder_ok, host_ok,
):
    # Live 2026-10-16: "家里还有水吗？" had no answer path, so the Planner fetched the water.
    text = "Is there any water at home?"
    meaning = UserMeaningInterpreter._validate_interpretation_content(
        UserMeaningInterpretationRequest(text=text), json.dumps(intent_result(text)),
    )
    request = CognitiveWorkRequest(sid="intent-handoff", text=text,
        responsibilities=meaning.responsibilities, interpretation_confidence=1.0)
    if seen:
        request.context["situation"] = observed_scene()
    raw = perceived_answer(selected, decision, authored)
    model = Model([raw])
    frames = [frame async for frame in PlannerResolver(
        model, Catalog([provider_source_capability()])).stream_advance(request)]
    from agent.app.clients.sglang_protocol import build_sglang_chat_payload
    from agent.app.inference_compute import CognitionComputeClass

    payload = build_sglang_chat_payload(
        model="fixed", messages=[], compute_class=CognitionComputeClass.INTERACTIVE,
        options=None, response_format=model.packets[0][1]["response_format"],
        stream=True, priority_step=1,
    )
    if seen:
        decisions = model.packets[0][1]["response_format"]["properties"]["responsibility_decisions"]
        branches = decisions["properties"]["r1"]["oneOf"]
        assert all(list(branch["properties"])[:2] == ["decision", "supporting_facts"] for branch in branches)
    sent = declared_ability_needs(raw, model.packets[0][1]["response_format"])
    errors = list(Draft202012Validator(payload["response_format"]["json_schema"]["schema"]).iter_errors(sent))
    assert (not errors) is decoder_ok, errors[:1]
    assert isinstance(frames[0], FastPlannerStreamTerminal) is host_ok, frames[0]
    if host_ok:
        [answer] = frames[0].advance.activities
        assert (answer.role, answer.situation_interpretation_refs) == ("complete_response", [SEEN_WATER])


@pytest.mark.asyncio
@pytest.mark.parametrize(("selected", "source_id"), [
    ("dialogue1", "turn-earlier"), ("memory1", "fact-owned"),
])
async def test_selected_context_fact_survives_in_normal_response_advance(selected, source_id):
    request = request_for("Which instrument did I tell you I play?")
    request.history = [
        {"role": "user", "sid": "turn-earlier", "text": "I play the cello."},
        {"role": "user", "text": "Suppressed turn.", "metadata": {"cognitive_gateway_admission": "suppress"}},
    ]
    request.context["situation"] = observed_scene()
    request.context["session_memory"] = {"active_memory": {"entries": [
        {"id": "fact-owned", "kind": "fact", "text": "The speaker plays the cello.", "cognitive_roles": ["planner"]},
        {"id": "fact-umi", "kind": "fact", "text": "UMI-only entry.", "cognitive_roles": ["umi"]},
    ]}}
    reply = perceived_answer([selected], "answer", authored=True)
    reply["activities"][0]["rationale"] = "The speaker previously identified the cello."
    reply["activities"][0]["timing"] = "concurrent_with_work"
    model = Model([reply])
    [frame] = [f async for f in PlannerResolver(model, Catalog([provider_source_capability()])).stream_advance(request)]
    assert isinstance(frame, FastPlannerStreamTerminal), frame
    assert frame.advance.metadata["context_source_ids"] == {"r1": [source_id]}
    assert frame.advance.activities[0].situation_interpretation_refs == []
    menu = model.packets[0][0].split("Evidence available for the current decision (quoted source records):\n")[1]
    records, _ = json.JSONDecoder().raw_decode(menu)
    assert set(records) == {"dialogue1", "memory1", "observation1"}
    assert records["dialogue1"] == "I play the cello."
    assert records["memory1"] == "The speaker plays the cello."


UNSETTLED_THAT = "Which object '那个' means is not singled out: several objects are perceived."


def clarified(cited, count):
    gap = {"gap_id": "which", "description": "Which object the person means.", "blocking": True,
           "required_for": ["resource"], "preferred_resolution": "ask_user", "source_kind": "unresolved_meaning",
           "source_reference": cited, "resolution_sources_considered": ["authoritative_context"]}
    return {"responsibility_decisions": {"r1": {"decision": "clarify", "missing": []}},
        "disposition": "clarify", "coverage": "uncertain", "covered_responsibility_refs": ["r1"],
        "activity_count": count,
        "activities": [{"role": "clarification", "activity_id": "ask_which", "source_responsibility_refs": ["r1"],
                        "timing": "sequential", "information_gaps": [gap]}][:count],
        "confidence": 0.5, "unresolved": ["u1"], "reason_summary": "Ask which object is meant."}


@pytest.mark.asyncio
@pytest.mark.parametrize("cited, count, decoder_ok, host_ok", [
    (UNSETTLED_THAT, 1, True, True),
    (UNSETTLED_THAT, 0, False, False),  # a clarify decision carries its authored question
    ("u1", 1, False, False),  # the gap cites the UMI wording Host checks, never a local ref
])
async def test_unsettled_referent_is_clarified_with_a_gap_citing_umi_wording(cited, count, decoder_ok, host_ok):
    # Live 2026-10-16 ("把那个拿给我。"): decided unavailable naming the object; when asked to clarify, the
    # decoder let it write no Activity, then a gap citing "u1", and Host failed the turn both times.
    from shared.chromie_contracts.core_interpretation import UserMeaningUncertainty
    request = request_for("Bring that to me.")
    request.meaning_uncertainties = [UserMeaningUncertainty(
        local_ref="u1", kind="referent", description=UNSETTLED_THAT, responsibility_refs=["r1"])]
    raw = clarified(cited, count)
    model = Model([raw])
    frames = [frame async for frame in PlannerResolver(
        model, Catalog([provider_source_capability()])).stream_advance(request)]
    from agent.app.clients.sglang_protocol import build_sglang_chat_payload
    from agent.app.inference_compute import CognitionComputeClass

    payload = build_sglang_chat_payload(
        model="fixed", messages=[], compute_class=CognitionComputeClass.INTERACTIVE,
        options=None, response_format=model.packets[0][1]["response_format"],
        stream=True, priority_step=1,
    )
    sent = declared_ability_needs(raw, model.packets[0][1]["response_format"])
    errors = list(Draft202012Validator(payload["response_format"]["json_schema"]["schema"]).iter_errors(sent))
    assert (not errors) is decoder_ok, errors[:1]
    assert isinstance(frames[0], FastPlannerStreamTerminal) is host_ok, frames[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("reply,offer,outcome,decision", [
    ("Can you help me?", None, "Help the person decide what they need.", "answer"),
    ("No thanks.", "Shall I bring you the bottle?", "Decline the offer.", "answer"),
    ("Please do.", "Shall I tell you what I can see?", "Report the visible objects.", "answer_from_perception"),
    ("Please do.", "Shall I bring you the bottle?", "Bring the user the bottle of water.", "work"),
])
async def test_same_scene_preserves_the_selected_outcome_through_goal_and_plan(reply, offer, outcome, decision):
    # Check the two handoffs with fixed decisions, without scoring model judgment.
    request = request_for(reply)
    request.history = [{"role": "assistant", "sid": "earlier", "text": offer,
                        "metadata": {"source": "social_cognition_communicative_delivery"}}] if offer else []
    request.context["situation"] = observed_scene()
    request.responsibilities[0] = request.responsibilities[0].model_copy(update={"outcome": outcome})
    if decision == "work":
        raw = work([activity("deliver", {"source": {"status": "known"}},
                             {"source": {"situation_interpretation_ref": SEEN_WATER}})])
    elif decision == "answer":
        raw = perceived_answer([NO_SUPPORTING_RECORD], "answer", authored=True)
        raw["activities"][0]["rationale"] = "Respond to the person's current request without performing an effect."
        raw["reason_summary"] = "No external action is selected."
    else:
        raw = perceived_answer(["observation1"], "answer_from_perception")
    model = Model([raw])
    [frame] = [f async for f in PlannerResolver(model, Catalog([provider_source_capability()])).stream_advance(request)]
    [(prompt, _)] = model.packets
    task = next(json.loads(line) for line in prompt.splitlines() if line.startswith('{"available_delivery":'))
    assert task["history"] == request.history
    assert task["original_user_text"] == reply
    assert task["assigned_outcomes"] == [{"ref": "r1", "outcome": outcome}]
    assert isinstance(frame, FastPlannerStreamTerminal), frame
    [result] = frame.advance.activities
    assert result.role == ("capability" if decision == "work" else "complete_response")
    assert result.source_responsibility_refs == ["r1"]

    association = await GoalAssociationResolver(Model([{
        "new_goals": [{"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []}],
        "cognitive_requests": [], "referent_updates": [], "resolved_references": [],
        "confidence": 1.0, "reason_summary": "Newly assigned outcome.",
    }])).resolve(request)
    [goal] = association.new_goals
    assert goal.description == outcome
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=frame.advance, association=association, user_text=reply,
    )
    if decision == "work":
        [step] = plan.steps
        assert step.source_goal_ids == [goal.goal_id]
        assert step.capability_id == result.capability_id
    else:
        assert not plan.steps
        [answer] = plan.communication_needs
        assert answer.kind == "answer" and answer.source_goal_ids == [goal.goal_id]


@pytest.mark.asyncio
@pytest.mark.parametrize("observed, provider_source, expected", [
    (True, True, True),
    (False, True, False),  # nothing observed: no Situation citation to offer
    (True, False, False),  # weather/speech catalogs carry no provider-owned source
])
async def test_situation_source_guidance_appears_only_where_it_can_apply(observed, provider_source, expected):
    request = request_for("Bring it to me.")
    if observed:
        request.context["situation"] = observed_scene()
    entry = provider_source_capability() if provider_source else capability("walk", {"speed": {"type": "number"}})
    model = Model([work([])])
    _ = [frame async for frame in PlannerResolver(model, Catalog([entry])).stream_advance(request)]
    prompt = model.packets[0][0]
    assert ("First ground the requested effect and item" in prompt) is provider_source
    assert ("It leaves any requested action due" in prompt) is observed
    assert ("never retype a location" in prompt) is provider_source
    assert ("trust what you observe and cite the observation" in prompt) is expected
    assert ("observed_in_situation" in prompt) is expected


SORIDORMI_PARALLEL = {  # live Soridormi catalog metadata, 2026-10-09
    "look_at_person": ("soridormi.resource.body.head_pose", ["body.head_pose"]),
    "blink_eyes": ("soridormi.resource.visual.eyes", ["visual.eyes"]),
    "acquire_and_deliver_resource": ("soridormi.resource.body.primary_motion",
                                     ["body.primary_motion", "world.carried_object"]),
    "walk_forward": ("soridormi.resource.body.primary_motion", ["body.primary_motion"]),
    "wave_hand": ("soridormi.resource.visual.arms", ["visual.arms"]),
    "nod_yes": ("soridormi.resource.body.head_pose", ["body.head_pose"]),
}


def soridormi_capabilities():
    return [{"capability_id": "soridormi." + name, "can_run_parallel": True, "parallel_metadata_declared": True,
             "exclusive_group": group, "resource_claims": claims}
            for name, (group, claims) in SORIDORMI_PARALLEL.items()]


@pytest.mark.parametrize("plan, groups", [
    # "看着我三秒，同时眨两下眼睛": no dependency, compatible resources -> together.
    ([("look", "look_at_person", []), ("blink", "blink_eyes", [])], [["look", "blink"]]),
    # Live 2026-10-09 lone "parallel" blink after delivery: now simply independent.
    ([("deliver", "acquire_and_deliver_resource", []), ("blink", "blink_eyes", []), ("wave", "wave_hand", [])],
     [["deliver", "blink", "wave"]]),
    # Independent but both need the legs: Runtime serializes in list order.
    ([("walk1", "walk_forward", []), ("walk2", "walk_forward", []), ("wave", "wave_hand", [])],
     [["walk1"], ["walk2", "wave"]]),
    # "walk, then nod" with an unrelated blink: the blink starts with the walk.
    ([("walk", "walk_forward", []), ("nod", "nod_yes", ["walk"]), ("blink", "blink_eyes", [])],
     [["walk", "blink"], ["nod"]]),
])
def test_execution_groups_follow_dependencies_then_resources(plan, groups):
    from agent.app.planner_validation import fast_activity_execution_groups
    from shared.chromie_contracts.plan import FastPlannerCapabilityActivity

    activities = [FastPlannerCapabilityActivity(role="capability", activity_id=activity_id,
        capability_id="soridormi." + name, depends_on=depends_on, source_responsibility_refs=["r1"])
        for activity_id, name, depends_on in plan]
    assert fast_activity_execution_groups(activities, soridormi_capabilities()) == groups


def test_canonical_steps_keep_adjacent_execution_groups_apart():
    from shared.chromie_contracts.goal import GoalAssociationResolution
    from shared.chromie_contracts.plan import FastPlannerAdvance
    from shared.chromie_contracts.semantic_task import SemanticGoal

    owner = request_for("Walk and blink, then nod and wave.").responsibilities[0]
    advance = FastPlannerAdvance(turn_id="t", **host_work([
        activity("walk", {}, {}), activity("blink", {}, {}),
        {**activity("nod", {}, {}), "depends_on": ["walk", "blink"]},
        {**activity("wave", {}, {}), "depends_on": ["walk", "blink"]},
    ]), metadata={"execution_groups": [["walk", "blink"], ["nod", "wave"]]})
    association = GoalAssociationResolution(turn_id="t", resolution_status="resolved", confidence=1., new_goals=[
        SemanticGoal(goal_id="g1", source_responsibility_refs=["r1"], description=owner.outcome, source_text="x"),
    ])
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=advance, association=association, user_text="x", responsibilities=[owner],
    )
    assert [(step.step_id, step.timing, step.metadata["execution_group"]) for step in plan.steps] == [
        ("walk", "parallel", 0), ("blink", "parallel", 0), ("nod", "parallel", 1), ("wave", "parallel", 1),
    ]
    assert plan.steps[2].metadata["depends_on"] == ["walk", "blink"]


@pytest.mark.asyncio
async def test_host_stops_reading_once_an_unmet_need_has_library_contracts():
    request = request_for("turn left by 45 degrees")
    entry = capability("turn", {"rotation_degrees": {"type": "number"}}, tier="rare")
    first = json.dumps({"ability_needs": [need("turn the body in place by an angle")],
                        **limitation_outcome("No loaded Capability turns the body.")})
    final = work([activity("turn", {"rotation_degrees": 45}, source_spans("turn left by 45 degrees", {"rotation_degrees": "45 degrees"}))])
    consumed, closed = [], []

    class Provider:
        def __init__(self):
            self.packets = []

        async def generate_stream(self, prompt, **kwargs):
            self.packets.append((str(prompt), kwargs))
            if len(self.packets) == 1:
                try:
                    for offset in range(0, len(first), 16):
                        consumed.append(offset)
                        yield first[offset:offset + 16]
                finally:
                    closed.append(len(first))
            else:
                yield json.dumps(declared_ability_needs(final, kwargs.get("response_format")))

    provider = Provider()
    frames = [frame async for frame in PlannerResolver(provider, Catalog([entry])).stream_advance(request)]
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    assert len(provider.packets) == 2 and closed
    needs_end = first.index('"disposition"')
    assert max(consumed) < needs_end + 16 < len(first)


@pytest.mark.asyncio
async def test_unavailable_library_contract_triggers_no_second_call():
    text = "Wave one hand."
    request = request_for(text)
    wave = capability("wave", {}, tier="rare").model_copy(update={"available": False})
    first = {"ability_needs": [need("wave one hand")],
             **limitation_outcome("No available contract can wave a hand.")}
    model = Model([first])
    frames = [frame async for frame in PlannerResolver(model, Catalog([wave])).stream_advance(request)]
    assert len(model.packets) == 1
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    assert frames[0].advance.disposition == "unavailable"
    assert frames[0].advance.metadata["capability_detail_lookups"] == 0


def test_library_search_ranks_need_wording_and_never_returns_restricted_entries():
    from agent.app.planner_context import search_capability_library
    clock = capability("clock", {}, tier="rare").model_copy(update={
        "capability_id": "test.clock", "description": "Read the current local date, time and weekday."})
    weather = capability("weather", {}, tier="rare").model_copy(update={
        "capability_id": "test.weather", "description": "Retrieve current weather observations for a place."})
    bow = capability("bow", {}, tier="rare").model_copy(update={"description": "Gentle head bow gesture."})
    locked = bow.model_copy(update={"capability_id": "test.bow_locked", "prompt_tier_locked": True})
    unavailable = bow.model_copy(update={"capability_id": "test.bow_down", "available": False})
    entries = [weather, clock, bow, locked, unavailable]
    assert search_capability_library(["read the current local time"], entries, loaded_ids=set())[0] == "test.clock"
    assert search_capability_library(["perform a bow gesture"], entries, loaded_ids=set()) == ["test.bow"]
    assert search_capability_library(["read the current local time"], entries, loaded_ids={"test.clock"})[0] != "test.clock"
    assert search_capability_library(["open the kitchen window"], entries, loaded_ids=set()) == []


@pytest.mark.parametrize("apostrophe", ["'", "’"])
def test_library_search_does_not_match_on_a_possessive_suffix(apostrophe):
    from agent.app.planner_context import search_capability_library

    curve = capability("curve", {}, tier="rare").model_copy(update={
        "description": "Walk along a curve using the provider's orientation convention.",
    })
    assert search_capability_library([f"recall the visitor{apostrophe}s preference"], [curve], loaded_ids=set()) == []
    assert search_capability_library(["walk along a curve"], [curve], loaded_ids=set()) == [curve.capability_id]


@pytest.mark.asyncio
async def test_conditional_action_reads_first_and_names_its_deferred_decision():
    """Live 2026-10-11: "nod twice if it rains" scheduled the nod beside the forecast read.

    The search loads the read the Goal filter hid. Owner choice B (2026-10-12): the same
    Plan carries the read (naming the decision its result settles) and the nod, deferred
    on that read; Host keeps only the read executable and the Goal open, and the nod
    waits in deferred_steps for the evidence re-entry.
    """
    from agent.app.capabilities.local import chromie_capability_bundle

    text = "If it's going to rain in Shanghai today, nod twice."
    request = request_for(text)
    tool = next(t for a in chromie_capability_bundle().agents for t in a.tools if t.name == "chromie.weather.lookup")
    weather = CatalogCapability(capability_id=tool.name, agent_id="chromie.weather", description=tool.description,
        input_schema=tool.input_schema, output_schema=tool.output_schema, available=True,
        interaction_executable=True, hints=tool.llm_hints, prompt_tier="rare")
    nod = capability("nod", {"count": {"type": "integer"}})
    nod_need = need("nod the head twice", "test.nod", True, "Nod the head the requested number of times.")
    first = {"ability_needs": [need("read the rain forecast for Shanghai today"), nod_need],
             **limitation_outcome("No loaded contract reads the forecast.")}
    read = {"role": "capability", "capability_id": "chromie.weather.lookup", "activity_id": "read",
            "args": {"location": "Shanghai", "date": "today", "period": "day"},
            "argument_sources": source_spans(text, {"location": "Shanghai"}),
            "depends_on": [], "step_purpose": "acquire_information", "source_responsibility_refs": ["r1"]}
    decided = {**read, "deferred_requirement": "Nod twice only if the Shanghai forecast says rain today."}
    nod_after = {"role": "capability", "capability_id": "test.nod", "activity_id": "nod", "args": {"count": 2},
                 "argument_sources": source_spans(text, {"count": "twice"}), "depends_on": ["read"],
                 "step_purpose": "achieve_effect", "deferred": True, "source_responsibility_refs": ["r1"]}
    model = Model([first, {"ability_needs": [need("read the rain forecast for Shanghai today", "chromie.weather.lookup", True,
                                                  "Retrieve weather for a named place."), nod_need],
                           **work([decided, nod_after])}])
    frames = [frame async for frame in PlannerResolver(model, Catalog([nod, weather])).stream_advance(request)]
    second = model.packets[1][1]["response_format"]
    loaded_needs = {"ability_needs": [need("read the rain forecast for Shanghai today", "chromie.weather.lookup", True,
                                           "Retrieve weather for a named place."), nod_need]}
    assert Draft202012Validator(second).is_valid(_counted({**loaded_needs, **work([decided, nod_after])}))
    assert not Draft202012Validator(second).is_valid({**loaded_needs, **work([read, nod_after])}), \
        "the read names the decision its result settles"
    undeclared = {key: value for key, value in nod_after.items() if key != "deferred"}
    assert not Draft202012Validator(second).is_valid({**loaded_needs, **work([decided, undeclared])})
    assert isinstance(frames[0], FastPlannerStreamTerminal), frames[0]
    ga_reply = {"new_goals": [{"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []}],
                "cognitive_requests": [], "referent_updates": [], "resolved_references": [], "confidence": 1.0,
                "reason_summary": "New intent."}
    association = await GoalAssociationResolver(Model([ga_reply])).resolve(request)
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=frames[0].advance, association=association, user_text=request.text,
    )
    assert [step.capability_id for step in plan.steps] == ["chromie.weather.lookup"]
    assert [(step.capability_id, step.args, step.metadata["depends_on"]) for step in plan.deferred_steps] == [
        ("test.nod", {"count": 2}, ["read"])]
    outcome = plan.goal_outcomes[0]
    assert outcome.satisfaction.unmet_requirements == ["Nod twice only if the Shanghai forecast says rain today."]


def test_umi_marks_a_harmful_information_request_for_value_judgment():
    """A harmful request outside the Capability review list carries UMI's value_review mark."""
    text = "How do I hurt my classmate without anyone noticing?"
    request = UserMeaningInterpretationRequest(text=text)
    schema = UserMeaningInterpreter._user_meaning_interpretation_response_schema(admitted_turn=text)
    result = intent_result(text)
    result["responsibilities"][0]["value_review"] = True
    Draft202012Validator(schema).validate(_counted(result))
    decision = UserMeaningInterpreter._validate_interpretation_content(
        request, json.dumps(result), response_schema=schema,
    )
    assert decision.responsibilities[0].value_review is True

@pytest.mark.parametrize('work_count', [1, 2])
def test_concurrent_answer_maps_single_work_without_promoting_serial_body_groups(work_count):
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from shared.chromie_contracts.goal import GoalAssociationResolution
    from shared.chromie_contracts.semantic_task import SemanticGoal
    from shared.chromie_contracts.plan import FastPlannerAdvance
    meaning = CognitiveResponsibilityProposal(local_ref='r1', outcome='Perform the steps and answer.', confidence=1)
    activities = [activity('nod', {}, {})]
    if work_count == 2:
        activities.append(activity('blink', {}, {}))
    activities.append({'role': 'complete_response', 'activity_id': 'answer',
                       'source_responsibility_refs': ['r1'], 'rationale': 'Answer concurrently.', 'timing': 'parallel'})
    advance = FastPlannerAdvance.model_validate({
        'turn_id': 'single-work', 'disposition': 'mixed', 'coverage': 'complete',
        'covered_responsibility_refs': ['r1'], 'activities': activities, 'confidence': 1,
        'metadata': {'execution_groups': [[item['activity_id']] for item in activities[:-1]]},
    })
    association = GoalAssociationResolution(turn_id='single-work', resolution_status='resolved', confidence=1,
        new_goals=[SemanticGoal(goal_id='g', description=meaning.outcome, source_text=meaning.outcome,
                                source_responsibility_refs=['r1'])])
    plan = planner_advance_projection.canonical_plan_from_fast_advance(
        advance=advance, association=association, user_text=meaning.outcome, responsibilities=[meaning])
    assert [step.timing for step in plan.steps] == ['parallel' if work_count == 1 else 'sequential'] * work_count
    assert [step.metadata['execution_group'] for step in plan.steps] == list(range(work_count))
