from __future__ import annotations

import copy
import json
from typing import Any

from .agent_skills import agent_skill_prompt_section
from .clients.inference_contract import LayeredPrompt
from .cognitive_identity import (
    IDENTITY_SEMANTIC_CONTRACT,
    PERSONALITY_SEMANTIC_CONTRACT,
    STABLE_MIND_SEMANTIC_CONTRACT,
    bounded_identity_json,
    bounded_personality_json,
    bounded_stable_mind_json,
    owner_approved_identity_context,
    owner_approved_personality_context,
)
from shared.chromie_contracts.semantic_authority import PLANNER_WORK_AUTHORITY_PROMPT

from shared.chromie_contracts.user_turn import user_turn_prohibits_speech, user_turn_source_tokens

from .prompt_projection import bounded_json, required_json
from .planner_grounding import provider_resolves_required_source
from .planner_context import (
    NO_SUPPORTING_RECORD,
    PlannerFactSources,
    PlannerGoalContext,
    canonical_goal_grounding,
    evidence_bound_dialogue,
    recent_dialogue_prompt_projection,
    fast_goal_continuity_projection,
    goal_association_prompt_projection,
    goal_readiness_times,
    planner_goal_context,
    planner_provider_vocal_goal_ids,
    situation_prompt_projection,
    situation_source_observations,
)

from shared.chromie_contracts.memory import role_memory_context


def planner_interaction_context_projection(value: Any) -> Any:
    """Expose current-turn delivery state without treating old speech as Work evidence.

    Prior-turn delivered speech remains Social Cognition/UMI conversational context.
    Planner owns HOW for the newly admitted Responsibilities, so an older answer can
    never prove that a fresh current-turn Responsibility is already fulfilled.
    """

    if not isinstance(value, dict):
        return copy.deepcopy(value)
    projected = copy.deepcopy(value)
    projected.pop("prior_delivered_speech", None)
    return projected


from shared.chromie_contracts.core_interpretation import (
    CognitiveResponsibilityProposal,
    CognitiveWorkRequest,
)
from shared.chromie_contracts.interaction import VOCAL_PERFORMANCE_CAPABILITY_ID
from shared.chromie_contracts.plan import GOAL_SATISFACTION_SCORE_BANDS, responsibility_outcome_source_tokens


# Owner decision 2026-10-10 (option A): the Planner reasons with the full Stable Mind,
# including every core principle. The full owner-approved projection is about 5.5k
# characters; the default bound kept only four principles.
PLANNER_STABLE_MIND_MAX_CHARS = 8000

_CAPABILITY_NEED_TEMPLATE = (
    "You have complete contracts for the loaded common Capabilities and an index of the "
    "available library. First separate needed Work abilities from ordinary speech that Social "
    "Cognition itself realizes. Account for that speech with complete_response when due, "
    "but give it no ability_needs entry, including when it is a sibling of physical Work. "
    "A Responsibility is not an ability count: several Responsibilities can need the same "
    "ability, and conditional Work can need several different abilities. Before authoring "
    "Work, write ability_needs: each distinct ability the "
    "accepted Responsibilities require, exactly once. For each entry: need = the ability itself "
    "in short English (for example \"read the current local time\"), not the user's words. It "
    "names the requested result, including anything to be made or changed and any manner or path "
    "asked for (\"fry an egg\", \"walk around the table\"), never a step "
    "toward it or a way to get something like it; "
    "closest_loaded = the single loaded capability_id that comes closest, or \"none\"; "
    "closest_loaded_does = what that one Capability actually does, restated from its own "
    "contract description; fits = true only when that effect is the need's effect itself, not a "
    "{fit_scope} Do not list other candidates for the same need. "
    "Capability IDs are not interchangeable merely because they share output_mode, effect class, "
    "provider, or body lane, and an index entry is not loaded. If every entry fits, "
    "author the complete Work with those "
    "Capabilities. If any entry does not fit, the Host stops reading after ability_needs, "
    "searches the full catalog for it, and asks you once more with the matching contracts. If "
    "the Host keeps reading, no usable library contract matched: author the honest outcome for "
    "that need (unavailable, or clarify when the person can resolve it) instead of substituting "
    "Work. Never guess missing schemas. Restricted entries remain restricted. Catalog search "
    "authorizes no execution. "
    "Representation: when no executable Capability ability is needed, write ability_needs as [] "
    "(zero entries). Never encode absence as an ability object. closest_loaded=\"none\" means "
    "no loaded Capability was selected for a real requested ability, so fits must be false; "
    "it does not mean no ability is needed. "
)

# Streaming advancement can offer a useful subset of a single Responsibility
# for confirmation. Keep the separate complete-plan contract unchanged.
CAPABILITY_NEED_PROMPT = _CAPABILITY_NEED_TEMPLATE.format(fit_scope=(
    "partial effect. Keep each required manner or path on its action. Give independent actions "
    "separate entries, including simultaneous actions in one Responsibility. Check fits for "
    "each action by itself."
))
_COMPLETE_PLAN_NEED_PROMPT = _CAPABILITY_NEED_TEMPLATE.format(fit_scope=(
    "related, similar-looking or partial effect: a manner, path or concurrent effect the contract "
    "does not state leaves it partial."
))

EXPLICIT_NUMERIC_ARGUMENT_GROUNDING_PROMPT = (
    "Planner owns decomposition of complete intent into Activities, Capability choice, "
    "arguments, units, dependencies and scheduling. UMI supplies complete "
    "natural-language intent, not an argument table. Preserve every requested action, "
    "modifier and relation. One Responsibility may require several Activities. "
    "An explicit repetition count in compound Work belongs to its requested effect, "
    "not every sibling Activity. Preserve it in that effect's declared repetition "
    "parameter: one requested effect is one Activity, never the same Activity repeated. "
    "Independently requested sibling counts need their own source, and "
    "unspecified sibling repetition follows that Capability's own default. "
    "Use exact numeric values when the Capability units agree; normalize number words "
    "and units only when the interpretation and conversion are unambiguous. Never "
    "substitute a default for an explicit requested value. For a Fast Activity "
    "argument derived directly from the current UserTurn rather than a typed "
    "binding, select its exact immutable source span as "
    "argument_sources[parameter]={source_start_token_ref,source_end_token_ref} from "
    "the supplied UserTurn source_tokens. Never copy or paraphrase the source wording. "
    "For parameters grounded in contextual meaning preserved by UMI, use the owning "
    "Responsibility's outcome_source_tokens with the same span fields plus "
    "source_responsibility_ref. These spans cite accepted WHAT, not words spoken in the "
    "current turn. UMI authors no bindings. Planner alone extracts and realizes parameters. "
    "Trusted code materializes the span into canonical source_quote and Goal provenance; "
    "you remain responsible for correct mapping, conversion and coverage. "
    "Existing typed Responsibility and Goal constraints remain binding and cannot be "
    "overridden by a Planner HOW choice or a quote. "
    "A retained canonical Responsibility binding may come from earlier context. "
    "Realize that binding into the declared Capability argument, but never cite "
    "current UserTurn tokens as its source. Binding-grounded arguments do not "
    "need argument_sources. When a physical resource source_distance binding is a "
    "value/unit object, preserve that exact object in source.bindings.distance; a "
    "formatted distance string loses the typed value. "
    "Treat each Capability input schema as "
    "the action template: required fields must be supplied; an optional field with a "
    "declared default may be omitted when that default is suitable, in which case trusted "
    "Runtime/provider realization owns the default. Schema metadata such as type, enum, "
    "bounds, requiredness and default are instructions for choosing args, never fields to "
    "copy into model-authored args. Planner owns HOW and may emit a schema-valid non-default "
    "optional value when the requested Work genuinely benefits from it; briefly explain "
    "that HOW choice in the Activity reason_summary. If an argument is instead realized "
    "from the current UserTurn, cite argument_sources for that exact same argument key. "
    "Source membership is not semantic permission: cite only a span that actually expresses "
    "that parameter, never a sibling value that merely has the same number or words. Never "
    "borrow a sibling Goal's values. Do not emit optional fields merely to restate their "
    "declared defaults. Missing consequential required input must use "
    "a genuine Planner gap or the declared depth path, without invented Work. "
)

PROVIDER_SOURCE_PROMPT = (
    "First ground the requested effect and item in the assigned outcome. A need alone "
    "does not select a particular item from the scene. For a contextual reference, cite "
    "the owning outcome_source_tokens that identify the item, not the brief reply. "
    "Preserve the requested description. Only then establish where to find it. "
    "A provider-owned resource source is only its status plus cited evidence of where; "
    "never retype a location, distance or direction into it, because trusted code keeps "
    "the cited surface and the provider resolves the place itself. If the person said "
    "where, set status known and cite those words in argument_sources.source. With no "
    "evidence of where, leave it unresolved and cite nothing. "
)

FAST_SITUATION_SOURCE_PROMPT = (
    "If a current situation.interpretations entry observes the requested resource itself, "
    "set status known and cite argument_sources.source={\"situation_interpretation_ref\": "
    "its interpretation_id}; never cite the person's words for a place they did not say. "
    "An observed object of another kind is not the requested resource. When the person's "
    "stated place and your current observation of that resource disagree, trust what you "
    "observe and cite the observation; their words stay context. "
)

UNRESOLVED_MEANING_PROMPT = (
    "UMI left the meaning_uncertainties listed below unresolved. Which thing or meaning the person "
    "intends is not an ability need and never makes a Responsibility unavailable: when the abilities "
    "it needs fit, decide clarify for each Responsibility an uncertainty names and ask through its "
    "information_gaps. Decide unavailable only when an ability it needs is missing whatever they meant. "
)

FAST_PERCEIVED_ANSWER_PROMPT = (
    "When a current situation.interpretations entry already observes what an information "
    "Responsibility asks (for example whether something is here, or where it is), that observation "
    "is its Evidence: ground the answer in each observation used. "
    "An observed fact can complete an information request. It leaves any requested action due. Beside executable "
    "Work, still author that Responsibility's complete_response Need with its position and explicit "
    "timing relative to Work; Host carries the cited observations, never chooses that order. "
    "Otherwise choose a source that establishes the requested fact. Perception "
    "shows things and people around Chromie, never the time, the weather or other facts. Offering "
    "further help with what was found is Social Cognition's. Plan that help when requested or accepted. "
)


def provider_source_evidence(*, observed: bool) -> dict[str, Any]:
    """The ways a provider-owned source may be grounded, beside its Capability."""

    return {
        "source": {"status": "known"},
        "said_by_person": {"argument_sources.source": "token span of the words that say where"},
        **({
            "observed_in_situation": {
                "argument_sources.source": {"situation_interpretation_ref": "<interpretation_id>"},
                "use_when": "a situation.interpretations entry observes this requested resource itself",
            },
            "said_and_observed_disagree": "trust what you observe: use observed_in_situation",
        } if observed else {}),
        "neither": {"source": {"status": "unknown"}, "argument_sources.source": "omitted"},
    }


# Planner prompt/projection mechanics only. This module does not invoke a model,
# validate or commit a Plan, mutate Goal/Work state, or authorize effects.


def immutable_source_turn_prompt(
    request: CognitiveWorkRequest,
    *,
    what_authority: str = "FINAL CANONICAL GOALS",
) -> str:
    """Expose exact source evidence without letting Planner re-author WHAT."""

    source = request.source_turn_provenance
    unresolved = (
        "\n\nUMI semantic uncertainty evidence (exact objects or empty):\n"
        + required_json(
            [item.model_dump(mode="json") for item in request.meaning_uncertainties],
            None,
            label="UMI semantic uncertainty evidence",
        )
    )
    original_text = str(source["original_text"])
    projection = json.dumps(
        {
            "original_text": original_text,
            "source_tokens": user_turn_source_tokens(original_text),
            "authority": "immutable_user_turn_source",
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        "IMMUTABLE SOURCE TURN JSON (read-only; "
        f"{what_authority} own WHAT; Planner may use complete intent and exact source "
        "to realize HOW, never reinterpret or repair WHAT, add omitted outcomes or resolve UMI ambiguity):\n"
        f"{projection}{unresolved}"
    )




def trusted_target_evidence_prompt_section(context: dict[str, Any]) -> str:
    """Expose one already-owned target reference for primary targeted Work.

    Target Evidence is not a social-expression affordance. Planner may copy an exact trusted reference
    into a provider-declared target argument; it may never infer a direction or
    synthesize a target when this projection is unavailable.
    """

    payload = context.get("planner_target_evidence_context")
    target_evidence = payload.get("target_evidence") if isinstance(payload, dict) else None
    if not isinstance(target_evidence, dict) or not target_evidence.get("available"):
        return "No trusted semantic target evidence is available.\n"
    return (
        "Trusted semantic target evidence JSON:\n"
        f"{required_json(target_evidence, None, label='Planner target Evidence')}\n"
        "This evidence may ground a primary targeted Capability only when its exact "
        "semantic target matches the owning Responsibility and the Capability declares "
        "the corresponding argument_realization. Copy the supplied target_ref exactly. "
        "Never replace it with a pronoun surface, invent another target, infer yaw/pitch, "
        "or use this evidence for an unrelated Responsibility. Provider and Runtime "
        "retain target-resolution and safety authority.\n\n"
    )


def future_readiness_contract(goal_context: PlannerGoalContext) -> str:
    goal_times = dict(goal_context.future_goal_times)
    reached_times = {
        goal_id: due_ms
        for goal_id, due_ms in goal_readiness_times(goal_context.authoritative_goals).items()
        if goal_id not in goal_times
        and goal_id not in goal_context.cancellation_reentry_goal_ids
    }
    reached_contract = (
        "The Host's clock comparison for this invocation confirms that these exact "
        "canonical ready_at times have ALREADY ARRIVED (Goal ID to due_at_ms): "
        + required_json(reached_times, None, label="Planner reached Goal readiness")
        + ". Their original source wording may still describe a future intention; "
        "that wording does not override the current Host readiness fact. Do not wait "
        "for or reschedule the same readiness time again. Evaluate the next Plan "
        "now under the existing Goal, catalog, evidence, safety and confirmation "
        "contracts. Readiness alone does not grant execution permission or prove "
        "that acquisition, effects or delivery have occurred.\n"
        if reached_times else ""
    )
    if not goal_times:
        return reached_contract
    return reached_contract + (
        "These exact canonical Goals are not yet ready; their typed ready_at is in the future: "
        + required_json(goal_times, None, label="Planner future Goal readiness")
        + ". For each, author a respond outcome acknowledging future reconsideration and "
        "one time_condition with the exact goal_id and due_at_ms. Author no current step, "
        "reuse, cancellation, confirmation, or auxiliary action on that Goal's behalf. "
        "A time_condition wakes cognition later; it does not delay an executable step "
        "listed now. Keep the original Goal and its remaining effect/answer unmet in "
        "that Goal's own satisfaction. The acknowledgement does not fulfill "
        "the future request. Do not claim that retrieval, execution, or delivery already "
        "occurred, or promise success before later planning and Runtime evidence. "
        "Current catalog availability remains factual, but grants no early execution. "
        "Independent ready Goals retain their ordinary contracts. A future monitor "
        "of already-running work is distinct from a Goal whose ready_at forbids starting now.\n"
    )


def cancellation_reporting_contract(context: dict[str, Any], goal_ids: frozenset[str]) -> str:
    if not goal_ids:
        return ""
    return (
        "This invocation reports trusted cancellation control only for these original Goals: "
        + required_json(sorted(goal_ids), None, label="Planner cancellation scope")
        + ". Their WHAT remains unchanged. Use respond for the factual report, including "
        "an unsuccessful or uncertain cancellation. Complete coverage means the report "
        "accounts for the control result; it does not fulfill the original effect Goal. "
        "Keep each original effect Goal and its remaining requirements unmet in that Goal's "
        "own satisfaction. Do not inflate satisfaction for a good acknowledgment. "
        "A released stale confirmation leaves that Goal open, without authorizing execution. "
        "Report that it remains pending; do not solicit a new confirmation or promise "
        "automatic later execution in this reporting invocation. No new, reused, auxiliary, "
        "scheduled, or cancelled Work belongs to these Goals. Independent Goals retain "
        "their own authority. An empty executable list reflects this invocation's permission, "
        "not missing provider support. Catalog facts below describe availability only; "
        "they never grant Work or confirmation permission. Do not claim a provider is "
        "absent when available=true, or universal inability from available=false. "
        "Distinguish cancelled, not_cancelled, and uncertain exactly as the trusted Evidence "
        "records; never claim a successful stop from an attempt or released token.\n"
        "Catalog facts for control reporting JSON:\n"
        + required_json(context.get("planner_cancellation_capability_facts") or [], None,
                        label="Planner cancellation catalog facts")
        + "\n"
    )


def planner_reentry_source_work_projection(
    plan: Any, *, goal_ids: set[str],
) -> dict[str, Any]:
    """Project historical source Work without exposing an obsolete output envelope.

    Re-entry is a new Planner decision. The prior Plan is correlation provenance,
    not a template for the current model DTO. Exposing its aggregate disposition,
    coverage, satisfaction, and goal-outcome envelope encouraged the model to copy
    that already-materialized CanonicalPlan shape instead of the current flat
    PlannerModelOutput contract. Keep only exact Work identities/arguments needed to
    correlate terminal Evidence and reject replay.
    """

    if not isinstance(plan, dict):
        return {}
    scoped = {str(item).strip() for item in goal_ids if str(item).strip()}
    steps: list[dict[str, Any]] = []
    for item in plan.get("steps") or []:
        if not isinstance(item, dict):
            continue
        source_goal_ids = [
            str(goal_id).strip()
            for goal_id in item.get("source_goal_ids") or []
            if str(goal_id).strip()
        ]
        if scoped and not scoped.intersection(source_goal_ids):
            continue
        projected = {
            key: copy.deepcopy(item[key])
            for key in (
                "step_id",
                "capability_id",
                "args",
                "timing",
                "source_goal_ids",
                "step_purpose",
                "expected_outcome",
            )
            if key in item
        }
        steps.append(projected)
    deferred_steps = [
        {key: copy.deepcopy(item[key]) for key in ("step_id", "capability_id", "args", "source_goal_ids")
         if key in item} | {"depends_on": list((item.get("metadata") or {}).get("depends_on") or [])}
        for item in plan.get("deferred_steps") or []
        if isinstance(item, dict) and (not scoped or scoped.intersection(item.get("source_goal_ids") or []))
    ]
    return {
        "plan_id": plan.get("plan_id"),
        "goal_ids": [
            goal_id
            for goal_id in plan.get("goal_ids") or []
            if not scoped or str(goal_id).strip() in scoped
        ],
        "steps": steps,
        # Held effects this decision settles (owner choice B); omitted when none.
        **({"deferred_steps": deferred_steps} if deferred_steps else {}),
    }


def planner_reentry_execution_truth_projection(
    truth: Any, *, goal_ids: set[str],
) -> dict[str, Any]:
    """Project Runtime execution facts without resembling a Planner output DTO.

    ``trusted_execution_outcome`` is Host-owned evidence state. Its historical shape
    contains names such as ``goal_outcomes`` and ``planned_satisfaction`` that closely
    resemble older Planner envelopes and can become an accidental few-shot template.
    Re-entry needs the facts, not that representation. Rename and narrow the surface so
    the model receives terminal/retryability truth while the current response schema
    remains the only output shape in the transaction.
    """

    if not isinstance(truth, dict):
        return {}
    scoped = {str(item).strip() for item in goal_ids if str(item).strip()}

    evidence_facts: list[dict[str, Any]] = []
    for item in truth.get("evidence") or []:
        if not isinstance(item, dict):
            continue
        item_goal_ids = [
            str(goal_id).strip()
            for goal_id in item.get("source_goal_ids") or []
            if str(goal_id).strip()
        ]
        if scoped and not scoped.intersection(item_goal_ids):
            continue
        row: dict[str, Any] = {
            "evidence_ref": item.get("evidence_id"),
            "capability_ref": item.get("capability_id"),
            "goal_refs": item_goal_ids,
            "execution_state": item.get("status"),
            "observation_state": item.get("observation_status"),
        }
        retryability = item.get("provider_retryability")
        if isinstance(retryability, dict) and retryability:
            row["provider_retryability"] = copy.deepcopy(retryability)
        reason_code = str(item.get("reason_code") or "").strip()
        if reason_code:
            row["reason_code"] = reason_code
        evidence_facts.append({
            key: value for key, value in row.items()
            if value not in (None, "", [], {})
        })

    goal_execution_facts: list[dict[str, Any]] = []
    for item in truth.get("goal_outcomes") or []:
        if not isinstance(item, dict):
            continue
        goal_id = str(item.get("goal_id") or "").strip()
        if not goal_id or (scoped and goal_id not in scoped):
            continue
        row: dict[str, Any] = {
            "goal_ref": goal_id,
            "execution_state": item.get("status"),
            "evidence_refs": [
                str(evidence_id).strip()
                for evidence_id in item.get("evidence_ids") or []
                if str(evidence_id).strip()
            ],
            "runtime_continuation_required": bool(
                item.get("requires_planner_continuation")
            ),
        }
        qualification = item.get("completion_qualification")
        if isinstance(qualification, dict):
            gate: dict[str, Any] = {
                "required": bool(qualification.get("required")),
                "established": bool(qualification.get("established")),
            }
            qualification_evidence = [
                str(entry.get("evidence_id") or "").strip()
                for entry in qualification.get("qualifications") or []
                if isinstance(entry, dict)
                and str(entry.get("evidence_id") or "").strip()
            ]
            if qualification_evidence:
                gate["evidence_refs"] = qualification_evidence
            row["completion_gate"] = gate
        reason_codes = [
            str(code).strip()
            for code in item.get("reason_codes") or []
            if str(code).strip()
        ]
        if reason_codes:
            row["reason_codes"] = reason_codes
        goal_execution_facts.append({
            key: value for key, value in row.items()
            if value not in (None, "", [], {})
        })

    return {
        "execution_outcome_ref": truth.get("outcome_id"),
        "aggregate_execution_state": truth.get("aggregate_status"),
        "goal_execution_facts": goal_execution_facts,
        "evidence_facts": evidence_facts,
    }


def _canonical_work_prompt(
    request: CognitiveWorkRequest, capabilities: list[dict[str, Any]], *,
    goal_context: PlannerGoalContext | None = None,
    include_capability_catalog: bool = True, minimum_goal_satisfaction: float = 0.75,
) -> str:
    """Project complete Work facts once; SC receives its own interaction context."""
    context = request.context
    goals = goal_context or planner_goal_context(context, reentry_scope=request.planner_reentry_scope)
    scope = list(goals.expected_goal_ids)
    catalog_label = "Executable common capability catalog JSON"
    catalog = capabilities
    sections = [
        "Owner-approved Chromie identity JSON:\n" + bounded_identity_json(context) + "\n\n",
        "Owner-approved Personality Expression JSON:\n" + bounded_personality_json(context) + "\n\n",
        "Owner-approved Stable Mind worldview/values JSON:\n" + bounded_stable_mind_json(context, max_chars=PLANNER_STABLE_MIND_MAX_CHARS) + "\n\n",
        IDENTITY_SEMANTIC_CONTRACT, PERSONALITY_SEMANTIC_CONTRACT, STABLE_MIND_SEMANTIC_CONTRACT,
        EXPLICIT_NUMERIC_ARGUMENT_GROUNDING_PROMPT,
        agent_skill_prompt_section(context, agent_role="fast_planner"),
        trusted_target_evidence_prompt_section(context),
    ]
    if include_capability_catalog:
        sections.append(catalog_label + ":\n" + json.dumps(catalog, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n\n")
    projections = {
        "Goal association": goal_association_prompt_projection(context, goal_ids=scope if request.planner_reentry_scope else None),
        "Scoped canonical Goals": list(goals.authoritative_goals),
        "Original Responsibilities": [item.model_dump(mode="json") for item in request.responsibilities],
        "UMI semantic uncertainty": [
            item.model_dump(mode="json") for item in request.meaning_uncertainties
        ],
        "Re-entry scope": request.planner_reentry_scope.model_dump(mode="json") if request.planner_reentry_scope else None,
        "Prior dialogue": recent_dialogue_prompt_projection(request.history),
        "language": request.language,
        "minimum_goal_satisfaction": minimum_goal_satisfaction,
        "Evidence-bound delivered dialogue": evidence_bound_dialogue(context, fallback_history=request.history),
        "Situation": situation_prompt_projection(context),
        "Future readiness": dict(goals.future_goal_times),
    }
    # Preserve required Work context, including accumulated execution evidence.
    # The transport admits the complete prompt against the configured model
    # context budget; independent character quotas reject valid re-entry inputs.
    required_sections = (
        ("trusted_terminal_evidence", "Host-bound terminal Evidence JSON"),
        ("canonical_plan_resolution", "Authoritative source Plan JSON for exact re-entry correlation"),
        ("trusted_execution_outcome", "Trusted execution outcome truth JSON (mechanical status/qualification only; Planner owns meaning)"),
        ("planner_reentry_expectations", "Prior Planner-authored step expectations JSON (prospective hypotheses, never Evidence)"),
        ("trusted_goal_cancellation_evidence", "Host-bound Goal cancellation Evidence JSON"),
        ("active_task_snapshots", "Active and recoverable task bindings JSON"),
        ("existing_work_activities", "Existing retained or provisional Runtime Activities JSON"),
        ("interaction_context", "Goal-scoped Interaction Context JSON"),
        ("verified_tool_memory_index", "Verified tool-memory index JSON (provenance and bound arguments only; no result contents)"),
    )
    for key, label in required_sections:
        if key in context:
            value = context[key]
            if key == "canonical_plan_resolution" and request.planner_reentry_scope:
                label = (
                    "Historical source Work correlation JSON "
                    "(provenance only; never copy its envelope into current output)"
                )
                value = planner_reentry_source_work_projection(
                    value, goal_ids=set(request.planner_reentry_scope.goal_ids),
                )
            elif key == "trusted_execution_outcome" and request.planner_reentry_scope:
                label = (
                    "Trusted execution fact rows JSON "
                    "(input facts only; never an output template)"
                )
                value = planner_reentry_execution_truth_projection(
                    value, goal_ids=set(request.planner_reentry_scope.goal_ids),
                )
            elif key == "interaction_context":
                value = planner_interaction_context_projection(value)
            sections.append("\n" + label + ":\n" + required_json(
                value, None, label=label,
            ) + "\n")
    if context.get("active_goal_snapshots"):
        sections.append("\nActive goals JSON:\n" + required_json(
            context["active_goal_snapshots"], None, label="Active goals",
        ) + "\n")
    projections.update({key: context.get(key) for key in (
        "result_evidence_reentry", "planner_cancellation_capability_facts",
        "provisional_safe_work",
    )})
    sections.append("Trusted Work planning facts JSON:\n" + required_json(
        projections, None, label="Planner complete Work facts",
    ))
    if request.planner_reentry_scope:
        sections.append(
            "\nPLANNER RE-ENTRY CONTRACT:\n"
            "This is a new bounded Planner decision over current trusted state, not a replay "
            "or repair of the historical source Plan. The historical source Work projection "
            "exists only to correlate completed/recoverable Activities with Evidence. Never "
            "copy its CanonicalPlan envelope or any historical Runtime/result envelope into "
            "the current result. Execution fact rows are input evidence, not a DTO example; "
            "never rename/copy them back into goal_outcomes, satisfaction, respond, or steps. "
            "Return "
            "only the current flat Work DTO required by the decoder. Never replay a completed "
            "Activity merely to report its result. When trusted terminal Evidence is sufficient "
            "for an information Goal, establish a respond outcome with zero steps; Social "
            "Cognition will author the actual words from the supplied Evidence. If Evidence is "
            "insufficient, plan only genuinely new Work or expose the real remaining gap.\n"
        )

    sections.append(
        "\n" + PLANNER_WORK_AUTHORITY_PROMPT +
        "Capability library index JSON:\n" + required_json(context.get("capability_index", []), None, label="Capability index") +
        "Loaded capability details JSON:\n" + json.dumps(context.get("capability_details_loaded", [])) +
        "\nTrusted admitted clock JSON:\n" + json.dumps(
            request.turn_envelope.received_at.isoformat()
            if request.turn_envelope is not None
            else (context.get("user_turn_envelope") or {}).get("received_at")
        ) +
        "Retained typed Goal constraints stay authoritative; fresh UMI supplies complete natural-language WHAT. "
        "Ordinary language generation, creative/social responses and answers grounded in "
        "supplied context use respond with no Capability: SC will compose the actual words. "
        "This does not require prewritten response content or a speech Capability. Never "
        "invent a placeholder physical step for a communication Goal. "
        "Plan HOW from current grounded cognition, not from the user turn alone. Treat Active Memory, "
        "current Situation/Perception Evidence, trusted tool Evidence, and qualified read-only "
        "Capabilities as evidence sources. When a material planning decision depends on unknown or stale "
        "world state, first use already activated relevant Memory when it is sufficient; otherwise schedule "
        "a qualified information/perception acquisition step and continue planning from its trusted Evidence. "
        "Remembered state is a prior, not proof that the physical world is unchanged. Do not hide a high-level "
        "epistemic dependency inside a later effect Capability merely because that provider can re-perceive "
        "during closed-loop execution: execution-time perception verifies and controls an already grounded "
        "target; it does not replace Chromie's cognitive choice of what/where to act. "
        "Absent fresh facts require an exact information-acquisition Capability or an unresolved disposition. "
        "A verified tool-memory "
        "index contains provenance and arguments, not answers: retrieve only an exact fresh "
        "match of every material binding before treating its contents as Evidence. Never answer "
        "from another task's result. Physical or durable effects, media playback and provider-backed "
        "vocal performance require the qualified Capability; prose and social gestures cannot "
        "satisfy them. Preserve exact advertised semantic scope, resource contracts, input schema, "
        "effect class, lifecycle operation and target provenance. Singing requires a provider "
        "advertising that mode; playing a recording is not singing. No raw motor fields, new "
        "Capabilities, chromie.speak transport steps, or model-authored stop/emergency controls. "
        "Requested gestures are task Work; optional expression belongs to SC.\n"
        "For every scoped Goal, author exactly one keyed goal_outcome. execute references every "
        "and only its owned step_ids with complete coverage. respond establishes that the scoped "
        "communication can fulfill its obligation from supplied context/Evidence, with zero steps. "
        "It provides no words and no delivery claim. clarify records the actual unresolved input "
        "need after considering authoritative context, schema defaults and qualified acquisition. "
        "A missing provider or unsupported output mode is unavailable, not an input gap "
        "that the user can repair by selecting content. SC asks a genuine input question; "
        "do not write that question in rationale. unavailable/refused retain "
        "the unmet requirement and its grounded limitation. Compute top-level disposition from "
        "the set of current per-Goal dispositions: if the set has one value, use that value; "
        "use mixed only when the set has multiple distinct values. Goal count, multiple "
        "completed actions and earlier Work do not make current identical outcomes mixed. "
        "This aggregate never changes a per-Goal judgment or drops an independent sibling. "
        "An input gap does not erase an independent answer obligation. No field authorizes user "
        "consent. Set user_confirmation_required=true for provider-gated Work or a material "
        "safe_adjustment/alternative; explain that material change as a planning fact, not a "
        "user-facing utterance. Non-executable dispositions keep plan_relation=exact and "
        "user_confirmation_required=false. Proposed, scheduled and running Work are not completed effects.\n"
        "Omit optional IDs when absent; never use literal strings such as none/null as "
        "reuse_activity_id or an invented reference. "
        "parameter_resolutions may be empty when Host can derive exact user-supplied "
        "provenance from the step and its owning Goal. If authoring a resolved parameter "
        "record, include its concrete value; unresolved ask_user records have no value.\n"
        "Include precedes_step_ids and follows_step_ids on every respond outcome; empty means no "
        "ordering obligation. precedes_step_ids lists Work that must wait until this communication "
        "finishes; follows_step_ids lists Work that must finish before this communication. A response "
        "following an action belongs in follows_step_ids, never precedes_step_ids. "
        "For an ordered communication outcome, name exact precedes_step_ids and follows_step_ids "
        "of the sibling Work it must precede or follow. These are ordering obligations, not "
        "execution steps or utterances. Omit both lists only when no such order is required. "
        "Preserve source Goal IDs on each step and do not borrow sibling bindings. Preserve "
        "before/after/parallel_with requirements. An answer after task Work requires follows_step_ids "
        "on that respond outcome, even though its own step_ids is empty. Every step_id occurs "
        "exactly once in steps; never repeat the same step object for a communication outcome. "
        "Construct steps as the union of the per-Goal step_ids you chose, with one object "
        "per distinct ID. A respond outcome contributes no object to steps. Check this "
        "accounting as part of your primary construction, not an extra review call. "
        "A fully adequate outcome has no unmet_goal_ids or unmet_requirements. "
        "Express order and concurrency as WorkDAG dependencies: each step lists depends_on, the "
        "step_ids of earlier steps (or completed retained Work) that must finish before it "
        "starts. Requested sequence or a needed result is a dependency; requested simultaneity "
        "means no dependency. Runtime starts independent steps together when their resources "
        "allow and otherwise in steps order. Repetitions "
        "use an advertised count argument rather than duplicated steps. Retained Work stays "
        "unchanged unless you explicitly select its exact reuse_activity_id or cancel_activity_ids. "
        "Never both cancel and reuse the same Activity. Do not replay completed Work.\n"
        "Satisfaction measures prospective Goal fulfillment if this Work and required communication "
        "succeed, not confidence, refusal quality or observed completion. Use 0=unsatisfied, "
        "0.01-0.749999=partial, 0.75-0.949999=substantial, 0.95-1=exact. Author satisfaction only "
        "inside each goal_outcome and keep each per-Goal assessment local to its own Goal; there is "
        "no Plan-level satisfaction field, Host derives that aggregate from your per-Goal judgments "
        "(lowest score, worst status, every unmet Goal conserved). Pending execution alone "
        "does not reduce adequacy. Complete coverage is complete accounting, not whole-Goal success. "
        "For acquire_information, name a falsifiable expected_outcome and retain deferred requirements "
        "as unmet; do not mix a prerequisite read with that Goal's still-ungrounded effect. Acquisition "
        "completion leaves the Goal open. Use exact qualified Evidence on re-entry to plan the next "
        "branch or establish a result communication need. Missing, failed, stale or unrelated "
        "Evidence establishes neither successful effect nor a conditional branch.\n"
        "Re-entry scope is exact: the original turn and source Plan are historical provenance, "
        "not permission to reopen excluded siblings. Prior expected_outcome is a hypothesis, not "
        "Evidence. Preserve epistemic strength and qualification in all decisions and rationales. "
        "Only the exact recoverable Runtime binding plus explicit retryable provider outcome may "
        "justify retrying failed Work; nonretryable does not itself mean unsafe. Cancellation "
        "attempts, resource release and speech completion are not physical stop Evidence.\n"
        "Planner owns new scheduling interpretation. For new future readiness, time_conditions "
        "must cite the exact owned time phrase in source_quote and realize due_at_ms. An exact "
        "ISO timestamp must retain its timezone and instant; relative time requires the supplied "
        "Gateway received_at clock. Missing timezone/clock is a real input gap. For retained "
        "ready_at, copy its exact typed due_at_ms. While not yet due, "
        "respond with no current Goal-owned steps and retain its future requirement as unmet; "
        "a timer cannot postpone an already executable step. Never parse deadlines into fake "
        "capabilities or put executable scheduling in prose.\n"
        + (
            "Compose at most four executable steps per Goal. When no supplied Capability can "
            "realize a Goal's HOW, or it needs more than four steps, choose unavailable for that "
            "Goal: no steps for it, an explicit unresolved need naming what is missing, and it "
            "stays unmet. Sibling Goals keep their own outcomes; the top disposition is then "
            "mixed and top coverage stays complete, because every Goal is accounted for. "
            "Existing Capabilities remain present when composition is the gap; do "
            "not call them missing. This is the one Planner decision; nothing re-plans it. "
            "Do not mix execute and clarify in a terminal canonical result.\n"
        )
        + "Return only the closed Work DTO required by the decoder. Host supplies Plan identity, "
        "tier, exact Goal IDs and communication-need identities after validation.\n\n"
        + immutable_source_turn_prompt(request)
        + "\nFINAL CANONICAL GOALS JSON:\n"
        + required_json(list(goals.authoritative_goals), None, label="Planner exact final Goal scope")
    )
    sections.append(future_readiness_contract(goals))
    sections.append(cancellation_reporting_contract(context, goals.cancellation_reentry_goal_ids))
    sections.append("\n" + _COMPLETE_PLAN_NEED_PROMPT)
    return "".join(sections)



def fast_evidence_reentry_goal_projection(
    goals: list[dict[str, Any]] | tuple[dict[str, Any], ...],
) -> list[dict[str, Any]]:
    """Project only canonical WHAT needed for a post-execution decision."""

    projected: list[dict[str, Any]] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        metadata = goal.get("metadata") if isinstance(goal.get("metadata"), dict) else {}
        item = {
            "goal_id": goal.get("goal_id"),
            "description": goal.get("description"),
            "success_criteria": goal.get("success_criteria"),
            "bindings": (goal.get("object") or {}).get("bindings")
            if isinstance(goal.get("object"), dict)
            else None,
            "constraints": goal.get("constraints"),
            "resource_responsibility": goal.get("resource_responsibility"),
            "output_mode": metadata.get("output_mode"),
            "body_effect_families": metadata.get("body_effect_families"),
        }
        projected.append({
            key: value for key, value in item.items()
            if value not in (None, "", [], {})
        })
    return projected


def fast_evidence_reentry_evidence_projection(
    context: dict[str, Any], *, evidence_refs: set[str], goal_ids: set[str],
) -> list[dict[str, Any]]:
    """Keep fresh trusted observations verbatim enough for Planner judgment."""

    rows: list[dict[str, Any]] = []
    for item in context.get("trusted_terminal_evidence") or []:
        if not isinstance(item, dict):
            continue
        evidence_id = str(item.get("evidence_id") or "").strip()
        if evidence_id not in evidence_refs:
            continue
        source_goal_ids = [
            str(goal_id).strip()
            for goal_id in item.get("source_goal_ids") or []
            if str(goal_id).strip()
        ]
        if goal_ids and source_goal_ids and not goal_ids.intersection(source_goal_ids):
            continue
        row = {
            "evidence_ref": evidence_id,
            "capability_ref": item.get("tool_id") or item.get("capability_id"),
            "status": item.get("status"),
            "goal_refs": source_goal_ids,
            "data": copy.deepcopy(item.get("data")),
            "reason_code": item.get("reason_code"),
        }
        rows.append({
            key: value for key, value in row.items()
            if value not in (None, "", [], {})
        })
    return rows


def fast_evidence_reentry_prompt(
    request: CognitiveWorkRequest,
    capabilities: list[dict[str, Any]],
    *,
    goal_context: PlannerGoalContext,
    allow_new_work: bool,
) -> LayeredPrompt:
    """Minimal post-execution Planner prompt, deliberately unlike Plan DTOs."""

    if request.planner_reentry_scope is None:
        raise ValueError("evidence re-entry prompt requires typed re-entry scope")
    context = request.context if isinstance(request.context, dict) else {}
    scope = request.planner_reentry_scope
    goal_ids = set(scope.goal_ids)
    evidence_refs = set(scope.evidence_refs)
    score_bands = "; ".join(
        f"{status}={minimum:g}..{maximum:g}"
        for status, (minimum, maximum) in GOAL_SATISFACTION_SCORE_BANDS.items()
    )
    contract = (
        "You are Chromie's Fast Planner handling a trusted post-execution Evidence re-entry. "
        "There is no new user meaning and no new Goal Association decision. Decide only what "
        "the already-owned scoped Goals need next after the supplied Runtime/Evidence facts. "
        "Return exactly the FastPlannerEvidenceReentryOutput decoder shape. This contract is "
        "intentionally different from CanonicalPlan and PlannerModelOutput: never emit "
        "goal_outcomes, steps, disposition, coverage, unmet_goal_ids, unmet_requirements, "
        "response_text, or any historical envelope key at the top level. For every scoped Goal "
        "emit exactly one goal_decisions item. next_action=respond means fresh trusted Evidence "
        "is sufficient and no new Work is needed; cite the exact evidence_refs and put nothing "
        "in new_work for that Goal. next_action=execute means genuinely new Work is required; "
        "author it only in new_work and never replay a completed source Activity. The source "
        "Work's deferred_steps are effects held for this decision: author one in new_work only "
        "when the Evidence settles its condition in favour, otherwise decide without it; each new_work "
        "step lists depends_on, the earlier new_work steps or completed Work (its step_id or evidence_ref) it must wait for "
        "(none means it may start with the others). clarify is "
        "only for a real user-resolvable blocker, named in unresolved_needs as a short fact the "
        "person can supply (for example \"where the remote is\"), never wording or a diagnosis; "
        "unavailable is a terminal limitation, also when a provider failed or did not answer; refusing is "
        "Value Judgment's decision, never a next_action. "
        "SC owns all user-facing wording. "
        "satisfaction_score/status assess how fully the selected next action covers the Goal "
        "once it succeeds, not the Goal's current state: performing the deferred step its "
        "condition calls for, or answering truthfully that the condition does not hold, covers "
        "it fully; "
        f"the score must lie in the selected status band: {score_bands}. "
        "pending execution alone does not lower prospective adequacy. Preserve uncertainty and "
        "epistemic strength from Evidence. Historical source Work and execution facts are input "
        "provenance only, never examples of the output shape. plan_relation normally stays exact; "
        "safe_adjustment/alternative requires confirmation and executable new Work."
    )
    source_work = context.get("canonical_plan_resolution") or {}
    facts = {
        "reentry_scope": scope.model_dump(mode="json"),
        "canonical_goals": fast_evidence_reentry_goal_projection(
            list(goal_context.authoritative_goals)
        ),
        "responsibilities": [
            {
                "local_ref": item.local_ref,
                "outcome": item.outcome,
                "bindings": copy.deepcopy(item.bindings),
            }
            for item in request.responsibilities
        ],
        "fresh_evidence": fast_evidence_reentry_evidence_projection(
            context, evidence_refs=evidence_refs, goal_ids=goal_ids,
        ),
        "source_work_provenance": planner_reentry_source_work_projection(
            source_work, goal_ids=goal_ids,
        ),
        "execution_facts": planner_reentry_execution_truth_projection(
            context.get("trusted_execution_outcome"), goal_ids=goal_ids,
        ),
        "available_new_work_capabilities": (
            fast_advance_semantic_capability_projection(capabilities)
            if allow_new_work else []
        ),
        "original_user_text": request.original_user_text,
    }
    rendered = (
        contract
        + "\n\n" + agent_skill_prompt_section(context, agent_role="fast_planner")
        + "Trusted post-execution facts JSON:\n"
        + required_json(facts, None, label="Planner Evidence re-entry facts")
    )
    return LayeredPrompt.promote(rendered, operating_contract=(contract,))


def fast_evidence_reentry_system_prompt() -> str:
    return (
        "You are Chromie's Fast Planner at the post-execution Evidence boundary. "
        "Judge only the next Work state for the exact scoped Goals. Fresh trusted Evidence is "
        "fact; historical Plan/Runtime objects are provenance, not output templates. Return only "
        "FastPlannerEvidenceReentryOutput JSON. Do not write user-facing language."
    )


def fast_plan_prompt(
    request: CognitiveWorkRequest, capabilities: list[dict[str, Any]], *,
    response_schema: dict[str, Any], goal_context: PlannerGoalContext | None = None,
) -> str:
    return _canonical_work_prompt(request, capabilities, goal_context=goal_context)


_EXTERNAL_EFFECTS = (
    "\nOnly positive instructions to act count. Test the endpoint, not the verb. "
    "No provider for moving to a person or place? Return unavailable, with no activity. "
    "A fixed walk cannot reach a named destination. Object delivery requires an actual object. "
    "A delivery cannot pour or prepare it. A head shake is side-to-side, a nod is vertical. "
    "If just part of a combined effect is possible, plan_relation=alternative, "
    "propose only feasible Work for confirmation and explain the limitation. "
    "Keep independent answers as answers."
)

_EVIDENCE_AND_SPEECH = (
    "\nWhen the requested answer requires a fresh fact, the read carries that question in "
    "deferred_requirement. No answer before or alongside the read. A separately requested report "
    "on an effect takes complete_response after that effect with timing=ordered_with_work. "
    "Its wording must wait for actual Evidence. Never put a response ID into depends_on. "
    "Between distinct outcomes, a later action may "
    "depend on the earlier read. Only an effect conditional on its own read is deferred."
)

_COUNT_PLANNED_EFFECTS = (
    "\nA prohibition requires no ability. An open request for help leaves the choice of remedy "
    "open. Offer options with ability_needs=[] unless the user chose a result. "
    "A read includes the answer it enables. Use complete_response beside Work only for "
    "separately requested words. A completion report comes LAST with timing=ordered_with_work.\n"
    "先拆分这项委托的全部效果，再判断哪些做得到。说话能讲故事，不能代替表演或身体动作。"
    "组合动作中做不到的能力也必须列入 ability_needs，标明 fits=false。"
    "部分可行时用 alternative，只安排可行的动作，说明限制和征求同意不占活动名额。"
    "在 reason_summary 里按顺序列出实际活动，再照实填写 activity_count。"
    "一个动作加应要求的事后汇报：activity_count=2，先动作，后 complete_response。"
    "只能做其中一个动作，另一个无法实现：保留两项能力需求，activity_count=1，只写可行的动作。"
    "同时做的动作要一起开始，各自的 depends_on 都是 []，只有必须等前一个做完才能开始的动作才依赖它。"
    "\n先在 reason_summary 开头写出活动顺序和总数，动作之后还要通知对方时，通知单独算一个 complete_response。"
    "\n构造 ability_needs 时，只列用户选定、需要外部能力去完成的正面效果。以下三类都不列入："
    "\n• 不能做什么的约束，遵守即可。"
    "\n• 直接说得出的话，如问候、叙述、幽默、说明、汇报。用 complete_response 传达，"
    "和动作都被要求时两者都要安排。话在动作后说，放在末尾，timing=ordered_with_work。"
    "\n• 对方只说处境、笼统求助而未选定的解决方法，先用 complete_response 提供选项。"
    "请求到手的具体结果或接受了上次建议才开始相应工作。"
    "\n普通说话和身体动作可以组合为 exact。表演、音乐等超出普通说话的效果仍要核查能力，不能用说话替代。"
    "\n请先去掉所有禁止项，只为剩余的动作查能力。没有指定结果的求助先提供选项，不擅自选择或执行。"
    "用 reason_summary 记录活动顺序及总数。被要求的普通话语必须各自落实在 complete_response。"
    "要求动作同时进行时，各活动独立，depends_on=[]。"
)

_ACTION_SCOPE = (
    "\nDecide ability_needs from the outcome the person is asking for now. "
    "A question ABOUT an action asks for an answer. A request FOR an action calls for planning that effect. Runtime checks permission separately. "
    "Example: 'Could you reach a high shelf on your own or would someone need to help?' "
    "→ ability_needs=[], plan_relation=exact, decision=answer. Never try the movement. "
    "结合前面的交谈，分清对方是在问你能否做到、说明条件、说自己要做什么，还是请你去做。"
    "一般建议、推理计算、创作、安慰、介绍能力、回忆或确认听懂了：直接回答，ability_needs=[]。"
    "记录个人事实的提议由入口处理，不要假装已经写入。"
)


_ASSIGNED_EFFECTS = (
    "\nFor each assigned outcome, what would remain undone after giving a complete spoken answer? "
    "Use history to ground the current reply within that outcome. A requested or accepted effect "
    "belongs in ability_needs even when the reply is brief. An observation can locate a target "
    "or answer a question. It cannot perform the effect or grant permission. "
    "A need with no remedy selected leaves the choice open. Social Cognition can offer options. "
    "When the person asks for a specific result and leaves the means to you, choose within that scope. "
    "Do not schedule an option merely suggested, visible, declined or withdrawn."
)


_COUNT_AFTER_ACTIVITIES = (
    "Write the actual activities first. Close the array when the assigned effect is achieved. "
    "Then report activity_count as the number of entries in that array."
)


def _streaming_assignment_prompt(
    request: CognitiveWorkRequest, responsibilities: list[CognitiveResponsibilityProposal],
    *, can_speak: bool, has_loaded_capabilities: bool,
) -> str:
    """Present the scoped exchange before any provider or library descriptions."""
    delivery: dict[str, Any] = {}
    if can_speak:
        delivery["complete_response"] = {"effects": ["speech"], "ability_needs": []}
    if has_loaded_capabilities:
        delivery["capability"] = "Perform external Work. List only the external ability in ability_needs."
    # Keep the exchange together, regardless of loaded providers or citable facts.
    # The full immutable turn above remains available for longer inputs.
    task: dict[str, Any] = {
        "available_delivery": delivery,
        "history": recent_dialogue_prompt_projection(request.history),
    }
    if len(request.original_user_text) <= 2048:
        task["original_user_text"] = request.original_user_text
    task["assigned_outcomes"] = [{"ref": item.local_ref, "outcome": item.outcome} for item in responsibilities]
    exchange = immutable_source_turn_prompt(request, what_authority="UMI Responsibilities")
    exchange += "\n" + json.dumps(task, ensure_ascii=False, separators=(",", ":"))
    if not can_speak:
        return exchange + (
            "\nSpeech is switched off for this turn. Silence itself requires no Activity. "
            "Preserve separately requested nonverbal effects. A visible or suggested option "
            "does not authorize an action. Count only requested or accepted effects."
        )
    return exchange + _ASSIGNED_EFFECTS + _ACTION_SCOPE + (
        "\nUse decision=answer when words alone fulfill the whole outcome. Ordinary spoken content "
        "uses complete_response and zero external abilities. A requested gesture can itself answer. "
        "Represent it as body Work. Count speech only for distinct requested spoken content. "
        "Determine the order of all assigned effects and answers before choosing providers."
    ) + _EVIDENCE_AND_SPEECH


def fast_advance_layered_prompt(
    request: CognitiveWorkRequest, *, responsibilities: list[CognitiveResponsibilityProposal],
    capabilities: list[dict[str, Any]], response_schema: dict[str, Any] | None = None,
    fact_sources: PlannerFactSources | None = None, retained_need_texts: list[str] | None = None,
) -> LayeredPrompt:
    context = request.context if isinstance(request.context, dict) else {}
    # Source guidance only where it can apply: the output-mode-qualified catalog has a
    # provider-owned source; the Situation part only when something is observed now.
    provider_sources = any(provider_resolves_required_source(item, "source") for item in capabilities)
    observed_sources = provider_sources and bool(situation_source_observations(context))
    perceived_answers = bool(situation_source_observations(context))
    contract = PLANNER_WORK_AUTHORITY_PROMPT + (
        "UMI owns WHAT. This Fast invocation decides Work over exact Responsibility refs while "
        "GA independently binds canonical Goals. The responsibilities array below is the complete "
        "task scope of THIS invocation; it may contain only part of the original turn. Use the "
        "immutable source, history and identity to ground HOW, not to add tasks absent from that "
        "array. SC independently handles interaction outside this task scope. Historical dialogue "
        "and prior-turn delivered speech are context only: they can never satisfy a newly admitted "
        "current-turn Responsibility. A repeated current request is a fresh obligation unless the "
        "current canonical state itself proves otherwise; for ordinary speech, plan the current "
        "complete_response again rather than treating similar words from an older turn as completion. "
        "Only current-turn delivery state may suppress duplicate current-turn Work. For each Activity, "
        "identify the listed outcome it realizes or the necessary prerequisite it supplies; explain "
        "that connection in reason_summary. A valid Responsibility ref alone does not justify an "
        "unrelated Activity. Once those outcomes have their required Work, end the Activities list. "
        "Produce one complete Work DTO. No presentation wording or decoration. A Capability whose "
        "declared behavior_domains contain social_attention is task Work when it realizes "
        "an explicitly requested effect within the complete Responsibility, including a compound "
        "outcome. Domains do not require separate Responsibilities. Never append an Activity as "
        "acknowledgement, politeness, personality, naturalness, presence or decoration, even beside "
        "requested Work. Never append a hold, idle or settling posture after a requested motion: "
        "each motion already ends in a stable stance. SC owns optional social expression. "
        "Use role=capability for direct executable task Work: activity_id, exact capability_id, "
        "args, source_responsibility_refs and depends_on. Use role=complete_response only for a "
        "language response. Use role=clarification only when a required input is actually missing; "
        "if no input is missing, create capability Work, never an empty clarification. Each "
        "activity_id is unique. List each Responsibility once in covered_responsibility_refs; "
        "several necessary Activities may share that ref to realize its complete outcome. When one Activity "
        "establishes what several Responsibilities ask, list each of them in its source_responsibility_refs. "
        "If information is missing and a provider can establish it, author the matching read once, with the "
        "outstanding result in deferred_requirement. If the supplied material already establishes the answer, "
        "plan its delivery from that material. Social Cognition owns the wording. "
        "One requested effect or read is one Activity, never written twice. "
        "The top disposition is "
        "execute for capability-only Work, respond for response-only Work, clarify for input-only "
        "needs, mixed when distinct Responsibilities require different roles, or unavailable. "
        "Choose the proposed scope, then decide every Responsibility in responsibility_decisions: work, answer, clarify, or "
        "unavailable. Choose unavailable only for a Responsibility that no loaded or library "
        "Capability can realize now; name there the ability Chromie lacks for it, the same way you "
        "state an unmet ability need, and give it no Activities. What is missing is an ability, never wording. "
        "Every other decision is realized by that Responsibility's own "
        "Activities; defaults or assumptions are never a limitation. Ordinary speech (a joke, "
        "chat, an answer, a message) needs no Capability: answer it, even when the true answer "
        "is that Chromie does not know or cannot do it. A requested value outside a Capability's "
        "declared bounds means that Capability cannot realize it: never round or clamp it into "
        "range; choose another Capability or decide unavailable with the bound as what is missing. "
        "complete_response establishes a context-grounded speech obligation, never delivered speech; "
        "include its rationale: which Responsibility it answers and from which facts, never the words to say or "
        "what Chromie is. clarification supplies typed information_gaps, never wording. "
        "Every information-acquisition Activity must state deferred_requirement: the remaining requested result, including any answer or dependent effect, to be established from its Evidence. Reading alone never silently completes that result. Ordinary requested speech admits complete_response; a compound Responsibility may include it alongside Capability Work only when the source Responsibility itself explicitly contains a communicative result. Never drop a requested communicative result or replace it with a bodily gesture. Never add complete_response just to acknowledge, confirm, narrate or announce a physical Work sequence; SC decides that interaction independently. Information acquisition, "
        "physical/durable effects, vocal performance and media need their qualified providers. "
        "Do not confuse the person's intended activity with an action of Chromie's. "
        "Match each whole requested outcome against Capability semantic_scope, effects and "
        "resource_contract. Exact Work realizes the whole outcome with valid arguments. "
        "When only a useful subset fits, offer that subset as an alternative awaiting consent. "
        "A prerequisite is not fulfillment. When an action depends on information that must be "
        "acquired first (for example act only if rain is forecast), plan that "
        "acquire_information Work, put the decision its result settles in "
        "deferred_requirement (facts, never wording), and include the dependent action with "
        "deferred=true and depends_on that read: Runtime holds it and the trusted result "
        "re-enters to decide it. Every other effect has deferred=false. If several steps are needed "
        "compose them within the four-step budget or report unavailable before dispatch; "
        "never mark a partial first action as complete or leave intended later Work only in reason_summary. "
        "Preserve every numeric and named binding through declared argument_realization; "
        "repetition requires a supported count argument. A required non-numeric string may "
        "copy a literal in both its owning outcome and original input without a duplicate "
        "binding; never borrow sibling values or contradict bindings. Realize the complete "
        "query scope into provider date/period without changing meaning. Never invent an argument, "
        "target or low-level control. Target references require exact trusted target Evidence. "
        "Fresh information without Evidence requires an exact acquisition Capability, not asking "
        "the user for the result. A Capability Activity's step_purpose follows its provider's "
        "resource_contract, not its position in the Plan. Use acquire_information only for a "
        "provider declared to acquire information or to acquire a resource for "
        "planner_communicative_activity delivery (Planner establishes the answer Need, "
        "Social Cognition authors wording, Host verifies playback). Include expected_outcome describing the required "
        "Evidence. Other physical or state-changing Activities use achieve_effect, including "
        "intermediate prerequisites. Their completion fulfills only their own effect, not the "
        "whole Responsibility. Do not add a second lookup/read "
        "Capability as a surrogate for reporting its result. Acquisition completion is staged Work, "
        "not whole-Responsibility completion; Evidence re-entry will decide the remaining answer or "
        "Work. An Activity you are authoring now has no result Evidence yet: "
        "never consume or retrieve that same-Work future result as verified memory. A verified-memory "
        "Activity may cite only an exact evidence_id/tool_id already supplied in "
        "verified_tool_memory_index; when that index is empty, verified-memory Work is unavailable. "
        "Generic speech and stop/emergency are not task Capabilities. "
        "Clarification requires a real user-resolvable blocker after considering authoritative "
        "context, observation/query, preference, schema defaults and safe bounded defaults. "
        "Respect each selected Capability's resource_contract.provider_owns. When the "
        "recipient is already bound and the provider owns perception, navigation and "
        "handover, do not ask the person for coordinates or internal route details "
        "that its input schema does not require. A request to clarify must concern a "
        "genuinely missing required human input, never provider-owned execution HOW. "
        "Each gap cites exact unresolved_meaning or execution_input Capability, required_for and "
        "resolution_sources_considered. Supplied bindings/defaults are not missing. "
        "Preserve every UMI unresolved item; independent siblings may proceed as mixed. "
        "Cover every source ref exactly and give each terminal Responsibility one outcome. "
        "Express Capability order and concurrency as WorkDAG dependencies: each Capability "
        "Activity lists depends_on, the activity_ids of earlier Capability Activities that must "
        "finish before it starts. Requested sequence (then, after, before/after relations) is a "
        "dependency; requested simultaneity (while, at the same time, parallel_with) means no "
        "dependency between those Activities. Runtime starts independent Activities together when "
        "their resources allow and otherwise in list order. Communication Needs use "
        "timing=ordered_with_work for their order relative to Work, or concurrent_with_work for overlap. Preserve requested speech "
        "order even though SC realizes it later. Execute only direct, fully grounded Work within "
        "four-step budget; when no loaded or library Capability can realize a Responsibility, "
        "decide it unavailable with what is missing and keep it unmet. No same-decision reviewer. "
        "Runtime retains authorization, confirmation, resource safety and delivery authority. "
        "Planning or satisfaction is prospective, never proof of execution or delivery."
    )
    facts = {
        "responsibilities": [
            {**item.model_dump(mode="json", exclude_defaults=True),
             "outcome_source_tokens": responsibility_outcome_source_tokens(item.local_ref, item.outcome)}
            for item in responsibilities
        ],
        "meaning_uncertainties": [
            item.model_dump(mode="json") for item in request.meaning_uncertainties
        ],
        "goal_continuity": fast_goal_continuity_projection(context),
        "context": {
            key: (
                planner_interaction_context_projection(context.get(key))
                if key == "interaction_context"
                else context.get(key)
            )
            for key in (
                "interaction_context", "existing_work_activities", "active_task_snapshots",
                "verified_tool_memory_index", "trusted_terminal_evidence", "result_evidence_reentry",
                "trusted_execution_outcome", "planner_reentry_expectations",
                "trusted_goal_cancellation_evidence",
            )
            if key in context
        },
        "language": request.language,
        "situation": situation_prompt_projection(context),
        "capabilities": fast_advance_streaming_capability_prompt_projection(
            capabilities, observed_sources=observed_sources,
        ),
        "capability_index": context.get("capability_index", []),
        "capability_details_loaded": context.get("capability_details_loaded", []),
    }
    speech_prohibited = user_turn_prohibits_speech(context.get("user_turn_envelope"))
    rendered = contract + "\n" + _streaming_assignment_prompt(
        request, responsibilities, can_speak=not speech_prohibited, has_loaded_capabilities=bool(capabilities),
    )
    if retained_need_texts is not None:
        rendered += (
            "\nExternal needs already established in order. Match them to the expanded contracts. "
            "Preserve these exact texts and their order:\n" + json.dumps(retained_need_texts, ensure_ascii=False)
        )
    if not speech_prohibited and fact_sources is not None and fact_sources.context_ids:
        rendered += "\nCite the matching supplied records for answers based on dialogue or memory."
    if fact_sources is not None and fact_sources.observation_ids:
        rendered += (
            "\nEvidence available for the current decision (quoted source records):\n"
            + json.dumps(fact_sources.descriptions, ensure_ascii=False)
            + "\nUse supporting_facts only as evidence of the fact being answered. "
            "A dialogue record "
            "supplies what the person actually said. An observation supplies only its stated property and "
            f"value. For an aggregate select every observation used. Use {NO_SUPPORTING_RECORD} for information from "
            "general knowledge, insufficient evidence or new provider work. Do not count reviewing "
            "supplied records as an external ability.\n"
        )
    rendered += (
        "\n" + role_memory_context(context, role="planner") + _EXTERNAL_EFFECTS
        + EXPLICIT_NUMERIC_ARGUMENT_GROUNDING_PROMPT
        + (PROVIDER_SOURCE_PROMPT if provider_sources else "")
        + (FAST_SITUATION_SOURCE_PROMPT if observed_sources else "")
        + (FAST_PERCEIVED_ANSWER_PROMPT if perceived_answers else "")
        + (UNRESOLVED_MEANING_PROMPT if request.meaning_uncertainties else "")
        + "\nOwner-approved Chromie identity JSON:\n" + bounded_identity_json(context)
        + "\nOwner-approved Personality Expression JSON:\n" + bounded_personality_json(context)
        + "\nOwner-approved Stable Mind JSON:\n" + bounded_stable_mind_json(context, max_chars=PLANNER_STABLE_MIND_MAX_CHARS)
        + "\n" + IDENTITY_SEMANTIC_CONTRACT + PERSONALITY_SEMANTIC_CONTRACT + STABLE_MIND_SEMANTIC_CONTRACT
        + agent_skill_prompt_section(context, agent_role="fast_planner")
        + trusted_target_evidence_prompt_section(context)
        + "\nTrusted source facts JSON:\n" + required_json(facts, None, label="Fast complete Work source facts")
        + "\n" + CAPABILITY_NEED_PROMPT
    )
    if capabilities:
        if speech_prohibited:
            rendered += (
                "\nAssigned outcomes (quoted JSON): "
                + json.dumps([item.outcome for item in responsibilities], ensure_ascii=False)
                + "\nCheck the requested endpoint against the actual provider effect. A fixed walk controls "
                "direction, speed or time. It cannot reach a person or destination. Without a matching "
                "provider, set fits=false and choose unavailable with activities=[]. Do not substitute a "
                "guessed movement.\n" + _COUNT_AFTER_ACTIVITIES
            )
        elif len(responsibilities) == 1:
            rendered += (
                "\nCurrent assignment (quoted outcome): "
                + json.dumps(responsibilities[0].outcome, ensure_ascii=False)
                + _COUNT_PLANNED_EFFECTS
            )
        else:
            # The constraint on a response may live on a different Responsibility.
            rendered += (
                "\nDecide timing from the entire request before writing the first Activity. "
                "Read all assigned outcomes together. A later outcome may require an earlier response to finish. "
                "If Work must wait for the response, write complete_response first with timing=ordered_with_work. "
                "If the response must wait for Work, put it last with timing=ordered_with_work. "
                "Use concurrent_with_work only for intended overlap. Separate Responsibility refs do not imply concurrency."
                "\nUse supplied observations for questions about the visible scene, including what you cannot see there. "
                "A request to report what is visible does not call for delivery or a search. Never turn a conditional "
                "reply into a physical proposal. If no external Work is proposed, use plan_relation=exact. An alternative "
                "requires a real, feasible Capability Activity for confirmation. Speech order is given by timing. "
                "Only earlier Capability IDs may appear in depends_on."
            )
    return LayeredPrompt.promote(rendered, operating_contract=(contract,))


def fast_responsibility_decision_projection(
    responsibilities: list[CognitiveResponsibilityProposal],
) -> list[dict[str, Any]]:
    """Pass complete owned intent without imposing an Activity count or lane."""
    return [
        {
            **{
                "ref": item.local_ref,
                "outcome": item.outcome,
                "source_evidence": item.source_evidence.model_dump() if item.source_evidence else None,
            },
        }
        for item in responsibilities
    ]


def fast_advance_semantic_capability_projection(
    capabilities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return the non-duplicated semantic index used before the exact schema.

    The terminal response schema already carries the only legal per-Capability arg
    branches.  Repeating those branches in the catalog made two overlapping sources
    look authoritative to the model and inflated the Fast prompt substantially.
    """

    return [
        {key: value for key, value in capability.items() if key != "args_schema"}
        for capability in fast_advance_capability_prompt_projection(capabilities)
    ]


def _fast_streaming_prompt_input_schema(input_schema: dict[str, Any]) -> dict[str, Any]:
    """Preserve the canonical Capability action template for the Planner.

    Planner needs the same requiredness, types, enums, bounds and defaults that trusted
    validation uses. A declared default describes omission behavior; it is capability
    metadata and never an extra field in Planner output.
    """

    return copy.deepcopy(input_schema)


def fast_advance_streaming_capability_prompt_projection(
    capabilities: list[dict[str, Any]], *, observed_sources: bool = False,
) -> list[dict[str, Any]]:
    """Keep one argument contract beside each semantic catalog entry.

    The prompt and native response schema share the same Capability action template. Planner
    sees defaults so it knows what omission means, while its output remains only the actual
    selected arguments and provenance/rationale fields defined by the Planner DTO.
    """

    return [
        {
            **{key: value for key, value in capability.items() if key != "input_schema"},
            "args_schema": _fast_streaming_prompt_input_schema(
                capability.get("input_schema") or {}
            ),
            # Evidence for a provider-owned source sits beside the argument it grounds.
            **({"source_evidence": provider_source_evidence(observed=observed_sources)}
               if provider_resolves_required_source(capability, "source") else {}),
        }
        for capability in capabilities
    ]


def fast_advance_capability_prompt_projection(
    capabilities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep every admitted catalog choice and applicability constraint exact."""

    projected: list[dict[str, Any]] = []
    for capability in capabilities:
        input_schema = capability.get("input_schema") or {}
        properties = input_schema.get("properties") or {}
        required = {str(item) for item in (input_schema.get("required") or [])}
        arguments: list[dict[str, Any]] = []
        for name, raw_schema in properties.items():
            if not isinstance(raw_schema, dict):
                continue
            argument: dict[str, Any] = {
                "name": str(name),
                "required": str(name) in required,
            }
            for key in (
                "type",
                "enum",
                "const",
                "default",
                "minimum",
                "maximum",
                "minLength",
                "maxLength",
            ):
                if key in raw_schema:
                    value = raw_schema[key]
                    argument[key] = value
            arguments.append(argument)

        hints = capability.get("hints") or {}
        semantic_scope = hints.get("semantic_scope") or {}
        projected_scope = {
            key: value
            for key in (
                "responsibility_type",
                "resource_kinds",
                "delivery_modes",
                "domain",
                "acquisition",
                "source_resolution",
                "supported_temporal_scopes",
                "unsupported_temporal_scopes",
                "fixed_temporal_scope",
                "scope_mismatch_policy",
                "measurements_by_scope",
                "supported_request_kinds",
            )
            if (value := semantic_scope.get(key)) not in (None, "", [])
        }
        realization_contract = hints.get("argument_realization") or {}
        projected_realization_contract = {
            str(name): {
                key: value
                for key, value in dict(contract).items()
                if key
                in {
                    "source_entity_type",
                    "planner_owned",
                    "arguments",
                    "minimum_arguments",
                    "contract",
                }
            }
            for name, contract in realization_contract.items()
            if isinstance(contract, dict)
        }
        resource_contract = hints.get("resource_contract") or {}
        projected_resource_contract = {
            key: value
            for key in (
                "provider_role",
                "plan_requires",
                "plan_provides",
                "completion_requires",
                "provider_owns",
                "implementation",
                "completion_evidence",
            )
            if (value := resource_contract.get(key)) not in (None, "", [])
        }
        projected.append(
            {
                "capability_id": str(capability.get("capability_id") or ""),
                "description": str(capability.get("description") or ""),
                "args_schema": arguments,
                "requires_confirmation": bool(capability.get("requires_confirmation")),
                "can_run_parallel": bool(capability.get("can_run_parallel")),
                "parallel_metadata_declared": bool(capability.get("parallel_metadata_declared")),
                "exclusive_group": capability.get("exclusive_group"),
                "execution_constraints": dict(capability.get("execution_constraints") or {}),
                "resource_claims": list(capability.get("resource_claims") or []),
                "effects": list(capability.get("effects") or []),
                "safety_class": str(capability.get("safety_class") or ""),
                "side_effect_free": bool(capability.get("side_effect_free")),
                "when_to_use": str(hints.get("when_to_use") or ""),
                "when_not_to_use": str(hints.get("when_not_to_use") or ""),
                "semantic_type": str(hints.get("semantic_type") or ""),
                "semantic_scope": projected_scope,
                "argument_realization": projected_realization_contract,
                "resource_contract": projected_resource_contract,
            }
        )
    return projected


def fast_streaming_advance_system_prompt(*, speech_prohibited: bool = False) -> str:
    return PLANNER_WORK_AUTHORITY_PROMPT + (
        "Return one complete Work JSON object, with no extra text.\n"
        "When the person wants effects together and only a useful subset is available, "
        "propose that subset as plan_relation=alternative with its grounded Capability Activities. "
        "Keep all original ability_needs. For an alternative, needed_abilities_fit describes "
        "the proposed Work. In reason_summary name the unavailable effect and proposed remainder. Runtime holds "
        "the proposal for confirmation and Social Cognition asks whether to proceed. Keep an "
        "explicit condition or prohibition binding. If no useful option is available, report unavailable. "
        "Use exact for a plan that fulfills the original request. "
        "The first field, ability_needs, lists operations a provider must perform outside this prompt. Work "
        "out whether any such operation is necessary before choosing a Capability. Consider the same parcel in "
        "four situations. (1) The sender told you its tracking code and now asks what code they gave you: "
        "ability_needs=[], decision=answer, ground the response in their statement. (2) Its current label is "
        "visible and the observations supply the requested code: ability_needs=[], "
        "ground the answer in the observations that establish the code. (3) They ask whether "
        "it has arrived and a tracking provider can check: request that read, decision=work, with the parcel "
        "and time scoped to their question. (4) They ask what was inside yesterday, but only the outside is "
        "visible and there is no record: the contents are unknown. Answer with that evidence gap, without "
        "claiming a check. Reading and reasoning over your supplied material do not need a provider. Seeing a "
        "related entity does not establish another fact about it. Apply the same distinction to each actual "
        "Responsibility. A read yields evidence; performing a separate effect requires the person to have "
        "requested that effect.\n"
        "Serialize each Capability args object in the lexicographic property order shown in "
        "args_schema, including nested objects. Decide all needed arguments before writing "
        "that object: after emitting a later property, the constrained decoder cannot return "
        "to an earlier property. This is only serialization order; retain every supplied "
        "material binding. "
    ) + (_COUNT_AFTER_ACTIVITIES if speech_prohibited else (
        "Before activities write activity_count: how many Activities you are "
        "about to write, counting each needed Activity once, including the authored complete_response "
        "Need beside executable Work when the user requested an answer or utterance. Work that fulfills "
        "the request by itself needs no separate response Activity. Decide that Need's position and explicit "
        "timing before counting: Host cannot supply an omitted answer's ordering. Capability depends_on cites only earlier "
        "Capability Activity IDs, never response/input Need IDs. Put an ordered_with_work response Need before "
        "the Work it must precede or after the Work it must follow; its timing and position carry that "
        "ordering without a Capability-to-Need dependency. Use timing=concurrent_with_work for requested overlap "
        "between speech and Work; do not turn their concurrency into a before/after relation. "
        "In the response rationale, name only the requested communicative effect and its relation "
        "to Work. Never supply actual speech text there; SC alone authors it. "
        "Count only the requested effects and necessary "
        "prerequisites, never catalog entries or optional social decoration; then write exactly that many."
    ))


def fast_layered_prompt(
    request: CognitiveWorkRequest,
    capabilities: list[dict[str, Any]],
    *,
    response_schema: dict[str, Any],
    goal_context: PlannerGoalContext | None = None,
) -> LayeredPrompt:
    context = request.context if isinstance(request.context, dict) else {}
    identity_world = (
        "Owner-approved Chromie identity JSON:\n"
        f"{bounded_identity_json(context)}\n\n"
        "Owner-approved Personality Expression JSON:\n"
        f"{bounded_personality_json(context)}\n\n"
        "Owner-approved Stable Mind worldview/values JSON:\n"
        f"{bounded_stable_mind_json(context, max_chars=PLANNER_STABLE_MIND_MAX_CHARS)}\n\n"
    )
    capability_contract = (
        agent_skill_prompt_section(context, agent_role="fast_planner")
        + trusted_target_evidence_prompt_section(context)
        + "Executable common capability catalog JSON:\n"
        + json.dumps(capabilities, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n\n"
    )
    rendered = role_memory_context(context, role="planner") + fast_plan_prompt(
        request,
        capabilities,
        response_schema=response_schema,
        goal_context=goal_context,
    )
    return LayeredPrompt.promote(
        rendered,
        identity_world=(identity_world,),
        operating_contract=(
            IDENTITY_SEMANTIC_CONTRACT,
            PERSONALITY_SEMANTIC_CONTRACT,
            STABLE_MIND_SEMANTIC_CONTRACT,
            EXPLICIT_NUMERIC_ARGUMENT_GROUNDING_PROMPT,
        ),
        capability_contract=(capability_contract,),
    )


def fast_system_prompt() -> str:
    return PLANNER_WORK_AUTHORITY_PROMPT + "This is the one Planner decision; report a limitation honestly. Return only the complete Work DTO."
