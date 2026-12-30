from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from pydantic import BaseModel, ConfigDict, Field

from scripts.interaction_text_mujoco_check import (
    INTERNAL_SPEECH_PATTERNS,
    _apply_soridormi_skill_timeout,
    _retained_capability_contracts,
    _configure_environment,
    _endpoint_source_revision,
    _planner_communication_already_scheduled,
    build_parser,
    build_debug_summary,
    collect_run_provenance,
    dispatch_initial_reflex,
    is_optional_social_decoration_result,
    parse_expected_arg,
    record_execution_bindings,
    print_result_summary,
    run_check,
    run_check_sequence,
    required_speech_delivery_errors,
    safe_idle_errors,
    should_require_tts_speech,
    validate_contract,
    validate_speech_contract,
    wait_for_provider_started,
    wait_for_session_done,
)
from shared.chromie_contracts.interaction import CapabilityResult, InteractionResponse
from shared.chromie_contracts.reflex import ReflexFilter


@pytest.mark.parametrize("continue_after_failure", [False, True])
@pytest.mark.parametrize("raises", [False, True])
def test_episode_retains_failure_and_attempts_later_turn_only_when_requested(
    tmp_path, continue_after_failure, raises,
):
    host = object()
    failed = {"ok": False, "errors": ["first turn failed"]}
    passed = {"ok": True, "errors": []}
    check = AsyncMock(side_effect=[RuntimeError("first turn failed") if raises else failed, passed])
    shutdown = AsyncMock()
    args = [argparse.Namespace(text=text, evidence_dir=tmp_path / text) for text in ("first", "second")]
    with (
        patch("orchestrator.orchestrator.VoiceAssistant", return_value=host),
        patch("scripts.interaction_text_mujoco_check._configure_environment"),
        patch("scripts.interaction_text_mujoco_check.run_check", check),
        patch("scripts.interaction_text_mujoco_check.shutdown_voice_assistant", shutdown),
        patch("scripts.interaction_text_mujoco_check.playback_transport_for",
              return_value=SimpleNamespace(close_output_stream=AsyncMock())),
    ):
        run = run_check_sequence(args, evidence_dir=tmp_path, continue_after_failure=continue_after_failure)
        if raises and not continue_after_failure:
            with pytest.raises(RuntimeError, match="first turn failed"):
                asyncio.run(run)
        else:
            summaries = asyncio.run(run)
            assert not summaries[0]["ok"]
            assert "first turn failed" in summaries[0]["errors"][0]
            assert summaries[1:] == ([passed] if continue_after_failure else [])
            if raises:
                retained = json.loads((tmp_path / "first" / "summary.json").read_text())
                assert retained == summaries[0]
                assert retained["harness_failure"]["failure_class"] == "RuntimeError"
    assert check.await_count == (2 if continue_after_failure else 1)
    assert all(call.kwargs["assistant"] is host for call in check.await_args_list)
    shutdown.assert_awaited_once()


def test_diagnostic_episode_does_not_swallow_outer_cancellation(tmp_path):
    check = AsyncMock(side_effect=asyncio.CancelledError)
    shutdown = AsyncMock()
    with (
        patch("orchestrator.orchestrator.VoiceAssistant", return_value=object()),
        patch("scripts.interaction_text_mujoco_check._configure_environment"),
        patch("scripts.interaction_text_mujoco_check.run_check", check),
        patch("scripts.interaction_text_mujoco_check.shutdown_voice_assistant", shutdown),
        patch("scripts.interaction_text_mujoco_check.playback_transport_for",
              return_value=SimpleNamespace(close_output_stream=AsyncMock())),
        pytest.raises(asyncio.CancelledError),
    ):
        asyncio.run(run_check_sequence(
            [argparse.Namespace(), argparse.Namespace()], evidence_dir=tmp_path,
            continue_after_failure=True,
        ))
    assert check.await_count == 1
    shutdown.assert_awaited_once()


def test_abandoned_session_is_a_failure_without_waiting_for_the_normal_completion_deadline():
    host = SimpleNamespace(sessions=SimpleNamespace(state={"failed": {
        "interrupted": True, "llm_done": True, "done_logged": False,
        "scheduled_tts": 7, "played_tts": 5, "pending_social_tasks": 0,
        "workflow_report": {"termination_state": "abandoned"},
    }}))

    async def check():
        await asyncio.wait_for(wait_for_session_done(host, "failed", timeout_s=600), 0.1)

    with pytest.raises(RuntimeError, match="interrupted before completion"):
        asyncio.run(check())


def test_optional_social_decoration_result_requires_complete_trust_tuple() -> None:
    result = CapabilityResult(
        request_id="optional-blink",
        capability_id="soridormi.blink_eyes",
        status="refused",
        provider_id="soridormi.mcp",
        reason_code="coordination_not_started",
        metadata={
            "execution_role": "social_decoration",
            "source": "social_cognition_auxiliary_activity",
            "auxiliary_plan_activity": True,
            "semantic_owner": "social_cognition",
            "source_goal_ids": [],
        },
    )

    assert is_optional_social_decoration_result(result) is True
    assert is_optional_social_decoration_result(
        result.model_copy(
            update={"metadata": {**result.metadata, "source_goal_ids": ["goal-required"]}}
        )
    ) is False


@pytest.mark.parametrize("preview", [True, False])
@pytest.mark.parametrize("owns_assistant", [True, False])
@pytest.mark.parametrize("sources,status_change", [
    ([], {}),
    (["soridormi"], {"mode": "physical"}),
    (["soridormi"], {"mode": None}),
    (["soridormi"], {"safe_idle": False}),
    (["soridormi"], {"active_task": "existing-task"}),
    (["soridormi"], {"fallen": True}),
    (["soridormi"], {"emergency_stop": True}),
])
def test_failed_preflight_retains_evidence_without_entering_turn(
    tmp_path, preview, owns_assistant, sources, status_change,
):
    status = {"mode": "sim", "safe_idle": True, "active_task": None,
              "fallen": False, "emergency_stop": False, **status_change}
    args = build_parser().parse_args(["walk forward", "--evidence-dir", str(tmp_path)])
    args.preview_only = preview
    assistant = SimpleNamespace(
        get_http_session=AsyncMock(return_value=object()),
        agent_client=SimpleNamespace(health=AsyncMock(return_value={"capability_sources": sources})),
        interaction_runtime=SimpleNamespace(soridormi_invoker=object()),
        create_session=Mock(side_effect=AssertionError("turn entered after failed preflight")),
    )
    shutdown = AsyncMock()
    with (
        patch("orchestrator.orchestrator.VoiceAssistant", return_value=assistant),
        patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", AsyncMock(return_value=status)),
        patch("scripts.interaction_text_mujoco_check.shutdown_voice_assistant", shutdown),
        patch("scripts.interaction_text_mujoco_check.playback_transport_for", return_value=SimpleNamespace(close_output_stream=Mock())),
    ):
        result = asyncio.run(run_check(
            args, assistant=None if owns_assistant else assistant, configure_environment=False,
        ))
    assistant.create_session.assert_not_called()
    assert shutdown.await_count == int(owns_assistant)
    assert result["ok"] is False
    assert result["harness_failure"]["failure_domain"] == "preflight"
    assert result["errors"]
    assert result["status_before"] == status
    assert result["status_after"] is None
    assert result["cognitive_runtime"] is None
    assert result["execution"] is None
    assert result["sid"] is None
    assert json.loads((tmp_path / "summary.json").read_text()) == result
    assert (tmp_path / "agent_health.json").exists()
    assert (tmp_path / "status_before.json").exists()


def test_execution_preflight_rejects_host_dry_run(tmp_path):
    args = build_parser().parse_args(["check weather", "--evidence-dir", str(tmp_path)])
    args.preview_only = False
    assistant = SimpleNamespace(
        action_dry_run=True,
        get_http_session=AsyncMock(return_value=object()),
        agent_client=SimpleNamespace(
            health=AsyncMock(return_value={"capability_sources": ["soridormi"]})
        ),
        interaction_runtime=SimpleNamespace(soridormi_invoker=object()),
        create_session=Mock(side_effect=AssertionError("dry-run preflight entered turn")),
    )
    status = {
        "mode": "sim",
        "safe_idle": True,
        "active_task": None,
        "fallen": False,
        "emergency_stop": False,
    }
    with patch(
        "scripts.interaction_text_mujoco_check._invoke_soridormi_status",
        AsyncMock(return_value=status),
    ):
        result = asyncio.run(
            run_check(args, assistant=assistant, configure_environment=False)
        )

    assistant.create_session.assert_not_called()
    assert result["ok"] is False
    assert result["harness_failure"]["failure_domain"] == "preflight"
    assert any("ORCH_ACTION_DRY_RUN=false" in error for error in result["errors"])


@pytest.mark.parametrize("preview,mode,allow_non_sim", [
    (True, "sim", False), (False, "sim", False), (False, "physical", True),
])
def test_valid_preflight_reaches_turn_admission(tmp_path, preview, mode, allow_non_sim):
    args = build_parser().parse_args(["walk forward", "--evidence-dir", str(tmp_path)])
    args.preview_only, args.allow_non_sim = preview, allow_non_sim
    assistant = SimpleNamespace(
        get_http_session=AsyncMock(return_value=object()),
        agent_client=SimpleNamespace(health=AsyncMock(return_value={"capability_sources": ["soridormi"]})),
        interaction_runtime=SimpleNamespace(soridormi_invoker=object()),
        create_session=Mock(side_effect=RuntimeError("valid preflight reached admission")),
    )
    status = {"mode": mode, "safe_idle": True, "active_task": None,
              "fallen": False, "emergency_stop": False}
    with patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", AsyncMock(return_value=status)):
        with pytest.raises(RuntimeError, match="valid preflight reached admission"):
            asyncio.run(run_check(args, assistant=assistant, configure_environment=False))
    assistant.create_session.assert_called_once()


@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize("post_state", ["safe", "unsafe", "unavailable"])
def test_admitted_runtime_rejection_retains_final_status_without_dispatch(tmp_path, preview, post_state):
    from orchestrator.runtime.cognitive_gateway import CognitiveGateway
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimeResolution
    from shared.chromie_contracts.core_interpretation import CoreInterpretationResult, CognitiveResponsibilityProposal

    args = build_parser().parse_args(["blink once", "--evidence-dir", str(tmp_path)])
    args.cognitive_runtime, args.preview_only = True, preview
    safe = {"mode": "sim", "safe_idle": True, "active_task": None, "fallen": False, "emergency_stop": False}
    final = {**safe, "safe_idle": post_state != "unsafe", "standing": True}
    gateway = CognitiveGateway()
    assistant = SimpleNamespace(
        get_http_session=AsyncMock(return_value=object()), create_session=Mock(return_value="admitted"),
        build_context=Mock(return_value={}),
        agent_client=SimpleNamespace(
            health=AsyncMock(return_value={"capability_sources": ["soridormi"]}),
            review_attention=AsyncMock(side_effect=lambda _session, request: gateway.attention_fail_open(request, reason="controlled admission")),
            interpret_turn=AsyncMock(return_value=CoreInterpretationResult(
                turn_id="admitted", session_id="admitted", confidence=1.0,
                responsibilities=[CognitiveResponsibilityProposal(local_ref="r-blink", outcome="Blink once.",  confidence=1.0)],
            )),
        ),
        interaction_runtime=SimpleNamespace(soridormi_invoker=object(), confirmation_request_ids=AsyncMock(return_value=[])),
        _cognitive_gateway_adapter=Mock(return_value=gateway), session_log=Mock(),
        _run_cognitive_runtime_pipeline=AsyncMock(return_value=CognitiveRuntimeResolution(
            mode="apply", status="error", fallback_reason="controlled contract rejection")),
        _host_speech_response=Mock(return_value=InteractionResponse(interaction_id="rejected", status="ok")),
        conversation_state=SimpleNamespace(
            record_accepted_user_turn=Mock(), record_user_turn=Mock(), record_interaction_response=Mock(),
            active_goal_snapshots=Mock(return_value=[{"goal": {"goal_id": "goal:open", "responsibility_status": "open"}}]),
            recent_goal_snapshots=Mock(return_value=[{"goal": {"goal_id": "goal:done", "responsibility_status": "satisfied"}}]),
        ),
        sessions=SimpleNamespace(state={"admitted": {}}), cognitive_evidence=None,
        _dispatch_detached_interaction=AsyncMock(),
    )
    probe = AsyncMock(side_effect=[safe, ConnectionError("status unavailable") if post_state == "unavailable" else final])
    with (patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", probe),
          patch("scripts.interaction_text_mujoco_check.record_cognitive_runtime_evidence"),
          patch("scripts.interaction_text_mujoco_check.collect_run_provenance", return_value={})):
        result = asyncio.run(run_check(args, assistant=assistant, configure_environment=False))
    assert result["ok"] is False
    assert result["sid"] == "admitted"
    assert result["cognitive_runtime"]["status"] == "error"
    assert result["final_goal_snapshots"] == [
        {"goal": {"goal_id": "goal:open", "responsibility_status": "open"}},
        {"goal": {"goal_id": "goal:done", "responsibility_status": "satisfied"}},
    ]
    assistant._dispatch_detached_interaction.assert_not_awaited()
    assistant.conversation_state.record_accepted_user_turn.assert_called_once()
    assistant.conversation_state.record_user_turn.assert_called_once()
    assert probe.await_count == (1 if preview else 2)
    assert result["status_after"] == (None if preview or post_state == "unavailable" else final)
    assert json.loads((tmp_path / "summary.json").read_text()) == result
    if not preview and post_state == "unavailable":
        assert (tmp_path / "status_after_error.json").exists()
        assert any("post-run Soridormi status probe failed" in error for error in result["errors"])
    elif not preview:
        assert json.loads((tmp_path / "status_after.json").read_text()) == final
        if post_state == "unsafe":
            assert any("safe_idle" in error for error in result["errors"])


def test_retained_contracts_let_acceptance_read_a_declared_default() -> None:
    """Live 2026-10-24 (ctrl_quiet_nod_zh): the reflex path ("别说话" plus a residual request)
    kept no Capability contracts, so a nod run with its declared default count 2 read as no count."""
    from scripts.outcome_observations import collect_observations

    definition = SimpleNamespace(capability_id="soridormi.nod_yes", version="0.1.0", input_schema={
        "type": "object", "properties": {"count": {"type": "number", "default": 2}}})
    assistant = SimpleNamespace(interaction_runtime=SimpleNamespace(capability_definition=Mock(return_value=definition)))
    response = InteractionResponse(capabilities=[{
        "request_id": "nod", "capability_id": "soridormi.nod_yes", "capability_version": "0.1.0", "args": {}}])
    contracts = _retained_capability_contracts(assistant, response)
    assert contracts["nod"]["input_schema"] == definition.input_schema
    summary = {"interaction_response": response.model_dump(mode="json"), "capability_contracts": contracts,
               "execution": {"results": [{"request_id": "nod", "capability_id": "soridormi.nod_yes",
                                          "capability_version": "0.1.0", "status": "completed"}]}}
    nod = [item for item in collect_observations(summary) if item["capability_id"] == "soridormi.nod_yes"]
    assert nod and nod[0]["args"].get("count") == 2


@pytest.mark.parametrize("version,required,emitted,expected_ok", [
    ("1", [], {}, True),
    ("stale", [], {}, False),
    ("1", ["count"], {}, False),
    ("1", [], {"count": 1}, False),
    ("1", [], {"count": 2}, True),
])
def test_preview_checks_optional_defaults_from_retained_contract(
    tmp_path, version, required, emitted, expected_ok,
):
    from orchestrator.runtime.cognitive_gateway import CognitiveGateway
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimeResolution
    from shared.chromie_contracts.core_interpretation import CoreInterpretationResult, CognitiveResponsibilityProposal

    args = build_parser().parse_args([
        "blink twice", "--preview-only", "--expect-arg", "0:count=2",
        "--evidence-dir", str(tmp_path),
    ])
    response = InteractionResponse(capabilities=[{
        "request_id": "blink-request", "capability_id": "soridormi.blink_eyes",
        "capability_version": "1", "args": dict(emitted),
    }])
    gateway = CognitiveGateway()
    definition = SimpleNamespace(
        capability_id="soridormi.blink_eyes", version=version,
        input_schema={"type": "object", "required": required,
                      "properties": {"count": {"type": "integer", "default": 2}}},
    )
    assistant = SimpleNamespace(
        get_http_session=AsyncMock(return_value=object()), create_session=Mock(return_value="defaults"),
        build_context=Mock(return_value={}),
        agent_client=SimpleNamespace(
            health=AsyncMock(return_value={"capability_sources": ["soridormi"]}),
            review_attention=AsyncMock(side_effect=lambda _session, request: gateway.attention_fail_open(request, reason="controlled admission")),
            interpret_turn=AsyncMock(return_value=CoreInterpretationResult(
                turn_id="defaults", session_id="defaults", confidence=1.0,
                responsibilities=[CognitiveResponsibilityProposal(local_ref="r-blink", outcome="Blink twice.",  confidence=1.0)],
            )),
        ),
        interaction_runtime=SimpleNamespace(
            soridormi_invoker=object(), confirmation_request_ids=AsyncMock(return_value=[]),
            prepare_response=lambda response, **kwargs: response,
            capability_definition=Mock(return_value=definition),
        ),
        _cognitive_gateway_adapter=Mock(return_value=gateway), session_log=Mock(),
        _run_cognitive_runtime_pipeline=AsyncMock(return_value=CognitiveRuntimeResolution(
            mode="apply", status="applied", interaction_response=response,
            metadata={"goal_state_commit_stage": "goal_association"},
        )),
        _metadata_with_turn_envelope=lambda metadata, envelope: metadata,
        _cognitive_resolution_summary=Mock(return_value={}),
        conversation_state=SimpleNamespace(
            record_accepted_user_turn=Mock(), record_user_turn=Mock(), record_interaction_response=Mock(),
            active_goal_snapshots=Mock(return_value=[]), recent_goal_snapshots=Mock(return_value=[]),
        ),
        sessions=SimpleNamespace(state={"defaults": {}}), cognitive_evidence=None,
        _dispatch_detached_interaction=AsyncMock(),
    )
    safe = {"mode": "sim", "safe_idle": True, "active_task": None, "fallen": False, "emergency_stop": False}
    with (
        patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", AsyncMock(return_value=safe)),
        patch("scripts.interaction_text_mujoco_check.record_cognitive_runtime_evidence"),
        patch("scripts.interaction_text_mujoco_check.collect_run_provenance", return_value={}),
    ):
        result = asyncio.run(run_check(args, assistant=assistant, configure_environment=False))
    assert result["ok"] is expected_ok, result["errors"]
    assert result["interaction_response"]["capabilities"][0]["args"] == emitted
    assert result["capability_contracts"]["blink-request"]["input_schema"] == definition.input_schema
    assert response.capabilities[0].args == emitted
    assert json.loads((tmp_path / "summary.json").read_text()) == result
    assistant._dispatch_detached_interaction.assert_not_awaited()


@pytest.mark.parametrize("already_delivered", [True, False])
@pytest.mark.asyncio
async def test_live_check_consumes_social_delivery_without_replaying_it(
    tmp_path, already_delivered,
):
    from orchestrator.runtime.builtin_capability_providers import MockCapabilityProvider
    from orchestrator.runtime.cognitive_gateway import CognitiveGateway
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimeResolution
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.core_interpretation import CoreInterpretationResult
    from tests.auxiliary_activity_test_support import social_capability_definition as _definition

    ledger = InteractionLedger()
    speak = AsyncMock(return_value={"scheduled": True})
    runtime = InteractionRuntimeCoordinator(speak, interaction_ledger=ledger)
    provider = MockCapabilityProvider("test.social")
    runtime.registry.register(_definition("test.social.wave").model_copy(update={
        "provider_id": provider.provider_id, "output_schema": {"type": "object"},
    }))
    runtime.runtime.register_provider(provider)
    packet = InteractionResponse(
        interaction_id="social-greeting",
        speech=[{"id": "greeting", "text": "Hello."}],
        capabilities=[{
            "request_id": "wave", "capability_id": "test.social.wave", "args": {"count": 1},
            "idempotency_key": "greeting-wave", "timing": "parallel",
            "metadata": {"source": "social_cognition_auxiliary_activity",
                "semantic_owner": "social_cognition", "execution_role": "social_decoration",
                "auxiliary_plan_activity": True, "source_goal_ids": []},
        }],
        metadata={"social_expression_materialized": True, "session_id": "sid", "turn_id": "sid"},
    )
    gateway = CognitiveGateway()
    assistant = SimpleNamespace(
        get_http_session=AsyncMock(return_value=object()), create_session=Mock(return_value="sid"),
        build_context=Mock(return_value={}),
        agent_client=SimpleNamespace(
            health=AsyncMock(return_value={"capability_sources": ["soridormi"]}),
            review_attention=AsyncMock(side_effect=lambda _session, request: gateway.attention_fail_open(request, reason="controlled admission")),
            interpret_turn=AsyncMock(return_value=CoreInterpretationResult(
                turn_id="sid", session_id="sid", confidence=1.0,
                responsibilities=[{"local_ref": "r1", "outcome": "Return a greeting.",  "confidence": 1.0}],
            )),
        ),
        interaction_runtime=runtime, _cognitive_gateway_adapter=Mock(return_value=gateway),
        session_log=Mock(), _metadata_with_turn_envelope=lambda metadata, envelope: metadata,
        _cognitive_resolution_summary=Mock(return_value={}), cognitive_evidence=None,
        conversation_state=SimpleNamespace(record_accepted_user_turn=Mock(), record_user_turn=Mock(), record_interaction_response=Mock(),
            active_goal_snapshots=Mock(return_value=[]), recent_goal_snapshots=Mock(return_value=[])),
        sessions=SimpleNamespace(state={"sid": {}}), active_cognitive_runtime_tasks={},
        _finish_delivered_social_session=Mock(),
    )

    async def resolve(*args, **kwargs):
        if already_delivered:
            dispatch = await runtime.submit_response(packet, session_id="sid")
            await runtime.wait_dispatch(dispatch)
            packet.metadata["presentation_already_dispatched"] = True
        return CognitiveRuntimeResolution(mode="apply", status="applied", interaction_response=packet,
            metadata={"goal_state_commit_stage": "goal_association"})

    async def dispatch(response, sid, **kwargs):
        submitted = await runtime.submit_response(response, session_id=sid)
        task = asyncio.create_task(runtime.wait_dispatch(submitted))
        assistant.active_cognitive_runtime_tasks[task] = response.interaction_id

    assistant._run_cognitive_runtime_pipeline = resolve
    assistant._dispatch_detached_interaction = AsyncMock(side_effect=dispatch)
    runtime.soridormi_invoker = object()
    status = {"mode": "sim", "safe_idle": True, "active_task": None, "fallen": False, "emergency_stop": False}
    args = build_parser().parse_args(["hello", "--no-require-speech", "--evidence-dir", str(tmp_path)])
    with (
        patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", AsyncMock(return_value=status)),
        patch("scripts.interaction_text_mujoco_check.record_cognitive_runtime_evidence"),
        patch("scripts.interaction_text_mujoco_check.collect_run_provenance", return_value={}),
        patch("scripts.interaction_text_mujoco_check.wait_for_session_done", AsyncMock()),
        patch("scripts.interaction_text_mujoco_check.record_execution_bindings"),
    ):
        result = await run_check(args, assistant=assistant, configure_environment=False)
    assert result["ok"], result["errors"]
    assert assistant._dispatch_detached_interaction.await_count == int(not already_delivered)
    assert speak.await_count == 1
    assert len(provider.calls) == 1
    assert sum(event.event_type == "social_decoration_completed" for event in ledger.events("sid")) == 1
    assert result["execution"] is None if already_delivered else result["execution"]["status"] == "completed"


@pytest.mark.parametrize("already_delivered", [True, False])
@pytest.mark.asyncio
async def test_admitted_user_precedes_social_delivery_without_duplication(
    tmp_path, already_delivered,
):
    from orchestrator.runtime.cognitive_gateway import CognitiveGateway
    from orchestrator.runtime.cognitive_runtime import CognitiveRuntimeResolution
    from orchestrator.runtime.conversation_state import ConversationStateManager
    from orchestrator.runtime.interaction_coordinator import InteractionRuntimeCoordinator
    from orchestrator.runtime.interaction_ledger import InteractionLedger
    from shared.chromie_contracts.core_interpretation import CoreInterpretationResult

    state = ConversationStateManager()
    history_at_core_entry = []
    packet = InteractionResponse(
        interaction_id="social-greeting",
        speech=[{"id": "greeting", "text": "Hello.",
                 "metadata": {"wording_owner": "social_cognition"}}],
        metadata={"session_id": "sid", "turn_id": "sid"},
    )

    async def speak(*args, **kwargs):
        state.record_assistant_turn(
            "sid", "Hello.", metadata={"source": "social_cognition"},
        )
        return {"scheduled": True}

    runtime = InteractionRuntimeCoordinator(speak, interaction_ledger=InteractionLedger())
    runtime.soridormi_invoker = object()
    gateway = CognitiveGateway()

    async def interpret(*args, **kwargs):
        history_at_core_entry.extend(state.get_history())
        assert state.active_goal_snapshots() == []
        assert state.active_task_snapshots() == []
        return CoreInterpretationResult(
            turn_id="sid", session_id="sid", confidence=1.0,
            responsibilities=[{"local_ref": "r1", "outcome": "Return a greeting.",
                                "confidence": 1.0}],
        )

    async def resolve(*args, **kwargs):
        if already_delivered:
            dispatch_id = await runtime.submit_response(packet, session_id="sid")
            await runtime.wait_dispatch(dispatch_id)
            packet.metadata["presentation_already_dispatched"] = True
        return CognitiveRuntimeResolution(
            mode="apply", status="applied", interaction_response=packet,
            metadata={"goal_state_commit_stage": "goal_association"},
        )

    assistant = SimpleNamespace(
        get_http_session=AsyncMock(return_value=object()), create_session=Mock(return_value="sid"),
        build_context=Mock(return_value={}),
        agent_client=SimpleNamespace(
            health=AsyncMock(return_value={"capability_sources": ["soridormi"]}),
            review_attention=AsyncMock(side_effect=lambda _session, request: gateway.attention_fail_open(request, reason="controlled admission")),
            interpret_turn=AsyncMock(side_effect=interpret),
        ),
        interaction_runtime=runtime, conversation_state=state,
        _cognitive_gateway_adapter=Mock(return_value=gateway), session_log=Mock(),
        _metadata_with_turn_envelope=lambda metadata, envelope: metadata,
        _cognitive_resolution_summary=Mock(return_value={}), cognitive_evidence=None,
        _run_cognitive_runtime_pipeline=resolve,
        sessions=SimpleNamespace(state={"sid": {}}), active_cognitive_runtime_tasks={},
        _finish_delivered_social_session=Mock(),
    )

    async def dispatch(response, sid, **kwargs):
        dispatch_id = await runtime.submit_response(response, session_id=sid)
        task = asyncio.create_task(runtime.wait_dispatch(dispatch_id))
        assistant.active_cognitive_runtime_tasks[task] = response.interaction_id

    assistant._dispatch_detached_interaction = AsyncMock(side_effect=dispatch)
    safe = {"mode": "sim", "safe_idle": True, "active_task": None,
            "fallen": False, "emergency_stop": False}
    args = build_parser().parse_args(["hello", "--no-require-speech", "--evidence-dir", str(tmp_path)])
    with (
        patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", AsyncMock(return_value=safe)),
        patch("scripts.interaction_text_mujoco_check.record_cognitive_runtime_evidence"),
        patch("scripts.interaction_text_mujoco_check.collect_run_provenance", return_value={}),
        patch("scripts.interaction_text_mujoco_check.wait_for_session_done", AsyncMock()),
    ):
        result = await run_check(args, assistant=assistant, configure_environment=False)

    assert result["ok"], result["errors"]
    assert [(row["role"], row["text"]) for row in state.get_history()] == [
        ("user", "hello"), ("assistant", "Hello."),
    ]
    assert [row["role"] for row in history_at_core_entry] == ["user"]
    assert history_at_core_entry[0]["metadata"]["accepted_dialogue_evidence"] is True
    assert state.get_history()[0]["metadata"]["semantic_task_resolution_authoritative"] is True
    assert assistant._dispatch_detached_interaction.await_count == int(not already_delivered)


class InteractionTextMujocoCheckTests(unittest.TestCase):

    def test_live_dispatch_preserves_prior_fast_planner_communication(self) -> None:
        self.assertTrue(
            _planner_communication_already_scheduled(
                SimpleNamespace(metadata={"fast_vocal_activity_ids": ["progress-1"]})
            )
        )
        self.assertFalse(
            _planner_communication_already_scheduled(
                SimpleNamespace(metadata={"fast_vocal_activity_ids": []})
            )
        )

    def test_initial_reflex_uses_production_dispatch_and_retains_scope(self) -> None:
        outcome = ReflexFilter().evaluate("停止音乐。")

        class ConversationState:
            history: list[dict[str, object]] = []

            def get_history(self) -> list[dict[str, object]]:
                return list(self.history)

        class Assistant:
            def __init__(self) -> None:
                self.calls: list[tuple[str, str, str]] = []
                self.sessions = SimpleNamespace(
                    state={"sid-reflex": {"done_logged": False}}
                )
                self.conversation_state = ConversationState()

            async def handle_routed_text(
                self,
                text: str,
                sid: str,
                *,
                channel: str,
            ) -> None:
                self.calls.append((text, sid, channel))
                self.conversation_state.history = [
                    {
                        "role": "user",
                        "text": text,
                        "metadata": {
                            "source": "cognitive_gateway_reflex",
                            "reflex_outcome": outcome.model_dump(mode="json"),
                            "cancellation_dispatch_receipt": {
                                "requested_scope": "media_output",
                            },
                        },
                    }
                ]
                self.sessions.state[sid]["done_logged"] = True

        assistant = Assistant()
        reflex, response, evidence, errors = asyncio.run(
            dispatch_initial_reflex(
                assistant=assistant,
                text="停止音乐。",
                sid="sid-reflex",
                turn_capture=SimpleNamespace(reflex_candidate=outcome),
                timeout_s=1.0,
            )
        )

        self.assertEqual(
            assistant.calls,
            [("停止音乐。", "sid-reflex", "text")],
        )
        self.assertEqual(errors, [])
        self.assertEqual(reflex["action"], "interrupt")
        self.assertEqual(reflex["trigger"], "stop_command")
        self.assertEqual(reflex["cancellation_scope"], "media_output")
        self.assertFalse(response.speech)
        self.assertFalse(response.capabilities)
        self.assertTrue(evidence["user_meaning_interpretation_bypassed"])

    def test_compound_reflex_retains_real_continuation_and_completed_execution(self) -> None:
        from shared.chromie_contracts.interaction import InteractionResponse

        text = "别说话，点两下头。"
        outcome = ReflexFilter().evaluate(text)
        response = InteractionResponse(capabilities=[{
            "capability_id": "soridormi.nod_yes", "args": {"count": 2},
        }])
        execution = SimpleNamespace(
            status="completed", model_dump=lambda **kwargs: {
                "status": "completed", "results": [{"capability_id": "soridormi.nod_yes"}],
            },
        )
        resolution = SimpleNamespace(
            status="applied", fallback_reason="",
            model_dump=lambda **kwargs: {"status": "applied"},
        )

        class Assistant:
            def __init__(self):
                self.sessions = SimpleNamespace(state={"compound": {}})
                self.active_cognitive_runtime_tasks = {}
                self.conversation_state = SimpleNamespace(get_history=lambda: [{
                    "sid": "compound", "text": text,
                    "metadata": {
                        "source": "goal_driven_cognitive_runtime",
                        "reflex_outcome": outcome.model_dump(mode="json"),
                        "cancellation_dispatch_receipt": {"requested_scope": "output_only"},
                    },
                }])

            async def _run_cognitive_runtime_pipeline(self):
                return resolution

            async def _dispatch_detached_interaction(self, actual):
                self.actual_response = actual
                async def complete():
                    await asyncio.sleep(0)
                    self.sessions.state["compound"]["done_logged"] = True
                    return execution
                task = asyncio.create_task(complete())
                self.active_cognitive_runtime_tasks[task] = "body"
                task.add_done_callback(lambda done: self.active_cognitive_runtime_tasks.pop(done, None))
                return "receipt"

            async def handle_routed_text(self, actual_text, sid, *, channel):
                if (actual_text, sid, channel) != (text, "compound", "text"):
                    raise AssertionError("harness rewrote input")
                await self._run_cognitive_runtime_pipeline()
                await self._dispatch_detached_interaction(response)

        assistant = Assistant()
        _, actual, evidence, errors = asyncio.run(dispatch_initial_reflex(
            assistant=assistant, text=text, sid="compound",
            turn_capture=SimpleNamespace(reflex_candidate=outcome), timeout_s=1,
        ))
        self.assertEqual(errors, [])
        self.assertIs(actual, response)
        self.assertFalse(evidence["user_meaning_interpretation_bypassed"])
        self.assertEqual(evidence["execution"]["status"], "completed")
        self.assertEqual(evidence["cognitive_runtime"]["status"], "applied")
        self.assertEqual(evidence["interaction_responses"][0]["capabilities"][0]["args"], {"count": 2})
        self.assertNotIn("_run_cognitive_runtime_pipeline", vars(assistant))
        self.assertNotIn("_dispatch_detached_interaction", vars(assistant))

    def test_goal_driven_runtime_is_the_only_runtime(self) -> None:
        parser = build_parser()
        parsed = parser.parse_args([])
        self.assertTrue(parsed.cognitive_runtime)
        self.assertEqual(parsed.output_format, "human")
        self.assertEqual(
            parser.parse_args(["--output-format", "json"]).output_format,
            "json",
        )
        self.assertNotIn("--no-cognitive-runtime", parser._option_string_actions)
        self.assertEqual(
            build_parser()
            .parse_args(["--soridormi-repo", "/tmp/soridormi-checkout"])
            .soridormi_repo,
            "/tmp/soridormi-checkout",
        )
        cancellation = build_parser().parse_args(
            ["--interrupt-text", "Stop.", "--expect-cancelled"]
        )
        self.assertEqual(cancellation.interrupt_text, "Stop.")
        self.assertTrue(cancellation.expect_cancelled)
        self.assertEqual(cancellation.interrupt_capability_prefix, "soridormi.")

    def test_endpoint_source_revision_accepts_direct_and_nested_status(self) -> None:
        self.assertEqual(
            _endpoint_source_revision({"source_revision": "soridormi-direct"}),
            "soridormi-direct",
        )
        self.assertEqual(
            _endpoint_source_revision(
                {"provider": {"git_revision": "soridormi-nested"}}
            ),
            "soridormi-nested",
        )
        self.assertIsNone(_endpoint_source_revision({"mode": "sim"}))

    def test_run_provenance_records_source_manifest_and_selected_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "VERSION").write_text("1.2.3\n", encoding="utf-8")
            manifest = root / "soridormi.json"
            manifest.write_text(
                '{"metadata":{"upstream_commit":"soridormi-abc"}}',
                encoding="utf-8",
            )
            soridormi_repo = root / "soridormi-checkout"
            with patch(
                "scripts.interaction_text_mujoco_check._git_text",
                side_effect=[
                    "chromie-def",
                    " M scripts/example.py",
                    "soridormi-abc",
                    "",
                ],
            ):
                provenance = collect_run_provenance(
                    manifest=manifest,
                    cognitive_runtime=True,
                    soridormi_repo=soridormi_repo,
                    root=root,
                )

        self.assertEqual(provenance["chromie"]["revision"], "chromie-def")
        self.assertEqual(provenance["chromie"]["version"], "1.2.3")
        self.assertTrue(provenance["chromie"]["dirty"])
        self.assertEqual(
            provenance["soridormi"]["upstream_revision"],
            "soridormi-abc",
        )
        self.assertEqual(
            provenance["soridormi"]["checkout"],
            str(soridormi_repo.resolve()),
        )
        self.assertEqual(
            provenance["soridormi"]["checkout_revision"],
            "soridormi-abc",
        )
        self.assertFalse(provenance["soridormi"]["checkout_dirty"])
        self.assertEqual(
            provenance["semantic_runtime"],
            {
                "path": "goal_driven_cognitive_runtime",
                "configured_cognitive_runtime_mode": "apply",
                "cognitive_runtime_selected": True,
            },
        )

    def test_run_provenance_names_the_reflex_path_without_claiming_planning(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = root / "soridormi.json"
            manifest.write_text("{}", encoding="utf-8")
            with patch(
                "scripts.interaction_text_mujoco_check._git_text",
                return_value=None,
            ):
                provenance = collect_run_provenance(
                    manifest=manifest,
                    cognitive_runtime=True,
                    cognitive_runtime_selected=False,
                    semantic_runtime_path="cognitive_gateway_reflex",
                    root=root,
                )

        semantic = provenance["semantic_runtime"]
        self.assertEqual(semantic["path"], "cognitive_gateway_reflex")
        self.assertFalse(semantic["cognitive_runtime_selected"])

    def test_voice_mujoco_wrapper_uses_the_canonical_runtime(self) -> None:
        source = (
            Path(__file__).resolve().parents[1]
            / "scripts"
            / "run_voice_mujoco_text_case.sh"
        ).read_text(encoding="utf-8")

        self.assertNotIn("--cognitive-runtime", source)
        self.assertNotIn("--legacy-agent-runtime", source)
        self.assertIn("--grant-confirmation", source)
        self.assertNotIn("auto-confirm" + "-sim", source)

    def test_configure_environment_uses_isolated_conversation_id(self) -> None:
        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.dict(os.environ, {}, clear=True),
            patch(
                "orchestrator.orchestrator.load_runtime_environment"
            ) as load_runtime_environment,
        ):
            args = argparse.Namespace(
                agent_url="http://127.0.0.1:8092",
                grant_confirmation=True,
                speaker=False,
                manifest=Path("capabilities/soridormi.json"),
                cognitive_runtime=True,
                soridormi_mcp_url="http://127.0.0.1:8000/mcp",
                conversation_id="ga-live-case-one",
            )

            _configure_environment(args, Path(temp_dir))

            load_runtime_environment.assert_called_once_with()
            self.assertEqual(os.environ["ORCH_CONVERSATION_ID"], "ga-live-case-one")
            self.assertEqual(os.environ["ORCH_COGNITIVE_RUNTIME_MODE"], "apply")
            self.assertEqual(os.environ["ORCH_COGNITIVE_EVIDENCE_ENABLED"], "1")

    def test_configure_environment_retains_loaded_qualification_budgets(self) -> None:
        def load_profile() -> None:
            os.environ.setdefault("ORCH_GOAL_ASSOCIATION_TIMEOUT_MS", "150000")
            os.environ.setdefault("ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS", "600000")

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.dict(os.environ, {}, clear=True),
            patch(
                "orchestrator.orchestrator.load_runtime_environment",
                side_effect=load_profile,
            ),
        ):
            args = argparse.Namespace(
                agent_url="http://127.0.0.1:8092",
                grant_confirmation=True,
                speaker=False,
                manifest=Path("capabilities/soridormi.json"),
                cognitive_runtime=True,
                soridormi_mcp_url="http://127.0.0.1:8000/mcp",
                conversation_id="ga-live-budget-check",
            )

            _configure_environment(args, Path(temp_dir))

            self.assertEqual(os.environ["ORCH_GOAL_ASSOCIATION_TIMEOUT_MS"], "150000")
            self.assertEqual(os.environ["ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS"], "600000")

    def test_parse_expected_arg_accepts_json_scalars(self) -> None:
        self.assertEqual(parse_expected_arg("0:vx_mps=0.2"), (0, "vx_mps", 0.2))
        self.assertEqual(parse_expected_arg("1:count=2"), (1, "count", 2))
        self.assertEqual(parse_expected_arg("2:label=left"), (2, "label", "left"))

    def test_parse_expected_arg_rejects_bad_shape(self) -> None:
        with self.assertRaises(argparse.ArgumentTypeError):
            parse_expected_arg("vx_mps=0.2")

    @staticmethod
    def _interpretation(*, confidence: float = 0.99) -> dict[str, object]:
        return {
            "confidence": confidence,
            "responsibilities": [
                {
                    "local_ref": "resp-1",
                    "outcome": "Complete the requested outcome.",

                }
            ],
            "unresolved": [],
        }

    def test_validate_contract_checks_ordered_skills_and_args(self) -> None:
        response = InteractionResponse.model_validate(
            {
                "capabilities": [
                    {
                        "capability_id": "soridormi.walk_velocity",
                        "args": {
                            "vx_mps": 0.2,
                            "vy_mps": 0.0,
                            "yaw_radps": 0.0,
                            "duration_s": 10.0,
                        },
                        "timing": "sequential",
                    },
                    {"capability_id": "soridormi.nod_yes", "args": {"count": 2}},
                    {
                        "capability_id": "soridormi.turn_in_place",
                        "args": {"yaw_radps": 0.12},
                    },
                ]
            }
        )
        errors = validate_contract(
            interpretation=self._interpretation(),
            response=response,
            expected_capabilities=[
                "soridormi.walk_velocity",
                "soridormi.nod_yes",
                "soridormi.turn_in_place",
            ],
            expect_no_capabilities=False,
            expected_args=[
                (0, "vx_mps", 0.2),
                (0, "duration_s", 10.0),
                (1, "count", 2),
                (2, "yaw_radps", 0.12),
            ],
            arg_tolerance=1e-6,
        )
        self.assertEqual(errors, [])

    def test_validate_contract_accepts_planner_capabilities_without_gi_actions(self) -> None:
        response = InteractionResponse.model_validate(
            {
                "capabilities": [
                    {
                        "capability_id": "soridormi.walk_velocity",
                        "args": {"vx_mps": 0.2, "duration_s": 10.0},
                    },
                    {"capability_id": "soridormi.blink_eyes", "args": {"count": 2}},
                ]
            }
        )
        errors = validate_contract(
            interpretation=self._interpretation(confidence=0.81),
            response=response,
            expected_capabilities=["soridormi.walk_velocity", "soridormi.blink_eyes"],
            expect_no_capabilities=False,
            expected_args=[(0, "vx_mps", 0.2), (1, "count", 2)],
            arg_tolerance=1e-6,
        )
        self.assertEqual(errors, [])

    def test_validate_contract_accepts_exact_local_tool_skill(self) -> None:
        response = InteractionResponse.model_validate(
            {
                "capabilities": [
                    {
                        "capability_id": "chromie.weather.lookup",
                        "args": {"location": "chongqing", "period": "night"},
                    }
                ]
            }
        )
        errors = validate_contract(
            interpretation=self._interpretation(),
            response=response,
            expected_capabilities=["chromie.weather.lookup"],
            expect_no_capabilities=False,
            expected_args=[(0, "location", "chongqing"), (0, "period", "night")],
            arg_tolerance=1e-6,
        )
        self.assertEqual(errors, [])

    def test_build_debug_summary_describes_responsibilities_and_skills(self) -> None:
        interpretation = {
            "confidence": 0.87,
            "responsibilities": [
                {"outcome": "Walk forward.", "output_mode": "body_action"},
                {"outcome": "Blink twice.", "output_mode": "body_action"},
            ],
            "unresolved": [],
        }
        response = InteractionResponse.model_validate(
            {
                "capabilities": [
                    {"capability_id": "soridormi.blink_eyes", "args": {"count": 2}}
                ],
                "speech": [{"text": "Okay.", "timing": "immediate"}],
            }
        )
        summary = build_debug_summary(
            interpretation=interpretation,
            response=response,
            errors=["example failure"],
        )
        self.assertIn("responsibilities=2", summary["interpretation"])
        self.assertEqual(summary["responsibility_outcomes"], ["Walk forward.", "Blink twice."])
        self.assertEqual(summary["capabilities"], ["soridormi.blink_eyes"])
        self.assertEqual(summary["speech_items"], 1)
        self.assertEqual(summary["errors"], ["example failure"])

    def test_result_summary_does_not_dump_retained_workflow_evidence(self) -> None:
        summary = {
            "ok": True,
            "sid": "sid-milk",
            "evidence_dir": "/tmp/chromie-evidence",
            "timings_ms": {"total_ms": 22843.2},
            "session_state": {
                "scheduled_tts": 1,
                "played_tts": 1,
                "interrupted": True,
                "workflow_report": {
                    "outcome": {
                        "requested_work_provider_start_observed": False,
                    }
                },
                "workflow_report_markdown": "very large private evidence",
            },
        }

        with patch("builtins.print") as print_mock:
            print_result_summary(summary)

        rendered = "\n".join(
            " ".join(str(arg) for arg in call.args)
            for call in print_mock.call_args_list
        )
        self.assertIn("PASS", rendered)
        self.assertIn("session=interrupted", rendered)
        self.assertIn("requested_work_provider=not_started", rendered)
        self.assertIn("tts=1/1", rendered)
        self.assertIn("total=22.84s", rendered)
        self.assertIn("/tmp/chromie-evidence/summary.json", rendered)
        self.assertNotIn("very large private evidence", rendered)
        self.assertNotIn("workflow_report_markdown", rendered)

    def test_validate_contract_reports_capability_and_argument_mismatch(self) -> None:
        errors = validate_contract(
            interpretation=self._interpretation(confidence=0.5),
            response=InteractionResponse(),
            expected_capabilities=["soridormi.walk_velocity"],
            expect_no_capabilities=False,
            expected_args=[(0, "vx_mps", 0.2)],
            arg_tolerance=1e-6,
        )
        self.assertGreaterEqual(len(errors), 2)
        self.assertTrue(any("interaction capabilities mismatch" in item for item in errors))

    def test_validate_contract_accepts_conversation_without_execution_capabilities(self) -> None:
        response = InteractionResponse.model_validate(
            {"speech": [{"text": "Here is a short answer.", "timing": "immediate"}]}
        )
        errors = validate_contract(
            interpretation=self._interpretation(confidence=0.91),
            response=response,
            expected_capabilities=[],
            expect_no_capabilities=True,
            expected_args=[],
            arg_tolerance=1e-6,
        )
        self.assertEqual(errors, [])

    def test_validate_speech_contract_rejects_internal_planner_leakage(self) -> None:
        response = InteractionResponse.model_validate(
            {
                "speech": [
                    {
                        "text": (
                            "I'll walk forward quickly. Task Split: 1. "
                            "Execute soridormi.walk_forward now."
                        ),
                        "timing": "immediate",
                    }
                ]
            }
        )

        errors = validate_speech_contract(response, INTERNAL_SPEECH_PATTERNS)

        self.assertGreaterEqual(len(errors), 2)
        self.assertTrue(any("Task Split" in item for item in errors))
        self.assertTrue(any("soridormi" in item for item in errors))

    def test_validate_speech_contract_allows_natural_spoken_text(self) -> None:
        response = InteractionResponse.model_validate(
            {
                "speech": [
                    {
                        "text": "Walking forward now. I will stop if anything looks unsafe.",
                        "timing": "immediate",
                    }
                ]
            }
        )

        errors = validate_speech_contract(response, INTERNAL_SPEECH_PATTERNS)

        self.assertEqual(errors, [])

    def test_safe_idle_errors_require_idle_non_emergency_status(self) -> None:
        self.assertEqual(
            safe_idle_errors(
                {
                    "safe_idle": True,
                    "active_task": None,
                    "emergency_stop": False,
                    "fallen": False,
                }
            ),
            [],
        )
        self.assertEqual(
            len(
                safe_idle_errors(
                    {
                        "safe_idle": False,
                        "active_task": {"plan_id": "x"},
                        "emergency_stop": True,
                        "fallen": True,
                    }
                )
            ),
            4,
        )

    def test_tts_speech_requirement_is_explicit_harness_policy(self) -> None:
        self.assertTrue(should_require_tts_speech(require_speech=True))
        self.assertFalse(should_require_tts_speech(require_speech=False))

    def test_required_speech_delivery_rejects_skipped_undelivered_speech(self) -> None:
        errors = required_speech_delivery_errors(
            {
                "scheduled_tts": 3,
                "played_tts": 0,
                "failed_tts": 0,
                "skipped_tts": 3,
                "workflow_events": [],
            }
        )

        self.assertTrue(any("skipped" in item for item in errors))
        self.assertTrue(any("incomplete" in item for item in errors))

    def test_required_speech_delivery_rejects_failed_speak_execution(self) -> None:
        errors = required_speech_delivery_errors(
            {
                "scheduled_tts": 1,
                "played_tts": 1,
                "failed_tts": 0,
                "skipped_tts": 0,
                "workflow_events": [
                    {
                        "event": "capability_result",
                        "severity": "error",
                        "message": (
                            "capability_result: request_id=speech-1 "
                            "capability_id=chromie.speak status=failed "
                            "reason=playback_not_started"
                        ),
                    }
                ],
            }
        )

        self.assertTrue(any("chromie.speak" in item for item in errors))

    def test_interrupted_execution_allows_stale_speech_suppression(self) -> None:
        errors = required_speech_delivery_errors(
            {
                "scheduled_tts": 2,
                "played_tts": 1,
                "failed_tts": 0,
                "skipped_tts": 1,
                "interrupted": True,
                "workflow_events": [],
            },
            allow_interrupted=True,
        )

        self.assertEqual(errors, [])

    def test_apply_soridormi_timeout_sets_request_timeouts(self) -> None:
        response = InteractionResponse.model_validate(
            {
                "capabilities": [
                    {
                        "capability_id": "soridormi.walk_velocity",
                        "args": {"vx_mps": 0.2, "duration_s": 10.0},
                        "timing": "sequential",
                    },
                    {
                        "capability_id": "chromie.unrelated",
                        "args": {},
                        "timing": "sequential",
                        "timeout_ms": 1000,
                    },
                ]
            }
        )

        updated = _apply_soridormi_skill_timeout(response, 120.0)

        self.assertEqual(updated.capabilities[0].timeout_ms, 120000)
        self.assertEqual(updated.capabilities[1].timeout_ms, 1000)


class ProviderStartObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_capability_runtime_empty_execution_observation_is_bounded(self) -> None:
        from orchestrator.runtime.capability_runtime import CapabilityDefinitionRegistry, CapabilityRuntime

        observation = await CapabilityRuntime(CapabilityDefinitionRegistry()).execution_observation()
        self.assertEqual(observation.open_interaction_ids, [])
        self.assertEqual(observation.executing_interaction_ids, [])
        self.assertEqual(observation.requests, [])

    async def test_wait_for_provider_started_returns_bound_observation(self) -> None:
        from orchestrator.runtime.capability_runtime import (
            CapabilityRuntimeExecutionObservation,
            CapabilityRuntimeRequestObservation,
        )

        class Runtime:
            async def execution_observation(self):
                return CapabilityRuntimeExecutionObservation(
                    captured_at="2026-07-27T00:00:00+00:00",
                    open_interaction_ids=["interaction-1"],
                    executing_interaction_ids=["interaction-1"],
                    requests=[
                        CapabilityRuntimeRequestObservation(
                            interaction_id="interaction-1",
                            request_id="request-1",
                            capability_id="soridormi.walk_velocity",
                            provider_id="soridormi.mcp",
                            source_goal_ids=["goal-1"],
                            provider_started=True,
                            task_done=False,
                        )
                    ],
                )

        observation = await wait_for_provider_started(
            Runtime(),
            interaction_id="interaction-1",
            skill_prefix="soridormi.",
            timeout_s=0.2,
        )
        self.assertEqual(
            observation["requests"][0]["source_goal_ids"],
            ["goal-1"],
        )

    async def test_wait_for_provider_started_accepts_runtime_coordinator(self) -> None:
        from orchestrator.runtime.capability_runtime import (
            CapabilityRuntimeExecutionObservation,
            CapabilityRuntimeRequestObservation,
        )

        class Runtime:
            async def execution_observation(self):
                return CapabilityRuntimeExecutionObservation(
                    captured_at="2026-07-31T00:00:00+00:00",
                    open_interaction_ids=["interaction-1"],
                    executing_interaction_ids=["interaction-1"],
                    requests=[
                        CapabilityRuntimeRequestObservation(
                            interaction_id="interaction-1",
                            request_id="request-1",
                            capability_id="soridormi.walk_velocity",
                            provider_id="soridormi.mcp",
                            source_goal_ids=["goal-1"],
                            provider_started=True,
                            task_done=False,
                        )
                    ],
                )

        class Coordinator:
            runtime = Runtime()

        observation = await wait_for_provider_started(
            Coordinator(),
            interaction_id="interaction-1",
            skill_prefix="soridormi.",
            timeout_s=0.2,
        )
        self.assertEqual(observation["requests"][0]["provider_id"], "soridormi.mcp")

    async def test_wait_for_provider_started_rejects_missing_observer(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "observation is unavailable"):
            await wait_for_provider_started(
                object(),
                interaction_id="interaction-1",
                skill_prefix="soridormi.",
                timeout_s=0.01,
            )


class ExecutionBindingTests(unittest.TestCase):
    def test_acceptance_execution_records_exact_host_binding_first(self) -> None:
        calls: list[tuple[str, object, set[str] | None]] = []

        class ConversationState:
            def record_interaction_response(
                self,
                sid: str,
                response: object,
                *,
                confirmed_request_ids: set[str] | None,
            ) -> None:
                calls.append((sid, response, confirmed_request_ids))

        class Assistant:
            conversation_state = ConversationState()

        response = object()
        record_execution_bindings(
            Assistant(),
            response,
            sid="sid-1",
            confirmed_request_ids={"request-1"},
        )

        self.assertEqual(calls, [("sid-1", response, {"request-1"})])


class SessionCompletionTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def sessions():
        from orchestrator.runtime.session import SessionTracker

        sessions = SessionTracker(resource_sampling_mode="off")
        sessions.state["sid-1"] = {"done_logged": True}
        return sessions

    async def test_done_session_waits_for_social_response_before_client_shutdown(self) -> None:
        released = asyncio.Event()
        delivered: list[str] = []

        async def social_response() -> None:
            await released.wait()
            delivered.append("acknowledgement")

        social = asyncio.create_task(social_response(), name="social-interpretation:sid-1")
        sessions = self.sessions()
        sessions.track_social_task("sid-1", social)
        assistant = SimpleNamespace(
            sessions=sessions,
        )
        waiter = asyncio.create_task(wait_for_session_done(assistant, "sid-1", timeout_s=1))
        await asyncio.sleep(0)
        self.assertFalse(waiter.done())
        released.set()
        self.assertEqual(await waiter, "done")
        self.assertEqual(delivered, ["acknowledgement"])

    async def test_completed_social_failure_cannot_be_hidden_by_done_session(self) -> None:
        async def failed_response() -> None:
            raise ConnectionError("social service disconnected")

        social = asyncio.create_task(failed_response(), name="social-interpretation:sid-1")
        sessions = self.sessions()
        sessions.track_social_task("sid-1", social)
        await asyncio.gather(social, return_exceptions=True)
        assistant = SimpleNamespace(
            sessions=sessions,
        )
        with self.assertRaisesRegex(RuntimeError, "social service disconnected"):
            await wait_for_session_done(assistant, "sid-1", timeout_s=1)

    async def test_social_wait_timeout_does_not_cancel_runtime_work(self) -> None:
        social = asyncio.create_task(asyncio.Event().wait(), name="social-interpretation:sid-1")
        sessions = self.sessions()
        sessions.track_social_task("sid-1", social)
        assistant = SimpleNamespace(
            sessions=sessions,
        )
        try:
            with self.assertRaises(TimeoutError):
                await wait_for_session_done(assistant, "sid-1", timeout_s=0.01)
            self.assertFalse(social.done())
        finally:
            social.cancel()
            await asyncio.gather(social, return_exceptions=True)

    async def test_unrelated_session_tasks_and_failures_do_not_block_completion(self) -> None:
        social = asyncio.create_task(asyncio.Event().wait(), name="social-expression:other-turn")
        sessions = self.sessions()
        sessions.state["other-session"] = {
            "done_logged": True,
            "social_task_failures": [{"error_type": "ConnectionError", "error": "unrelated failure"}],
        }
        sessions.track_social_task("other-session", social)
        assistant = SimpleNamespace(
            sessions=sessions,
            cognitive_runtime=SimpleNamespace(_auxiliary_execution_tasks={social}),
        )
        try:
            self.assertEqual(await wait_for_session_done(assistant, "sid-1", timeout_s=0.01), "done")
            self.assertFalse(social.done())
        finally:
            social.cancel()
            await asyncio.gather(social, return_exceptions=True)

    async def test_explicit_interrupt_is_a_terminal_session_state(self) -> None:
        class Sessions:
            state = {
                "sid-1": {
                    "done_logged": False,
                    "interrupted": True,
                    "llm_done": True,
                }
            }

        class Assistant:
            sessions = Sessions()

        terminal = await wait_for_session_done(
            Assistant(),
            "sid-1",
            timeout_s=0.01,
            allow_interrupted=True,
        )

        self.assertEqual(terminal, "interrupted")


if __name__ == "__main__":
    unittest.main()


@pytest.mark.asyncio
async def test_a_case_waits_for_the_result_reentries_it_started() -> None:
    """Live 2026-10-13: a conditional's held wave ran after its read re-entered; the case
    closed first and the wave ran into the next case. The case settles its re-entries,
    including ones they start, and never waits on reflection."""
    import asyncio
    from types import SimpleNamespace

    from scripts.interaction_text_mujoco_check import settle_case_follow_up_work

    finished: list[str] = []
    assistant = SimpleNamespace(active_cognitive_runtime_tasks={})

    def track(coroutine, name):
        task = asyncio.create_task(coroutine, name=name)
        assistant.active_cognitive_runtime_tasks[task] = name
        task.add_done_callback(lambda done: assistant.active_cognitive_runtime_tasks.pop(done, None))
        return task

    async def held_wave():
        await asyncio.sleep(0.05)
        finished.append("wave")

    async def read_reentry():
        await asyncio.sleep(0.02)
        track(held_wave(), "capability-result-reentry:wave")
        finished.append("read")

    reflection = track(asyncio.sleep(5), "outcome-reflection:read")
    before = {reflection}
    track(read_reentry(), "capability-result-reentry:read")
    await settle_case_follow_up_work(assistant, before, timeout_s=2.0)
    assert finished == ["read", "wave"]
    assert not reflection.done()

    track(asyncio.sleep(5), "capability-result-reentry:slow")
    with pytest.raises(TimeoutError):
        await settle_case_follow_up_work(assistant, before, timeout_s=0.05)
    for task in list(assistant.active_cognitive_runtime_tasks):
        task.cancel()


@pytest.mark.parametrize("skill_active", [True, False])
def test_the_running_social_skills_own_body_turn_settles_before_the_idle_check(skill_active):
    """Live 2026-10-29: attention started at the end of a celebrate turn and its body turn toward
    the person was still running when the harness read the status. Only a running long-running
    social skill earns the bounded wait; any other leftover activity is judged at once."""
    from scripts.interaction_text_mujoco_check import _settled_soridormi_status

    turning = {"safe_idle": False, "active_task": {"skill_id": "look_at_person", "purpose": "turn_toward_gaze_target"}}
    idle = {"safe_idle": True, "active_task": None}
    probe = AsyncMock(side_effect=[turning, turning, idle])
    skill = SimpleNamespace(settle=AsyncMock(), context=lambda: {"long_running_social_skill": {"active": skill_active}})
    with (patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", probe),
          patch("scripts.interaction_text_mujoco_check.asyncio.sleep", AsyncMock())):
        status = asyncio.run(_settled_soridormi_status(object(), skill))
    assert status == (idle if skill_active else turning)
    assert probe.await_count == (3 if skill_active else 1)


@pytest.mark.parametrize("reflex,skill_id", [(True, "look_at_person"), (False, "walk_forward")])
def test_status_joins_pending_decisions_without_waiting_out_a_reflex_or_unrelated_work(reflex, skill_id):
    from scripts.interaction_text_mujoco_check import _settled_soridormi_status, safe_idle_errors

    skill = SimpleNamespace(settle=AsyncMock(), context=lambda: {"long_running_social_skill": {"active": True}})
    busy = {"safe_idle": False, "active_task": {"skill_id": skill_id, "purpose": "turn_toward_gaze_target"}}

    async def inspect(_):
        skill.settle.assert_awaited_once()
        return busy

    with patch("scripts.interaction_text_mujoco_check._invoke_soridormi_status", side_effect=inspect) as probe:
        sampled = asyncio.run(_settled_soridormi_status(object(), skill, reflex=reflex))
    assert sampled == busy and safe_idle_errors(sampled)
    probe.assert_awaited_once()
