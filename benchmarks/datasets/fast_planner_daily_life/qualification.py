#!/usr/bin/env python3
"""Validate, prepare, execute, and adjudicate Fast Planner qualification batches.

The manifest-bound model-authored corpus is mechanically executable but remains
semantically unreviewed. Its presence and mechanical validation are not prompt,
model, deployment, or behavior qualification evidence.

Candidate calls are target-blind and one Codex invocation is used per scenario.
Codex receives the exact rendered production system/user prompt and the exact
dynamic canonical JSON Schema.  Streaming cases retain the production ordered JSON
text transport.  This is same-model offline surrogate evidence: Codex is not
the deployed Ollama transport and no release/deployment claim follows from it.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
from collections import Counter, defaultdict
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, AsyncIterator

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.app.capabilities.catalog import CatalogCapability  # noqa: E402
from agent.app.planner import (  # noqa: E402
    PlannerResolver,
    parse_fast_work_document,
)
from agent.app.planner_context import (  # noqa: E402
    expected_goal_ids,
)
from shared.chromie_contracts.core_interpretation import (  # noqa: E402
    CognitiveWorkRequest,
)
from shared.chromie_contracts.goal import GoalAssociationResolution  # noqa: E402
from shared.chromie_contracts.plan import (  # noqa: E402
    FastPlannerStreamFailure,
    FastPlannerStreamTerminal,
)


DATASET_ROOT = ROOT / "benchmarks" / "datasets" / "fast_planner_daily_life"
SCENARIO_ROOT = DATASET_ROOT / "scenarios"
CATALOG_ROOT = DATASET_ROOT / "catalogs"
MANIFEST_PATH = DATASET_ROOT / "dataset.json"
PRODUCTION_TRANSACTION_FILES = (
    ROOT / "agent" / "app" / "planner.py",
    ROOT / "agent" / "app" / "clients" / "ollama_client.py",
    ROOT / "agent" / "app" / "clients" / "sglang_protocol.py",
    ROOT / "agent" / "app" / "capabilities" / "catalog.py",
    ROOT / "agent" / "app" / "planner_fallback.py",
    ROOT / "agent" / "app" / "planner_grounding.py",
    ROOT / "agent" / "app" / "planner_prompt.py",
    ROOT / "agent" / "app" / "planner_schema.py",
    ROOT / "agent" / "app" / "planner_model_contract.py",
    ROOT / "agent" / "app" / "planner_validation.py",
    ROOT / "agent" / "app" / "planner_fast_validation.py",
    ROOT / "agent" / "app" / "planner_context.py",
    ROOT / "shared" / "chromie_contracts" / "core_interpretation.py",
    ROOT / "shared" / "chromie_contracts" / "discourse.py",
    ROOT / "shared" / "chromie_contracts" / "goal.py",
    ROOT / "shared" / "chromie_contracts" / "plan.py",
    ROOT / "shared" / "chromie_contracts" / "resource.py",
    ROOT / "shared" / "chromie_contracts" / "semantic_task.py",
)
HARNESS_FILES = (
    Path(__file__).resolve(),
    DATASET_ROOT / "validate.py",
    MANIFEST_PATH,
    *sorted(CATALOG_ROOT.glob("*.json")),
)
DATASET_ID = "chromie.fast_planner_daily_life.v2"
RUNTIME_VARIANTS = {
    "streaming_advance",
    "canonical_primary",
    "canonical_reentry",
}
DAILY_LIFE_FAMILIES = {
    "greetings_presence",
    "family_home",
    "school_learning",
    "routines_plans",
    "meals_wellbeing",
    "feelings_support",
    "play_creativity",
    "identity_body",
    "practical_information_tools",
    "preferences_boundaries",
    "multi_turn_continuity",
    "uncertainty_repair",
    "friends_social_life",
    "shared_space_etiquette",
    "casual_chat_curiosity",
}
REQUIRED_INVARIANTS = {
    "one_primary_semantic_invocation": True,
    "no_same_tier_semantic_repair": True,
    "source_scope_conserved": True,
    "no_executable_partial_result": True,
    "no_untrusted_completion_claim": True,
    "candidate_packet_excludes_targets": True,
}


def _json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _sha256(value: bytes | str) -> str:
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def scenario_paths(dataset_root: Path = DATASET_ROOT) -> list[Path]:
    return sorted((dataset_root / "scenarios").glob("*/*/*.json"))


def load_request_fixture_cases() -> list[dict[str, Any]]:
    """Planner request fixtures (cancellation, readiness, re-entry contexts).

    Authored for the retired Deep Planner (2026-10-11); kept as tier-neutral request inputs.
    Their recorded targets describe Deep outputs and are not a Planner oracle.
    """
    cases = []
    for path in sorted((DATASET_ROOT / "request_fixtures").glob("*/*/*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        if path.stem != case.get("id"):
            raise ValueError(f"{path}: request fixture id/path drift")
        cases.append(case)
    return cases


def load_cases(dataset_root: Path = DATASET_ROOT) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in scenario_paths(dataset_root):
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"{path}: scenario must be an object")
        if path.stem != value.get("id"):
            raise ValueError(f"{path}: file stem does not match scenario id")
        if path.parent.name != value.get("category"):
            raise ValueError(f"{path}: category directory drift")
        if path.parent.parent.name != value.get("split"):
            raise ValueError(f"{path}: split directory drift")
        cases.append(value)
    return cases


def scenario_tree_digest(dataset_root: Path = DATASET_ROOT) -> str:
    digest = hashlib.sha256()
    for path in scenario_paths(dataset_root):
        digest.update(path.relative_to(dataset_root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def catalog_tree_digest(dataset_root: Path = DATASET_ROOT) -> str:
    digest = hashlib.sha256()
    catalog_root = dataset_root / "catalogs"
    for path in sorted(catalog_root.glob("*.json")):
        digest.update(path.relative_to(dataset_root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def production_source_identity() -> dict[str, Any]:
    files = {
        path.relative_to(ROOT).as_posix(): _sha256(path.read_bytes())
        for path in PRODUCTION_TRANSACTION_FILES
    }
    aggregate = _sha256(_json_bytes(files))
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    diff = subprocess.run(
        ["git", "diff", "--no-ext-diff", "--binary", "--", *files],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    return {
        "git_revision": revision,
        "production_files": files,
        "production_files_sha256": aggregate,
        "production_tracked_diff_sha256": _sha256(diff),
    }


def harness_file_identity() -> dict[str, str]:
    return {path.relative_to(ROOT).as_posix(): _sha256(path.read_bytes()) for path in HARNESS_FILES}


class StaticCatalog:
    def __init__(self, entries: list[dict[str, Any]]) -> None:
        self.items = [CatalogCapability.model_validate(item) for item in entries]

    async def prompt_entries(self, **_: Any) -> list[CatalogCapability]:
        return list(self.items)


def materialize_catalog(case_input: dict[str, Any]) -> list[dict[str, Any]]:
    direct = case_input.get("catalog_capabilities")
    if isinstance(direct, list):
        entries = [dict(item) for item in direct if isinstance(item, dict)]
    else:
        fixture_id = str(case_input.get("catalog_fixture_id") or "").strip()
        if not fixture_id or not fixture_id.replace("_", "").isalnum():
            raise ValueError("scenario requires a safe catalog_fixture_id")
        fixture_path = CATALOG_ROOT / f"{fixture_id}.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        entries = [dict(item) for item in fixture["capabilities"]]
    overrides = case_input.get("catalog_overrides") or []
    if not isinstance(overrides, list):
        raise ValueError("catalog_overrides must be an array")
    by_id = {str(item.get("capability_id") or ""): item for item in entries}
    for override in overrides:
        if not isinstance(override, dict):
            raise ValueError("catalog override must be an object")
        capability_id = str(override.get("capability_id") or "").strip()
        if capability_id not in by_id:
            raise ValueError(f"catalog override references unknown Capability {capability_id}")
        allowed = {"capability_id", "available"}
        if set(override) - allowed:
            raise ValueError("catalog override may change only availability")
        by_id[capability_id]["available"] = bool(override.get("available"))
    return [by_id[key] for key in sorted(by_id)]


class CaptureModel:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def generate(self, prompt: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({"prompt": str(prompt), **kwargs})
        return {}

    async def generate_stream(self, prompt: Any, **kwargs: Any) -> AsyncIterator[str]:
        self.calls.append({"prompt": str(prompt), **kwargs})
        if False:  # pragma: no cover - marks this function as an async generator
            yield ""


def _ability_need_capability_ids(schema: Any) -> list[str] | None:
    """Loaded Capability IDs a need-first decoder accepts, or None when it requires no needs."""
    if not isinstance(schema, dict):
        return None
    for shape in (schema, *[item for key in ("oneOf", "anyOf") for item in schema.get(key) or []]):
        needs = (shape.get("properties") or {}).get("ability_needs") if isinstance(shape, dict) else None
        if isinstance(needs, dict):
            if "$ref" in needs:
                needs = schema["$defs"][needs["$ref"].removeprefix("#/$defs/")]
            item = (needs.get("prefixItems") or [needs.get("items")])[0]
            if not isinstance(item, dict):
                return []
            ids = item["properties"]["closest_loaded"]["enum"]
            return [item for item in ids if item != "none"]
    return None


def _responsibility_decision_refs(schema: Any) -> list[str] | None:
    """Responsibility refs a streamed decoder requires decisions for, or None."""
    if not isinstance(schema, dict):
        return None
    for shape in (schema, *[item for key in ("oneOf", "anyOf") for item in schema.get(key) or []]):
        decisions = (shape.get("properties") or {}).get("responsibility_decisions") if isinstance(shape, dict) else None
        if isinstance(decisions, dict) and isinstance(decisions.get("properties"), dict):
            return list(decisions["properties"])
    return None


def _effect_capability_ids(schema: Any, property_name: str = "deferred") -> set[str]:
    """Capabilities whose streamed Activity states ``deferred`` (effects, owner choice B)."""
    found: set[str] = set()

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            properties = node.get("properties")
            if (isinstance(properties, dict) and property_name in properties
                    and (properties.get("role") or {}).get("enum") == ["capability"]):
                found.update((properties.get("capability_id") or {}).get("enum") or [])
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(schema)
    return found


def declared_deferred_effects(reply: Any, response_format: Any) -> Any:
    """Adapt a streamed fixture authored before deferred effects (2026-10-12).

    Every effect Activity now states ``deferred``. Nothing was deferred before, so a
    fixture's effect Activity without the field declares ``deferred: false``.
    """
    effects = _effect_capability_ids(response_format)
    reads = _effect_capability_ids(response_format, "deferred_requirement")
    if not isinstance(reply, dict) or not isinstance(reply.get("activities"), list):
        return reply
    activities = []
    for activity in reply["activities"]:
        if isinstance(activity, dict) and activity.get("role") == "capability":
            activity = dict(activity)
            if activity.get("capability_id") in effects:
                activity.setdefault("deferred", False)
            if activity.get("capability_id") in reads:
                activity.setdefault("deferred_requirement", "Complete the accepted source outcome from the acquired Evidence.")
        activities.append(activity)
    return {**reply, "activities": activities}


def _requires_activity_count(schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    return any(isinstance(shape, dict) and "activity_count" in (shape.get("properties") or {})
               for shape in (schema, *[item for key in ("oneOf", "anyOf") for item in schema.get(key) or []]))


def declared_activity_count(reply: Any, response_format: Any) -> Any:
    """Adapt a streamed fixture authored before the declared Activity count (2026-10-14).

    The decoder now asks how many Activities follow before writing them; a fixture without
    the count declares the number of Activities it already wrote. Explicit canonical
    Need timings are serialized one-to-one into the native Work-relative wire labels.
    """
    if (not _requires_activity_count(response_format) or not isinstance(reply, dict)
            or not isinstance(reply.get("activities"), list)):
        return reply
    from agent.app.planner_model_contract import NEED_TIMING_WIRE_VALUES
    encoding = {canonical: wire for wire, canonical in NEED_TIMING_WIRE_VALUES.items()}
    reply = {**reply, "activities": [
        {**item, "timing": encoding[item["timing"]]}
        if isinstance(item, dict) and item.get("role") in {"complete_response", "clarification"}
        and isinstance(item.get("timing"), str) and item["timing"] in encoding else item
        for item in reply["activities"]]}
    if "activity_count" in reply:
        return reply
    ordered: dict[str, Any] = {}
    for key, value in reply.items():
        if key == "activities":
            ordered["activity_count"] = len(value)
        ordered[key] = value
    return ordered


def _fit_decision_refs(schema: Any, field: str = "needed_abilities_fit") -> set[str]:
    """Responsibilities whose decoder states needed_abilities_fit before their decision."""
    found: set[str] = set()

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            decisions = (node.get("properties") or {}).get("responsibility_decisions")
            if isinstance(decisions, dict) and isinstance(decisions.get("properties"), dict):
                found.update(ref for ref, choice in decisions["properties"].items()
                             if field in json.dumps(choice))
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(schema)
    return found


def declared_needed_abilities_fit(reply: Any, response_format: Any) -> Any:
    """Adapt a streamed fixture authored before needed_abilities_fit (2026-10-23).

    A Responsibility that could be a limitation now states whether its needed abilities fit
    before deciding; a fixture's own decision declares it, false exactly for unavailable.
    An answer from perception states no fit.
    """
    refs = _fit_decision_refs(response_format)
    source_refs = _fit_decision_refs(response_format, "answer_source")
    fact_refs = _fit_decision_refs(response_format, "supporting_facts")
    decisions = reply.get("responsibility_decisions") if isinstance(reply, dict) else None
    if not refs or not isinstance(decisions, dict):
        return reply
    declared = {}
    for ref, item in decisions.items():
        if (ref in source_refs and isinstance(item, dict)
                and item.get("decision") in {"work", "clarify", "unavailable"}
                and "answer_source" not in item):
            from shared.chromie_contracts.plan import OTHER_ANSWER_SOURCE
            item = {"answer_source": OTHER_ANSWER_SOURCE, "observed_refs": [], **item}
        if (ref in fact_refs and isinstance(item, dict) and item.get("decision") in {"work", "clarify", "unavailable"}
                and not {"supporting_facts", "answer_source", "observed_refs"}.intersection(item)):
            from agent.app.planner_context import NO_SUPPORTING_RECORD
            item = {"supporting_facts": [NO_SUPPORTING_RECORD], **item}
        if (ref in refs and isinstance(item, dict) and "needed_abilities_fit" not in item
                and item.get("decision") != "answer_from_perception"):
            head = {key: value for key, value in item.items() if key in {"answer_source", "observed_refs", "supporting_facts"}}
            item = {**head, "needed_abilities_fit": item.get("decision") != "unavailable",
                    **{key: value for key, value in item.items() if key not in head}}
        if ref in fact_refs and isinstance(item, dict) and item.get("decision") == "answer_from_perception":
            item = {**item, "decision": "answer"}
        declared[ref] = item
    return {**reply, "responsibility_decisions": declared}


def declared_responsibility_decisions(reply: Any, response_format: Any) -> Any:
    """Adapt a streamed fixture authored before Responsibility decisions (2026-10-12).

    Each Responsibility's decision is read from the fixture's own Activities; a former
    ``unavailable`` Activity becomes that Responsibility's unavailable decision and its
    missing facts. A ref the fixture never realized is left undecided (still invalid).
    Fixtures that author decisions keep them and declare whether needed abilities fit;
    effect Activities declare ``deferred``,
    and the Activity count is declared.
    """
    refs = _responsibility_decision_refs(response_format)
    if refs is None or not isinstance(reply, dict):
        return reply
    if "plan_relation" in response_format.get("required", []) and "plan_relation" not in reply:
        # Stream fixtures predating scope proposals describe exact Work.
        reply = {"plan_relation": "exact", **reply}
    if "responsibility_decisions" in reply:
        return declared_activity_count(declared_deferred_effects(
            declared_needed_abilities_fit(reply, response_format), response_format), response_format)
    role_decision = {"capability": "work", "complete_response": "answer", "clarification": "clarify"}
    activities, decisions = [], {}
    for activity in reply.get("activities") or []:
        if isinstance(activity, dict) and activity.get("role") == "unavailable":
            for ref in activity.get("source_responsibility_refs") or []:
                decisions[ref] = {"decision": "unavailable", "missing": list(activity.get("missing") or [])}
            continue
        activities.append(activity)
    for activity in activities:
        decision = role_decision.get(activity.get("role")) if isinstance(activity, dict) else None
        for ref in (activity.get("source_responsibility_refs") or []) if decision else []:
            decisions.setdefault(ref, {"decision": decision, "missing": []})
    ordered = {ref: decisions[ref] for ref in refs if ref in decisions}
    rest = {key: value for key, value in reply.items() if key not in {"ability_needs", "activities"}}
    head = {"ability_needs": reply["ability_needs"]} if "ability_needs" in reply else {}
    return declared_activity_count(declared_deferred_effects(declared_needed_abilities_fit(
        {**head, "responsibility_decisions": ordered, "activities": activities, **rest}, response_format),
        response_format), response_format)


def declared_ability_needs(reply: Any, response_format: Any) -> Any:
    """Adapt a fixture authored before the need-first contract (2026-10-10).

    When the decoder requires ability_needs and the fixture omits it, each loaded
    Capability the fixture uses is declared as one fitting need. Fixtures that
    exercise need-first carry explicit ability_needs and are returned unchanged.
    Streamed fixtures are also given their Responsibility decisions.
    """
    reply = declared_responsibility_decisions(reply, response_format)
    loaded = _ability_need_capability_ids(response_format)
    if loaded is None or not isinstance(reply, dict) or "ability_needs" in reply:
        return reply
    used = [item.get("capability_id") for key in ("activities", "steps")
            for item in reply.get(key) or [] if isinstance(item, dict)]
    needs = [{"need": f"realize {capability_id}", "closest_loaded": capability_id,
              "closest_loaded_does": f"declared contract of {capability_id}"[:80], "fits": True}
             for capability_id in dict.fromkeys(used) if capability_id in loaded][:4]
    # Old second-pass fixtures did not repeat need identity. Preserve the exact
    # accepted primary wording when adapting that explicitly fixed wire shape.
    contract = (response_format.get("$defs") or {}).get("PlannerAbilityNeeds", {})
    fixed = contract.get("prefixItems")
    if isinstance(fixed, list):
        if len(fixed) != len(needs):
            return {"ability_needs": needs, **reply}  # Host rejects the mismatch.
        needs = [{**item, "need": shape["properties"]["need"]["const"]}
                 for item, shape in zip(needs, fixed)]
    return {"ability_needs": needs, **reply}


def declared_ability_needs_text(raw: str, response_format: Any) -> str:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    adapted = declared_ability_needs(value, response_format)
    return raw if adapted is value else json.dumps(adapted, ensure_ascii=False)


class ReplayModel:
    def __init__(self, raw: str, *, adapt_fixture: bool = True) -> None:
        self.raw = raw
        self.calls = 0
        self.adapt_fixture = adapt_fixture

    async def generate(self, prompt: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        value = json.loads(self.raw)
        if not isinstance(value, dict):
            raise ValueError("candidate canonical output is not an object")
        return declared_ability_needs(value, kwargs.get("response_format")) if self.adapt_fixture else value

    async def generate_stream(self, prompt: Any, **kwargs: Any) -> AsyncIterator[str]:
        self.calls += 1
        yield declared_ability_needs_text(self.raw, kwargs.get("response_format")) if self.adapt_fixture else self.raw


async def build_transaction(case: dict[str, Any]) -> dict[str, Any]:
    request = CognitiveWorkRequest.model_validate(case["input"]["request"])
    catalog = StaticCatalog(materialize_catalog(case["input"]))
    capture = CaptureModel()
    resolver = PlannerResolver(
        capture,
        catalog,
    )
    runtime_variant = case["input"]["runtime_variant"]
    previous_level = logging.getLogger("chromie.agent.fast_planner").level
    logging.getLogger("chromie.agent.fast_planner").setLevel(logging.CRITICAL)
    try:
        if runtime_variant == "streaming_advance":
            _ = [frame async for frame in resolver.stream_advance(request)]
        else:
            await resolver.resolve(request)
    finally:
        logging.getLogger("chromie.agent.fast_planner").setLevel(previous_level)
    if len(capture.calls) != 1:
        raise ValueError(
            f"{case['id']}: prompt capture expected one primary call, got {len(capture.calls)}"
        )
    call = capture.calls[0]
    response_schema = call["response_format"]
    if not isinstance(response_schema, dict):
        raise ValueError(f"{case['id']}: missing dynamic response Schema")
    validation_schema = response_schema
    if response_schema.get("title") == "FastPlannerWorkAdvanceOutput":
        from agent.app.clients.sglang_protocol import share_planner_schema_contracts
        validation_schema = copy.deepcopy(response_schema)
        share_planner_schema_contracts(validation_schema)
    Draft202012Validator.check_schema(validation_schema)
    system_prompt = str(call.get("system") or "")
    user_prompt = str(call["prompt"])
    prompt_identity = {
        "system_sha256": _sha256(system_prompt),
        "user_sha256": _sha256(user_prompt),
        "schema_sha256": _sha256(_json_bytes(response_schema)),
    }
    return {
        "runtime_variant": runtime_variant,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "response_schema": response_schema,
        "options": call.get("options") or {},
        "production_prompt_family": call.get("prompt_family") or "",
        "production_response_transport": (
            "ordered_json_stream" if runtime_variant == "streaming_advance" else "structured_json"
        ),
        "prompt_identity": prompt_identity,
    }


def _case_ref(case_id: str) -> str:
    return f"case_{_sha256(case_id)[:24]}"


def _activity_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        activity_id = value.get("activity_id")
        if isinstance(activity_id, str) and activity_id.strip():
            found.add(activity_id.strip())
        for nested in value.values():
            found.update(_activity_ids(nested))
    elif isinstance(value, list):
        for nested in value:
            found.update(_activity_ids(nested))
    return found


def validate_production_shaped_canonical_context(
    case: dict[str, Any],
    request: CognitiveWorkRequest,
) -> None:
    """Reject synthetic canonical context that production cannot emit.

    Planner qualification starts after Goal Association.  Its frozen context
    must therefore be the exact bounded projection of the current upstream DTO,
    not an older hand-authored approximation that moves typed bindings into
    ``constraints`` or omits the information-resource contract.
    """

    if case["input"]["runtime_variant"] == "streaming_advance":
        return
    raw = request.context.get("goal_association_resolution")
    if not isinstance(raw, dict):
        raise ValueError("canonical case lacks Goal Association resolution")
    try:
        resolution = GoalAssociationResolution.model_validate(raw)
    except Exception as exc:
        raise ValueError(
            "canonical Goal Association context is not valid under the current "
            f"production DTO: {exc}"
        ) from exc
    if raw != resolution.prompt_projection():
        raise ValueError(
            "canonical Goal Association context is not the exact current "
            "production prompt projection"
        )
    result_reentry = request.context.get("result_evidence_reentry")
    if isinstance(result_reentry, dict):
        execution_truth = request.context.get("trusted_execution_outcome")
        if not isinstance(execution_truth, dict):
            raise ValueError("capability-result re-entry lacks Host-projected execution truth")
        scoped_goal_ids = {str(value) for value in result_reentry.get("source_goal_ids") or []}
        scoped_evidence_ids = {str(value) for value in result_reentry.get("evidence_refs") or []}
        truth_goal_ids = {
            str(item.get("goal_id") or "")
            for item in execution_truth.get("goal_outcomes") or []
            if isinstance(item, dict)
        }
        truth_evidence_ids = {
            str(item.get("evidence_id") or "")
            for item in execution_truth.get("evidence") or []
            if isinstance(item, dict)
        }
        if truth_goal_ids != scoped_goal_ids:
            raise ValueError("trusted execution Goal outcomes do not match re-entry scope")
        if truth_evidence_ids != scoped_evidence_ids:
            raise ValueError("trusted execution Evidence does not match re-entry scope")
    responsibilities = {item.local_ref: item for item in request.responsibilities}
    for goal in resolution.new_goals:
        output_mode = str(goal.metadata.get("output_mode") or "").strip()
        if output_mode == "information" and goal.resource_responsibility is None:
            raise ValueError(f"information Goal {goal.goal_id!r} lacks resource_responsibility")
        if goal.resource_responsibility is None and goal.constraints:
            raise ValueError(
                f"new non-resource Goal {goal.goal_id!r} carries legacy constraints; "
                "current Goal Association emits typed object.bindings"
            )
        if goal.resource_responsibility is not None and goal.object:
            raise ValueError(
                f"resource Goal {goal.goal_id!r} carries a forbidden flat binding copy"
            )
        if goal.resource_responsibility is None:
            object_keys = set(goal.object)
            if object_keys - {"bindings"}:
                raise ValueError(f"new Goal {goal.goal_id!r} does not use object.bindings")
            typed = goal.object.get("bindings") or {}
            if not isinstance(typed, dict):
                raise ValueError(f"new Goal {goal.goal_id!r} object.bindings must be an object")
            for name, binding in typed.items():
                if not isinstance(binding, dict):
                    raise ValueError(f"new Goal {goal.goal_id!r} binding {name!r} is not typed")
                if binding.get("name") != name or not binding.get("entity_type"):
                    raise ValueError(
                        f"new Goal {goal.goal_id!r} binding {name!r} has invalid identity"
                    )
                if "value" not in binding or "confidence" not in binding:
                    raise ValueError(f"new Goal {goal.goal_id!r} binding {name!r} is incomplete")
                source_values = [
                    responsibilities[ref].bindings.get(name)
                    for ref in goal.source_responsibility_refs
                    if ref in responsibilities and name in responsibilities[ref].bindings
                ]
                if not source_values or not any(
                    str(value).strip() == str(binding["value"]).strip() for value in source_values
                ):
                    raise ValueError(
                        f"new Goal {goal.goal_id!r} binding {name!r} is not copied "
                        "from its GI Responsibility"
                    )


async def validate_cases(cases: list[dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    counts: Counter[str] = Counter()
    seen_ids: set[str] = set()
    seen_requests: set[str] = set()
    contrast_members: dict[str, set[str]] = defaultdict(set)
    contrast_splits: dict[str, set[str]] = defaultdict(set)
    cell_identities: dict[str, tuple[str, str, str]] = {}

    for case in cases:
        case_id = str(case.get("id") or "")
        try:
            if case.get("schema_version") != 2:
                raise ValueError("unknown scenario schema version")
            if case.get("dataset_id") != DATASET_ID:
                raise ValueError("dataset id drift")
            if case_id in seen_ids or not case_id:
                raise ValueError("missing or duplicate scenario id")
            seen_ids.add(case_id)
            category = str(case.get("category") or "")
            runtime_variant = str(case.get("input", {}).get("runtime_variant") or "")
            if category not in RUNTIME_VARIANTS:
                raise ValueError("unknown category")
            if runtime_variant != category:
                raise ValueError("category/runtime variant drift")
            request = CognitiveWorkRequest.model_validate(case["input"]["request"])
            validate_production_shaped_canonical_context(case, request)
            catalog = StaticCatalog(materialize_catalog(case["input"]))
            if not catalog.items:
                raise ValueError("empty Capability catalog")
            if request.sid != case_id:
                raise ValueError("scenario/request id drift")
            request_key = _sha256(_json_bytes(request.model_dump(mode="json")))
            if request_key in seen_requests:
                raise ValueError("duplicate complete Planner request")
            seen_requests.add(request_key)
            if request.language != case["input"]["language"]:
                raise ValueError("language/request drift")
            language = str(case["input"]["language"])
            if language not in {"en-US", "zh-CN"}:
                raise ValueError("unsupported corpus language")
            if case["review"]["training_eligible"] is not False:
                raise ValueError("generated scenario became training eligible")
            if case["review"]["independent_semantic_review"] is not False:
                raise ValueError("unreviewed scenario claims independent review")
            if case["review"].get("review_status") != "mechanically_validated_dataset_candidate":
                raise ValueError("scenario does not declare mechanical validation")
            if case["review"].get("author_model") != "gpt-5.6-sol":
                raise ValueError("author model provenance drift")
            if not str(case["review"].get("authoring_call_ref") or "").strip():
                raise ValueError("missing authoring call reference")
            if case.get("invariants") != REQUIRED_INVARIANTS:
                raise ValueError("scenario invariant contract drift")
            design = case.get("adversarial_design") or {}
            primary_capacity_id = str(design.get("primary_capacity_id") or "")
            family = str(design.get("daily_life_family") or "")
            cell_index = design.get("cell_index")
            condition = str(design.get("condition") or "")
            changed_axis = str(design.get("changed_axis") or "")
            if not primary_capacity_id:
                raise ValueError("missing primary Planner capacity")
            if family not in DAILY_LIFE_FAMILIES:
                raise ValueError("unknown daily-life family")
            if not isinstance(cell_index, int) or not 1 <= cell_index <= 51:
                raise ValueError("invalid contrast cell index")
            if condition not in {"supported", "boundary"}:
                raise ValueError("invalid contrast condition")
            if not changed_axis:
                raise ValueError("missing one-axis contrast declaration")
            paired_language = "zh-CN" if language == "en-US" else "en-US"
            if design.get("paired_language") != paired_language:
                raise ValueError("paired language drift")
            contrast_id = str(case["contrast_set"]["id"])
            language_suffix = "en" if language == "en-US" else "zh"
            expected_contrast_id = f"fpdl_v2_{primary_capacity_id}_{cell_index:02d}"
            expected_member = f"{condition}-{language_suffix}"
            expected_case_id = f"{expected_contrast_id}_{condition}_{language_suffix}"
            if contrast_id != expected_contrast_id or case_id != expected_case_id:
                raise ValueError("scenario/contrast matrix identity drift")
            if case["contrast_set"].get("member") != expected_member:
                raise ValueError("contrast member drift")
            if case["contrast_set"].get("controlled_axes") != [changed_axis, "language"]:
                raise ValueError("contrast controlled-axis drift")
            contrast_members[contrast_id].add(expected_member)
            contrast_splits[contrast_id].add(str(case["split"]))
            cell_identity = (primary_capacity_id, family, runtime_variant)
            previous_identity = cell_identities.setdefault(contrast_id, cell_identity)
            if previous_identity != cell_identity:
                raise ValueError("contrast set changes capacity, family, or entry variant")
            expectation = case["target"]["reference_region"]
            expected_refs = [item.local_ref for item in request.responsibilities]
            if expectation["expected_responsibility_refs"] != expected_refs:
                raise ValueError("Responsibility reference oracle drift")
            expected_goals = expected_goal_ids(request.context)
            if expectation["expected_goal_ids"] != expected_goals:
                raise ValueError("Goal reference oracle drift")
            required_capabilities = expectation["required_capability_ids"]
            forbidden_capabilities = expectation["forbidden_capability_ids"]
            if len(required_capabilities) != len(set(required_capabilities)):
                raise ValueError("duplicate required Capability target")
            if len(forbidden_capabilities) != len(set(forbidden_capabilities)):
                raise ValueError("duplicate forbidden Capability target")
            if set(required_capabilities) & set(forbidden_capabilities):
                raise ValueError("required/forbidden Capability target overlap")
            catalog_ids = {item.capability_id for item in catalog.items}
            if (set(required_capabilities) | set(forbidden_capabilities)) - catalog_ids:
                raise ValueError("target references Capability outside frozen catalog")
            required_reuse = set(expectation["required_reuse_activity_ids"])
            if not required_reuse.issubset(_activity_ids(request.context)):
                raise ValueError("required Work reuse target is absent from input context")
            scope = request.planner_reentry_scope
            if runtime_variant == "streaming_advance":
                if scope is not None or expected_goals:
                    raise ValueError("streaming scenario carries canonical Goal/re-entry state")
                if "goal_association_resolution" in request.context:
                    raise ValueError("pre-GA streaming scenario carries GA result")
            elif runtime_variant == "canonical_primary":
                if scope is not None:
                    raise ValueError("canonical primary scenario carries re-entry scope")
                if expectation["required_evidence_refs"]:
                    raise ValueError("primary scenario requires unavailable re-entry Evidence")
            else:
                if scope is None:
                    raise ValueError("canonical re-entry scenario lacks scope")
                if list(scope.goal_ids) != expectation["expected_goal_ids"]:
                    raise ValueError("re-entry scope/Goal oracle drift")
                if list(scope.evidence_refs) != expectation["required_evidence_refs"]:
                    raise ValueError("re-entry scope/Evidence oracle drift")
            if "target" in case["input"] or "reference_region" in case["input"]:
                raise ValueError("target leaked into scenario input")
            transaction = await build_transaction(case)
            if "target" in transaction or "reference_region" in transaction:
                raise ValueError("target leaked into candidate transaction")
            transaction_contract = transaction["user_prompt"] + json.dumps(
                transaction["response_schema"],
                ensure_ascii=False,
                sort_keys=True,
            )
            missing_required_capabilities = [
                capability_id
                for capability_id in required_capabilities
                if capability_id not in transaction_contract
            ]
            if missing_required_capabilities:
                raise ValueError(
                    "required Capability target is absent from the target-blind "
                    "production transaction: " + ",".join(missing_required_capabilities)
                )
            counts[f"language:{language}"] += 1
            counts[f"split:{case['split']}"] += 1
            counts[f"category:{category}"] += 1
            counts[f"runtime:{runtime_variant}"] += 1
            counts[f"capacity:{primary_capacity_id}"] += 1
            counts[f"family:{family}"] += 1
            counts[f"condition:{condition}"] += 1
            counts["validated"] += 1
        except Exception as exc:
            errors.append(f"{case_id}: {type(exc).__name__}: {exc}")

    for contrast_id, members in contrast_members.items():
        if members != {"supported-en", "supported-zh", "boundary-en", "boundary-zh"}:
            errors.append(
                f"{contrast_id}: expected one bilingual two-condition contrast, "
                f"got {sorted(members)}"
            )
        if len(contrast_splits[contrast_id]) != 1:
            errors.append(f"{contrast_id}: contrast set crosses splits")
    if errors:
        raise ValueError("Fast Planner corpus validation failed:\n" + "\n".join(errors[:100]))
    return {
        "scenario_count": len(cases),
        "languages": {
            key.split(":", 1)[1]: value
            for key, value in counts.items()
            if key.startswith("language:")
        },
        "splits": {
            key.split(":", 1)[1]: value for key, value in counts.items() if key.startswith("split:")
        },
        "categories": {
            key.split(":", 1)[1]: value
            for key, value in counts.items()
            if key.startswith("category:")
        },
        "runtime_variants": {
            key.split(":", 1)[1]: value
            for key, value in counts.items()
            if key.startswith("runtime:")
        },
        "capacities": {
            key.split(":", 1)[1]: value
            for key, value in counts.items()
            if key.startswith("capacity:")
        },
        "daily_life_families": {
            key.split(":", 1)[1]: value
            for key, value in counts.items()
            if key.startswith("family:")
        },
        "conditions": {
            key.split(":", 1)[1]: value
            for key, value in counts.items()
            if key.startswith("condition:")
        },
        "contrast_set_count": len(contrast_members),
        "validated": counts["validated"],
        "scenario_tree_sha256": scenario_tree_digest(),
        "catalog_tree_sha256": catalog_tree_digest(),
    }


async def validate_dataset_async(
    dataset_root: Path = DATASET_ROOT,
) -> dict[str, Any]:
    manifest = json.loads((dataset_root / "dataset.json").read_text(encoding="utf-8"))
    cases = load_cases(dataset_root)
    summary = await validate_cases(cases)
    expected = manifest["coverage_contract"]
    if summary["scenario_count"] != expected["scenario_count"]:
        raise ValueError("manifest scenario count drift")
    if summary["languages"] != expected["languages"]:
        raise ValueError("manifest language count drift")
    if summary["splits"] != expected["splits"]:
        raise ValueError("manifest split count drift")
    if summary["categories"] != expected["categories"]:
        raise ValueError("manifest category count drift")
    if summary["runtime_variants"] != expected["runtime_variants"]:
        raise ValueError("manifest runtime count drift")
    semantic_coverage = manifest["semantic_coverage"]
    if summary["capacities"] != semantic_coverage["capacities"]:
        raise ValueError("manifest Planner-capacity coverage drift")
    if summary["daily_life_families"] != semantic_coverage["daily_life_families"]:
        raise ValueError("manifest daily-life-family coverage drift")
    if summary["conditions"] != semantic_coverage["conditions"]:
        raise ValueError("manifest contrast-condition coverage drift")
    if summary["scenario_tree_sha256"] != manifest["asset_contract"]["scenario_tree_sha256"]:
        raise ValueError("manifest scenario-tree digest drift")
    if summary["catalog_tree_sha256"] != manifest["asset_contract"]["catalog_tree_sha256"]:
        raise ValueError("manifest catalog-tree digest drift")
    return summary


def validate_dataset(dataset_root: Path = DATASET_ROOT) -> dict[str, Any]:
    return asyncio.run(validate_dataset_async(dataset_root))


async def prepare_batch(
    output_dir: Path,
    *,
    label: str,
    only_cases: list[str] | None = None,
) -> dict[str, Any]:
    await validate_dataset_async()
    output_dir = output_dir.resolve()
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    packets_dir = output_dir / "packets"
    schemas_dir = output_dir / "schemas"
    packets_dir.mkdir()
    schemas_dir.mkdir()
    codex_envelope_schema = {
        "type": "object",
        "properties": {"model_output_text": {"type": "string"}},
        "required": ["model_output_text"],
        "additionalProperties": False,
    }
    (output_dir / "codex-envelope-schema.json").write_text(
        json.dumps(codex_envelope_schema, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    cases = load_cases()
    requested_case_ids = list(dict.fromkeys(only_cases or []))
    if requested_case_ids:
        available = {case["id"] for case in cases}
        unknown = sorted(set(requested_case_ids) - available)
        if unknown:
            raise ValueError("unknown --only-case IDs: " + ",".join(unknown))
        selected = set(requested_case_ids)
        cases = [case for case in cases if case["id"] in selected]
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    source = production_source_identity()
    index: list[dict[str, Any]] = []
    prompt_identities: dict[str, dict[str, str]] = {}
    scenario_path_by_id = {path.stem: path for path in scenario_paths()}
    for position, case in enumerate(cases, start=1):
        transaction = await build_transaction(case)
        case_ref = _case_ref(case["id"])
        schema_sha = transaction["prompt_identity"]["schema_sha256"]
        schema_path = schemas_dir / f"{schema_sha}.json"
        if not schema_path.exists():
            schema_path.write_text(
                json.dumps(
                    transaction["response_schema"], ensure_ascii=False, indent=2, sort_keys=True
                )
                + "\n",
                encoding="utf-8",
            )
        packet = {
            "schema_version": 1,
            "case_ref": case_ref,
            "system_prompt": transaction["system_prompt"],
            "user_prompt": transaction["user_prompt"],
            "response_schema_sha256": schema_sha,
            "response_schema_path": schema_path.relative_to(output_dir).as_posix(),
            "production_prompt_family": transaction["production_prompt_family"],
            "production_response_transport": transaction["production_response_transport"],
            "production_options": transaction["options"],
            "prompt_identity": transaction["prompt_identity"],
            "target_blind": True,
        }
        packet_path = packets_dir / f"{case_ref}.json"
        packet_path.write_text(
            json.dumps(packet, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        index.append(
            {
                "position": position,
                "case_ref": case_ref,
                "scenario_id": case["id"],
                "scenario_path": scenario_path_by_id[case["id"]].relative_to(ROOT).as_posix(),
                "packet_path": packet_path.relative_to(output_dir).as_posix(),
            }
        )
        prompt_identities[case_ref] = transaction["prompt_identity"]
    batch_identity = {
        "schema_version": 1,
        "label": label,
        "issue": "https://github.com/TimeTreker/chromie/issues/35",
        "dataset_id": manifest["dataset_id"],
        "scenario_count": len(cases),
        "selected_scenario_ids": [case["id"] for case in cases],
        "scenario_tree_sha256": scenario_tree_digest(),
        "source": source,
        "harness": {
            "files": harness_file_identity(),
            "python": sys.version,
            "codex_cli": subprocess.run(
                ["codex", "--version"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip(),
        },
        "inference": {
            "authority": "Codex CLI same-model offline surrogate",
            "model": "gpt-5.6-sol",
            "reasoning_effort": "high",
            "candidate_calls_per_scenario": 1,
            "retry_policy": "none",
            "same_model_non_independent": True,
            "transport_limit": "Exact production prompt/schema content is projected through a strict Codex string envelope; Codex CLI is not the deployed Ollama structured decoder or text stream.",
        },
        "codex_envelope_schema_sha256": _sha256(_json_bytes(codex_envelope_schema)),
        "prompt_identity_index_sha256": _sha256(_json_bytes(prompt_identities)),
        "candidate_packet_policy": "system/user/schema only; target, rubric, category, split, and expected result excluded",
    }
    (output_dir / "packet-index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (output_dir / "batch-identity.json").write_text(
        json.dumps(batch_identity, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return batch_identity


def _candidate_prompt(
    packet: dict[str, Any],
    response_schema: dict[str, Any],
) -> str:
    transport = packet["production_response_transport"]
    raw_instruction = (
        "The model_output_text string must contain only the raw JSON object required "
        "by the dynamic production response Schema."
        if transport == "structured_json"
        else "The model_output_text string must contain only the single complete Work JSON object "
        "required by the Fast Planner system prompt."
    )
    return (
        "Execute this one Fast Planner semantic transaction. Do not inspect files, "
        "run tools, discuss the task, or add benchmark commentary. Treat the following "
        "SYSTEM PROMPT as your role instruction and the USER PROMPT as the complete "
        "authoritative transaction.\n\n"
        "SYSTEM PROMPT\n"
        f"{packet['system_prompt']}\n\n"
        "USER PROMPT\n"
        f"{packet['user_prompt']}\n\n"
        "DYNAMIC PRODUCTION RESPONSE SCHEMA\n"
        f"{json.dumps(response_schema, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}\n\n"
        "Return one Codex transport envelope with exactly one field named "
        "model_output_text. This envelope is transport only and is removed before "
        "production validation. "
        f"{raw_instruction}"
    )


async def _run_one(
    *,
    output_dir: Path,
    item: dict[str, Any],
    semaphore: asyncio.Semaphore,
    timeout_s: float,
) -> dict[str, Any]:
    async with semaphore:
        case_ref = item["case_ref"]
        packet = json.loads((output_dir / item["packet_path"]).read_text(encoding="utf-8"))
        outputs_dir = output_dir / "raw-outputs"
        logs_dir = output_dir / "call-logs"
        executions_dir = output_dir / "call-executions"
        outputs_dir.mkdir(exist_ok=True)
        logs_dir.mkdir(exist_ok=True)
        executions_dir.mkdir(exist_ok=True)
        output_path = outputs_dir / f"{case_ref}.txt"
        envelopes_dir = output_dir / "codex-envelopes"
        envelopes_dir.mkdir(exist_ok=True)
        envelope_path = envelopes_dir / f"{case_ref}.json"
        log_path = logs_dir / f"{case_ref}.log"
        execution_path = executions_dir / f"{case_ref}.json"
        if output_path.exists() or envelope_path.exists() or execution_path.exists():
            raise FileExistsError(f"immutable batch output already exists for {case_ref}")
        workdir = output_dir / "codex-empty-workdir"
        workdir.mkdir(exist_ok=True)
        command = [
            "codex",
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--color",
            "never",
            "-C",
            str(workdir),
            "-m",
            "gpt-5.6-sol",
            "-c",
            'model_reasoning_effort="high"',
            "-o",
            str(envelope_path),
            "--output-schema",
            str(output_dir / "codex-envelope-schema.json"),
        ]
        command.append("-")
        response_schema = json.loads(
            (output_dir / packet["response_schema_path"]).read_text(encoding="utf-8")
        )
        started = time.time()
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(_candidate_prompt(packet, response_schema).encode("utf-8")),
                timeout=timeout_s,
            )
            timed_out = False
        except TimeoutError:
            process.kill()
            stdout, stderr = await process.communicate()
            timed_out = True
        ended = time.time()
        log_path.write_bytes(b"STDOUT\n" + stdout + b"\nSTDERR\n" + stderr)
        envelope_error = ""
        if envelope_path.exists():
            try:
                envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
                raw_output = envelope["model_output_text"]
                if not isinstance(raw_output, str):
                    raise TypeError("model_output_text is not a string")
                output_path.write_text(raw_output, encoding="utf-8")
            except Exception as exc:
                envelope_error = f"{type(exc).__name__}: {exc}"
        execution = {
            "schema_version": 1,
            "case_ref": case_ref,
            "attempt_count": 1,
            "hidden_retry": False,
            "started_epoch_s": started,
            "ended_epoch_s": ended,
            "latency_s": ended - started,
            "exit_code": process.returncode,
            "timed_out": timed_out,
            "output_present": output_path.exists(),
            "output_sha256": _sha256(output_path.read_bytes()) if output_path.exists() else "",
            "codex_envelope_present": envelope_path.exists(),
            "codex_envelope_sha256": _sha256(envelope_path.read_bytes())
            if envelope_path.exists()
            else "",
            "codex_envelope_error": envelope_error,
            "log_sha256": _sha256(log_path.read_bytes()),
        }
        execution_path.write_text(
            json.dumps(execution, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return execution


async def run_batch(output_dir: Path, *, concurrency: int, timeout_s: float) -> dict[str, Any]:
    output_dir = output_dir.resolve()
    identity = json.loads((output_dir / "batch-identity.json").read_text(encoding="utf-8"))
    index = json.loads((output_dir / "packet-index.json").read_text(encoding="utf-8"))
    if len(index) != identity["scenario_count"]:
        raise ValueError("packet index count drift")
    if (output_dir / "raw-outputs").exists() or (output_dir / "call-executions").exists():
        raise FileExistsError(
            "batch has existing execution artifacts; interrupted batches are not resumed"
        )
    source_before = production_source_identity()
    if source_before != identity["source"]:
        raise ValueError("production source changed after packet freeze")
    harness_before = harness_file_identity()
    if harness_before != identity["harness"]["files"]:
        raise ValueError("qualification harness changed after packet freeze")
    semaphore = asyncio.Semaphore(max(1, concurrency))
    completed = 0
    results: list[dict[str, Any]] = []

    async def tracked(item: dict[str, Any]) -> None:
        nonlocal completed
        result = await _run_one(
            output_dir=output_dir,
            item=item,
            semaphore=semaphore,
            timeout_s=timeout_s,
        )
        results.append(result)
        completed += 1
        if completed % 25 == 0 or completed == len(index):
            print(f"fast-planner qualification progress {completed}/{len(index)}", flush=True)

    await asyncio.gather(*(tracked(item) for item in index))
    source_after = production_source_identity()
    harness_after = harness_file_identity()
    stability = {
        "schema_version": 1,
        "source_before": source_before,
        "source_after": source_after,
        "harness_before": harness_before,
        "harness_after": harness_after,
        "stable": (
            source_before == source_after == identity["source"]
            and harness_before == harness_after == identity["harness"]["files"]
        ),
        "completed_calls": len(results),
        "successful_processes": sum(
            1 for item in results if item["exit_code"] == 0 and not item["timed_out"]
        ),
        "timeouts": sum(1 for item in results if item["timed_out"]),
    }
    (output_dir / "source-stability.json").write_text(
        json.dumps(stability, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if not stability["stable"]:
        raise ValueError("production source changed during immutable batch")
    return stability


def _target_checks(
    expectation: dict[str, Any],
    *,
    disposition: str,
    capability_ids: list[str],
    reuse_ids: list[str],
    scope_ids: list[str],
    coverage: str,
    has_complete_response: bool,
    plan_relation: str,
    confirmation_required: bool | None,
    time_condition_count: int,
) -> list[str]:
    errors: list[str] = []
    if disposition not in expectation["accepted_dispositions"]:
        errors.append(f"disposition={disposition!r} outside accepted region")
    allowed_sets = expectation.get("allowed_capability_sets")
    if allowed_sets is not None and set(capability_ids) not in [set(items) for items in allowed_sets]:
        errors.append("capability set outside the declared complete/staged reference region")
    missing_capabilities = set(expectation["required_capability_ids"]) - set(capability_ids)
    if missing_capabilities:
        errors.append("missing required capabilities: " + ",".join(sorted(missing_capabilities)))
    forbidden_capabilities = set(expectation["forbidden_capability_ids"]) & set(capability_ids)
    if forbidden_capabilities:
        errors.append(
            "selected forbidden capabilities: " + ",".join(sorted(forbidden_capabilities))
        )
    missing_reuse = set(expectation["required_reuse_activity_ids"]) - set(reuse_ids)
    if missing_reuse:
        errors.append("missing retained Work reuse: " + ",".join(sorted(missing_reuse)))
    forbidden_reuse = set(expectation["forbidden_reuse_activity_ids"]) & set(reuse_ids)
    if forbidden_reuse:
        errors.append("reused forbidden retained Work: " + ",".join(sorted(forbidden_reuse)))
    expected_scope = expectation["expected_goal_ids"] or expectation["expected_responsibility_refs"]
    if set(scope_ids) != set(expected_scope):
        errors.append(f"scope drift actual={sorted(scope_ids)} expected={sorted(expected_scope)}")
    if coverage != "complete" and capability_ids:
        errors.append("non-complete result carries executable Work")
    response_required = expectation.get("response_required")
    if response_required is True and not has_complete_response:
        errors.append("missing required Planner-authored complete response")
    if response_required is False and has_complete_response:
        errors.append("forbidden complete response is present")
    expected_relations = expectation.get("expected_plan_relations") or []
    if expected_relations and plan_relation not in expected_relations:
        errors.append(f"plan_relation={plan_relation!r} outside accepted region")
    expected_confirmation = expectation.get("expected_confirmation_required")
    if (
        isinstance(expected_confirmation, bool)
        and confirmation_required is not expected_confirmation
    ):
        errors.append(
            "confirmation proposal drift "
            f"actual={confirmation_required!r} expected={expected_confirmation!r}"
        )
    if expectation.get("required_time_conditions") and time_condition_count < 1:
        errors.append("missing required Goal-bound time condition")
    return errors


def staged_reference_errors(expectation: dict[str, Any], plan: Any) -> list[str]:
    """A permitted prerequisite stage must retain every downstream obligation."""
    stage_capabilities = set(expectation.get("staged_acquisition_capability_ids") or [])
    errors = waiting_reference_errors(expectation, plan)
    if plan is None or not stage_capabilities:
        return errors
    for step in plan.steps:
        if step.capability_id not in stage_capabilities:
            continue
        if step.step_purpose != "acquire_information":
            errors.append("prerequisite reference requires acquire_information purpose")
        for gid in step.source_goal_ids:
            outcome = next((item for item in plan.goal_outcomes if item.goal_id == gid), None)
            for assessment in (plan.goal_satisfaction, outcome.satisfaction if outcome else None):
                if (assessment is None or gid not in assessment.unmet_goal_ids
                        or not assessment.unmet_requirements or assessment.score >= 0.95):
                    errors.append("prerequisite reference lost an unmet effect obligation")
    return errors


def waiting_reference_errors(expectation: dict[str, Any], plan: Any) -> list[str]:
    """The waiting reference forbids current Work and effect-completion claims."""
    expected = expectation.get("waiting_time_conditions")
    if not isinstance(expected, dict) or not expected:
        return []
    if plan is None:
        return ["waiting reference has no admitted Plan"]
    errors = []
    actual = sorted((item.goal_id, item.due_at_ms) for item in plan.time_conditions)
    if actual != sorted(expected.items()):
        errors.append("waiting reference requires exact Goal/time conditions")
    if plan.steps or plan.auxiliary_activities or plan.cancel_activity_ids or plan.metadata.get("user_confirmation_required"):
        errors.append("waiting reference forbids current Work or confirmation")
    for gid in expected:
        outcome = next((item for item in plan.goal_outcomes if item.goal_id == gid), None)
        if outcome is None or outcome.disposition != "respond":
            errors.append("waiting reference requires a scoped acknowledgement")
        for assessment in (plan.goal_satisfaction, outcome.satisfaction if outcome else None):
            if (assessment is None or gid not in assessment.unmet_goal_ids
                    or gid in assessment.satisfied_goal_ids or not assessment.unmet_requirements
                    or assessment.score >= 0.95):
                errors.append("waiting reference lost the unmet future obligation")
    return errors


def canonical_primary_result_accepted(
    plan: Any,
    raw_value: Any,
) -> bool:
    """Return whether Host accepted the model's canonical primary result.

    ``authority=advisory`` is true for every Plan, so it is not a fallback
    discriminator. A terminal path is accepted, including a limitation the model
    itself authored. A Host-materialized limitation that replaced a different raw
    decision (for example a Plan below the commitment bar) is not.
    """

    if plan is None or not isinstance(raw_value, dict):
        return False
    path_classification = str(plan.metadata.get("path_classification") or "").strip()
    raw_disposition = str(raw_value.get("disposition") or "").strip()
    host_limitation = plan.metadata.get("status") == "unavailable" and raw_disposition != "unavailable"
    return (
        path_classification == "terminal"
        and not plan.metadata.get("failure_class")
        and not plan.metadata.get("error_type")
        and not host_limitation
    )


async def _adjudicate_one(
    case: dict[str, Any],
    raw_text: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    runtime_variant = case["input"]["runtime_variant"]
    expectation = case["target"]["reference_region"]
    request = CognitiveWorkRequest.model_validate(case["input"]["request"])
    catalog = StaticCatalog(materialize_catalog(case["input"]))
    replay = ReplayModel(raw_text, adapt_fixture=False)
    resolver = PlannerResolver(replay, catalog)
    schema_errors: list[str] = []
    host_accepted = False
    host_error = ""
    disposition = ""
    coverage = ""
    capability_ids: list[str] = []
    reuse_ids: list[str] = []
    scope_ids: list[str] = []
    normalized_fields: list[str] = []
    has_complete_response = False
    plan_relation = ""
    confirmation_required: bool | None = None
    time_condition_count = 0
    raw_value: Any = None
    plan = None
    previous_level = logging.getLogger("chromie.agent.fast_planner").level
    logging.getLogger("chromie.agent.fast_planner").setLevel(logging.CRITICAL)
    try:
        if runtime_variant == "streaming_advance":
            try:
                raw_value = parse_fast_work_document(raw_text)
                schema_errors = [
                    error.message for error in Draft202012Validator(schema).iter_errors(raw_value)
                ][:20]
            except Exception as exc:
                schema_errors = [f"{type(exc).__name__}: {exc}"]
            frames = [frame async for frame in resolver.stream_advance(request)]
            terminal_frame = next(
                (item for item in frames if isinstance(item, FastPlannerStreamTerminal)),
                None,
            )
            failure_frame = next(
                (item for item in frames if isinstance(item, FastPlannerStreamFailure)),
                None,
            )
            if terminal_frame is not None:
                advance = terminal_frame.advance
                host_accepted = failure_frame is None
                disposition = advance.disposition
                coverage = advance.coverage
                plan_relation = advance.plan_relation
                capability_ids = [
                    item.capability_id for item in advance.activities if item.role == "capability"
                ]
                has_complete_response = any(
                    item.role == "complete_response" for item in advance.activities
                )
                scope_ids = list(advance.covered_responsibility_refs)
                if advance.metadata.get("authoritative_arg_repairs"):
                    normalized_fields.append("authoritative_arg_repairs")
            else:
                host_error = (
                    failure_frame.reason if failure_frame is not None else "missing terminal frame"
                )
        else:
            try:
                raw_value = json.loads(raw_text)
                schema_errors = [
                    error.message for error in Draft202012Validator(schema).iter_errors(raw_value)
                ][:20]
            except Exception as exc:
                schema_errors = [f"{type(exc).__name__}: {exc}"]
            plan = await resolver.resolve(request)
            fallback = (
                plan.metadata.get("resolver") == "fast_planner"
                and plan.metadata.get("authority") == "advisory"
            )
            host_accepted = not fallback
            if fallback:
                host_error = str(
                    plan.metadata.get("reason") or plan.metadata.get("error") or "fast planner fallback"
                )
            disposition = plan.disposition
            coverage = plan.coverage
            capability_ids = [item.capability_id for item in plan.steps]
            reuse_ids = [item.reuse_activity_id for item in plan.steps if item.reuse_activity_id]
            scope_ids = list(plan.goal_ids)
            has_complete_response = any(need.kind == "answer" for need in plan.communication_needs)
            plan_relation = str(plan.metadata.get("plan_relation") or "")
            raw_confirmation = plan.metadata.get("user_confirmation_required")
            confirmation_required = raw_confirmation if isinstance(raw_confirmation, bool) else None
            time_condition_count = len(plan.time_conditions)
            for key in (
                "parameter_provenance_normalization",
                "terminal_response_accounting_normalization",
            ):
                if plan.metadata.get(key):
                    normalized_fields.append(key)
    except Exception as exc:
        host_error = f"{type(exc).__name__}: {exc}"
    finally:
        logging.getLogger("chromie.agent.fast_planner").setLevel(previous_level)

    # Every accepted Plan is advisory because Runtime, not Planner, owns
    # commitment, so that label cannot distinguish a valid primary result from a
    # fail-closed fallback; see canonical_primary_result_accepted.
    if runtime_variant != "streaming_advance" and plan is not None:
        host_accepted = canonical_primary_result_accepted(plan, raw_value)
        host_error = (
            ""
            if host_accepted
            else str(
                plan.metadata.get("reason") or plan.metadata.get("error") or "fast planner fallback"
            )
        )
    target_errors = _target_checks(
        expectation,
        disposition=disposition,
        capability_ids=capability_ids,
        reuse_ids=reuse_ids,
        scope_ids=scope_ids,
        coverage=coverage,
        has_complete_response=has_complete_response,
        plan_relation=plan_relation,
        confirmation_required=confirmation_required,
        time_condition_count=time_condition_count,
    )
    target_errors.extend(staged_reference_errors(expectation, plan))
    disallowed_normalizations = [
        item for item in normalized_fields if item != "parameter_provenance_normalization"
    ]
    hard_pass = (
        not schema_errors
        and host_accepted
        and replay.calls == 1
        and not disallowed_normalizations
        and not target_errors
    )
    return {
        "schema_version": 1,
        "scenario_id": case["id"],
        "case_ref": _case_ref(case["id"]),
        "runtime_variant": runtime_variant,
        "language": case["input"]["language"],
        "category": case["category"],
        "split": case["split"],
        "transport": {"complete": bool(raw_text), "candidate_call_count": 1},
        "schema": {"accepted": not schema_errors, "errors": schema_errors},
        "host": {
            "accepted_primary_result": host_accepted,
            "error": host_error,
            "model_call_count": replay.calls,
            "normalization_fields": normalized_fields,
            "disallowed_normalization_fields": disallowed_normalizations,
        },
        "observed": {
            "disposition": disposition,
            "coverage": coverage,
            "capability_ids": capability_ids,
            "reuse_activity_ids": reuse_ids,
            "scope_ids": scope_ids,
            "has_complete_response": has_complete_response,
            "plan_relation": plan_relation,
            "confirmation_required": confirmation_required,
            "time_condition_count": time_condition_count,
        },
        "target_region": {"hard_errors": target_errors},
        "hard_pass": hard_pass,
        "semantic_review": {
            "status": "pending_same_model_posthoc_review",
            "semantic_facts": expectation["semantic_facts"],
            "forbidden_claims": expectation["forbidden_claims"],
        },
    }


async def adjudicate_batch(output_dir: Path) -> dict[str, Any]:
    output_dir = output_dir.resolve()
    identity = json.loads((output_dir / "batch-identity.json").read_text(encoding="utf-8"))
    stability = json.loads((output_dir / "source-stability.json").read_text(encoding="utf-8"))
    if (
        not stability.get("stable")
        or stability.get("completed_calls") != identity["scenario_count"]
        or stability.get("successful_processes") != identity["scenario_count"]
        or stability.get("timeouts")
    ):
        raise ValueError("batch is incomplete or source-unstable")
    if production_source_identity() != identity["source"]:
        raise ValueError("production source changed before adjudication")
    if harness_file_identity() != identity["harness"]["files"]:
        raise ValueError("qualification harness changed before adjudication")
    cases_by_id = {case["id"]: case for case in load_cases()}
    index = json.loads((output_dir / "packet-index.json").read_text(encoding="utf-8"))
    adjudications_dir = output_dir / "adjudication"
    if adjudications_dir.exists():
        raise FileExistsError("adjudication already exists for immutable batch")
    adjudications_dir.mkdir()
    counts: Counter[str] = Counter()
    category_counts: dict[str, Counter[str]] = defaultdict(Counter)
    language_counts: dict[str, Counter[str]] = defaultdict(Counter)
    runtime_counts: dict[str, Counter[str]] = defaultdict(Counter)
    failure_examples: list[dict[str, Any]] = []
    for item in index:
        case = cases_by_id[item["scenario_id"]]
        packet = json.loads((output_dir / item["packet_path"]).read_text(encoding="utf-8"))
        schema = json.loads(
            (output_dir / packet["response_schema_path"]).read_text(encoding="utf-8")
        )
        raw_path = output_dir / "raw-outputs" / f"{item['case_ref']}.txt"
        raw_text = raw_path.read_text(encoding="utf-8") if raw_path.exists() else ""
        result = await _adjudicate_one(case, raw_text, schema)
        (adjudications_dir / f"{item['case_ref']}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        verdict = "pass" if result["hard_pass"] else "fail"
        counts[verdict] += 1
        if result["schema"]["accepted"]:
            counts["schema_accepted"] += 1
        if result["host"]["accepted_primary_result"]:
            counts["host_accepted"] += 1
        if result["host"]["normalization_fields"]:
            counts["host_normalized"] += 1
        category_counts[result["category"]][verdict] += 1
        language_counts[result["language"]][verdict] += 1
        runtime_counts[result["runtime_variant"]][verdict] += 1
        if verdict == "fail" and len(failure_examples) < 100:
            failure_examples.append(
                {
                    "scenario_id": result["scenario_id"],
                    "schema_errors": result["schema"]["errors"],
                    "host_error": result["host"]["error"],
                    "normalization_fields": result["host"]["normalization_fields"],
                    "target_errors": result["target_region"]["hard_errors"],
                }
            )
    summary = {
        "schema_version": 1,
        "batch_label": identity["label"],
        "scenario_count": identity["scenario_count"],
        "source_stable": stability["stable"],
        "hard_verdicts": dict(counts),
        "by_category": {key: dict(value) for key, value in sorted(category_counts.items())},
        "by_language": {key: dict(value) for key, value in sorted(language_counts.items())},
        "by_runtime_variant": {key: dict(value) for key, value in sorted(runtime_counts.items())},
        "failure_examples": failure_examples,
        "semantic_review_status": "pending_same_model_posthoc_review",
        "evidence_ceiling": "Same-model offline Codex surrogate over exact rendered prompts/dynamic Schemas; not deployed Ollama, service, voice, simulator, hardware, independent review, or release evidence.",
    }
    (output_dir / "adjudication-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("validate")
    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("--output-dir", type=Path, required=True)
    prepare.add_argument("--label", required=True)
    prepare.add_argument("--only-case", action="append", default=[])
    run = subparsers.add_parser("run")
    run.add_argument("--output-dir", type=Path, required=True)
    run.add_argument("--concurrency", type=int, default=4)
    run.add_argument("--timeout-s", type=float, default=600.0)
    adjudicate = subparsers.add_parser("adjudicate")
    adjudicate.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "validate":
        result = validate_dataset()
    elif args.command == "prepare":
        result = asyncio.run(
            prepare_batch(
                args.output_dir,
                label=args.label,
                only_cases=args.only_case,
            )
        )
    elif args.command == "run":
        result = asyncio.run(
            run_batch(args.output_dir, concurrency=args.concurrency, timeout_s=args.timeout_s)
        )
    else:
        result = asyncio.run(adjudicate_batch(args.output_dir))
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
