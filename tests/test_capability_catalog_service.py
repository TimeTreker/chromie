from __future__ import annotations

import asyncio
import unittest

from agent.app.capabilities.catalog import CapabilityCatalog
from agent.app.capabilities.local import chromie_capability_bundle
from agent.app.capabilities.models import (
    AgentManifest,
    CapabilityBundle,
    CapabilityRegistry,
    ToolCapability,
)


class _Outcome:
    def __init__(self, *, status: str = "success", output: dict | None = None, error: str | None = None) -> None:
        self.status = status
        self.output = output or {}
        self.error = error


class _Invoker:
    def __init__(self) -> None:
        self.calls = 0

    async def invoke(self, tool_name: str, arguments: dict, *, context=None):
        del arguments, context
        self.calls += 1
        if tool_name != "soridormi.skill.list":
            raise AssertionError(tool_name)
        return _Outcome(
            output={
                "mode": "sim",
                "skills": [
                    {
                        "skill_id": "nod_yes",
                        "version": "1.0.0",
                        "description": "Visible repeated bounded head pitch motion for yes/acknowledgement.",
                        "parameters_schema": {
                            "type": "object",
                            "properties": {
                                "count": {"type": "number", "minimum": 2, "maximum": 8},
                                "duration_s": {"type": "number", "minimum": 1.0, "maximum": 10.0},
                            },
                        },
                        "available": True,
                        "effects": ["physical_motion"],
                        "safety_class": "physical_motion",
                        "requires_confirmation": False,
                    },
                    {
                        "skill_id": "shake_no",
                        "version": "1.0.0",
                        "description": "Visible repeated bounded head yaw motion for no/decline.",
                        "parameters_schema": {
                            "type": "object",
                            "properties": {
                                "count": {"type": "number", "minimum": 2, "maximum": 8},
                                "duration_s": {"type": "number", "minimum": 1.0, "maximum": 10.0},
                            },
                        },
                        "available": True,
                        "effects": ["physical_motion"],
                        "safety_class": "physical_motion",
                        "requires_confirmation": False,
                    },
                    {
                        "skill_id": "walk_forward",
                        "version": "1.0.0",
                        "description": "Walk forward a short distance at a safe speed.",
                        "parameters_schema": {
                            "type": "object",
                            "properties": {
                                "duration_s": {"type": "number", "minimum": 0.1, "maximum": 5.0},
                                "speed": {"type": "number", "minimum": 0.0, "maximum": 0.2},
                            },
                            "required": ["duration_s"],
                        },
                        "available": True,
                        "requires_confirmation": True,
                        "body_lane": "locomotion",
                        "can_run_parallel": True,
                        "exclusive_group": "soridormi.base_motion",
                        "resource_claims": ["base_motion", "balance_control"],
                    },
                    {
                        "skill_id": "blink_eyes",
                        "version": "1.0.0",
                        "description": "Blink the simulated social eyes.",
                        "parameters_schema": {
                            "type": "object",
                            "properties": {
                                "count": {"type": "number", "minimum": 1, "maximum": 6, "default": 2},
                            },
                        },
                        "available": True,
                        "effects": ["visual_expression"],
                        "safety_class": "low_risk_action",
                        "requires_confirmation": False,
                        "body_lane": "subtle_expression",
                        "can_run_parallel": True,
                        "exclusive_group": "soridormi.eye_expression",
                        "resource_claims": ["eye_expression"],
                    }
                ],
            }
        )


class _SafetyLockedInvoker:
    def __init__(self) -> None:
        self.calls = 0

    async def invoke(self, tool_name: str, arguments: dict, *, context=None):
        del arguments, context
        self.calls += 1
        if tool_name != "soridormi.skill.list":
            raise AssertionError(tool_name)
        return _Outcome(
            output={
                "mode": "sim",
                "skills": [
                    {
                        "skill_id": "calibrate_floor",
                        "version": "1.0.0",
                        "description": "Run a guarded calibration workflow.",
                        "parameters_schema": {"type": "object", "properties": {}},
                        "available": True,
                        "effects": ["commissioning_no_motion"],
                        "safety_class": "guarded_operation",
                        "requires_confirmation": True,
                        "prompt_tier": "common",
                    }
                ],
            }
        )


class _SequenceInvoker:
    def __init__(self, outputs: list[dict]) -> None:
        self.outputs = list(outputs)
        self.calls = 0

    async def invoke(self, tool_name: str, arguments: dict, *, context=None):
        del arguments, context
        if tool_name != "soridormi.skill.list":
            raise AssertionError(tool_name)
        index = min(self.calls, len(self.outputs) - 1)
        self.calls += 1
        return _Outcome(output=self.outputs[index])


def _registry() -> CapabilityRegistry:
    return CapabilityRegistry.from_bundles(
        [
            CapabilityBundle(
                source="soridormi-test",
                agents=[
                    AgentManifest(
                        agent_id="soridormi.skill",
                        tags=["soridormi", "skill"],
                        tools=[
                            ToolCapability(
                                name="soridormi.skill.list",
                                agent_id="soridormi.skill",
                                description="List named robot skills.",
                                effects=["read_only"],
                                safety_class="safe_read",
                            )
                        ],
                    )
                ],
            )
        ]
    )


def _registry_with_planning_tool() -> CapabilityRegistry:
    return CapabilityRegistry.from_bundles(
        [
            CapabilityBundle(
                source="soridormi-test",
                agents=[
                    AgentManifest(
                        agent_id="soridormi.skill",
                        tags=["soridormi", "skill"],
                        tools=[
                            ToolCapability(
                                name="soridormi.skill.list",
                                agent_id="soridormi.skill",
                                description="List named robot skills.",
                                effects=["read_only"],
                                safety_class="safe_read",
                            )
                        ],
                    ),
                    AgentManifest(
                        agent_id="soridormi.motion",
                        tags=["soridormi", "motion", "robot"],
                        tools=[
                            ToolCapability(
                                name="soridormi.motion.create_plan",
                                agent_id="soridormi.motion",
                                description=(
                                    "Create a motion plan to walk forward at a requested "
                                    "speed for a requested duration."
                                ),
                                effects=["planning_only", "creates_plan"],
                                safety_class="planning_only",
                            )
                        ],
                    ),
                ],
            )
        ]
    )


class CapabilityCatalogServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_permissions_and_limits_survive_planner_and_social_projections(self) -> None:
        from agent.app.planner_context import auxiliary_social_capability_payloads, fast_capability_payload
        from agent.app.planner_prompt import (
            fast_advance_semantic_capability_projection,
            fast_advance_streaming_capability_prompt_projection,
        )

        detail = "Bounded orientation. " * 10 + "The target can become unavailable."
        limits = {"preconditions": ["stable_balance"], "fallback": "hold",
                  "locomotion_envelope": {"max_abs_head_yaw_rad_during_locomotion": 0.18}}
        offer = {
            "skill_id": "orient", "description": detail, "when_not_to_use": "No continuous tracking.",
            "when_to_use": detail,
            "parameters_schema": {"type": "object", "properties": {}},
            "can_run_parallel": True, "resource_claims": ["body.head_pose"],
            "exclusive_group": "orientation", "execution_constraints": limits,
            "metadata": {"behavior_domains": ["social_attention", "orientation"]},
            "notes": "provider-internal information",
        }
        catalog = CapabilityCatalog(_registry(), live_invoker=_SequenceInvoker([{"skills": [offer]}]))
        item = await catalog.get_capability("soridormi.orient")
        assert item is not None
        payload = [fast_capability_payload(item)]
        streamed, = fast_advance_streaming_capability_prompt_projection(payload)
        returning, = fast_advance_semantic_capability_projection(payload)
        social, = auxiliary_social_capability_payloads([item])
        for entry in (streamed, returning, social):
            self.assertEqual(entry["description"], detail)
            self.assertEqual(entry["execution_constraints"], limits)
            self.assertEqual(entry["exclusive_group"], "orientation")
            self.assertEqual(entry.get("hints", entry)["when_not_to_use"], offer["when_not_to_use"])
            self.assertEqual(str(entry).count(detail), 1)
            self.assertNotIn("provider-internal", str(entry))


    async def test_concurrent_readers_wait_for_complete_provider_snapshot(self) -> None:
        for fail in (False, True):
            with self.subTest(provider_failure=fail):
                started, release = asyncio.Event(), asyncio.Event()

                class DelayedInvoker(_Invoker):
                    async def invoke(self, *args, **kwargs):
                        started.set()
                        await release.wait()
                        outcome = await super().invoke(*args, **kwargs)
                        if fail:
                            return _Outcome(status="error", error="provider unavailable")
                        return outcome

                invoker = DelayedInvoker()
                catalog = CapabilityCatalog(_registry(), live_invoker=invoker)
                first = asyncio.create_task(catalog.snapshot())
                await started.wait()
                readers = [asyncio.create_task(catalog.snapshot()) for _ in range(3)]
                await asyncio.sleep(0)
                premature = [reader.done() for reader in readers]
                release.set()
                snapshots = await asyncio.gather(first, *readers)
                self.assertEqual(premature, [False] * 3)
                self.assertEqual(invoker.calls, 1)
                self.assertTrue(all(item == snapshots[0] for item in snapshots))
                if fail:
                    self.assertIn("provider unavailable", snapshots[0]["live_refresh_error"])
                else:
                    self.assertIn("soridormi.walk_forward", {
                        item["capability_id"] for item in snapshots[0]["capabilities"]
                    })

    async def test_cancelled_refresh_does_not_mark_absent_catalog_fresh(self) -> None:
        started = asyncio.Event()

        class CancelledInvoker(_Invoker):
            async def invoke(self, *args, **kwargs):
                if not started.is_set():
                    started.set()
                    await asyncio.Event().wait()
                return await super().invoke(*args, **kwargs)

        catalog = CapabilityCatalog(_registry(), live_invoker=CancelledInvoker())
        first = asyncio.create_task(catalog.snapshot())
        await started.wait()
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        snapshot = await catalog.snapshot()
        self.assertIn("soridormi.walk_forward", {
            item["capability_id"] for item in snapshot["capabilities"]
        })

    async def test_live_catalog_refresh_is_atomic_and_matches_nested_contracts(self) -> None:
        invoker = _SequenceInvoker(
            [
                {
                    "mode": "sim",
                    "skills": [
                        {
                            "skill_id": "nested_wave",
                            "description": "Wave using the provider contract.",
                            "input_schema": {
                                "type": "object",
                                "properties": {"count": {"type": "integer"}},
                            },
                            "effects": ["visual_expression"],
                            "safety_class": "low_risk_action",
                            "availability": {"available": True},
                            "confirmation": {"required": False},
                            "execution": {
                                "can_run_parallel": False,
                                "exclusive_group": "arm_expression",
                                "resource_claims": ["arm_expression"],
                                "execution_constraints": {"max_count": 3},
                            },
                        }
                    ],
                },
                {
                    "mode": "sim",
                    "skills": [
                        {"skill_id": "nested_wave", "available": True},
                        {"skill_id": "nested_wave", "available": True},
                    ],
                },
            ]
        )
        catalog = CapabilityCatalog(_registry(), live_invoker=invoker)

        first = await catalog.snapshot(refresh=True)
        first_version = first["catalog_version"]
        wave = next(
            item
            for item in first["capabilities"]
            if item["capability_id"] == "soridormi.nested_wave"
        )
        self.assertTrue(wave["available"])
        self.assertFalse(wave["can_run_parallel"])
        self.assertEqual(wave["exclusive_group"], "arm_expression")
        self.assertEqual(wave["resource_claims"], ["arm_expression"])
        self.assertEqual(
            wave["execution_constraints"],
            {"max_count": 3},
        )

        second = await catalog.snapshot(refresh=True)
        self.assertEqual(second["catalog_version"], first_version)
        self.assertEqual(second["capabilities"], first["capabilities"])
        self.assertIn("duplicate Soridormi wire skill_id", second["live_refresh_error"])
    async def test_live_named_skill_preserves_provider_neutral_resource_scope(self) -> None:
        invoker = _SequenceInvoker(
            [
                {
                    "mode": "sim",
                    "skills": [
                        {
                            "skill_id": "acquire_and_deliver_resource",
                            "description": "Acquire and deliver a described physical object.",
                            "parameters_schema": {
                                "type": "object",
                                "properties": {"resource": {"type": "object"}},
                            },
                            "available": True,
                            "effects": ["physical_motion", "resource_delivery"],
                            "safety_class": "physical_motion",
                            "requires_confirmation": True,
                            "metadata": {
                                "semantic_scope": {
                                    "responsibility_type": "acquire_and_deliver_resource",
                                    "resource_kinds": ["physical_object"],
                                    "delivery_modes": ["physical_handover"],
                                },
                                "resource_contract": {
                                    "result_field": "resource_outcome"
                                },
                                "argument_realization": {
                                    "resource": {
                                        "source_entity_type": "resource",
                                        "planner_owned": True,
                                        "arguments": ["resource"],
                                        "minimum_arguments": 1,
                                        "contract": "Preserve the canonical resource object.",
                                    }
                                },
                            },
                        }
                    ],
                }
            ]
        )
        catalog = CapabilityCatalog(_registry(), live_invoker=invoker)

        capability = await catalog.get_capability(
            "soridormi.acquire_and_deliver_resource",
            refresh=True,
        )

        self.assertIsNotNone(capability)
        assert capability is not None
        self.assertEqual(
            capability.hints["semantic_scope"]["responsibility_type"],
            "acquire_and_deliver_resource",
        )
        self.assertEqual(
            capability.metadata["resource_contract"]["result_field"],
            "resource_outcome",
        )
        self.assertEqual(
            capability.hints["argument_realization"]["resource"]["arguments"],
            ["resource"],
        )
        self.assertNotIn("provider_id", capability.hints["semantic_scope"])

    async def test_planner_never_sees_body_frame_look_target_coordinates(self) -> None:
        invoker = _SequenceInvoker(
            [
                {
                    "mode": "sim",
                    "skills": [
                        {
                            "skill_id": "look_at_person",
                            "description": "Look at a described person.",
                            "parameters_schema": {
                                "type": "object",
                                "properties": {
                                    "target_ref": {"type": "string"},
                                    "target_yaw_rad": {"type": "number"},
                                    "target_pitch_rad": {"type": "number"},
                                    "duration_s": {"type": "number"},
                                },
                                "required": ["target_ref", "target_pitch_rad"],
                            },
                            "available": True,
                            "requires_confirmation": False,
                        }
                    ],
                }
            ]
        )
        catalog = CapabilityCatalog(_registry(), live_invoker=invoker)

        capability = await catalog.get_capability(
            "soridormi.look_at_person",
            refresh=True,
        )

        assert capability is not None
        self.assertEqual(
            set(capability.input_schema["properties"]), {"target_ref", "duration_s"}
        )
        self.assertEqual(capability.input_schema["required"], ["target_ref"])

    async def test_live_named_skill_rejects_argument_realization_for_unknown_argument(self) -> None:
        invoker = _SequenceInvoker(
            [
                {
                    "mode": "sim",
                    "skills": [
                        {
                            "skill_id": "walk_velocity",
                            "parameters_schema": {
                                "type": "object",
                                "properties": {"vx_mps": {"type": "number"}},
                            },
                            "available": True,
                            "metadata": {
                                "argument_realization": {
                                    "speed": {
                                        "source_entity_type": "speed",
                                        "planner_owned": True,
                                        "arguments": ["missing_speed"],
                                        "minimum_arguments": 1,
                                        "contract": "Map speed.",
                                    }
                                }
                            },
                        }
                    ],
                }
            ]
        )
        catalog = CapabilityCatalog(_registry(), live_invoker=invoker)

        snapshot = await catalog.snapshot(refresh=True)

        self.assertIn("names unknown arguments", snapshot["live_refresh_error"])
        self.assertFalse(
            any(
                item["capability_id"] == "soridormi.walk_velocity"
                for item in snapshot["capabilities"]
            )
        )

    async def test_refreshes_live_named_skills_without_routing_from_query_text(self) -> None:
        invoker = _Invoker()
        catalog = CapabilityCatalog(_registry(), live_invoker=invoker)

        result = await catalog.search(
            "move forward slowly for one second",
            language="en",
            limit=32,
        )
        self.assertTrue(
            any(
                match.capability_id == "soridormi.walk_forward"
                and match.interaction_executable
                and match.invocation_kind == "named_skill"
                for match in result.matches
            )
        )
        self.assertEqual(invoker.calls, 1)

    async def test_prompt_tiers_mark_common_skills_for_fast_user_meaning_interpreter(self) -> None:
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        common = await catalog.prompt_entries(scope="common")
        all_entries = await catalog.prompt_entries(scope="all")
        snapshot = await catalog.snapshot()

        common_ids = {item.capability_id for item in common}
        all_ids = {item.capability_id for item in all_entries}

        self.assertIn("soridormi.blink_eyes", common_ids)
        self.assertIn("soridormi.walk_forward", common_ids)
        self.assertIn("soridormi.skill.list", all_ids)
        self.assertNotIn("soridormi.skill.list", common_ids)
        blink = next(
            item
            for item in snapshot["capabilities"]
            if item["capability_id"] == "soridormi.blink_eyes"
        )
        self.assertEqual(blink["prompt_tier"], "common")
        self.assertFalse(blink["prompt_tier_locked"])
        self.assertEqual(blink["prompt_tier_source"], "preset")
        self.assertEqual(blink["hints"]["execution_lane"], "activity")
        self.assertEqual(blink["hints"]["body_lane"], "subtle_expression")
        self.assertTrue(blink["parallel_metadata_declared"])
        self.assertEqual(blink["exclusive_group"], "soridormi.eye_expression")
        self.assertEqual(blink["resource_claims"], ["eye_expression"])
        walk = next(
            item
            for item in snapshot["capabilities"]
            if item["capability_id"] == "soridormi.walk_forward"
        )
        self.assertEqual(walk["hints"]["body_lane"], "locomotion")
        self.assertEqual(walk["exclusive_group"], "soridormi.base_motion")
        self.assertEqual(
            walk["resource_claims"],
            ["base_motion", "balance_control"],
        )

    async def test_prompt_tiers_are_loaded_from_preset_data(self) -> None:
        catalog = CapabilityCatalog(
            _registry(),
            live_invoker=_Invoker(),
            prompt_tier_preset={
                "prompt_tiers": {
                    "soridormi.blink_eyes": {
                        "prompt_tier": "common",
                        "reason": "test preset only promotes blink",
                    }
                }
            },
        )

        common = await catalog.prompt_entries(scope="common")
        common_ids = {item.capability_id for item in common}
        blink = next(item for item in common if item.capability_id == "soridormi.blink_eyes")

        self.assertIn("soridormi.blink_eyes", common_ids)
        self.assertNotIn("soridormi.walk_forward", common_ids)
        self.assertEqual(blink.prompt_tier_source, "preset")
        self.assertEqual(blink.prompt_tier_reason, "test preset only promotes blink")

    async def test_prompt_tier_overrides_can_change_unlocked_entries(self) -> None:
        catalog = CapabilityCatalog(
            _registry(),
            live_invoker=_Invoker(),
            prompt_tier_overrides={
                "prompt_tiers": {
                    "soridormi.walk_forward": {
                        "prompt_tier": "rare",
                        "source": "experience",
                        "reason": "recent usage below common threshold",
                    },
                    "soridormi.skill.list": {
                        "prompt_tier": "common",
                        "source": "experience",
                        "reason": "used often in diagnostics",
                    },
                }
            },
        )

        common = await catalog.prompt_entries(scope="common")
        snapshot = await catalog.snapshot()
        common_ids = {item.capability_id for item in common}
        walk = next(
            item
            for item in snapshot["capabilities"]
            if item["capability_id"] == "soridormi.walk_forward"
        )
        skill_list = next(
            item
            for item in snapshot["capabilities"]
            if item["capability_id"] == "soridormi.skill.list"
        )

        self.assertNotIn("soridormi.walk_forward", common_ids)
        self.assertIn("soridormi.skill.list", common_ids)
        self.assertEqual(walk["prompt_tier"], "rare")
        self.assertEqual(walk["prompt_tier_source"], "experience")
        self.assertEqual(skill_list["prompt_tier"], "common")
        self.assertFalse(skill_list["prompt_tier_locked"])

    async def test_safety_locked_prompt_tier_cannot_be_promoted_to_fast_common(self) -> None:
        catalog = CapabilityCatalog(
            _registry(),
            live_invoker=_SafetyLockedInvoker(),
            prompt_tier_overrides={
                "prompt_tiers": {
                    "soridormi.calibrate_floor": {
                        "prompt_tier": "common",
                        "source": "experience",
                    }
                }
            },
        )

        common = await catalog.prompt_entries(scope="common")
        snapshot = await catalog.snapshot()
        common_ids = {item.capability_id for item in common}
        calibrate = next(
            item
            for item in snapshot["capabilities"]
            if item["capability_id"] == "soridormi.calibrate_floor"
        )

        self.assertNotIn("soridormi.calibrate_floor", common_ids)
        self.assertEqual(calibrate["prompt_tier"], "rare")
        self.assertTrue(calibrate["prompt_tier_locked"])
        self.assertEqual(calibrate["prompt_tier_source"], "safety_lock")
        self.assertIn("safety-sensitive", calibrate["prompt_tier_reason"])

    async def test_chromie_speak_is_common_and_executable_for_user_meaning_interpreter_tasks(self) -> None:
        registry = CapabilityRegistry.from_bundles([chromie_capability_bundle()])
        catalog = CapabilityCatalog(registry, live_invoker=None)

        common = await catalog.prompt_entries(scope="common")
        speak = next(item for item in common if item.capability_id == "chromie.speak")

        self.assertEqual(speak.prompt_tier, "common")
        self.assertTrue(speak.interaction_executable)

    async def test_weather_lookup_tool_is_common_user_meaning_interpreter_visible_tool(self) -> None:
        registry = CapabilityRegistry.from_bundles([chromie_capability_bundle()])
        catalog = CapabilityCatalog(registry, live_invoker=None)

        common = await catalog.prompt_entries(scope="common")
        weather = next(item for item in common if item.capability_id == "chromie.weather.lookup")
        self.assertEqual(weather.agent_id, "chromie.weather")
        self.assertEqual(weather.safety_class, "safe_read")
        self.assertFalse(weather.requires_confirmation)
        self.assertFalse(weather.prompt_tier_locked)
        self.assertTrue(weather.interaction_executable)
        self.assertIn("weather_lookup", weather.effects)
        self.assertIn("location", weather.input_schema.get("required", []))
        self.assertIn("tool", weather.tags)
        self.assertEqual(weather.prompt_tier, "common")
        self.assertEqual(weather.hints.get("tool_name"), "weather")
        from agent.app.planner_context import fast_capability_payload
        from agent.app.planner_prompt import (
            fast_advance_semantic_capability_projection,
            fast_advance_streaming_capability_prompt_projection,
        )

        for project in (fast_advance_streaming_capability_prompt_projection,
                        fast_advance_semantic_capability_projection):
            entry, = project([fast_capability_payload(weather)])
            fields = entry.get("hints", entry)["semantic_scope"]["measurements_by_scope"]
            self.assertIn("wind_speed_kmh", fields["current"])
            self.assertNotIn("wind_speed_kmh", fields["period"])
            self.assertIn("precipitation_probability_max", fields["period"])
            self.assertNotIn("humidity", str(fields))
            schema = registry.get_tool(weather.capability_id).output_schema["properties"]
            self.assertLessEqual(set(fields["current"] + fields["day"]), set(schema))
            self.assertLessEqual(set(fields["period"]), set(schema["forecast_period"]["properties"]))
        self.assertTrue(weather.idempotent)
        self.assertTrue(weather.side_effect_free)

    async def test_local_clock_is_a_common_safe_read(self) -> None:
        # Owner 2026-10-15: time questions are everyday; a clock missing from the first
        # Planner pass cost an ability-search pass and the Planner deadline (live 2026-10-16).
        registry = CapabilityRegistry.from_bundles([chromie_capability_bundle()])
        catalog = CapabilityCatalog(registry, live_invoker=None)

        common = await catalog.prompt_entries(scope="common")
        self.assertIn(
            "chromie.clock.local",
            {item.capability_id for item in common},
        )
        indexed = await catalog.prompt_entries(scope="index")
        clock = next(item for item in indexed if item.capability_id == "chromie.clock.local")
        self.assertEqual(clock.agent_id, "chromie.clock")
        self.assertEqual(clock.safety_class, "safe_read")
        self.assertTrue(clock.interaction_executable)
        self.assertEqual(clock.prompt_tier, "common")
        self.assertEqual(clock.input_schema.get("required"), [])
        self.assertEqual(clock.input_schema.get("additionalProperties"), False)
        self.assertIn("clock_lookup", clock.effects)
        self.assertEqual(clock.hints.get("tool_name"), "local_clock")
        self.assertEqual(
            clock.hints["semantic_scope"]["fixed_temporal_scope"],
            {
                "entity_types": ["time", "time_frame", "temporal_scope"],
                "values": ["now"],
            },
        )

    async def test_verified_memory_read_is_a_tool_not_a_memory_write_route(self) -> None:
        registry = CapabilityRegistry.from_bundles([chromie_capability_bundle()])
        catalog = CapabilityCatalog(registry, live_invoker=None)

        common = await catalog.prompt_entries(scope="common")
        retrieval = next(
            item
            for item in common
            if item.capability_id == "chromie.memory.retrieve_verified_tool_result"
        )
        self.assertEqual(retrieval.agent_id, "chromie.memory")
        self.assertEqual(retrieval.safety_class, "safe_read")
        self.assertIn("read_only", retrieval.effects)
        self.assertNotIn("memory_write", retrieval.effects)

    async def test_declared_memory_write_remains_explicit_effect_metadata(self) -> None:
        registry = CapabilityRegistry.from_bundles(
            [
                CapabilityBundle(
                    source="memory-write-test",
                    agents=[
                        AgentManifest(
                            agent_id="chromie.preference-memory",
                            tools=[
                                ToolCapability(
                                    name="chromie.preference-memory.remember",
                                    agent_id="chromie.preference-memory",
                                    effects=["memory_write"],
                                    safety_class="low_risk_action",
                                )
                            ],
                        )
                    ],
                )
            ]
        )
        catalog = CapabilityCatalog(registry, live_invoker=None)

        snapshot = await catalog.snapshot()
        writer = next(
            item
            for item in snapshot["capabilities"]
            if item["capability_id"] == "chromie.preference-memory.remember"
        )

        self.assertIn("memory_write", writer["effects"])
        self.assertNotIn("route", writer)

    async def test_chinese_weather_query_receives_catalog_without_host_match(self) -> None:
        registry = CapabilityRegistry.from_bundles([chromie_capability_bundle()])
        catalog = CapabilityCatalog(registry, live_invoker=None)

        result = await catalog.search("今天重庆天气怎么样？", language="zh-CN", limit=32)
        weather = next(
            item for item in result.matches
            if item.capability_id == "chromie.weather.lookup"
        )
        self.assertEqual(weather.score, 0.0)
        self.assertTrue(weather.can_run_parallel)
        self.assertTrue(weather.parallel_metadata_declared)

    async def test_live_skill_confirmation_is_the_provider_declaration(self) -> None:
        # The Agent plans with the same confirmation authority Runtime enforces.
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        result = await catalog.search(
            "Please perform a nodding gesture two times.",
            language="en",
            limit=32,
            prefer_interaction_executable=True,
        )
        nod = next(
            item for item in result.matches
            if item.capability_id == "soridormi.nod_yes"
        )
        self.assertFalse(nod.requires_confirmation)

    async def test_chinese_head_shake_query_returns_live_skill_context_without_rule_match(self) -> None:
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        result = await catalog.search(
            "你能摇头吗",
            language="zh-CN",
            limit=32,
            prefer_interaction_executable=True,
        )
        self.assertTrue(
            any(
                match.capability_id == "soridormi.shake_no"
                and match.interaction_executable
                for match in result.matches
            )
        )

    async def test_chinese_blink_query_returns_context_without_host_rule_match(self) -> None:
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        result = await catalog.search(
            "眨两小眼睛。",
            language="zh-CN",
            limit=32,
            prefer_interaction_executable=True,
        )
        self.assertTrue(
            any(
                match.capability_id == "soridormi.blink_eyes"
                and match.interaction_executable
                and not match.requires_confirmation
                for match in result.matches
            )
        )

    async def test_query_words_do_not_score_or_route_catalog_entries(self) -> None:
        catalog = CapabilityCatalog(
            _registry_with_planning_tool(),
            live_invoker=_Invoker(),
        )

        result = await catalog.search(
            "Walk forward at 0.15 speed for 5 seconds.",
            language="en",
            limit=32,
            prefer_interaction_executable=True,
        )
        self.assertTrue(all(match.score == 0.0 for match in result.matches))
        self.assertTrue(
            any(
                match.capability_id == "soridormi.walk_forward"
                and match.interaction_executable
                for match in result.matches
            )
        )
        self.assertTrue(
            any(
                match.capability_id == "soridormi.motion.create_plan"
                and not match.interaction_executable
                for match in result.matches
            )
        )

    async def test_inventory_question_still_returns_catalog_context(self) -> None:
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        result = await catalog.search("What can you do?", language="en")
        self.assertTrue(result.matches)
        self.assertTrue(any(match.interaction_executable for match in result.matches))

    async def test_identity_question_apostrophe_s_does_not_match_duration_schema(self) -> None:
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        result = await catalog.search("Who are you? What's your name?", language="en")
        self.assertFalse(any(match.score >= 0.10 for match in result.matches))

    async def test_context_distinguishes_executable_from_planning_only(self) -> None:
        catalog = CapabilityCatalog(_registry(), live_invoker=_Invoker())

        context = await catalog.llm_context(text="walk forward", language="en")

        self.assertIn("soridormi.walk_forward", context)
        self.assertIn("interaction-executable", context)
        self.assertIn("never invent capabilities", context.lower())

    async def test_behavior_domain_preset_classifies_social_attention_skills(self) -> None:
        catalog = CapabilityCatalog(
            _registry(),
            live_invoker=_Invoker(),
        )

        snapshot = await catalog.snapshot()
        by_id = {item["capability_id"]: item for item in snapshot["capabilities"]}

        self.assertIn(
            "social_attention",
            by_id["soridormi.blink_eyes"]["behavior_domains"],
        )
        self.assertIn(
            "social_attention",
            by_id["soridormi.nod_yes"]["behavior_domains"],
        )
        self.assertNotIn(
            "social_attention",
            by_id["soridormi.walk_forward"]["behavior_domains"],
        )



class ManifestBooleanHintTests(unittest.TestCase):
    def test_unknown_safety_hint_fails_closed_with_an_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "safety_sensitive must be a boolean"):
            CapabilityCatalog._manifest_flag(
                {"safety_sensitive": "required"}, "safety_sensitive", "robot.arm"
            )
        with self.assertRaisesRegex(ValueError, "prompt_tier_locked must be a boolean"):
            CapabilityCatalog._prompt_tier_lock_flag({"prompt_tier_locked": "locked"})

    def test_manifest_hints_use_the_shared_boolean_vocabulary(self) -> None:
        self.assertTrue(
            CapabilityCatalog._prompt_tier_lock_flag({"safety_sensitive": "yes"})
        )
        self.assertFalse(CapabilityCatalog._prompt_tier_lock_flag({}))
        self.assertFalse(
            CapabilityCatalog._manifest_flag(
                {"interaction_executable": ""}, "interaction_executable", "x"
            )
        )


if __name__ == "__main__":
    unittest.main()
