"""Final Planner decoder pass: the native shape a constrained decoder actually follows.

Native decoders ignore ``allOf`` and conditional constraints, so every validation rule
the DTO enforces on dispositions is also exposed here as native ``oneOf`` branches.
"""
from __future__ import annotations

import copy
import json
from itertools import product
from typing import Any, Callable

from .planner_model_contract import NEED_TIMING_WIRE_VALUES


def native_need_timing_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Encode the same two canonical timing choices with explicit Work scope."""
    result = dict(schema, enum=list(NEED_TIMING_WIRE_VALUES))
    if "default" in schema:
        encoded = {value: wire for wire, value in NEED_TIMING_WIRE_VALUES.items()}
        if schema["default"] not in encoded:
            raise ValueError("Need timing schema default must be canonical")
        result["default"] = encoded[schema["default"]]
    return result


def native_goal_outcome_branches(schema: dict[str, Any]) -> dict[str, Any]:
    """Final decoder pass: each Goal outcome becomes per-disposition native branches.

    Applied after every canonical schema refinement, so each branch carries the final
    per-Goal enums and bounds. Validation semantics are unchanged. Every exposed shape
    is covered, however deeply nested: the decoder follows a nested alternative and
    ignores its siblings (live 2026-10-13: the readiness wrapper's inner waiting shapes
    still offered a partial respond, which the outcome DTO rejects).
    """
    result = copy.deepcopy(schema)

    def exposed(node: dict[str, Any]) -> list[dict[str, Any]]:
        return [node, *[shape for key in ("oneOf", "anyOf") for item in node.get(key) or []
                        if isinstance(item, dict) for shape in exposed(item)]]

    for shape in exposed(result):
        outcomes = (shape.get("properties") or {}).get("goal_outcomes")
        goals = outcomes.get("properties") if isinstance(outcomes, dict) else None
        if not isinstance(goals, dict):
            continue
        for goal_id, outcome in list(goals.items()):
            if isinstance(outcome, dict) and isinstance(outcome.get("properties"), dict):
                description = outcome.get("description")
                goals[goal_id] = _goal_outcome_disposition_branches(outcome)
                if description:
                    goals[goal_id]["description"] = description
        _native_disposition_assignment_branches(shape)
    _shared_goal_outcome_definitions(result)
    return result


def _shared_goal_outcome_definitions(schema: dict[str, Any]) -> None:
    """Define each repeated native Goal outcome once; every assignment branch refers to it.

    Inline copies per assignment multiplied the grammar the decoder compiles (2 Goals:
    2.4x the XGrammar rules of the unbranched shape; shared: 1.4x).
    """
    definitions = schema.setdefault("$defs", {})
    names: dict[str, str] = {}
    uses: dict[str, int] = {}

    def count(outcome: Any) -> Any:
        if isinstance(outcome, dict) and isinstance(outcome.get("properties"), dict):
            key = json.dumps(outcome, sort_keys=True)
            uses[key] = uses.get(key, 0) + 1
        return outcome

    def share(outcome: Any) -> Any:
        if not isinstance(outcome, dict) or not isinstance(outcome.get("properties"), dict):
            return outcome
        key = json.dumps(outcome, sort_keys=True)
        if uses.get(key, 0) < 2:
            return outcome
        if key not in names:
            names[key] = f"NativeGoalOutcome{len(names) + 1}"
            definitions[names[key]] = outcome
        return {"$ref": f"#/$defs/{names[key]}"}

    def visit(node: Any, apply: Any) -> None:
        if not isinstance(node, dict):
            return
        goals = ((node.get("properties") or {}).get("goal_outcomes") or {}).get("properties")
        for outcome in (goals or {}).values():
            if isinstance(outcome, dict) and isinstance(outcome.get("oneOf"), list):
                outcome["oneOf"] = [apply(item) for item in outcome["oneOf"]]
        for key in ("oneOf", "anyOf"):
            for item in node.get(key) or []:
                visit(item, apply)

    visit(schema, count)
    visit(schema, share)


# Mixed assignments grow with the product of per-Goal choices; above this count they
# share one branch whose bounds cover them all (the validator still decides the rest).


_NATIVE_MIXED_ASSIGNMENT_MAX = 8


def _native_disposition_assignment_branches(shape: dict[str, Any]) -> None:
    """Expose the aggregate disposition/step assignment natively (``validate_semantic_shape``).

    The assignment lives in ``allOf``, which native decoders ignore, so the visible
    shape offered a clarify, respond or unavailable Plan with steps, and execute without
    one; Host rejected them (open after live run 16, 2026-10-15). Each branch is one
    permitted assignment narrowed into the already-native shape; the model still authors
    every Goal outcome and the aggregate.
    """
    assignments = next((
        item["anyOf"] for item in shape.get("allOf") or []
        if isinstance(item, dict) and isinstance(item.get("anyOf"), list) and item["anyOf"]
        and all(_assignment_disposition(branch) is not None for branch in item["anyOf"])
    ), None)
    if (assignments is None or not isinstance(shape.get("properties"), dict)
            or "oneOf" in shape or "anyOf" in shape):
        return
    mixed = [branch for branch in assignments if _assignment_disposition(branch) == "mixed"]
    constraints = [branch for branch in assignments if _assignment_disposition(branch) != "mixed"]
    constraints += mixed if len(mixed) <= _NATIVE_MIXED_ASSIGNMENT_MAX else [_merged_constraint(mixed)]
    # Cross-field validation stays once on the enclosing shape (it applies to every branch).
    kept = {"title", "$defs", "description", "allOf"}
    base = {key: value for key, value in shape.items() if key not in kept | {"oneOf", "anyOf"}}
    branches = []
    for constraint in constraints:
        branch = copy.deepcopy(base)
        _narrow(branch, constraint)
        branches.append(branch)
    for key in list(shape):
        if key not in kept:
            del shape[key]
    shape["oneOf"] = branches


def _assignment_disposition(branch: Any) -> str | None:
    properties = branch.get("properties") if isinstance(branch, dict) else None
    if not isinstance(properties, dict) or "steps" not in properties:
        return None
    choices = (properties.get("disposition") or {}).get("enum")
    return choices[0] if isinstance(choices, list) and len(choices) == 1 else None


def _merged_constraint(constraints: list[dict[str, Any]]) -> dict[str, Any]:
    """The weakest bounds every constraint satisfies (enum union, widest item counts)."""
    merged: dict[str, Any] = {}
    if all("enum" in item for item in constraints):
        merged["enum"] = list(dict.fromkeys(value for item in constraints for value in item["enum"]))
    if all("minItems" in item for item in constraints):
        merged["minItems"] = min(item["minItems"] for item in constraints)
    if all("maxItems" in item for item in constraints):
        merged["maxItems"] = max(item["maxItems"] for item in constraints)
    constants = {repr(item.get("const")) for item in constraints}
    if all("const" in item for item in constraints) and len(constants) == 1:
        merged["const"] = constraints[0]["const"]
    if all(isinstance(item.get("properties"), dict) for item in constraints):
        names = set.intersection(*(set(item["properties"]) for item in constraints))
        merged["properties"] = {
            name: _merged_constraint([item["properties"][name] for item in constraints])
            for name in constraints[0]["properties"] if name in names
        }
    return merged


def _compatible(branch: dict[str, Any], constraint: dict[str, Any]) -> bool:
    properties = branch.get("properties") or {}
    for name, bound in (constraint.get("properties") or {}).items():
        offered = (properties.get(name) or {}).get("enum") if isinstance(properties.get(name), dict) else None
        if isinstance(bound, dict) and "enum" in bound and isinstance(offered, list):
            if not set(map(repr, offered)) & set(map(repr, bound["enum"])):
                return False
    return True


def _narrow(target: dict[str, Any], constraint: dict[str, Any]) -> None:
    """Intersect a native shape with one assignment constraint (enums, item counts, const)."""
    alternatives = [key for key in ("oneOf", "anyOf") if isinstance(target.get(key), list)]
    if alternatives and not isinstance(target.get("properties"), dict):
        for key in alternatives:
            target[key] = [item for item in target[key] if isinstance(item, dict) and _compatible(item, constraint)]
            for item in target[key]:
                _narrow(item, constraint)
        return
    for name, bound in (constraint.get("properties") or {}).items():
        if isinstance(bound, dict) and isinstance((target.get("properties") or {}).get(name), dict):
            _narrow(target["properties"][name], bound)
    if "enum" in constraint:
        allowed = [value for value in target.get("enum", constraint["enum"]) if value in constraint["enum"]]
        target["enum"] = allowed
    if "const" in constraint:
        target["const"] = constraint["const"]
    if "minItems" in constraint:
        target["minItems"] = max(target.get("minItems", 0), constraint["minItems"])
    if "maxItems" in constraint:
        target["maxItems"] = min(target.get("maxItems", constraint["maxItems"]), constraint["maxItems"])


def _goal_outcome_disposition_branches(outcome: dict[str, Any]) -> dict[str, Any]:
    """Expose one Goal outcome's per-disposition shape natively (``validate_outcome_shape``).

    Native decoders ignore the conditional ``allOf``; live 2026-10-11 an execute outcome
    carried communication ordering and failed the DTO. Each branch fixes the disposition
    and the fields that disposition allows; the model still chooses the disposition.
    """
    properties = outcome.get("properties")
    disposition = properties.get("disposition") if isinstance(properties, dict) else None
    choices = disposition.get("enum") if isinstance(disposition, dict) else None
    if not isinstance(choices, list) or not choices:
        return outcome
    base = {key: value for key, value in outcome.items() if key not in {"allOf", "oneOf", "anyOf"}}
    branches = []
    for choice in choices:
        branch = copy.deepcopy(base)
        fields = branch["properties"]
        fields["disposition"] = {"type": "string", "enum": [choice]}
        terminal = choice in {"execute", "respond"}
        fields["coverage"] = {"type": "string", "enum": ["complete"] if terminal else ["partial", "uncertain"]}
        if isinstance(fields.get("step_ids"), dict):
            if choice == "execute":
                fields["step_ids"]["minItems"] = max(1, int(fields["step_ids"].get("minItems", 0)))
            else:
                fields["step_ids"]["maxItems"] = 0
        if isinstance(fields.get("unresolved"), dict):
            if terminal:
                fields["unresolved"]["maxItems"] = 0
            elif choice == "clarify":
                fields["unresolved"]["minItems"] = 1
        if choice != "respond":
            for name in ("precedes_step_ids", "follows_step_ids"):
                if isinstance(fields.get(name), dict):
                    fields[name]["maxItems"] = 0
        branches.append(branch)
    return {"oneOf": branches} if len(branches) > 1 else branches[0]


REENTRY_DECISION_STATE_MAX_GOALS = 2


def reentry_assignment_states(
    schema: dict[str, Any],
    goals: list[str],
    allowed_actions: list[str],
    held: list[str],
    subset_branches: Callable[..., list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Each Goal's decision fixes whether new Work follows and which Goals own it.

    Host accepts new Work only for Goals decided execute, but native decoders cannot
    relate ``new_work`` to the decisions before it (live 2026-10-21: "帮我拿瓶水，顺便
    告诉我现在几点。" decided both Goals respond with their Evidence, then re-listed the
    executed fetch and clock read as new Work; Host rejected the turn). With up to two
    Goals every decision assignment is its own state, in the Goals' order: an execute
    opens new Work owned only by executing Goals, and no execute closes it.
    """

    definitions = schema["$defs"]
    groups = [[action] for action in ("respond", "execute", "clarify") if action in allowed_actions]
    if rest := [action for action in allowed_actions if action not in {"respond", "execute", "clarify"}]:
        groups.append(rest)

    def decided(goal: str, group: list[str]) -> dict[str, Any] | None:
        key = f"ReentryGoal{goals.index(goal)}{group[0].title()}Decision"
        if key not in definitions:
            branches = subset_branches(group, [goal], holds_effect=goal in held)
            if not branches:
                return None
            for branch in branches:
                branch["properties"]["goal_id"] = {"type": "string", "const": goal}
            definitions[key] = {"anyOf": branches}
        return {"$ref": f"#/$defs/{key}"}

    def owned_step(owners: list[str]) -> dict[str, Any]:
        key = "ReentryStepOwnedBy" + "And".join(str(goals.index(goal)) for goal in owners)
        if key not in definitions:
            step = copy.deepcopy(definitions["PlannerModelStep"])
            step["properties"]["source_goal_ids"] = {
                "type": "array", "uniqueItems": True, "minItems": 1, "maxItems": len(owners),
                "items": {"type": "string", "enum": list(owners)},
            }
            definitions[key] = step
        return {"$ref": f"#/$defs/{key}"}

    states = []
    for assignment in product(groups, repeat=len(goals)):
        prefix = [decided(goal, group) for goal, group in zip(goals, assignment)]
        if any(item is None for item in prefix):
            continue
        executing = [goal for goal, group in zip(goals, assignment) if group == ["execute"]]
        relations = ([(["exact"], [False, True]), (["safe_adjustment", "alternative"], [True])]
                     if executing else [(["exact"], [False])])
        for relation, confirmation in relations:
            state = {key: copy.deepcopy(value) for key, value in schema.items()
                     if key in {"type", "properties", "required", "additionalProperties"}}
            fields = state["properties"]
            fields["goal_decisions"] = {"type": "array", "prefixItems": prefix,
                                        "minItems": len(goals), "maxItems": len(goals)}
            fields["plan_relation"] = {"type": "string", "enum": relation}
            fields["user_confirmation_required"] = {"type": "boolean", "enum": confirmation}
            if executing:
                fields["new_work"] = {**fields["new_work"], "minItems": 1, "items": owned_step(executing)}
            else:
                fields["new_work"] = {**fields["new_work"], "maxItems": 0}
            states.append(state)
    return states


def _responsibility_refs_first(node: Any, *, _seen: set[int] | None = None) -> None:
    """Bind Activity ownership and sequence before choosing how to realize it.

    The model then writes a shared read for every Responsibility it serves instead of
    binding it to the one whose words it was writing (live 2026-10-15: one weather read
    for "will it rain" and "should I take an umbrella" was bound to the first only, and
    Host rejected the turn). Project observation-backed answers after state expansion.
    Native alternatives reuse subtree objects; order each once per pass.
    """
    seen = set() if _seen is None else _seen
    if isinstance(node, (dict, list)):
        if id(node) in seen:
            return
        seen.add(id(node))
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict) and "role" in properties and "source_responsibility_refs" in properties:
            first = tuple(name for name in (
                "role", "source_responsibility_refs", "activity_id", "timing", "depends_on",
            ) if name in properties)
            node["properties"] = {**{name: properties[name] for name in first},
                                  **{name: value for name, value in properties.items() if name not in first}}
        if isinstance(properties, dict) and "supporting_facts" in properties:
            # State expansion uses the canonical decision to require the right Activities.
            # On the wire, the selected observation already distinguishes a perceived answer.
            decision = properties["decision"]
            if decision.get("enum") == ["answer_from_perception"]:
                properties["decision"] = {**decision, "enum": ["answer"]}
        for value in node.values():
            _responsibility_refs_first(value, _seen=seen)
    elif isinstance(node, list):
        for value in node:
            _responsibility_refs_first(value, _seen=seen)


def native_communication_parallel_contract(schema: dict[str, Any], capabilities: list[dict[str, Any]]) -> None:
    """Expose provider eligibility for a Need concurrent with Work in native array shapes.

    Serial Needs preserve every capability choice. Parallel alternatives are disjoint
    by the first parallel Need, so array order and compound cardinality stay free.
    Shared definitions avoid copying provider argument grammars for every position.
    """
    safe = {item["capability_id"] for item in capabilities
            if item.get("can_run_parallel") is True and item.get("parallel_metadata_declared") is True}
    definitions = schema.setdefault("$defs", {})
    shared: dict[str, str] = {}
    # Each position refers to a slot retained by this request's activities
    # schema. Many positions offer exactly the same Work and timing choices.
    selected_slots: dict[tuple[int, bool, str | None, str | None, bool, bool, bool], dict | None] = {}

    def share(value: dict[str, Any]) -> dict[str, Any]:
        identity = json.dumps(value, sort_keys=True, separators=(",", ":"))
        if identity not in shared:
            name = f"NativeCommunicationTiming{len(shared)}"
            definitions[name] = value
            shared[identity] = name
        return {"$ref": f"#/$defs/{shared[identity]}"}

    first_work_slots: dict[tuple[str, ...], tuple[Any, Any, bool]] = {}

    def split_first_work(slot: dict[str, Any]) -> tuple[Any, Any, bool]:
        choices = slot.get("oneOf", [slot])
        refs = tuple(choice["$ref"] for choice in choices)
        if refs not in first_work_slots:
            nonwork, first_work = [], []
            changed = False
            for ref, choice in zip(refs, choices):
                activity = definitions[ref.rsplit("/", 1)[-1]]
                props = activity["properties"]
                if props["role"]["enum"] != ["capability"]:
                    nonwork.append(choice)
                    continue
                deps = props["depends_on"]
                if deps.get("maxItems") == 0:
                    first_work.append(choice)
                    continue
                changed = True
                if not deps.get("minItems", 0):
                    first_work.append(share({**activity, "properties": {
                        **props, "depends_on": {**deps, "maxItems": 0},
                    }}))

            def alternatives(members: list[dict[str, Any]]) -> dict[str, Any] | None:
                if len(members) > 1:
                    return share({"oneOf": members})
                return members[0] if members else None

            first_work_slots[refs] = alternatives(nonwork), alternatives(first_work), changed
        return first_work_slots[refs]

    def select(slot: dict[str, Any], *, parallel: bool, need_timing: str | None,
               stage: str | None, can_wait: bool, need_only: bool = False,
               work_only: bool = False) -> dict[str, Any] | None:
        key = (id(slot), parallel, need_timing, stage, can_wait, need_only, work_only)
        if key in selected_slots:
            # Later decoder passes may narrow an individual position.
            return copy.deepcopy(selected_slots[key])
        choices = []
        for branch in slot.get("oneOf", [slot]):
            props = branch.get("properties", {})
            roles = props.get("role", {}).get("enum", [])
            if roles == ["capability"]:
                if need_only:
                    continue
                ids = props.get("capability_id", {}).get("enum", [])
                variant = branch
                if parallel or stage or "deferred" in props:
                    dependencies = props["depends_on"]
                    if ("deferred" in props and stage != "achieve_effect" and can_wait
                            and dependencies.get("maxItems") != 0):
                        held = {**props, "deferred": {"type": "boolean", "enum": [True]},
                                "depends_on": {**dependencies, "minItems": 1}}
                        required = list(dict.fromkeys([*branch.get("required", []), "deferred", "depends_on"]))
                        choices.append(share({**branch, "properties": held, "required": required}))
                    if stage and props["step_purpose"]["enum"] != [stage]:
                        continue
                    if parallel and (not ids or not set(ids) <= safe):
                        continue
                    ready = dict(props)
                    if "deferred" in ready:
                        ready["deferred"] = {"type": "boolean", "enum": [False]}
                    if parallel:
                        ready["depends_on"] = {**dependencies, "maxItems": 0}
                    variant = {**branch, "properties": ready}
            elif roles and roles[0] in {"complete_response", "clarification"}:
                if work_only:
                    continue
                variant = copy.deepcopy(branch)
                if need_timing is not None:
                    offered = props.get("timing", {}).get("enum", list(NEED_TIMING_WIRE_VALUES))
                    if need_timing not in offered:
                        continue
                    variant["properties"]["timing"] = {"type": "string", "enum": [need_timing]}
                    variant["required"] = list(dict.fromkeys([*variant.get("required", []), "timing"]))
            else:
                if need_only:
                    continue
                variant = branch
            choices.append(share(variant))
        result = ({"oneOf": choices} if len(choices) > 1 else choices[0]) if choices else None
        selected_slots[key] = result
        return result

    for state in schema.get("oneOf", []):
        activities = state.get("properties", {}).get("activities", {})
        count = activities.get("maxItems", 0)
        if not count:
            continue
        prefix = activities.get("prefixItems", [])
        items = activities.get("items", {})
        slots = [prefix[i] if i < len(prefix) else items for i in range(count)]
        branches = [branch for slot in slots for branch in slot.get("oneOf", [slot])]
        roles = {role for branch in branches for role in branch.get("properties", {}).get("role", {}).get("enum", [])}
        work = [branch["properties"] for branch in branches
                if branch.get("properties", {}).get("role", {}).get("enum") == ["capability"]]
        owners = {ref for props in work for ref in props["source_responsibility_refs"].get("items", {}).get("enum", [])}
        purposes = {tuple(props.get("step_purpose", {}).get("enum", [])) for props in work}
        # With one possible Work owner, all ready steps share one stage.
        # Separate owners may legitimately acquire and act in the same Plan.
        split_stage = count > 1 and len(owners) == 1 and purposes == {("acquire_information",), ("achieve_effect",)}
        has_need = bool(roles.intersection({"complete_response", "clarification"}))
        can_hold = any("deferred" in props for props in work) and count > 1
        if not work or not (has_need or split_stage or can_hold):
            continue
        variants = []
        stages: tuple[str | None, ...] = ("acquire_information", "achieve_effect") if split_stage else (None,)
        def add_variant(selected: list[dict[str, Any] | None]) -> None:
            if any(slot is None for slot in selected):
                return
            array = {"type": "array", "minItems": count, "maxItems": count, "items": False}
            # Only earlier executable Work can be a predecessor. Partition by
            # the first Capability, so a leading speech Need cannot supply one.
            prefix: list[Any] = []
            first_options = []
            changed = False
            for index, slot in enumerate(selected):
                nonwork, first_work, narrowed = split_first_work(slot)
                changed |= narrowed
                if first_work:
                    first_options.append([*prefix, first_work, *selected[index + 1:]])
                if not nonwork:
                    break
                prefix.append(nonwork)
            else:
                first_options.append(prefix)
            for slots in first_options if changed else [selected]:
                variants.append({**array, "prefixItems": slots})

        for stage in stages:
            add_variant([select(slot, parallel=False, need_timing="ordered_with_work",
                                stage=stage, can_wait=False) for slot in slots])
            for first in range(count) if has_need else ():
                add_variant([select(slot, parallel=True,
                                    need_timing="ordered_with_work" if i < first else "concurrent_with_work" if i == first else None,
                                    stage=stage, can_wait=False, need_only=i == first) for i, slot in enumerate(slots)])
            if can_hold and stage != "achieve_effect":
                # An ordered Need binds to the surrounding executable step IDs.
                # Held effects belong to evidence re-entry, outside that ordering.
                add_variant([select(slot, parallel=False, need_timing=None, work_only=True,
                                    stage=stage, can_wait=i > 0) for i, slot in enumerate(slots)])
                if has_need:
                    add_variant([select(slot, parallel=True, need_timing="concurrent_with_work",
                                        stage=stage, can_wait=i > 0) for i, slot in enumerate(slots)])
        if variants:
            # A read without a held effect can belong to either array alternative.
            state["properties"]["activities"] = {**activities, "anyOf" if can_hold or split_stage else "oneOf": variants}


def share_planner_source_contracts(schema: dict[str, Any]) -> None:
    """Keep identical provenance grammars shared across Capability/state branches."""
    definitions = schema.setdefault("$defs", {})
    known: dict[str, str] = {}

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            sources = node.get("properties", {}).get("argument_sources", {})
            for name, contract in list(sources.get("properties", {}).items()):
                if not isinstance(contract, dict) or "$ref" in contract:
                    continue
                encoded = json.dumps(contract, ensure_ascii=False, separators=(",", ":"))
                if encoded not in known:
                    key = f"FastArgumentSourceSpan{len(known)}"
                    while key in definitions:
                        key += "_"
                    definitions[key] = contract
                    known[encoded] = key
                sources["properties"][name] = {"$ref": f"#/$defs/{known[encoded]}"}
            for key, value in node.items():
                if key not in {"$defs", "const", "enum", "default", "examples"}:
                    visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    # Planner's native parallel pass already places Capability branches in
    # $defs. They contain the same provenance grammars as inline branches.
    # Snapshot before adding shared spans so the new definitions cannot visit
    # themselves or create recursive references.
    for definition in tuple(definitions.values()):
        visit(definition)
    visit(schema)
