from __future__ import annotations

import copy
import hashlib
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from shared.chromie_contracts.interaction import CapabilityIdentityModel
from shared.chromie_contracts.text import normalize_whitespace
from shared.chromie_contracts.plan import (
    GoalOutcomeDisposition,
    GoalSatisfactionAssessment,
    GoalSatisfactionStatus,
    PlanCoverage,
    PlanDisposition,
    PlanParameterResolution,
    PlannedGoalTimeCondition,
    SocialCommunicationNeed,
    communication_need_id,
    reject_planner_refusal,
    PlanStepPurpose,
    PlanTiming,
    validate_acquisition_stage_isolation,
    validate_goal_satisfaction_conservation,
)

PlannerTier = Literal["fast"]
# Refusing is Value Judgment's decision; the Planner never refuses on any pass, and
# its model DTOs reject a refused disposition (live 2026-10-15: a provider timeout
# re-entered as `refused` and the whole re-entry was discarded). A Planner that
# cannot fulfil a Goal reports `unavailable` (a limitation) or `clarify`.
PlannerReentryAction = Literal["respond", "execute", "clarify", "unavailable"]
PlannerPlanRelation = Literal["exact", "safe_adjustment", "alternative"]

# Need-first Planner contract (owner amendment 2026-10-10). Before Work, the Planner
# states each needed ability once, its single closest loaded Capability, what that
# Capability actually does (restated from its own contract) and whether that effect
# is the need's own effect. The restatement precedes the judgment: without it the
# model matched needs to loaded IDs by surface association.
ABILITY_NEED_NONE = "none"
ABILITY_NEEDS_MAX = 4


class PlannerAbilityNeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    need: str = Field(min_length=3, max_length=100)
    closest_loaded: str = Field(min_length=1, max_length=160)
    closest_loaded_does: str = Field(min_length=3, max_length=80)
    fits: bool

    @field_validator("need", "closest_loaded", "closest_loaded_does", mode="before")
    @classmethod
    def normalize_need_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @property
    def unmet(self) -> bool:
        return self.closest_loaded == ABILITY_NEED_NONE or not self.fits


def parse_ability_needs(items: Any, *, loaded_capability_ids: list[str]) -> list[PlannerAbilityNeed]:
    if not isinstance(items, list) or len(items) > ABILITY_NEEDS_MAX:
        raise ValueError("ability_needs must be a list of at most four abilities")
    needs = [PlannerAbilityNeed.model_validate(item) for item in items]
    allowed = set(loaded_capability_ids) | {ABILITY_NEED_NONE}
    unloaded = sorted({item.closest_loaded for item in needs} - allowed)
    if unloaded:
        raise ValueError(f"ability_needs cites Capabilities that are not loaded: {unloaded}")
    return needs


def take_ability_needs(
    raw: dict[str, Any], *, loaded_capability_ids: list[str],
    retained_need_texts: list[str] | None = None,
) -> list[PlannerAbilityNeed]:
    """Remove and validate the need-first prefix of one Work object."""
    if "ability_needs" not in raw:
        raise ValueError("Planner Work must begin with ability_needs")
    needs = parse_ability_needs(raw.pop("ability_needs"), loaded_capability_ids=loaded_capability_ids)
    if retained_need_texts is not None and [item.need for item in needs] != retained_need_texts:
        raise PlannerDTOContractError("Capability contract loading cannot change accepted ability needs")
    return needs

def validate_ability_need_realization(
    needs: list[PlannerAbilityNeed], capability_ids: list[str], *,
    completes_without_work: bool = False, require_all_fitting: bool = False,
) -> None:
    """Check capability identity, not multiplicity. Repeated effects can be intentional."""
    if completes_without_work and needs:
        raise PlannerDTOContractError("A response cannot fulfill declared Work abilities")
    fitting = {need.closest_loaded for need in needs if not need.unmet}
    realized = set(capability_ids)
    undeclared = sorted(realized - fitting)
    if undeclared:
        raise PlannerDTOContractError(
            "Capability Work lacks an accepted fitting ability need: " + ", ".join(undeclared)
        )
    if require_all_fitting and fitting - realized:
        raise PlannerDTOContractError(
            "Exact execution omits fitting capabilities: " + ", ".join(sorted(fitting - realized))
        )


def _work_disposition_needs(
    definitions: dict[str, Any], needs: dict[str, Any], capability_ids: list[str], *,
    execute: bool, variant: str = "", require_fit: bool = False,
) -> dict[str, Any]:
    """A declared ability must witness execution or a claim that abilities are missing."""
    fixed = needs.get("prefixItems")
    # Structural decoders can consume a closed tuple directly. Fixed Needs
    # keep their accepted text and position across a contract lookup.
    slots = fixed if fixed is not None else [needs["items"]]
    choices = []
    for index, item in enumerate(slots):
        label = f"PlannerAbility{index}"
        properties = item["properties"]
        definitions[label] = item
        witness = label + ("Fit" + variant if execute else "Unmet")
        if execute:
            definitions[witness] = {**item, "properties": {
                **properties, "closest_loaded": {"type": "string", "enum": capability_ids},
                "fits": {"type": "boolean", "const": True},
            }}
        else:
            # The same two ways PlannerAbilityNeed.unmet can hold.
            definitions[witness] = {"anyOf": [
                {**item, "properties": {**properties, "fits": {"type": "boolean", "const": False}}},
                {**item, "properties": {**properties, "closest_loaded": {"type": "string", "const": ABILITY_NEED_NONE}}},
            ]}
        ordinary = label
        if require_fit:
            # Deferred effects can use a different loaded provider from the
            # ready Activity that witnesses this execution branch.
            ordinary += "Loaded"
            definitions[ordinary] = {**item, "properties": {
                **properties, "fits": {"type": "boolean", "const": True},
                "closest_loaded": {"type": "string", "enum": [
                    key for key in properties["closest_loaded"]["enum"] if key != ABILITY_NEED_NONE
                ]},
            }}
        choices.append(({"$ref": "#/$defs/" + ordinary}, {"$ref": "#/$defs/" + witness}))
    lengths = [len(slots)] if fixed is not None else range(1, needs["maxItems"] + 1)
    variants = [] if execute or fixed else [{"type": "array", "maxItems": 0, "items": False}]
    for length in lengths:
        positions = choices if fixed is not None else choices * length
        for witness_at in range(length):
            variants.append({"type": "array", "minItems": length, "maxItems": length,
                             "prefixItems": [witness if i == witness_at else ordinary
                                             for i, (ordinary, witness) in enumerate(positions)],
                             "items": False})
    # Multiple positions may fit. The Host checks every actual Work capability
    # against the model's accepted IDs before allowing execution.
    return {"anyOf": variants}


def _ready_capabilities(
    slot: dict[str, Any], definitions: dict[str, Any], cache: dict[str, frozenset[str]],
) -> frozenset[str]:
    """Read the provider IDs already admitted by a native Activity slot."""
    if "$ref" in slot:
        name = slot["$ref"].rsplit("/", 1)[-1]
        if name not in cache:
            cache[name] = _ready_capabilities(definitions[name], definitions, cache)
        return cache[name]
    choices = slot.get("oneOf") or slot.get("anyOf")
    if choices:
        return frozenset().union(*(
            _ready_capabilities(choice, definitions, cache) for choice in choices
        ))
    fields = slot.get("properties", {})
    if fields.get("deferred", {}).get("enum") == [True]:
        return frozenset()
    return frozenset(fields.get("capability_id", {}).get("enum", ()))


def need_first_response_schema(
    schema: dict[str, Any], loaded_capability_ids: list[str], *,
    retained_need_texts: list[str] | None = None,
) -> dict[str, Any]:
    """Require ability_needs before Work in the object and in every exposed shape.

    Native decoders follow the exposed oneOf/anyOf shapes, so each shape carries the
    field first. closest_loaded names only Capabilities loaded for this decision.
    Share its contract: copying it into every Work alternative multiplies the
    decoder grammar without adding a decision or a constraint.
    """
    needs = {
        "type": "array", "maxItems": ABILITY_NEEDS_MAX,
        "items": {
            "type": "object", "additionalProperties": False,
            "required": ["need", "closest_loaded", "closest_loaded_does", "fits"],
            "properties": {
                "need": {"type": "string", "minLength": 3, "maxLength": 100},
                "closest_loaded": {"type": "string", "enum": [*dict.fromkeys(loaded_capability_ids), ABILITY_NEED_NONE]},
                "closest_loaded_does": {"type": "string", "minLength": 3, "maxLength": 80},
                "fits": {"type": "boolean"},
            },
        },
    }
    if retained_need_texts is not None:
        # Loading contracts does not reopen the already accepted semantic need.
        # Only matching and fit are new decisions; native decoding and Host agree.
        item = needs["items"]
        needs["prefixItems"] = []
        for text in retained_need_texts:
            fixed = copy.deepcopy(item)
            fixed["properties"]["need"] = {"type": "string", "const": text}
            needs["prefixItems"].append(fixed)
        needs["items"] = False
        needs["minItems"] = needs["maxItems"] = len(retained_need_texts)
    result = copy.deepcopy(schema)
    result.setdefault("$defs", {})["PlannerAbilityNeeds"] = needs
    ready_by_ref: dict[str, frozenset[str]] = {}
    witnesses: dict[tuple[tuple[str, ...], bool], str] = {}

    def bind_work(node: dict[str, Any], ids: list[str]) -> bool:
        """Keep a fitting Need and its possible Work in the same decoder branch.

        Native timing alternatives already encode provider eligibility. A
        witness drawn from the entire catalog can otherwise survive a timing
        choice that excludes its provider. The Host still checks every ID.
        """
        definitions = result["$defs"]
        properties = node["properties"]
        activities = properties.get("activities", {})
        union = "anyOf" if "anyOf" in activities else "oneOf"
        groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        variants = activities.get(union)
        if variants and all(isinstance(shape, dict) and "prefixItems" in shape for shape in variants):
            for shape in variants:
                available = frozenset().union(*(
                    _ready_capabilities(slot, definitions, ready_by_ref) for slot in shape["prefixItems"]
                ))
                eligible = tuple(key for key in ids if key in available)
                if eligible:
                    groups.setdefault(eligible, []).append(shape)
        else:
            # A plain Work contract has no native timing partition.
            groups[tuple(ids)] = []
        base = {key: value for key, value in node.items() if key != "$defs"}
        alternatives = []
        # Mirror the streaming validator. An exact proposal cannot discard
        # an unmet ability unless another decision explicitly owns the limitation.
        decisions = properties.get("responsibility_decisions", {}).get("properties", {})
        permits_limitation = any(
            "unavailable" in branch.get("properties", {}).get("decision", {}).get("enum", [])
            for choice in decisions.values() for branch in choice.get("oneOf", [choice])
        )
        relation = properties.get("plan_relation", {})
        values = relation.get("enum", [relation.get("const")])
        split = "exact" in values and not permits_limitation
        for eligible, shapes in groups.items():
            for exact in ([True, False] if split and len(values) > 1 else [split]):
                key = (eligible, exact)
                if key not in witnesses:
                    suffix = str(len(witnesses)) if eligible != tuple(ids) else ""
                    name = "PlannerExecutableAbilityNeeds" + suffix + ("Exact" if exact else "")
                    definitions[name] = _work_disposition_needs(
                        definitions, needs, list(eligible), execute=True, variant=suffix, require_fit=exact,
                    )
                    witnesses[key] = name
                fields = {**properties, "ability_needs": {"$ref": "#/$defs/" + witnesses[key]}}
                if shapes:
                    fields["activities"] = {**activities, union: shapes}
                if split:
                    fields["plan_relation"] = {**relation, "enum": [v for v in values if (v == "exact") == exact]}
                alternatives.append({**base, "properties": fields})
        if not alternatives:
            return False
        node.clear()
        node.update(alternatives[0] if len(alternatives) == 1 else {union: alternatives})
        if node is result:
            node["$defs"] = definitions
        return True

    def attach(node: Any, *, root: bool = False) -> bool:
        if not isinstance(node, dict):
            return node is not False
        closed = isinstance(node.get("properties"), dict) and node.get("additionalProperties") is False
        if root or closed:
            node["properties"] = {"ability_needs": {"$ref": "#/$defs/PlannerAbilityNeeds"}, **node.get("properties", {})}
            node["required"] = ["ability_needs", *[name for name in node.get("required", []) if name != "ability_needs"]]
        # Exposed Work shapes live only under combinators, never inside property schemas.
        for key in ("oneOf", "anyOf", "allOf"):
            if isinstance(node.get(key), list):
                children = [(item, attach(item)) for item in node[key]]
                if key == "allOf" and not all(valid for _, valid in children):
                    return False
                node[key] = [item for item, valid in children if valid]
                # Flatten only the new relation split on streaming Activity
                # states. Other Planner transactions retain their exact grammar.
                if root and key == "oneOf" and "activity_count" in node.get("properties", {}):
                    node[key] = [
                        branch for item in node[key]
                        for branch in (item[key] if isinstance(item, dict) and set(item) == {key} else [item])
                    ]
                if not node[key]:
                    return False
        for key in ("then", "else"):
            if isinstance(node.get(key), dict) and not attach(node[key]):
                node[key] = False
        properties = node.get("properties") or {}
        disposition = properties.get("disposition") or {}
        dispositions = disposition.get("enum", [disposition.get("const")])
        # Once a mixed state requires Work it needs the same ability
        # witness as execution. Other mixed states can be speech alone.
        assignments = (properties.get("responsibility_decisions") or {}).get("properties", {})
        requires_work = dispositions == ["mixed"] and any(
            choice.get("properties", {}).get("decision", {}).get("enum") == ["work"]
            for choice in assignments.values()
        )
        execute = dispositions == ["execute"] or requires_work
        if closed and "activity_count" in properties and (execute or dispositions == ["unavailable"]):
            fitting_ids = [cap for cap in dict.fromkeys(loaded_capability_ids) if cap != ABILITY_NEED_NONE]
            if execute:
                return bool(fitting_ids) and retained_need_texts != [] and bind_work(node, fitting_ids)
            if fitting_ids:
                # With an empty catalog the only possible closest_loaded is
                # "none". The ordinary contract already guarantees an unmet Need.
                definitions = result["$defs"]
                name = "PlannerUnavailableAbilityNeeds"
                if name not in definitions:
                    definitions[name] = _work_disposition_needs(definitions, needs, fitting_ids, execute=False)
                properties["ability_needs"] = {"$ref": "#/$defs/" + name}
        if not closed or not (disposition.get("enum") == ["respond"] or disposition.get("const") == "respond"):
            return True
        condition = properties.get("time_conditions")
        if isinstance(condition, dict) and condition.get("minItems", 0) >= 1:
            return True
        # Mirror validate_ability_need_realization, including its canonical future
        # exception. A no-Work response cannot discharge a declared Work ability.
        # Native decoding ignores conditionals, so expose disjoint complete shapes.
        definitions = node.get("$defs")
        base = {key: value for key, value in node.items() if key != "$defs"}
        alternatives = []
        if not retained_need_texts:
            present = copy.deepcopy(base)
            present["properties"]["ability_needs"] = {"type": "array", "maxItems": 0}
            if isinstance(condition, dict):
                present["properties"]["time_conditions"]["maxItems"] = 0
            alternatives.append(present)
        if isinstance(condition, dict) and condition.get("maxItems", 1) > 0:
            future = copy.deepcopy(base)
            future["properties"]["time_conditions"]["minItems"] = 1
            future["required"] = list(dict.fromkeys([*future.get("required", []), "time_conditions"]))
            alternatives.append(future)
        if not alternatives:
            return False
        node.clear()
        node.update(alternatives[0] if len(alternatives) == 1 else {"oneOf": alternatives})
        if definitions is not None:
            node["$defs"] = definitions
        return True

    if not attach(result, root=True):
        raise PlannerDTOContractError("No response state can realize the accepted Work ability needs")
    return result


NEED_TIMING_WIRE_VALUES = {"ordered_with_work": "sequential", "concurrent_with_work": "parallel"}


def decode_need_timings(raw: dict[str, Any]) -> None:
    """Translate the primary model's Work-relative labels without choosing timing."""
    for activity in raw.get("activities") or []:
        if not isinstance(activity, dict) or activity.get("role") not in {"complete_response", "clarification"}:
            continue
        if "timing" in activity:
            value = activity["timing"]
            if not isinstance(value, str) or value not in NEED_TIMING_WIRE_VALUES:
                raise PlannerDTOContractError("Need timing must use an explicit Work-relative wire value")
            activity["timing"] = NEED_TIMING_WIRE_VALUES[value]


def take_activity_count(raw: dict[str, Any]) -> int | None:
    """Remove the declared Activity count; it must equal the Activities written."""
    if "activity_count" not in raw:
        return None
    count = raw.pop("activity_count")
    activities = raw.get("activities")
    if (isinstance(count, bool) or not isinstance(count, int) or not isinstance(activities, list)
            or count != len(activities)):
        raise PlannerDTOContractError("activity_count must equal the Activities written")
    return count

NON_PLANNER_TRANSPORT_CAPABILITY_IDS = frozenset({"chromie.speak"})
DETERMINISTIC_CONTROL_CAPABILITY_IDS = frozenset({"soridormi.stop"})
PLANNER_LIBRARY_INTROSPECTION_SUFFIXES = (".get_capabilities", ".skill.list")
# The long-running social skill's lifecycle tools: Social Cognition alone starts and stops it and
# the Host runs it (owner decisions 2026-10-25/28); a requested "look at me" stays look_at_person.
SOCIAL_COGNITION_SKILL_LIFECYCLE_SUFFIXES = (".attention.start", ".attention.status", ".attention.stop")
# Provider-native plan compilation/execution is a realization detail beneath an
# already selected semantic Capability. The trusted adapter may call these tools;
# Planner must not choose or detail-lookup them as user Work.
PLANNER_PROVIDER_REALIZATION_SUFFIXES = (
    ".skill.create_plan",
    ".skill.execute_plan",
    ".activity.compile",
    ".activity.execute",
    ".activity.status",
    ".motion.create_plan",
    ".motion.execute_plan",
)

def is_planner_step_capability(capability_id: str) -> bool:
    normalized = str(capability_id or "").strip()
    if normalized in (
        NON_PLANNER_TRANSPORT_CAPABILITY_IDS
        | DETERMINISTIC_CONTROL_CAPABILITY_IDS
    ):
        return False
    # The Planner already receives a current provider-neutral Capability index
    # and has one bounded exact-detail lookup. Executing a provider's own catalog
    # introspection or realization pipeline adds a redundant model round trip and
    # creates no user Work.
    return not normalized.endswith(
        PLANNER_LIBRARY_INTROSPECTION_SUFFIXES
        + PLANNER_PROVIDER_REALIZATION_SUFFIXES
        + SOCIAL_COGNITION_SKILL_LIFECYCLE_SUFFIXES
    )

class PlannerModelStep(CapabilityIdentityModel):
    """Semantic plan leaf returned by a planner model.

    Step ownership and arguments are model judgments.  They intentionally have
    no host default at this boundary; otherwise a missing multi-goal ownership
    decision can silently authorize one step for every active goal.
    """

    step_id: str = Field(min_length=1, max_length=160)
    args: dict[str, Any]
    # WorkDAG topology: earlier step_ids (or completed retained steps) that must finish
    # first. Concurrency is the absence of a dependency; Host derives execution groups.
    depends_on: list[str] = Field(max_length=8)
    source_goal_ids: list[str] = Field(min_length=1)
    reuse_activity_id: str = ""
    step_purpose: PlanStepPurpose = "achieve_effect"
    expected_outcome: str = Field(default="", max_length=600)
    reason_summary: str = ""

    @field_validator("step_id", "reuse_activity_id", "expected_outcome", "reason_summary", mode="before")
    @classmethod
    def normalize_step_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("depends_on", mode="before")
    @classmethod
    def normalize_dependencies(cls, value: Any) -> list[str]:
        values = value if isinstance(value, list) else [] if value is None else [value]
        return list(dict.fromkeys(normalize_whitespace(item) for item in values if normalize_whitespace(item)))

    @model_validator(mode="after")
    def validate_information_acquisition_expectation(self) -> "PlannerModelStep":
        if self.step_purpose == "acquire_information" and not self.expected_outcome:
            raise ValueError(
                "information-acquisition steps require expected_outcome"
            )
        return self

class PlannerGoalSatisfaction(GoalSatisfactionAssessment):
    """Prospective adequacy of the proposed plan, not execution progress."""

    score: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "How fully the proposed plan would satisfy the canonical goals if "
            "its steps and responses complete successfully. This is not a "
            "measurement of whether execution has already happened. A complete current "
            "acquisition stage may have partial whole-Goal adequacy; retain deferred "
            "requirements in that Goal's satisfaction (Host folds the Plan-level aggregate)."
        ),
    )
    status: GoalSatisfactionStatus = Field(
        description=(
            "Prospective Goal-fulfillment band, not confidence or refusal quality. "
            "Inclusive score ranges: unsatisfied=0; partial=0.01-0.749999; "
            "substantial=0.75-0.949999; exact=0.95-1.0. Pending execution "
            "alone does not reduce adequacy; unresolved Goals remain unmet."
        )
    )
    satisfied_goal_ids: list[str] = Field(
        default_factory=list,
        description=(
            "Canonical goals the proposed plan is designed to satisfy after "
            "successful execution or response."
        ),
    )
    unmet_goal_ids: list[str] = Field(
        default_factory=list,
        description="Canonical goals for which the proposed plan still has a planning gap.",
    )
    unmet_requirements: list[str] = Field(
        default_factory=list,
        description=(
            "Requirements not covered by the proposed plan; pending execution "
            "alone is not an unmet planning requirement."
        ),
    )

class PlannerModelGoalOutcome(BaseModel):
    """One goal-specific model judgment keyed by its host-authoritative ID.

    The enclosing JSON object supplies the goal ID as a unique key.  Keeping
    that ID out of the value prevents a decoder from emitting duplicate or
    conflicting per-goal identifiers while preserving the model's semantic
    responsibility for Work disposition, coverage, input needs, and step links.
    """

    model_config = ConfigDict(extra="forbid")

    disposition: GoalOutcomeDisposition
    coverage: PlanCoverage
    unresolved: list[str] = Field(default_factory=list)
    step_ids: list[str] = Field(default_factory=list)
    satisfaction: PlannerGoalSatisfaction | None = None
    rationale: str = ""
    precedes_step_ids: list[str] = Field(default_factory=list, max_length=64, description="This communication must finish BEFORE each listed Work step starts.")
    follows_step_ids: list[str] = Field(default_factory=list, max_length=64, description="This communication waits until AFTER each listed Work step finishes.")

    @field_validator("disposition")
    @classmethod
    def reject_goal_refusal(cls, value: Any) -> Any:
        return reject_planner_refusal(value)

    @model_validator(mode="after")
    def validate_outcome_shape(self) -> "PlannerModelGoalOutcome":
        if self.disposition == "execute" and (self.precedes_step_ids or self.follows_step_ids):
            raise ValueError("only communication outcomes may order a communication need")
        if self.disposition == "execute":
            if self.coverage != "complete" or not self.step_ids:
                raise ValueError("execute goal outcome requires complete coverage and step_ids")
            if self.unresolved:
                raise ValueError("execute goal outcome must not retain unresolved work")
        elif self.disposition == "respond":
            if self.coverage != "complete":
                raise ValueError("respond goal outcome requires complete coverage")
            if self.step_ids:
                raise ValueError("respond goal outcome must not reference steps")
            if self.unresolved:
                raise ValueError("respond goal outcome must not retain unresolved work")
        elif self.disposition == "clarify":
            if self.coverage not in {"partial", "uncertain"}:
                raise ValueError("clarify goal outcome requires partial or uncertain coverage")
            if self.step_ids:
                raise ValueError("clarify goal outcome must not reference steps")
            if not self.unresolved:
                raise ValueError("clarify goal outcome requires an unresolved input need")
        elif self.step_ids:
            raise ValueError(
                "unavailable goal outcomes must not reference steps"
            )
        return self

class PlannerModelTimeCondition(BaseModel):
    """Model-facing time readiness authored by the same Planner that owns HOW."""

    model_config = ConfigDict(extra="forbid")

    goal_id: str = Field(min_length=1, max_length=160)
    due_at_ms: int = Field(ge=1)
    source_quote: str = Field(default="", max_length=500, description="Exact owned Goal time phrase; required for newly interpreted future readiness.")
    reason_code: str = Field(
        default="planner_time_condition", min_length=1, max_length=120
    )

    @field_validator("goal_id", "reason_code", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> str:
        return normalize_whitespace(value)


class PlannerModelOutput(BaseModel):
    """Flat model-facing planner DTO.

    Canonical envelope fields (plan ID, planner tier, schema version, and the
    authoritative top-level goal IDs) are added by the host after this DTO is
    validated.  Keeping the DTO flat is deliberate: the deployed Ollama
    structured decoder selected a top-level ``oneOf`` branch without applying
    the surrounding CanonicalPlan requirements.
    """

    model_config = ConfigDict(extra="forbid")

    disposition: PlanDisposition
    coverage: PlanCoverage
    confidence: float = Field(ge=0.0, le=1.0)
    goal_summary: str = ""
    steps: list[PlannerModelStep] = Field(default_factory=list)
    cancel_activity_ids: list[str] = Field(default_factory=list, max_length=32)
    unresolved: list[str] = Field(default_factory=list)
    parameter_resolutions: list[PlanParameterResolution] = Field(default_factory=list)
    time_conditions: list[PlannerModelTimeCondition] = Field(
        default_factory=list, max_length=16
    )
    goal_outcomes: dict[str, PlannerModelGoalOutcome] = Field(default_factory=dict)
    # The Plan-level ``goal_satisfaction`` is not model-writable (``extra="forbid"``
    # rejects it): Host folds it from the per-Goal ``satisfaction`` judgments with
    # ``derive_goal_satisfaction`` when it materializes the CanonicalPlan.
    plan_relation: PlannerPlanRelation = "exact"
    user_confirmation_required: bool = False

    @field_validator("disposition")
    @classmethod
    def reject_plan_refusal(cls, value: Any) -> Any:
        return reject_planner_refusal(value)

    @property
    def derived_goal_satisfaction(self) -> PlannerGoalSatisfaction | None:
        """The Host-derived aggregate of the model's per-Goal satisfaction judgments."""

        return derive_goal_satisfaction(
            [outcome.satisfaction for outcome in self.goal_outcomes.values()]
        )

    @model_validator(mode="after")
    def validate_semantic_shape(self) -> "PlannerModelOutput":
        response_transport_steps = [
            step.capability_id
            for step in self.steps
            if not is_planner_step_capability(step.capability_id)
        ]
        if response_transport_steps:
            raise ValueError(
                "generic response transport or deterministic operational control is not an "
                "executable model-authored task-plan capability; represent conversation "
                "with respond outcomes and route stop/cancel through deterministic control: "
                + ",".join(response_transport_steps)
            )
        if self.coverage != "complete" and self.steps:
            raise ValueError("non-complete planner output must not carry executable steps")
        if self.disposition == "execute" and not self.steps:
            raise ValueError("execute planner output requires at least one step")
        if self.disposition == "mixed":
            if not self.goal_outcomes:
                raise ValueError("mixed planner output requires goal_outcomes")
            if not self.steps:
                dispositions = {item.disposition for item in self.goal_outcomes.values()}
                if not (
                    "respond" in dispositions
                    and dispositions.intersection({"clarify", "unavailable"})
                    and dispositions <= {"respond", "clarify", "unavailable"}
                ):
                    raise ValueError("mixed output without steps requires response and limitation outcomes")
                if self.user_confirmation_required or self.plan_relation != "exact":
                    raise ValueError("mixed output without steps cannot authorize or schedule Work")
        if self.disposition not in {"execute", "mixed"} and self.steps:
            raise ValueError(f"{self.disposition} planner output must not carry executable steps")
        if self.disposition in {"execute", "respond", "mixed"}:
            if self.coverage != "complete":
                raise ValueError(
                    "execute, respond, and mixed planner output requires complete coverage"
                )
            if self.disposition in {"execute", "respond"} and self.unresolved:
                raise ValueError(
                    "complete execute or respond planner output must not retain "
                    "unresolved work"
                )
            if not self.goal_outcomes:
                raise ValueError(
                    "complete executable or response output requires goal_outcomes "
                    "with a satisfaction judgment per Goal"
                )
        if self.plan_relation in {"safe_adjustment", "alternative"}:
            if self.disposition not in {"execute", "mixed"}:
                raise ValueError("safe-adjusted and alternative plans must be executable")
            if not self.user_confirmation_required:
                raise ValueError("safe-adjusted and alternative plans require user confirmation")
        elif self.user_confirmation_required and self.disposition not in {
            "execute",
            "mixed",
        }:
            raise ValueError("planner-requested confirmation is valid only for executable plans")
        if self.time_conditions and self.disposition not in {"execute", "mixed", "respond"}:
            raise ValueError(
                "time conditions require live Work or an unmet future Goal acknowledgement"
            )
        if self.goal_outcomes:
            # Every Goal outcome carries the model's satisfaction judgment: the
            # Plan-level aggregate is derived from them, so none may be missing.
            missing_satisfaction = [
                goal_id for goal_id, item in self.goal_outcomes.items() if item.satisfaction is None
            ]
            if missing_satisfaction:
                raise ValueError(
                    "every goal outcome requires a model-authored satisfaction judgment: "
                    + ",".join(sorted(missing_satisfaction))
                )
            outcome_goal_ids = set(self.goal_outcomes)
            foreign_time_goals = {
                item.goal_id for item in self.time_conditions
            } - outcome_goal_ids
            if foreign_time_goals:
                raise ValueError(
                    "time conditions reference goals outside goal_outcomes: "
                    + ",".join(sorted(foreign_time_goals))
                )
            nonexecuting_time_goals = {
                item.goal_id
                for item in self.time_conditions
                if self.goal_outcomes[item.goal_id].disposition not in {"execute", "respond"}
            }
            if nonexecuting_time_goals:
                raise ValueError(
                    "time conditions may only bind execute or waiting respond goal outcomes: "
                    + ",".join(sorted(nonexecuting_time_goals))
                )
            outcome_dispositions = {item.disposition for item in self.goal_outcomes.values()}
            expected_disposition = (
                "mixed" if len(outcome_dispositions) > 1 else next(iter(outcome_dispositions))
            )
            if self.disposition != expected_disposition:
                raise ValueError("top-level disposition must match per-goal outcome dispositions")
            validate_acquisition_stage_isolation(
                [(step.source_goal_ids, step.step_purpose) for step in self.steps]
            )
            # The aggregate is the fold of the per-Goal judgments, so its half of the
            # conservation rule holds by construction; the per-Goal half (a clarify or
            # unavailable outcome keeps its own Goal unmet) is the live check.
            validate_goal_satisfaction_conservation(
                [(goal_id, item.disposition, item.satisfaction) for goal_id, item in self.goal_outcomes.items()],
                self.derived_goal_satisfaction,
            )
        return self



class PlannerEvidenceReentryGoalDecision(BaseModel):
    """One post-execution decision over an already-owned canonical Goal.

    This is intentionally not a CanonicalPlan/PlannerModelGoalOutcome shape. Re-entry
    answers one narrow question: given fresh trusted Evidence, what should the same
    Planner do next for this Goal? Host later lifts the decision into the canonical
    Planner DTO and re-runs the ordinary trusted validators.
    """

    model_config = ConfigDict(extra="forbid")

    goal_id: str = Field(min_length=1, max_length=160)
    next_action: PlannerReentryAction
    satisfaction_status: GoalSatisfactionStatus
    satisfaction_score: float = Field(ge=0.0, le=1.0)
    evidence_refs: list[str] = Field(default_factory=list, max_length=32)
    unresolved_needs: list[str] = Field(default_factory=list, max_length=16)
    unmet_requirements: list[str] = Field(default_factory=list, max_length=16)
    rationale: str = Field(default="", max_length=600)

    @field_validator(
        "goal_id", "evidence_refs", "unresolved_needs", "unmet_requirements",
        mode="before",
    )
    @classmethod
    def normalize_reentry_ids_and_lists(cls, value: Any, info: Any) -> Any:
        if info.field_name == "goal_id":
            return normalize_whitespace(value)
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            raise ValueError(f"{info.field_name} must be an array")
        return list(dict.fromkeys(
            text for item in value if (text := normalize_whitespace(str(item or "")))
        ))

    @field_validator("rationale", mode="before")
    @classmethod
    def normalize_reentry_rationale(cls, value: Any) -> str:
        return normalize_whitespace(value)

    @model_validator(mode="after")
    def validate_reentry_goal_decision(self) -> "PlannerEvidenceReentryGoalDecision":
        band = PlannerGoalSatisfaction(
            score=self.satisfaction_score,
            status=self.satisfaction_status,
            satisfied_goal_ids=[],
            unmet_goal_ids=[],
            unmet_requirements=[],
        )
        del band
        if self.next_action == "respond" and not self.evidence_refs:
            raise ValueError("post-execution respond requires trusted Evidence refs")
        if self.next_action in {"respond", "execute"} and self.unresolved_needs:
            raise ValueError("complete re-entry action cannot retain unresolved needs")
        if self.next_action == "clarify" and not self.unresolved_needs:
            # The lifted Goal outcome requires the same unresolved input need.
            raise ValueError("clarify re-entry requires the unresolved input need")
        if self.next_action in {"clarify", "unavailable"}:
            if self.satisfaction_status == "exact":
                raise ValueError("noncompletion re-entry action cannot claim exact satisfaction")
        return self


class PlannerEvidenceReentryModelOutput(BaseModel):
    """Minimal model-facing contract for trusted post-execution Evidence re-entry.

    It deliberately avoids the names/shapes of both ``CanonicalPlan`` and
    ``PlannerModelOutput`` (notably ``goal_outcomes`` and ``steps``). That prevents
    historical Runtime/Plan evidence from acting as an accidental output template.
    """

    model_config = ConfigDict(extra="forbid")

    goal_decisions: list[PlannerEvidenceReentryGoalDecision] = Field(min_length=1, max_length=16)
    new_work: list[PlannerModelStep] = Field(default_factory=list, max_length=64)
    confidence: float = Field(ge=0.0, le=1.0)
    plan_relation: PlannerPlanRelation
    user_confirmation_required: bool

    @model_validator(mode="after")
    def validate_reentry_shape(self) -> "PlannerEvidenceReentryModelOutput":
        goal_ids = [item.goal_id for item in self.goal_decisions]
        if len(goal_ids) != len(set(goal_ids)):
            raise ValueError("re-entry goal_decisions must contain unique Goal IDs")
        executing = {item.goal_id for item in self.goal_decisions if item.next_action == "execute"}
        authored = {goal_id for step in self.new_work for goal_id in step.source_goal_ids}
        if executing != authored:
            raise ValueError(
                "re-entry new_work ownership must exactly match execute Goal decisions"
            )
        if any(item.next_action != "execute" for item in self.goal_decisions) and authored - executing:
            raise ValueError("non-execute re-entry Goal cannot own new Work")
        if self.plan_relation in {"safe_adjustment", "alternative"}:
            if not self.user_confirmation_required:
                raise ValueError("adjusted/alternative re-entry requires user confirmation")
            if not executing:
                raise ValueError("adjusted/alternative re-entry requires executable Work")
        elif self.user_confirmation_required and not executing:
            raise ValueError("re-entry confirmation is valid only for executable Work")
        return self

class PlannerDTOContractError(ValueError):
    """Planner output is mechanically malformed or internally inconsistent."""

    def metadata(self) -> dict[str, Any]:
        return {
            "failure_class": "structured_output_validation",
            "failure_domain": "model_contract",
            "architecture_attribution": "not_evaluated",
            "retryable": False,
        }

class ResourceResponsibilityCapabilityGroundingError(ValueError):
    """A selected Capability does not satisfy a typed resource contract."""

    def __init__(
        self,
        message: str,
        *,
        goal_id: str = "",
        complete_capability_ids: list[str] | None = None,
    ) -> None:
        self.goal_id = goal_id
        self.complete_capability_ids = list(complete_capability_ids or [])
        super().__init__(message)

class ResourceResponsibilityCapabilityUnavailableError(
    ResourceResponsibilityCapabilityGroundingError
):
    """No supplied Capability set declares enough typed resource coverage."""

class ResourceResponsibilityRequiresCompositionError(
    ResourceResponsibilityCapabilityGroundingError
):
    """The Goal is coverable only by composing multiple advertised capabilities."""

_SATISFACTION_STATUS_ORDER = {"unsatisfied": 0, "partial": 1, "substantial": 2, "exact": 3}


def derive_goal_satisfaction(
    per_goal: list[PlannerGoalSatisfaction | None],
) -> PlannerGoalSatisfaction | None:
    """Fold per-Goal satisfaction judgments into the Plan-level aggregate.

    Host-owned mechanical derivation, never a new judgment: the score is the lowest
    per-Goal score, the status the worst per-Goal status, the satisfied/unmet Goal IDs
    and unmet requirements the ordered unions, and the rationale the joined per-Goal
    rationales. The same rule serves the ``/plan`` answer and Evidence re-entry. The
    result is ``None`` when there is no per-Goal judgment to fold or one is missing.
    """

    if not per_goal or any(item is None for item in per_goal):
        return None
    items = [item for item in per_goal if item is not None]
    return PlannerGoalSatisfaction(
        score=min(item.score for item in items),
        status=min((item.status for item in items), key=_SATISFACTION_STATUS_ORDER.__getitem__),
        satisfied_goal_ids=list(dict.fromkeys(
            goal_id for item in items for goal_id in item.satisfied_goal_ids
        )),
        unmet_goal_ids=list(dict.fromkeys(
            goal_id for item in items for goal_id in item.unmet_goal_ids
        )),
        unmet_requirements=list(dict.fromkeys(
            requirement for item in items for requirement in item.unmet_requirements
        )),
        rationale="; ".join(item.rationale for item in items if item.rationale)[:1200],
    )


def materialize_planner_metadata(output: PlannerModelOutput) -> dict[str, Any]:
    """Materialize narrow model judgments into the host canonical envelope."""

    return {
        "plan_relation": output.plan_relation,
        "user_confirmation_required": output.user_confirmation_required,
        # The Plan-level goal_satisfaction is folded by Host from the per-Goal judgments.
        "model_authored_goal_satisfaction": False,
        "host_derived_goal_satisfaction": True,
    }

def materialize_goal_outcomes(
    output: PlannerModelOutput,
    *,
    expected_goal_ids_for_turn: list[str],
) -> list[dict[str, Any]]:
    """Build canonical list outcomes from the model's unique keyed map."""

    if not output.goal_outcomes:
        return []
    ordered_ids = list(expected_goal_ids_for_turn)
    if not ordered_ids:
        ordered_ids = list(output.goal_outcomes)
    return [
        {
            "goal_id": goal_id,
            **output.goal_outcomes[goal_id].model_dump(mode="python", exclude={"precedes_step_ids", "follows_step_ids"}),
        }
        for goal_id in ordered_ids
    ]



def materialize_evidence_reentry_model_output(
    output: PlannerEvidenceReentryModelOutput,
    *,
    expected_goal_ids_for_turn: list[str],
    allowed_evidence_refs: set[str],
    completed_step_evidence: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Lift the compact post-execution decision into the ordinary Planner DTO.

    This is deterministic representation materialization, not semantic repair. The model
    still owns each Goal's next action, satisfaction band/score, unresolved needs, new
    Work, and plan relation. Host owns the envelope fields required by the maintained
    ``PlannerModelOutput`` contract and later folds the Plan-level goal_satisfaction.
    """

    expected = list(dict.fromkeys(expected_goal_ids_for_turn))
    decisions = {item.goal_id: item for item in output.goal_decisions}
    if set(decisions) != set(expected):
        raise PlannerDTOContractError(
            "evidence re-entry must decide every scoped Goal exactly once: "
            f"expected={sorted(expected)} actual={sorted(decisions)}"
        )
    allowed_evidence = {str(item).strip() for item in allowed_evidence_refs if str(item).strip()}
    for decision in output.goal_decisions:
        unknown = set(decision.evidence_refs) - allowed_evidence
        if unknown:
            raise PlannerDTOContractError(
                "evidence re-entry decision cites Evidence outside typed scope: "
                + ",".join(sorted(unknown))
            )

    steps_by_goal: dict[str, list[str]] = {goal_id: [] for goal_id in expected}
    for step in output.new_work:
        for goal_id in step.source_goal_ids:
            if goal_id not in steps_by_goal:
                raise PlannerDTOContractError(
                    f"evidence re-entry new Work references out-of-scope Goal: {goal_id}"
                )
            steps_by_goal[goal_id].append(step.step_id)

    proved_steps = completed_step_evidence or {}
    outcomes: dict[str, dict[str, Any]] = {}
    per_goal_satisfaction: list[PlannerGoalSatisfaction] = []
    for goal_id in expected:
        decision = decisions[goal_id]
        completion_action = decision.next_action in {"respond", "execute"}
        unmet_goal_ids = (
            []
            if completion_action and decision.satisfaction_status in {"exact", "substantial"}
            else [goal_id]
        )
        satisfied_goal_ids = (
            [goal_id]
            if completion_action and not unmet_goal_ids
            else []
        )
        satisfaction = PlannerGoalSatisfaction(
            score=decision.satisfaction_score,
            status=decision.satisfaction_status,
            satisfied_goal_ids=satisfied_goal_ids,
            unmet_goal_ids=unmet_goal_ids,
            unmet_requirements=decision.unmet_requirements,
            rationale=decision.rationale,
        )
        per_goal_satisfaction.append(satisfaction)
        follows: list[str] = []
        if decision.next_action == "respond":
            cited = set(decision.evidence_refs)
            follows = [
                step_id
                for step_id, evidence in proved_steps.items()
                if goal_id in set(evidence.get("source_goal_ids") or [])
                and str(evidence.get("evidence_id") or "") in cited
            ]
            proved_refs = {str(proved_steps[step_id].get("evidence_id") or "") for step_id in follows}
            if cited - proved_refs:
                raise PlannerDTOContractError(
                    "evidence re-entry response lacks verified completed Work for its Goal: "
                    + goal_id
                )
        coverage: PlanCoverage = (
            "complete"
            if completion_action
            else "partial"
            if decision.unresolved_needs or decision.unmet_requirements
            else "uncertain"
        )
        outcomes[goal_id] = {
            "disposition": decision.next_action,
            "coverage": coverage,
            "unresolved": list(decision.unresolved_needs),
            "step_ids": list(steps_by_goal[goal_id]),
            "satisfaction": satisfaction.model_dump(mode="python"),
            "rationale": decision.rationale,
            "precedes_step_ids": [],
            "follows_step_ids": follows,
        }

    statuses = {item.next_action for item in output.goal_decisions}
    disposition: PlanDisposition = (
        next(iter(statuses)) if len(statuses) == 1 else "mixed"
    )
    # The same Host fold materialize_planner_output applies to the lifted DTO; here it
    # only decides the lifted coverage. The DTO itself carries no aggregate.
    aggregate = derive_goal_satisfaction(list(per_goal_satisfaction))
    coverage: PlanCoverage = (
        "complete"
        if all(item.next_action in {"respond", "execute"} for item in output.goal_decisions)
        else "partial"
        if aggregate is not None and (aggregate.unmet_goal_ids or aggregate.unmet_requirements)
        else "uncertain"
    )
    unresolved = list(dict.fromkeys(
        need for item in output.goal_decisions for need in item.unresolved_needs
    ))
    return {
        "disposition": disposition,
        "coverage": coverage,
        "confidence": output.confidence,
        "goal_summary": "",
        "steps": [item.model_dump(mode="python") for item in output.new_work],
        "cancel_activity_ids": [],
        "unresolved": unresolved,
        "parameter_resolutions": [],
        "time_conditions": [],
        "goal_outcomes": outcomes,
        "plan_relation": output.plan_relation,
        "user_confirmation_required": output.user_confirmation_required,
    }

def stable_plan_id(request: Any, planner_tier: PlannerTier) -> str:
    """Return the stable host-owned Plan ID for one Planner pass."""

    task_id = request.planning_task_id
    scope = request.planner_reentry_scope
    if not task_id and scope is not None:
        task_id = scope.opportunity_id or "|".join(scope.evidence_refs)
    identity = f"{request.sid or 'turn'}|{planner_tier}|{request.text}"
    if task_id:
        identity += "|" + task_id
    digest = hashlib.sha256(identity.encode()).hexdigest()[:20]
    return f"plan_{digest}"


def materialize_planner_output(
    model_output: PlannerModelOutput,
    *,
    planner_tier: PlannerTier = "fast",
    plan_id: str,
    expected_goal_ids_for_turn: list[str],
    fast_multi_goal_contract: bool = False,
    completed_step_evidence: dict[str, dict[str, Any]] | None = None,
    capabilities: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Materialize only the Host-owned CanonicalPlan envelope.

    Step order and timing are Host-derived from the Planner's WorkDAG dependencies and
    the Capability contracts (``schedule_planner_steps``); without contracts every step
    runs alone in dependency order.
    """

    # planner_validation imports this module; import its scheduler at call time.
    from .planner_validation import schedule_planner_steps

    out = model_output.model_dump(mode="python")
    # Completed Work is cited by its step_id or the evidence_ref that projections show
    # (live 2026-10-12: a re-entry wave cited the read's evidence and was rejected).
    completed = completed_step_evidence or {}
    out["steps"] = schedule_planner_steps(
        out.get("steps") or [],
        capabilities=capabilities,
        completed_step_ids=frozenset(completed) | {
            str(item.get("evidence_id")) for item in completed.values() if item.get("evidence_id")},
    )
    out.pop("plan_relation", None)
    out.pop("user_confirmation_required", None)
    out["goal_outcomes"] = materialize_goal_outcomes(
        model_output,
        expected_goal_ids_for_turn=expected_goal_ids_for_turn,
    )
    # Host folds the Plan-level satisfaction from the model's per-Goal judgments.
    aggregate = model_output.derived_goal_satisfaction
    out["goal_satisfaction"] = aggregate.model_dump(mode="python") if aggregate is not None else None
    out["plan_id"] = plan_id
    out["planner_tier"] = planner_tier
    out["goal_ids"] = list(expected_goal_ids_for_turn)
    # The validated disposition establishes WHAT must be communicated, not words.
    # SC owns fulfillment; an answer need is prospective until actual delivery.
    needs = []
    current_step_ids = {step.step_id for step in model_output.steps}
    proved_steps = completed_step_evidence or {}
    for goal_id, outcome in model_output.goal_outcomes.items():
        kind = {"respond": "answer", "clarify": "input", "unavailable": "result"}.get(outcome.disposition)
        if kind is not None:
            facts = outcome.model_dump(mode="json", exclude_none=True)
            completed = {key: proved_steps[key] for key in outcome.follows_step_ids
                         if key not in current_step_ids and key in proved_steps}
            if completed:
                # Keep the model's original relation in facts. Only the already
                # fulfilled scheduling edge disappears; no Work is replayed and
                # no BEFORE edge or unproved reference is rewritten.
                facts["completed_work_dependencies"] = list(completed.values())
            needs.append(SocialCommunicationNeed(
                need_id=communication_need_id(plan_id, goal_id), owner="planner", kind=kind,
                reference_id=plan_id, source_goal_ids=[goal_id],
                facts=facts,
                before_step_ids=list(outcome.precedes_step_ids),
                after_step_ids=[key for key in outcome.follows_step_ids if key not in completed],
            ).model_dump(mode="python"))
    if model_output.user_confirmation_required:
        executing = [goal_id for goal_id, outcome in model_output.goal_outcomes.items() if outcome.disposition == "execute"]
        needs.append(SocialCommunicationNeed(
            need_id=communication_need_id(plan_id, "confirmation"), owner="planner", kind="confirmation",
            reference_id=plan_id, source_goal_ids=executing, delivery_phase="pre_action",
            facts={"plan_relation": model_output.plan_relation, "user_confirmation_required": True},
        ).model_dump(mode="python"))
    out["communication_needs"] = needs
    expected_goal_set = set(expected_goal_ids_for_turn)
    planned_time_conditions: list[dict[str, Any]] = []
    for index, condition in enumerate(model_output.time_conditions):
        if condition.goal_id not in expected_goal_set:
            raise PlannerDTOContractError(
                "time condition references a non-authoritative Goal ID: "
                + condition.goal_id
            )
        planned_time_conditions.append(
            PlannedGoalTimeCondition(
                condition_id=f"{plan_id}:time:{index}",
                goal_id=condition.goal_id,
                due_at_ms=condition.due_at_ms,
                source_quote=condition.source_quote,
                reason_code=condition.reason_code,
            ).model_dump(mode="python")
        )
    out["time_conditions"] = planned_time_conditions

    metadata = materialize_planner_metadata(model_output)
    if planner_tier == "fast" and fast_multi_goal_contract:
        metadata.update(
            {
                "model_contract": "FastPlannerMultiGoalPlanOutput",
                "semantic_authority": "planner_model",
                "model_authored_steps": True,
                "model_authored_step_ids": True,
                "model_authored_step_ownership": True,
                "model_authored_goal_outcomes": True,
                "model_authored_goal_satisfaction": False,
                "host_derived_goal_satisfaction": True,
                "host_semantic_compilation": False,
            }
        )
    out["metadata"] = metadata
    return out
