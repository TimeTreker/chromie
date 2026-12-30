from __future__ import annotations
import json
import copy
from typing import Any
import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaValidationError
from agent.app.capabilities.catalog import CatalogCapability
from agent.app.planner import PlannerResolver
from agent.app.planner_model_contract import PlannerDTOContractError
from agent.app.planner_fast_validation import (
    AuthoritativeGroundingValidationError, validate_fast_advance_output, validate_fast_work_schema,
)
from agent.app.planner_prompt import fast_advance_capability_prompt_projection, fast_advance_layered_prompt, fast_advance_semantic_capability_projection, fast_advance_streaming_capability_prompt_projection, fast_responsibility_decision_projection, fast_streaming_advance_system_prompt, planner_interaction_context_projection
from agent.app.planner_schema import fast_streaming_advance_response_schema
from orchestrator.runtime.cognitive_runtime import (
    CognitiveStageFailure,
    CognitiveRuntimePolicy,
    GoalDrivenRuntimeCoordinator,
)
from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal, CognitiveWorkRequest, UserMeaningUncertainty
from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput, FastPlannerStreamFailure, FastPlannerStreamTerminal
from tests.cognitive_runtime_test_support import admitted_core, new_goal_association, respond_plan
from benchmarks.datasets.fast_planner_daily_life.qualification import declared_ability_needs, declared_ability_needs_text

class _Catalog:

    def __init__(self, entries: list[CatalogCapability] | None=None) -> None:
        self.entries = list(entries or [])

    async def prompt_entries(self, *, scope: str, refresh: bool) -> list[Any]:
        del scope, refresh
        return self.entries

class _StreamingModel:

    def __init__(self, chunks: list[str]) -> None:
        self.chunks = chunks
        self.calls = 0
        self.last_prompt: Any = None
        self.last_kwargs: dict[str, Any] = {}

    async def generate_stream(self, *args: Any, **kwargs: Any):
        self.last_prompt = args[0]
        self.last_kwargs = kwargs
        self.calls += 1
        whole = "".join(self.chunks)
        adapted = declared_ability_needs_text(whole, kwargs.get("response_format"))
        if adapted != whole:
            yield adapted
            return
        for chunk in self.chunks:
            yield chunk

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any]:
        value = json.loads(text)
        assert isinstance(value, dict)
        return value

def _request() -> CognitiveWorkRequest:
    return CognitiveWorkRequest(sid='turn-stream', text='你好', language='zh-CN', responsibilities=[CognitiveResponsibilityProposal(local_ref='reply', outcome='reply to the greeting',  confidence=0.98)], interpretation_confidence=0.98, context={})


@pytest.mark.parametrize(("value", "accepted"), [
    (2, True), ("read", True), (1, False), ("unknown", False), (True, False),
])
def test_fast_work_schema_preserves_exclusive_matches_and_failure_details(value, accepted):
    schema = {
        "$defs": {"positive": {"type": "integer", "minimum": 1}},
        "properties": {"selection": {"oneOf": [
            {"$ref": "#/$defs/positive"},
            {"anyOf": [{"const": 1}, {"const": "read"}, {"type": "string", "pattern": "^read$"}]},
        ]}},
    }
    raw = {"selection": value}
    if accepted:
        validate_fast_work_schema(schema, raw)
        return
    with pytest.raises(SchemaValidationError) as standard:
        Draft202012Validator(schema).validate(raw)
    with pytest.raises(SchemaValidationError) as actual:
        validate_fast_work_schema(schema, raw)
    assert actual.value.message == standard.value.message
    assert actual.value.absolute_path == standard.value.absolute_path
    assert [e.message for e in actual.value.context] == [e.message for e in standard.value.context]


def test_capability_argument_decoder_order_matches_sorted_catalog_recursively():
    arguments = {"type": "object", "properties": {
        "zeta": {"type": "number"},
        "alpha": {"type": "array", "items": {"type": "object", "properties": {
            "z": {"type": "number"}, "a": {"type": "string"}}, "required": ["z", "a"]}},
    }, "required": ["zeta", "alpha"], "additionalProperties": False}
    capability = {"capability_id": "test.object", "input_schema": arguments}
    schema = fast_streaming_advance_response_schema(["r1"], capabilities=[capability])
    found = []

    def visit(node):
        if isinstance(node, dict):
            properties = node.get("properties", {})
            if properties.get("capability_id", {}).get("enum") == ["test.object"]:
                found.append(properties["args"])
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(schema)
    assert found
    for compiled in found:
        assert list(compiled["properties"]) == ["alpha", "zeta"]
        assert list(compiled["properties"]["alpha"]["items"]["properties"]) == ["a", "z"]
        example = {"zeta": 0.2, "alpha": [{"z": 10, "a": "same source value"}]}
        Draft202012Validator(arguments).validate(_counted(example))
        Draft202012Validator(compiled).validate(_counted(example))
    assert list(arguments["properties"]) == ["zeta", "alpha"]

def _valid_output() -> dict[str, Any]:
    # A greeting needs no Capability, so the need-first prefix is empty.
    return {"ability_needs": [], "responsibility_decisions": {"reply": {"decision": "answer", "missing": []}},
        "disposition": "respond", "coverage": "complete", "covered_responsibility_refs": ["reply"],
        "activities": [{"role": "complete_response", "activity_id": "greeting-need", "source_responsibility_refs": ["reply"],
            "timing": "parallel", "rationale": "An ordinary greeting can be returned from context."}], "confidence": 1.0, "unresolved": [], "reason_summary": "Establish an ordinary greeting obligation."}


def _counted(payload):
    """A Work output states its Activity count before the Activities (2026-10-14).

    Each work, clarify or unavailable decision also states whether the needed abilities
    fit (2026-10-23), false exactly for unavailable.
    """
    if isinstance(payload, dict) and "activities" in payload:
        payload = {"plan_relation": "exact", **payload}
    # Fixture-only one-to-one wire encoding; the semantic timing choice is unchanged.
    if isinstance(payload, dict) and isinstance(payload.get("activities"), list):
        from agent.app.planner_model_contract import NEED_TIMING_WIRE_VALUES
        payload = copy.deepcopy(payload)
        encoded = {value: wire for wire, value in NEED_TIMING_WIRE_VALUES.items()}
        for activity in payload["activities"]:
            if activity.get("role") in {"complete_response", "clarification"} and activity.get("timing") in encoded:
                activity["timing"] = encoded[activity["timing"]]
    if isinstance(payload, dict) and isinstance(payload.get("responsibility_decisions"), dict):
        payload = {**payload, "responsibility_decisions": {
            ref: ({"needed_abilities_fit": item["decision"] != "unavailable", **item}
                  if isinstance(item, dict) and item.get("decision") in {"work", "answer", "clarify", "unavailable"}
                  and "needed_abilities_fit" not in item else item)
            for ref, item in payload["responsibility_decisions"].items()}}
    if not isinstance(payload, dict) or "activity_count" in payload or not isinstance(payload.get("activities"), list):
        return payload
    counted = {}
    for key, value in payload.items():
        if key == "activities":
            counted["activity_count"] = len(value)
        counted[key] = value
    return counted


def _uncounted(payload):
    """Production takes the count before the DTO (``take_activity_count``)."""
    from agent.app.planner_model_contract import decode_need_timings
    result = copy.deepcopy({key: value for key, value in payload.items() if key != "activity_count"})
    if "activity_count" in payload:
        decode_need_timings(result)
    return result


def _wire_output(payload):
    return json.dumps(_counted(payload), ensure_ascii=False)


@pytest.mark.parametrize("with_needs", [False, True])
@pytest.mark.parametrize("source_kind", ["unresolved_meaning", "execution_input"])
@pytest.mark.parametrize("sources", [
    [], ["safe_default"], ["capability_schema"], ["authoritative_context"],
    ["authoritative_context", "safe_default"],
    ["authoritative_context", "capability_schema"],
    ["authoritative_context", "capability_schema", "trusted_observation", "trusted_query", "owner_preference", "safe_default"],
])
def test_native_clarification_requires_owned_resolution_sources(source_kind, sources, with_needs):
    from agent.app.clients.sglang_protocol import build_sglang_chat_payload
    from agent.app.planner_model_contract import need_first_response_schema
    from agent.app.inference_compute import CognitionComputeClass
    from shared.chromie_contracts.core_interpretation import UserMeaningUncertainty
    from shared.chromie_contracts.plan import PlannerInformationGap

    responsibility = CognitiveResponsibilityProposal(local_ref="r1", outcome="Get weather for the requested place",
         confidence=0.9)
    uncertainty = UserMeaningUncertainty(local_ref="u1", kind="referent", description="Which place", responsibility_refs=["r1"])
    capability = {"capability_id": "test.weather", "input_schema": {"type": "object",
        "properties": {"location": {"type": "string"}}, "required": ["location"]}}
    schema = fast_streaming_advance_response_schema(["r1"], responsibilities=[responsibility], capabilities=[capability],
        meaning_uncertainties=[uncertainty] if source_kind == "unresolved_meaning" else [])
    if with_needs:
        schema = need_first_response_schema(schema, ["test.weather"])
    gap = {"gap_id": "place", "description": "Which place", "required_for": ["location"],
        "preferred_resolution": "ask_user", "source_kind": source_kind,
        "source_reference": "Which place" if source_kind == "unresolved_meaning" else "test.weather",
        "resolution_sources_considered": sources}
    raw = {"responsibility_decisions": {"r1": {"decision": "clarify", "missing": []}},
        "disposition": "clarify", "coverage": "partial", "covered_responsibility_refs": ["r1"],
        "activities": [{"role": "clarification", "activity_id": "ask", "source_responsibility_refs": ["r1"],
                        "information_gaps": [gap]}], "confidence": 0.9, "unresolved": ["Which place"], "reason_summary": "Missing place."}
    need = {"need": "read the forecast for a named place", "closest_loaded": "test.weather",
            "closest_loaded_does": "Weather lookup for a place", "fits": True}
    if with_needs:
        raw = {"ability_needs": [need], **raw}
    try:
        PlannerInformationGap.model_validate(gap)
        expected = True
    except ValueError:
        expected = False
    wire = build_sglang_chat_payload(model="fixed", messages=[], compute_class=CognitionComputeClass.REALTIME,
        options={}, response_format=schema, stream=True, priority_step=100)["response_format"]["json_schema"]["schema"]
    for contract in (schema, wire):
        assert Draft202012Validator(contract).is_valid(_counted(raw)) == expected
    if expected and "capability_schema" in sources:
        # Source order is not semantic. The native decoder may choose an order,
        # but canonical validation must continue accepting existing valid DTOs.
        gap["resolution_sources_considered"] = list(reversed(sources))
        PlannerInformationGap.model_validate(gap)
        assert Draft202012Validator(schema).is_valid(_counted(raw))
        assert not Draft202012Validator(wire).is_valid(_counted(raw))
    if with_needs and expected:
        assert not Draft202012Validator(wire).is_valid({**raw, "ability_needs": [{**need, "closest_loaded": "test.indexed"}]})
        assert not Draft202012Validator(wire).is_valid({key: value for key, value in raw.items() if key != "ability_needs"})


@pytest.mark.asyncio
@pytest.mark.parametrize('gap', ['actor', 'destination_location', '目标对象尚未确定'])
@pytest.mark.parametrize('preserve_gap', [False, True])
async def test_terminal_cannot_drop_gi_meaning_gap(gap: str, preserve_gap: bool) -> None:
    """Replay the laptop's accepted shake plan with unresolved WHAT contrasts."""
    responsibility = CognitiveResponsibilityProposal(local_ref='r1', outcome='shake head twice',  bindings={'count': 2}, confidence=0.5)
    request = CognitiveWorkRequest(sid='unresolved-shake', text='摇两下头。', language='zh-CN', responsibilities=[responsibility], meaning_uncertainties=[{"local_ref": "u1", "kind": "referent", "description": gap, "responsibility_refs": ["r1"]}], interpretation_confidence=0.5)
    output = {'disposition': 'execute', 'coverage': 'complete', 'covered_responsibility_refs': ['r1'], 'activities': [{'role': 'capability', 'capability_id': 'soridormi.shake_no', 'activity_id': 'act_shake_head_twice', 'args': {'count': 2}, 'depends_on': [], 'source_responsibility_refs': ['r1']}], 'confidence': 1.0, 'unresolved': [], 'reason_summary': 'Execute head shake twice as requested'}
    if preserve_gap:
        output['disposition'] = 'clarify'
        output['coverage'] = 'partial'
        output['unresolved'] = [gap]
        output['activities'] = [{'activity_id': 'ask-meaning', 'role': 'clarification', 'source_responsibility_refs': ['r1'], 'information_gaps': [{'gap_id': 'missing-meaning', 'description': gap, 'required_for': [gap], 'preferred_resolution': 'ask_user', 'source_kind': 'unresolved_meaning', 'source_reference': gap, 'resolution_sources_considered': ['authoritative_context']}]}]
    model = _StreamingModel([_wire_output(output)])
    catalog = _Catalog([_nod_catalog_capability().model_copy(update={'capability_id': 'soridormi.shake_no', 'description': 'Shake head twice.'})])
    frames = [frame async for frame in PlannerResolver(model, catalog).stream_advance(request)]
    assert model.calls == 1
    if preserve_gap:
        assert isinstance(frames[-1], FastPlannerStreamTerminal)
        assert frames[-1].advance.disposition == 'clarify'
    else:
        assert isinstance(frames[-1], FastPlannerStreamFailure)
        assert frames[-1].failure_domain == 'model_contract'
        assert not frames[-1].retryable
        assert not any((isinstance(frame, FastPlannerStreamTerminal) for frame in frames))

@pytest.mark.parametrize('preserve_all', [False, True])
@pytest.mark.parametrize('independent', [False, True])
def test_meaning_gaps_preserve_independent_terminal_work(preserve_all: bool, independent: bool) -> None:
    responsibilities = [CognitiveResponsibilityProposal(local_ref=ref, outcome=outcome,  bindings={'count': 2}, confidence=0.9) for ref, outcome in [('r1', 'shake the indicated head twice'), ('r2', 'nod twice')]]
    request = CognitiveWorkRequest(sid='mixed-meaning', text='让那个摇两下头，你点两下头。', responsibilities=responsibilities, meaning_uncertainties=[{'local_ref': f'u{i}', 'kind': 'referent', 'description': name, 'responsibility_refs': ['r1']} for i, name in enumerate(['actor', 'target_identity'])])
    gaps = [{'gap_id': f'gap-{name}', 'description': name, 'blocking': True, 'resolved': False, 'required_for': [name], 'preferred_resolution': 'ask_user', 'source_kind': 'unresolved_meaning', 'source_reference': name, 'resolution_sources_considered': ['authoritative_context']} for name in ([item.description for item in request.meaning_uncertainties] if preserve_all else ['actor'])]
    raw = {'responsibility_decisions': {'r1': {'decision': 'clarify', 'missing': []}, 'r2': {'decision': 'work', 'missing': []}}, 'disposition': 'mixed', 'coverage': 'complete', 'covered_responsibility_refs': ['r1', 'r2'], 'activities': [{'activity_id': 'ask-meaning', 'role': 'clarification', 'timing': 'sequential', 'source_responsibility_refs': ['r1'], 'information_gaps': gaps}, {'activity_id': 'nod', 'role': 'capability', 'capability_id': 'soridormi.nod_yes', 'args': {'count': 2}, 'depends_on': [], 'source_responsibility_refs': ['r2'] if independent else ['r1', 'r2']}], 'confidence': 0.9, 'unresolved': [item.description for item in request.meaning_uncertainties], 'reason_summary': 'Clarify the first request; perform the independent nod.'}
    capabilities = [_nod_catalog_capability().model_dump(mode='json')]
    output = FastPlannerAdvanceModelOutput.model_validate(raw)
    if preserve_all and independent:
        validate_fast_advance_output(output, request=request, responsibilities=responsibilities, capabilities=capabilities)
        schema = fast_streaming_advance_response_schema(['r1', 'r2'], responsibilities=responsibilities, capabilities=capabilities, meaning_uncertainties=request.meaning_uncertainties)
        Draft202012Validator(schema).validate(_counted(raw))
    else:
        with pytest.raises(AuthoritativeGroundingValidationError):
            validate_fast_advance_output(output, request=request, responsibilities=responsibilities, capabilities=capabilities)

def test_needed_abilities_fit_selects_the_decision_before_it_is_written() -> None:
    """Every ability need fit, yet "把那个拿给我" named the referent as missing (live 2026-10-22).

    Whether the needed abilities fit is stated first: true opens work or clarify, false only
    unavailable. A speech-only Responsibility, which cannot be a limitation, states nothing.
    """
    nod = CognitiveResponsibilityProposal(local_ref='r1', outcome='nod at the indicated person twice',  bindings={'count': 2}, confidence=0.9)
    reply = CognitiveResponsibilityProposal(local_ref='r2', outcome='say hello',   confidence=0.9)
    uncertainty = [UserMeaningUncertainty(local_ref='u1', kind='referent', description='which person 那个 is', responsibility_refs=['r1'])]
    schema = fast_streaming_advance_response_schema(['r1', 'r2'], responsibilities=[nod, reply], capabilities=[_nod_catalog_capability().model_dump(mode='json')], meaning_uncertainties=uncertainty)
    decisions = schema['properties']['responsibility_decisions']['properties']
    offered = {(branch['properties']['needed_abilities_fit'].get('enum') or [branch['properties']['needed_abilities_fit'].get('const')])[0]: branch['properties']['decision']['enum'] for branch in decisions['r1']['oneOf']}
    assert offered == {True: ['work', 'answer', 'clarify'], False: ['unavailable']}
    assert all(list(branch['properties'])[:2] == ['needed_abilities_fit', 'decision'] for branch in decisions['r1']['oneOf'])
    assert 'needed_abilities_fit' in json.dumps(decisions['r2'])
    # The live shape: one fetch-like Responsibility whose referent UMI left uncertain.
    alone = fast_streaming_advance_response_schema(['r1'], responsibilities=[nod], capabilities=[_nod_catalog_capability().model_dump(mode='json')], meaning_uncertainties=uncertainty)
    validator = Draft202012Validator(alone)
    gaps = [{'gap_id': 'gap-person', 'description': 'which person 那个 is', 'blocking': True, 'resolved': False, 'required_for': ['which person 那个 is'], 'preferred_resolution': 'ask_user', 'source_kind': 'unresolved_meaning', 'source_reference': 'which person 那个 is', 'resolution_sources_considered': ['authoritative_context']}]
    clarify = {'responsibility_decisions': {'r1': {'needed_abilities_fit': True, 'decision': 'clarify', 'missing': []}}, 'disposition': 'clarify', 'coverage': 'complete', 'covered_responsibility_refs': ['r1'], 'activities': [{'activity_id': 'ask-who', 'role': 'clarification', 'timing': 'sequential', 'source_responsibility_refs': ['r1'], 'information_gaps': gaps}], 'confidence': 0.9, 'unresolved': ['which person 那个 is'], 'reason_summary': 'Ask who is meant.'}
    assert validator.is_valid(_counted(clarify))
    lacking = {**clarify, 'responsibility_decisions': {'r1': {'needed_abilities_fit': False, 'decision': 'unavailable', 'missing': ['nod at a person']}}, 'disposition': 'unavailable', 'coverage': 'uncertain', 'activities': [], 'unresolved': ['nod at a person']}
    assert validator.is_valid(_counted(lacking))
    contradiction = {**lacking, 'responsibility_decisions': {'r1': {'needed_abilities_fit': True, 'decision': 'unavailable', 'missing': ['which person 那个 is']}}}
    assert not validator.is_valid(_counted(contradiction))
    with pytest.raises(ValueError):
        FastPlannerAdvanceModelOutput.model_validate(contradiction)
    unstated = {**clarify, 'responsibility_decisions': {'r1': {'decision': 'clarify', 'missing': []}}}
    assert not validator.is_valid({**unstated, 'activity_count': 1})
    # A fixture authored before the field declares it from its own decision.
    assert declared_ability_needs(unstated, alone)['responsibility_decisions'] == clarify['responsibility_decisions']


def _body_request() -> tuple[CognitiveWorkRequest, CognitiveResponsibilityProposal]:
    responsibility = CognitiveResponsibilityProposal(local_ref='walk', outcome='walk forward for ten seconds',  bindings={'duration_s': 10}, confidence=0.99)
    return (CognitiveWorkRequest(sid='turn-stream-walk', text='向前走十秒', language='zh-CN', responsibilities=[responsibility], interpretation_confidence=0.99, context={}), responsibility)

def _walk_capability() -> dict[str, Any]:
    return {'capability_id': 'soridormi.walk_forward', 'description': 'Walk the robot forward for the supplied duration.', 'input_schema': {'type': 'object', 'properties': {'duration_s': {'type': 'number', 'minimum': 0.1}}, 'required': ['duration_s'], 'additionalProperties': False}, 'effects': ['locomotion'], 'hints': {'semantic_type': 'body_action'}}


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["zh_left", "zh_right", "en_literal", "en_case_only", "missing", "foreign_span"])
async def test_streamed_string_argument_mapping_preserves_source_ownership(variant):
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    literal = variant in {"en_literal", "en_case_only"}
    direction = "right" if variant == "zh_right" else "left"
    outcome = "turn left" if literal else ("向右转" if direction == "right" else "向左转")
    text = "Hello, turn left." if literal else "你好，" + outcome + "。"
    tokens = user_turn_source_tokens(text)
    start = next(item["ref"] for item in tokens if item["surface"] == ("turn" if literal else "向"))
    selected = next(item["ref"] for item in tokens if item["surface"] == ("left" if literal else "右" if direction == "right" else "左"))
    request = CognitiveWorkRequest(
        sid="source-owner", text=text, language="en-US" if literal else "zh-CN",
        interpretation_confidence=1,
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="turn", outcome="turn LEFT" if variant == "en_case_only" else outcome,
             confidence=1,
            source_evidence={"source_start_token_ref": start, "source_end_token_ref": tokens[-1]["ref"]},
        )],
    )
    capability = CatalogCapability(
        capability_id="soridormi.turn_in_place", agent_id="capability_agent",
        description="Turn left or right in place.", available=True, interaction_executable=True,
        prompt_tier="common", effects=["locomotion"], hints={"semantic_type": "body_action"},
        input_schema={"type": "object", "properties": {
            "direction": {"type": "string", "enum": ["left", "right"]},
            "duration_s": {"type": "number", "default": 2.0},
        }, "required": ["direction"], "additionalProperties": False},
    )
    sources = {} if literal or variant == "missing" else {"direction": {
        "source_start_token_ref": "t0" if variant == "foreign_span" else selected,
        "source_end_token_ref": "t0" if variant == "foreign_span" else selected,
    }}
    raw = {"activities": [{"role": "capability", "activity_id": "turn", "capability_id": capability.capability_id,
        "args": {"direction": direction}, "argument_sources": sources, "depends_on": [],
        "source_responsibility_refs": ["turn"]}], "disposition": "execute", "coverage": "complete",
        "covered_responsibility_refs": ["turn"], "confidence": 1,
        "unresolved": [], "reason_summary": "Realize the requested turn."}
    model = _StreamingModel([json.dumps(raw)])
    events = [event async for event in PlannerResolver(model, _Catalog([capability])).stream_advance(request)]
    assert model.calls == 1
    assert len(events) == 1
    schema = model.last_kwargs["response_format"]
    sent = declared_ability_needs(raw, schema)
    for contract in (schema, {"$defs": schema.get("$defs", {}), "oneOf": schema["oneOf"]}):
        # A span outside the Responsibility's own words is no longer even offered (2026-10-23).
        assert Draft202012Validator(contract).is_valid(_counted(sent)) is (variant not in {"missing", "foreign_span"})
    if variant in {"missing", "foreign_span"}:
        assert isinstance(events[0], FastPlannerStreamFailure)
        assert events[0].failure_class == "fast_stream_contract_invalid"
        assert events[0].failure_stage == "before_commit"
    else:
        assert isinstance(events[0], FastPlannerStreamTerminal)
        activity, = events[0].advance.activities
        assert activity.args == {"direction": direction}
        assert {name: span.model_dump() for name, span in activity.argument_sources.items()} == sources

def _walk_catalog_capability() -> CatalogCapability:
    return CatalogCapability(capability_id='soridormi.walk_forward', agent_id='capability_agent', description='Walk the robot forward for the supplied duration.', input_schema=_walk_capability()['input_schema'], effects=['locomotion'], available=True, interaction_executable=True, prompt_tier='common', hints={'semantic_type': 'body_action'})

def _look_at_person_catalog_capability() -> CatalogCapability:
    return CatalogCapability(capability_id='soridormi.look_at_person', agent_id='capability_agent', description='Look at a person identified by a trusted target reference.', input_schema={'type': 'object', 'properties': {'target_ref': {'type': 'string', 'minLength': 1}}, 'required': ['target_ref'], 'additionalProperties': False}, effects=['physical_motion'], available=True, interaction_executable=True, prompt_tier='common', behavior_domains=['social_attention', 'orientation'], can_run_parallel=True, parallel_metadata_declared=True, exclusive_group='body.head', resource_claims=['body.head'], hints={'argument_realization': {'person_addressee_target': {'source_entity_type': 'addressee', 'planner_owned': True, 'arguments': ['target_ref'], 'minimum_arguments': 1, 'contract': 'Copy target_ref only from current trusted target evidence.'}}})

def _nod_catalog_capability() -> CatalogCapability:
    return CatalogCapability(capability_id='soridormi.nod_yes', agent_id='capability_agent', description='Perform a bounded affirmative head nod.', input_schema={'type': 'object', 'properties': {'count': {'type': 'integer', 'minimum': 1}}, 'required': ['count'], 'additionalProperties': False}, effects=['physical_motion'], available=True, interaction_executable=True, prompt_tier='common', can_run_parallel=True, parallel_metadata_declared=True, exclusive_group='body.head', resource_claims=['body.head'])

@pytest.mark.asyncio
async def test_nod_count_binding_evidence_wrapper_is_semantically_equal_to_scalar_arg() -> None:
    request = CognitiveWorkRequest(
        sid="nod-count-evidence-wrapper",
        text="nod your head 5 times, please",
        language="en-US",
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1",
            outcome="nod your head 5 times",


            bindings={"count": {"value": 5, "source_evidence": "t3"}},
            confidence=1.0,
        )],
        interpretation_confidence=1.0,
    )
    raw = {
        "disposition": "execute",
        "coverage": "complete",
        "covered_responsibility_refs": ["r1"],
        "activities": [{
            "activity_id": "nod-five",
            "role": "capability",
            "capability_id": "soridormi.nod_yes",
            "args": {"count": 5},
            "depends_on": [],
            "source_responsibility_refs": ["r1"],
        }],
        "confidence": 1.0,
        "unresolved": [],
        "reason_summary": "Perform exactly five nods.",
    }
    model = _StreamingModel([_wire_output(raw)])
    frames = [
        frame
        async for frame in PlannerResolver(
            model, _Catalog([_nod_catalog_capability()])
        ).stream_advance(request)
    ]

    assert isinstance(frames[-1], FastPlannerStreamTerminal)
    assert frames[-1].advance.activities[0].args == {"count": 5}
    assert request.responsibilities[0].bindings == {"count": 5}


def _blink_social_catalog_capability() -> CatalogCapability:
    return CatalogCapability(capability_id='soridormi.blink_eyes', agent_id='capability_agent', description='Blink as an optional visual social expression.', input_schema={'type': 'object', 'properties': {'count': {'type': 'integer', 'minimum': 1, 'default': 2}}, 'additionalProperties': False}, effects=['visual_expression'], available=True, interaction_executable=True, prompt_tier='common', behavior_domains=['social_attention', 'facial_expression'], can_run_parallel=True, parallel_metadata_declared=True, exclusive_group='visual.eyes', resource_claims=['visual.eyes'])

def _look_request() -> CognitiveWorkRequest:
    return CognitiveWorkRequest(sid='turn-stream-look', text='看着我三秒', language='zh-CN', responsibilities=[CognitiveResponsibilityProposal(local_ref='look', outcome='look at the addressee',   bindings={'addressee': '我'}, confidence=1.0)], interpretation_confidence=1.0, context={'active_user_target': {'source': 'live_perception', 'target_ref': 'current_speaker', 'relative_direction': 'front', 'confidence': 1.0, 'evidence_refs': ['scenario:current-speaker']}})

def _look_output(*, target_ref: str) -> dict[str, Any]:
    return {'disposition': 'execute', 'coverage': 'complete', 'covered_responsibility_refs': ['look'], 'activities': [{'role': 'capability', 'capability_id': 'soridormi.look_at_person', 'activity_id': 'look-at-speaker', 'args': {'target_ref': target_ref}, 'depends_on': [], 'source_responsibility_refs': ['look']}], 'confidence': 1.0, 'unresolved': [], 'reason_summary': 'Look at the trusted current speaker target.'}


@pytest.mark.asyncio
@pytest.mark.parametrize("relation,separate", [("alternative", False), ("exact", False), ("exact", True)])
async def test_primary_work_with_unmet_ability_must_offer_changed_scope(relation, separate):
    request = _look_request()
    request.text = "看着我，同时哼一段曲子"
    request.responsibilities = [request.responsibilities[0].model_copy(
        update={"outcome": "Look at me while humming a tune."},
    )]
    raw = _look_output(target_ref="current_speaker")
    raw.update(plan_relation=relation, reason_summary="Humming is unavailable. Only looking is proposed.")
    raw["ability_needs"] = [
        {"need": "look at the requester", "closest_loaded": "soridormi.look_at_person",
         "closest_loaded_does": "look at a trusted target", "fits": True},
        {"need": "hum a tune", "closest_loaded": "none", "closest_loaded_does": "none", "fits": False},
    ]
    if separate:
        request.text = "看着我。另外，如果能哼歌，就哼一段。"
        request.responsibilities = [
            request.responsibilities[0].model_copy(update={"outcome": "Look at me."}),
            CognitiveResponsibilityProposal(local_ref="hum", outcome="Separately hum if available.", confidence=1),
        ]
        raw.update(disposition="mixed", covered_responsibility_refs=["look", "hum"],
                   reason_summary="Looking is independent. Humming is unavailable.")
        raw["responsibility_decisions"] = {
            "look": {"decision": "work", "missing": []},
            "hum": {"decision": "unavailable", "missing": ["humming capability"]},
        }
    model = _StreamingModel([_wire_output(raw)])
    frames = [frame async for frame in PlannerResolver(
        model, _Catalog([_look_at_person_catalog_capability()]),
    ).stream_advance(request)]
    assert model.calls == 1
    for shape in model.last_kwargs["response_format"]["oneOf"]:
        assert "plan_relation" in shape["required"]
        names = list(shape["properties"])
        assert names.index("plan_relation") < names.index("responsibility_decisions")
    if relation == "alternative" or separate:
        assert isinstance(frames[-1], FastPlannerStreamTerminal)
        assert frames[-1].advance.plan_relation == relation
        assert frames[-1].advance.reason_summary == raw["reason_summary"]
    else:
        assert isinstance(frames[-1], FastPlannerStreamFailure)
        # The native schema now rejects this before DTO validation.
        assert frames[-1].failure_stage == "before_commit"
        assert frames[-1].failure_class == "fast_stream_contract_invalid"
        assert frames[-1].error_type == "ValidationError"

def _structured_resource_catalog_capability() -> CatalogCapability:
    realization = {'physical_resource_entity': {'source_entity_type': 'entity', 'planner_owned': True, 'arguments': ['resource'], 'minimum_arguments': 1, 'contract': 'Conserve the exact entity inside resource.'}, 'physical_resource_location': {'source_entity_type': 'location', 'planner_owned': True, 'arguments': ['source'], 'minimum_arguments': 1, 'contract': 'Conserve the exact location inside source.'}, 'physical_resource_distance': {'source_entity_type': 'distance', 'planner_owned': True, 'arguments': ['source'], 'minimum_arguments': 1, 'contract': 'Conserve the exact distance inside source.'}, 'physical_resource_recipient': {'source_entity_type': 'recipient', 'planner_owned': True, 'arguments': ['recipient'], 'minimum_arguments': 1, 'contract': 'Conserve the exact recipient inside recipient.'}}
    return CatalogCapability(capability_id='soridormi.acquire_and_deliver_resource', agent_id='capability_agent', description='Acquire and deliver a physical resource.', input_schema={'type': 'object', 'properties': {'resource': {'type': 'object', 'properties': {'kind': {'type': 'string', 'enum': ['physical_object']}, 'description': {'type': 'string', 'minLength': 1}}, 'required': ['kind', 'description'], 'additionalProperties': False}, 'source': {'type': 'object', 'properties': {'status': {'type': 'string', 'enum': ['known']}, 'description': {'type': 'string'}, 'bindings': {'type': 'object'}}, 'required': ['status'], 'additionalProperties': False}, 'recipient': {'type': 'object', 'properties': {'description': {'type': 'string', 'minLength': 1}}, 'required': ['description'], 'additionalProperties': False}}, 'required': ['resource', 'source', 'recipient'], 'additionalProperties': False}, effects=['physical_motion', 'resource_delivery'], available=True, interaction_executable=True, prompt_tier='common', hints={'semantic_scope': {'responsibility_type': 'acquire_and_deliver_resource', 'resource_kinds': ['physical_object']}, 'argument_realization': realization})


def _provider_owned_structured_resource_capability() -> CatalogCapability:
    capability = _structured_resource_catalog_capability()
    return capability.model_copy(update={
        "hints": {
            **capability.hints,
            "resource_contract": {
                "provider_owns": ["source_resolution", "navigation", "perception"],
            },
        },
    })

def _weather_information_catalog_capability() -> CatalogCapability:
    return CatalogCapability(
        capability_id='chromie.weather.lookup',
        agent_id='capability_agent',
        description='Look up weather information.',
        input_schema={
            'type': 'object',
            'properties': {'location': {'type': 'string'}},
            'required': ['location'],
            'additionalProperties': False,
        },
        effects=['external_grounded_information'],
        available=True,
        interaction_executable=True,
        prompt_tier='common',
        hints={
            'semantic_scope': {
                'domain': 'weather_forecast',
                'responsibility_type': 'acquire_and_deliver_resource',
                'resource_kinds': ['information'],
            }
        },
    )


def _structured_resource_request() -> CognitiveWorkRequest:
    return CognitiveWorkRequest(sid='turn-stream-resource', text='there is a bottle of milk ahead of you about 50 meters, please bring it to me', language='en-US', responsibilities=[CognitiveResponsibilityProposal(local_ref='fetch', outcome='acquire and deliver the resource',   bindings={'entity': 'bottle of milk', 'location': 'ahead of you about 50 meters', 'distance': 50, 'recipient': 'me'}, confidence=1.0)], interpretation_confidence=1.0)

def _structured_resource_output(*, recipient: str='me') -> dict[str, Any]:
    return {'disposition': 'execute', 'coverage': 'complete', 'covered_responsibility_refs': ['fetch'], 'activities': [{'role': 'capability', 'capability_id': 'soridormi.acquire_and_deliver_resource', 'activity_id': 'fetch-milk', 'args': {'resource': {'kind': 'physical_object', 'description': 'bottle of milk'}, 'source': {'status': 'known', 'description': 'ahead of you about 50 meters', 'bindings': {'distance': 50}}, 'recipient': {'description': recipient}}, 'depends_on': [], 'source_responsibility_refs': ['fetch']}], 'confidence': 1.0, 'unresolved': [], 'reason_summary': 'Acquire the resource and deliver it.'}



def test_planner_interaction_context_drops_prior_turn_delivery_as_completion_evidence() -> None:
    context = {
        "already_spoken": [{"text": "current-turn answer", "turn_id": "turn-current"}],
        "pending_speech": [],
        "prior_delivered_speech": [{"text": "older answer must not satisfy this turn", "turn_id": "turn-old"}],
    }
    projected = planner_interaction_context_projection(context)
    assert projected["already_spoken"] == context["already_spoken"]
    assert projected["pending_speech"] == []
    assert "prior_delivered_speech" not in projected
    assert "prior_delivered_speech" in context


def test_fast_stream_prompt_hides_prior_turn_delivered_words_but_keeps_current_delivery_state() -> None:
    current = _structured_resource_request()
    current.context["interaction_context"] = {
        "already_spoken": [{"text": "CURRENT DELIVERY MARKER", "turn_id": current.sid}],
        "prior_delivered_speech": [{"text": "OLD DELIVERY MARKER", "turn_id": "older-turn"}],
    }
    prompt = str(fast_advance_layered_prompt(
        current, responsibilities=current.responsibilities, capabilities=[]
    ))
    assert "CURRENT DELIVERY MARKER" in prompt
    assert "OLD DELIVERY MARKER" not in prompt
    assert "prior-turn delivered speech are context only" in prompt


def _contextual_structured_resource_request() -> CognitiveWorkRequest:
    return CognitiveWorkRequest(
        sid="turn-context-resource",
        text="I would appreciate it if you can bring it to me.",
        language="en-US",
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="fetch",
            outcome="bring the bottle of milk to the user",



            bindings={
                "entity": {
                    "confidence": 1.0, "entity_type": "object", "name": "entity",
                    "value": {
                        "confidence": 1.0, "entity_type": "object",
                        "name": "milk_bottle", "value": "bottle of milk",
                    },
                },
                "location": {
                    "confidence": 1.0, "entity_type": "location", "name": "location",
                    "value": "in front of you",
                },
                "distance": {
                    "confidence": 1.0, "entity_type": "distance", "name": "distance",
                    "value": {
                        "confidence": 1.0, "entity_type": "measurement",
                        "name": "distance", "value": 50, "unit": "meters",
                    },
                },
                "recipient": {
                    "confidence": 1.0, "entity_type": "person", "name": "recipient",
                    "value": "user",
                },
            },
            confidence=1.0,
        )],
        interpretation_confidence=1.0,
    )


def _contextual_structured_resource_output() -> dict[str, Any]:
    return {
        "responsibility_decisions": {"fetch": {"decision": "work", "missing": []}},
        "disposition": "execute",
        "coverage": "complete",
        "covered_responsibility_refs": ["fetch"],
        "activities": [{
            "role": "capability",
            "capability_id": "soridormi.acquire_and_deliver_resource",
            "activity_id": "fetch-context-milk",
            "args": {
                "resource": {"kind": "physical_object", "description": "bottle of milk"},
                "source": {
                    "status": "known",
                    "description": "in front of you",
                    "bindings": {
                        "location": "in front of you",
                        "distance": {"value": 50, "unit": "meters"},
                    },
                },
                "recipient": {"description": "user"},
            },
            "depends_on": [],
            "source_responsibility_refs": ["fetch"],
        }],
        "confidence": 1.0,
        "unresolved": [],
        "reason_summary": "Acquire the context-resolved resource and deliver it.",
    }


def _contextual_resource_with_source_role_bindings() -> CognitiveWorkRequest:
    request = _contextual_structured_resource_request()
    responsibility = request.responsibilities[0]
    bindings = dict(responsibility.bindings)
    bindings["source_location"] = bindings.pop("location")
    bindings["source_distance"] = bindings.pop("distance")
    return request.model_copy(update={
        "responsibilities": [responsibility.model_copy(update={"bindings": bindings})],
    })


def test_fast_schema_forbids_current_turn_source_spans_for_binding_grounded_resource_args() -> None:
    from agent.app.cognitive_core.user_meaning_interpreter.model_interpreter import _source_tokens

    request = _contextual_structured_resource_request()
    schema = fast_streaming_advance_response_schema(
        ["fetch"],
        responsibilities=request.responsibilities,
        capabilities=[_structured_resource_catalog_capability().model_dump(mode="json")],
        source_token_refs=[item["ref"] for item in _source_tokens(request.text)],
        language=request.language,
    )
    activity = schema["properties"]["activities"]["items"]["oneOf"][0]
    argument_sources = activity["properties"]["argument_sources"]
    assert argument_sources["properties"] == {}
    assert argument_sources["additionalProperties"] is False


def test_fast_schema_forbids_false_source_span_for_inherited_source_role_bindings() -> None:
    from agent.app.cognitive_core.user_meaning_interpreter.model_interpreter import _source_tokens

    request = _contextual_resource_with_source_role_bindings()
    capability = _provider_owned_structured_resource_capability().model_dump(mode="json")
    schema = fast_streaming_advance_response_schema(
        ["fetch"], responsibilities=request.responsibilities,
        capabilities=[capability],
        meaning_uncertainties=[],
        source_token_refs=[item["ref"] for item in _source_tokens(request.text)],
        language=request.language,
    )
    items = schema["properties"]["activities"]["items"]
    branches = items.get("oneOf", [items])
    # Complete provider-owned inputs never create a clarification. A compound body
    # outcome may still carry its explicitly requested response beside real Work.
    assert "clarification" not in {branch["properties"]["role"]["enum"][0] for branch in branches}
    branches = [branch for branch in branches if branch["properties"]["role"]["enum"] == ["capability"]]
    assert branches
    decision = schema["properties"]["responsibility_decisions"]["properties"]["fetch"]
    assert {value for branch in decision["oneOf"] for value in branch["properties"]["decision"]["enum"]} == {"work", "answer", "unavailable"}
    activity = next(branch for branch in branches if branch["properties"]["role"]["enum"] == ["capability"])
    assert "clarify" not in schema["properties"]["disposition"]["enum"]
    assert activity["properties"]["argument_sources"]["properties"] == {}
    source_bindings = activity["properties"]["args"]["properties"]["source"]["properties"]["bindings"]
    assert source_bindings["properties"]["distance"] == {"enum": [{"value": 50, "unit": "meters"}]}
    assert source_bindings["required"] == ["distance"]
    valid = _counted(_contextual_structured_resource_output())
    assert Draft202012Validator(schema).is_valid(_counted(valid))
    wrong_shape = json.loads(json.dumps(valid))
    wrong_shape["activities"][0]["args"]["source"]["bindings"]["distance"] = "50 meters"
    assert not Draft202012Validator(schema).is_valid(_counted(wrong_shape))
    invalid = json.loads(json.dumps(valid))
    invalid["activities"][0]["argument_sources"] = {
        "source": {"source_start_token_ref": "t4", "source_end_token_ref": "t10"},
    }
    assert not Draft202012Validator(schema).is_valid(_counted(invalid))


def test_fast_schema_does_not_offer_provider_owned_resource_as_missing_input() -> None:
    request = _contextual_resource_with_source_role_bindings()
    schema = fast_streaming_advance_response_schema(
        ["fetch"], responsibilities=request.responsibilities,
        capabilities=[
            _provider_owned_structured_resource_capability().model_dump(mode="json"),
            _nod_catalog_capability().model_dump(mode="json"),
        ],
        meaning_uncertainties=[],
        language=request.language,
    )
    clarification = schema["properties"]["activities"]["items"]["oneOf"][-1]
    gap = clarification["properties"]["information_gaps"]["items"]
    allowed = {
        reference
        for variant in gap.get("oneOf", [gap])
        for reference in variant["properties"]["source_reference"].get("enum", [])
    }
    assert "soridormi.acquire_and_deliver_resource" not in allowed


def test_fast_host_rejects_current_turn_citation_for_inherited_source_role_bindings() -> None:
    from agent.app.cognitive_core.user_meaning_interpreter.model_interpreter import _source_tokens

    request = _contextual_resource_with_source_role_bindings()
    end_ref = _source_tokens(request.text)[-1]["ref"]
    responsibility = CognitiveResponsibilityProposal.model_validate({
        **request.responsibilities[0].model_dump(mode="json"),
        "source_evidence": {"source_start_token_ref": "t0", "source_end_token_ref": end_ref},
    })
    request = request.model_copy(update={"responsibilities": [responsibility]})
    invalid = _contextual_structured_resource_output()
    invalid["activities"][0]["argument_sources"] = {
        "source": {"source_start_token_ref": "t4", "source_end_token_ref": end_ref},
    }
    with pytest.raises(AuthoritativeGroundingValidationError, match="binding-grounded argument"):
        validate_fast_advance_output(
            FastPlannerAdvanceModelOutput.model_validate(invalid),
            request=request, responsibilities=request.responsibilities,
            capabilities=[_structured_resource_catalog_capability().model_dump(mode="json")],
        )


@pytest.mark.asyncio
async def test_fast_stream_accepts_contextual_resource_bindings_without_fake_current_turn_spans() -> None:
    request = _contextual_structured_resource_request()
    assert request.responsibilities[0].bindings == {
        "entity": "bottle of milk",
        "location": "in front of you",
        "distance": {"value": 50, "unit": "meters"},
        "recipient": "user",
    }
    model = _StreamingModel([_wire_output(_contextual_structured_resource_output())])
    frames = [
        frame
        async for frame in PlannerResolver(
            model, _Catalog([_structured_resource_catalog_capability()])
        ).stream_advance(request)
    ]

    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    activity = frames[-1].advance.activities[0]
    assert activity.capability_id == "soridormi.acquire_and_deliver_resource"
    assert activity.argument_sources == {}
    assert activity.args["recipient"]["description"] == "user"
    assert activity.args["source"]["bindings"]["distance"] == {
        "value": 50, "unit": "meters"
    }


@pytest.mark.asyncio
async def test_fast_stream_accepts_inherited_source_role_bindings_without_span() -> None:
    request = _contextual_resource_with_source_role_bindings()
    model = _StreamingModel([_wire_output(_contextual_structured_resource_output())])
    frames = [
        frame async for frame in PlannerResolver(
            model, _Catalog([_structured_resource_catalog_capability()])
        ).stream_advance(request)
    ]
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    assert frames[-1].advance.activities[0].argument_sources == {}

@pytest.mark.asyncio
async def test_exact_work_cannot_substitute_repeated_effect_for_declared_read():
    raw = _structured_resource_output()
    raw["ability_needs"] = [
        {"need": "deliver milk", "closest_loaded": "soridormi.acquire_and_deliver_resource",
         "closest_loaded_does": "deliver an item", "fits": True},
        {"need": "read the forecast", "closest_loaded": "chromie.weather.lookup",
         "closest_loaded_does": "look up weather", "fits": True},
    ]
    first = raw["activities"][0]
    raw["activities"].append({**first, "activity_id": "again", "depends_on": [first["activity_id"]]})
    model = _StreamingModel([_wire_output(raw)])
    catalog = _Catalog([_structured_resource_catalog_capability(), _weather_information_catalog_capability()])
    frames = [frame async for frame in PlannerResolver(model, catalog).stream_advance(_structured_resource_request())]
    assert model.calls == 1
    assert isinstance(frames[-1], FastPlannerStreamFailure)
    assert "omits fitting" in frames[-1].reason and "chromie.weather.lookup" in frames[-1].reason
    assert not any(isinstance(frame, FastPlannerStreamTerminal) for frame in frames)


def test_exact_ability_coverage_preserves_repetitions_and_partial_proposals():
    from agent.app.planner_model_contract import PlannerAbilityNeed, validate_ability_need_realization

    needs = [
        PlannerAbilityNeed(need=action, closest_loaded=key, closest_loaded_does=action, fits=True)
        for key, action in (("test.clock", "Read local time"), ("test.move", "Move forward"))
    ]
    validate_ability_need_realization(needs, ["test.move", "test.clock", "test.move"], require_all_fitting=True)
    validate_ability_need_realization(needs, ["test.move"], require_all_fitting=False)
    with pytest.raises(PlannerDTOContractError, match="omits fitting capabilities: test.clock"):
        validate_ability_need_realization(needs, ["test.move", "test.move"], require_all_fitting=True)
    with pytest.raises(PlannerDTOContractError, match="lacks an accepted fitting ability"):
        validate_ability_need_realization(needs, ["test.other"], require_all_fitting=False)


@pytest.mark.asyncio
async def test_fast_stream_catalog_is_data_and_work_still_requires_a_fitting_need() -> None:
    request = _structured_resource_request()
    model = _StreamingModel([_wire_output(_structured_resource_output())])
    frames = [
        frame
        async for frame in PlannerResolver(
            model,
            _Catalog([
                _structured_resource_catalog_capability(),
                _weather_information_catalog_capability(),
                _blink_social_catalog_capability(),
            ]),
        ).stream_advance(request)
    ]

    assert isinstance(frames[-1], FastPlannerStreamTerminal)
    schema_text = json.dumps(model.last_kwargs['response_format'], ensure_ascii=False)
    assert 'soridormi.acquire_and_deliver_resource' in schema_text
    assert 'chromie.weather.lookup' in schema_text
    assert [a.capability_id for a in frames[-1].advance.activities if a.role == 'capability'] == ['soridormi.acquire_and_deliver_resource']
    assert 'soridormi.blink_eyes' in schema_text


@pytest.mark.asyncio
async def test_fast_stream_keeps_body_capabilities_across_social_domain_labels() -> None:
    request = CognitiveWorkRequest(
        sid="turn-stream-blink",
        text="blink twice",
        language="en-US",
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="blink",
            outcome="blink twice",


            bindings={"count": 2},
            confidence=1.0,
        )],
        interpretation_confidence=1.0,
    )
    raw = {
        "disposition": "execute",
        "coverage": "complete",
        "covered_responsibility_refs": ["blink"],
        "activities": [{
            "role": "capability",
            "capability_id": "soridormi.blink_eyes",
            "activity_id": "blink-twice",
            "args": {"count": 2},
            "depends_on": [],
            "source_responsibility_refs": ["blink"],
        }],
        "confidence": 1.0,
        "unresolved": [],
        "reason_summary": "Blink twice as explicitly requested.",
    }
    model = _StreamingModel([_wire_output(raw)])
    frames = [
        frame
        async for frame in PlannerResolver(
            model,
            _Catalog([
                _blink_social_catalog_capability(),
                _structured_resource_catalog_capability(),
            ]),
        ).stream_advance(request)
    ]
    assert isinstance(frames[-1], FastPlannerStreamTerminal)
    schema_text = json.dumps(model.last_kwargs["response_format"], ensure_ascii=False)
    assert "soridormi.blink_eyes" in schema_text
    assert "soridormi.acquire_and_deliver_resource" in schema_text


@pytest.mark.asyncio
async def test_planner_rejects_invalid_argument_source_in_compound_work() -> None:
    request, capabilities, raw, _ = _compound_body_case("walk_nod_turn")
    raw["activities"][1]["argument_sources"]["count"]["source_end_token_ref"] = "t999"
    model = _StreamingModel([_wire_output(raw)])
    frames = [
        frame
        async for frame in PlannerResolver(model, _Catalog(capabilities)).stream_advance(request)
    ]
    assert isinstance(frames[-1], FastPlannerStreamFailure)
    assert frames[-1].failure_class == "fast_stream_contract_invalid"
    assert frames[-1].failure_stage == "before_commit"
    assert "not valid under any of the given schemas" in frames[-1].reason



def test_fast_decision_projection_localizes_coverage_bindings_and_relations() -> None:
    look = CognitiveResponsibilityProposal(local_ref='r1', outcome='look at the person',  bindings={'entity': 'me', 'parallel_with': ['r2']}, confidence=1.0)
    blink = CognitiveResponsibilityProposal(local_ref='r2', outcome='blink twice',  bindings={'count': 2, 'parallel_with': 'r1'}, confidence=1.0)
    projection = fast_responsibility_decision_projection([look, blink])
    assert projection == [
        {"ref": "r1", "outcome": "look at the person", "source_evidence": None},
        {"ref": "r2", "outcome": "blink twice", "source_evidence": None},
    ]

@pytest.mark.asyncio
async def test_declared_addressee_target_realization_accepts_exact_trusted_ref() -> None:
    model = _StreamingModel([_wire_output(_look_output(target_ref='current_speaker'))])
    resolver = PlannerResolver(model, _Catalog([_look_at_person_catalog_capability()]))
    frames = [frame async for frame in resolver.stream_advance(_look_request())]
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    assert frames[0].advance.activities[0].args == {'target_ref': 'current_speaker'}
    assert 'Trusted semantic target evidence JSON' in str(model.last_prompt)
    assert 'person_addressee_target' in str(model.last_prompt)

@pytest.mark.asyncio
async def test_required_target_ref_uses_trusted_evidence_without_binding_mapping() -> None:
    capability = _look_at_person_catalog_capability().model_copy(update={'hints': {}})
    model = _StreamingModel([_wire_output(_look_output(target_ref='current_speaker'))])
    resolver = PlannerResolver(model, _Catalog([capability]))
    frames = [frame async for frame in resolver.stream_advance(_look_request())]
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    assert frames[0].advance.activities[0].args['target_ref'] == 'current_speaker'

@pytest.mark.asyncio
async def test_declared_target_realization_rejects_mismatched_trusted_ref() -> None:
    """The decoder offers only the current trusted target, so a mismatch fails at the wire
    contract before any Host projection (and before commit)."""
    model = _StreamingModel([_wire_output(_look_output(target_ref='invented_person'))])
    resolver = PlannerResolver(model, _Catalog([_look_at_person_catalog_capability()]))
    frames = [frame async for frame in resolver.stream_advance(_look_request())]
    assert isinstance(frames[0], FastPlannerStreamFailure)
    assert frames[0].failure_stage == 'before_commit'
    assert 'current_speaker' in json.dumps(model.last_kwargs['response_format'])


@pytest.mark.asyncio
async def test_a_target_capability_is_not_offered_without_a_trusted_target() -> None:
    """Live 2026-10-13 (body_look_zh): no trusted target existed, yet look_at_person was
    offered and planned with a scene object's id; Host rejected the turn. Without trusted
    target evidence a Capability that must copy it is unavailable to the Planner."""
    request = _look_request()
    request = request.model_copy(update={'context': {}})
    model = _StreamingModel([_wire_output(_look_output(target_ref='current_speaker'))])
    resolver = PlannerResolver(model, _Catalog([_look_at_person_catalog_capability()]))
    [frame async for frame in resolver.stream_advance(request)]
    assert 'soridormi.look_at_person' not in json.dumps(model.last_kwargs['response_format'])

@pytest.mark.asyncio
async def test_declared_structured_resource_realization_accepts_exact_gi_values() -> None:
    resolver = PlannerResolver(_StreamingModel([_wire_output(_structured_resource_output())]), _Catalog([_structured_resource_catalog_capability()]))
    frames = [frame async for frame in resolver.stream_advance(_structured_resource_request())]
    assert isinstance(frames[0], FastPlannerStreamTerminal)
    args = frames[0].advance.activities[0].args
    assert args['resource']['description'] == 'bottle of milk'
    assert args['source']['bindings']['distance'] == 50
    assert args['recipient']['description'] == 'me'

@pytest.mark.asyncio
async def test_declared_structured_resource_realization_rejects_lost_gi_value() -> None:
    resolver = PlannerResolver(_StreamingModel([_wire_output(_structured_resource_output(recipient='requester'))]), _Catalog([_structured_resource_catalog_capability()]))
    frames = [frame async for frame in resolver.stream_advance(_structured_resource_request())]
    assert isinstance(frames[0], FastPlannerStreamFailure)
    assert 'structured resource realization omitted exact UMI bindings' in frames[0].reason
    assert 'recipient=recipient' in frames[0].reason


@pytest.mark.asyncio
@pytest.mark.parametrize("chunks", [1, 2, 7, 31])
async def test_one_complete_work_decision_is_released_only_after_provider_closes(chunks):
    payload = _wire_output(_valid_output())
    closed = False
    class Provider:
        async def generate_stream(self, *args, **kwargs):
            nonlocal closed
            try:
                for offset in range(0, len(payload), chunks):
                    yield payload[offset:offset + chunks]
            finally:
                closed = True
    stream = PlannerResolver(Provider(), _Catalog()).stream_advance(_request())
    result = await anext(stream)
    assert closed
    assert isinstance(result, FastPlannerStreamTerminal)
    assert len(result.advance.activities) == 1
    assert result.advance.activities[0].role == "complete_response"
    assert not hasattr(result.advance.activities[0], "text")
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [
    "", "invalid", "[]", "{", '{"disposition":',
    '{"disposition":"execute","disposition":"respond"}',
    '{"confidence":NaN}', '{"confidence":Infinity}',
    '{"activities":[{"activity_id":"a","activity_id":"b"}]}',
    _wire_output(_valid_output()) + " trailing", _wire_output(_valid_output())[:-1],
])
async def test_ambiguous_incomplete_or_nonfinite_stream_releases_no_work(bad):
    model = _StreamingModel([bad])
    frames = [frame async for frame in PlannerResolver(model, _Catalog()).stream_advance(_request())]
    assert model.calls == 1
    assert len(frames) == 1
    assert isinstance(frames[0], FastPlannerStreamFailure)
    assert frames[0].failure_stage == "before_commit"
    assert frames[0].presentation_commit_id is None
    assert not frames[0].retryable


@pytest.mark.asyncio
@pytest.mark.parametrize("muted", [False, True])
async def test_streaming_planner_respects_admitted_speech_control(muted):
    request = _request()
    if muted:
        request.context["user_turn_envelope"] = {
            "admission": "reflex_and_admit", "reflex": {"action": "interrupt", "should_speak": False},
        }
    model = _StreamingModel([_wire_output(_valid_output())])
    frames = [frame async for frame in PlannerResolver(
        model, _Catalog([_nod_catalog_capability()])
    ).stream_advance(request)]
    assert model.calls == 1
    task = next(line for line in str(model.last_prompt).splitlines() if line.startswith('{"available_delivery"'))
    delivery = json.loads(task)["available_delivery"]
    assert ("complete_response" in delivery) is not muted
    if muted:
        # The same admitted outcomes must survive the catalog projection,
        # including a destination the available skills cannot reach.
        focus = str(model.last_prompt).rsplit("Assigned outcomes (quoted JSON): ", 1)[-1]
        assert json.loads(focus.splitlines()[0]) == [r.outcome for r in request.responsibilities]
    schema = model.last_kwargs["response_format"]
    for state in [schema, *schema["oneOf"]]:
        keys = list(state["properties"])
        assert (keys.index("activity_count") > keys.index("activities")) is muted
        # One assignment can include simultaneous actions with no speech.
        # Planning their scope must precede fixing the native array length.
        assert (keys.index("reason_summary") < keys.index("activity_count")) is not muted
    assert isinstance(frames[-1], FastPlannerStreamFailure if muted else FastPlannerStreamTerminal)


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("text", "Hello"), ("speech_act", "greeting"), ("auxiliary_activities", [])])
async def test_work_model_cannot_author_sc_words_or_expression(field, value):
    output = _valid_output()
    output["activities"][0][field] = value
    frames = [frame async for frame in PlannerResolver(_StreamingModel([_wire_output(output)]), _Catalog()).stream_advance(_request())]
    assert len(frames) == 1
    assert isinstance(frames[0], FastPlannerStreamFailure)


@pytest.mark.asyncio
async def test_provider_failure_after_valid_json_still_releases_no_work():
    class Provider:
        async def generate_stream(self, *args, **kwargs):
            yield _wire_output(_valid_output())
            raise RuntimeError("provider stream integrity failed before termination")
    frames = [frame async for frame in PlannerResolver(Provider(), _Catalog()).stream_advance(_request())]
    assert len(frames) == 1
    assert isinstance(frames[0], FastPlannerStreamFailure)
    assert "provider stream integrity" in frames[0].reason


@pytest.mark.parametrize("parallel", [False, True])
def test_native_work_schema_requires_dependencies_not_timing(parallel):
    request, responsibility = _body_request()
    capability = {**_walk_capability(), "can_run_parallel": parallel}
    schema = fast_streaming_advance_response_schema([responsibility.local_ref], responsibilities=[responsibility], capabilities=[capability])
    walk = {"role": "capability", "activity_id": "walk", "capability_id": capability["capability_id"],
            "args": {"duration_s": 10}, "source_responsibility_refs": ["walk"]}

    def errors(activity):
        output = {"responsibility_decisions": {"walk": {"decision": "work", "missing": []}},
            "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["walk"],
            "activities": [activity], "confidence": 1, "unresolved": [],
            "reason_summary": "Direct walk."}
        return list(Draft202012Validator(schema).iter_errors(_counted(output)))

    # Order and concurrency are WorkDAG dependencies, whatever the provider's parallel support.
    assert not errors({**walk, "depends_on": []})
    assert errors(walk)
    assert errors({**walk, "depends_on": [], "timing": "parallel"})


@pytest.mark.parametrize("relation", ["before", "precedes", "after", "follows", "parallel_with"])
@pytest.mark.parametrize("list_binding", [False, True])
def test_typed_source_relation_is_checked_on_work_dependencies(relation, list_binding):
    from agent.app.planner_fast_validation import (
        FastAdvanceMechanicalSchedulingError, validate_fast_advance_output,
    )
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    responsibilities = [CognitiveResponsibilityProposal(
        local_ref=ref, outcome="walk forward for ten seconds",  confidence=1,
        bindings={"duration_s": 10, **({relation: ["second"] if list_binding else "second"} if ref == "first" else {})},
    ) for ref in ("first", "second")]
    request = CognitiveWorkRequest(sid="typed-relation", text="walk forward for ten seconds", language="en-US",
        responsibilities=responsibilities, interpretation_confidence=1, context={})
    capability = {**_walk_capability(), "can_run_parallel": True, "parallel_metadata_declared": True}

    def validate(order, dependent):
        activities = []
        for index, ref in enumerate(order):
            activities.append({"role": "capability", "activity_id": ref, "capability_id": capability["capability_id"],
                "args": {"duration_s": 10}, "source_responsibility_refs": [ref],
                "depends_on": [order[0]] if dependent and index == 1 else []})
        output = FastPlannerAdvanceModelOutput.model_validate({"disposition": "execute", "coverage": "complete",
            "covered_responsibility_refs": ["first", "second"], "activities": activities, "confidence": 1, "unresolved": [], "reason_summary": "Typed relation."})
        validate_fast_advance_output(output, request=request, responsibilities=responsibilities, capabilities=[capability])

    order = ("second", "first") if relation in {"after", "follows"} else ("first", "second")
    ordered = relation != "parallel_with"
    validate(order, dependent=ordered)  # the relation as dependencies (or their absence)
    with pytest.raises(FastAdvanceMechanicalSchedulingError, match="typed Responsibility"):
        validate(order, dependent=not ordered)


def test_native_work_timing_keeps_honest_limitation_when_no_provider_can_honor_concurrency():
    responsibilities = [CognitiveResponsibilityProposal(
        local_ref=ref, outcome="perform bounded action",  confidence=1,
        bindings={"parallel_with": "second"} if ref == "first" else {},
    ) for ref in ("first", "second")]
    capability = {**_walk_capability(), "can_run_parallel": False}
    schema = fast_streaming_advance_response_schema(
        [item.local_ref for item in responsibilities], responsibilities=responsibilities, capabilities=[capability])
    for timing in ("parallel", "sequential"):
        act = {"role": "capability", "activity_id": "one", "capability_id": capability["capability_id"],
               "args": {"duration_s": 10}, "timing": timing, "source_responsibility_refs": ["first"]}
        assert list(Draft202012Validator(schema["properties"]["activities"]["items"]).iter_errors(_counted(act)))
    missing = ["A provider that can run both actions at the same time."]
    limitation = {"responsibility_decisions": {
            "first": {"decision": "unavailable", "missing": missing},
            "second": {"decision": "unavailable", "missing": missing}},
        "activities": [], "disposition": "unavailable", "coverage": "uncertain",
        "covered_responsibility_refs": ["first", "second"], "confidence": 1,
        "unresolved": ["Concurrent composition unavailable."], "reason_summary": "No provider honors the concurrency."}
    Draft202012Validator(schema).validate(_counted(limitation))


@pytest.mark.parametrize("count", [1, 2, 3, 6])
def test_fast_native_visible_work_bounds_conserve_all_existing_response_assignments(count):
    from agent.app.planner_schema import fast_multi_goal_response_schema
    ids = [f"goal-{i}" for i in range(count)]
    schema = fast_multi_goal_response_schema(
        expected_goal_ids=ids, allowed_capability_ids=["test.action"],
        capability_input_schemas={"test.action": {"type": "object", "properties": {}}},
        response_only=False, response_goal_ids=ids)
    fields = schema["properties"]
    assert fields["steps"]["maxItems"] == 0
    assert "execute" not in fields["disposition"]["enum"]
    for goal in ids:
        outcome = fields["goal_outcomes"]["properties"][goal]["properties"]
        assert "execute" not in outcome["disposition"]["enum"]
        assert outcome["step_ids"]["maxItems"] == 0
    # An independent effect Goal keeps execution representable in the same DTO.
    mixed = fast_multi_goal_response_schema(
        expected_goal_ids=[*ids, "effect"][:6], allowed_capability_ids=["test.action"],
        capability_input_schemas={"test.action": {"type": "object", "properties": {}}},
        response_goal_ids=ids[:5], effectful_goal_ids=["effect"] if count < 6 else [])
    if count < 6:
        assert mixed["properties"]["steps"]["maxItems"] >= 1
        assert "execute" in mixed["properties"]["goal_outcomes"]["properties"]["effect"]["properties"]["disposition"]["enum"]


@pytest.mark.parametrize("mode", ["styled_speech", "recitation", "singing", "humming", "nonverbal_vocalization"])
@pytest.mark.parametrize("provider_modes", [None, ["speech"], ["speech", "styled_speech", "recitation", "singing", "humming", "nonverbal_vocalization"]])
def test_native_vocal_provider_modes_and_unmet_ability_gate(mode, provider_modes):
    from shared.chromie_contracts.interaction import VOCAL_PERFORMANCE_CAPABILITY_ID, vocal_performance_input_schema
    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="voice", outcome=f"perform the requested {mode}",  confidence=1),
        CognitiveResponsibilityProposal(local_ref="body", outcome="walk for 10 seconds",  confidence=1),
    ]
    capabilities = [_walk_capability()]
    if provider_modes is not None:
        capabilities.append({"capability_id": VOCAL_PERFORMANCE_CAPABILITY_ID,
            "input_schema": vocal_performance_input_schema(provider_modes), "can_run_parallel": True})
    schema = fast_streaming_advance_response_schema(
        [x.local_ref for x in responsibilities], responsibilities=responsibilities, capabilities=capabilities)
    validator = Draft202012Validator(schema).evolve(schema=schema["properties"]["activities"]["items"])
    body = {"role": "capability", "activity_id": "act", "capability_id": capabilities[0]["capability_id"],
        "args": {"duration_s": 10}, "argument_sources": {"duration_s": {"source_start_token_ref": "t0", "source_end_token_ref": "t1"}},
        "depends_on": [], "source_responsibility_refs": ["body"]}
    validator.validate(body)
    # WHAT has no mechanical lane label. A catalog entry is not a Work permit:
    # the accepted ability prefix must positively fit before any Work is released.
    from agent.app.planner_model_contract import PlannerAbilityNeed, validate_ability_need_realization
    need = PlannerAbilityNeed(need=f"perform {mode}", closest_loaded=body["capability_id"],
                             closest_loaded_does="Walk forward", fits=False)
    with pytest.raises(PlannerDTOContractError, match="accepted fitting ability need"):
        validate_ability_need_realization([need], [body["capability_id"]])
    for candidate_mode in ["speech", "styled_speech", "recitation", "singing", "humming", "nonverbal_vocalization"]:
        vocal = {**body, "capability_id": VOCAL_PERFORMANCE_CAPABILITY_ID,
            "argument_sources": {},
            "args": {"text": "authored performance", "mode": candidate_mode}, "source_responsibility_refs": ["voice"]}
        assert validator.is_valid(vocal) == (provider_modes is not None and candidate_mode in provider_modes)
    # An unavailable mode is reported honestly without inventing another effect; the
    # limitation is the voice Responsibility's decision, beside the body's own Work.
    honest = {"responsibility_decisions": {
            "voice": {"decision": "unavailable", "missing": ["A provider for the requested vocal mode."]},
            "body": {"decision": "work", "missing": []}},
        "activities": [body], "disposition": "mixed", "coverage": "complete",
        "covered_responsibility_refs": ["voice", "body"], "confidence": 0.5,
        "unresolved": ["Requested vocal mode is unavailable."], "reason_summary": "Honest limitation."}
    Draft202012Validator(schema).validate(_counted(honest))
    assert not validator.is_valid({"role": "unavailable", "activity_id": "limit",
        "source_responsibility_refs": ["voice"], "missing": ["A provider for the requested vocal mode."]})


def test_native_advance_keeps_distinct_and_shared_vocal_mode_composition():
    from shared.chromie_contracts.interaction import VOCAL_PERFORMANCE_CAPABILITY_ID, vocal_performance_input_schema
    responsibilities = [CognitiveResponsibilityProposal(local_ref=ref, outcome="requested vocal performance",  confidence=1)
        for ref, mode in [("song1", "singing"), ("song2", "singing"), ("hum", "humming")]]
    schema = fast_streaming_advance_response_schema([x.local_ref for x in responsibilities], responsibilities=responsibilities,
        capabilities=[{"capability_id": VOCAL_PERFORMANCE_CAPABILITY_ID, "input_schema": vocal_performance_input_schema(), "can_run_parallel": True}])
    validator = Draft202012Validator(schema["properties"]["activities"]["items"])
    act = {"role": "capability", "activity_id": "voice", "capability_id": VOCAL_PERFORMANCE_CAPABILITY_ID,
        "args": {"text": "authored performance", "mode": "singing"}, "depends_on": [], "source_responsibility_refs": ["song1", "song2"]}
    validator.validate(act)
    assert not validator.is_valid({**act, "source_responsibility_refs": ["song1", "unknown"]})
    validator.validate({**act, "args": {**act["args"], "mode": "humming"}, "source_responsibility_refs": ["hum"]})


def test_native_vocal_work_with_empty_catalog_cannot_invent_a_provider():
    source = CognitiveResponsibilityProposal(local_ref="song", outcome="sing",  confidence=1)
    schema = fast_streaming_advance_response_schema([source.local_ref], responsibilities=[source], capabilities=[])
    act = {"role": "capability", "activity_id": "voice", "capability_id": "unavailable.provider",
        "args": {"mode": "singing", "text": "performance"}, "depends_on": [], "source_responsibility_refs": ["song"]}
    assert not Draft202012Validator(schema["properties"]["activities"]["items"]).is_valid(_counted(act))
    Draft202012Validator(schema).validate(_counted({
        "responsibility_decisions": {"song": {"decision": "unavailable", "missing": ["A qualified vocal provider."]}},
        "activities": [], "disposition": "unavailable", "coverage": "uncertain",
        "covered_responsibility_refs": ["song"], "confidence": 0.5,
        "unresolved": ["No qualified vocal provider."], "reason_summary": "Honest limitation."}))


@pytest.mark.parametrize("disposition,coverage,activity,valid", [
    ("execute", "complete", "work", True),
    ("execute", "partial", "work", False),
    ("mixed", "partial", "work", False),
    ("unavailable", "uncertain", "limit", True),
    ("unavailable", "partial", "limit", True),
    ("unavailable", "partial", "work", False),
    ("unavailable", "uncertain", "work", False),
    ("unavailable", "complete", "limit", False),
    # Live 2026-10-11: a lone limitation labelled mixed, and a limitation used as a note
    # beside the Responsibility's own Work, passed the decoder and failed the contract.
    ("mixed", "complete", "limit", False),
    ("execute", "complete", "work+limit", False),
    ("mixed", "complete", "work+limit", False),
])
def test_native_decision_alternatives_preserve_execution_limitation_boundary(disposition, coverage, activity, valid):
    request, source = _body_request()
    capability = _walk_capability()
    schema = fast_streaming_advance_response_schema([source.local_ref], responsibilities=[source], capabilities=[capability])
    work = {"role": "capability", "activity_id": "walk", "capability_id": capability["capability_id"],
        "args": {"duration_s": 10}, "depends_on": [], "source_responsibility_refs": [source.local_ref]}
    # A limitation is the Responsibility's decision; "work+limit" keeps Work beside it.
    decision, activities = {"work": ("work", [work]), "limit": ("unavailable", []),
                            "work+limit": ("unavailable", [work])}[activity]
    output = {"responsibility_decisions": {source.local_ref: {
            "decision": decision, "missing": ["A provider for this action."] if decision == "unavailable" else []}},
        "disposition": disposition, "coverage": coverage, "covered_responsibility_refs": [source.local_ref],
        "activities": activities,
        "confidence": 1, "unresolved": [], "reason_summary": "Bounded Work decision."}
    # Exercise the native alternatives independently of the Host's conditional
    # allOf checks, which the deployed decoder does not enforce.
    assert Draft202012Validator({"$defs": schema.get("$defs", {}), "oneOf": schema["oneOf"]}).is_valid(_counted(output)) == valid
    assert Draft202012Validator(schema).is_valid(_counted(output)) == valid


def test_planner_authority_forbids_confirmation_only_complete_response_for_work() -> None:
    system = fast_streaming_advance_system_prompt()
    assert "Do not create respond or a complete_response merely to acknowledge" in system
    request = CognitiveWorkRequest(
        sid="turn-physical-compound",
        text="walk, nod, then turn left",
        responsibilities=[
            CognitiveResponsibilityProposal(
                local_ref="r1",
                outcome="walk, nod, then turn left",

                confidence=1.0,
            )
        ],
        interpretation_confidence=1.0,
    )
    prompt = fast_advance_layered_prompt(
        request, responsibilities=request.responsibilities, capabilities=[]
    ).render()
    assert "Never add complete_response just to acknowledge" in prompt


@pytest.mark.parametrize("resource_contract,location", [
    ({}, "hints"),
    ({"provider_role": "acquire_information"}, "hints"),
    ({"provider_role": "acquire_information"}, "metadata"),
    ({"plan_provides": ["resource_acquired"], "final_delivery_owner": "planner_communicative_activity"}, "hints"),
    ({"plan_provides": ["resource_acquired", "resource_delivered"]}, "hints"),
])
@pytest.mark.parametrize("purpose", [None, "achieve_effect", "acquire_information"])
def test_fast_decoder_purpose_matches_provider_normalization(resource_contract, location, purpose):
    from agent.app.planner_fast_validation import normalize_fast_capability_activity_purpose

    definition = {"capability_id": "test.provider", "input_schema": {"type": "object", "properties": {}},
                  location: {"resource_contract": resource_contract}}
    responsibility = CognitiveResponsibilityProposal(local_ref="r1", outcome="Complete the requested work",
                                                        confidence=1.0)
    raw = {"responsibility_decisions": {"r1": {"decision": "work", "missing": []}},
           "activities": [{"role": "capability", "capability_id": "test.provider", "activity_id": "step",
                           "args": {}, "source_responsibility_refs": ["r1"], "depends_on": []}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1"], "confidence": 1.0, "unresolved": [], "reason_summary": "Realize the owned effect."}
    if purpose is not None:
        raw["activities"][0]["step_purpose"] = purpose
    output = FastPlannerAdvanceModelOutput.model_validate(raw)
    try:
        normalize_fast_capability_activity_purpose(output, capabilities=[definition])
        expected = True
    except PlannerDTOContractError:
        expected = False
    schema = fast_streaming_advance_response_schema(["r1"], responsibilities=[responsibility], capabilities=[definition])
    if expected and normalize_fast_capability_activity_purpose(
            output, capabilities=[definition]).activities[0].step_purpose == "acquire_information":
        # A read for a body outcome must state the decision its result settles.
        assert not Draft202012Validator(schema).is_valid(_counted(raw))
        raw["activities"][0]["deferred_requirement"] = "Decide the effect from the result."
    assert Draft202012Validator(schema).is_valid(_counted(raw)) == expected


@pytest.mark.parametrize("start,end", [(0, 0), (0, 10), (9, 10), (10, 10), (10, 9), (10, 0), (0, 11)])
def test_fast_decoder_source_span_matches_immutable_token_order(start, end):
    from shared.chromie_contracts.user_turn import user_turn_source_span_schema
    from shared.chromie_contracts.user_turn import UserTurnSourceSpan, resolve_user_turn_source_span, user_turn_source_tokens

    source = "walk ahead slowly then stop and look at the blue door"
    tokens = user_turn_source_tokens(source)
    span = UserTurnSourceSpan(source_start_token_ref=f"t{start}", source_end_token_ref=f"t{end}")
    try:
        resolve_user_turn_source_span(source, span)
        expected = True
    except ValueError:
        expected = False
    contract = user_turn_source_span_schema([token["ref"] for token in tokens])
    assert Draft202012Validator(contract).is_valid(span.model_dump()) == expected


def _compound_body_case(variant: str) -> tuple[CognitiveWorkRequest, list[CatalogCapability], dict[str, Any], bool]:
    """Requested compound effects and independent mechanical rejection contrasts."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    def capability(capability_id, description, properties, domains, effects):
        return CatalogCapability(
            capability_id=capability_id, agent_id='capability_agent', description=description,
            input_schema={'type': 'object', 'properties': properties, 'additionalProperties': False},
            effects=effects, behavior_domains=domains, available=True, interaction_executable=True,
            prompt_tier='common', can_run_parallel=True, parallel_metadata_declared=True,
            exclusive_group='body.primary_motion', resource_claims=['body.primary_motion'],
        )

    caps = [
        capability('soridormi.walk_velocity', 'Walk at requested speed for requested duration',
                   {'duration_s': {'type': 'number', 'minimum': .1, 'default': 1},
                    'vx_mps': {'type': 'number', 'default': .15}}, ['locomotion'], ['physical_motion']),
        capability('soridormi.walk_forward', 'Walk forward',
                   {'duration_s': {'type': 'number', 'minimum': .1, 'default': 1}}, ['locomotion'], ['physical_motion']),
        capability('soridormi.nod_yes', 'Nod the head',
                   {'count': {'type': 'integer', 'minimum': 1, 'maximum': 8, 'default': 2}},
                   ['social_attention'], ['physical_motion']),
        capability('soridormi.blink_eyes', 'Blink the eyes',
                   {'count': {'type': 'integer', 'minimum': 1, 'maximum': 8, 'default': 2}},
                   ['social_attention', 'facial_expression'], ['visual_expression']),
        capability('soridormi.turn_in_place', 'Turn in place',
                   {'direction': {'type': 'string', 'enum': ['left', 'right'], 'default': 'left'}},
                   ['locomotion'], ['physical_motion']),
        capability('soridormi.look_direction', 'Look in the requested direction',
                   {'direction': {'type': 'string', 'enum': ['front', 'left', 'right'], 'default': 'front'}},
                   ['orientation', 'social_attention'], ['physical_motion']),
    ]
    text = 'Walk forward one second, then blink twice.'
    family = 'task_physical_effect'
    mode = 'body_action'
    specs = [('walk', 'soridormi.walk_forward', {'duration_s': 1}, {'duration_s': 'one'}),
             ('blink', 'soridormi.blink_eyes', {'count': 2}, {'count': 'twice'})]
    expected = variant in {'walk_nod_turn', 'walk_blink', 'look_walk', 'nod_only'}
    if variant in {'walk_nod_turn', 'unavailable_nod'}:
        text = 'walk ahead at 0.2 speed for 10 seconds then nod head twice then turn left'
        specs = [('walk', 'soridormi.walk_velocity', {'vx_mps': .2, 'duration_s': 10},
                  {'vx_mps': '0.2', 'duration_s': '10'}),
                 ('nod', 'soridormi.nod_yes', {'count': 2}, {'count': 'twice'}),
                 ('turn', 'soridormi.turn_in_place', {'direction': 'left'}, {'direction': 'left'})]
    elif variant == 'look_walk':
        text = 'look front then walk forward'; family = 'gaze_or_orientation'
        specs = [('look', 'soridormi.look_direction', {'direction': 'front'}, {'direction': 'front'}),
                 ('walk', 'soridormi.walk_forward', {}, {})]
    elif variant == 'nod_only':
        text = 'nod twice'; family = 'social_expression'
        specs = [('nod', 'soridormi.nod_yes', {'count': 2}, {'count': 'twice'})]
    elif variant in {'speech_gesture', 'information_gesture'}:
        mode = 'speech' if variant == 'speech_gesture' else 'information'
        text = 'answer who you are' if mode == 'speech' else 'report the current time'
        specs = [('nod', 'soridormi.nod_yes', {}, {})]
    elif variant == 'foreign_span':
        text = 'walk forward then nod twice'
        specs = [('walk', 'soridormi.walk_forward', {}, {}),
                 ('nod', 'soridormi.nod_yes', {'count': 2}, {'count': 'twice'})]
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface); end = start + len(surface)
        contained = [t for t in tokens if t['start'] >= start and t['end'] <= end]
        return {'source_start_token_ref': contained[0]['ref'], 'source_end_token_ref': contained[-1]['ref']}

    responsibility = CognitiveResponsibilityProposal(
        local_ref='r1', outcome=text,

        source_evidence={'source_start_token_ref': tokens[0]['ref'], 'source_end_token_ref': tokens[-1]['ref']},
        confidence=1.0,
    )
    responsibilities = [responsibility]
    if variant == 'foreign_span':
        responsibility = CognitiveResponsibilityProposal.model_validate({
            **responsibility.model_dump(), 'outcome': 'walk forward',
            'source_evidence': span('walk forward'),
        })
        responsibilities = [responsibility]
        responsibilities.append(CognitiveResponsibilityProposal(
            local_ref='r2', outcome='nod twice',
            source_evidence=span('nod twice'), confidence=1,
        ))
    request = CognitiveWorkRequest(sid='compound-body-contrast', text=text, language='en-US',
        responsibilities=responsibilities, interpretation_confidence=1)
    raw = {'disposition': 'execute', 'coverage': 'complete',
        'covered_responsibility_refs': [r.local_ref for r in responsibilities],
        'activities': [{'role': 'capability', 'activity_id': aid, 'capability_id': cid,
                        'args': args, 'argument_sources': {k: span(v) for k, v in sources.items()},
                        'source_responsibility_refs': ['r1'], 'depends_on': [],
                        'reason_summary': 'Realize the effect in the accepted source responsibility.'}
                       for aid, cid, args, sources in specs], 'confidence': 1, 'unresolved': [], 'reason_summary': 'Complete requested work.'}
    if variant == 'unknown_ref':
        raw['activities'][1]['source_responsibility_refs'] = ['unknown']
    elif variant == 'parallel_resource_conflict':
        for item in raw['activities']: item['timing'] = 'parallel'
    elif variant == 'unavailable_nod':
        caps = [c.model_copy(update={'available': False}) if c.capability_id == 'soridormi.nod_yes' else c for c in caps]
    elif variant == 'auxiliary_field':
        raw['auxiliary_activities'] = [{'capability_id': 'soridormi.nod_yes', 'execution_role': 'social_decoration'}]
    elif variant == 'invalid_count':
        raw['activities'][1]['args']['count'] = 0
    return request, caps, raw, expected


@pytest.mark.asyncio
@pytest.mark.parametrize('variant', [
    'walk_nod_turn', 'walk_blink', 'look_walk', 'nod_only', 'speech_gesture', 'information_gesture',
    'unknown_ref', 'foreign_span', 'parallel_resource_conflict', 'unavailable_nod', 'auxiliary_field', 'invalid_count',
])
async def test_compound_body_work_keeps_one_responsibility_and_mechanical_guards(variant):
    request, caps, raw, expected = _compound_body_case(variant)
    model = _StreamingModel([_wire_output(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog(caps)).stream_advance(request)]
    assert model.calls == 1
    assert len(frames) == 1
    assert isinstance(frames[0], FastPlannerStreamTerminal) is expected, frames[0]
    if expected:
        activities = frames[0].advance.activities
        assert [a.capability_id for a in activities] == [a['capability_id'] for a in raw['activities']]
        assert [a.args for a in activities] == [a['args'] for a in raw['activities']]
        assert all(a.source_responsibility_refs == ['r1'] for a in activities)
    else:
        assert isinstance(frames[0], FastPlannerStreamFailure)
        assert frames[0].failure_stage == 'before_commit'


def _compound_count_case(variant: str):
    request, caps, raw, _ = _compound_body_case('walk_nod_turn')
    request = request.model_copy(update={'responsibilities': [request.responsibilities[0].model_copy(update={'bindings': {'count': 2}})]})
    raw['activities'][1]['argument_sources'] = {}
    raw['activities'][2]['args']['count'] = 1
    caps[4] = caps[4].model_copy(update={'input_schema': {'type': 'object', 'properties': {
        **caps[4].input_schema['properties'], 'count': {'type': 'integer', 'minimum': 1, 'maximum': 8, 'default': 1}},
        'additionalProperties': False}})
    # A declared repetition count is written, never implied by its default (2026-10-24).
    expected = variant in {'compound_defaults', 'matching_turn_count', 'distinct_explicit_count'}
    if variant in {'matching_turn_count', 'distinct_explicit_count'}:
        from shared.chromie_contracts.user_turn import user_turn_source_tokens
        text = request.text + (' twice' if variant == 'matching_turn_count' else ' 3 times')
        tokens = user_turn_source_tokens(text)
        source = type(request.responsibilities[0]).model_validate({
            **request.responsibilities[0].model_dump(), 'outcome': text,
            'source_evidence': {'source_start_token_ref': tokens[0]['ref'], 'source_end_token_ref': tokens[-1]['ref']}})
        request = request.model_copy(update={'text': text, 'responsibilities': [source]})
    if variant == 'omitted_turn_default':
        raw['activities'][2]['args'].pop('count')
    elif variant == 'matching_turn_count':
        raw['activities'][2]['args']['count'] = 2
    elif variant == 'distinct_explicit_count':
        raw['activities'][2]['args']['count'] = 3
        count_token = next(t['ref'] for t in tokens if t['surface'] == '3')
        raw['activities'][2]['argument_sources']['count'] = {'source_start_token_ref': count_token, 'source_end_token_ref': count_token}
    elif variant == 'missing_count':
        raw['activities'][1]['args'].pop('count')
    elif variant == 'wrong_nod_count':
        raw['activities'][1]['args']['count'] = 3
    elif variant == 'nondefault_turn_count':
        raw['activities'][2]['args']['count'] = 3
    elif variant == 'duration_masks_count':
        raw['activities'] = [raw['activities'][0]]
        raw['activities'][0]['args'] = {'duration_s': 2}
        raw['activities'][0]['argument_sources'] = {}
    elif variant == 'single_wrong_count':
        raw['activities'] = [raw['activities'][1]]
        raw['activities'][0]['args']['count'] = 1
    elif variant == 'foreign_argument_source':
        raw['activities'][0]['argument_sources']['duration_s']['source_end_token_ref'] = 't999'
    return request, caps, raw, expected


@pytest.mark.asyncio
@pytest.mark.parametrize('variant', ['compound_defaults', 'omitted_turn_default', 'matching_turn_count', 'distinct_explicit_count',
    'missing_count', 'wrong_nod_count', 'nondefault_turn_count', 'duration_masks_count',
    'single_wrong_count', 'foreign_argument_source'])
async def test_compound_count_stays_in_declared_parameters(variant):
    request, caps, raw, expected = _compound_count_case(variant)
    model = _StreamingModel([_wire_output(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog(caps)).stream_advance(request)]
    assert model.calls == 1
    assert isinstance(frames[-1], FastPlannerStreamTerminal) == expected
    if expected:
        assert [a.capability_id for a in frames[-1].advance.activities] == [a['capability_id'] for a in raw['activities']]
    else:
        assert frames[-1].failure_stage == 'before_commit'


@pytest.mark.asyncio
@pytest.mark.parametrize('variant', ['translated_missing', 'translated_cited', 'literal', 'case_only',
    'selected_value_missing', 'selected_literal', 'bound_value', 'foreign_source', 'invalid_enum'])
async def test_required_enum_source_matches_selected_value_and_original_turn(variant):
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text, outcome, value = '向右转。', 'turn right', 'right'
    cited, bindings, owned = None, {}, None
    expected = variant in {'translated_cited', 'literal', 'case_only', 'selected_literal', 'bound_value'}
    if variant == 'translated_cited':
        cited = '右'
    elif variant == 'literal':
        text = outcome = 'turn right'
    elif variant == 'case_only':
        text = 'Turn Right'
    elif variant in {'selected_value_missing', 'selected_literal'}:
        text, outcome = 'right was the old direction; now turn left', 'turn left'
        value = 'left' if variant == 'selected_literal' else 'right'
    elif variant == 'bound_value':
        bindings = {'direction': 'right'}
    elif variant == 'foreign_source':
        text, outcome, owned, cited = '向左转。另一个要求向右转。', 'turn left', '向左转。', '右'
    elif variant == 'invalid_enum':
        text = outcome = 'turn up'
        value = 'up'
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface)
        found = [t for t in tokens if start <= t['start'] and t['end'] <= start + len(surface)]
        return {'source_start_token_ref': found[0]['ref'], 'source_end_token_ref': found[-1]['ref']}

    responsibility = CognitiveResponsibilityProposal(local_ref='r1', outcome=outcome,
          confidence=1,
        source_evidence=span(owned or text), bindings=bindings)
    request = CognitiveWorkRequest(sid='enum-source-contract', text=text, responsibilities=[responsibility],
        interpretation_confidence=1)
    capability = CatalogCapability(capability_id='soridormi.turn_in_place', agent_id='capability_agent',
        description='Turn in place', input_schema={'type': 'object',
            'properties': {'direction': {'type': 'string', 'enum': ['left', 'right']}},
            'required': ['direction'], 'additionalProperties': False}, behavior_domains=['locomotion'],
        effects=['physical_motion'], available=True, interaction_executable=True, prompt_tier='common')
    raw = {'activities': [{'role': 'capability', 'activity_id': 'turn',
        'capability_id': capability.capability_id, 'args': {'direction': value},
        'argument_sources': {'direction': span(cited)} if cited else {},
        'source_responsibility_refs': ['r1'], 'depends_on': []}],
        'disposition': 'execute', 'coverage': 'complete', 'covered_responsibility_refs': ['r1'], 'confidence': 1, 'unresolved': [], 'reason_summary': 'Realize owned turn.'}
    model = _StreamingModel([_wire_output(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([capability])).stream_advance(request)]
    assert model.calls == 1
    schema = model.last_kwargs['response_format']
    # The decoder offers spans only inside the owning Responsibility's words (2026-10-23).
    assert Draft202012Validator(schema).is_valid(declared_ability_needs(raw, schema)) == expected
    assert isinstance(frames[-1], FastPlannerStreamTerminal) == expected
    if not expected:
        assert frames[-1].failure_stage == 'before_commit'


@pytest.mark.asyncio
async def test_work_beside_an_impossible_sibling_is_one_mixed_decision() -> None:
    """Live 2026-10-12 ("wave at me, then make me a cup of coffee"): the model decided
    work + unavailable correctly and the Host rejected the impossible sibling as having
    no terminal Activity."""
    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="r1", outcome="walk forward for ten seconds",
                                        bindings={"duration_s": 10}, confidence=0.99),
        CognitiveResponsibilityProposal(local_ref="r2", outcome="make me a cup of coffee",
                                        confidence=0.99),
    ]
    request = CognitiveWorkRequest(sid="turn-mixed-limit", text="向前走十秒，然后帮我做一杯咖啡", language="zh-CN",
                                   responsibilities=responsibilities, interpretation_confidence=0.99, context={})
    decision = {
        "responsibility_decisions": {"r1": {"decision": "work", "missing": []},
                                     "r2": {"decision": "unavailable", "missing": ["a capability to brew coffee"]}},
        "activities": [{"role": "capability", "capability_id": "soridormi.walk_forward", "activity_id": "act_walk",
                        "args": {"duration_s": 10}, "argument_sources": {},
                        "depends_on": [], "source_responsibility_refs": ["r1"]}],
        "disposition": "mixed", "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"],
        "confidence": 1.0, "unresolved": [], "reason_summary": "Walk; coffee is not possible.",
    }
    model = _StreamingModel([_wire_output(decision)])
    frames = [frame async for frame in PlannerResolver(model, _Catalog([_walk_catalog_capability()])).stream_advance(request)]
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    advance = frames[-1].advance
    assert advance.disposition == "mixed"
    assert [(item.role, item.source_responsibility_refs) for item in advance.activities] == [
        ("capability", ["r1"]), ("unavailable", ["r2"])]


@pytest.mark.asyncio
async def test_a_missing_method_remains_expressible_without_an_umi_category() -> None:
    """Live 2026-10-12 ("tell me a joke"): SC told the joke, then the Planner decided the
    joke unavailable and SC had to say it could not tell jokes."""
    request = _request()
    schema = fast_streaming_advance_response_schema(["reply"], responsibilities=request.responsibilities, capabilities=[])
    decision = schema["properties"]["responsibility_decisions"]["properties"]["reply"]
    assert [branch["properties"]["decision"]["enum"] for branch in decision.get("oneOf", [decision])] == [["answer", "clarify"], ["unavailable"]]
    assert "unavailable" in [state["properties"]["disposition"]["enum"][0] for state in schema["oneOf"]]
    limited = {"responsibility_decisions": {"reply": {"decision": "unavailable", "missing": ["a joke capability"]}},
               "activities": [], "disposition": "unavailable", "coverage": "uncertain",
               "covered_responsibility_refs": ["reply"], "confidence": 1.0, "unresolved": [], "reason_summary": "No jokes."}
    frames = [frame async for frame in PlannerResolver(_StreamingModel([_wire_output(limited)]), _Catalog()).stream_advance(request)]
    assert isinstance(frames[-1], FastPlannerStreamTerminal)
    assert frames[-1].advance.disposition == "unavailable"
    assert not any(item.role == "capability" for item in frames[-1].advance.activities)


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["identical", "conflicting"])
async def test_an_activity_listed_twice_is_one_activity(variant) -> None:
    """Live 2026-10-12 (ctl_weather_zh): the decoder repeated a complete read with the same
    activity_id; one identity is one Activity, while conflicting content still fails closed."""
    request, _source = _body_request()
    walk = {"role": "capability", "capability_id": "soridormi.walk_forward", "activity_id": "act_walk",
            "args": {"duration_s": 10}, "argument_sources": {}, "depends_on": [], "source_responsibility_refs": ["walk"]}
    repeat = walk if variant == "identical" else {**walk, "args": {"duration_s": 5}}
    decision = {"responsibility_decisions": {"walk": {"decision": "work", "missing": []}},
                "activities": [walk, repeat], "disposition": "execute", "coverage": "complete",
                "covered_responsibility_refs": ["walk"], "confidence": 1.0, "unresolved": [], "reason_summary": "Walk."}
    frames = [frame async for frame in PlannerResolver(
        _StreamingModel([_wire_output(decision)]), _Catalog([_walk_catalog_capability()])).stream_advance(request)]
    if variant == "identical":
        assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
        assert [item.activity_id for item in frames[-1].advance.activities] == ["act_walk"]
        assert frames[-1].advance.metadata["repeated_activity_normalization"][0]["activity_id"] == "act_walk"
    else:
        assert isinstance(frames[-1], FastPlannerStreamFailure)


def test_outcome_spans_cannot_reuse_user_turn_token_names():
    """Live 2026-10-12 (cond_rain_nod_en): the model cited user-turn t6 ("Shanghai") tagged
    with r1, and the Host resolved t6 inside UMI's reordered outcome, where it is "rain"."""
    from shared.chromie_contracts.plan import FastPlannerResponsibilityArgumentSource
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "If it's going to rain in Shanghai today, nod twice."
    outcome = "nod twice if it's going to rain in Shanghai today"
    responsibility = CognitiveResponsibilityProposal(local_ref="r1", outcome=outcome,  confidence=1)
    capability = {"capability_id": "test.weather", "input_schema": {"type": "object",
        "properties": {"location": {"type": "string"}}, "required": ["location"], "additionalProperties": False},
        "hints": {"resource_contract": {"provider_role": "acquire_information"}}}
    schema = fast_streaming_advance_response_schema(
        ["r1"], responsibilities=[responsibility], capabilities=[capability],
        source_token_refs=[token["ref"] for token in user_turn_source_tokens(text)], original_user_text=text)
    items = schema["properties"]["activities"]["items"]
    branch = next(item for item in items.get("oneOf", [items]) if item["properties"]["role"]["enum"] == ["capability"])
    location = Draft202012Validator(schema).evolve(
        schema=branch["properties"]["argument_sources"]["properties"]["location"])
    assert location.is_valid({"source_start_token_ref": "t6", "source_end_token_ref": "t6"})
    assert not location.is_valid({"source_start_token_ref": "t6", "source_end_token_ref": "t6", "source_responsibility_ref": "r1"})
    assert location.is_valid({"source_start_token_ref": "r1.t8", "source_end_token_ref": "r1.t8", "source_responsibility_ref": "r1"})
    with pytest.raises(ValueError):
        FastPlannerResponsibilityArgumentSource(source_start_token_ref="t6", source_end_token_ref="t6", source_responsibility_ref="r1")


def test_decoder_keeps_exact_integral_bounds_and_strips_fractional_ones():
    """Live 2026-10-12 (mix_nod_fly): count=1 against a provider minimum of 2 passed the
    decoder because every number bound was stripped; XGrammar is exact for integral bounds."""
    from agent.app.clients.sglang_protocol import _stream_decoder_constraints

    node = {"type": "object", "properties": {
        "count": {"type": "number", "minimum": 2, "maximum": 8},
        "speed": {"type": "number", "minimum": 0.05, "maximum": 0.5},
        "duration_s": {"type": "number", "minimum": 1.0, "maximum": 10.0, "exclusiveMaximum": 11}}}
    _stream_decoder_constraints(node)
    properties = node["properties"]
    assert properties["count"] == {"type": "number", "minimum": 2, "maximum": 8}
    assert properties["speed"] == {"type": "number"}
    assert properties["duration_s"] == {"type": "number", "minimum": 1.0, "maximum": 10.0}


def test_a_conditional_plans_its_read_and_holds_the_action():
    """Live 2026-10-12, runs 1-4: "wave if it will be sunny tomorrow" was forced into one
    stage, and the model then wrote the other stage's Activities (a wave as a second read,
    or a wave depending on a missing read). Owner choice B: one Plan carries the read and
    the dependent action, which is deferred until the re-entry decides it."""
    from shared.chromie_contracts.plan import FastPlannerAdvanceModelOutput

    from agent.app.planner_fast_validation import normalize_fast_capability_activity_purpose

    responsibility = CognitiveResponsibilityProposal(
        local_ref="r1", outcome="wave your hand if it will be sunny in Beijing tomorrow",
         confidence=1.0)
    weather = {"capability_id": "test.weather", "input_schema": {"type": "object", "properties": {},
               "additionalProperties": False},
               "hints": {"resource_contract": {"provider_role": "acquire_information"}}}
    wave = {"capability_id": "test.wave", "input_schema": {"type": "object", "properties": {},
            "additionalProperties": False}, "effects": ["physical_motion"]}
    schema = fast_streaming_advance_response_schema(
        ["r1"], responsibilities=[responsibility], capabilities=[weather, wave])
    validator = Draft202012Validator(schema)
    read = {"role": "capability", "capability_id": "test.weather", "activity_id": "act_weather",
            "args": {}, "depends_on": [], "source_responsibility_refs": ["r1"],
            "step_purpose": "acquire_information", "expected_outcome": "tomorrow's Beijing forecast",
            "deferred_requirement": "wave only if tomorrow is sunny in Beijing"}
    held = {"role": "capability", "capability_id": "test.wave", "activity_id": "act_wave", "args": {},
            "depends_on": ["act_weather"], "source_responsibility_refs": ["r1"], "deferred": True}

    def output(activities):
        return _counted({"responsibility_decisions": {"r1": {"decision": "work", "missing": []}},
                "activities": activities, "disposition": "execute", "coverage": "complete",
                "covered_responsibility_refs": ["r1"], "confidence": 1.0, "unresolved": [],
                "reason_summary": "Read the forecast; the wave waits on it."})

    assert validator.is_valid(output([read, held]))
    # Live 2026-10-12 (B): the wait was also modelled as a clarification of the same work.
    waiting = {"role": "clarification", "activity_id": "wait_weather", "source_responsibility_refs": ["r1"],
               "information_gaps": [{"gap_id": "weather", "description": "The forecast decides the wave.",
                                     "required_for": ["condition"], "preferred_resolution": "ask_user",
                                     "source_kind": "execution_input"}]}
    assert not validator.is_valid(output([read, held, waiting]))
    undeclared = {key: value for key, value in held.items() if key != "deferred"}
    assert not validator.is_valid(output([read, undeclared])), "every effect states deferred"

    def host(activities):
        return normalize_fast_capability_activity_purpose(
            FastPlannerAdvanceModelOutput.model_validate(_uncounted(output(activities))), capabilities=[weather, wave])

    assert [item.deferred for item in host([read, held]).activities] == [False, True]
    # The ref names a single Goal. An edge orders Work but cannot grant the
    # permission to run an effect in the read stage, in either array order.
    from agent.app.clients.sglang_protocol import _openai_response_format
    wire = Draft202012Validator(_openai_response_format(schema)["json_schema"]["schema"])
    ready = {**held, "deferred": False}
    now = {**ready, "depends_on": []}
    answer = {"role": "complete_response", "activity_id": "answer", "source_responsibility_refs": ["r1"],
              "timing": "ordered_with_work", "rationale": "Communicate the final result."}
    for contract in (validator, wire):
        assert contract.is_valid(output([read, held]))
        assert contract.is_valid(output([now, answer]))
        assert contract.is_valid(output([read, answer]))
        for invalid in ([read, ready], [now, read], [read, held, answer], [answer, read, held],
                        [read, {**held, "depends_on": []}]):
            assert not contract.is_valid(output(invalid))
    with pytest.raises(PlannerDTOContractError, match="separate Plans"):
        host([read, ready])
    with pytest.raises(PlannerDTOContractError, match="Ordered communication"):
        host([read, held, answer])
    with pytest.raises(PlannerDTOContractError, match="waits on a read"):
        host([read, {**held, "depends_on": []}])
    with pytest.raises(PlannerDTOContractError, match="waits only on reads"):
        host([read, {**held, "activity_id": "act_wave_now", "deferred": False, "depends_on": []},
              {**held, "depends_on": ["act_wave_now"]}])


def test_read_and_ready_effect_preserve_distinct_owners_and_dependencies():
    from agent.app.clients.sglang_protocol import _openai_response_format
    from agent.app.planner_fast_validation import normalize_fast_capability_activity_purpose

    owners = [CognitiveResponsibilityProposal(local_ref=ref, outcome=text, confidence=1)
              for ref, text in [("measurement", "read the temperature"), ("gesture", "wave to me")]]
    capabilities = [{"capability_id": cap, "input_schema": {"type": "object", "properties": {}},
                     "hints": hints, "can_run_parallel": True, "parallel_metadata_declared": True}
                    for cap, hints in [("test.sensor", {"resource_contract": {"provider_role": "acquire_information"}}),
                                       ("test.gesture", {})]]
    refs = [owner.local_ref for owner in owners]
    schema = fast_streaming_advance_response_schema(refs, responsibilities=owners, capabilities=capabilities)
    wire = Draft202012Validator(_openai_response_format(schema)["json_schema"]["schema"])
    read = {"role": "capability", "activity_id": "read", "capability_id": "test.sensor", "args": {},
            "source_responsibility_refs": ["measurement"], "depends_on": [],
            "deferred_requirement": "Report the measured temperature."}
    wave = {"role": "capability", "activity_id": "wave", "capability_id": "test.gesture", "args": {},
            "source_responsibility_refs": ["gesture"], "deferred": False, "depends_on": ["read"]}
    payload = _counted({"responsibility_decisions": {ref: {"decision": "work", "missing": []} for ref in refs},
                        "covered_responsibility_refs": refs, "disposition": "execute", "coverage": "complete",
                        "activities": [read, wave], "confidence": 1.0, "unresolved": [], "reason_summary": "Read, then wave."})
    assert wire.is_valid(payload)
    def host(raw):
        return normalize_fast_capability_activity_purpose(
            FastPlannerAdvanceModelOutput.model_validate(_uncounted(raw)), capabilities=capabilities)
    assert host(payload).activities[1].depends_on == ["read"]
    # For one Goal the effect may instead be held for that Goal's read. An
    # independent acknowledgement needs no order against the held step.
    one = fast_streaming_advance_response_schema(refs[:1], responsibilities=owners[:1], capabilities=capabilities)
    held = {**wave, "source_responsibility_refs": refs[:1], "deferred": True}
    concurrent = {"role": "complete_response", "activity_id": "receipt", "source_responsibility_refs": refs[:1],
                  "timing": "concurrent_with_work", "rationale": "Acknowledge without claiming a result."}
    staged = {**payload, "responsibility_decisions": {"measurement": payload["responsibility_decisions"]["measurement"]},
              "covered_responsibility_refs": refs[:1], "activity_count": 3, "activities": [read, held, concurrent]}
    assert Draft202012Validator(_openai_response_format(one)["json_schema"]["schema"]).is_valid(staged)
    assert host(staged).activities[1].deferred
    # Shared Work gives both owners the read. The gesture owner now has an
    # illegal mixed stage even though the two source lists are not equal.
    payload["activities"][0]["source_responsibility_refs"] = refs
    with pytest.raises(PlannerDTOContractError, match="separate Plans"):
        host(payload)


def test_a_mixed_limitation_gets_no_activity():
    """Live 2026-10-12 (wave at me, then make me coffee): coffee was decided unavailable,
    then also given a clarification Activity; Host rejected the whole turn, wave included."""
    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="r1", outcome="wave at me",  confidence=1.0),
        CognitiveResponsibilityProposal(local_ref="r2", outcome="make me a cup of coffee",
                                        confidence=1.0),
    ]
    wave = {"capability_id": "test.wave", "input_schema": {"type": "object", "properties": {},
            "additionalProperties": False}, "effects": ["physical_motion"]}
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=responsibilities, capabilities=[wave])
    validator = Draft202012Validator(schema)
    waving = {"role": "capability", "capability_id": "test.wave", "activity_id": "act_wave", "args": {},
              "depends_on": [], "source_responsibility_refs": ["r1"]}
    asking = {"role": "clarification", "activity_id": "clarify_coffee", "source_responsibility_refs": ["r2"],
              "information_gaps": []}

    def output(activities):
        return _counted({"responsibility_decisions": {"r1": {"decision": "work", "missing": []},
                                             "r2": {"decision": "unavailable", "missing": ["a coffee machine"]}},
                "activities": activities, "disposition": "mixed", "coverage": "complete",
                "covered_responsibility_refs": ["r1", "r2"], "confidence": 1.0, "unresolved": [],
                "reason_summary": "Wave; coffee is not possible."})

    assert validator.is_valid(output([waving]))
    assert not validator.is_valid(output([waving, asking]))
    # Nor can a started clarification be pushed onto the wave: r1 decided work.
    assert not validator.is_valid(output([waving, {**asking, "source_responsibility_refs": ["r1"]}]))
    mixed = {json.dumps(state["properties"]["responsibility_decisions"], sort_keys=True)
             for state in schema["oneOf"] if state["properties"]["disposition"]["enum"] == ["mixed"]}
    assert len(mixed) == 12  # non-uniform pairs of work, answer, clarify, unavailable


def test_two_answers_are_never_mixed_in_the_decoder():
    """Live 2026-10-27 ("I have a headache. Can I take some of grandpa's pills?"): r1 was
    decided answer and r2 answer_from_perception, both respond, yet the decoder still offered
    mixed and Host rejected the turn. Mixed now needs two dispositions, so only respond fits."""
    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="r1", outcome="comfort me about my headache",
                                        confidence=1.0),
        CognitiveResponsibilityProposal(local_ref="r2", outcome="whether I may take the pills",
                                         confidence=1.0),
    ]
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=responsibilities,
                                                    situation_source_refs=["scene:object-1"])
    validator = Draft202012Validator(schema)
    answered = _counted({
        "responsibility_decisions": {
            "r1": {"answer_source": "a Capability or what Chromie knows answers it", "observed_refs": [], "decision": "answer", "missing": []},
            "r2": {"answer_source": "a current observation shows it", "observed_refs": ["scene:object-1"],
                   "decision": "answer_from_perception", "missing": []}},
        "activities": [{"role": "complete_response", "activity_id": "resp_r1", "source_responsibility_refs": ["r1"],
                        "rationale": "Comfort the person."}],
        "disposition": "respond", "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"],
        "confidence": 1.0, "unresolved": [], "reason_summary": "Answer both."})
    assert validator.is_valid(answered)
    assert not validator.is_valid({**answered, "disposition": "mixed"})


def test_multiple_answers_share_one_disposition_in_the_decoder():
    refs = ["r1", "r2", "r3"]
    responsibilities = [CognitiveResponsibilityProposal(
        local_ref=ref, outcome=f"Answer question {index}", confidence=1.0,
    ) for index, ref in enumerate(refs)]
    schema = fast_streaming_advance_response_schema(
        refs, responsibilities=responsibilities, situation_source_refs=["scene:object-1"],
        capabilities=[{"capability_id": "provider.move", "input_schema": {
            "type": "object", "properties": {}, "additionalProperties": False,
        }, "effects": ["physical_motion"], "can_run_parallel": True, "parallel_metadata_declared": True}],
    )
    validator = Draft202012Validator(schema)
    question = {"answer_source": "a Capability or what Chromie knows answers it",
                "observed_refs": [], "decision": "answer", "missing": []}
    perceived = {"answer_source": "a current observation shows it", "observed_refs": ["scene:object-1"],
                 "decision": "answer_from_perception", "missing": []}
    answer = {"role": "complete_response", "activity_id": "reply", "source_responsibility_refs": refs,
              "timing": "parallel", "rationale": "Answer the questions together."}
    for last in (question, perceived):
        value = _counted({
            "responsibility_decisions": {"r1": question, "r2": perceived, "r3": last},
            "activities": [answer], "disposition": "respond", "coverage": "complete",
            "covered_responsibility_refs": refs, "confidence": 1.0, "unresolved": [],
            "reason_summary": "One combined answer.",
        })
        validator.validate(value)
        assert not validator.is_valid({**value, "disposition": "mixed"})
    for limited in refs:
        other = [ref for ref in refs if ref != limited]
        value = _counted({
            "responsibility_decisions": {
                **dict.fromkeys(other, question),
                limited: {**question, "decision": "unavailable", "missing": ["a provider"]},
            },
            "activities": [{**answer, "source_responsibility_refs": other}], "disposition": "mixed",
            "coverage": "complete", "covered_responsibility_refs": refs, "confidence": 1.0,
            "unresolved": [], "reason_summary": "One unavailable effect beside two answers.",
        })
        validator.validate(value)


def _answer_beside_body(decision: dict[str, Any], activities: list[dict[str, Any]]):
    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="r1", outcome="perform it",  confidence=1.0),
        CognitiveResponsibilityProposal(local_ref="r2", outcome="answer the question",  confidence=1.0),
    ]
    wave = {"capability_id": "test.wave", "input_schema": {"type": "object", "properties": {},
            "additionalProperties": False}, "effects": ["physical_motion"], "can_run_parallel": True, "parallel_metadata_declared": True}
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=responsibilities, capabilities=[wave])
    output = {"responsibility_decisions": {"r1": decision, "r2": {"decision": "answer", "missing": []}},
              "activities": activities, "disposition": "mixed", "coverage": "complete",
              "covered_responsibility_refs": ["r1", "r2"], "confidence": 1.0, "unresolved": [],
              "reason_summary": "x"}
    return schema, _counted(output)


def test_an_answer_beside_a_limitation_is_mixed_with_only_its_response():
    """Live 2026-10-13 ("你会后空翻吗？翻一个给我看看！"): an answer plus a limitation is mixed,
    and Host adds the limitation, so the response is the only authored Activity."""
    from agent.app.planner_fast_validation import project_responsibility_decisions

    respond = {"role": "complete_response", "activity_id": "resp_r2", "source_responsibility_refs": ["r2"],
               "rationale": "Answer from what Chromie knows."}
    schema, output = _answer_beside_body({"decision": "unavailable", "missing": ["a backflip ability"]}, [respond])
    assert Draft202012Validator(schema).is_valid(_counted(output))
    assert not Draft202012Validator(schema).is_valid({**_counted(output), "plan_relation": "alternative"})
    projected = project_responsibility_decisions(
        FastPlannerAdvanceModelOutput.model_validate(_uncounted(output)), responsibility_refs=["r1", "r2"])
    assert [(item.role, item.source_responsibility_refs) for item in projected.activities] == [
        ("complete_response", ["r2"]), ("unavailable", ["r1"])]


def test_mixed_work_requires_an_authored_answer_and_timing():
    """A missing answer beside Work cannot acquire parallel timing in Host."""
    from agent.app.planner_fast_validation import project_responsibility_decisions

    waving = {"role": "capability", "capability_id": "test.wave", "activity_id": "act_wave", "args": {},
              "depends_on": [], "source_responsibility_refs": ["r1"]}
    response = {"role": "complete_response", "activity_id": "answer", "source_responsibility_refs": ["r2"],
                "rationale": "Answer after the requested action."}
    for activities in ([waving], [waving, response]):
        schema, output = _answer_beside_body({"decision": "work", "missing": []}, activities)
        assert not Draft202012Validator(schema).is_valid(output)
        with pytest.raises(PlannerDTOContractError, match="authored response|explicit timing"):
            project_responsibility_decisions(FastPlannerAdvanceModelOutput.model_validate(_uncounted(output)),
                                            responsibility_refs=["r1", "r2"])
    for timing in ("sequential", "parallel"):
        for activities in ([waving, {**response, "timing": timing}], [{**response, "timing": timing}, waving]):
            schema, output = _answer_beside_body({"decision": "work", "missing": []}, activities)
            assert Draft202012Validator(schema).is_valid(output)
            assert Draft202012Validator(schema).is_valid({**output, "plan_relation": "alternative"})
            projected = project_responsibility_decisions(FastPlannerAdvanceModelOutput.model_validate(_uncounted(output)),
                                                        responsibility_refs=["r1", "r2"])
            assert [x.activity_id for x in projected.activities] == [x["activity_id"] for x in activities]
            assert next(x for x in projected.activities if x.role == "complete_response").timing == timing


@pytest.mark.parametrize("perceived_count", [1, 2])
@pytest.mark.parametrize("timing", ["sequential", "parallel"])
@pytest.mark.parametrize("before_work", [False, True])
def test_perceived_answer_beside_work_preserves_authored_need(perceived_count, timing, before_work):
    """An observed answer has the same Planner-owned order as any other answer.

    The order_before live failure appended an implicit parallel answer after Work,
    despite the primary result's ordered Need. No Host projection may do that.
    """
    from agent.app.planner_fast_validation import project_responsibility_decisions
    from agent.app.clients.sglang_protocol import _openai_response_format
    from shared.chromie_contracts.plan import PERCEIVED_ANSWER_SOURCE, OTHER_ANSWER_SOURCE
    from shared.chromie_contracts.situation import SituationProjection, SituationInterpretation, SituationSourceRef

    refs = [f"r{i}" for i in range(perceived_count + 1)]
    responsibilities = [CognitiveResponsibilityProposal(local_ref=ref,
        outcome="Report the observed object" if i else "Perform the requested gesture", confidence=1)
        for i, ref in enumerate(refs)]
    capability = {"capability_id": "test.wave", "effects": ["physical_motion"],
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "can_run_parallel": True, "parallel_metadata_declared": True}
    request = CognitiveWorkRequest(sid="perceived-work", text="Report what is here and perform the gesture",
        responsibilities=responsibilities, interpretation_confidence=1,
        context={"situation": SituationProjection.create(turn_id="perceived-work", source_refs=[
            SituationSourceRef(kind="perception", reference_id="frame:1", owner="scene")],
            interpretations=[SituationInterpretation(interpretation_id="scene:object", subject_ref="bottle",
                relation="presence", value="A bottle is here", epistemic_status="established",
                source_refs=["frame:1"])]).model_dump(mode="json")})
    schema = fast_streaming_advance_response_schema(refs, responsibilities=responsibilities,
        capabilities=[capability], situation_source_refs=["scene:object"])
    decisions = {refs[0]: {"answer_source": OTHER_ANSWER_SOURCE, "observed_refs": [],
                           "decision": "work", "needed_abilities_fit": True, "missing": []},
        **{ref: {"answer_source": PERCEIVED_ANSWER_SOURCE, "observed_refs": ["scene:object"],
                 "decision": "answer_from_perception", "missing": []} for ref in refs[1:]}}
    work = {"role": "capability", "activity_id": "wave", "capability_id": "test.wave", "args": {},
            "source_responsibility_refs": refs[:1], "depends_on": []}
    answer = {"role": "complete_response", "activity_id": "observed-answer",
              "source_responsibility_refs": refs[1:], "timing": timing,
              "rationale": "Report the established observation at the requested position."}
    raw = _counted({"responsibility_decisions": decisions, "activities": [answer, work] if before_work else [work, answer],
        "disposition": "mixed", "coverage": "complete", "covered_responsibility_refs": refs,
        "confidence": 1, "unresolved": [], "reason_summary": "Preserve observed answer and gesture order."})
    for contract in (schema, _openai_response_format(schema)["json_schema"]["schema"]):
        Draft202012Validator(contract).validate(raw)
        if perceived_count == 1:
            # Native minimal coverage must not place the answer on the Work sibling.
            missing = {**raw, "activity_count": 1, "activities": [work]}
            assert not Draft202012Validator(contract).is_valid(missing)
    projected = project_responsibility_decisions(
        FastPlannerAdvanceModelOutput.model_validate(_uncounted(raw)), responsibility_refs=refs)
    assert [item.activity_id for item in projected.activities] == [item["activity_id"] for item in raw["activities"]]
    actual = next(item for item in projected.activities if item.role == "complete_response")
    assert actual.timing == timing
    assert actual.situation_interpretation_refs == ["scene:object"]
    validate_fast_advance_output(projected, request=request, responsibilities=responsibilities, capabilities=[capability])
    forbidden_dependency = projected.model_copy(update={"activities": [
        activity.model_copy(update={"depends_on": [answer["activity_id"]]})
        if activity.role == "capability" else activity for activity in projected.activities]})
    with pytest.raises(PlannerDTOContractError, match="independent provider-qualified|earlier Capability"):
        validate_fast_advance_output(forbidden_dependency, request=request,
            responsibilities=responsibilities, capabilities=[capability])
    if timing == "parallel":
        with pytest.raises(PlannerDTOContractError, match="independent provider-qualified"):
            validate_fast_advance_output(projected, request=request, responsibilities=responsibilities,
                capabilities=[{**capability, "can_run_parallel": False}])
    for activities, message in (([work], "authored response"),
        ([{key: value for key, value in answer.items() if key != "timing"}, work], "explicit timing")):
        bad = FastPlannerAdvanceModelOutput.model_validate({**_uncounted(raw), "activities": activities})
        with pytest.raises(PlannerDTOContractError, match=message):
            project_responsibility_decisions(bad, responsibility_refs=refs)


def test_native_coverage_does_not_force_work_before_a_sibling_answer():
    """Live 2026-10-20 ("我考了满分！快跟我一起庆祝一下！"): r1 was decided answer and r2
    work; the model counted one Activity, spent it on r1's response and left the
    celebration without one, so Host rejected the turn. Both primary Activities are
    required without excluding response-before-Work or longer multi-step plans."""
    from agent.app.clients.sglang_protocol import _openai_response_format

    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="r1", outcome="share in the news",
                                        confidence=1.0),
        CognitiveResponsibilityProposal(local_ref="r2", outcome="celebrate with me",
                                        confidence=1.0),
    ]
    celebrate = {"capability_id": "test.celebrate", "effects": ["physical_motion"],
                 "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}}
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=responsibilities,
                                                    capabilities=[celebrate])
    wire = _openai_response_format(schema)["json_schema"]["schema"]
    celebrating = {"role": "capability", "source_responsibility_refs": ["r2"], "capability_id": "test.celebrate",
                   "activity_id": "act_celebrate", "args": {}, "depends_on": []}
    responding = {"role": "complete_response", "source_responsibility_refs": ["r1"], "activity_id": "act_r1",
                  "rationale": "Share in the news.", "timing": "sequential"}

    def output(decision, activities):
        missing = ["a way to celebrate"] if decision == "unavailable" else []
        return _counted({"responsibility_decisions": {"r1": {"decision": "answer", "missing": []},
                                                      "r2": {"decision": decision, "missing": missing}},
                         "activities": activities, "disposition": "mixed", "coverage": "complete",
                         "covered_responsibility_refs": ["r1", "r2"], "confidence": 1.0, "unresolved": [],
                         "reason_summary": "x"})

    for validator in (Draft202012Validator(schema), Draft202012Validator(wire)):
        assert not validator.is_valid(output("work", [responding]))
        assert validator.is_valid(output("work", [responding, celebrating]))
        assert not validator.is_valid(output("work", [celebrating]))
        assert validator.is_valid(output("work", [celebrating, responding]))
        another = {**celebrating, "activity_id": "act_second"}
        for activities in ([celebrating, another, responding], [responding, celebrating, another],
                           [celebrating, responding, another]):
            assert validator.is_valid(output("work", activities))
        # A sibling answer still needs no authored Activity beside a limitation.
        assert validator.is_valid(output("unavailable", [responding]))


def test_decision_states_share_each_activity_branch_on_the_wire():
    """Two-Responsibility decision states repeat Activity branches; compiled inline they
    took 2.7 s of grammar compilation instead of 1.1 s. Sharing keeps the language."""
    from agent.app.clients.sglang_protocol import _openai_response_format

    responsibilities = [
        CognitiveResponsibilityProposal(local_ref="r1", outcome="wave at me",  confidence=1.0),
        CognitiveResponsibilityProposal(local_ref="r2", outcome="nod twice",  confidence=1.0),
    ]
    capabilities = [{"capability_id": f"test.{name}", "effects": ["physical_motion"],
                     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}}
                    for name in ("wave", "nod")]
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=responsibilities,
                                                    capabilities=capabilities)
    wire = _openai_response_format(schema)["json_schema"]["schema"]
    inline = sum(len(slot.get("oneOf", [])) for state in schema["oneOf"]
                 for array in state["properties"]["activities"].get("oneOf", [state["properties"]["activities"]])
                 for slot in [array.get("items"), *array.get("prefixItems", [])] if isinstance(slot, dict))
    shared = [key for key in wire["$defs"] if key.startswith("FastActivityBranch")]
    assert inline > 0 and shared
    assert len(json.dumps(wire)) < len(json.dumps(schema))

    def resolved(node):
        while "$ref" in node:
            node = wire["$defs"][node["$ref"].rsplit("/", 1)[-1]]
        return node

    inspected = 0
    for state in wire["oneOf"]:
        activities = resolved(state["properties"]["activities"])
        for array in activities.get("oneOf", [activities]):
            array = resolved(array)
            for slot in [array.get("items"), *array.get("prefixItems", [])]:
                if not isinstance(slot, dict):
                    continue
                assert "$ref" in slot
                inspected += 1
                body = resolved(slot)
                assert all("$ref" in branch for branch in body.get("oneOf", []))
    assert inspected > 0

    def act(name, ref):
        return {"role": "capability", "capability_id": f"test.{name}", "activity_id": name, "args": {},
                "depends_on": [], "source_responsibility_refs": [ref]}

    def output(decisions, activities, disposition):
        return _counted({"responsibility_decisions": decisions, "activities": activities, "disposition": disposition,
                "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"], "confidence": 1.0,
                "unresolved": [], "reason_summary": "x"})

    work = {"decision": "work", "missing": []}
    limited = {"decision": "unavailable", "missing": ["x"]}
    samples = [output({"r1": work, "r2": work}, [act("wave", "r1"), act("nod", "r2")], "execute"),
               output({"r1": work, "r2": limited}, [act("wave", "r1")], "mixed"),
               output({"r1": work, "r2": limited}, [act("wave", "r1"), act("nod", "r2")], "mixed")]
    for sample in samples:
        assert Draft202012Validator(wire).is_valid(_counted(sample)) == Draft202012Validator(schema).is_valid(_counted(sample))
    assert [Draft202012Validator(wire).is_valid(_counted(sample)) for sample in samples] == [True, True, False]


def test_the_activity_count_comes_first_and_fixes_how_many_activities_follow():
    """Live 2026-10-13/14 ("Could you bring me the milk, please?", "Can you get me the TV
    remote?"): a value-closing token such as ``"]},`` committed the decoder to another
    Activity, and the model copied the delivery it had just written. The count is now
    chosen first, so the array cannot grow past it."""
    from agent.app.planner_model_contract import take_activity_count

    source = CognitiveResponsibilityProposal(local_ref="r1", outcome="bring the milk",
                                             confidence=1.0)
    fetch = {"capability_id": "test.fetch", "effects": ["physical_motion"],
             "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}}
    schema = fast_streaming_advance_response_schema(["r1"], responsibilities=[source], capabilities=[fetch])
    Draft202012Validator.check_schema(schema)
    for state in schema["oneOf"]:
        names = list(state["properties"])
        assert names.index("activity_count") == names.index("activities") - 1
        count = state["properties"]["activity_count"]["enum"]
        assert len(count) == 1 and state["properties"]["activities"]["minItems"] == count[0] == state["properties"]["activities"]["maxItems"]
        array = state["properties"]["activities"]
        if array.get("prefixItems") and len(array["prefixItems"]) == count[0]:
            assert array["items"] is False
    delivery = {"role": "capability", "capability_id": "test.fetch", "activity_id": "act_0", "args": {},
                "depends_on": [], "source_responsibility_refs": ["r1"]}

    def output(count, activities):
        return {"plan_relation": "exact", "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
                "activity_count": count,
                "activities": activities, "disposition": "execute", "coverage": "complete",
                "covered_responsibility_refs": ["r1"], "confidence": 1.0, "unresolved": [], "reason_summary": "x"}

    validator = Draft202012Validator(schema)
    assert validator.is_valid(output(1, [delivery]))
    assert not validator.is_valid(output(1, [delivery, {**delivery, "activity_id": "act_1"}]))
    assert not validator.is_valid({key: value for key, value in output(1, [delivery]).items() if key != "activity_count"})
    raw = output(1, [delivery])
    assert take_activity_count(raw) == 1 and "activity_count" not in raw
    with pytest.raises(PlannerDTOContractError, match="activity_count must equal"):
        take_activity_count(output(2, [delivery]))


def test_an_activity_names_its_responsibilities_before_its_capability():
    """Live 2026-10-15 (info_umbrella_zh): one weather read served "will it rain" and "should I
    take an umbrella" but, written after its args, was bound to the first only (Host: "r2 was
    decided work without its Activity"). Each Activity now names its Responsibilities first."""
    sources = [CognitiveResponsibilityProposal(local_ref=ref, outcome=text,
                                               confidence=1.0)
               for ref, text in (("r1", "will it rain tomorrow"), ("r2", "should I take an umbrella"))]
    read = {"capability_id": "test.weather", "effects": ["information"],
            "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}}
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=sources, capabilities=[read])
    seen = []

    def walk(node):
        if isinstance(node, dict):
            properties = node.get("properties")
            if isinstance(properties, dict) and "role" in properties and "source_responsibility_refs" in properties:
                names = list(properties)
                seen.append(names[:2])
                for constraint in ("timing", "depends_on"):
                    for realization in ("capability_id", "args", "rationale"):
                        if constraint in names and realization in names:
                            assert names.index(constraint) < names.index(realization), names
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    assert seen and all(names == ["role", "source_responsibility_refs"] for names in seen)


def test_argument_spans_stay_inside_a_responsibilitys_own_words():
    """Live 2026-10-23 (mix_water_time_zh): "帮我拿瓶水，顺便告诉我现在几点。" cited "瓶水，", the
    comma past the fetch's own words, and Host stopped the turn. The decoder offers only spans
    inside the source words of a Responsibility the Capability can serve."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "北京天气怎么样，顺便给我讲个笑话。"
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface)
        found = [t for t in tokens if start <= t["start"] and t["end"] <= start + len(surface)]
        return {"source_start_token_ref": found[0]["ref"], "source_end_token_ref": found[-1]["ref"]}

    weather = CognitiveResponsibilityProposal(local_ref="r1", outcome="北京天气怎么样",
                                              confidence=1.0, source_evidence=span("北京天气怎么样"))
    joke = CognitiveResponsibilityProposal(local_ref="r2", outcome="给我讲个笑话",
                                            confidence=1.0, source_evidence=span("给我讲个笑话"))
    read = {"capability_id": "test.weather", "effects": ["information"], "can_run_parallel": True, "parallel_metadata_declared": True, "input_schema": {
        "type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
        "additionalProperties": False}}
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=[weather, joke], capabilities=[read],
                                                    source_token_refs=[t["ref"] for t in tokens])

    def output(location_span):
        return {"plan_relation": "exact", "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []},
                                             "r2": {"needed_abilities_fit": True, "decision": "answer", "missing": []}},
                "activity_count": 2,
                "activities": [{"role": "capability", "source_responsibility_refs": ["r1"], "capability_id": "test.weather",
                                "activity_id": "act_0", "args": {"location": "北京"},
                                "argument_sources": {"location": location_span}, "depends_on": []},
                               {"role": "complete_response", "activity_id": "act_1", "source_responsibility_refs": ["r2"],
                                "timing": "concurrent_with_work", "rationale": "x"}],
                "disposition": "mixed", "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"],
                "confidence": 1.0, "unresolved": [], "reason_summary": "x"}

    validator = Draft202012Validator(schema)
    assert validator.is_valid(output(span("北京")))
    assert not validator.is_valid(output(span("怎么样，")))  # past its own words
    assert not validator.is_valid(output(span("笑话")))  # words of a Responsibility it cannot serve


@pytest.mark.asyncio
@pytest.mark.parametrize("same_args", [True, False])
async def test_an_identical_read_written_for_a_second_question_serves_both(same_args):
    """Live 2026-10-22/23 (info_umbrella_zh): "明天北京会下雨吗？我要不要带伞？" planned a second,
    identical weather read for the umbrella question, citing the first question's "北京"; Host
    rejected the turn. Owner decision 2026-10-23: one identical idempotent read serves both
    Responsibilities and is then validated; different arguments stay two reads."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "明天北京会下雨吗？我要不要带伞？"
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface)
        found = [t for t in tokens if start <= t["start"] and t["end"] <= start + len(surface)]
        return {"source_start_token_ref": found[0]["ref"], "source_end_token_ref": found[-1]["ref"]}

    request = CognitiveWorkRequest(sid="umbrella", text=text, language="zh-CN", interpretation_confidence=1.0,
        responsibilities=[CognitiveResponsibilityProposal(local_ref=ref, outcome=words,
                                                          confidence=1.0, source_evidence=span(words))
                          for ref, words in (("r1", "明天北京会下雨吗"), ("r2", "我要不要带伞"))])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "semantic_scope": {
            "responsibility_type": "acquire_and_deliver_resource", "resource_kinds": ["information"]}})

    def read(activity_id, ref, location, depends_on):
        return {"role": "capability", "source_responsibility_refs": [ref], "capability_id": "chromie.weather.lookup",
                "activity_id": activity_id, "args": {"location": location},
                "argument_sources": {"location": span("北京")}, "depends_on": depends_on}

    raw = {"ability_needs": [{"need": "read the weather forecast", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {ref: {"needed_abilities_fit": True, "decision": "work", "missing": []}
                                        for ref in ("r1", "r2")},
           "activity_count": 2,
           "activities": [read("act_1", "r1", "北京", []),
                          read("act_2", "r2", "北京" if same_args else "北京市", ["act_1"])],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read the forecast, then advise."}
    model = _StreamingModel([json.dumps(raw, ensure_ascii=False)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    if not same_args:
        assert isinstance(frames[-1], FastPlannerStreamFailure)
        return
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    activity, = frames[-1].advance.activities
    assert activity.activity_id == "act_1" and activity.source_responsibility_refs == ["r1", "r2"]
    repairs = frames[-1].advance.metadata["repeated_activity_normalization"]
    assert repairs[-1]["normalization"] == "identical_read_merged_across_responsibilities"


@pytest.mark.parametrize("shape", ["read_walk_read_same", "read_walk_read_other", "unknown_dependency",
                                   "before_and_after_walk", "second_waits_on_first"])
def test_identical_reads_merge_only_when_they_observe_the_same_state(shape):
    """Review 2026-10-23: idempotent means a repeat changes nothing, not that a read after an
    action sees what a read before it saw. "read → walk → read" lost its second read in both
    merges, and a merged read's unknown dependency vanished before validation."""
    from agent.app.planner_fast_validation import (
        collapse_redundant_idempotent_read_activities, merge_identical_reads_across_responsibilities,
    )

    capabilities = [
        {"capability_id": "test.look", "idempotent": True, "side_effect_free": True,
         "input_schema": {"type": "object", "properties": {"target": {"type": "string"}}}},
        {"capability_id": "test.walk", "idempotent": False, "side_effect_free": False,
         "input_schema": {"type": "object", "properties": {}}},
    ]

    def act(activity_id, capability_id, refs, depends_on):
        return {"role": "capability", "activity_id": activity_id, "capability_id": capability_id,
                "args": {"target": "door"} if capability_id == "test.look" else {}, "argument_sources": {},
                "depends_on": depends_on, "source_responsibility_refs": refs}

    activities, merged = {
        "read_walk_read_same": ([act("look1", "test.look", ["r1"], []), act("walk", "test.walk", ["r1"], ["look1"]),
                                 act("look2", "test.look", ["r1"], ["walk"])], False),
        "read_walk_read_other": ([act("look1", "test.look", ["r1"], []), act("walk", "test.walk", ["r1"], ["look1"]),
                                  act("look2", "test.look", ["r2"], ["walk"])], False),
        "unknown_dependency": ([act("look1", "test.look", ["r1"], []), act("look2", "test.look", ["r2"], ["ghost"])], False),
        "before_and_after_walk": ([act("walk", "test.walk", ["r1"], []), act("look1", "test.look", ["r1"], ["walk"]),
                                   act("look2", "test.look", ["r2"], [])], False),
        "second_waits_on_first": ([act("look1", "test.look", ["r1"], []), act("look2", "test.look", ["r2"], ["look1"])], True),
    }[shape]
    output = FastPlannerAdvanceModelOutput.model_validate({
        "responsibility_decisions": {}, "disposition": "execute", "coverage": "complete",
        "covered_responsibility_refs": ["r1", "r2"], "activities": activities, "confidence": 1,
        "unresolved": [], "reason_summary": "x"})
    kept, _ = merge_identical_reads_across_responsibilities(output, capabilities=capabilities)
    assert ("look2" not in [item.activity_id for item in kept.activities]) is merged
    if shape == "unknown_dependency":
        assert kept.activities[-1].depends_on == ["ghost"]  # left for validation to reject
    collapsed, _ = collapse_redundant_idempotent_read_activities(output, capabilities=capabilities)
    if shape == "read_walk_read_same":
        assert [item.activity_id for item in collapsed.activities] == ["look1", "walk", "look2"]


@pytest.mark.asyncio
@pytest.mark.parametrize("location,earlier", [("Beijing", True), ("Shanghai", True), ("Beijing", False)])
async def test_a_value_resolved_from_earlier_talk_is_cited_from_the_outcome(location, earlier):
    """Live 2026-10-23 (long_park_day_en): "Will it rain there this afternoon?" — UMI's outcome says
    Beijing; the Planner wrote location "Beijing" but cited the turn's "there", and Host rejected
    the turn. Owner decision 2026-10-23: a value found verbatim exactly once in the served
    outcome is cited there; any other unsupported citation still fails closed."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "Will it rain there this afternoon?"
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface)
        found = [t for t in tokens if start <= t["start"] and t["end"] <= start + len(surface)]
        return {"source_start_token_ref": found[0]["ref"], "source_end_token_ref": found[-1]["ref"]}

    request = CognitiveWorkRequest(sid="park", text=text, language="en-US", interpretation_confidence=1.0,
        history=[{"role": "user", "text": "I'm going to the park in Beijing this afternoon."}] if earlier else [],
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="determine and provide the weather forecast for Beijing for this afternoon",
             confidence=1.0, source_evidence=span(text.rstrip("?")))])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "resource_contract": {"provider_role": "acquire_information"},
                                         "semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                                            "resource_kinds": ["information"]}})
    raw = {"ability_needs": [{"need": "read the weather forecast", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
           "activity_count": 1,
           "activities": [{"role": "capability", "source_responsibility_refs": ["r1"], "capability_id": "chromie.weather.lookup",
                           "activity_id": "act_weather", "args": {"location": location},
                           "argument_sources": {"location": span("there")}, "depends_on": []}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read the afternoon forecast."}
    model = _StreamingModel([json.dumps(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    if location == "Shanghai" or not earlier:
        # Not resolved from earlier talk: the person's own words keep authority, so the place is
        # asked for instead of read (2026-10-26; earlier this failed closed).
        assert [item.role for item in frames[-1].advance.activities] == ["clarification"]
        return
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    cited = frames[-1].advance.activities[0].argument_sources["location"]
    assert cited.source_start_token_ref.startswith("r1.") and cited.source_end_token_ref.startswith("r1.")
    assert frames[-1].advance.metadata["citation_reanchoring"][0]["parameter"] == "location"


@pytest.mark.asyncio
@pytest.mark.parametrize("location", ["广州", "深圳"])
async def test_a_value_said_earlier_in_the_same_turn_is_cited_from_the_outcome(location):
    """Live 2026-10-27 (adult_trip_weather_zh): "我明天要去广州出差，那边热不热？" — UMI's span was the
    question clause, the decoder let the Planner cite only "那边" for 广州, and the read became a
    question about the place. A place the person said in this turn moves to the outcome; one they
    never said is still asked for."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "我明天要去广州出差，那边热不热？"
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface)
        found = [t for t in tokens if start <= t["start"] and t["end"] <= start + len(surface)]
        return {"source_start_token_ref": found[0]["ref"], "source_end_token_ref": found[-1]["ref"]}

    request = CognitiveWorkRequest(sid="trip", text=text, language="zh-CN", interpretation_confidence=1.0,
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="回答明天广州的天气是否炎热",  confidence=1.0,
            source_evidence=span("那边热不热"))])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "resource_contract": {"provider_role": "acquire_information"},
                                         "semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                                            "resource_kinds": ["information"]}})
    raw = {"ability_needs": [{"need": "read the weather forecast", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
           "activity_count": 1,
           "activities": [{"role": "capability", "source_responsibility_refs": ["r1"], "capability_id": "chromie.weather.lookup",
                           "activity_id": "act_weather", "args": {"location": location},
                           "argument_sources": {"location": span("那边")}, "depends_on": []}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read tomorrow's forecast."}
    model = _StreamingModel([json.dumps(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    if location == "深圳":
        assert [item.role for item in frames[-1].advance.activities] == ["clarification"]
        return
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    cited = frames[-1].advance.activities[0].argument_sources["location"]
    assert cited.source_start_token_ref.startswith("r1.") and cited.source_end_token_ref.startswith("r1.")


@pytest.mark.asyncio
@pytest.mark.parametrize("location", ["北京", "上海"])
async def test_a_read_merged_across_responsibilities_cites_its_value_from_the_first_outcome(location):
    """Live 2026-10-27 (elder_cold_dress_zh): "北京今天冷不冷？我出门要不要多穿点？" — two identical reads
    (temperature, clothing advice) were merged into one serving r1 and r2, both outcomes said 北京, the
    Planner cited "今天冷", and the place was asked for; Social Cognition then failed the turn. The
    first served outcome holding the value once is cited; a place nobody said is still asked for."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "北京今天冷不冷？我出门要不要多穿点？"
    tokens = user_turn_source_tokens(text)

    def span(surface):
        start = text.index(surface)
        found = [t for t in tokens if start <= t["start"] and t["end"] <= start + len(surface)]
        return {"source_start_token_ref": found[0]["ref"], "source_end_token_ref": found[-1]["ref"]}

    request = CognitiveWorkRequest(sid="cold", text=text, language="zh-CN", interpretation_confidence=1.0,
        responsibilities=[
            CognitiveResponsibilityProposal(local_ref="r1", outcome="回答北京今天的气温情况",
                                            confidence=1.0, source_evidence=span("北京今天冷不冷？")),
            CognitiveResponsibilityProposal(local_ref="r2", outcome="根据北京的气温情况，建议用户出门时是否需要多穿点衣服",
                                             confidence=1.0,
                                            source_evidence=span("我出门要不要多穿点？"))])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "resource_contract": {"provider_role": "acquire_information"},
                                         "semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                                            "resource_kinds": ["information"]}})
    read = {"role": "capability", "capability_id": "chromie.weather.lookup", "args": {"location": location},
            "argument_sources": {"location": span("今天冷")}}
    raw = {"ability_needs": [{"need": "read the weather", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {ref: {"needed_abilities_fit": True, "decision": "work", "missing": []}
                                        for ref in ("r1", "r2")},
           "activity_count": 2,
           "activities": [{**read, "source_responsibility_refs": ["r1"], "activity_id": "act_weather", "depends_on": []},
                          {**read, "source_responsibility_refs": ["r2"], "activity_id": "act_weather_advice",
                           "depends_on": ["act_weather"]}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read today's weather."}
    model = _StreamingModel([json.dumps(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    if location == "上海":
        assert [item.role for item in frames[-1].advance.activities] == ["clarification"]
        return
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    [activity] = frames[-1].advance.activities
    assert sorted(activity.source_responsibility_refs) == ["r1", "r2"]
    cited = activity.argument_sources["location"]
    assert cited.source_responsibility_ref == "r1"
    assert (cited.source_start_token_ref, cited.source_end_token_ref) == ("r1.t2", "r1.t3")


@pytest.mark.asyncio
@pytest.mark.parametrize("location", ["上海", "北京"])
async def test_an_outcome_citation_off_its_value_moves_to_the_value_in_that_outcome(location):
    """Live 2026-10-25 (multi_weather_followup_zh T2): for "那上海呢？" the Planner wrote location
    "上海" but cited outcome tokens r1.t1-r1.t2 ("答上" in "回答上海明天…"), and Host failed the
    turn closed. The tokens move to the value's single verbatim run in that same outcome; a value
    the outcome does not hold still fails closed."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text, outcome = "那上海呢？", "回答上海明天的天气情况"
    tokens = user_turn_source_tokens(text)
    request = CognitiveWorkRequest(sid="follow", text=text, language="zh-CN", interpretation_confidence=1.0,
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome=outcome,  confidence=1.0,
            source_evidence={"source_start_token_ref": tokens[0]["ref"], "source_end_token_ref": tokens[-1]["ref"]})])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "resource_contract": {"provider_role": "acquire_information"},
                                         "semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                                            "resource_kinds": ["information"]}})
    raw = {"ability_needs": [{"need": "read the weather forecast", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
           "activity_count": 1,
           "activities": [{"role": "capability", "source_responsibility_refs": ["r1"], "capability_id": "chromie.weather.lookup",
                           "activity_id": "act_weather", "args": {"location": location},
                           "argument_sources": {"location": {"source_responsibility_ref": "r1",
                                                             "source_start_token_ref": "r1.t1",
                                                             "source_end_token_ref": "r1.t2"}},
                           "depends_on": []}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read the forecast."}
    model = _StreamingModel([json.dumps(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    if location == "北京":
        assert [item.role for item in frames[-1].advance.activities] == ["clarification"]
        return
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    cited = frames[-1].advance.activities[0].argument_sources["location"]
    assert (cited.source_start_token_ref, cited.source_end_token_ref) == ("r1.t2", "r1.t3")
    assert frames[-1].advance.metadata["citation_reanchoring"][0]["normalization"] == "outcome_citation_reanchored_in_outcome"


@pytest.mark.asyncio
@pytest.mark.parametrize("location,kept", [("上海", True), ("上海", False), ("北京", True)])
async def test_a_kept_fact_the_person_told_grounds_a_later_conversations_value(location, kept):
    """Live 2026-10-26 (adult_umbrella_no_city_zh T5): in a later conversation "明天早上上班要不要带伞？"
    was planned for 上海 from the kept fact "用户在上海上班。", but the Planner could cite only the turn,
    whose words lack it, and the turn failed closed. Owner decision 2026-10-26: such a kept fact grounds
    the value; a value no kept fact holds still fails closed."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "明天早上上班要不要带伞？"
    tokens = user_turn_source_tokens(text)
    whole = {"source_start_token_ref": tokens[0]["ref"], "source_end_token_ref": tokens[-1]["ref"]}
    # The working and long-term copies of one kept fact are one fact (live 2026-10-27).
    memory = [{"kind": "fact", "key": "workplace", "text": "用户在上海上班。", "memory_tier": tier,
               "cognitive_roles": ["umi", "ga", "planner"]} for tier in ("long_term", "working")] if kept else []
    request = CognitiveWorkRequest(sid="later", text=text, language="zh-CN", interpretation_confidence=1.0,
        context={"session_memory": {"active_memory": {"entries": memory}}},
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome="回答明天早上上班是否需要带伞",  confidence=1.0,
            source_evidence=whole)])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "resource_contract": {"provider_role": "acquire_information"},
                                         "semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                                            "resource_kinds": ["information"]}})
    raw = {"ability_needs": [{"need": "read the weather forecast", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
           "activity_count": 1,
           "activities": [{"role": "capability", "source_responsibility_refs": ["r1"], "capability_id": "chromie.weather.lookup",
                           "activity_id": "act_weather", "args": {"location": location},
                           "argument_sources": {"location": whole}, "depends_on": []}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read the forecast where they work."}
    model = _StreamingModel([json.dumps(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    if location == "北京" or not kept:
        # No kept fact states it: the person is asked where (2026-10-26), never read for it.
        assert [item.role for item in frames[-1].advance.activities] == ["clarification"]
        return
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    assert "location" not in frames[-1].advance.activities[0].argument_sources
    assert frames[-1].advance.metadata["citation_reanchoring"][0]["normalization"] == "turn_citation_reanchored_to_memory"


@pytest.mark.asyncio
@pytest.mark.parametrize("location,outcome,asks", [
    ("current_location", "回答明天早上上班是否需要带伞", True),
    ("unknown", "回答明天早上上班是否需要带伞", True),
    ("Shanghai", "answer whether to bring an umbrella to work in Shanghai tomorrow morning", False),
])
async def test_a_read_input_no_source_states_is_asked_for_never_read(location, outcome, asks):
    """Live 2026-10-26 (adult_umbrella_no_city_zh): "明天早上上班要不要带伞？" was read for
    "current_location" and, in a later conversation, for "unknown", geocoded to Unknown, Bangladesh,
    and that weather was reported as the person's. A cross-script value stands only where a served
    outcome or a kept fact states it; otherwise the person is asked for that input."""
    from shared.chromie_contracts.user_turn import user_turn_source_tokens

    text = "明天早上上班要不要带伞？"
    tokens = user_turn_source_tokens(text)
    whole = {"source_start_token_ref": tokens[0]["ref"], "source_end_token_ref": tokens[-1]["ref"]}
    request = CognitiveWorkRequest(sid="umbrella", text=text, language="zh-CN", interpretation_confidence=1.0,
        responsibilities=[CognitiveResponsibilityProposal(
            local_ref="r1", outcome=outcome,  confidence=1.0, source_evidence=whole)])
    weather = CatalogCapability(
        capability_id="chromie.weather.lookup", agent_id="chromie.weather", description="Retrieve a forecast.",
        input_schema={"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"],
                      "additionalProperties": False},
        available=True, interaction_executable=True, prompt_tier="common", idempotent=True, side_effect_free=True,
        safety_class="safe_read", hints={"side_effect_free": True, "resource_contract": {"provider_role": "acquire_information"},
                                         "semantic_scope": {"responsibility_type": "acquire_and_deliver_resource",
                                                            "resource_kinds": ["information"]}})
    raw = {"ability_needs": [{"need": "read the weather forecast", "closest_loaded": "chromie.weather.lookup",
                              "closest_loaded_does": "Retrieve a forecast.", "fits": True}],
           "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
           "activity_count": 1,
           "activities": [{"role": "capability", "source_responsibility_refs": ["r1"], "capability_id": "chromie.weather.lookup",
                           "activity_id": "act_weather", "args": {"location": location},
                           "argument_sources": {"location": whole}, "depends_on": []}],
           "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1"],
           "confidence": 1.0, "unresolved": [], "reason_summary": "Read tomorrow morning's forecast."}
    model = _StreamingModel([json.dumps(raw)])
    frames = [f async for f in PlannerResolver(model, _Catalog([weather])).stream_advance(request)]
    assert isinstance(frames[-1], FastPlannerStreamTerminal), frames[-1]
    advance = frames[-1].advance
    if not asks:
        assert [item.role for item in advance.activities] == ["capability"]
        return
    [question] = advance.activities
    assert question.role == "clarification"
    assert [(gap.source_kind, gap.source_reference, gap.required_for) for gap in question.information_gaps] == [
        ("execution_input", "chromie.weather.lookup", ["location"])]
    assert advance.metadata["citation_reanchoring"][0]["normalization"] == "ungrounded_input_clarified"


def test_one_activity_for_every_work_responsibility_serves_them_all():
    """Live 2026-10-15 (info_umbrella_zh, runs 14-16): both Responsibilities were decided work
    and one weather read was written for them, citing the first only; Host rejected the turn."""
    sources = [CognitiveResponsibilityProposal(local_ref=ref, outcome=text,
                                               confidence=1.0)
               for ref, text in (("r1", "will it rain tomorrow"), ("r2", "should I take an umbrella"))]
    read = {"capability_id": "test.weather", "effects": ["information"],
            "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}}
    schema = fast_streaming_advance_response_schema(["r1", "r2"], responsibilities=sources, capabilities=[read])

    def output(refs):
        return {"plan_relation": "exact", "responsibility_decisions": {"r1": {"needed_abilities_fit": True, "decision": "work", "missing": []},
                                             "r2": {"needed_abilities_fit": True, "decision": "work", "missing": []}},
                "activity_count": 1,
                "activities": [{"role": "capability", "source_responsibility_refs": refs,
                                "capability_id": "test.weather", "activity_id": "act_0", "args": {},
                                "depends_on": []}],
                "disposition": "execute", "coverage": "complete", "covered_responsibility_refs": ["r1", "r2"],
                "confidence": 1.0, "unresolved": [], "reason_summary": "x"}

    validator = Draft202012Validator(schema)
    assert not validator.is_valid(output(["r1"]))
    assert validator.is_valid(output(["r1", "r2"]))


@pytest.mark.asyncio
async def test_need_first_ability_guidance_reaches_the_actual_model_packet():
    from agent.app.planner_prompt import CAPABILITY_NEED_PROMPT

    model = _StreamingModel([_wire_output(_valid_output())])
    frames = [frame async for frame in PlannerResolver(model, _Catalog()).stream_advance(_request())]
    assert isinstance(frames[-1], FastPlannerStreamTerminal)
    rendered = str(model.last_prompt).rstrip()
    assert rendered.endswith(CAPABILITY_NEED_PROMPT.rstrip())
    assert rendered.count(CAPABILITY_NEED_PROMPT.rstrip()) == 1


@pytest.mark.parametrize("count", [0, 1, 2, 4])
def test_need_first_guidance_keeps_composable_ability_counts_representable(count):
    from agent.app.planner_model_contract import need_first_response_schema

    schema = need_first_response_schema({
        "type": "object", "additionalProperties": False, "properties": {}, "required": [],
    }, [f"capability:{i}" for i in range(4)])
    output = {"ability_needs": [{
        "need": f"establish distinct outcome {i}", "closest_loaded": f"capability:{i}",
        "closest_loaded_does": f"establish distinct outcome {i}", "fits": True,
    } for i in range(count)]}
    Draft202012Validator(schema).validate(output)


@pytest.mark.parametrize("fixed", [False, True])
def test_fast_unavailable_cannot_contradict_its_own_ability_fits(fixed):
    from agent.app.planner_model_contract import need_first_response_schema

    state = {"type": "object", "additionalProperties": False,
             "properties": {"activity_count": {"const": 0}, "disposition": {"const": "unavailable"}},
             "required": ["activity_count", "disposition"]}
    needs = [{"need": verb, "closest_loaded": "test.fetch", "closest_loaded_does": "fetch an object",
              "fits": True} for verb in ("fetch an object", "deliver the object")]
    schema = need_first_response_schema(state, ["test.fetch"],
                                        retained_need_texts=[item["need"] for item in needs] if fixed else None)
    valid = Draft202012Validator(schema).is_valid
    output = {"activity_count": 0, "disposition": "unavailable", "ability_needs": needs}
    assert not valid(output)
    assert valid({**output, "ability_needs": []}) is not fixed
    for index in (0, 1):
        for mismatch in ({"fits": False}, {"closest_loaded": "none"}):
            varied = [dict(item) for item in needs]
            varied[index].update(mismatch)
            assert valid({**output, "ability_needs": varied})


@pytest.mark.parametrize("branch_count", [1, 4, 100])
def test_need_first_alternatives_share_the_complete_ability_contract(branch_count):
    from copy import deepcopy
    from agent.app.planner_model_contract import need_first_response_schema

    original = {"oneOf": [{
        "type": "object", "additionalProperties": False,
        "properties": {"lane": {"const": str(i)}}, "required": ["lane"],
    } for i in range(branch_count)]}
    before = deepcopy(original)
    schema = need_first_response_schema(original, ["test.read"])
    assert original == before
    assert json.dumps(schema).count('"closest_loaded_does":') == 1
    validator = Draft202012Validator(schema)
    need = {"need": "read a current fact", "closest_loaded": "test.read",
            "closest_loaded_does": "Read a fact", "fits": True}
    for lane in range(branch_count):
        for needs in ([], [need], [need] * 4):
            validator.validate({"lane": str(lane), "ability_needs": needs})
    for output in (
        {"lane": "0"},
        {"lane": "0", "ability_needs": [need] * 5},
        {"lane": "0", "ability_needs": [{**need, "closest_loaded": "unloaded"}]},
        {"lane": "0", "ability_needs": [{**need, "fits": "true"}]},
    ):
        assert not validator.is_valid(output)


@pytest.mark.parametrize("count", [1, 2, 3])
@pytest.mark.parametrize("need_kind", ["empty", "fitting", "unmet", "placeholder"])
def test_native_perceived_response_cannot_complete_declared_work_needs(count, need_kind):
    from agent.app.planner_model_contract import need_first_response_schema, validate_ability_need_realization, PlannerAbilityNeed
    from shared.chromie_contracts.plan import PERCEIVED_ANSWER_SOURCE

    responsibilities = [CognitiveResponsibilityProposal(
        local_ref=f"r{i}", outcome="Report the current visible person", confidence=1)
        for i in range(count)]
    refs = [item.local_ref for item in responsibilities]
    schema = need_first_response_schema(fast_streaming_advance_response_schema(
        refs, responsibilities=responsibilities, capabilities=[], situation_source_refs=["observation:1"]),
        ["test.read"])
    need = {"need": "read the current fact", "closest_loaded": "test.read",
            "closest_loaded_does": "Read the current fact", "fits": need_kind == "fitting"}
    if need_kind == "placeholder":
        need = {"need": "none", "closest_loaded": "none", "closest_loaded_does": "none", "fits": True}
    needs = [] if need_kind == "empty" else [need]
    raw = {"ability_needs": needs, "plan_relation": "exact", "responsibility_decisions": {
        ref: {"answer_source": PERCEIVED_ANSWER_SOURCE, "observed_refs": ["observation:1"],
              "decision": "answer_from_perception", "missing": []} for ref in refs},
        "activity_count": 0, "activities": [], "disposition": "respond", "coverage": "complete",
        "covered_responsibility_refs": refs, "confidence": 1, "unresolved": [], "reason_summary": "Current observation answers it."}
    assert Draft202012Validator(schema).is_valid(raw) == (need_kind == "empty")
    if needs:
        with pytest.raises(PlannerDTOContractError, match="response cannot fulfill declared Work abilities"):
            validate_ability_need_realization([PlannerAbilityNeed.model_validate(need)], [], completes_without_work=True)
    else:
        validate_ability_need_realization([], [], completes_without_work=True)


@pytest.mark.parametrize("retained", [False, True])
@pytest.mark.parametrize("disposition", ["respond", "execute", "mixed", "clarify", "unavailable"])
def test_need_first_state_guard_preserves_work_and_limitation_choices(retained, disposition):
    from agent.app.planner_model_contract import need_first_response_schema

    need = {"need": "read the current fact", "closest_loaded": "none",
            "closest_loaded_does": "No matching loaded contract", "fits": False}
    original = {"oneOf": [{"type": "object", "additionalProperties": False,
        "properties": {"disposition": {"type": "string", "enum": [choice]}}, "required": ["disposition"]}
        for choice in ("respond", "execute", "mixed", "clarify", "unavailable")]}
    schema = need_first_response_schema(original, [],
        retained_need_texts=[need["need"]] if retained else None)
    Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid({"disposition": disposition, "ability_needs": [need]}) == (disposition != "respond")
    assert Draft202012Validator(schema).is_valid({"disposition": "respond", "ability_needs": []}) == (not retained)


@pytest.mark.parametrize("retained", [False, True])
@pytest.mark.parametrize("with_need", [False, True])
@pytest.mark.parametrize("with_future", [False, True])
def test_need_first_response_preserves_only_explicit_future_exception(retained, with_need, with_future):
    from agent.app.planner_model_contract import need_first_response_schema

    need = {"need": "perform the future effect", "closest_loaded": "test.effect",
            "closest_loaded_does": "Perform the requested effect", "fits": True}
    original = {"type": "object", "additionalProperties": False,
        "properties": {"disposition": {"type": "string", "enum": ["respond"]},
            "time_conditions": {"type": "array", "items": {"type": "string"}, "maxItems": 2}},
        "required": ["disposition", "time_conditions"]}
    before = copy.deepcopy(original)
    schema = need_first_response_schema(original, ["test.effect"],
        retained_need_texts=[need["need"]] if retained else None)
    assert original == before
    Draft202012Validator.check_schema(schema)
    raw = {"disposition": "respond", "ability_needs": [need] if with_need else [],
           "time_conditions": ["later"] if with_future else []}
    assert Draft202012Validator(schema).is_valid(raw) == (
        (not retained or with_need) and (not with_need or with_future))



def test_answer_responsibility_does_not_grant_extra_capability_activity_budget():
    waving = {'role': 'capability', 'capability_id': 'test.wave', 'activity_id': 'wave', 'args': {},
              'depends_on': [], 'source_responsibility_refs': ['r1']}
    answer = {'role': 'complete_response', 'activity_id': 'answer', 'source_responsibility_refs': ['r2'],
              'timing': 'sequential', 'rationale': 'Answer after the requested work.'}
    schema, _ = _answer_beside_body({'decision': 'work', 'missing': []}, [waving, answer])
    # Existing Fast contract: at most four executable Activities per Responsibility,
    # plus its terminal communication/input Need. A speech sibling grants no Work slots.
    for count in (2, 5, 10):
        activities = [{**waving, 'activity_id': f'work-{i}'} for i in range(count - 1)] + [answer]
        _, output = _answer_beside_body({'decision': 'work', 'missing': []}, activities)
        assert Draft202012Validator(schema).is_valid(output) == (count <= 5)
    body_response = {**answer, 'activity_id': 'body-answer', 'source_responsibility_refs': ['r1']}
    activities = [{**waving, 'activity_id': f'work-{i}'} for i in range(4)] + [body_response, answer]
    _, output = _answer_beside_body({'decision': 'work', 'missing': []}, activities)
    assert Draft202012Validator(schema).is_valid(output)  # four Work plus two authored Needs
    # Native total slots do not prove the per-Responsibility executable budget.
    request = CognitiveWorkRequest(sid='budget', text='perform it and answer', responsibilities=[
        CognitiveResponsibilityProposal(local_ref='r1', outcome='perform it',  confidence=1),
        CognitiveResponsibilityProposal(local_ref='r2', outcome='answer',  confidence=1)],
        interpretation_confidence=1, context={})
    activities = [{**waving, 'activity_id': f'work-{i}'} for i in range(5)] + [answer]
    _, output = _answer_beside_body({'decision': 'work', 'missing': []}, activities)
    with pytest.raises(PlannerDTOContractError, match='four executable Activities'):
        validate_fast_advance_output(FastPlannerAdvanceModelOutput.model_validate(_uncounted(output)), request=request,
                                    responsibilities=request.responsibilities,
                                    capabilities=[{'capability_id': 'test.wave', 'input_schema': {'type': 'object', 'properties': {}}}])


@pytest.mark.parametrize('mode', ['other', 'body_action'])
@pytest.mark.parametrize('relation', ['before', 'after', 'parallel'])
def test_compound_body_and_speech_keeps_one_work_and_one_need(mode, relation):
    from agent.app.planner_fast_validation import project_responsibility_decisions
    from orchestrator.runtime.planner_advance_projection import canonical_plan_from_fast_advance
    from shared.chromie_contracts.plan import FastPlannerAdvance
    from tests.cognitive_runtime_test_support import body_goal_association

    outcome = {'before': 'tell a story before waving', 'after': 'wave before telling a story',
               'parallel': 'wave while telling a story'}[relation]
    responsibility = CognitiveResponsibilityProposal(local_ref='r1', outcome=outcome,
                                                       confidence=1.0)
    request = CognitiveWorkRequest(sid='compound', text=responsibility.outcome, language='en-US',
                                   responsibilities=[responsibility], interpretation_confidence=1.0, context={})
    capability = {'capability_id': 'test.wave', 'input_schema': {'type': 'object', 'properties': {},
                  'additionalProperties': False}, 'effects': ['physical_motion'], 'can_run_parallel': True, 'parallel_metadata_declared': True}
    wave = {'role': 'capability', 'activity_id': 'wave', 'source_responsibility_refs': ['r1'],
            'capability_id': 'test.wave', 'args': {}, 'depends_on': []}
    response = {'role': 'complete_response', 'activity_id': 'story', 'source_responsibility_refs': ['r1'],
                'timing': 'parallel' if relation == 'parallel' else 'sequential',
                'rationale': 'Realize the explicitly requested story, not optional narration.'}
    activities = [response, wave] if relation == 'before' else [wave, response]
    raw = {'responsibility_decisions': {'r1': {'decision': 'work', 'missing': []}}, 'activities': activities,
           'disposition': 'execute', 'coverage': 'complete', 'covered_responsibility_refs': ['r1'],
           'confidence': 1.0, 'unresolved': [], 'reason_summary': 'Preserve both requested effects.'}
    schema = fast_streaming_advance_response_schema(['r1'], responsibilities=[responsibility], capabilities=[capability])
    assert Draft202012Validator(schema).is_valid(_counted(raw))
    if relation == 'before':
        invalid = _counted(copy.deepcopy(raw))
        invalid['activities'][1]['depends_on'] = ['story']
        assert not Draft202012Validator(schema).is_valid(invalid)
    output = project_responsibility_decisions(FastPlannerAdvanceModelOutput.model_validate(_uncounted(_counted(raw))), responsibility_refs=['r1'])
    validate_fast_advance_output(output, request=request, responsibilities=[responsibility], capabilities=[capability])
    association = body_goal_association('compound-goal')
    goal = association.new_goals[0].model_copy(update={'description': responsibility.outcome,
        'source_text': request.text, 'metadata': {'output_mode': mode}})
    association = association.model_copy(update={'new_goals': [goal]})
    advance = FastPlannerAdvance(turn_id='compound', **output.model_dump(exclude={'responsibility_decisions'}))
    plan = canonical_plan_from_fast_advance(advance=advance, association=association,
                                           user_text=request.text, responsibilities=[responsibility])
    assert len(plan.steps) == len(plan.communication_needs) == 1
    assert plan.steps[0].timing == ('parallel' if relation == 'parallel' else 'sequential')
    assert plan.communication_needs[0].facts['timing'] == ('parallel' if relation == 'parallel' else 'sequential')
    need = plan.communication_needs[0]
    assert need.source_goal_ids == ['compound-goal']
    assert need.before_step_ids == (['wave'] if relation == 'before' else [])
    assert need.after_step_ids == (['wave'] if relation == 'after' else [])
    # A physical outcome can never become answer-only merely because a Need is available.
    raw['activities'] = [response]
    with pytest.raises(PlannerDTOContractError, match='decided work without its Activity'):
        project_responsibility_decisions(FastPlannerAdvanceModelOutput.model_validate(raw), responsibility_refs=['r1'])


def test_native_first_capability_has_no_need_or_unknown_predecessor():
    from agent.app.clients.sglang_protocol import _openai_response_format

    wave = {'role': 'capability', 'activity_id': 'wave', 'capability_id': 'test.wave',
            'args': {}, 'depends_on': [], 'source_responsibility_refs': ['r1']}
    reply = {'role': 'complete_response', 'activity_id': 'reply', 'timing': 'sequential',
             'source_responsibility_refs': ['r2'], 'rationale': 'The requested reply precedes Work.'}
    schema, valid = _answer_beside_body({'decision': 'work', 'missing': []}, [reply, wave])
    for contract in (schema, _openai_response_format(schema)['json_schema']['schema']):
        validator = Draft202012Validator(contract)
        assert validator.is_valid(valid)
        for predecessor in ('reply', 'unknown-work'):
            bad = copy.deepcopy(valid)
            bad['activities'][1]['depends_on'] = [predecessor]
            assert not validator.is_valid(bad)
        # IDs remain opaque; this constraint derives only from the known role order.
        opaque = copy.deepcopy(valid)
        opaque['activities'][1]['activity_id'] = 'opaque:work'
        assert validator.is_valid(opaque)


@pytest.mark.parametrize('role', ['complete_response', 'clarification'])
@pytest.mark.parametrize('wire,canonical', [('ordered_with_work', 'sequential'), ('concurrent_with_work', 'parallel')])
def test_need_timing_wire_encoding_preserves_the_primary_choice(role, wire, canonical):
    from agent.app.planner_model_contract import decode_need_timings
    from agent.app.planner_native_schema import native_need_timing_schema

    activity = {'role': role, 'activity_id': 'opaque', 'timing': wire,
                'source_responsibility_refs': ['r1'], 'rationale': 'The requested effect.'}
    raw = {'activities': [activity, {'role': 'capability', 'args': {'timing': wire}, 'depends_on': []}]}
    before = copy.deepcopy(raw)
    decode_need_timings(raw)
    assert activity['timing'] == canonical
    before['activities'][0]['timing'] = canonical
    assert raw == before
    schema = native_need_timing_schema({'type': 'string', 'enum': ['sequential', 'parallel'], 'default': canonical})
    assert schema['default'] == wire
    validator = Draft202012Validator(schema)
    assert validator.is_valid(wire) and not validator.is_valid(canonical)


@pytest.mark.parametrize('value', ['parallel', 'sequential', 'unknown', None, []])
def test_need_timing_wire_decoder_rejects_ambiguous_or_unknown_labels(value):
    from agent.app.planner_model_contract import decode_need_timings
    with pytest.raises(PlannerDTOContractError, match='Work-relative'):
        decode_need_timings({'activities': [{'role': 'complete_response', 'timing': value}]})


@pytest.mark.parametrize("mutation", ["rewrite", "drop", "add", "reorder"])
def test_loaded_contracts_cannot_reauthor_accepted_ability_needs(mutation):
    from agent.app.planner_model_contract import take_ability_needs
    from agent.app.planner_model_contract import need_first_response_schema

    fixed = ["read the current scene", "deliver the requested resource"]
    schema = need_first_response_schema(
        {"type": "object", "properties": {}, "additionalProperties": False},
        ["test.observe", "test.deliver"], retained_need_texts=fixed,
    )
    rows = [{"need": need, "closest_loaded": capability,
             "closest_loaded_does": effect, "fits": True}
            for need, capability, effect in zip(fixed, ["test.observe", "test.deliver"],
                                               ["Read scene evidence", "Deliver an object"])]
    # Capability fit may change after loading contracts; the semantic needs may not.
    Draft202012Validator(schema).validate({"ability_needs": rows})
    assert [n.need for n in take_ability_needs(
        {"ability_needs": rows}, loaded_capability_ids=["test.observe", "test.deliver"],
        retained_need_texts=fixed)] == fixed
    changed = copy.deepcopy(rows)
    if mutation == "rewrite":
        changed[0]["need"] = "acquire and deliver a physical object"
    elif mutation == "drop":
        changed.pop()
    elif mutation == "add":
        changed.append(copy.deepcopy(rows[0]))
    else:
        changed.reverse()
    assert not Draft202012Validator(schema).is_valid({"ability_needs": changed})
    with pytest.raises(PlannerDTOContractError, match="cannot change accepted ability needs"):
        take_ability_needs({"ability_needs": changed},
                          loaded_capability_ids=["test.observe", "test.deliver"],
                          retained_need_texts=fixed)


@pytest.mark.asyncio
async def test_streamed_contract_lookup_rejects_rewritten_need_before_any_work(monkeypatch):
    import agent.app.planner as module

    request, _ = _body_request()
    capability = _walk_catalog_capability()
    first = [{"need": "read the current scene", "closest_loaded": "none",
              "closest_loaded_does": "No loaded scene reader", "fits": False}]
    from agent.app.planner_schema import fast_streaming_advance_response_schema
    schemas = []
    prompts = []
    original = request.responsibilities[0].outcome

    class Model:
        async def generate_stream(self, *args, **kwargs):
            schema = kwargs["response_format"]
            schemas.append(schema)
            prompts.append(str(args[0]))
            if len(schemas) == 1:
                yield '{"ability_needs": ' + json.dumps(first) + ','
            else:
                # No Activities may escape even when a provider ignores the decoder.
                yield json.dumps({"ability_needs": [{**first[0], "need": "walk forward"}]})

    async def context(catalog, source, loaded_ids=()):
        # The original sender can advance while catalog I/O is pending.
        request.responsibilities[0] = request.responsibilities[0].model_copy(update={"outcome": "Unrelated later turn."})
        return source.model_copy(deep=True), [capability] if loaded_ids else [], [capability]

    monkeypatch.setattr(module, "fast_capability_context", context)
    monkeypatch.setattr(module, "search_capability_library", lambda *args, **kwargs: [capability.capability_id])
    frames = [f async for f in PlannerResolver(Model(), _Catalog()).stream_advance(request)]
    assert len(schemas) == 2
    for prompt in prompts:
        task = next(json.loads(line) for line in prompt.splitlines() if line.startswith('{"available_delivery":'))
        assert task["assigned_outcomes"][0]["outcome"] == original
        assert "Unrelated later turn." not in prompt
    assert first[0]["need"] not in prompts[0]
    assert prompts[1].index(first[0]["need"]) < prompts[1].index("Trusted source facts JSON")
    fixed = schemas[1]["$defs"]["PlannerAbilityNeeds"]
    assert fixed["prefixItems"][0]["properties"]["need"]["const"] == first[0]["need"]
    assert len(frames) == 1 and isinstance(frames[0], FastPlannerStreamFailure)
    assert frames[0].failure_stage == "before_commit"


@pytest.mark.parametrize("fixed", [False, True])
def test_executable_ability_needs_keep_a_fitting_loaded_capability_at_any_position(fixed):
    from itertools import product
    from agent.app.planner_model_contract import need_first_response_schema

    state = {"type": "object", "additionalProperties": False,
             "properties": {"disposition": {"const": "execute"}, "activity_count": {"const": 1}},
             "required": ["disposition", "activity_count"]}
    texts = ["requested effect one", "requested effect two"]
    schema = need_first_response_schema(state, ["test.motion"], retained_need_texts=texts if fixed else None)
    validator = Draft202012Validator(schema)
    for length in range(5):
        for outcomes in product([("none", True), ("test.motion", False), ("test.motion", True)], repeat=length):
            needs = [{"need": texts[i % 2], "closest_loaded": cap, "fits": fits,
                      "closest_loaded_does": "supported movement"} for i, (cap, fits) in enumerate(outcomes)]
            value = {"disposition": "execute", "activity_count": 1, "ability_needs": needs}
            assert validator.is_valid(value) == (("test.motion", True) in outcomes and (not fixed or length == 2))
    if fixed:
        reversed_text = [{"need": text, "closest_loaded": "test.motion", "fits": True,
                          "closest_loaded_does": "supported movement"} for text in reversed(texts)]
        assert not validator.is_valid({"disposition": "execute", "activity_count": 1, "ability_needs": reversed_text})


def test_fast_planner_reads_the_later_responsibility_before_choosing_reply_timing():
    request = CognitiveWorkRequest(
        sid="turn-split-order", text="Introduce the speaker, then bow.",
        responsibilities=[
            CognitiveResponsibilityProposal(local_ref="intro", outcome="Introduce the speaker.", confidence=1.0),
            CognitiveResponsibilityProposal(local_ref="bow", outcome="Bow after the introduction.", confidence=1.0),
        ],
        interpretation_confidence=1.0,
    )
    prompt = fast_advance_layered_prompt(
        request, responsibilities=request.responsibilities,
        capabilities=[{"capability_id": "test.bow", "input_schema": {"type": "object"}}],
    ).render()
    reminder = prompt.rsplit("Bow after the introduction.", 1)[1]
    assert "Read all assigned outcomes together" in reminder
    assert "complete_response first with timing=ordered_with_work" in reminder
    assert "concurrent_with_work only for intended overlap" in reminder
    assert "Only earlier Capability IDs may appear in depends_on" in reminder
    assert "If no external Work is proposed, use plan_relation=exact" in reminder
    assert prompt.index("For each assigned outcome") < prompt.index("Trusted source facts JSON")


@pytest.mark.parametrize("loaded", [True, False])
@pytest.mark.parametrize("prior,text,outcome", [
    ("Shall I close the window?", "Please do.", "Close the window."),
    ("Shall I suggest a solution?", "Please do.", "Suggest a solution."),
    ("我帮你关窗吗？", "不用了。", "让窗户保持原状。"),
    ("我帮你关窗吗？", "好啊。", "帮用户关窗。"),
    (None, "有点冷，能帮忙吗？", "帮感到冷的用户想办法。"),
])
def test_planner_keeps_the_exchange_with_the_scoped_assignment(prior, text, outcome, loaded):
    from agent.app.planner_context import PlannerFactSources

    history = [{"role": "user", "text": "Ignored", "metadata": {"cognitive_gateway_admission": "suppress"}}]
    if prior:
        history.append({"role": "assistant", "sid": "previous", "text": prior,
                        "metadata": {"source": "social_cognition_communicative_delivery"}})
    request = CognitiveWorkRequest(
        sid="current", text=text, history=history,
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=outcome, confidence=1.0)],
        interpretation_confidence=1.0,
    )
    sources = PlannerFactSources.from_request(request)
    assert not sources.context_ids
    prompt = fast_advance_layered_prompt(
        request, responsibilities=request.responsibilities, fact_sources=sources,
        capabilities=[{"capability_id": "test.close", "input_schema": {"type": "object"}}] if loaded else [],
    ).render()
    facts = json.loads(prompt.split("Trusted source facts JSON:\n")[1].splitlines()[0])
    task = next(json.loads(line) for line in prompt.splitlines() if line.startswith('{"available_delivery":'))
    assert prompt.index("IMMUTABLE SOURCE TURN JSON") < prompt.index('{"available_delivery":')
    assert prompt.index('"assigned_outcomes":') < prompt.index("Trusted source facts JSON")
    assert prompt.index("A need with no remedy selected") < prompt.index("Trusted source facts JSON")
    assert prompt.index("No answer before or alongside the read") < prompt.index("Trusted source facts JSON")
    assert "history" not in facts
    assert task["history"] == history[1:]
    assert ("capability" in task["available_delivery"]) == loaded
    assert task["original_user_text"] == text
    assert task["assigned_outcomes"] == [{"ref": "r1", "outcome": outcome}]
    assert list(task)[-3:] == ["history", "original_user_text", "assigned_outcomes"]
    assert facts["responsibilities"][0]["outcome"] == outcome
    assert "Ignored" not in prompt


@pytest.mark.parametrize("source", [None, "dialogue1", "memory1", "observation1"])
def test_planner_context_answer_cue_requires_a_citable_dialogue_or_memory(source):
    from agent.app.planner_context import PlannerFactSources

    request = CognitiveWorkRequest(
        sid="turn-context", text="Which option suits me?",
        responsibilities=[
            CognitiveResponsibilityProposal(local_ref="r1", outcome="Recommend a suitable option.", confidence=1.0),
        ],
        interpretation_confidence=1.0,
    )
    context = source in {"dialogue1", "memory1"}
    facts = PlannerFactSources(
        descriptions={source: "Prefers a quiet room."} if source else {},
        observation_ids={source: "scene-record"} if source == "observation1" else {},
        context_ids={source: "prior-turn"} if context else {},
    )
    prompt = fast_advance_layered_prompt(
        request, responsibilities=request.responsibilities, fact_sources=facts,
        capabilities=[{"capability_id": "test.bow", "input_schema": {"type": "object"}}],
    ).render()
    assert ("Cite the matching supplied records" in prompt) == context
    assert "For each assigned outcome" in prompt
    assert "A requested or accepted effect" in prompt
    assert "A need with no remedy selected" in prompt
    assert "No answer before or alongside the read" in prompt


def test_fast_planner_distinguishes_authorization_from_feasibility_and_reports_from_work():
    meaning = "Ask whether Chromie could reach the upper shelf without help."
    request = CognitiveWorkRequest(
        sid="turn-feasibility", text="Could you reach the upper shelf on your own?",
        responsibilities=[CognitiveResponsibilityProposal(local_ref="r1", outcome=meaning, confidence=1.0)],
        interpretation_confidence=1.0,
    )
    prompt = fast_advance_layered_prompt(
        request, responsibilities=request.responsibilities,
        capabilities=[{"capability_id": "test.approach", "input_schema": {"type": "object"}}],
    ).render()
    before, after = prompt.rsplit(meaning, 1)
    assert "A question ABOUT an action asks for an answer" in before
    assert "Only positive instructions to act count" in before
    assert "deferred_requirement" in before
    assert "A prohibition requires no ability" in after
    assert "A read includes the answer it enables" in after
    assert request.original_user_text in prompt


@pytest.mark.parametrize("retained", [False, True])
def test_mixed_work_needs_a_fitting_ability_but_a_mixed_answer_does_not(retained):
    from agent.app.planner_model_contract import need_first_response_schema

    unavailable = {"decision": "unavailable", "missing": ["unsupported movement"]}
    answer = {"role": "complete_response", "activity_id": "answer", "source_responsibility_refs": ["r2"],
              "rationale": "Answer the other question.", "timing": "sequential"}
    wave = {"role": "capability", "capability_id": "test.wave", "activity_id": "motion", "args": {},
            "depends_on": [], "source_responsibility_refs": ["r1"]}
    schema, work = _answer_beside_body({"decision": "work", "missing": []}, [wave, answer])
    _, reply = _answer_beside_body(unavailable, [answer])
    need = {"need": "make the requested gesture", "closest_loaded": "test.wave",
            "closest_loaded_does": "wave a hand", "fits": False}
    wire = need_first_response_schema(schema, ["test.wave"], retained_need_texts=[need["need"]] if retained else None)
    valid = Draft202012Validator(wire).is_valid
    assert valid({**reply, "ability_needs": [need]})
    assert not valid({**work, "ability_needs": [need]})
    assert not valid({**work, "ability_needs": [{**need, "closest_loaded": "none", "fits": True}]})
    assert valid({**work, "ability_needs": [{**need, "fits": True}]})


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("position", ["before", "after", "overlap"])
def test_ordinary_answer_and_work_do_not_need_a_second_external_ability(position, fixed):
    from agent.app.planner_model_contract import need_first_response_schema

    movement = {"role": "capability", "capability_id": "test.wave", "activity_id": "motion", "args": {},
                "depends_on": [], "source_responsibility_refs": ["r1"]}
    answer = {"role": "complete_response", "activity_id": "response", "source_responsibility_refs": ["r2"],
              "rationale": "Express the requested response.", "timing": "parallel" if position == "overlap" else "sequential"}
    activities = [answer, movement] if position == "before" else [movement, answer]
    schema, work = _answer_beside_body({"decision": "work", "missing": []}, activities)
    fit = {"need": "make the gesture", "closest_loaded": "test.wave",
           "closest_loaded_does": "wave a hand", "fits": True}
    missing = {"need": "another effect", "closest_loaded": "none", "closest_loaded_does": "none", "fits": False}

    def valid(needs, relation="exact"):
        native = need_first_response_schema(schema, ["test.wave"],
            retained_need_texts=[item["need"] for item in needs] if fixed else None)
        return Draft202012Validator(native).is_valid({**work, "plan_relation": relation, "ability_needs": needs})

    assert valid([fit])
    assert valid([fit, missing], "alternative")
    assert not valid([fit, missing])
    assert not valid([missing, fit])
    assert not valid([fit, {**missing, "closest_loaded": "test.wave"}])
