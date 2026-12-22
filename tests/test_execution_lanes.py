from __future__ import annotations

from tests.capability_runtime_test_support import submit_and_wait_terminal

import asyncio
import time
import unittest

from orchestrator.runtime.canonical_plan_adapter import CanonicalPlanRuntimeAdapter
from orchestrator.runtime.capability_runtime import (
    RuntimeAuthorization,
    CapabilityDefinition,
    CapabilityDefinitionRegistry,
    CapabilityResult,
    CapabilityRuntime,
)
from orchestrator.runtime.builtin_capability_providers import (
    MockCapabilityProvider,
    local_speech_definition,
    vocal_performance_definition,
)
from orchestrator.runtime.soridormi_capability_provider import (
    import_soridormi_capability_catalog,
)
from shared.chromie_contracts.interaction import (
    InteractionResponse,
    InteractionSpeech,
    CapabilityRequest,
    VOCAL_PERFORMANCE_CAPABILITY_ID,
    VocalModeEvidence,
    VocalProviderArtifact,
    VocalProviderDeclaration,
    VocalProviderProvenance,
)
from shared.chromie_contracts.execution_lanes import LaneCoordinationGroup
from shared.chromie_contracts.plan import CanonicalPlan
from shared.chromie_contracts.planner_response import PlannerResponseProjection
from shared.chromie_contracts.plan import canonical_plan_fingerprint
from shared.chromie_contracts.semantic_task import ResponsePlan, ResponseStage


_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {"completed": {"type": "boolean"}},
    "required": ["completed"],
    "additionalProperties": False,
}


def _definition(
    skill_id: str,
    *,
    provider_id: str = "body",
    group: str,
    resources: list[str],
    safety_class: str = "physical_motion",
) -> CapabilityDefinition:
    return CapabilityDefinition(
        capability_id=skill_id,
        version="1.0.0",
        provider_id=provider_id,
        description=skill_id,
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        output_schema=_OUTPUT_SCHEMA,
        requires_confirmation=False,
        interruptible=True,
        can_run_parallel=True,
        exclusive_group=group,
        metadata={
            "effects": [
                "social_expression" if safety_class == "low_risk_action" else "physical_motion"
            ],
            "safety_class": safety_class,
            "parallel_metadata_declared": True,
            "resource_claims": resources,
            "execution_lane": "activity",
            "provider_local_activity_compilation": skill_id.startswith("soridormi."),
        },
    )


class _GroupedBodyProvider(MockCapabilityProvider):
    def __init__(self, *, delay_s: float = 0.0) -> None:
        super().__init__("body", delay_s=delay_s)
        self.group_calls: list[list[str]] = []
        self.in_flight: list[tuple[float, float]] = []

    async def execute(self, request, definition, context):
        started = time.perf_counter()
        result = await super().execute(request, definition, context)
        self.in_flight.append((started, time.perf_counter()))
        return result

    async def execute_group(self, items):
        self.group_calls.append([request.request_id for request, _, _ in items])
        started = time.perf_counter()
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        self.in_flight.append((started, time.perf_counter()))
        return [
            CapabilityResult(
                request_id=request.request_id,
                capability_id=request.capability_id,
                capability_version=definition.version,
                status="completed",
                provider_id=self.provider_id,
                output={"completed": True},
            )
            for request, definition, _ in items
        ]


class _TimedSpeechProvider(MockCapabilityProvider):
    """Record when each speech call is in flight so overlap is observed, not timed."""

    def __init__(self, provider_id: str, *, delay_s: float = 0.0) -> None:
        super().__init__(provider_id, delay_s=delay_s)
        self.in_flight: list[tuple[float, float]] = []

    async def execute(self, request, definition, context):
        started = time.perf_counter()
        result = await super().execute(request, definition, context)
        self.in_flight.append((started, time.perf_counter()))
        return result


class _InteractionRuntimeView:
    def __init__(self, definitions: list[CapabilityDefinition]) -> None:
        self.definitions = {item.capability_id: item for item in definitions}

    async def ensure_capability_definitions(self, capability_ids: list[str]) -> None:
        for skill_id in capability_ids:
            if skill_id not in self.definitions:
                raise ValueError(skill_id)

    def capability_definition(self, skill_id: str) -> CapabilityDefinition:
        return self.definitions[skill_id]


class ExecutionLaneContractTests(unittest.TestCase):
    def _plan(self, *, timing: str = "parallel") -> CanonicalPlan:
        return CanonicalPlan(
            plan_id="lane-plan",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=0.95,
            goal_ids=["goal-walk"],
            goal_summary="walk while speaking and blinking",
            steps=[
                {
                    "step_id": "walk",
                    "capability_id": "soridormi.walk_forward",
                    "args": {},
                    "timing": timing,
                    "source_goal_ids": ["goal-walk"],
                }
            ],
        )

    def _planner_response(self, plan: CanonicalPlan) -> PlannerResponseProjection:
        return PlannerResponseProjection(
            projection_id="lane-planner_response",
            canonical_plan_id=plan.plan_id,
            canonical_plan_fingerprint=canonical_plan_fingerprint(plan),
            canonical_plan=plan,
            response_plan=ResponsePlan(
                immediate=ResponseStage(
                    text="我一边走一边和你说话。",
                    speech_act="inform",
                    commitment_state="heard",
                    must_not_claim_completion=True,
                    covers_goal_ids=["goal-walk"],
                    coordination_id="together-1",
                    delivery_role="activity_companion",
                )
            ),
            lane_coordination=[
                LaneCoordinationGroup(
                    coordination_id="together-1",
                    start_policy="best_effort_parallel",
                    lanes=["vocal", "activity"],
                    activity_step_ids=["walk"],
                    reason_summary="The user requested overlapping behavior.",
                )
            ],
        )

    def test_vocal_group_rejects_two_personal_voice_provider_steps(self) -> None:
        with self.assertRaisesRegex(ValueError, "at most one personal-voice"):
            LaneCoordinationGroup(
                coordination_id="two-mouths",
                lanes=["vocal", "activity"],
                vocal_step_ids=["sing", "hum"],
                activity_step_ids=["walk"],
            )

    def test_two_execution_lane_contract_accepts_explicit_parallel_members(self) -> None:
        planner_response = self._planner_response(self._plan())

        self.assertEqual(
            planner_response.lane_coordination[0].lanes,
            ["vocal", "activity"],
        )

    def test_two_execution_lane_contract_rejects_serial_activity_step(self) -> None:
        with self.assertRaisesRegex(ValueError, "timing=parallel"):
            self._planner_response(self._plan(timing="sequential"))

    def test_social_attention_is_not_an_execution_lane(self) -> None:
        with self.assertRaises(ValueError):
            LaneCoordinationGroup(
                coordination_id="not-a-lane",
                lanes=["vocal", "social_attention"],
            )

    def test_confirmation_speech_cannot_overlap_activity(self) -> None:
        plan = self._plan()
        with self.assertRaisesRegex(ValueError, "cannot overlap"):
            PlannerResponseProjection(
                projection_id="confirmation-planner_response",
                canonical_plan_id=plan.plan_id,
                canonical_plan_fingerprint=canonical_plan_fingerprint(plan),
                canonical_plan=plan,
                response_plan=ResponsePlan(
                    immediate=ResponseStage(
                        text="现在开始吗？",
                        speech_act="ask_confirmation",
                        commitment_state="waiting_for_user",
                        must_not_claim_completion=True,
                        covers_goal_ids=["goal-walk"],
                        coordination_id="together-1",
                        delivery_role="activity_companion",
                    )
                ),
                lane_coordination=[
                    LaneCoordinationGroup(
                        coordination_id="together-1",
                        lanes=["vocal", "activity"],
                        activity_step_ids=["walk"],
                    )
                ],
            )


class ExecutionLaneRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def _response(self):
        walk = _definition(
            "soridormi.walk_forward",
            group="soridormi.base_motion",
            resources=["base_motion", "balance_control"],
        )
        view = _InteractionRuntimeView([walk])
        adapter = CanonicalPlanRuntimeAdapter(view)
        contract = ExecutionLaneContractTests()
        plan = contract._plan()
        planner_response = contract._planner_response(plan)
        return (
            await adapter.build_response(
                plan=plan,
                planner_response=planner_response,
                session_id="lane-session",
                language="zh-CN",
                context={},
            ),
            walk,
        )

    async def test_adapter_materializes_only_primary_execution_lanes(self) -> None:
        response, _ = await self._response()

        self.assertEqual(response.speech[0].timing, "parallel")
        self.assertFalse(response.speech[0].metadata["wait_for_playback_start"])
        self.assertEqual(response.speech[0].metadata["execution_lane"], "vocal")
        self.assertEqual(response.speech[0].metadata["coordination_id"], "together-1")

        by_id = {item.capability_id: item for item in response.capabilities}
        self.assertEqual(set(by_id), {"soridormi.walk_forward"})
        self.assertEqual(
            by_id["soridormi.walk_forward"].metadata["execution_lane"],
            "activity",
        )
        self.assertEqual(
            by_id["soridormi.walk_forward"].metadata["coordination_id"],
            "together-1",
        )
        self.assertEqual(len(response.metadata["lane_coordination_groups"]), 1)

    async def test_adapter_rejects_cross_lane_activity_without_provider_metadata(self) -> None:
        walk = _definition(
            "soridormi.walk_forward",
            group="soridormi.base_motion",
            resources=["base_motion"],
        )
        walk.metadata.pop("parallel_metadata_declared", None)
        adapter = CanonicalPlanRuntimeAdapter(
            _InteractionRuntimeView([walk]),
        )
        contract = ExecutionLaneContractTests()
        plan = contract._plan()

        with self.assertRaisesRegex(ValueError, "lacks explicit parallel metadata"):
            await adapter.build_response(
                plan=plan,
                planner_response=contract._planner_response(plan),
                session_id="lane-session",
                language="zh-CN",
                context={},
            )

    async def test_vocal_provider_step_remains_vocal_when_parallel_with_activity(self) -> None:
        vocal = vocal_performance_definition(
            VocalProviderDeclaration(
                provider_id="fake.vocal.lane-test",
                supported_modes=["singing"],
                native_text_streaming=True,
                native_audio_streaming=True,
                request_cancellation=True,
                timing_mark_types=[],
                sample_formats=["pcm_s16le"],
                sample_rates=[24000],
                max_concurrency=1,
                provenance=VocalProviderProvenance(
                    implementation="Fake lane-test provider",
                    software_source="https://example.invalid/vocal-lane",
                    software_revision="0123456789abcdef",
                    software_license_id="Apache-2.0",
                    license_review_status="source_test_only",
                    model_artifacts=[
                        VocalProviderArtifact(
                            kind="fixture",
                            artifact_id="fake/vocal-lane",
                            revision="sha256:" + "2" * 64,
                            license_id="Apache-2.0",
                        )
                    ],
                ),
                mode_evidence={
                    "singing": VocalModeEvidence(
                        level="source_test",
                        artifact_refs=["tests/test_execution_lanes.py#vocal-provider-step"],
                        claim_summary="Fake source test only.",
                    )
                },
            )
        )
        walk = _definition(
            "soridormi.walk_forward",
            group="soridormi.base_motion",
            resources=["base_motion", "balance_control"],
        )
        plan = CanonicalPlan(
            plan_id="vocal-activity-lane-plan",
            planner_tier="fast",
            disposition="execute",
            coverage="complete",
            confidence=1.0,
            goal_ids=["goal-sing", "goal-walk"],
            goal_summary="Sing while walking.",
            steps=[
                {
                    "step_id": "sing",
                    "capability_id": VOCAL_PERFORMANCE_CAPABILITY_ID,
                    "args": {"text": "Hello.", "mode": "singing"},
                    "timing": "parallel",
                    "source_goal_ids": ["goal-sing"],
                },
                {
                    "step_id": "walk",
                    "capability_id": "soridormi.walk_forward",
                    "args": {},
                    "timing": "parallel",
                    "source_goal_ids": ["goal-walk"],
                },
            ],
            goal_outcomes=[
                {
                    "goal_id": "goal-sing",
                    "disposition": "execute",
                    "coverage": "complete",
                    "step_ids": ["sing"],
                },
                {
                    "goal_id": "goal-walk",
                    "disposition": "execute",
                    "coverage": "complete",
                    "step_ids": ["walk"],
                },
            ],
        )
        planner_response = PlannerResponseProjection(
            projection_id="vocal-activity-lane-planner_response",
            canonical_plan_id=plan.plan_id,
            canonical_plan_fingerprint=canonical_plan_fingerprint(plan),
            canonical_plan=plan,
            response_plan=ResponsePlan(
                immediate=ResponseStage(
                    text="I can do those together.",
                    speech_act="inform",
                    commitment_state="evaluating",
                    must_not_claim_completion=True,
                    covers_goal_ids=plan.goal_ids,
                )
            ),
            lane_coordination=[
                LaneCoordinationGroup(
                    coordination_id="vocal-with-walk",
                    lanes=["vocal", "activity"],
                    vocal_step_ids=["sing"],
                    activity_step_ids=["walk"],
                )
            ],
            confidence=1.0,
        )

        response = await CanonicalPlanRuntimeAdapter(
            _InteractionRuntimeView([vocal, walk])
        ).build_response(
            plan=plan,
            planner_response=planner_response,
            session_id="vocal-activity-lane-session",
            language="en-US",
            context={},
        )

        by_id = {item.capability_id: item for item in response.capabilities}
        self.assertEqual(
            by_id[VOCAL_PERFORMANCE_CAPABILITY_ID].metadata["execution_lane"],
            "vocal",
        )
        self.assertTrue(by_id[VOCAL_PERFORMANCE_CAPABILITY_ID].metadata["parallel_with_activity"])
        self.assertEqual(
            by_id["soridormi.walk_forward"].metadata["execution_lane"],
            "activity",
        )
        self.assertTrue(by_id["soridormi.walk_forward"].metadata["parallel_with_vocal"])

    async def test_capability_runtime_overlaps_speech_and_walk(self) -> None:
        response, walk = await self._response()
        registry = CapabilityDefinitionRegistry()
        registry.register(local_speech_definition())
        registry.register(walk)
        runtime = CapabilityRuntime(registry, max_concurrency=3)
        speech_provider = _TimedSpeechProvider(
            local_speech_definition().provider_id,
            delay_s=0.08,
        )
        body_provider = _GroupedBodyProvider(delay_s=0.08)
        runtime.register_provider(speech_provider)
        runtime.register_provider(body_provider)

        result = await submit_and_wait_terminal(runtime,
            response,
            authorization=RuntimeAuthorization(),
        )

        self.assertEqual(result.status, "completed")
        # The lanes overlap when each provider starts before the other finishes.
        # Observing the in-flight windows avoids a wall-clock bound that a slow
        # CI scheduler can miss even though the lanes did run together.
        (speech_started, speech_finished), = speech_provider.in_flight
        (walk_started, walk_finished), = body_provider.in_flight
        self.assertLess(speech_started, walk_finished)
        self.assertLess(walk_started, speech_finished)
        self.assertEqual(len(speech_provider.calls), 1)
        self.assertEqual(
            speech_provider.calls[0].metadata["execution_lane"],
            "vocal",
        )
        self.assertEqual(
            speech_provider.calls[0].metadata["coordination_id"],
            "together-1",
        )
        self.assertEqual(len(response.capabilities), 1)
        self.assertEqual(response.capabilities[0].capability_id, "soridormi.walk_forward")

    async def test_separate_canonical_plans_share_runtime_resource_exclusion(self) -> None:
        active = peak = 0

        class Provider(MockCapabilityProvider):
            async def execute(self, request, definition, context):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                try:
                    await asyncio.sleep(0.01)
                    return CapabilityResult(
                        request_id=request.request_id, capability_id=request.capability_id,
                        provider_id=self.provider_id, status="completed", output={"completed": True},
                    )
                finally:
                    active -= 1

        definitions = [
            _definition(f"test.output.{index}", group=f"group.{index}", resources=["shared"])
            for index in range(2)
        ]
        registry = CapabilityDefinitionRegistry()
        for definition in definitions:
            registry.register(definition)
        runtime = CapabilityRuntime(registry, max_concurrency=2)
        runtime.register_provider(Provider("body"))
        adapter = CanonicalPlanRuntimeAdapter(_InteractionRuntimeView(definitions))
        responses = []
        for index, definition in enumerate(definitions):
            plan = CanonicalPlan(
                plan_id=f"plan-{index}", planner_tier="fast", disposition="execute",
                coverage="complete", confidence=1.0, goal_ids=[f"goal-{index}"],
                steps=[{
                    "step_id": "output", "capability_id": definition.capability_id,
                    "args": {}, "source_goal_ids": [f"goal-{index}"],
                }],
            )
            projection = PlannerResponseProjection(
                projection_id=f"projection-{index}", canonical_plan_id=plan.plan_id,
                canonical_plan_fingerprint=canonical_plan_fingerprint(plan),
                canonical_plan=plan, response_plan=ResponsePlan(),
            )
            responses.append(await adapter.build_response(
                plan=plan, planner_response=projection, session_id=f"session-{index}",
                language="en-US", context={},
            ))
        async with asyncio.timeout(1):
            results = await asyncio.gather(*(
                submit_and_wait_terminal(runtime, response) for response in responses
            ))
        self.assertEqual([result.status for result in results], ["completed", "completed"])
        self.assertEqual(peak, 1)
        self.assertEqual(
            {result.results[0].metadata["canonical_plan_id"] for result in results},
            {"plan-0", "plan-1"},
        )

    async def test_compiled_group_reserves_member_resources_and_groups(self) -> None:
        # A different provider removes the compiled-provider lock as an accidental guard.
        for conflict, other_compiled in (
            ("resource", False), ("group", False), ("disjoint", False),
            ("serial", False), ("resource", True), ("disjoint", True),
        ):
            with self.subTest(conflict=conflict, other_compiled=other_compiled):
                active = peak = 0
                running: set[str] = set()
                overlaps: list[set[str]] = []

                class Provider(_GroupedBodyProvider):
                    async def execute_group(self, items):
                        nonlocal active, peak
                        active += 1
                        peak = max(peak, active)
                        identity = items[0][0].capability_id
                        running.add(identity)
                        overlaps.append(set(running))
                        try:
                            await asyncio.sleep(0.01)
                            return await super().execute_group(items)
                        finally:
                            running.remove(identity)
                            active -= 1

                    async def execute(self, request, definition, context):
                        return (await self.execute_group([(request, definition, context)]))[0]

                definitions = [
                    _definition("soridormi.first", group="first", resources=["a", "b"]),
                    _definition("soridormi.second", group="second", resources=["c"]),
                    _definition(
                        "soridormi.other" if other_compiled else "test.other", provider_id="other",
                        group="second" if conflict == "group" else "other",
                        resources=["c"] if conflict == "resource" else ["d"],
                    ),
                ]
                if other_compiled:
                    definitions.append(_definition(
                        "soridormi.other_second", provider_id="other", group="other-second", resources=["e"],
                    ))
                if conflict == "serial":
                    definitions[0].can_run_parallel = False
                registry = CapabilityDefinitionRegistry()
                for definition in definitions:
                    registry.register(definition)
                runtime = CapabilityRuntime(registry, max_concurrency=3)
                body, other = Provider(), Provider()
                other.provider_id = "other"
                runtime.register_provider(body)
                runtime.register_provider(other)
                responses = [InteractionResponse(
                    interaction_id="compiled", capabilities=[{
                        "request_id": str(index), "capability_id": definition.capability_id,
                        "timing": "parallel",
                    } for index, definition in enumerate(definitions[:2])],
                ), InteractionResponse(
                    interaction_id="single", capabilities=[{
                        "request_id": f"other-{index}", "capability_id": definition.capability_id,
                        "timing": "parallel",
                    } for index, definition in enumerate(definitions[2:])],
                )]
                async with asyncio.timeout(1):
                    results = await asyncio.gather(*(
                        submit_and_wait_terminal(runtime, response) for response in responses
                    ))
                self.assertEqual([result.status for result in results], ["completed", "completed"])
                if conflict == "serial":
                    self.assertEqual(body.group_calls, [["0"], ["1"]])
                    self.assertTrue(all(len(state) == 1 for state in overlaps if "soridormi.first" in state))
                else:
                    self.assertEqual(body.group_calls, [["0", "1"]])
                    self.assertEqual(peak, 2 if conflict == "disjoint" else 1)
                self.assertEqual(other.group_calls, [["other-0", "other-1"]] if other_compiled else [["other-0"]])

    async def test_waiting_compiled_group_does_not_cancel_running_provider(self) -> None:
        for terminate in ("cancel", "timeout"):
            with self.subTest(terminate=terminate):
                started, release = asyncio.Event(), asyncio.Event()
                cancellations: list[str] = []

                class Provider(_GroupedBodyProvider):
                    async def execute_group(self, items):
                        if items[0][2].interaction_id == "holder":
                            started.set()
                            await release.wait()
                        return await super().execute_group(items)

                    async def cancel(self, request, definition, context):
                        cancellations.append(context.interaction_id)
                        await super().cancel(request, definition, context)

                registry = CapabilityDefinitionRegistry()
                for index in range(2):
                    registry.register(_definition(
                        f"soridormi.member{index}", group=f"group{index}", resources=[f"resource{index}"],
                    ))
                runtime = CapabilityRuntime(registry, max_concurrency=2)
                provider = Provider()
                runtime.register_provider(provider)

                async def submit(name, timeout_ms):
                    return await submit_and_wait_terminal(runtime, InteractionResponse(
                        interaction_id=name, capabilities=[{
                            "request_id": f"{name}-{index}", "capability_id": f"soridormi.member{index}",
                            "timing": "parallel", "timeout_ms": timeout_ms,
                        } for index in range(2)],
                    ))

                holder = asyncio.create_task(submit("holder", 2000))
                waiter = None
                try:
                    await asyncio.wait_for(started.wait(), 1)
                    waiter = asyncio.create_task(submit("waiter", 100 if terminate == "timeout" else 2000))
                    async with asyncio.timeout(1):
                        # The baseline arbiter counts a group-lock waiter as active.
                        while runtime.scheduler_status().active_count + runtime.scheduler_status().waiting_count < 2:
                            await asyncio.sleep(0)
                        if terminate == "cancel":
                            await runtime.cancel_interaction("waiter")
                        result = await waiter
                    self.assertEqual(result.status, "cancelled" if terminate == "cancel" else "failed")
                    self.assertEqual(
                        [item.status for item in result.results],
                        ["cancelled" if terminate == "cancel" else "timed_out"] * 2,
                    )
                    self.assertEqual(cancellations, [])
                    self.assertEqual(provider.group_calls, [])
                finally:
                    release.set()
                    result = await asyncio.wait_for(holder, 1)
                    if waiter is not None:
                        waiter.cancel()
                        await asyncio.gather(waiter, return_exceptions=True)
                self.assertEqual(result.status, "completed")
                self.assertEqual(provider.group_calls, [["holder-0", "holder-1"]])
                self.assertEqual(runtime.scheduler_status().active_count, 0)

    async def test_parallel_runtime_rejects_two_personal_voice_owners(self) -> None:
        declaration = VocalProviderDeclaration(
            provider_id="fake.vocal.parallel-conflict",
            supported_modes=["singing"],
            native_text_streaming=True,
            native_audio_streaming=True,
            request_cancellation=True,
            timing_mark_types=[],
            sample_formats=["pcm_s16le"],
            sample_rates=[24000],
            max_concurrency=1,
            provenance=VocalProviderProvenance(
                implementation="Fake parallel-conflict provider",
                software_source="https://example.invalid/vocal-conflict",
                software_revision="0123456789abcdef",
                software_license_id="Apache-2.0",
                license_review_status="source_test_only",
                model_artifacts=[
                    VocalProviderArtifact(
                        kind="fixture",
                        artifact_id="fake/vocal-conflict",
                        revision="sha256:" + "3" * 64,
                        license_id="Apache-2.0",
                    )
                ],
            ),
            mode_evidence={
                "singing": VocalModeEvidence(
                    level="source_test",
                    artifact_refs=["tests/test_execution_lanes.py#parallel-vocal-conflict"],
                    claim_summary="Fake source test only.",
                )
            },
        )
        speech_definition = local_speech_definition()
        vocal_definition = vocal_performance_definition(declaration)
        registry = CapabilityDefinitionRegistry()
        registry.register(speech_definition)
        registry.register(vocal_definition)
        runtime = CapabilityRuntime(registry, max_concurrency=2)
        runtime.register_provider(MockCapabilityProvider(speech_definition.provider_id))
        runtime.register_provider(MockCapabilityProvider(vocal_definition.provider_id))
        response = InteractionResponse(
            interaction_id="two-personal-voices",
            speech=[
                InteractionSpeech(
                    text="I am talking.",
                    timing="parallel",
                )
            ],
            capabilities=[
                CapabilityRequest(
                    request_id="sing-now",
                    capability_id=VOCAL_PERFORMANCE_CAPABILITY_ID,
                    args={"text": "La", "mode": "singing"},
                    timing="parallel",
                )
            ],
        )

        with self.assertRaisesRegex(ValueError, "multiple chromie.voice owners"):
            await submit_and_wait_terminal(runtime, response)

    def test_soridormi_import_preserves_provider_body_lanes(self) -> None:
        registry = CapabilityDefinitionRegistry()
        import_soridormi_capability_catalog(registry,
            [
                {
                    "skill_id": "walk_forward",
                    "concurrency": {
                        "ability_class": "locomotion_whole_body",
                        "control_coupling": "primary_body_controller",
                        "write_resources": ["body.primary_motion"],
                    },
                    "parameters_schema": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                },
                {
                    "skill_id": "blink_eyes",
                    "concurrency": {
                        "ability_class": "subtle_expression",
                        "control_coupling": "independent_output",
                        "write_resources": ["visual.eyes"],
                    },
                    "parameters_schema": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                },
            ]
        )

        walk = registry.get("soridormi.walk_forward")
        blink = registry.get("soridormi.blink_eyes")
        self.assertTrue(walk.can_run_parallel)
        self.assertTrue(blink.can_run_parallel)
        self.assertEqual(walk.metadata["body_lane"], "locomotion")
        self.assertEqual(blink.metadata["body_lane"], "subtle_expression")
        self.assertEqual(walk.metadata["resource_claims"], ["body.primary_motion"])
        self.assertEqual(blink.metadata["resource_claims"], ["visual.eyes"])
        self.assertNotEqual(walk.exclusive_group, blink.exclusive_group)


if __name__ == "__main__":
    unittest.main()


class PreparedLaneStartTests(unittest.IsolatedAsyncioTestCase):
    async def test_distinct_prepared_voice_groups_run_in_order(self):
        starts = []

        class Provider(MockCapabilityProvider):
            supports_coordinated_start = True

            async def execute(self, request, definition, context):
                await context.start_gate.ready()
                starts.append(request.request_id)
                return CapabilityResult(
                    request_id=request.request_id,
                    capability_id=request.capability_id,
                    status="completed",
                    provider_id=self.provider_id,
                    output={"completed": True},
                )

        registry = CapabilityDefinitionRegistry()
        for name, lane in [
            ("voice-a", "vocal"),
            ("body-a", "activity"),
            ("voice-b", "vocal"),
            ("body-b", "activity"),
        ]:
            definition = _definition("test." + name, group=name, resources=[name])
            definition.metadata["execution_lane"] = lane
            registry.register(definition)
        runtime = CapabilityRuntime(registry, max_concurrency=4)
        runtime.register_provider(Provider("body"))
        requests = []
        for suffix in ("a", "b"):
            for lane in ("voice", "body"):
                requests.append(
                    CapabilityRequest(
                        request_id=f"{lane}-{suffix}",
                        capability_id=f"test.{lane}-{suffix}",
                        timing="parallel",
                        metadata={
                            "execution_lane": (
                                "vocal" if lane == "voice" else "activity"
                            ),
                            "coordination_id": f"expression-{suffix}",
                            "lane_start_policy": "prepared_start",
                            **({"execution_group": 0 if suffix == "a" else 1} if lane == "body" else {}),
                        },
                    )
                )

        result = await submit_and_wait_terminal(
            runtime,
            InteractionResponse(
                interaction_id="ordered-prepared-voice-groups",
                capabilities=requests,
            ),
        )

        self.assertEqual(result.status, "completed")
        self.assertEqual({*starts[:2]}, {"voice-a", "body-a"})
        self.assertEqual({*starts[2:]}, {"voice-b", "body-b"})

    async def test_prepared_group_waits_for_slowest_member_before_effect(self):
        starts = {}
        class Provider(MockCapabilityProvider):
            supports_coordinated_start = True
            async def execute(self, request, definition, context):
                await asyncio.sleep(0.08 if request.request_id == "body" else 0)
                gate = getattr(context, "start_gate", None)
                if gate is not None:
                    await gate.ready()
                starts[request.request_id] = time.monotonic()
                return CapabilityResult(request_id=request.request_id, capability_id=request.capability_id,
                    status="completed", provider_id=self.provider_id, output={"completed": True})
        registry = CapabilityDefinitionRegistry()
        for name, lane in [("voice", "vocal"), ("body", "activity")]:
            definition = _definition("test." + name, group=name, resources=[name])
            definition.metadata["execution_lane"] = lane
            registry.register(definition)
        runtime = CapabilityRuntime(registry, max_concurrency=2)
        runtime.register_provider(Provider("body"))
        response = InteractionResponse(interaction_id="prepared", capabilities=[CapabilityRequest(
            request_id=name, capability_id="test." + name, timing="parallel", metadata={
                "execution_lane": lane, "coordination_id": "same-expression", "lane_start_policy": "prepared_start",
                **({"execution_group": 0} if name == "body" else {}),
            }) for name, lane in [("voice", "vocal"), ("body", "activity")]])
        execution = await submit_and_wait_terminal(runtime, response)
        self.assertEqual(execution.status, "completed")
        self.assertLess(abs(starts["voice"] - starts["body"]), 0.04)
        self.assertEqual(len({item.metadata["coordination_start"]["release_monotonic_s"]
                              for item in execution.results}), 1)

    async def test_preparation_failure_timeout_and_optional_lateness(self):
        for mode in ("required_failure", "required_timeout", "optional_failure", "optional_late"):
            with self.subTest(mode=mode):
                starts = []
                class Provider(MockCapabilityProvider):
                    supports_coordinated_start = True
                    async def execute(self, request, definition, context):
                        if request.request_id == "body":
                            if mode.endswith("failure"):
                                raise RuntimeError("body preparation rejected")
                            await asyncio.sleep(0.06 if mode == "optional_late" else 1)
                        else:
                            await asyncio.sleep(0.01)
                        await context.start_gate.ready()
                        starts.append(request.request_id)
                        return CapabilityResult(request_id=request.request_id, capability_id=request.capability_id,
                            status="completed", provider_id=self.provider_id, output={"completed": True})
                registry = CapabilityDefinitionRegistry()
                for name, lane in [("voice", "vocal"), ("body", "activity")]:
                    definition = _definition("test." + name, group=name, resources=[name])
                    definition.metadata["execution_lane"] = lane
                    registry.register(definition)
                runtime = CapabilityRuntime(registry, max_concurrency=2)
                runtime.register_provider(Provider("body"))
                requests = [CapabilityRequest(request_id=name, capability_id="test." + name, timing="parallel",
                    timeout_ms=100 if mode == "required_timeout" and name == "body" else 500,
                    metadata={"coordination_id": "group", "lane_start_policy": "prepared_start",
                        **({"execution_role": "social_decoration", "semantic_owner": "social_cognition", "source_goal_ids": [],
                            "source": "social_cognition_auxiliary_activity", "auxiliary_plan_activity": True}
                           if name == "body" and mode.startswith("optional") else {})}) for name in ("voice", "body")]
                async with asyncio.timeout(1):
                    result = await submit_and_wait_terminal(runtime, InteractionResponse(interaction_id=mode, capabilities=requests))
                self.assertEqual(starts, ["voice"] if mode.startswith("optional") else [])
                self.assertEqual(runtime._resource_arbiter.active_count, 0)
                self.assertTrue(any(row.status != "completed" for row in result.results))
                self.assertEqual(
                    result.status,
                    "completed" if mode.startswith("optional") else "failed",
                )
                if mode.startswith("optional"):
                    body_result = next(row for row in result.results if row.request_id == "body")
                    self.assertEqual(body_result.metadata["execution_role"], "social_decoration")
                    self.assertEqual(
                        body_result.metadata["source"],
                        "social_cognition_auxiliary_activity",
                    )
                    self.assertIs(body_result.metadata["auxiliary_plan_activity"], True)
                    self.assertEqual(body_result.metadata["semantic_owner"], "social_cognition")

    async def test_cancel_before_release_drains_both_lanes_without_effect(self):
        from shared.chromie_contracts.reflex import CancellationDirective
        ready, finish = asyncio.Event(), asyncio.Event()
        effects = []
        class Provider(MockCapabilityProvider):
            supports_coordinated_start = True
            async def execute(self, request, definition, context):
                ready.set()
                await finish.wait()
                await context.start_gate.ready()
                effects.append(request.request_id)
                return CapabilityResult(request_id=request.request_id, capability_id=request.capability_id,
                    provider_id=self.provider_id, status="completed", output={"completed": True})
        registry = CapabilityDefinitionRegistry()
        for name, lane in (("voice", "vocal"), ("body", "activity")):
            definition = _definition("test." + name, group=name, resources=[name])
            definition.metadata["execution_lane"] = lane
            registry.register(definition)
        runtime = CapabilityRuntime(registry, max_concurrency=2)
        runtime.register_provider(Provider("body"))
        response = InteractionResponse(interaction_id="cancel-prepared", capabilities=[CapabilityRequest(
            request_id=name, capability_id="test." + name, timing="parallel", metadata={
                "coordination_id": "cancel-group", "lane_start_policy": "prepared_start"}) for name in ("voice", "body")])
        receipt = await runtime.submit(response)
        async with asyncio.timeout(1):
            await ready.wait()
            await runtime.cancel_scope(CancellationDirective(source_turn_id="stop", requested_scope="current_interaction",
                foreground_interaction_id=response.interaction_id))
            result = await runtime.wait_terminal(receipt)
        self.assertEqual(effects, [])
        self.assertEqual(result.status, "cancelled")
        self.assertEqual(runtime.scheduler_status().active_count, 0)
        self.assertEqual(runtime.scheduler_status().waiting_count, 0)

    async def test_compound_body_requires_preparation_support_and_optional_failure_is_soft(self):
        for optional in (False, True):
            with self.subTest(optional=optional):
                effects = []
                class Provider(MockCapabilityProvider):
                    supports_coordinated_start = True
                    async def execute(self, request, definition, context):
                        await context.start_gate.ready()
                        effects.append(request.request_id)
                        return CapabilityResult(request_id=request.request_id, capability_id=request.capability_id,
                            provider_id=self.provider_id, status="completed", output={"completed": True})
                registry = CapabilityDefinitionRegistry()
                requests = []
                for name, lane in (("voice", "vocal"), ("body-a", "activity"), ("body-b", "activity")):
                    definition = _definition("test." + name, group=name, resources=[name])
                    definition.metadata["execution_lane"] = lane
                    definition.metadata["provider_local_activity_compilation"] = lane == "activity"
                    registry.register(definition)
                    metadata = {"coordination_id": "compound", "lane_start_policy": "prepared_start"}
                    if optional and lane == "activity":
                        metadata.update(source="social_cognition_auxiliary_activity", semantic_owner="social_cognition",
                            auxiliary_plan_activity=True, execution_role="social_decoration", source_goal_ids=[])
                    requests.append(CapabilityRequest(request_id=name, capability_id=definition.capability_id,
                        timing="parallel", metadata=metadata))
                runtime = CapabilityRuntime(registry, max_concurrency=3)
                runtime.register_provider(Provider("body"))
                async with asyncio.timeout(1):
                    result = await submit_and_wait_terminal(runtime, InteractionResponse(
                        interaction_id=f"compound-{optional}", capabilities=requests))
                self.assertEqual(effects, ["voice"] if optional else [])
                self.assertEqual([row.reason_code for row in result.results if row.request_id.startswith("body")],
                    ["coordination_unsupported", "coordination_unsupported"])
                for row in result.results:
                    if row.request_id.startswith("body"):
                        trace = next(t for t in result.traces if t.request_id == row.request_id)
                        self.assertEqual(row.started_at, trace.started_at)
                        self.assertEqual(row.finished_at, trace.finished_at)
                        self.assertLessEqual(row.started_at, trace.events[0].timestamp)
                        self.assertLessEqual(trace.events[0].timestamp, trace.events[-1].timestamp)
                        self.assertLessEqual(trace.events[-1].timestamp, row.finished_at)
                # A dropped decoration keeps its trust tuple, so acceptance code can tell it from failed
                # required Work (live 2026-10-29: two greeting gestures read as failed body Work).
                from scripts.interaction_text_mujoco_check import is_optional_social_decoration_result
                self.assertEqual([is_optional_social_decoration_result(row) for row in result.results
                                  if row.request_id.startswith("body")], [optional, optional])
                self.assertEqual(runtime.scheduler_status().active_count, 0)
                self.assertEqual(
                    result.status,
                    "completed" if optional else "failed",
                )
