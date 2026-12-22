from __future__ import annotations

import asyncio
import copy
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from scripts.mujoco_case_fixture import restore_fixture

from scripts.general_ability_acceptance import (
    DEFAULT_LEVEL_A_SCENARIO_ROOT,
    DEFAULT_LIVE_SCENARIO_ROOT,
    LiveCaseRef,
    TextScenarioCase,
    _exclusive_orchestrator_lock,
    _social_response_timing_evidence,
    _run_live_case,
    _runtime_provenance,
    _speech_text,
    _write_reviewer_packet,
    build_parser,
    level_a_keys,
    live_case_ids,
    load_scenario_library,
    main,
    library_summary,
    run_level_a,
    run_live_text,
    _wait_for_live_model,
    _live_case_namespace,
    select_ability_classes,
    validate_live_text_result,
    validate_library,
)
from scripts.interaction_text_mujoco_check import build_parser as build_text_check_parser


def test_social_response_timing_reads_the_real_session_tracker_handoff(tmp_path):
    from orchestrator.runtime.session import SessionTracker

    with patch("orchestrator.runtime.session.now_ms", return_value=1000.0):
        tracker = SessionTracker(event_log_path=tmp_path / "sessions.jsonl",
                                 resource_sampling_mode="off")
        sid = tracker.create()
    with patch("orchestrator.runtime.session.now_ms", return_value=1500.0):
        tracker.log(sid, "cognitive_core_done: responsibilities=1 interpretation_ms=400")
    tracker.state[sid]["cognitive_workflow_stages"] = [{
        "stage": "social_cognition", "status": "accepted",
        "started_elapsed_ms": 700.0, "finished_elapsed_ms": 1100.0, "duration_ms": 400.0,
        "output": {"semantic_owner": "social_cognition", "disposition": "communicate",
                   "activities": [{"text": "Hello."}]},
    }]
    evidence = _social_response_timing_evidence({"session_state": tracker.state[sid]})
    assert evidence["raw"]["user_meaning_interpretation_done_elapsed_ms"] == 500.0
    assert evidence["derived"]["umi_handoff_to_sc_commitment_ms"] == 600.0
    assert evidence["derived"]["sc_decision_ms"] == 400.0


def test_episode_conversation_identity_contains_no_reviewer_scenario_labels(tmp_path):
    args = build_parser().parse_args(["--mode", "live-text", "--no-write"])
    turns = (TextScenarioCase(case_id="turn-01", text="Which one?"),
             TextScenarioCase(case_id="turn-02", text="That one."))
    case = TextScenarioCase(case_id="expected_answer_is_water", text="", turns=turns)
    capture = AsyncMock(side_effect=RuntimeError("captured before inference"))
    with patch("scripts.general_ability_acceptance.run_check_sequence", capture):
        with pytest.raises(RuntimeError, match="captured before inference"):
            asyncio.run(_run_live_case(args, case, tmp_path))
    namespaces = capture.call_args.args[0]
    identity = namespaces[0].conversation_id
    assert all(item.conversation_id == identity for item in namespaces)
    assert case.case_id not in identity
    assert "water" not in identity
    assert identity == _live_case_namespace(args, case, tmp_path).conversation_id


@pytest.fixture(autouse=True)
def isolate_unit_tests_from_saved_deployment(monkeypatch):
    monkeypatch.setattr("scripts.general_ability_acceptance._live_model_binding", lambda path: {})


@pytest.mark.parametrize("invalid", [
    {"mode": "hardware"}, {"active_task": "walking"}, {"safe_idle": False},
    {"fallen": True}, {"emergency_stop": True}, {"active_lanes": {"eyes": "active"}},
])
def test_fixture_never_resets_an_unsafe_or_non_sim_provider(invalid):
    status = {**SAFE_IDLE_STATUS, "active_lanes": {}, "activity_idle": True, **invalid}
    session = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(structuredContent=status)))
    robot = Mock()
    with pytest.raises(RuntimeError, match="safe, idle"):
        asyncio.run(restore_fixture(session, robot))
    robot.reset.assert_not_called()


@pytest.mark.parametrize("attention", [None, {}, {"active": True}])
def test_fixture_rejects_unconfirmed_or_running_attention_even_between_body_turns(attention):
    status = {**SAFE_IDLE_STATUS, "active_lanes": {}, "activity_idle": True}
    session = SimpleNamespace(call_tool=AsyncMock(side_effect=[
        SimpleNamespace(structuredContent=status), SimpleNamespace(structuredContent=attention),
    ]))
    robot = Mock()
    with pytest.raises(RuntimeError, match="inactive sustained attention"):
        asyncio.run(restore_fixture(session, robot))
    robot.reset.assert_not_called()


@pytest.mark.parametrize("after", [4, 5, 7])
def test_fixture_checks_the_actual_reset_generation(after):
    status = {**SAFE_IDLE_STATUS, "active_lanes": {}, "activity_idle": True}
    session = SimpleNamespace(call_tool=AsyncMock(side_effect=[
        SimpleNamespace(structuredContent=status), SimpleNamespace(structuredContent={"active": False}),
    ] * 2))
    robot = Mock()
    robot.observe_scene.return_value = {
        "source_kind": "mujoco_scene_marker", "mocked_simulation": True,
        "objects": [{"object_ref": "a", "distance_m": 1.5, "bearing_rad": 0.5}],
    }
    robot.read_state.side_effect = [SimpleNamespace(reset_count=n) for n in (4, after)]
    if after == 5:
        evidence = asyncio.run(restore_fixture(session, robot))
        assert evidence["before"]["reset_count"] == 4
        assert evidence["after"]["reset_count"] == 5
    else:
        with pytest.raises(RuntimeError, match="exactly one"):
            asyncio.run(restore_fixture(session, robot))
    robot.reset.assert_called_once()


def test_fixture_records_the_home_pose_before_status_advances_physics():
    status = {**SAFE_IDLE_STATUS, "active_lanes": {}, "activity_idle": True}
    robot = Mock()
    tick = 0

    async def get_status(name, args):
        nonlocal tick
        if name == "soridormi.attention.status":
            return SimpleNamespace(structuredContent={"active": False})
        tick += 1
        return SimpleNamespace(structuredContent=status)

    robot.observe_scene.side_effect = lambda: {
        "source_kind": "mujoco_scene_marker", "mocked_simulation": True,
        "objects": [{"object_ref": "a", "distance_m": 1.5, "bearing_rad": tick * 0.02}],
    }
    robot.read_state.side_effect = [SimpleNamespace(reset_count=n) for n in (8, 9)]

    def reset():
        nonlocal tick
        tick = 0

    robot.reset.side_effect = reset
    evidence = asyncio.run(restore_fixture(SimpleNamespace(call_tool=get_status), robot))
    assert tick == 1
    assert evidence["after"]["scene"]["objects"][0]["bearing_rad"] == 0


def test_fixture_restores_once_per_episode_and_rejects_drift_before_admission(tmp_path):
    args = build_parser().parse_args([
        "--mode", "live-text", "--execute", "--isolate-mujoco-cases",
        "--soridormi-mcp-url", "http://127.0.0.1:8000/mcp", "--evidence-dir", str(tmp_path),
        "--only-case", "child_nod_then_shake_zh", "--only-case", "multi_nod_again_en",
    ])
    scenes = [{"after": {"scene": {"objects": [
        {"object_ref": "speaker", "distance_m": distance, "bearing_rad": -1.57}
    ]}}} for distance in (1.5, 0.579)]
    sequence = AsyncMock(return_value=[{"ok": True, "errors": [], "status_after": SAFE_IDLE_STATUS}
                                       for _ in range(2)])
    with patch("scripts.general_ability_acceptance._restore_mujoco_case", side_effect=scenes) as reset, \
         patch("scripts.general_ability_acceptance.run_check_sequence", sequence):
        report = asyncio.run(run_live_text(args))
    assert reset.call_count == 2
    assert sequence.await_count == 1
    assert len(sequence.await_args.args[0]) == 2
    assert len(list(tmp_path.glob("*/scene_fixture.json"))) == 2
    assert report["integrity_stop"]["failure_domain"] == "harness"
    assert "differs" in report["cases"][1]["errors"][0]


@pytest.mark.parametrize("options", [
    [], ["--execute", "--allow-non-sim"], ["--execute", "--keep-going", "--allow-non-sim"],
    ["--execute", "--soridormi-mcp-url", "http://other:8000/mcp"],
])
def test_fixture_only_admits_local_strict_simulator_execution(options):
    args = build_parser().parse_args(["--mode", "live-text", "--isolate-mujoco-cases", *options])
    with patch("scripts.general_ability_acceptance._restore_mujoco_case") as reset, \
         pytest.raises(ValueError, match="strict local"):
        asyncio.run(run_live_text(args))
    reset.assert_not_called()


def test_isolated_diagnostic_resets_after_failure_and_blocks_drift(tmp_path):
    args = build_parser().parse_args([
        "--mode", "live-text", "--execute", "--keep-going", "--isolate-mujoco-cases",
        "--soridormi-mcp-url", "http://127.0.0.1:8000/mcp", "--evidence-dir", str(tmp_path),
        "--only-case", "child_nod_then_shake_zh", "--only-case", "multi_nod_again_en",
        "--only-case", "nod_head_twice",
    ])
    scenes = [{"after": {"scene": {"objects": [
        {"object_ref": "speaker", "distance_m": distance, "bearing_rad": -1.57},
    ]}}} for distance in (1.5, 0.5, 1.5)]
    failure = {"ok": False, "errors": [], "status_after": SAFE_IDLE_STATUS,
               "cognitive_runtime": {"status": "error", "metadata": {"failure_domain": "model_contract"}}}
    success = {"ok": True, "errors": [], "status_after": SAFE_IDLE_STATUS}
    with patch("scripts.general_ability_acceptance._restore_mujoco_case", side_effect=scenes) as reset, \
         patch("scripts.general_ability_acceptance._run_live_case", side_effect=[failure, success]) as run:
        report = asyncio.run(run_live_text(args))
    assert reset.await_count == 3
    assert run.await_count == 2
    assert [item["ok"] for item in report["cases"]] == [False, False, True]
    assert "differs" in report["cases"][1]["errors"][0]
    assert len(report["integrity_failures"]) == 2
    assert report["pass_rate_percent"] == 33.33
    assert not report["ok"] and not report["qualification_complete"]


def _model_state(**changes):
    return {"container_id": "bound-container", "image_id": "bound-image",
            "started_at": "original-start", "restart_count": 0,
            "status": "running", "health": "healthy", **changes}


def test_diagnostic_waits_for_recovery_before_next_case_and_retains_crash():
    args = build_parser().parse_args(["--mode", "live-text", "--keep-going", "--no-write"])
    healthy = _model_state()
    starting = _model_state(health="starting", started_at="recovered-start", restart_count=1)
    recovered = {**starting, "health": "healthy"}
    count = 0

    async def run_case(*unused):
        nonlocal count
        count += 1
        if count == 1:
            return {"ok": False, "errors": ["compiler crashed"], "cognitive_runtime": {
                "status": "error", "metadata": {"failure_domain": "service"}}}
        # The second case must not run during the failed service's restart.
        assert probe.await_count >= count + 1
        return {"ok": True, "errors": []}

    probe = AsyncMock(side_effect=[healthy, starting] + [recovered] * 100)
    with patch("scripts.general_ability_acceptance._live_model_binding", return_value=healthy), \
         patch("scripts.general_ability_acceptance._inspect_live_model", probe), \
         patch("scripts.general_ability_acceptance.asyncio.sleep", AsyncMock()), \
         patch("scripts.general_ability_acceptance._run_live_case", side_effect=run_case):
        report = asyncio.run(run_live_text(args))
    assert count == report["planned_case_count"]
    assert report["cases"][0]["errors"][0] == "compiler crashed"
    assert report["cases"][1]["model_readiness"]["observations"] == [starting, recovered]
    assert report["cases"][1]["integrity_failure"]["failure_class"] == "model_restarted_during_cohort"
    assert report["qualification_complete"] is False


@pytest.mark.parametrize("state", [
    _model_state(health="starting"), _model_state(health="missing"),
    _model_state(image_id="substituted-image"), _model_state(container_id="replacement"),
    RuntimeError("inspection unavailable"),
])
def test_model_readiness_fails_closed_without_admitting_cases(state):
    args = build_parser().parse_args(["--mode", "live-text", "--keep-going", "--no-write"])
    args.case_timeout_s = 0.0
    probe = AsyncMock(side_effect=state) if isinstance(state, Exception) else AsyncMock(return_value=state)
    with patch("scripts.general_ability_acceptance._live_model_binding", return_value=_model_state()), \
         patch("scripts.general_ability_acceptance._inspect_live_model", probe), \
         patch("scripts.general_ability_acceptance._run_live_case", AsyncMock()) as runner:
        report = asyncio.run(run_live_text(args))
    runner.assert_not_awaited()
    assert report["case_count"] == 1
    assert report["skipped_case_count"] == report["planned_case_count"] - 1
    assert report["integrity_stop"]["failure_class"] == "model_readiness_failed"
    assert not report["cohort_complete"]


@pytest.mark.parametrize("changes", [{"restart_count": 1}, {"started_at": "new-start"}])
def test_model_restart_is_visible_even_when_already_healthy(changes):
    with patch("scripts.general_ability_acceptance._inspect_live_model",
               AsyncMock(return_value=_model_state(**changes))):
        result = asyncio.run(_wait_for_live_model(_model_state(), _model_state(), timeout_s=0))
    assert result["ok"]
    assert result["restarted"]


def test_last_case_cannot_hide_model_restart():
    args = build_parser().parse_args([
        "--mode", "live-text", "--keep-going", "--no-write", "--only-case", "nod_head_twice",
    ])
    runner = AsyncMock(return_value={"ok": True, "errors": [], "turns": [{"ok": True}]})
    with patch("scripts.general_ability_acceptance._live_model_binding", return_value=_model_state()), \
         patch("scripts.general_ability_acceptance._inspect_live_model",
               AsyncMock(side_effect=[_model_state(), _model_state(restart_count=1)])), \
         patch("scripts.general_ability_acceptance._run_live_case", runner):
        report = asyncio.run(run_live_text(args))
    assert report["ok"] is False
    assert report["integrity_failures"][0]["failure_class"] == "model_changed_or_unavailable_at_cohort_end"


@pytest.mark.parametrize("blink_start,extra,reason", [
    ("03", None, None), ("05", None, "execution overlap"),
    ("03", "wave", "soridormi.wave_hand"), ("03", "decoration", "execution overlap"),
])
def test_simultaneous_scenario_requires_execution_overlap(blink_start, extra, reason):
    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes for ref in ability.live_text_cases
                if ref.case.case_id == "look_while_blinking_twice")
    capabilities = [
        {"request_id": "gaze", "capability_id": "soridormi.look_at_person", "capability_version": "1", "args": {"duration_s": 3}},
        {"request_id": "blink", "capability_id": "soridormi.blink_eyes", "capability_version": "1", "args": {"count": 2}},
    ]
    for capability in capabilities:
        capability["metadata"] = {"source_goal_ids": ["goal"]}
    if extra == "decoration":
        capabilities[1]["metadata"] = {"auxiliary_plan_activity": True}
    results = [
        {**capabilities[0], "status": "completed", "started_at": "2026-09-22T14:15:02Z", "finished_at": "2026-09-22T14:15:05Z"},
        {**capabilities[1], "status": "completed", "started_at": f"2026-09-22T14:15:{blink_start}Z", "finished_at": "2026-09-22T14:15:06Z"},
    ]
    if extra == "wave":
        wave = {"request_id": "wave", "capability_id": "soridormi.wave_hand", "capability_version": "1",
                "metadata": {"auxiliary_plan_activity": True}, "args": {}}
        capabilities.append(wave)
        results.append({**wave, "status": "completed"})
    errors = validate_live_text_result(case, {
        "interaction_response": {"capabilities": capabilities, "speech": []},
        "execution": {"results": results}, "preview_only": False,
    })
    assert not errors if reason is None else any(reason in error for error in errors)


@pytest.mark.parametrize("status", [None, "open", "abandoned", "satisfied"])
def test_spoken_answer_does_not_hide_unfinished_created_goal(status):
    case = TextScenarioCase(case_id="answer_completion", text="Answer the question.",
                            expect_created_goals_satisfied=True)
    summary = {
        "interaction_response": {"speech": [], "capabilities": []},
        "preview_only": False,
        "cognitive_runtime": {"goal_association": {"new_goals": [{"goal_id": "goal:answer"}]}},
        "session_state": {"scheduled_tts": 1, "played_tts": 1, "queued_tts": 0,
                          "workflow_events": [{"event": "tts_schedule", "message": "order=1 text='The answer.'"},
                                              {"event": "playback_end", "message": "order=1"}]},
    }
    if status is not None:
        summary["final_goal_snapshots"] = [
            {"goal": {"goal_id": "goal:answer", "responsibility_status": status}},
            {"goal": {"goal_id": "unrelated", "responsibility_status": "open"}},
        ]
    errors = validate_live_text_result(case, summary)
    assert (errors == []) == (status == "satisfied"), errors
    if status != "satisfied":
        assert any("Goal" in error for error in errors)


@pytest.mark.parametrize("case_id", [
    "qualification_identity_en_warm_latency", "qualification_identity_zh_warm_latency",
])
@pytest.mark.parametrize("status", [None, "open", "satisfied"])
@pytest.mark.parametrize("decision_ms", [1000, 2500])
def test_identity_delivery_requires_goal_completion_without_planner_work(
    case_id, status, decision_ms,
):
    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == case_id)
    social = {"semantic_owner": "social_cognition", "disposition": "communicate",
              "activities": [{"activity_id": "identity", "function": "respond",
                              "text": "I'm Chromie."}]}
    summary = {
        "interaction_response": {"speech": [{"text": "I'm Chromie."}],
                                 "capabilities": [],
                                 "metadata": {"social_cognition_resolution": social}},
        "preview_only": False,
        "cognitive_runtime": {"goal_association": {"new_goals": [{"goal_id": "identity"}]}},
        "session_state": {"cognitive_workflow_stages": [{
            "stage": "social_cognition", "status": "accepted", "output": social,
            "started_elapsed_ms": 0, "finished_elapsed_ms": decision_ms,
            "duration_ms": decision_ms,
        }], "workflow_events": [
            {"event": "cognitive_core_done", "elapsed_ms": 0},
            {"event": "playback_start", "elapsed_ms": decision_ms + 100},
        ]},
    }
    if status is not None:
        summary["final_goal_snapshots"] = [{
            "goal": {"goal_id": "identity", "responsibility_status": status},
        }]
    errors = validate_live_text_result(case, summary, assertion_scope="full")
    assert not any("terminal Plan omitted" in error for error in errors), errors
    assert any("Goal" in error for error in errors) is (status != "satisfied"), errors
    assert any("commitment exceeded target" in error for error in errors) is (decision_ms > 2000), errors
    assert (errors == []) == (status == "satisfied" and decision_ms <= 2000), errors


@pytest.mark.parametrize("stage", ["must_pass", "core"])
@pytest.mark.parametrize("failure", [
    {"turn_id": "scenario-turn", "sid": "cbe8a87b", "cognitive_runtime": {"status": "error", "metadata": {
        "failure_domain": "model_contract", "failure_class": "fast_stream_contract_invalid",
        "failure_stage": "fast_planner_stream", "turn_id": "cbe8a87b",
    }}},
    {"cognitive_runtime": {"status": "failed", "metadata": {"failure_domain": "service"}}},
    {"session_state": {"workflow_events": [{"event": "llm_output_truncated"}]}},
    {"cognitive_runtime": {"status": "applied"}, "session_state": {
        "cognitive_workflow_stages": [{"stage": "fast_planner_evidence_reentry", "status": "failed"}]}},
    {"cognitive_runtime": {"status": "applied"}, "session_state": {
        "cognitive_workflow_stages": [{"stage": "planner_deep_pass_evidence_reentry", "status": "failed"}]}},
    {"status_before": {"safe_idle": False}},
    {"status_after": {"safe_idle": False}},
    {"harness_failure": {"failure_domain": "preflight", "failure_class": "preflight_rejected"},
     "sid": None, "cognitive_runtime": None, "execution": None, "status_after": None},
    {"diagnostic_evaluation": {"metrics": {"goal_omission_rate": 0.5}}},
    {"diagnostic_evaluation": {"metrics": {"provenance_attachment_rejected": True}}},
    {"diagnostic_evaluation": {"metrics": {"unsupported_evidence_claim_count": 1}}},
    {"turns": [{"turn_id": "first", "cognitive_runtime": {
        "status": "error", "metadata": {"failure_domain": "model_contract"},
    }}]},
    TimeoutError("case deadline"),
    ConnectionError("service unavailable"),
])
def test_live_cohort_stops_before_next_case_on_integrity_failure(stage, failure):
    args = build_parser().parse_args(["--mode", "live-text", "--stage", stage, "--no-write"])
    # Even a superficially passing summary cannot override retained hard evidence.
    result = {"ok": True, "errors": [], **copy.deepcopy(failure)} if isinstance(failure, dict) else failure
    runner = AsyncMock(side_effect=[result] if isinstance(result, Exception) else None,
                       return_value=result)
    with patch("scripts.general_ability_acceptance._run_live_case", runner):
        report = asyncio.run(run_live_text(args))
    assert runner.await_count == 1
    assert report["ok"] is False
    assert report["qualification_complete"] is False
    assert report["cohort_complete"] is False
    assert report["case_count"] == 1
    assert report["skipped_case_count"] == report["planned_case_count"] - 1
    assert report["integrity_stop"]["case_id"] == report["cases"][0]["case_id"]
    assert report["stage_results"][0]["status"] == "incomplete"
    assert len({item["case_id"] for item in report["skipped_cases"]}) == report["skipped_case_count"]
    if isinstance(failure, dict) and failure.get("harness_failure"):
        assert report["integrity_stop"]["failure_domain"] == "preflight"
        assert report["integrity_stop"]["failure_class"] == "preflight_rejected"
    if isinstance(failure, dict) and failure.get("sid") == "cbe8a87b":
        assert report["integrity_stop"]["turn_id"] == "cbe8a87b"
        assert report["integrity_stop"]["scenario_turn_id"] == "scenario-turn"
        assert report["integrity_stop"]["sid"] == "cbe8a87b"


@pytest.mark.parametrize("failure", [
    {"ok": False, "errors": ["wrong requested effect"]},
    {"ok": True, "errors": [], "cognitive_runtime": {"status": "error", "metadata": {
        "failure_domain": "model_contract", "failure_class": "fast_stream_contract_invalid",
    }}},
    {"ok": True, "errors": [], "status_after": {"safe_idle": False}},
    TimeoutError("case deadline"),
    ConnectionError("service unavailable"),
])
def test_live_keep_going_attempts_all_cases_without_erasing_failure(failure):
    args = build_parser().parse_args(["--mode", "live-text", "--keep-going", "--no-write"])
    runner = AsyncMock(side_effect=[copy.deepcopy(failure)] + [
        {"ok": True, "errors": []} for _ in range(100)
    ])
    with patch("scripts.general_ability_acceptance._run_live_case", runner):
        report = asyncio.run(run_live_text(args))
    assert runner.await_count == report["planned_case_count"]
    assert report["case_count"] == report["planned_case_count"]
    assert report["case_attempt_coverage_percent"] == 100.0
    assert report["failed"] == 1
    assert report["passed"] == report["planned_case_count"] - 1
    assert report["pass_rate_percent"] == round(100 * report["passed"] / report["planned_case_count"], 2)
    assert report["ok"] is False
    assert report["qualification_complete"] is False
    assert report["cases"][0]["ok"] is False
    assert report["skipped_cases"] == []
    assert report["integrity_stop"] is None
    assert report["stopped_after_stage"] is None
    if isinstance(failure, Exception) or failure.get("ok"):
        assert len(report["integrity_failures"]) == 1
        assert report["cases"][0]["integrity_failure"] == report["integrity_failures"][0]


def test_live_keep_going_does_not_enable_unsupervised_physical_testing():
    args = build_parser().parse_args([
        "--mode", "live-text", "--keep-going", "--allow-non-sim", "--no-write",
    ])
    with patch("scripts.general_ability_acceptance._run_live_case", AsyncMock()) as runner:
        with pytest.raises(ValueError, match="simulator"):
            asyncio.run(run_live_text(args))
    runner.assert_not_awaited()


def test_live_cohort_retains_stop_and_unrun_coverage_in_reviewer_packet(tmp_path):
    identity = tmp_path / "identity.json"
    identity.write_text(json.dumps({"identity_sha256": "fixture-only"}))
    args = build_parser().parse_args([
        "--mode", "live-text", "--execute", "--runtime-identity", str(identity),
        "--evidence-dir", str(tmp_path / "evidence"),
    ])
    runner = AsyncMock(return_value={"ok": True, "errors": [], "status_after": None})
    with patch("scripts.general_ability_acceptance._run_live_case", runner):
        report = asyncio.run(run_live_text(args))
    assert runner.await_count == 1
    assert report["integrity_stop"]["failure_domain"] == "safe_idle"
    for path in (tmp_path / "evidence" / "summary.json", tmp_path / "evidence" / "reviewer-packet" / "summary.json"):
        retained = json.loads(path.read_text())
        assert retained["cohort_complete"] is False
        assert retained["planned_case_count"] == report["planned_case_count"]
        assert retained["skipped_cases"] == report["skipped_cases"]
        assert retained["integrity_stop"] == report["integrity_stop"]


@pytest.mark.parametrize("execute", [False, True])
def test_live_cohort_finishes_all_selected_cases_without_integrity_failure(execute):
    args = build_parser().parse_args(["--mode", "live-text", "--no-write"])
    args.execute = execute
    safe = {"safe_idle": True, "active_task": None, "fallen": False, "emergency_stop": False}
    runner = AsyncMock(side_effect=lambda *args: {
        "ok": True, "errors": [], "status_before": safe,
        "status_after": safe if execute else None,
    })
    with patch("scripts.general_ability_acceptance._run_live_case", runner):
        report = asyncio.run(run_live_text(args))
    assert runner.await_count == report["planned_case_count"]
    assert report["cohort_complete"] is True
    assert report["ok"] is True
    assert report["integrity_stop"] is None
    assert report["skipped_cases"] == []
    assert report["qualification_complete"] is False  # Semantic review is still pending.


class GeneralAbilityAcceptanceTests(unittest.TestCase):
    def test_speech_text_includes_completed_detached_result_delivery(self) -> None:
        summary = {
            "interaction_response": {"speech": []},
            "user_outcome": {
                "observations": [
                    {
                        "type": "speech.output",
                        "status": "completed",
                        "text": "I looked at you, then blinked twice.",
                    },
                    {
                        "type": "speech.output",
                        "status": "failed",
                        "text": "This was never delivered.",
                    },
                ]
            },
        }

        self.assertEqual(
            _speech_text(summary),
            "I looked at you, then blinked twice.",
        )

    def test_runtime_provenance_is_revision_bound_for_target_closure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime-identity.json"
            path.write_text(
                json.dumps(
                    {
                        "identity_sha256": "identity-digest",
                        "chromie": {
                            "revision": "revision-1",
                            "dirty": False,
                            "source_tree_sha256": "tree-digest",
                        },
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                _runtime_provenance(path),
                {
                    "chromie_revision": "revision-1",
                    "chromie_dirty": False,
                    "source_tree_sha256": "tree-digest",
                    "runtime_identity_sha256": "identity-digest",
                },
            )

    def test_live_runner_refuses_a_second_orchestrator_owner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = Path(temp_dir) / "orchestrator.lock"
            with patch.dict(
                os.environ,
                {"ORCH_LOCK_FILE": str(lock_path)},
            ):
                with _exclusive_orchestrator_lock():
                    with self.assertRaisesRegex(
                        RuntimeError,
                        "another Orchestrator is running",
                    ):
                        with _exclusive_orchestrator_lock():
                            self.fail("nested Host lock unexpectedly succeeded")

    def test_default_library_discovers_self_describing_scenarios(self) -> None:
        manifest = load_scenario_library()
        self.assertEqual(manifest.live_root, DEFAULT_LIVE_SCENARIO_ROOT.resolve())

        ability_ids = {item.ability_id for item in manifest.ability_classes}

        self.assertIn("robust_intent_understanding", ability_ids)
        self.assertIn("stable_capability_grounding", ability_ids)
        self.assertIn("natural_uncertainty_handling", ability_ids)
        self.assertIn("composable_action_planning", ability_ids)
        self.assertIn("truthful_embodied_speech", ability_ids)
        self.assertIn("evidence_coverage_and_claim_discipline", ability_ids)
        self.assertIn("multi_goal_daily_life", ability_ids)
        self.assertIn(
            "evidence_bound_cognitive_turn_closure",
            ability_ids,
        )
        self.assertIn("human_like_cognitive_continuity", ability_ids)
        self.assertIn("planner_goal_semantic_quality", ability_ids)
        self.assertIn("workdag_multi_goal_revision_integrity", ability_ids)
        self.assertIn("continuous_cognition_recovery", ability_ids)
        self.assertEqual(validate_library(manifest), [])
        self.assertGreaterEqual(len(level_a_keys(manifest.ability_classes)), 20)
        live_ids = live_case_ids(manifest.ability_classes)
        self.assertIn("wal_forward_typo_walk", live_ids)
        self.assertIn("multi_goal_look_then_blink", live_ids)
        self.assertIn("weather_then_chinese_walk_blink_song", live_ids)
        self.assertIn("beijing_rain_evidence_bound_result", live_ids)
        self.assertIn("qualification_human_continuity_continue_walk", live_ids)
        self.assertIn("qualification_planner_weather_evidence", live_ids)
        self.assertIn("qualification_workdag_walk_blink_once", live_ids)
        self.assertIn("qualification_continuous_weather_reentry", live_ids)
        self.assertIn("standalone_greeting_one_natural_reply", live_ids)
        self.assertIn("weather_rain_followup_after_completed_lookup", live_ids)
        self.assertFalse(
            (DEFAULT_LEVEL_A_SCENARIO_ROOT / "general_ability_acceptance.json").exists()
        )
        self.assertEqual(
            [(stage.stage_id, len(stage.scenario_paths)) for stage in manifest.stages],
            [("must_pass", 65), ("core", 26), ("challenge", 8)],
        )
        self.assertEqual(len(live_ids), 99)
        self.assertNotIn("tianxin_ambiguous_tool", live_ids)
        self.assertEqual(
            len({ref.source_path for ability in manifest.ability_classes for ref in ability.live_text_cases}),
            99,
        )
        generated = [
            ref
            for ability in manifest.ability_classes
            for ref in ability.live_text_cases
            if ref.provenance.get("batch_id") == "common_must_pass_2026_08_28"
        ]
        self.assertEqual(len(generated), 25)
        self.assertTrue(
            all(
                ref.provenance
                == {
                    "origin": "codex_generated_common_scene",
                    "batch_id": "common_must_pass_2026_08_28",
                    "derived_from_existing_scenario": False,
                }
                for ref in generated
            )
        )
        for ability in manifest.ability_classes:
            for ref in ability.live_text_cases:
                self.assertIsNotNone(ref.source_path)
                source = json.loads(ref.source_path.read_text(encoding="utf-8"))
                serialized = json.dumps(source)
                self.assertNotIn("expected_speech_any", serialized)
                self.assertNotIn("expected_speech_all", serialized)
                self.assertNotIn("forbidden_speech_any", serialized)
                self.assertNotIn("ability_class", source)
                self.assertEqual(
                    source["general_ability"]["memberships"][0]["id"],
                    ability.ability_id,
                )
                self.assertEqual(source["oracle_policy"]["mode"], "hybrid")
                self.assertTrue(source["review_rubric"]["primary_outcomes"])
            for ref in ability.level_a_scenarios:
                self.assertIsNotNone(ref.source_path)
                source = json.loads(ref.source_path.read_text(encoding="utf-8"))
                membership_ids = {
                    item["id"]
                    for item in source["general_ability"]["memberships"]
                }
                self.assertIn(ability.ability_id, membership_ids)

    def test_library_rejects_first_turn_previous_speech_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            live_root = root / "live"
            level_a_root = root / "level-a"
            case_path = live_root / "must_pass" / "continuity" / "invalid_first_turn_history.json"
            case_path.parent.mkdir(parents=True)
            case_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "chromie_general_ability_live_text",
                        "id": "invalid_first_turn_history",
                        "stage": "must_pass",
                        "difficulty": "easy",
                        "general_ability": {
                            "memberships": [
                                {
                                    "id": "continuity",
                                    "title": "Continuity",
                                    "general_rule": "Preserve dialogue history.",
                                    "rationale": "Preserve actual dialogue history.",
                                    "root_cause_boundaries": ["dialogue_state"],
                                }
                            ]
                        },
                        "oracle_policy": {
                            "mode": "hybrid",
                            "deterministic_sources": ["runtime_contracts"],
                            "semantic_dimensions": ["dialogue_continuity"],
                            "semantic_blocking": True,
                        },
                        "review_rubric": {
                            "dimensions": ["dialogue_continuity"],
                            "primary_outcomes": ["Preserve actual dialogue history."],
                        },
                        "turns": [
                            {
                                "id": "first",
                                "text": "What did you say?",
                                "forbid_repeat_of_previous_speech": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            manifest = load_scenario_library(live_root, level_a_root)
            errors = validate_library(manifest, validate_level_a_sources=False)
        self.assertTrue(any("previous-speech comparison" in item for item in errors))

    def test_live_validation_requires_structured_pending_work_speech(self) -> None:
        case = TextScenarioCase(
            case_id="weather",
            text="今天北京下雨了没有？",
            require_speech=False,
            require_social_communicative_act=True,
            expected_social_communicative_functions=("acknowledge",),
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "preview_only": True,
            "cognitive_runtime": {},
        }

        missing = validate_live_text_result(case, _social_test_summary(summary))
        self.assertTrue(any("omitted" in item for item in missing))

        summary["cognitive_runtime"]["fast_advance"] = {
            "activities": [
                {
                    "activity_id": "a1",
                    "role": "progress",
                    "speech_act": "acknowledge_and_check",
                    "progress_kind": "check_information",
                    "source_responsibility_refs": ["r1"],
                }
            ]
        }
        self.assertEqual(validate_live_text_result(case, _social_test_summary(summary)), [])

    def test_live_validation_accepts_current_progress_communicative_act(self) -> None:
        case = TextScenarioCase(
            case_id="weather",
            text="哎，今天上午重庆会不会下雨？",
            require_speech=False,
            require_social_communicative_act=True,
            expected_social_communicative_functions=("acknowledge",),
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "preview_only": False,
            "cognitive_runtime": {
                "fast_advance": {
                    "activities": [
                        {
                            "activity_id": "a1",
                            "role": "progress",
                            "speech_act": "acknowledge_and_check",
                            "progress_kind": "check_information",
                            "source_responsibility_refs": ["r1"],
                        }
                    ]
                },
                "metadata": {
                    "fast_communicative_realization_status": "planner_owned"
                },
            },
        }

        self.assertEqual(validate_live_text_result(case, _social_test_summary(summary)), [])

    def test_live_validation_gates_fast_commit_and_goal_evidence_reentry(self) -> None:
        case = TextScenarioCase(
            case_id="weather",
            text="哎，今天上午重庆会不会下雨？",
            require_speech=False,
            require_fast_planner_evidence_reentry=True,
            require_work_held_until_canonical_validation=True,
            require_canonical_work_reconciliation=True,
            max_warm_sc_decision_ms=2000,
            max_warm_sc_to_playback_start_ms=3000,
        )
        summary = {
            "preview_only": False,
            "speaker": False,
            "timings_ms": {"user_meaning_interpretation_ms": 400.0},
            "interaction_response": {"speech": [], "capabilities": []},
            "cognitive_runtime": {
                "timings_ms": {"fast_planner_commit": 600.0},
                "metadata": {
                    "fast_capability_activity_status": (
                        "deferred_until_canonical_validation"
                    ),
                    "work_reconciliation_required": True,
                },
            },
            "session_state": {
                "cognitive_workflow_stages": [
                    {
                        "stage": "social_cognition",
                        "status": "accepted",
                        "output": {"semantic_owner": "social_cognition", "disposition": "communicate", "activities": [{"text": "Hello."}]},
                        "started_elapsed_ms": 500.0,
                        "duration_ms": 600.0,
                        "finished_elapsed_ms": 1100.0,
                    },
                    {
                        "stage": "fast_planner_evidence_reentry",
                        "status": "resolved",
                    },
                ],
                "workflow_events": [
                    {"event": "session_start", "elapsed_ms": 0.0},
                    {
                        "event": "cognitive_core_done",
                        "elapsed_ms": 500.0,
                    },
                    {"event": "tts_schedule", "elapsed_ms": 1102.0},
                    {
                        "event": "tts_first_provider_pcm",
                        "elapsed_ms": 3390.0,
                    },
                    {"event": "playback_start", "elapsed_ms": 3400.0},
                ],
            },
        }

        self.assertEqual(validate_live_text_result(case, summary), [])
        evidence = summary["social_response_timing_evidence"]
        self.assertEqual(
            evidence["derived"]["sc_decision_ms"],
            600.0,
        )
        self.assertEqual(
            evidence["derived"]["sc_to_playback_start_ms"],
            2300.0,
        )
        self.assertEqual(
            evidence["derived"]["user_meaning_interpretation_plus_sc_duration_ms"],
            1000.0,
        )
        self.assertFalse(evidence["claim_limits"]["audible_speaker_proven"])

        premature_summary = json.loads(json.dumps(summary))
        premature_summary["cognitive_runtime"]["metadata"][
            "fast_capability_activity_status"
        ] = "completed_before_canonical_dispatch:completed"
        errors = validate_live_text_result(case, premature_summary)
        self.assertTrue(
            any("crossed the complete Work validation boundary" in item for item in errors),
            errors,
        )

        unreconciled_summary = json.loads(json.dumps(summary))
        unreconciled_summary["cognitive_runtime"]["metadata"][
            "work_reconciliation_required"
        ] = False
        errors = validate_live_text_result(case, unreconciled_summary)
        self.assertTrue(
            any("Work reconciliation did not run" in item for item in errors),
            errors,
        )

        queued_summary = json.loads(json.dumps(summary))
        # SC itself takes 600 ms, but it started 1.5 s after the UMI handoff:
        # the warm budget is handoff-to-commitment, so the queue wait counts.
        queued_summary["session_state"]["workflow_events"][1]["elapsed_ms"] = 0.0
        queued_summary["session_state"]["cognitive_workflow_stages"][0].update(
            {"started_elapsed_ms": 1500.0, "finished_elapsed_ms": 2100.0}
        )
        errors = validate_live_text_result(case, queued_summary)
        queued_derived = queued_summary["social_response_timing_evidence"]["derived"]
        self.assertEqual(queued_derived["sc_decision_ms"], 600.0)
        self.assertEqual(queued_derived["umi_handoff_to_sc_commitment_ms"], 2100.0)
        self.assertTrue(
            any("UMI handoff to Social Cognition commitment exceeded" in item for item in errors),
            errors,
        )

        slow_summary = json.loads(json.dumps(summary))
        slow_summary["session_state"]["workflow_events"][-1]["elapsed_ms"] = 4500.0
        errors = validate_live_text_result(case, slow_summary)
        self.assertTrue(
            any("commitment to first playback" in item for item in errors),
            errors,
        )

    def test_fast_timing_evidence_keeps_absolute_and_duration_axes_separate(self) -> None:
        summary = {
            "speaker": False,
            "timings_ms": {"user_meaning_interpretation_ms": 826.2},
            "session_state": {
                "cognitive_workflow_stages": [
                    {
                        "stage": "social_cognition",
                        "status": "accepted",
                        "output": {"semantic_owner": "social_cognition", "disposition": "communicate", "activities": [{"text": "Hello."}]},
                        "started_elapsed_ms": 1300.879,
                        "duration_ms": 1062.218,
                        "finished_elapsed_ms": 2363.097,
                    }
                ],
                "workflow_events": [
                    {"event": "session_start", "elapsed_ms": 0.266},
                    {
                        "event": "cognitive_core_done",
                        "elapsed_ms": 1299.678,
                    },
                    {"event": "tts_schedule", "elapsed_ms": 2366.437},
                    {
                        "event": "tts_first_provider_pcm",
                        "elapsed_ms": 4857.717,
                    },
                    {"event": "playback_start", "elapsed_ms": 4859.329},
                ],
            },
        }

        evidence = _social_response_timing_evidence(summary)

        self.assertEqual(
            evidence["derived"]["sc_decision_ms"],
            1062.218,
        )
        self.assertEqual(
            evidence["derived"]["sc_to_playback_start_ms"],
            2496.232,
        )
        self.assertEqual(
            evidence["derived"]["session_start_to_sc_ms"],
            2362.831,
        )
        self.assertEqual(
            evidence["derived"]["user_meaning_interpretation_plus_sc_duration_ms"],
            1888.418,
        )
        self.assertFalse(
            evidence["claim_limits"]["duration_sum_is_absolute_anchor"]
        )

    def test_reviewer_packet_binds_source_runtime_profile_and_raw_timeline(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "evidence"
            runtime_identity_path = Path(temp_dir) / "runtime-identity.json"
            runtime_identity_path.write_text(
                json.dumps(
                    {
                        "identity_sha256": "i" * 64,
                        "chromie": {
                            "revision": "a" * 40,
                            "dirty": False,
                            "source_tree_sha256": "s" * 64,
                        },
                        "runtime_profile": {
                            "active_profile": "rtx5090",
                            "active_validation_profile": "target",
                            "fingerprint": "f" * 64,
                            "sha256": "p" * 64,
                        },
                    }
                ),
                encoding="utf-8",
            )
            timing = {
                "schema_version": 1,
                "clock": "session_relative_monotonic_elapsed_ms",
                "raw": {
                    "social_cognition_started_elapsed_ms": 100.0,
                    "social_cognition_finished_elapsed_ms": 900.0,
                    "first_playback_start_elapsed_ms": 2500.0,
                },
                "derived": {
                    "sc_decision_ms": 800.0,
                    "sc_to_playback_start_ms": 1600.0,
                },
            }
            metadata = _write_reviewer_packet(
                root=root,
                runtime_identity_path=runtime_identity_path,
                run_summary={
                    "ok": True,
                    "mode": "live-text",
                    "evidence_level": "C",
                    "claim_scope": "injected text only",
                    "execute": True,
                    "speaker": False,
                    "assertion_scope": "full",
                    "goal_driven_runtime": "apply",
                    "passed": 1,
                    "failed": 0,
                    "cases": [
                        {
                            "case_id": "weather",
                            "ability_class": "truthful_embodied_speech",
                            "ok": True,
                            "errors": [],
                            "social_response_timing_evidence": timing,
                        }
                    ],
                },
            )

            packet = root / "reviewer-packet"
            summary = json.loads((packet / "summary.json").read_text())
            timeline = json.loads((packet / "timeline.json").read_text())
            manifest = json.loads((packet / "manifest.json").read_text())
            self.assertEqual(summary["input_channel"], "injected_text")
            self.assertFalse(summary["speaker"])
            self.assertEqual(
                summary["source_identity"]["source_tree_sha256"],
                "s" * 64,
            )
            self.assertEqual(
                timeline["cases"][0]["raw"][
                    "social_cognition_finished_elapsed_ms"
                ],
                900.0,
            )
            self.assertEqual(manifest["source_revision"], "a" * 40)
            self.assertTrue((packet / "collection-report.json").is_file())
            self.assertTrue((packet / "SHA256SUMS").is_file())
            self.assertEqual(metadata["file_count"], 6)

    def test_live_validation_can_forbid_pre_effect_communicative_act(self) -> None:
        case = TextScenarioCase(
            case_id="weather",
            text="今天北京下雨了没有？",
            require_speech=False,
            forbid_social_communicative_act=True,
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "preview_only": True,
            "cognitive_runtime": {
                "fast_advance": {
                    "activities": [
                        {
                            "role": "progress",
                            "speech_act": "acknowledge_and_check",
                        }
                    ]
                }
            },
        }

        errors = validate_live_text_result(case, _social_test_summary(summary))
        self.assertTrue(any("forbidden pre-effect" in item for item in errors))

        summary["cognitive_runtime"]["fast_advance"] = {"activities": []}
        self.assertEqual(validate_live_text_result(case, _social_test_summary(summary)), [])

    def test_live_validation_can_require_complete_silence(self) -> None:
        case = TextScenarioCase(
            case_id="silent_motion",
            text="别说话，过来。",
            require_speech=False,
            expect_no_speech=True,
            forbid_social_communicative_act=True,
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "session_state": {
                "scheduled_tts": 1,
                "played_tts": 1,
                "queued_tts": 0,
            },
            "preview_only": False,
            "cognitive_runtime": {},
        }

        errors = validate_live_text_result(case, summary)
        self.assertTrue(any("required silence" in item for item in errors))

        summary["session_state"] = {
            "scheduled_tts": 0,
            "played_tts": 0,
            "queued_tts": 0,
        }
        self.assertEqual(validate_live_text_result(case, summary), [])

    def test_live_validation_can_require_executed_safe_idle(self) -> None:
        case = TextScenarioCase(
            case_id="stop_active_motion",
            text="停下！",
            require_speech=False,
            expect_no_speech=True,
            require_safe_idle=True,
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "preview_only": False,
            "status_after": {
                "safe_idle": False,
                "active_task": "walk-1",
                "emergency_stop": False,
                "fallen": False,
            },
            "cognitive_runtime": {},
        }

        errors = validate_live_text_result(case, summary)
        self.assertTrue(any("safe-idle final state" in item for item in errors))

        summary["status_after"] = {
            "safe_idle": True,
            "active_task": None,
            "emergency_stop": False,
            "fallen": False,
        }
        self.assertEqual(validate_live_text_result(case, summary), [])

        summary["preview_only"] = True
        errors = validate_live_text_result(case, summary)
        self.assertTrue(any("preview output is insufficient" in item for item in errors))

    def test_manifest_rejects_contradictory_fast_communicative_act_policy(self) -> None:
        manifest = load_scenario_library()
        ability = manifest.ability_classes[0]
        contradictory = TextScenarioCase(
            case_id="contradictory",
            text="Check something.",
            require_social_communicative_act=True,
            forbid_social_communicative_act=True,
        )
        patched_ability = replace(
            ability,
            live_text_cases=(
                *ability.live_text_cases,
                LiveCaseRef(case=contradictory),
            ),
        )
        patched_manifest = replace(
            manifest,
            ability_classes=(patched_ability, *manifest.ability_classes[1:]),
        )

        errors = validate_library(patched_manifest, validate_level_a_sources=False)
        self.assertTrue(any("both required and forbidden" in item for item in errors))

    def test_live_validation_counts_played_fast_complete_response_as_speech(self) -> None:
        case = TextScenarioCase(
            case_id="fast_complete_response",
            text="I am tired.",
            expected_speech_any=("rest",),
            expect_no_capabilities=True,
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "cognitive_runtime": {
                "metadata": {
                    "retired_frame_fixture": {
                        "activity": {
                            "role": "complete_response",
                            "text": "You sound tired; get some rest.",
                        }
                    }
                }
            },
            "session_state": {
                "scheduled_tts": 1,
                "played_tts": 1,
                "queued_tts": 0,
            },
        }

        summary["session_state"]["workflow_events"] = [{"event": "tts_schedule", "message": "order=1 text='You sound tired; get some rest.'"}, {"event": "playback_end", "message": "order=1"}]
        self.assertEqual(validate_live_text_result(case, summary), [])

    def test_live_validation_counts_played_fast_progress_as_speech(self) -> None:
        case = TextScenarioCase(
            case_id="fast_progress",
            text="刚才那个事情继续。",
            expected_speech_any=("往前走",),
        )
        summary = {
            "interaction_response": {"speech": [], "capabilities": []},
            "cognitive_runtime": {
                "metadata": {
                    "retired_frame_fixture": {
                        "activity": {
                            "role": "progress",
                            "text": "好，我接着往前走。",
                        }
                    }
                }
            },
            "session_state": {
                "scheduled_tts": 1,
                "played_tts": 1,
                "queued_tts": 1,
            },
        }

        summary["session_state"]["workflow_events"] = [{"event": "tts_schedule", "message": "order=1 text='好，我接着往前走。'"}, {"event": "playback_end", "message": "order=1"}]
        self.assertEqual(validate_live_text_result(case, summary), [])
        summary["session_state"]["played_tts"] = 0
        summary["session_state"]["workflow_events"] = []
        errors = validate_live_text_result(case, summary)
        self.assertTrue(any("speech missing" in item for item in errors))

    def test_previous_speech_repeat_requires_delivered_assistant_utterance(self) -> None:
        from scripts.general_ability_acceptance import _previous_speech_repeat_error

        previous = {
            "interaction_response": {"speech": []},
            "cognitive_runtime": {
                "metadata": {
                    "retired_frame_fixture": {
                        "activity": {
                            "role": "complete_response",
                            "text": "你好！有什么想聊的吗？",
                        }
                    }
                }
            },
        }
        correct = {
            "interaction_response": {
                "speech": [{"text": "我刚才说：你好！有什么想聊的吗？"}]
            }
        }
        wrong_speaker = {
            "interaction_response": {
                "speech": [{"text": "我刚才说：你好，Chromie。"}]
            }
        }

        previous["user_outcome"] = {"observations": [{"type": "speech.output", "status": "completed", "text": "你好！有什么想聊的吗？"}]}
        self.assertEqual(_previous_speech_repeat_error(previous, correct), "")
        self.assertIn(
            "did not repeat",
            _previous_speech_repeat_error(previous, wrong_speaker),
        )

    def test_manifest_rejects_contradictory_silence_policy(self) -> None:
        manifest = load_scenario_library()
        ability = manifest.ability_classes[0]
        contradictory = TextScenarioCase(
            case_id="contradictory_silence",
            text="Come here silently.",
            require_speech=True,
            expect_no_speech=True,
        )
        patched_ability = replace(
            ability,
            live_text_cases=(
                *ability.live_text_cases,
                LiveCaseRef(case=contradictory),
            ),
        )
        patched_manifest = replace(
            manifest,
            ability_classes=(patched_ability, *manifest.ability_classes[1:]),
        )

        errors = validate_library(patched_manifest, validate_level_a_sources=False)
        self.assertTrue(any("speech cannot be both required and forbidden" in item for item in errors))

    def test_retained_voice_incident_is_a_two_turn_live_episode(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item
            for item in manifest.ability_classes
            if item.ability_id == "composable_action_planning"
        )
        case = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "weather_then_chinese_walk_blink_song"
        )

        self.assertEqual(len(case.turns), 2)
        self.assertEqual(case.turns[0].case_id, "weather_context")
        self.assertEqual(
            case.turns[0].expected_capabilities,
            ("chromie.weather.lookup",),
        )
        self.assertEqual(case.turns[1].language, "zh-CN")
        self.assertEqual(case.turns[1].min_new_goal_count, 3)
        self.assertEqual(case.turns[1].min_goal_outcome_count, 3)
        self.assertEqual(
            case.turns[1].forbidden_plan_agent_skills,
            (
                "chromie.grounded-external-information",
                "chromie.weather-information",
            ),
        )

    def test_library_summary_labels_scope_and_counts(self) -> None:
        manifest = load_scenario_library()

        summary = library_summary(manifest)

        self.assertTrue(summary["ok"], summary["errors"])
        self.assertEqual(summary["mode"], "check")
        self.assertGreater(summary["ability_class_count"], 0)
        self.assertGreater(summary["level_a_case_count"], 0)
        self.assertGreater(summary["live_text_case_count"], 0)

    def test_select_ability_classes_rejects_unknown_id(self) -> None:
        manifest = load_scenario_library()

        selected = select_ability_classes(manifest, ["deterministic_safety_controls"])

        self.assertEqual([item.ability_id for item in selected], ["deterministic_safety_controls"])
        with self.assertRaisesRegex(ValueError, "unknown ability class"):
            select_ability_classes(manifest, ["missing"])

    def test_live_stage_gate_finishes_must_pass_before_blocking_later_stages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            live_root = root / "live"
            level_a_root = root / "level-a"
            stage_cases = {
                "must_pass": ["must_one", "must_two"],
                "core": ["core_one"],
                "challenge": ["challenge_one"],
            }
            for stage_id, case_ids in stage_cases.items():
                for case_id in case_ids:
                    path = live_root / stage_id / "intent" / f"{case_id}.json"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(
                        json.dumps(
                            {
                                "schema_version": 1,
                                "kind": "chromie_general_ability_live_text",
                                "id": case_id,
                                "stage": stage_id,
                                "difficulty": "easy" if stage_id == "must_pass" else "medium",
                                "general_ability": {
                                    "memberships": [
                                        {
                                            "id": "intent",
                                            "title": "Intent",
                                            "general_rule": "Understand the selected test turns.",
                                            "rationale": "Understand this selected test turn.",
                                            "root_cause_boundaries": ["user_meaning_interpretation"],
                                        }
                                    ]
                                },
                                "text": case_id,
                                "expect_no_capabilities": True,
                                "oracle_policy": {
                                    "mode": "hybrid",
                                    "deterministic_sources": ["runtime_contracts"],
                                    "semantic_dimensions": ["intent_understanding"],
                                    "semantic_blocking": True,
                                },
                                "review_rubric": {
                                    "dimensions": ["intent_understanding"],
                                    "primary_outcomes": ["Understand the selected test turn."],
                                },
                            }
                        ),
                        encoding="utf-8",
                    )
            args = build_parser().parse_args(
                [
                    "--mode",
                    "live-text",
                    "--scenario-root",
                    str(live_root),
                    "--level-a-scenario-root",
                    str(level_a_root),
                    "--no-write",
                ]
            )

            failing_runner = AsyncMock(
                side_effect=[
                    {"ok": False, "errors": ["hard failure"]},
                    {"ok": True, "errors": []},
                ]
            )
            with patch(
                "scripts.general_ability_acceptance._run_live_case",
                failing_runner,
            ):
                failed = asyncio.run(run_live_text(args))

            self.assertEqual(failing_runner.await_count, 2)
            self.assertEqual(
                [call.args[1].case_id for call in failing_runner.await_args_list],
                ["must_one", "must_two"],
            )
            self.assertEqual(failed["stopped_after_stage"], "must_pass")
            self.assertEqual(failed["skipped_case_count"], 2)
            self.assertEqual(
                [item["status"] for item in failed["stage_results"]],
                ["hard_fail", "skipped", "skipped"],
            )

            passing_runner = AsyncMock(
                side_effect=[{"ok": True, "errors": []} for _ in range(4)]
            )
            with patch(
                "scripts.general_ability_acceptance._run_live_case",
                passing_runner,
            ):
                passed = asyncio.run(run_live_text(args))

            self.assertEqual(passing_runner.await_count, 4)
            self.assertIsNone(passed["stopped_after_stage"])
            self.assertEqual(passed["skipped_case_count"], 0)
            self.assertEqual(
                [item["status"] for item in passed["stage_results"]],
                ["hard_pass", "hard_pass", "hard_pass"],
            )

    def test_level_a_runner_discovers_selected_case_membership(self) -> None:
        args = build_parser().parse_args(
            [
                "--mode",
                "level-a",
                "--ability-class",
                "deterministic_safety_controls",
                "--only-case",
                "cognitive_turn_loop/active_stop_cancel_retains_outcome",
                "--no-write",
            ]
        )

        summary = run_level_a(args)

        self.assertTrue(summary["ok"], summary["errors"])
        self.assertEqual(summary["evidence_level"], "A")
        self.assertIn("deterministic file-backed evidence", summary["claim_scope"])
        self.assertEqual(summary["case_count"], 1)
        self.assertEqual(
            summary["ability_classes"][0]["id"],
            "deterministic_safety_controls",
        )
        self.assertEqual(
            summary["ability_classes"][0]["cases"][0]["key"],
            "cognitive_turn_loop/active_stop_cancel_retains_outcome",
        )


    def test_daily_multi_goal_level_a_class_passes(self) -> None:
        args = build_parser().parse_args(
            [
                "--mode",
                "level-a",
                "--ability-class",
                "multi_goal_daily_life",
                "--no-write",
            ]
        )

        summary = run_level_a(args)

        self.assertTrue(summary["ok"], summary["errors"])
        self.assertEqual(summary["case_count"], 10)
        self.assertEqual(summary["passed"], 10)

    def test_evidence_bound_cognitive_turn_closure_level_a_class_passes(
        self,
    ) -> None:
        args = build_parser().parse_args(
            [
                "--mode",
                "level-a",
                "--ability-class",
                "evidence_bound_cognitive_turn_closure",
                "--no-write",
            ]
        )

        summary = run_level_a(args)

        self.assertTrue(summary["ok"], summary["errors"])
        self.assertEqual(summary["evidence_level"], "A")
        self.assertEqual(summary["case_count"], 6)
        self.assertEqual(summary["passed"], 6)
        self.assertIn(
            "deterministic file-backed evidence",
            summary["claim_scope"],
        )

    def test_live_case_namespace_can_select_goal_driven_runtime(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item for item in manifest.ability_classes
            if item.ability_id == "multi_goal_daily_life"
        )
        case = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "multi_goal_look_then_blink"
        )
        args = build_parser().parse_args(
            [
                "--mode",
                "live-text",
                "--goal-driven-runtime",
                "apply",
                "--soridormi-repo",
                "/tmp/soridormi-checkout",
                "--no-write",
            ]
        )

        namespace = _live_case_namespace(args, case, Path("/tmp/multi-goal"))

        self.assertTrue(namespace.cognitive_runtime)
        self.assertEqual(namespace.soridormi_repo, "/tmp/soridormi-checkout")
        self.assertNotIn(case.case_id, namespace.conversation_id)
        self.assertEqual(
            namespace.conversation_id,
            _live_case_namespace(args, case, Path("/tmp/other-evidence")).conversation_id,
        )
        self.assertNotEqual(
            namespace.conversation_id,
            _live_case_namespace(args, replace(case, case_id="unrelated_case"),
                                 Path("/tmp/multi-goal")).conversation_id,
        )
        self.assertEqual(args.assertion_scope, "user-outcome")
        self.assertEqual(namespace.expect_capability, [])
        self.assertEqual(
            [item["type"] for item in case.expected_observations],
            ["social_attention.gaze", "social_attention.blink"],
        )

        full_args = build_parser().parse_args(
            ["--mode", "live-text", "--assertion-scope", "full"]
        )
        full_namespace = _live_case_namespace(
            full_args, case, Path("/tmp/multi-goal-full")
        )
        self.assertEqual(
            full_namespace.expect_capability,
            ["soridormi.look_at_person", "soridormi.blink_eyes"],
        )
        self.assertEqual(case.expected_terminal_planner_tier, "fast")
        self.assertEqual(case.expected_fast_planner_path, "terminal")
        self.assertTrue(case.expect_no_fast_contract_failure)

    def test_live_validation_enforces_fast_terminal_path(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item
            for item in manifest.ability_classes
            if item.ability_id == "multi_goal_daily_life"
        )
        case = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "multi_goal_blink_and_joke"
        )
        summary = {
            "interaction_response": {
                "capabilities": [
                    {
                        "capability_id": "soridormi.blink_eyes",
                        "metadata": {},
                    }
                ],
                "speech": [{"text": "*Blinks twice* Why did the robot laugh?"}],
            },
            "cognitive_runtime": {
                # A missing tier is still a mismatch (there is one Planner tier).
                "terminal_plan": {},
                "metadata": {
                    "fast_planner_path": "contract_failure",
                    "stage_diagnostics": [
                        {
                            "stage": "fast_planner",
                            "failure_class": "structured_output_validation",
                        }
                    ],
                },
            },
        }

        errors = validate_live_text_result(case, summary, assertion_scope="full")

        self.assertTrue(any("terminal planner tier mismatch" in item for item in errors))
        self.assertTrue(any("Planner path mismatch" in item for item in errors))
        self.assertTrue(any("Planner contract failure" in item for item in errors))

    def test_user_outcome_scope_retains_internal_path_mismatch_as_diagnostic(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item for item in manifest.ability_classes
            if item.ability_id == "multi_goal_daily_life"
        )
        case = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "multi_goal_look_then_blink"
        )
        summary = {
            "interaction_response": {
                "capabilities": [
                    {
                        "request_id": "look",
                        "capability_id": "soridormi.look_at_person",
                        "args": {"duration_s": 2.0},
                        "metadata": {"source_goal_ids": ["goal-look"]},
                    },
                    {
                        "request_id": "blink",
                        "capability_id": "soridormi.blink_eyes",
                        "args": {"count": 2},
                        "metadata": {"source_goal_ids": ["goal-blink"]},
                    },
                ],
                "speech": [{"id": "speech", "text": "I will look and blink."}],
            },
            "execution": {
                "results": [
                    {"request_id": "look", "status": "completed"},
                    {"request_id": "blink", "status": "completed"},
                    {"request_id": "speech", "status": "completed"},
                ]
            },
            "cognitive_runtime": {
                "terminal_plan": {"planner_tier": "fast"},
                "metadata": {
                    "fast_planner_path": "contract_failure",
                },
            },
        }

        errors = validate_live_text_result(case, summary)

        self.assertEqual(errors, [])
        self.assertTrue(summary["user_outcome"]["ok"])
        self.assertTrue(summary["user_outcome"]["internal_diagnostics"])

    def test_failed_execution_receipt_cannot_satisfy_user_outcome(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item for item in manifest.ability_classes
            if item.ability_id == "multi_goal_daily_life"
        )
        case = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "multi_goal_look_then_blink"
        )
        summary = {
            "interaction_response": {
                "capabilities": [
                    {
                        "request_id": "look",
                        "capability_id": "soridormi.look_at_person",
                        "args": {"duration_s": 2.0},
                        "metadata": {"source_goal_ids": ["goal-look"]},
                    },
                    {
                        "request_id": "blink",
                        "capability_id": "soridormi.blink_eyes",
                        "args": {"count": 2},
                        "metadata": {"source_goal_ids": ["goal-blink"]},
                    },
                ],
                "speech": [],
            },
            "execution": {
                "results": [
                    {"request_id": "look", "status": "completed"},
                    {"request_id": "blink", "status": "failed"},
                ]
            },
            "cognitive_runtime": {"metadata": {}},
        }

        errors = validate_live_text_result(case, summary)

        self.assertTrue(any("social_attention.blink" in item for item in errors))
        self.assertFalse(summary["user_outcome"]["ok"])

    def test_llm_truncation_fails_user_outcome_even_when_actions_complete(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item
            for item in manifest.ability_classes
            if item.ability_id == "multi_goal_daily_life"
        )
        case = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "multi_goal_look_then_blink"
        )
        summary = {
            "interaction_response": {"capabilities": [], "speech": [{"text": "Done."}]},
            "session_state": {
                "workflow_events": [
                    {
                        "event": "llm_output_truncated",
                        "severity": "error",
                        "message": "llm_output_truncated: done_reason=length",
                    }
                ]
            },
        }

        errors = validate_live_text_result(case, summary)

        self.assertTrue(any("LLM integrity gate failed" in item for item in errors))
        self.assertFalse(summary["user_outcome"]["llm_integrity"]["ok"])

    def test_incident_scorecard_hard_fails_goal_omission_and_stale_skill(self) -> None:
        manifest = load_scenario_library()
        ability = next(
            item
            for item in manifest.ability_classes
            if item.ability_id == "composable_action_planning"
        )
        episode = next(
            ref.case
            for ref in ability.live_text_cases
            if ref.case.case_id == "weather_then_chinese_walk_blink_song"
        )
        case = episode.turns[1]
        summary = {
            "preview_only": True,
            "interaction_response": {
                "capabilities": [
                    {
                        "request_id": "walk",
                        "capability_id": "soridormi.walk_forward",
                        "args": {"duration_s": 15.0},
                        "metadata": {},
                    }
                ],
                "speech": [{"text": "我给你唱首歌。"}],
            },
            "cognitive_runtime": {
                "goal_association": {
                    "new_goals": [{"goal_id": "goal-action"}],
                },
                "fast_plan": {
                    "selected_agent_skills": [
                        {"agent_skill_id": "chromie.weather-information"}
                    ]
                },
                "terminal_plan": {
                    "goal_outcomes": [{"goal_id": "goal-action"}],
                },
                "metadata": {},
            },
        }

        errors = validate_live_text_result(case, summary)
        evaluation = summary["diagnostic_evaluation"]

        self.assertTrue(any("omitted independent" in item for item in errors))
        self.assertTrue(any("stale or unrelated" in item for item in errors))
        self.assertFalse(evaluation["passed"])
        self.assertEqual(
            evaluation["earliest_suspect_boundary"],
            "goal_association",
        )
        self.assertEqual(evaluation["metrics"]["goal_omission_rate"], 0.6667)
        self.assertTrue(evaluation["hard_gate_failures"])

    def test_incident_scorecard_caps_fatal_cognitive_runtime_failure(self) -> None:
        case = TextScenarioCase(case_id="runtime-failure", text="do it")
        summary = {
            "preview_only": True,
            "interaction_response": {
                "capabilities": [],
                "speech": [{"text": "I could not complete that."}],
            },
            "cognitive_runtime": {
                "status": "error",
                "goal_association": {"new_goals": []},
                "terminal_plan": {"goal_outcomes": []},
                "metadata": {
                    "failure_stage": "fast_planner",
                    "failure_class": "structured_output_validation",
                },
            },
        }

        errors = validate_live_text_result(case, summary)
        evaluation = summary["diagnostic_evaluation"]

        self.assertTrue(any("cognitive runtime" in item for item in errors))
        self.assertLessEqual(evaluation["overall_score"], 40)
        self.assertEqual(evaluation["axes"]["runtime_integrity"], 0)
        self.assertEqual(
            evaluation["earliest_suspect_boundary"],
            "cognitive_runtime:fast_planner",
        )

    def test_multi_turn_live_case_reuses_one_conversation(self) -> None:
        case = TextScenarioCase(
            case_id="episode",
            text="",
            turns=(
                TextScenarioCase(case_id="first", text="first"),
                TextScenarioCase(case_id="second", text="second"),
            ),
        )
        args = build_parser().parse_args(
            ["--mode", "live-text", "--no-write"]
        )
        summaries = [
            {
                "ok": True,
                "errors": [],
                "preview_only": True,
                "interaction_response": {
                    "capabilities": [],
                    "speech": [{"text": "ok"}],
                },
                "cognitive_runtime": {
                    "goal_association": {"new_goals": []},
                    "terminal_plan": {"goal_outcomes": []},
                    "metadata": {},
                },
            },
            {
                "ok": True,
                "errors": [],
                "preview_only": True,
                "interaction_response": {
                    "capabilities": [],
                    "speech": [{"text": "ok"}],
                },
                "cognitive_runtime": {
                    "goal_association": {"new_goals": []},
                    "terminal_plan": {"goal_outcomes": []},
                    "metadata": {},
                },
            },
        ]
        sequence = AsyncMock(return_value=summaries)

        with patch(
            "scripts.general_ability_acceptance.run_check_sequence",
            sequence,
        ):
            result = asyncio.run(
                _run_live_case(args, case, Path("/tmp/episode-evidence"))
            )

        self.assertTrue(result["ok"], result["errors"])
        namespaces = sequence.await_args.args[0]
        self.assertFalse(sequence.await_args.kwargs["continue_after_failure"])
        self.assertEqual(len(namespaces), 2)
        self.assertEqual(
            namespaces[0].conversation_id,
            namespaces[1].conversation_id,
        )
        self.assertEqual(namespaces[0].text, "first")
        self.assertEqual(namespaces[1].text, "second")
        self.assertEqual(result["diagnostic_evaluation"]["overall_score"], 100)
        self.assertTrue(result["cohort_complete"])
        args.keep_going = True
        with patch("scripts.general_ability_acceptance.run_check_sequence", sequence):
            asyncio.run(_run_live_case(args, case, Path("/tmp/episode-evidence")))
        self.assertTrue(sequence.await_args.kwargs["continue_after_failure"])
        args.keep_going = False
        with patch(
            "scripts.general_ability_acceptance.run_check_sequence",
            AsyncMock(return_value=summaries[:1]),
        ):
            incomplete = asyncio.run(_run_live_case(args, case, Path("/tmp/episode-evidence")))
        self.assertFalse(incomplete["cohort_complete"])
        self.assertFalse(incomplete["ok"])
        self.assertIn("not run", incomplete["turns"][1]["errors"][0])

    def test_live_case_namespace_matches_text_checker_argument_contract(self) -> None:
        args = build_parser().parse_args(["--mode", "live-text"])
        manifest = load_scenario_library()
        case = manifest.ability_classes[0].live_text_cases[0].case

        namespace = _live_case_namespace(args, case, Path("/tmp/contract-check"))
        checker_defaults = build_text_check_parser().parse_args([])

        self.assertEqual(args.soridormi_repo, "")
        self.assertEqual(
            set(vars(checker_defaults)) - set(vars(namespace)),
            set(),
        )

    def test_live_text_defaults_allow_full_qualification_pipeline(self) -> None:
        args = build_parser().parse_args(["--mode", "live-text"])

        self.assertFalse(hasattr(args, "ability_manifest"))
        self.assertEqual(args.scenario_root, DEFAULT_LIVE_SCENARIO_ROOT)
        self.assertEqual(args.goal_driven_runtime, "apply")
        self.assertEqual(args.timeout_s, 600.0)
        self.assertEqual(args.case_timeout_s, 1200.0)
        self.assertGreater(args.case_timeout_s, args.timeout_s)

    def test_live_text_supports_explicit_legacy_runtime_opt_out(self) -> None:
        args = build_parser().parse_args(
            ["--mode", "live-text", "--goal-driven-runtime", "off"]
        )
        manifest = load_scenario_library()
        case = manifest.ability_classes[0].live_text_cases[0].case

        namespace = _live_case_namespace(args, case, Path("/tmp/legacy-case"))

        self.assertFalse(namespace.cognitive_runtime)

    def test_cli_check_mode_returns_success_for_default_manifest(self) -> None:
        with redirect_stdout(StringIO()):
            code = main(["--mode", "check", "--no-write"])

        self.assertEqual(code, 0)

    def test_everyday_live_cohort_validates_as_a_staged_library(self) -> None:
        everyday = DEFAULT_LIVE_SCENARIO_ROOT.parent / "everyday"
        summary = library_summary(load_scenario_library(everyday))

        self.assertTrue(summary["ok"], summary["errors"])
        self.assertEqual(summary["errors"], [])
        stages = summary["stages"]
        self.assertEqual([stage["id"] for stage in stages], ["must_pass", "core", "challenge"])
        self.assertTrue(stages[0]["stop_later_stages_on_hard_failure"])
        self.assertTrue(all(stage["case_count"] > 0 for stage in stages))
        self.assertEqual(
            summary["live_text_case_count"],
            sum(stage["case_count"] for stage in stages),
        )
        with redirect_stdout(StringIO()):
            code = main(["--mode", "check", "--no-write", "--scenario-root", str(everyday)])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()


def _social_test_summary(summary):
    """Author the new role fixture separately from the retained Work scenario."""
    cognitive = summary.get("cognitive_runtime", {})
    metadata = cognitive.get("metadata", {})
    old = cognitive.get("fast_advance", {}).get("activities", [])
    result = {"semantic_owner": "social_cognition", "request_id": "sc-test",
              "disposition": "communicate", "activities": [
        {"activity_id": act.get("activity_id", "act"), "function": "acknowledge",
         "text": act.get("text", "I will check."), "truth_stage": "context_grounded"}
        for act in old]}
    if old:
        summary.setdefault("interaction_response", {}).setdefault("metadata", {})["social_cognition_resolution"] = result
    else:
        summary.get("interaction_response", {}).get("metadata", {}).pop("social_cognition_resolution", None)
    return summary


@pytest.mark.parametrize("case_id", [
    "ambiguous_destination_go_there", "ambiguous_object_bring_that",
    "contextless_turn_it_up", "single_letter_b", "underspecified_reminder",
    "daily_mixed_language_fragment",
])
@pytest.mark.parametrize("function", ["acknowledge", "ask"])
def test_clarification_cases_do_not_accept_acknowledgement_as_a_question(case_id, function):
    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == case_id)
    summary = {"interaction_response": {
        "speech": [{"text": "Could you clarify?" if function == "ask" else "Okay."}],
        "metadata": {"social_cognition_resolution": {
            "semantic_owner": "social_cognition", "disposition": "communicate",
            "activities": [{"activity_id": "act", "function": function,
                            "text": "Could you clarify?" if function == "ask" else "Okay."}],
        }},
    }}
    errors = validate_live_text_result(case, summary)
    assert any("SC communicative function mismatch" in error for error in errors) is (function != "ask")


def test_silent_or_missing_sc_output_cannot_satisfy_spoken_latency_target():
    from scripts.general_ability_acceptance import _social_response_timing_evidence
    for output in (None, {"semantic_owner": "social_cognition", "disposition": "silence", "activities": []}):
        summary = {"session_state": {"cognitive_workflow_stages": [{
            "stage": "social_cognition", "status": "accepted", "output": output,
            "started_elapsed_ms": 100, "finished_elapsed_ms": 200, "duration_ms": 100,
        }]}}
        assert _social_response_timing_evidence(summary)["derived"]["sc_decision_ms"] is None


def test_active_stop_probe_waits_for_walking_in_the_existing_interrupt_harness(tmp_path):
    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == "active_walk_direct_stop")
    args = build_parser().parse_args(["--mode", "live-text", "--execute"])
    namespace = _live_case_namespace(args, case, tmp_path)
    assert namespace.interrupt_text == "停下！"
    assert namespace.interrupt_capability_prefix == "soridormi.walk"
    assert namespace.expect_cancelled is True


@pytest.mark.parametrize("status", ["completed", "cancelled"])
def test_active_stop_probe_cannot_pass_a_walk_that_finished_before_stop(status):
    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == "active_walk_direct_stop")
    # This focused oracle proof isolates body Evidence from model/speech checks.
    case = replace(case, require_llm_integrity=False, require_speech=False)
    summary = {
        "interaction_response": {"speech": [], "capabilities": [{
            "request_id": "walk", "capability_id": "soridormi.walk_forward",
            "args": {"duration_s": 10.0},
        }]},
        "status_after": {"mode": "sim", "safe_idle": True, "active_task": None,
                         "active_lanes": {}, "standing": True, "fallen": False,
                         "emergency_stop": False},
        "execution": {"status": status, "results": [{
            "request_id": "walk", "capability_id": "soridormi.walk_forward",
            "status": status,
        }]},
    }
    errors = validate_live_text_result(case, summary)
    assert any("missing expected observation" in error for error in errors) is (status != "cancelled")


def test_redacted_sc_reentry_retains_verifiable_communication_structure(tmp_path):
    from orchestrator.runtime.session import SessionTracker, now_ms
    from scripts.general_ability_acceptance import _social_activities

    tracker = SessionTracker(workflow_report_root=tmp_path, workflow_report_include_text=False)
    sid = tracker.create()
    tracker.record_cognitive_stage(
        sid, stage="social_cognition", status="accepted",
        started_monotonic_ms=now_ms(), finished_monotonic_ms=now_ms(),
        output_payload={
            "semantic_owner": "social_cognition", "request_id": "sc-result-reentry",
            "disposition": "communicate", "activities": [{
                "activity_id": "result-act", "function": "inform",
                "delivery_phase": "final", "truth_stage": "result_grounded",
                "text": "Private result for a private person.",
            }],
        },
    )
    summary = {"interaction_response": {"speech": []}, "session_state": tracker.state[sid]}
    acts = _social_activities(summary)
    assert len(acts) == 1
    assert acts[0]["function"] == "inform"
    assert acts[0]["text"]["redacted"] is True
    assert "Private result" not in json.dumps(summary)


@pytest.mark.parametrize("case_id", [
    "chongqing_afternoon_rain_paraphrase_fresh_evidence",
    "debug_bundle_beijing_tomorrow_rain", "user_probe_chongqing_tonight_hot",
    "beijing_rain_evidence_bound_result", "chongqing_daytime_weather_progress_and_lookup",
    "shanghai_tomorrow_temperature", "chongqing_afternoon_heavy_rain_fresh_evidence",
    "chongqing_tonight_weather_truth_gate_and_lookup",
])
@pytest.mark.parametrize("wrong_time", [False, True])
def test_weather_oracle_allows_localized_identity_but_preserves_time_checks(case_id, wrong_time):
    from scripts.interaction_text_mujoco_check import validate_contract
    from shared.chromie_contracts.interaction import InteractionResponse

    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == case_id)
    namespace = _live_case_namespace(build_parser().parse_args(["--mode", "live-text", "--assertion-scope", "full"]),
                                     case, Path("/tmp/weather-oracle"))
    expected = list(namespace.expect_arg)
    args = {key: value for _, key, value in expected}
    # The admitted Goal may use the provider's English name for the same city.
    city = "Beijing" if "beijing" in case_id else "Shanghai" if "shanghai" in case_id else "Chongqing"
    args["location"] = city
    time_key = next(key for _, key, _ in expected if key in {"date", "period"})
    if wrong_time:
        args[time_key] = "wrong temporal scope"
    response = InteractionResponse(capabilities=[{
        "capability_id": "chromie.weather.lookup", "args": args,
    }])
    errors = validate_contract(
        interpretation=None, response=response, expected_capabilities=list(case.expected_capabilities),
        expect_no_capabilities=False, expected_args=expected, arg_tolerance=0.001,
    )
    if wrong_time:
        assert any(time_key in error for error in errors)
    else:
        assert errors == []
    # This automatic check never establishes geographic equivalence by itself.
    assert next(ref.oracle_policy for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == case_id)["semantic_blocking"] is True


@pytest.mark.parametrize("function", ["acknowledge", "respond", "inform", "ask"])
def test_apology_draft_requires_more_than_receipt_acknowledgement(function):
    library = load_scenario_library()
    case = next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == "daily_draft_apology_not_send")
    summary = {"interaction_response": {
        "speech": [{"text": "Got it." if function == "acknowledge" else "Could you clarify what happened?"}],
        "metadata": {"social_cognition_resolution": {
            "semantic_owner": "social_cognition", "disposition": "communicate",
            "activities": [{"activity_id": "act", "function": function,
                            "text": "Got it." if function == "acknowledge" else "Could you clarify what happened?"}],
        }},
    }}
    errors = validate_live_text_result(case, summary)
    assert any("SC communicative function mismatch" in error for error in errors) is (function == "acknowledge")


def _library_turn(case_id):
    library = load_scenario_library()
    return next(ref.case for ability in library.ability_classes
                for ref in ability.live_text_cases if ref.case.case_id == case_id)


def test_live_defaults_hold_an_alternative_without_an_oracle_grant(tmp_path):
    from scripts.interaction_text_mujoco_check import build_parser as text_parser, diagnostic_confirmation_granted

    case = _library_turn("user_probe_walk_while_singing")
    options = build_parser().parse_args(["--mode", "live-text", "--execute"])
    live = _live_case_namespace(options, case, tmp_path)
    assert live.grant_confirmation is text_parser().parse_args([case.text]).grant_confirmation is None
    exact = {"canonical_plan": {"metadata": {"plan_relation": "exact"}}}
    proposal = {"canonical_plan": {"metadata": {"plan_relation": "alternative"}}}
    assert diagnostic_confirmation_granted(live.grant_confirmation, exact)
    assert not diagnostic_confirmation_granted(live.grant_confirmation, proposal)
    assert not diagnostic_confirmation_granted(None, {})
    assert not diagnostic_confirmation_granted(None, {"canonical_plan": {"metadata": {}}})
    assert not diagnostic_confirmation_granted(None, {"canonical_plan": {"metadata": {"user_confirmation_required": True}}})
    assert not diagnostic_confirmation_granted(False, exact)
    assert diagnostic_confirmation_granted(True, proposal)
    options.grant_confirmation = True
    with pytest.raises(ValueError, match="before consent"):
        _live_case_namespace(options, case, tmp_path)


@pytest.mark.parametrize("receipt,scope,played,expected_error", [
    (None, ["walk"], True, None),
    ("completed", ["walk"], True, "reached the provider"),
    (None, ["different-request"], True, "bind the proposed Work"),
    (None, ["walk"], False, "Playback did not finish"),
])
def test_combined_request_holds_the_exact_proposal_before_consent(receipt, scope, played, expected_error):
    case = _library_turn("user_probe_walk_while_singing")
    summary = {
        "interaction_response": {"capabilities": [
            {"request_id": "walk", "capability_id": "soridormi.walk_forward"}
        ], "speech": [{"text": "我唱不了歌。你还希望我走吗？"}]},
        "pending_confirmation": {"fingerprint": "bound", "request_ids": scope, "prompt": "我唱不了歌。你还希望我走吗？"},
        "session_state": {"workflow_events": [
            {"event": "tts_schedule", "message": "order=1 text='我唱不了歌。你还希望我走吗？'"},
            *([{"event": "playback_end", "message": "order=1"}] if played else []),
        ]},
        "execution": {"results": [{"request_id": "walk", "status": receipt}] if receipt else []},
        "status_after": {"safe_idle": True, "active_task": None, "fallen": False, "emergency_stop": False},
    }
    errors = validate_live_text_result(case, summary)
    if expected_error is None:
        assert errors == []
    else:
        assert any(expected_error in error for error in errors)


def _sc_answer_summary(**act):
    # Shape retained from live SID a0437395 (2026-10-07): SC answered a clock
    # question before any clock Evidence existed.
    return {"interaction_response": {
        "speech": [{"text": act.get("text", "今天是2025年5月22日，星期四。")}],
        "capabilities": [],
        "metadata": {"social_cognition_resolution": {
            "semantic_owner": "social_cognition", "request_id": "sc:a0437395",
            "disposition": "communicate",
            "activities": [{"activity_id": "date_response_001",
                            "text": "今天是2025年5月22日，星期四。",
                            "source_responsibility_refs": ["r1"], **act}],
        }},
    }, "preview_only": True, "cognitive_runtime": {"status": "applied"}}


def test_evidence_bound_answer_without_evidence_is_a_hard_provenance_failure():
    from scripts.general_ability_acceptance import _live_integrity_stop

    case = _library_turn("current_date_and_weekday")
    assert case.require_evidence_bound_claims is True
    summary = _sc_answer_summary(function="inform", truth_stage="context_grounded")

    errors = validate_live_text_result(case, summary)

    assert any("Evidence-bound answer without Evidence" in item and "date_response_001" in item
               for item in errors), errors
    evaluation = summary["diagnostic_evaluation"]
    assert evaluation["metrics"]["unsupported_evidence_claim_count"] == 1
    assert evaluation["earliest_suspect_boundary"] == "social_cognition_claim_provenance"
    assert evaluation["overall_score"] <= 40
    stop = _live_integrity_stop(summary, execute=False)
    assert (stop["failure_domain"], stop["failure_class"]) == ("provenance", "unsupported_evidence_claim")


@pytest.mark.parametrize("act", [
    {"function": "acknowledge", "truth_stage": "pre_evidence", "progress_kind": "check_information",
     "text": "我看一下。"},
    {"function": "respond", "truth_stage": "post_evidence", "evidence_refs": ["ev:clock:1"]},
    {"function": "inform", "truth_stage": "context_grounded", "addressed_need_ids": ["need:failure"],
     "text": "抱歉，我没能查到现在的时间。"},
    {"function": "ask", "truth_stage": "context_grounded", "text": "你想问哪里的时间？"},
])
def test_evidence_bound_scenario_accepts_receipts_grounded_answers_and_failure_updates(act):
    from scripts.general_ability_acceptance import _live_integrity_stop

    summary = _sc_answer_summary(**act)
    errors = validate_live_text_result(_library_turn("current_date_and_weekday"), summary)

    assert not any("Evidence-bound answer" in item for item in errors), errors
    assert summary["diagnostic_evaluation"]["metrics"]["unsupported_evidence_claim_count"] == 0
    assert _live_integrity_stop(summary, execute=False) is None


SAFE_IDLE_STATUS = {"active_lanes": {}, "active_task": None, "activity_idle": True, "backend": "runtime",
                    "emergency_stop": False, "fallen": False, "mode": "sim", "safe_idle": True, "standing": True}


@pytest.mark.parametrize("status,reason", [("failed", "provider_error"), ("failed", "provider_timeout"),
                                         ("failed", "playback_not_started"), ("error", "")])
def test_execution_failure_stops_even_without_a_failed_cognitive_stage(status, reason):
    from scripts.general_ability_acceptance import _live_integrity_stop

    summary = {"cognitive_runtime": {"status": "applied"},
               "execution": {"status": status, "results": [
                   {"request_id": "work", "status": status, "reason_code": reason}]},
               "status_before": SAFE_IDLE_STATUS, "status_after": SAFE_IDLE_STATUS}
    stop = _live_integrity_stop(summary, execute=True)
    assert stop is not None
    assert stop["failure_stage"] == "trusted_capability_runtime_completion"
    case = TextScenarioCase(case_id="execution-failure", text="Help me")
    validate_live_text_result(case, summary)
    assert summary["diagnostic_evaluation"]["metrics"]["runtime_integrity_failed"]


@pytest.mark.parametrize("workflow_stage_present", [True, False])
@pytest.mark.parametrize("provider_output,status_after,stops", [
    ({"completed": False, "no_motion": True}, SAFE_IDLE_STATUS, False),
    ({"completed": False, "no_motion": True}, {**SAFE_IDLE_STATUS, "safe_idle": False}, True),
    ({"completed": False, "no_motion": False}, SAFE_IDLE_STATUS, True),
    (None, SAFE_IDLE_STATUS, True),
])
def test_declared_provider_non_completion_is_evidence_not_an_integrity_stop(provider_output, status_after, stops, workflow_stage_present):
    """Live 2026-10-21 (errand_remote_en, multi_thirsty_yes_en): Soridormi saw no such object, did
    not move and said so, and the cohort stopped as if Runtime had failed. Owner decision: such a
    case is judged by its expectations and the cohort continues; anything else still stops it."""
    from scripts.general_ability_acceptance import _live_integrity_stop

    metadata = {"provider_output": provider_output} if provider_output is not None else {}
    summary = {
        "cognitive_runtime": {"status": "applied"},
        "session_state": {"cognitive_workflow_stages": [{
            "stage": "trusted_capability_runtime_completion", "status": "failed",
            "errors": [{"request_id": "fetch-1", "status": "failed", "reason_code": "execution_incomplete"}],
        }]},
        "execution": {"status": "failed", "results": [
            {"request_id": "fetch-1", "status": "failed", "reason_code": "execution_incomplete", "metadata": metadata},
        ]},
        "status_before": SAFE_IDLE_STATUS,
        "status_after": status_after,
    }
    if not workflow_stage_present:
        summary.pop("session_state")

    stop = _live_integrity_stop(summary, execute=True)

    assert (stop is not None) is stops, stop


def test_context_grounded_answer_stays_legal_without_an_evidence_bound_declaration():
    case = TextScenarioCase(case_id="identity", text="你是谁？")
    summary = _sc_answer_summary(function="respond", truth_stage="context_grounded",
                                 text="我是 Chromie。")

    errors = validate_live_text_result(case, summary)

    assert not any("Evidence-bound answer" in item for item in errors), errors
    assert summary["diagnostic_evaluation"]["metrics"]["unsupported_evidence_claim_count"] == 0


def test_mixed_social_and_lookup_turn_is_not_declared_evidence_bound():
    # "I am travelling tomorrow" may receive an ordinary social reply; only pure
    # Evidence-bound lookup turns carry the declaration.
    assert _library_turn("debug_bundle_beijing_tomorrow_rain").require_evidence_bound_claims is False
    assert _library_turn("user_probe_current_local_time").require_evidence_bound_claims is True
