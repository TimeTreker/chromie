from __future__ import annotations

import asyncio

import pytest

from agent.app.reflection import ReflectionResolver
from orchestrator.runtime.conversation_state import ConversationStateManager
from shared.chromie_contracts.reflection import ReflectionRequest, ReflectionResolution
from shared.chromie_contracts.situation import CognitiveOpportunity
from tests.model_fakes import FakeOllama


def request_for(opportunity: CognitiveOpportunity) -> ReflectionRequest:
    return ReflectionRequest(
        sid="sid-reflect",
        text="Please keep trying.",
        language="en-US",
        opportunity=opportunity,
        context={
            "execution_outcome_bundle": {
                "outcome_id": opportunity.evidence_refs[0],
                "goal_outcomes": [],
            },
            "active_goal_snapshots": [{"goal_id": opportunity.goal_ids[0]}],
            "recent_goal_snapshots": [],
        },
    )


def test_fast_opportunity_does_not_invoke_slow_reflection_model() -> None:
    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome",
        goal_ids=["goal-weather"],
        evidence_refs=["outcome-1", "evidence-1"],
        reason_codes=["temporary_read_failure"],
        recommended_cognition="fast",
    )
    ollama = FakeOllama({"actions": ["replan"]})

    result = asyncio.run(ReflectionResolver(ollama).resolve(request_for(opportunity)))

    assert ollama.calls == 0
    assert result.actions == []
    assert result.goal_ids == ["goal-weather"]
    assert result.evidence_refs == ["outcome-1", "evidence-1"]


def test_slow_reflection_model_cannot_choose_grounding_references() -> None:
    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome",
        goal_ids=["goal-arm"],
        evidence_refs=["outcome-2", "evidence-2"],
        reason_codes=["grasp_failed"],
        recommended_cognition="slow",
    )
    ollama = FakeOllama(
        {
            "actions": ["replan", "propose_memory"],
            "memory_candidates": [
                {
                    "scope": "task",
                    "kind": "experience",
                    "text": "This manipulation route has repeatedly failed under the current conditions.",
                    "confidence": 0.9,
                }
            ],
            "reason_summary": "Try another route and retain the pattern only if it repeats.",
        }
    )

    result = asyncio.run(ReflectionResolver(ollama).resolve(request_for(opportunity)))

    assert ollama.calls == 1
    assert result.goal_ids == ["goal-arm"]
    assert result.evidence_refs == ["outcome-2", "evidence-2"]
    assert result.actions == ["replan", "propose_memory"]


def test_reflection_replans_without_changing_responsibility_and_promotes_bounded_memory() -> None:
    manager = ConversationStateManager(base_conversation_id="reflection")
    manager.apply_semantic_task_operations_atomically(
        [
            {
                "operation_id": "create-goal",
                "operation": "create",
                "goal": {
                    "goal_id": "goal-arm",
                    "description": "Bring the cup.",
                    "source_text": "Bring the cup.",
                },
            }
        ],
        sid="sid-create",
        user_text="Bring the cup.",
    )
    context = manager._task_context_by_goal_id("goal-arm")
    assert context is not None

    def record(outcome_id: str, evidence_id: str) -> None:
        context["evidence_summary"] = {
            "execution_outcome": {
                "outcome_id": outcome_id,
                "turn_id": f"turn-{outcome_id}",
                "evidence_ids": [evidence_id],
                "status": "failed",
            }
        }

    record("outcome-1", "evidence-1")
    first = ReflectionResolution(
        opportunity_id="opportunity-1",
        goal_ids=["goal-arm"],
        evidence_refs=["outcome-1", "evidence-1"],
        reason_codes=["grasp_failed"],
        actions=["replan", "propose_memory"],
        memory_candidates=[
            {
                "scope": "task",
                "kind": "experience",
                "text": "The current grasp route repeatedly fails.",
                "confidence": 0.9,
            }
        ],
        reason_summary="Try another manipulation route.",
    )
    first_result = manager.apply_reflection_resolution(first, sid="sid-1")

    assert first_result[0]["memory_promoted"] == 1
    assert first_result[0]["repeated_pattern"] is False
    assert context["semantic_goal"]["responsibility_status"] == "open"
    assert context["plan_status"] == "not_planned"
    assert first_result[0]["planner_advisory_actions"] == ["replan"]
    assert first_result[0]["planner_advisory"]["authority"] == "planner_advisory_only"
    assert any(
        item["kind"] == "experience"
        for item in manager.snapshot()["extracted_memory"]
    )

    record("outcome-2", "evidence-2")
    second = first.model_copy(
        update={
            "opportunity_id": "opportunity-2",
            "evidence_refs": ["outcome-2", "evidence-2"],
        }
    )
    second_result = manager.apply_reflection_resolution(second, sid="sid-2")

    assert second_result[0]["memory_promoted"] == 1
    assert context["semantic_goal"]["responsibility_status"] == "open"
    experience = [
        item
        for item in manager.snapshot()["extracted_memory"]
        if item["kind"] == "experience"
    ]
    assert len(experience) == 1
    assert experience[0]["persistence_policy"] == "ephemeral"
    assert manager.snapshot()["durable_profile_memory"]["entries"] == []


def test_slow_reflection_without_trusted_evidence_does_not_invoke_model() -> None:
    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome",
        goal_ids=["goal-arm"],
        evidence_refs=[],
        reason_codes=["grasp_failed"],
        recommended_cognition="slow",
    )
    ollama = FakeOllama({"actions": ["replan"]})
    request = ReflectionRequest(
        sid="sid-reflect-no-evidence",
        text="Please keep trying.",
        language="en-US",
        opportunity=opportunity,
        context={
            "execution_outcome_bundle": {},
            "active_goal_snapshots": [{"goal_id": "goal-arm"}],
        },
    )

    result = asyncio.run(ReflectionResolver(ollama).resolve(request))

    assert ollama.calls == 0
    assert result.actions == []
    assert "trusted evidence" in result.reason_summary


def _terminal_reflection_context() -> tuple[ConversationStateManager, dict]:
    manager = ConversationStateManager(base_conversation_id="reflection-completed")
    manager.apply_semantic_task_operations_atomically(
        [
            {
                "operation_id": "create-goal",
                "operation": "create",
                "goal": {
                    "goal_id": "goal-arm-complete",
                    "description": "Bring the cup.",
                    "source_text": "Bring the cup.",
                },
            }
        ],
        sid="sid-create-complete",
        user_text="Bring the cup.",
    )
    context = manager._task_context_by_goal_id("goal-arm-complete")
    assert context is not None
    manager._set_goal_responsibility_status(
        context,
        "satisfied",
        source="test_completed_outcome",
        evidence_refs=["outcome-complete", "evidence-complete"],
    )
    context["status"] = "done"
    context["commitment_state"] = "completed"
    context["plan_status"] = "completed"
    context["evidence_summary"] = {
        "execution_outcome": {
            "outcome_id": "outcome-complete",
            "turn_id": "turn-complete",
            "evidence_ids": ["evidence-complete"],
            "status": "completed",
        }
    }
    return manager, context


def test_reflection_cannot_reopen_completed_outcome() -> None:
    manager, context = _terminal_reflection_context()
    before = context.copy()
    resolution = ReflectionResolution(
        opportunity_id="opportunity-complete",
        goal_ids=["goal-arm-complete"],
        evidence_refs=["outcome-complete", "evidence-complete"],
        reason_codes=["late_reflection"],
        actions=["replan"],
        reason_summary="Try again.",
    )

    result = manager.apply_reflection_resolution(resolution, sid="sid-complete")

    assert result[0]["applied"] is False
    assert result[0]["applied_actions"] == []
    assert result[0]["rejected_actions"] == ["replan"]
    assert result[0]["reason"] == "reflection_terminal_responsibility_action_rejected"
    assert result[0]["responsibility_status"] == "satisfied"
    assert context.get("plan_status") == before.get("plan_status")
    assert context["semantic_goal"]["description"] == "Bring the cup."
    assert context["semantic_goal"]["responsibility_status"] == "satisfied"


def test_reflection_counts_distinct_accepted_memories_per_goal():
    manager, context = _terminal_reflection_context()
    lesson = "A narrow handle needs a different grip."
    distinct = "The object moved during the approach."
    result = ReflectionResolution(
        opportunity_id="opportunity-terminal-memory",
        goal_ids=["goal-arm-complete"],
        evidence_refs=["outcome-complete", "evidence-complete"],
        actions=["propose_memory"],
        memory_candidates=[
            {"text": lesson, "confidence": 0.8},
            {"text": lesson, "confidence": 0.95},
            {"text": distinct},
        ],
    )
    [applied] = manager.apply_reflection_resolution(result, sid="sid-complete")
    assert [e.text for e in manager._memory_store.entries()] == [lesson, distinct]
    assert applied["memory_promoted"] == 2
    [record] = context["metadata"]["reflection_history"]
    assert record["memory_candidates"] == 3 and record["memory_promoted"] == 2


def test_terminal_history_can_propose_local_memory_without_reopening_goal() -> None:
    manager, context = _terminal_reflection_context()
    resolution = ReflectionResolution(
        opportunity_id="opportunity-terminal-memory",
        goal_ids=["goal-arm-complete"],
        evidence_refs=["outcome-complete", "evidence-complete"],
        reason_codes=["late_reflection"],
        actions=["propose_memory"],
        memory_candidates=[
            {
                "scope": "task",
                "kind": "experience",
                "text": "The completed grasp outcome exposed a misleading local assumption.",
                "confidence": 0.9,
            }
        ],
        reason_summary="Remember the local lesson without changing history.",
    )

    result = manager.apply_reflection_resolution(resolution, sid="sid-terminal-memory")

    assert result[0]["applied"] is True
    assert result[0]["applied_actions"] == ["propose_memory"]
    assert result[0]["rejected_actions"] == []
    assert result[0]["memory_promoted"] == 1
    assert result[0]["terminal_history_learning"] is True
    assert context["semantic_goal"]["responsibility_status"] == "satisfied"
    assert context["status"] == "done"
    assert context["plan_status"] == "completed"
    assert any(
        item["kind"] == "experience"
        for item in manager.snapshot()["extracted_memory"]
    )
    assert manager.snapshot()["durable_profile_memory"]["entries"] == []


def test_terminal_history_rejects_replan_but_keeps_memory_learning() -> None:
    manager, context = _terminal_reflection_context()
    resolution = ReflectionResolution(
        opportunity_id="opportunity-terminal-mixed",
        goal_ids=["goal-arm-complete"],
        evidence_refs=["outcome-complete", "evidence-complete"],
        reason_codes=["late_reflection"],
        actions=["replan", "propose_memory"],
        memory_candidates=[
            {
                "scope": "session",
                "kind": "calibration",
                "text": "Treat a similar unresolved referent as less settled next time.",
                "confidence": 0.85,
            }
        ],
        reason_summary="Learn forward only.",
    )

    result = manager.apply_reflection_resolution(resolution, sid="sid-terminal-mixed")

    assert result[0]["applied"] is True
    assert result[0]["applied_actions"] == ["propose_memory"]
    assert result[0]["rejected_actions"] == ["replan"]
    assert result[0]["terminal_history_learning"] is True
    assert context["semantic_goal"]["responsibility_status"] == "satisfied"
    assert context["status"] == "done"
    assert context["plan_status"] == "completed"


def test_reflection_memory_has_trusted_finite_lifetime_independent_of_goal_boundary() -> None:
    manager = ConversationStateManager(
        base_conversation_id="reflection-expiry",
        hard_idle_timeout_sec=3600,
        reflection_memory_max_ttl_sec=2,
    )
    manager.apply_semantic_task_operations_atomically(
        [
            {
                "operation_id": "create-expiry-goal",
                "operation": "create",
                "goal": {
                    "goal_id": "goal-expiry",
                    "description": "Keep the task open.",
                    "source_text": "Keep the task open.",
                },
            }
        ],
        sid="sid-expiry-create",
        user_text="Keep the task open.",
    )
    context = manager._task_context_by_goal_id("goal-expiry")
    assert context is not None
    context["evidence_summary"] = {
        "execution_outcome": {
            "outcome_id": "outcome-expiry",
            "turn_id": "turn-expiry",
            "evidence_ids": ["evidence-expiry"],
            "status": "failed",
        }
    }
    resolution = ReflectionResolution(
        opportunity_id="opportunity-expiry",
        goal_ids=["goal-expiry"],
        evidence_refs=["outcome-expiry", "evidence-expiry"],
        reason_codes=["local_calibration"],
        actions=["propose_memory"],
        memory_candidates=[
            {
                "scope": "session",
                "kind": "calibration",
                "text": "Treat the local referent as unsettled in this bounded context.",
                "confidence": 0.8,
            }
        ],
    )

    manager.apply_reflection_resolution(resolution, sid="sid-expiry")

    entries = [
        item for item in manager.snapshot()["extracted_memory"]
        if item["kind"] == "calibration"
    ]
    assert len(entries) == 1
    assert entries[0]["expires_ms"] is not None
    assert manager._active_task_contexts()

    manager._memory_store.prune_expired(now=float(entries[0]["expires_ms"]) + 1.0)

    assert not any(
        item["kind"] == "calibration"
        for item in manager.snapshot()["extracted_memory"]
    )
    assert manager._active_task_contexts()


def test_reflection_memory_default_max_ttl_never_exceeds_fifteen_minutes() -> None:
    long_conversation = ConversationStateManager(hard_idle_timeout_sec=7200)
    short_conversation = ConversationStateManager(hard_idle_timeout_sec=120)

    assert long_conversation.reflection_memory_max_ttl_sec == 900
    assert short_conversation.reflection_memory_max_ttl_sec == 120
    assert (
        long_conversation.session_memory()["forgetting_policy"]
        ["reflection_memory_max_ttl_sec"]
        == 900
    )


@pytest.mark.parametrize("missing", ["actions", "memory_candidates", "both"])
def test_reflection_cannot_substitute_a_summary_for_a_structured_decision(missing):
    from pydantic import ValidationError

    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome", goal_ids=["goal-arm"], evidence_refs=["outcome-1"],
        reason_codes=["grasp_failed"], recommended_cognition="slow",
    )
    request = request_for(opportunity)
    raw = {"actions": [], "memory_candidates": [], "reason_summary": "No change warranted."}
    if missing == "both":
        raw = {"reason_summary": "I propose a new plan and a lesson."}
    else:
        raw.pop(missing)
    model = FakeOllama(raw)
    with pytest.raises(ValidationError) as exc:
        asyncio.run(ReflectionResolver(model).resolve(request))
    expected = {"actions", "memory_candidates"} if missing == "both" else {missing}
    assert {error["loc"][0] for error in exc.value.errors()} == expected
    assert model.calls == 1
    [(_, kwargs)] = model.prompts
    assert set(kwargs["response_format"]["required"]) == {"actions", "memory_candidates"}


def test_reflection_prompt_surfaces_terminal_history_and_forbids_global_shortcuts() -> None:
    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome",
        goal_ids=["goal-arm"],
        evidence_refs=["outcome-2", "evidence-2"],
        reason_codes=["late_reflection"],
        recommended_cognition="slow",
    )
    ollama = FakeOllama({"actions": [], "memory_candidates": []})
    request = request_for(opportunity)
    request.context["recent_goal_snapshots"] = [
        {"goal_id": "goal-old", "responsibility_status": "satisfied"}
    ]

    result = asyncio.run(ReflectionResolver(ollama).resolve(request))
    assert not result.actions and not result.memory_candidates and ollama.calls == 1

    prompt = ollama.prompt
    assert "Recent terminal Goal projections JSON" in prompt
    assert "goal-old" in prompt
    assert "never replan, clarify, correct, reopen" in prompt
    assert "pattern-to-always/never-Deep" in prompt
    assert "trusted runtime, not this model, bounds their lifetime" in prompt


@pytest.mark.parametrize("variable", ["evaluation", "maintenance", "task"])
def test_reflection_ignores_bookkeeping_but_keeps_evidence_and_goal_history(variable):
    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome", goal_ids=["goal-arm"], evidence_refs=["outcome-a", "evidence-a"],
        reason_codes=["provider_failed"], recommended_cognition="slow",
    )
    request = request_for(opportunity)
    context = request.context
    evidence = {
        "evidence_id": "evidence-a",
        "completion_qualification": {
            "evaluated_at": "2026-01-01T01:00:00Z",
            "status": "stale",
            "reason_codes": ["evidence_expired"],
        },
        "observation": {"data": {
            "evaluated_at": "inspection time", "updated_ms": 2184, "source_task_id": "reported by provider",
        }},
    }
    context["execution_outcome_bundle"]["evidence"] = [evidence]
    context["recent_goal_snapshots"] = [{"goal_id": "goal-old", "responsibility_status": "satisfied"}]
    for snapshots in ("active_goal_snapshots", "recent_goal_snapshots"):
        [goal] = context[snapshots]
        goal.update(source_task_id="task-1", updated_ms=1701, metadata={"updated_ms": 1701.2, "plan_version": 3})

    def render():
        before = request.model_dump()
        model = FakeOllama({"actions": [], "memory_candidates": []})
        result = asyncio.run(ReflectionResolver(model).resolve(request))
        assert model.calls == 1 and result.evidence_refs == opportunity.evidence_refs
        assert request.model_dump() == before
        return model.prompt

    original = render()
    if variable == "evaluation":
        evidence["completion_qualification"]["evaluated_at"] = "2026-01-02T02:00:00Z"
    else:
        for snapshots in ("active_goal_snapshots", "recent_goal_snapshots"):
            [goal] = context[snapshots]
            if variable == "maintenance":
                goal["updated_ms"] = 2701
                goal["metadata"]["updated_ms"] = 2701.4
            else:
                goal["source_task_id"] = "task-2"
    assert render() == original
    assert all(value in original for value in (
        "goal-old", "satisfied", "plan_version", "evidence_expired", "stale",
        "inspection time", "2184", "reported by provider",
    ))
    evidence["observation"]["data"]["updated_ms"] = 3550
    assert render() != original
    evidence["observation"]["data"]["updated_ms"] = 2184
    evidence["completion_qualification"]["status"] = "established"
    assert render() != original


def test_reflection_groups_only_qualified_observations_on_the_current_opportunity():
    import json

    from agent.app.reflection import ReflectionModelOutput

    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome", goal_ids=["goal-arm"],
        evidence_refs=["outcome-a", "first", "second", "unavailable", "untrusted"],
        reason_codes=["provider_failed"], recommended_cognition="slow",
    )
    request = request_for(opportunity)
    bundle = request.context["execution_outcome_bundle"]
    bundle["evidence"] = [
        {
            "evidence_id": key,
            "observation": {
                "schema_validated": key != "untrusted",
                "status": "missing" if key == "unavailable" else "available",
                "data": {"summary": f"original-{key}"},
            },
        }
        for key in ("first", "other", "second", "unavailable", "untrusted")
    ]
    before = request.model_dump()
    model = FakeOllama({"actions": ["correct_user"], "correction_text": "My estimate was wrong.", "memory_candidates": []})
    result = asyncio.run(ReflectionResolver(model).resolve(request))
    assert result.actions == ["correct_user"] and not result.memory_candidates
    assert result.evidence_refs == opportunity.evidence_refs and before == request.model_dump()
    [(_, options)] = model.prompts
    schema = options["response_format"]
    assert schema == ReflectionModelOutput.model_json_schema()
    assert next(iter(schema["properties"])) == "memory_candidates"

    rows = [json.loads(line) for line in model.prompt.splitlines() if line.startswith(("{", "["))]
    [outcome] = [row for row in rows if isinstance(row, dict) and row.get("outcome_id") == "outcome-a"]
    [readings] = [row for row in rows if isinstance(row, list) and row and "evidence_id" in row[0]]
    assert [r["evidence_id"] for r in readings] == ["first", "second"]
    by_id = {r["evidence_id"]: r["data"] for r in readings}
    for row in outcome["evidence"]:
        key = row["evidence_id"]
        assert model.prompt.count(f"original-{key}") == 1
        if key in by_id:
            assert "data" not in row["observation"]
            row["observation"]["data"] = by_id[key]
    assert outcome == bundle


def test_reflection_preserves_large_bound_observation_within_the_outcome_budget():
    import json

    opportunity = CognitiveOpportunity.create(
        trigger="execution_outcome", goal_ids=["goal-arm"], evidence_refs=["outcome-a", "first"],
        reason_codes=["provider_failed"], recommended_cognition="slow",
    )
    request = request_for(opportunity)
    bundle = request.context["execution_outcome_bundle"]
    data = {"content": ""}
    bundle["evidence"] = [{
        "evidence_id": "first",
        "observation": {"schema_validated": True, "status": "available", "data": data},
    }]
    data["content"] = "X" * (9000 - len(json.dumps(bundle, separators=(",", ":"))))
    model = FakeOllama({"actions": [], "memory_candidates": []})
    asyncio.run(ReflectionResolver(model).resolve(request))
    [line] = [line for line in model.prompt.splitlines() if data["content"] in line]
    assert len(line) == 9000
    assert json.loads(line) == bundle


def test_reflection_keeps_provider_state_context_outside_execution_projection():
    opportunity = CognitiveOpportunity.create(
        trigger="provider_state", goal_ids=["goal-arm"], evidence_refs=["state-1"],
        reason_codes=["provider_failed"], recommended_cognition="slow",
    )
    request = request_for(opportunity)
    request.context["active_goal_snapshots"][0].update(source_task_id="original-task", updated_ms=847321)
    model = FakeOllama({"actions": [], "memory_candidates": []})
    asyncio.run(ReflectionResolver(model).resolve(request))
    assert "original-task" in model.prompt and "847321" in model.prompt


def test_reflection_actions_require_evidence_refs() -> None:
    import pytest

    with pytest.raises(ValueError, match="trusted evidence_refs"):
        ReflectionResolution(
            opportunity_id="opportunity-no-evidence",
            goal_ids=["goal-arm"],
            evidence_refs=[],
            reason_codes=["grasp_failed"],
            actions=["replan"],
            reason_summary="Try another route.",
        )


def test_reflection_memory_is_session_bounded_and_not_durable_profile_state() -> None:
    manager = ConversationStateManager(base_conversation_id="reflection-session")
    manager.apply_semantic_task_operations_atomically(
        [
            {
                "operation_id": "create-goal-session",
                "operation": "create",
                "goal": {
                    "goal_id": "goal-session",
                    "description": "Try the local route.",
                    "source_text": "Try the local route.",
                },
            }
        ],
        sid="sid-session-create",
        user_text="Try the local route.",
    )
    context = manager._task_context_by_goal_id("goal-session")
    assert context is not None
    context["evidence_summary"] = {
        "execution_outcome": {
            "outcome_id": "outcome-session",
            "turn_id": "turn-session",
            "evidence_ids": ["evidence-session"],
            "status": "failed",
        }
    }
    resolution = ReflectionResolution(
        opportunity_id="opportunity-session",
        goal_ids=["goal-session"],
        evidence_refs=["outcome-session", "evidence-session"],
        reason_codes=["local_route_failed"],
        actions=["propose_memory"],
        memory_candidates=[
            {
                "scope": "session",
                "kind": "calibration",
                "text": "Prefer the alternate local route for this session.",
                "confidence": 0.9,
            }
        ],
    )

    result = manager.apply_reflection_resolution(resolution, sid="sid-session")

    assert result[0]["memory_promoted"] == 1
    assert manager.snapshot()["extracted_memory"]
    assert "Prefer the alternate local route" in manager.session_memory()["memory_summary"]
    assert manager.snapshot()["durable_profile_memory"]["entries"] == []

    manager.start_new_conversation(reason="session_boundary")

    assert manager.snapshot()["extracted_memory"] == []
    assert manager.session_memory()["memory_summary"] == "None"
    assert manager.snapshot()["durable_profile_memory"]["entries"] == []


def test_reflection_contract_cannot_request_stable_mind_or_system_mutation() -> None:
    with pytest.raises(ValueError):
        ReflectionResolution.model_validate(
            {
                "opportunity_id": "opportunity-system-mutation",
                "goal_ids": ["goal-1"],
                "evidence_refs": ["outcome-1"],
                "actions": ["mutate_stable_mind"],
                "reason_summary": "Rewrite the shared identity policy.",
            }
        )

    with pytest.raises(ValueError):
        ReflectionResolution.model_validate(
            {
                "opportunity_id": "opportunity-extra-authority",
                "goal_ids": ["goal-1"],
                "evidence_refs": ["outcome-1"],
                "actions": [],
                "stable_mind_patch": {"identity": "changed"},
            }
        )
