"""Issue #51: scripted primary replies through real Planner and Runtime boundaries.

The frozen bilingual episode supplies authoritative input, not a live forecast.
Providers and speech are in-process fakes; this is Level A evidence only.
"""

from __future__ import annotations

import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from agent.app.planner import PlannerResolver
from agent.app.planner_context import completed_acquisition_goal_ids, completed_work_step_evidence
from agent.app.planner_model_contract import PlannerModelOutput
from benchmarks.datasets.fast_planner_daily_life.qualification import (
    ReplayModel,
    StaticCatalog,
    declared_ability_needs,
    load_request_fixture_cases as load_cases,
    materialize_catalog,
)
from orchestrator.orchestrator import VoiceAssistant
from orchestrator.runtime.capability_runtime import (
    CapabilityDefinition,
    RuntimeAuthorization,
)
from orchestrator.runtime.builtin_capability_providers import (
    LocalSpeechCapabilityProvider,
    MockCapabilityProvider,
    local_speech_definition,
)
from orchestrator.runtime.cognitive_runtime import (
    CognitiveRuntimePolicy,
    GoalDrivenRuntimeCoordinator,
)
from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.outcome_reconciliation import ExecutionOutcomeReconciler
from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
from shared.chromie_contracts.interaction import CapabilityResult
from shared.chromie_contracts.tool_result import canonical_value_sha256
from tests.capability_runtime_test_support import submit_and_wait_terminal
from tests.cognitive_runtime_test_support import FakeRuntime

from tests.cognitive_work_test_support import PlannerActivationFixture, word_free_model_fixture, social_fixture_resolution, social_fixture_response
from tests.voice_assistant_test_support import bare_voice_assistant

READ_SCHEMA = {
    "type": "object",
    "properties": {"rain_forecast": {"type": "boolean"}},
    "required": ["rain_forecast"],
    "additionalProperties": False,
}
WRITE_SCHEMA = {
    "type": "object",
    "properties": {"created": {"type": "boolean"}},
    "required": ["created"],
    "additionalProperties": False,
}


def scenario(language):
    case = next(case for case in load_cases() if case["id"].endswith(f"02_boundary_{language}"))
    request = CognitiveWorkRequest.model_validate(case["input"]["request"])
    return request, materialize_catalog(case["input"])


def assessment(gid, *, partial=False):
    return {
        "score": 0.5 if partial else 1.0,
        "status": "partial" if partial else "exact",
        "satisfied_goal_ids": [] if partial else [gid],
        "unmet_goal_ids": [gid] if partial else [],
        "unmet_requirements": ["Decide the conditional reminder from fresh Evidence."]
        if partial
        else [],
        "rationale": "The read alone cannot resolve the conditional effect."
        if partial
        else "The proposed decision resolves the remaining obligation if delivered successfully.",
    }


def read_reply(request):
    gid = request.context["goal_association_resolution"]["new_goals"][0]["goal_id"]
    sat = assessment(gid, partial=True)
    return PlannerModelOutput.model_validate(
        {
            "disposition": "execute",
            "coverage": "complete",
            "confidence": 0.99,
            "goal_summary": "Acquire the predicate before deciding the conditional effect.",
            "plan_relation": "exact",
            "user_confirmation_required": False,
            "steps": [
                {
                    "step_id": "read-forecast",
                    "capability_id": "chromie.weather.lookup",
                    "args": {"location": "Hangzhou", "date": "2026-09-04", "period": "morning"},
                    "depends_on": [],
                    "source_goal_ids": [gid],
                    "step_purpose": "acquire_information",
                    "expected_outcome": "Forecast establishes whether rain is predicted for the requested place and period.",
                }
            ],
            "goal_outcomes": {
                gid: {
                    "disposition": "execute",
                    "coverage": "complete",
                            "step_ids": ["read-forecast"],
                    "satisfaction": sat,
                }
            },
        }
    ).model_dump(mode="json")


def next_reply(request, rain):
    raw = read_reply(request)
    gid = next(iter(raw["goal_outcomes"]))
    sat = assessment(gid)
    text = (
        ("预报有雨，要创建带伞提醒吗？" if rain else "预报没有雨，所以无需创建带伞提醒。")
        if request.language.startswith("zh")
        else (
            "Rain is forecast. Shall I create the umbrella reminder?"
            if rain
            else "No rain is forecast, so no umbrella reminder is needed."
        )
    )
    raw.update(
        disposition="execute" if rain else "respond",
        response_text=text,
        user_confirmation_required=rain,
    )
    raw["steps"] = (
        [
            {
                "step_id": "create-reminder",
                "reason_summary": "Create the exact requested conditional reminder.",
                "depends_on": [],
                "capability_id": "chromie.reminder.create",
                "args": {
                    "due_at": "2026-09-04T07:30:00+08:00",
                    "reminder_text": "bring an umbrella",
                },
                "source_goal_ids": [gid],
                "step_purpose": "achieve_effect",
                "expected_outcome": "The requested reminder is created.",
            }
        ]
        if rain
        else []
    )
    raw["goal_outcomes"][gid].update(
        disposition=raw["disposition"],
        response_text="" if rain else text,
        satisfaction=sat,
        step_ids=["create-reminder"] if rain else [],
    )
    return raw


class CheckedReply(ReplayModel):
    async def generate(self, prompt, **kwargs):
        value = declared_ability_needs(await super().generate(prompt, **kwargs), kwargs["response_format"])
        Draft202012Validator(kwargs["response_format"]).validate(value)
        return value


def loaded(catalog):
    """The one Planner sees these episode Capabilities loaded (Deep's former full catalog)."""
    return [{**item, "prompt_tier": "common"} for item in catalog]


async def resolve(request, catalog, raw, tier="fast", *, compact=True):
    wire = word_free_model_fixture(raw)
    scope = request.planner_reentry_scope
    if tier == "fast" and compact and scope and scope.trigger in {"post_execution", "capability_result_reentry"}:
        # Author the current compact wire fixture before inference. The model cites
        # Evidence; the Host derives completed Work dependencies from verified results.
        wire = {
            "goal_decisions": [{"goal_id": gid, "next_action": item["disposition"],
                "satisfaction_status": item["satisfaction"]["status"],
                "satisfaction_score": item["satisfaction"]["score"],
                "evidence_refs": list(scope.evidence_refs),
                "unresolved_needs": item.get("unresolved", []),
                "unmet_requirements": item["satisfaction"].get("unmet_requirements", []),
                "rationale": item["satisfaction"].get("rationale", "")}
                for gid, item in wire["goal_outcomes"].items()],
            "new_work": wire["steps"], "confidence": wire["confidence"],
            "plan_relation": wire.get("plan_relation", "exact"),
            "user_confirmation_required": wire.get("user_confirmation_required", False),
        }
    model = CheckedReply(json.dumps(wire))
    result = await PlannerResolver(model, StaticCatalog(loaded(catalog))).resolve(request)
    assert model.calls == 1
    return result


class EpisodeProvider(MockCapabilityProvider):
    def __init__(self, rain):
        super().__init__("episode")
        self.rain = rain

    async def execute(self, request, definition, context):
        self.calls.append(request)
        return CapabilityResult(
            request_id=request.request_id,
            capability_id=request.capability_id,
            provider_id=self.provider_id,
            status="completed",
            output={"rain_forecast": self.rain}
            if request.capability_id == "chromie.weather.lookup"
            else {"created": True},
        )


def episode_runtime(catalog, rain):
    definitions = [
        CapabilityDefinition(
            capability_id=item["capability_id"],
            provider_id="episode",
            input_schema=item["input_schema"],
            output_schema=READ_SCHEMA
            if item["capability_id"] == "chromie.weather.lookup"
            else WRITE_SCHEMA,
            requires_confirmation=item.get("requires_confirmation", False),
            metadata={
                "safety_class": item.get("safety_class", ""),
                "effects": item.get("effects", []),
            },
        )
        for item in catalog
        if item["capability_id"] in {"chromie.weather.lookup", "chromie.reminder.create"}
    ]
    definitions.append(local_speech_definition())
    runtime = FakeRuntime(definitions)
    provider = EpisodeProvider(rain)
    runtime.runtime.register_provider(provider)
    # Scripted playback receipt; never audio or physical speaker evidence.
    runtime.runtime.register_provider(
        LocalSpeechCapabilityProvider(
            lambda _args: {"played": True, "playback_started": True, "voice_released": True}
        )
    )
    return runtime, provider


def record_bundle(manager, response, plan, results, sid):
    bundle = ExecutionOutcomeReconciler().build(
        turn_id=response.metadata["turn_id"],
        interaction_id=response.interaction_id,
        plan=plan,
        requests=response.capabilities,
        results=results,
        output_schemas={
            req.request_id: READ_SCHEMA
            if req.capability_id == "chromie.weather.lookup"
            else WRITE_SCHEMA
            for req in response.capabilities
        },
    )
    if manager is not None:
        manager.record_execution_outcome_bundle(bundle, sid=sid)
        manager.reconcile_execution_outcome_responsibilities(bundle, sid=sid)
    return bundle


def status(manager, gid):
    return manager._goal_responsibility_status(manager._task_context_by_goal_id(gid))


async def begin_episode(language, rain, *, defer_commit=False):
    request, catalog = scenario(language)
    plan = await resolve(request, catalog, read_reply(request))
    assert plan.disposition == "execute", plan.metadata
    runtime, provider = episode_runtime(catalog, rain)
    adapter = CanonicalPlanRuntimeAdapter(runtime)
    response = await adapter.build_execution_only_response(
        plan=plan, session_id=request.sid, language=request.language
    )
    response.metadata.update(
        turn_id=request.sid,
        goal_association=request.context["goal_association_resolution"],
        user_meaning_interpretation={
            "responsibilities": [r.model_dump(mode="json") for r in request.responsibilities]
        },
        user_turn_envelope={
            "turn_id": request.sid,
            "original_input": {"text": request.text},
            "normalized_input": {"text": request.text, "language": request.language},
        },
    )
    manager = ConversationStateManager(base_conversation_id=f"issue51-{language}-{rain}")
    manager.apply_goal_association_resolution(
        request.context["goal_association_resolution"],
        sid=request.sid,
        user_text=request.text,
        atomic=True,
    )
    manager.record_interaction_response(request.sid, response)
    execution = await submit_and_wait_terminal(runtime.runtime, response)
    bundle = record_bundle(None if defer_commit else manager, response, plan, execution.results, request.sid)
    gid = plan.goal_ids[0]
    assert bundle.aggregate_status == "completed"
    assert bundle.goal_outcomes[0].requires_planner_continuation
    assert status(manager, gid) == "open"
    return request, catalog, plan, runtime, provider, adapter, response, manager, bundle


async def reenter(request, catalog, plan, adapter, response, bundle, raw, *, incremental=False):
    class Client(PlannerActivationFixture):
        seen = None

        async def resolve_social_cognition(self, session, *, request, **kwargs):
            resolution = social_fixture_resolution(request, raw.get("response_text") or "Fixture response.")
            return resolution.model_copy(update={"activities": [
                act.model_copy(update={"evidence_refs": list(request.evidence_refs)})
                for act in resolution.activities
            ]})

        async def resolve_plan(self, _session, *, request, timeout_ms):
            self.seen = request
            return await resolve(request, catalog, raw, "fast")

    client = Client()
    assistant = bare_voice_assistant()
    assistant.agent_client = client
    assistant.cognitive_runtime_policy = SimpleNamespace(
        planner_timeout_ms=3000, deliberative_timeout_ms=6000
    )
    assistant.cognitive_runtime = GoalDrivenRuntimeCoordinator(
        agent_client=client, adapter=adapter, policy=CognitiveRuntimePolicy(mode="apply")
    )
    assistant.session_log = lambda *_args, **_kwargs: None
    assistant.build_context = lambda _sid: copy.deepcopy(request.context)
    assistant._cognitive_core_authority_context = lambda context, **_kwargs: context

    async def get_session():
        return object()

    assistant.get_http_session = get_session
    if incremental:
        from orchestrator.runtime.planner_reentry_host import plan_incremental_terminal_result_response
        from shared.chromie_contracts.situation import CognitiveOpportunity
        evidence = bundle.evidence[0]
        opportunity = CognitiveOpportunity.create(
            trigger="execution_outcome", goal_ids=evidence.source_goal_ids,
            evidence_refs=[evidence.evidence_id], reason_codes=["execution_completed"],
            recommended_cognition="fast",
        )
        result = await plan_incremental_terminal_result_response(
            assistant, source_response=response, evidence=evidence,
            opportunity=opportunity, session_id=request.sid,
        )
    else:
        result = await assistant._plan_evidence_bound_capability_result_response(
            source_response=response, bundle=bundle, plan=plan, session_id=request.sid
        )
    return result, client.seen


@pytest.mark.parametrize("language", ["en", "zh"])
def test_completed_source_work_can_precede_a_new_answer_without_reexecution(language):
    async def run():
        request, catalog, plan, runtime, provider, adapter, response, _, bundle = await begin_episode(language, False)
        raw = next_reply(request, False)
        gid, step_id = plan.goal_ids[0], plan.steps[0].step_id
        raw["goal_outcomes"][gid]["follows_step_ids"] = [step_id]
        original = copy.deepcopy(raw)
        followup, seen = await reenter(request, catalog, plan, adapter, response, bundle, raw)
        assert followup is not None and followup.speech and not followup.capabilities
        for tier in ("fast",):
            resolved = await resolve(seen, catalog, raw, tier)
            assert resolved.disposition == "respond", resolved.metadata
            need = resolved.communication_needs[0]
            assert need.after_step_ids == []
            assert need.facts["follows_step_ids"] == [step_id]
            assert need.facts["completed_work_dependencies"][0]["evidence_id"] == bundle.evidence[0].evidence_id
        followup.metadata["turn_id"] = seen.sid
        await submit_and_wait_terminal(runtime.runtime, followup)
        assert [call.capability_id for call in provider.calls] == ["chromie.weather.lookup"]
        assert raw == original
    asyncio.run(run())


@pytest.mark.parametrize("fault", ["missing_bundle", "missing_terminal", "foreign_plan", "foreign_fingerprint", "missing_ref", "wrong_tool", "wrong_data", "wrong_hash", "wrong_goal", "unknown_step", "before"])
def test_unproved_prior_work_does_not_release_communication_order(fault):
    async def run():
        request, catalog, plan, _, _, adapter, response, _, bundle = await begin_episode("en", False)
        _, seen = await reenter(request, catalog, plan, adapter, response, bundle, next_reply(request, False))
        raw = next_reply(request, False)
        step_id, gid = plan.steps[0].step_id, plan.goal_ids[0]
        raw["goal_outcomes"][gid]["follows_step_ids"] = [step_id]
        context = seen.context
        if fault == "missing_bundle": context.pop("execution_outcome_bundle")
        elif fault == "missing_terminal": context.pop("trusted_terminal_evidence")
        elif fault == "foreign_plan": context["canonical_plan_resolution"]["plan_id"] = "foreign"
        elif fault == "foreign_fingerprint": seen.planner_reentry_scope = seen.planner_reentry_scope.model_copy(update={"source_plan_fingerprint": "0" * 64})
        elif fault == "missing_ref": seen.planner_reentry_scope = seen.planner_reentry_scope.model_copy(update={"evidence_refs": ()})
        elif fault == "wrong_tool": context["trusted_terminal_evidence"][0]["tool_id"] = "other.tool"
        elif fault == "wrong_data": context["trusted_terminal_evidence"][0]["data"] = {"rain_forecast": True}
        elif fault == "wrong_hash": context["trusted_terminal_evidence"][0]["output_sha256"] = "0" * 64
        elif fault == "wrong_goal": context["canonical_plan_resolution"]["steps"][0]["source_goal_ids"] = ["foreign"]
        elif fault == "unknown_step": raw["goal_outcomes"][gid]["follows_step_ids"] = ["unknown"]
        else:
            raw["goal_outcomes"][gid]["follows_step_ids"] = []
            raw["goal_outcomes"][gid]["precedes_step_ids"] = [step_id]
        if fault not in {"unknown_step", "before"}:
            assert completed_work_step_evidence(context, reentry_scope=seen.planner_reentry_scope) == {}
        for tier in ("fast",):
            if fault in {"missing_terminal", "wrong_data", "wrong_hash"}:
                with pytest.raises(ValueError, match="result-Evidence re-entry context does not match typed scope"):
                    await resolve(seen, catalog, raw, tier)
                continue
            # Fast forbids model-authored step dependencies at Schema; Deep still
            # authors them and must reject these invalid references at validation.
            resolved = await resolve(seen, catalog, raw, tier, compact=fault not in {"unknown_step", "before"})
            assert resolved.disposition != "respond", resolved.metadata
            assert not resolved.steps and not resolved.communication_needs
    asyncio.run(run())


@pytest.mark.parametrize("language", ["en", "zh"])
@pytest.mark.parametrize("tier", ["fast"])
def test_partial_acquisition_is_complete_current_work(language, tier):
    async def run():
        request, catalog = scenario(language)
        raw = read_reply(request)
        if tier == "fast":
            # Exercise Fast admission with a declared common read; the original
            # Deep episode intentionally keeps this read rare.
            catalog = [
                {**item, "prompt_tier": "common"}
                if item["capability_id"] == "chromie.weather.lookup"
                else item
                for item in catalog
            ]
        plan = await resolve(request, catalog, raw, tier)
        assert plan.disposition == "execute", plan.metadata
        # Host folds the Plan-level satisfaction from the per-Goal judgment.
        assert plan.goal_satisfaction.score == 0.5
        assert (
            plan.goal_satisfaction.unmet_requirements
            == raw["goal_outcomes"][plan.goal_ids[0]]["satisfaction"]["unmet_requirements"]
        )
        assert (
            plan.goal_outcomes[0].satisfaction.unmet_requirements
            == raw["goal_outcomes"][plan.goal_ids[0]]["satisfaction"]["unmet_requirements"]
        )

    asyncio.run(run())


@pytest.mark.parametrize("language", ["en", "zh"])
@pytest.mark.parametrize("rain", [True, False])
def test_conditional_episode_read_evidence_decision_and_terminal_delivery(language, rain):
    async def run():
        (
            request,
            catalog,
            plan,
            runtime,
            provider,
            adapter,
            response,
            manager,
            bundle,
        ) = await begin_episode(language, rain)
        next_response, seen = await reenter(
            request, catalog, plan, adapter, response, bundle, next_reply(request, rain)
        )
        assert next_response is not None
        # The ordinary dispatch caller supplies the admitted turn identity.
        next_response.metadata["turn_id"] = seen.sid
        assert seen.planner_reentry_scope.source_plan_id == plan.plan_id
        assert seen.context["trusted_terminal_evidence"][0]["data"] == {"rain_forecast": rain}
        assert (
            seen.context["canonical_plan_resolution"]["goal_satisfaction"]["unmet_goal_ids"]
            == plan.goal_ids
        )
        assert completed_acquisition_goal_ids(
            seen.context, reentry_scope=seen.planner_reentry_scope
        ) == set(plan.goal_ids)
        assert status(manager, plan.goal_ids[0]) == "open"
        # Both depths can express the new primary decision from this exact packet.
        replanned = await resolve(seen, catalog, next_reply(request, rain), "fast")
        assert replanned.disposition == ("execute" if rain else "respond"), replanned.metadata
        if rain:
            assert next_response.requires_confirmation
            # Confirmation is independently enforced even if speech is omitted.
            write_only = next_response.model_copy(update={"speech": []})
            with pytest.raises(ValueError, match="requires confirmation"):
                await submit_and_wait_terminal(runtime.runtime, write_only)
            assert not any(
                call.capability_id == "chromie.reminder.create" for call in provider.calls
            )
            manager.record_interaction_response(
                request.sid,
                next_response,
                confirmed_request_ids={r.request_id for r in next_response.capabilities},
            )
            executed = await submit_and_wait_terminal(
                runtime.runtime,
                write_only,
                authorization=RuntimeAuthorization(
                    confirmed_request_ids={r.request_id for r in next_response.capabilities}
                ),
            )
            next_plan = replanned.model_validate(next_response.metadata["canonical_plan"])
            record_bundle(manager, next_response, next_plan, executed.results, request.sid)
            assert [call.capability_id for call in provider.calls] == [
                "chromie.weather.lookup",
                "chromie.reminder.create",
            ]
        else:
            assert not next_response.capabilities
            manager.record_interaction_response(request.sid, next_response)
            assert status(manager, plan.goal_ids[0]) == "open"
            assert next_response.speech
            delivered = await submit_and_wait_terminal(runtime.runtime, next_response)
            assert delivered.results and all(
                item.status == "completed" for item in delivered.results
            )
            for item in delivered.results:
                manager.update_pending_task_status_for_request_id(
                    request_id=item.request_id, status=item.status
                )
            assert [call.capability_id for call in provider.calls] == ["chromie.weather.lookup"]
        assert status(manager, plan.goal_ids[0]) == "satisfied"

    asyncio.run(run())


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_expected",
        "missing_arg",
        "weak_effect",
        "relabelled_write",
        "exact_relabelled_write",
        "premature_write",
        "model_written_aggregate",
    ],
)
def test_acquisition_exception_cannot_admit_incomplete_or_effectful_work(mutation):
    async def run():
        request, catalog = scenario("en")
        raw = read_reply(request)
        gid = next(iter(raw["goal_outcomes"]))
        if mutation == "missing_expected":
            raw["steps"][0]["expected_outcome"] = ""
        elif mutation == "missing_arg":
            del raw["steps"][0]["args"]["date"]
        elif mutation == "weak_effect":
            raw["steps"][0]["step_purpose"] = "achieve_effect"
        elif mutation in {"relabelled_write", "exact_relabelled_write"}:
            raw["steps"] = next_reply(request, True)["steps"]
            raw["steps"][0]["step_purpose"] = "acquire_information"
            raw["goal_outcomes"][gid]["step_ids"] = ["create-reminder"]
            if mutation == "exact_relabelled_write":
                raw["goal_outcomes"][gid]["satisfaction"] = assessment(gid)
        elif mutation == "premature_write":
            raw["steps"] += next_reply(request, True)["steps"]
            raw["goal_outcomes"][gid]["step_ids"].append("create-reminder")
        else:
            # The aggregate is Host-folded; a model-written one is an extra field.
            raw["goal_satisfaction"] = assessment(gid)
        for tier in ["fast"]:
            model = ReplayModel(json.dumps(raw))
            result = await PlannerResolver(model, StaticCatalog(loaded(catalog))).resolve(request.model_copy(deep=True))
            assert result.disposition not in {"execute", "respond"}, (mutation, tier, result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "mutation",
    ["missing", "failed", "invalid_observation", "mismatched_data", "stale_plan", "removed_stage"],
)
def test_unqualified_acquisition_evidence_cannot_establish_either_branch(mutation):
    async def run():
        (
            request,
            catalog,
            plan,
            runtime,
            provider,
            adapter,
            response,
            manager,
            bundle,
        ) = await begin_episode("en", True)
        _, seen = await reenter(
            request, catalog, plan, adapter, response, bundle, next_reply(request, True)
        )
        context = seen.context
        if mutation == "missing":
            context["execution_outcome_bundle"] = None
        elif mutation == "failed":
            context["execution_outcome_bundle"]["evidence"][0]["status"] = "failed"
        elif mutation == "invalid_observation":
            context["execution_outcome_bundle"]["evidence"][0]["observation"][
                "schema_validated"
            ] = False
        elif mutation == "mismatched_data":
            context["trusted_terminal_evidence"][0]["data"] = {"rain_forecast": False}
            context["trusted_terminal_evidence"][0]["output_sha256"] = canonical_value_sha256(
                {"rain_forecast": False}
            )
        elif mutation == "stale_plan":
            context["execution_outcome_bundle"]["canonical_plan_id"] = "obsolete-plan"
        else:
            context["execution_outcome_bundle"]["goal_outcomes"][0]["acquisition_step_ids"] = []
        assert not completed_acquisition_goal_ids(context, reentry_scope=seen.planner_reentry_scope)
        for rain in [True, False]:
            for tier, cls in [("fast", PlannerResolver)]:
                result = await cls(
                    ReplayModel(json.dumps(next_reply(request, rain))), StaticCatalog(loaded(catalog))
                ).resolve(seen.model_copy(deep=True))
                assert result.disposition not in {"execute", "respond"}, (
                    mutation,
                    tier,
                    rain,
                    result,
                )
        assert status(manager, plan.goal_ids[0]) == "open"

    asyncio.run(run())


def test_reconciliation_rejects_rewritten_stage_under_same_outcome_identity():
    async def run():
        request, _, plan, _, _, _, _, manager, bundle = await begin_episode("en", True)
        changed = bundle.model_copy(deep=True)
        changed.goal_outcomes[0].acquisition_step_ids = []
        changed.goal_outcomes[0].planned_satisfaction = None
        with pytest.raises(ValueError, match="exact recorded outcome"):
            manager.reconcile_execution_outcome_responsibilities(changed, sid=request.sid)
        assert status(manager, plan.goal_ids[0]) == "open"
        with pytest.raises(ValidationError, match="acquisition step IDs"):
            bundle.goal_outcomes[0].model_validate(
                {**bundle.goal_outcomes[0].model_dump(), "acquisition_step_ids": ["foreign-step"]}
            )

    asyncio.run(run())


@pytest.mark.parametrize("weak_sibling", [False, True])
def test_acquisition_does_not_waive_sibling_adequacy_or_complete_it(weak_sibling):
    from agent.app.planner_fast_validation import qualify_fast_canonical_plan
    from shared.chromie_contracts.plan import CanonicalPlan

    async def run():
        request, catalog = scenario("en")
        plan = await resolve(request, catalog, read_reply(request))
        gid = plan.goal_ids[0]
        sibling = "goal-independent-reminder"
        raw = plan.model_dump(mode="json")
        raw["goal_ids"].append(sibling)
        # A model step joins this canonical plan in canonical shape (Host-derived timing).
        write = {key: value for key, value in next_reply(request, True)["steps"][0].items() if key != "depends_on"}
        write.update(source_goal_ids=[sibling], timing="sequential")
        raw["steps"].append(write)
        raw["goal_outcomes"].append(
            {
                "goal_id": sibling,
                "disposition": "execute",
                "coverage": "complete",
                "step_ids": ["create-reminder"],
                "satisfaction": assessment(sibling, partial=weak_sibling),
            }
        )
        raw["metadata"]["user_confirmation_required"] = True
        raw["communication_needs"] = [{"need_id": "confirm-independent", "owner": "planner",
            "kind": "confirmation", "reference_id": plan.plan_id,
            "source_goal_ids": [gid, sibling], "delivery_phase": "pre_action",
            "facts": {"proposal": "Create the independently requested reminder."}}]
        if weak_sibling:
            raw["goal_satisfaction"]["unmet_goal_ids"].append(sibling)
        else:
            raw["goal_satisfaction"]["satisfied_goal_ids"].append(sibling)
        mixed = CanonicalPlan.model_validate(raw)
        fast = qualify_fast_canonical_plan(
            mixed,
            capability_payload=catalog,
            expected_goal_ids_for_turn=mixed.goal_ids,
            authoritative_goals=[],
            evidence_reentry_goal_ids=set(),
        )
        assert fast.accepted is not weak_sibling
        if weak_sibling:
            assert sibling in fast.unresolved
            return
        runtime, provider = episode_runtime(catalog, True)
        response = await social_fixture_response(CanonicalPlanRuntimeAdapter(runtime),
            plan=mixed, session_id=request.sid, language=request.language
        )
        response.metadata["turn_id"] = request.sid
        manager = ConversationStateManager(base_conversation_id="issue51-siblings")
        ga = copy.deepcopy(request.context["goal_association_resolution"])
        other = copy.deepcopy(ga["new_goals"][0])
        other.update(
            goal_id=sibling,
            description="Create the independently requested reminder.",
            source_responsibility_refs=["r2"],
        )
        ga["new_goals"].append(other)
        manager.apply_goal_association_resolution(
            ga, sid=request.sid, user_text=request.text, atomic=True
        )
        confirmed = {r.request_id for r in response.capabilities}
        manager.record_interaction_response(request.sid, response, confirmed_request_ids=confirmed)
        result = await submit_and_wait_terminal(
            runtime.runtime,
            response.model_copy(update={"speech": []}),
            authorization=RuntimeAuthorization(confirmed_request_ids=confirmed),
        )
        record_bundle(manager, response, mixed, result.results, request.sid)
        assert len(provider.calls) == 2
        assert status(manager, gid) == "open"
        assert status(manager, sibling) == "satisfied"

    asyncio.run(run())


@pytest.mark.parametrize("terminal", ["cancelled", "refused", "superseded"])
def test_late_acquisition_evidence_preserves_semantic_terminal_state(terminal):
    async def run():
        request, _, plan, _, _, _, _, manager, bundle = await begin_episode("en", True)
        context = manager._task_context_by_goal_id(plan.goal_ids[0])
        manager._set_goal_responsibility_status(context, terminal, source="test_owner_decision")
        manager.reconcile_execution_outcome_responsibilities(bundle, sid=request.sid)
        assert status(manager, plan.goal_ids[0]) == terminal

    asyncio.run(run())


def test_partial_response_delivery_cannot_erase_deferred_obligation():
    async def run():
        request, catalog, plan, _, _, adapter, response, manager, bundle = await begin_episode(
            "en", False
        )
        followup, _ = await reenter(
            request, catalog, plan, adapter, response, bundle, next_reply(request, False)
        )
        # Exercise the delivery owner directly with a partial canonical response;
        # normal Fast admission separately rejects this as a final answer.
        canonical = followup.metadata["canonical_plan"]
        gid = plan.goal_ids[0]
        canonical["goal_satisfaction"] = assessment(gid, partial=True)
        canonical["goal_outcomes"][0]["satisfaction"] = assessment(gid, partial=True)
        manager.record_interaction_response(request.sid, followup)
        for speech in followup.speech:
            manager.update_pending_task_status_for_request_id(
                request_id=speech.id, status="completed"
            )
        assert status(manager, gid) == "open"

    asyncio.run(run())


@pytest.mark.parametrize("language", ["en", "zh"])
@pytest.mark.parametrize("reentry", [False, True])
def test_fast_exact_confirmation_requires_primary_need(language, reentry):
    async def run():
        from agent.app.planner_fast_validation import qualify_fast_canonical_plan
        from benchmarks.datasets.fast_planner_daily_life.qualification import (
            load_cases as load_fast_cases,
        )

        if reentry:
            request, catalog, source, _, _, adapter, response, _, bundle = await begin_episode(
                language, True
            )
            _, request = await reenter(
                request, catalog, source, adapter, response, bundle, next_reply(request, True)
            )
            raw = next_reply(request, True)
        else:
            case = next(
                c
                for c in load_fast_cases()
                if c["id"].endswith(f"confirmation_proposal_22_supported_{language}")
            )
            request = CognitiveWorkRequest.model_validate(case["input"]["request"])
            catalog = materialize_catalog(case["input"])
            raw = next_reply(request, True)
            raw["steps"][0]["args"] = {
                "reminder_text": "带上蓝色笔记本"
                if language == "zh"
                else "bring the blue notebook",
                "due_at": "2026-09-03T18:30:00+08:00",
            }
            raw["response_text"] = (
                "要创建今天18:30带上蓝色笔记本的提醒吗？"
                if language == "zh"
                else "Shall I create today's 6:30 p.m. reminder to bring the blue notebook?"
            )
        plan = await resolve(request, catalog, raw, "fast")
        assert plan.disposition == "execute", plan.metadata
        assert plan.metadata["plan_relation"] == "exact"
        runtime, provider = episode_runtime(catalog, True)
        response = await social_fixture_response(CanonicalPlanRuntimeAdapter(runtime),
            plan=plan,
            session_id=request.sid,
            language=request.language,
            context=request.context,
        )
        assert response.requires_confirmation
        assert response.speech
        assert not provider.calls
        assert plan.response_text == ""
        assert any(need.kind == "confirmation" for need in plan.communication_needs)
        # Work establishes the exact consent Need; SC owns the question.
        invalid = plan.model_copy(update={"communication_needs": []})
        qualified = qualify_fast_canonical_plan(invalid, capability_payload=catalog,
            expected_goal_ids_for_turn=plan.goal_ids, authoritative_goals=[], evidence_reentry_goal_ids=set())
        assert not qualified.accepted
        assert qualified.reason == "confirmation_need_missing"

    asyncio.run(run())


def test_derived_continuation_survives_serialization_and_both_host_projections():
    async def run():
        from orchestrator.runtime.outcome_reconciliation import planner_execution_outcome_truth
        from shared.chromie_contracts.execution_outcome import ExecutionOutcomeBundle

        _, _, plan, _, _, _, _, manager, bundle = await begin_episode('en', False)
        wire = json.loads(bundle.model_dump_json())
        assert 'requires_planner_continuation' not in wire['goal_outcomes'][0]
        restored = ExecutionOutcomeBundle.model_validate(wire)
        outcome = restored.goal_outcomes[0]
        assert outcome.acquisition_step_ids and outcome.requires_planner_continuation
        projection = planner_execution_outcome_truth(restored)
        assert projection['goal_outcomes'][0]['requires_planner_continuation'] is True
        goal = manager._task_context_by_goal_id(plan.goal_ids[0])
        assert goal['evidence_summary']['execution_outcome']['requires_planner_continuation'] is True
        assert manager._goal_responsibility_status(goal) == 'open'
        # The sender cannot override a source-derived property on the wire.
        wire['goal_outcomes'][0]['requires_planner_continuation'] = False
        with pytest.raises(ValidationError, match='extra_forbidden'):
            ExecutionOutcomeBundle.model_validate(wire)

    asyncio.run(run())


@pytest.mark.parametrize('handled_key', [
    'incremental_result_delivery_evidence_ids', 'incremental_planner_reentry_evidence_ids',
])
def test_legacy_reflection_advice_cannot_reconsume_handled_result(handled_key):
    async def run():
        request, catalog, plan, _, _, adapter, response, _, bundle = await begin_episode('en', False)
        response.metadata[handled_key] = [item.evidence_id for item in bundle.evidence]
        response.metadata['reflection_advisories'] = [{'action': 'replan'}]
        result, invoked_request = await reenter(request, catalog, plan, adapter, response, bundle,
                                               next_reply(request, False))
        assert result is None and invoked_request is None
    asyncio.run(run())


def test_frozen_prerequisite_reference_does_not_accept_effect_completion_from_a_read():
    from benchmarks.datasets.fast_planner_daily_life.qualification import staged_reference_errors
    async def run():
        request,catalog=scenario('en')
        plan=await resolve(request,catalog,read_reply(request))
        reference={'staged_acquisition_capability_ids':['chromie.weather.lookup']}
        assert staged_reference_errors(reference,plan)==[]
        false_completion=plan.model_copy(deep=True)
        false_completion.goal_satisfaction.score=1.0
        false_completion.goal_satisfaction.unmet_goal_ids=[]
        assert staged_reference_errors(reference,false_completion)
    asyncio.run(run())


@pytest.mark.parametrize("language", ["en", "zh"])
@pytest.mark.parametrize("rain", [True, False])
def test_incremental_result_preserves_completed_work_proof_through_real_host(language, rain):
    """A terminal acquisition can answer or release conditional Work before a bundle exists.

    Replay fixtures exercise real Host projection, dynamic Schema, DTO, materialization
    and SC handoff. They prove no live model or robot behavior.
    """
    async def run():
        request, catalog, plan, runtime, provider, adapter, response, _, bundle = await begin_episode(language, rain)
        followup, seen = await reenter(
            request, catalog, plan, adapter, response, bundle,
            next_reply(request, rain), incremental=True,
        )
        assert followup is not None
        assert "execution_outcome_bundle" not in seen.context
        projected = seen.context["incremental_terminal_evidence"]
        assert projected["evidence"] == bundle.evidence[0].model_dump(mode="json")
        assert projected["source_plan_id"] == plan.plan_id
        assert projected["source_plan_fingerprint"] == seen.planner_reentry_scope.source_plan_fingerprint
        proved = completed_work_step_evidence(seen.context, reentry_scope=seen.planner_reentry_scope)
        assert set(proved) == {plan.steps[0].step_id}
        assert proved[plan.steps[0].step_id]["evidence_id"] == bundle.evidence[0].evidence_id
        assert completed_acquisition_goal_ids(seen.context, reentry_scope=seen.planner_reentry_scope) == set(plan.goal_ids)
        assert seen.context["trusted_execution_outcome"]["goal_outcomes"][0]["requires_planner_continuation"] is True
        assert [call.capability_id for call in provider.calls] == ["chromie.weather.lookup"]
        assert [item.capability_id for item in followup.capabilities] == (["chromie.reminder.create"] if rain else [])
        assert followup.requires_confirmation is rain
    asyncio.run(run())


@pytest.mark.parametrize("incremental", [False, True])
@pytest.mark.parametrize("fault", [None, "interrupted", "wrong_evidence", "stale", "unqualified", "late_replacement", "missing_dependency"])
def test_reentry_playback_and_source_outcome_join_in_either_order(incremental, fault):
    from unittest.mock import AsyncMock
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from tests.cognitive_work_test_support import mock_completed_speech_ledger

    async def run():
        request, catalog, plan, runtime, provider, adapter, source, manager, bundle = await begin_episode(
            "en", False, defer_commit=True)
        gid = plan.goal_ids[0]
        sid = request.sid

        def commit():
            manager.record_execution_outcome_bundle(bundle, sid=sid)
            manager.reconcile_execution_outcome_responsibilities(bundle, sid=sid)

        response, seen = await reenter(request, catalog, plan, adapter, source, bundle,
                                       next_reply(request, False), incremental=incremental)
        assert response and response.speech and not response.capabilities
        if fault == "unqualified":
            bundle.evidence[0].metadata["completion_qualification_required"] = True
        if not incremental:
            commit()
        response.metadata["turn_id"] = seen.sid
        execution = await submit_and_wait_terminal(runtime.runtime, response)
        context = manager._task_context_by_goal_id(gid)
        if fault == "missing_dependency":
            response.metadata["reentry_answer_binding"]["dependencies"] = {}
        if fault == "late_replacement" and not incremental:
            context["metadata"]["communication_plan_id"] = "replacement"
        if fault == "wrong_evidence":
            response.speech[0].metadata["evidence_refs"] = ["unrelated"]
        if fault == "stale":
            context["metadata"]["communication_plan_id"] = "replacement"
        delivered = fault != "interrupted"
        coordinator = InteractionRuntimeCoordinator(
            lambda _: {}, speech_delivery_waiter=AsyncMock(return_value=delivered),
            interaction_ledger=mock_completed_speech_ledger(response, execution, session_id=sid, completed=delivered),
            communicative_goal_completion_recorder=lambda sid, goals, proof:
                manager.reconcile_communicative_goal_completion(sid, goals, metadata=proof),
        )
        assert status(manager, gid) == "open"
        assert await coordinator.record_social_delivery(response, execution, session_id=sid) is delivered
        if delivered:
            manager.record_interaction_response(sid, response, bind_planned_execution=False)
        if incremental:
            assert status(manager, gid) == "open"
            if fault == "late_replacement":
                context["metadata"]["communication_plan_id"] = "replacement"
            commit()
        assert status(manager, gid) == ("open" if fault else "satisfied")
        if not fault:
            assert not manager.active_goal_snapshots()
            assert context["evidence_summary"]["communicative_completion"]["evidence_refs"] == bundle.goal_outcomes[0].evidence_ids
            manager.reconcile_execution_outcome_responsibilities(bundle, sid=sid)
            assert status(manager, gid) == "satisfied"
        assert [call.capability_id for call in provider.calls] == ["chromie.weather.lookup"]

    asyncio.run(run())
