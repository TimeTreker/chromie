from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import ValidationError

from .clients.inference_contract import LayeredPrompt
from .cognitive_identity import (
    owner_approved_identity_context,
)
from .goal_association_contract import (
    _GOAL_SEGMENTATION_IDENTITY_CONTRACT,
    GoalAssociationModelOutput,
    GoalSegmentationModelOutput,
)
from .prompt_projection import bounded_json, required_json

from shared.chromie_contracts.memory import role_memory_context


from shared.chromie_contracts.core_interpretation import CognitiveWorkRequest
from shared.chromie_contracts.discourse import DiscourseReferent


logger = logging.getLogger("chromie.agent.goal_association.prompt")


# Goal Association prompt projection only. This module does not invoke a model,
# mutate canonical Goal state, or commit continuity decisions.


def immutable_source_turn_prompt(request: CognitiveWorkRequest) -> str:
    """Expose exact source evidence while keeping UMI/GA authority explicit."""

    source = request.source_turn_provenance
    projection = json.dumps(
        {
            "original_text": source["original_text"],
            "authority": source["authority"],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        "IMMUTABLE SOURCE TURN JSON (read-only; UMI Responsibilities own "
        "current-turn WHAT; GA owns continuity, never silent semantic repair):\n"
        f"{projection}"
    )

def discourse_referents(request: CognitiveWorkRequest) -> list[dict[str, Any]]:
    context = request.context if isinstance(request.context, dict) else {}
    raw = context.get("discourse_referents")
    if not isinstance(raw, list):
        raw = []
    out: list[dict[str, Any]] = []
    for index, item in enumerate(raw[:24]):
        if not isinstance(item, dict):
            continue
        try:
            out.append(
                DiscourseReferent.model_validate(item).model_dump(
                    mode="json",
                    exclude_none=True,
                )
            )
        except ValidationError as exc:
            logger.debug(
                "Ignoring malformed discourse referent index=%s error=%s",
                index,
                exc,
            )
            continue
    return out


def build_segmentation_prompt(request: CognitiveWorkRequest) -> str:
    """No retained Goal candidates: every current Responsibility is unassociated."""
    return build_association_prompt(request, [])


def goal_segmentation_identity_json(context: dict[str, Any]) -> str:
    """Project identity facts Goal semantics can own, excluding voice style."""

    source = owner_approved_identity_context(context)
    identity = source.get("identity")
    if not isinstance(identity, dict):
        return "null"
    compact_identity = {
        key: identity[key]
        for key in (
            "entity_id",
            "name",
            "kind",
            "gender",
            "pronouns",
            "age_description",
            "family_role",
            "family_context_boundary",
        )
        if key in identity and identity[key] not in (None, "", [], {})
    }
    payload: dict[str, Any] = {
        "owner_approved": True,
        "identity": compact_identity,
    }
    self_model = source.get("self_model")
    if isinstance(self_model, dict):
        compact_self_model = {
            key: self_model[key]
            for key in (
                "perceiving_entity_id",
                "acting_entity_id",
                "body_owner_entity_id",
            )
            if key in self_model and self_model[key] not in (None, "")
        }
        if compact_self_model:
            payload["self_model"] = compact_self_model
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def association_goal_projection(
    candidate_goals: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep only semantic continuity evidence owned by Goal Association."""

    projected: list[dict[str, Any]] = []
    for snapshot in candidate_goals:
        if not isinstance(snapshot, dict):
            continue
        goal = snapshot.get("goal")
        goal = goal if isinstance(goal, dict) else {}
        metadata = goal.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        snapshot_metadata = snapshot.get("metadata")
        snapshot_metadata = snapshot_metadata if isinstance(snapshot_metadata, dict) else {}
        item = {
            "goal_id": snapshot.get("goal_id") or goal.get("goal_id"),
            "memory_tier": snapshot_metadata.get("goal_memory_tier") or "working",
            "memory_backing": snapshot_metadata.get("memory_backing") or "ram",
            "abstracted_memory_projection": bool(
                snapshot_metadata.get("abstracted_memory_projection") is True
            ),
            "durable_backing": bool(snapshot_metadata.get("durable_backing") is True),
            "responsibility_status": (
                snapshot.get("responsibility_status")
                or goal.get("responsibility_status")
            ),
            "work_status": snapshot.get("work_status"),
            "description": goal.get("description"),
            "goal_version": goal.get("version"),
            "success_criteria": goal.get("success_criteria") or [goal.get("description")],
            "constraints": goal.get("constraints"),
            "resource_responsibility": goal.get("resource_responsibility"),
            "requirement_sources": metadata.get("requirement_sources"),
            "source_text": goal.get("source_text"),
            "object": goal.get("object"),
            "output_mode": metadata.get("output_mode"),
            "body_effect_families": metadata.get("body_effect_families"),
            "open_information_gaps": snapshot.get(
                "open_information_gaps", []
            ),
            "last_user_update": snapshot.get("last_user_update"),
        }
        # Requirements already carry the complete WHAT; remove only exact
        # duplicate text, never truncate the version-addressed selection surface.
        if item["success_criteria"] == [item["description"]]:
            item.pop("description")
        for field in ("source_text", "last_user_update"):
            if item.get(field) == goal.get("description"):
                item.pop(field, None)
        projected.append(
            {
                key: value
                for key, value in item.items()
                if value not in (None, "", [], {})
            }
        )
    return projected


def association_dialogue_projection(history: Any) -> list[dict[str, Any]]:
    """Remove runtime envelopes while retaining accepted dialogue meaning."""

    if not isinstance(history, list):
        return []
    projected: list[dict[str, Any]] = []
    for item in history[-8:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        text = " ".join(str(item.get("text") or "").strip().split())
        if role not in {"user", "assistant"} or not text:
            continue
        compact: dict[str, Any] = {"role": role, "text": text[:320]}
        metadata = item.get("metadata")
        if isinstance(metadata, dict):
            semantic_status = str(
                metadata.get("semantic_status") or ""
            ).strip()
            if semantic_status:
                compact["semantic_status"] = semantic_status
        projected.append(compact)
    return projected


def accepted_dialogue(request: CognitiveWorkRequest) -> list[dict[str, Any]]:
    return association_dialogue_projection(request.history or request.context.get("history") or [])


def build_association_prompt(
    request: CognitiveWorkRequest, candidate_goals: list[dict[str, Any]],
) -> str:
    """UMI owns current meaning; GA only associates it with retained Goal history."""
    confirmation = request.context.get("pending_confirmation_scope")
    dialogue = accepted_dialogue(request)
    decision_cue = ""
    if isinstance(confirmation, dict) and confirmation.get("goal_ids") and confirmation.get("proposal"):
        decision_cue = (
            "\nThe following proposal is awaiting this person's decision. Interpret the present reply "
            "against this specific proposal. Explicit agreement to the proposed work is confirm; "
            "declining or withdrawing the request is reject. A different request, a question, "
            "partial agreement or a changed condition does not authorize the proposal. Retain the "
            "actual meaning and target Goal IDs. Pending proposal JSON:\n"
            + required_json({"goal_ids": confirmation["goal_ids"], "proposal": confirmation["proposal"]},
                            None, label="Pending confirmation")
            + '\nUse relationship="confirm" only for clear, unconditional agreement to the whole proposal as offered. '
            'An explicit refusal is "reject". A question or uncertainty is "reference". A changed condition or '
            'partial agreement is "modify". A decision on a proposal is more specific than "continue". '
            'Current reply (quoted JSON): ' + json.dumps(request.text, ensure_ascii=False)
        )
    elif dialogue and not confirmation and any(
        goal.get("responsibility_status", "open") == "open" for goal in candidate_goals
    ):
        decision_cue = (
            "\nStart reason_summary with what this turn does to the retained Goal. "
            "If the work is independent, write associations=[] and put every current ref in new_goals. "
            "A new task can cite related history without superseding it. Only an actual operation "
            "on an open Goal belongs in associations. Use the most specific relationship for that operation. "
            "A change needs the exact current sources. Leave unused lists empty."
        )
        if any(goal.get("work_status") == "cancelled" for goal in candidate_goals):
            decision_cue += (
                "\n已取消的工作不是待办。若本轮独立提出完整请求，即使旧工作相似也按全新委托处理，"
                "不继承、修改或替换旧工作。只有本轮确实在操作旧目标才关联它。"
                "引用历史和取代旧目标不能是同一个 ID。For an independent request use associations=[] "
                "and new_goals with both related_goal_ids=[] and supersedes_goal_ids=[]."
            )
    return (
        "Compare every accepted current UMI Responsibility with the supplied retained Goal "
        "candidates. GA is association-only: for each Responsibility, either emit one exact "
        "existing-Goal association or emit a new_goals identity row containing exactly "
        "source_responsibility_refs, related_goal_ids, and supersedes_goal_ids. Never rewrite current WHAT, "
        "and never treat an unrelated retained Goal as the current topic merely because it is "
        "active, recent, the only candidate, or stored durably. Trusted code materializes any "
        "new Goal mechanically from the accepted UMI Responsibility after this association result. "
        "The current UMI Responsibility is foreground semantic truth; retained Goals are history. "
        "A conversational Responsibility may associate with a retained social Goal when its accepted "
        "meaning actually continues that Goal, and a task Responsibility may associate with retained "
        "task continuity. Preserve accepted natural-language meaning without inventing a result category or lifetime. "
        "Use only responsibility_status=open candidates as mutable association targets. Terminal "
        "Goals are immutable historical evidence and cannot receive modify/cancel/resume operations. "
        "Choose relationships only when supported by accepted current meaning and retained Goal "
        "semantics. Lexical overlap, recency, storage tier, active status, or being the only Goal is "
        "never sufficient. If no retained Goal actually matches, mark the Responsibility unassociated. "
        "For an unassociated Responsibility, related_goal_ids may identify supported historical context; "
        "supersedes_goal_ids may identify open Goals explicitly replaced by current meaning. "
        "An independent additional task has neither relationship. A terminal Goal may be related "
        "historical context but cannot be superseded; a Goal cannot be both related and superseded. "
        "An intent-only source cannot rewrite retained typed Goal contracts or bindings. Preserve them on that Goal revision, or use a fully sourced replacement Goal when the person changes them. For requirement changes, select exact retained Goal requirements and exact current UMI source "
        "refs; Host copies the new values from UMI. Do not author descriptions, output modes, resource "
        "structure, provider choices, execution details, or response wording. Planner owns HOW; SC owns "
        "interaction wording. A reported user emotion or situation may be evidence for continuity only "
        "when actually present in supplied context; do not invent motives or internal states. "
        "After the association decision, cognitive_requests may request Planner or Social Cognition only "
        "when the association result itself makes additional cognition useful. Use [] otherwise. "
        "Return the supplied schema only.\n\n"
        "Candidate Goal evidence JSON:\n"
        + required_json(association_goal_projection(candidate_goals), None, label="Goal requirement evidence")
        + "\nUMI Responsibilities JSON:\n"
        + required_json([
            {"local_ref": item.local_ref, "outcome": item.outcome,
             "confidence": item.confidence,
             "source_evidence": item.source_evidence.model_dump() if item.source_evidence else None}
            for item in request.responsibilities
        ], None, label="UMI Responsibility evidence")
        + "\nUMI cognitive requests already in flight JSON:\n"
        + bounded_json([item.model_dump(mode="json") for item in request.cognitive_requests], 1800)
        + "\nUMI semantic uncertainty JSON:\n" + bounded_json([item.model_dump(mode="json") for item in request.meaning_uncertainties], 1600)
        + "\nScoped discourse referents JSON:\n" + bounded_json(discourse_referents(request), 1400)
        + "\nAccepted dialogue JSON:\n"
        + bounded_json(dialogue, 1400)
        + "\n" + immutable_source_turn_prompt(request)
        + decision_cue
    )


def build_prompt(
    request: CognitiveWorkRequest,
    candidate_goals: list[dict[str, Any]],
    *,
    output_type: (
        type[GoalAssociationModelOutput] | type[GoalSegmentationModelOutput]
    ),
) -> str:
    if output_type is GoalSegmentationModelOutput:
        return build_segmentation_prompt(request)
    return build_association_prompt(request, candidate_goals)


def build_repair_prompt(
    *,
    request: CognitiveWorkRequest,
    candidate_goals: list[dict[str, Any]],
    turn_id: str,
    output_type: (
        type[GoalAssociationModelOutput] | type[GoalSegmentationModelOutput]
    ),
    raw: dict[str, Any],
    validation_error: str,
) -> str:
    """Render the one mechanical DTO repair without reopening semantics."""

    del request, candidate_goals, turn_id
    contract_name = (
        "GoalSegmentationModelOutput"
        if output_type is GoalSegmentationModelOutput
        else "GoalAssociationModelOutput"
    )
    semantic_fields = "existing-Goal associations and unassociated Responsibility ownership"
    return (
        f"The previous {contract_name} JSON object is mechanically malformed. "
        "This is the only same-stage DTO repair. Preserve every semantic claim "
        f"already present in the previous object: {semantic_fields}, relationship, Goal "
        "ownership, source Responsibility refs, target Goal IDs, requirement changes, "
        "referent choices, "
        "confidence, and rationale. Do not re-read or reinterpret the user, "
        "re-segment Responsibilities, create a Goal, choose a different "
        "continuity relation, or repair a grounding/conservation judgment. Make only "
        "mechanical JSON-contract corrections identified by the validation errors, "
        "limited to wrapping an existing object in a singleton array or unwrapping "
        "a singleton object array where that exact container is required. Preserve "
        "all fields, values, array order, and cardinality. Never remove unknown keys, "
        "invent missing fields, replace null/scalar content, or change wording. If the "
        "object cannot satisfy the schema without changing semantics, do not invent "
        "replacement meaning; trusted validation will fail closed. Return exactly "
        "one JSON object and no commentary.\n\n"
        "Previous model output JSON:\n"
        f"{required_json(raw, 7000, label='GA primary result for mechanical repair')}\n\n"
        "Exact mechanical validation errors JSON:\n"
        f"{validation_error}"
    )


def layered_prompt(
    request: CognitiveWorkRequest,
    candidate_goals: list[dict[str, Any]],
    *,
    output_type: (
        type[GoalAssociationModelOutput] | type[GoalSegmentationModelOutput]
    ),
) -> LayeredPrompt:
    context = request.context if isinstance(request.context, dict) else {}
    identity_json = goal_segmentation_identity_json(context)
    identity_world = (
        "Owner-approved Chromie identity JSON:\n"
        f"{identity_json}\n\n"
    )
    identity_contracts = (
        (_GOAL_SEGMENTATION_IDENTITY_CONTRACT,)
        if identity_json != "null"
        else ()
    )
    rendered = identity_world + "\n".join(identity_contracts) + "\n" + role_memory_context(context, role="ga") + build_prompt(
        request,
        candidate_goals,
        output_type=output_type,
    )
    return LayeredPrompt.promote(
        rendered,
        identity_world=(identity_world,),
        operating_contract=identity_contracts,
    )


def layered_repair_prompt(
    *,
    request: CognitiveWorkRequest,
    candidate_goals: list[dict[str, Any]],
    turn_id: str,
    output_type: (
        type[GoalAssociationModelOutput] | type[GoalSegmentationModelOutput]
    ),
    raw: dict[str, Any],
    validation_error: str,
) -> LayeredPrompt:
    rendered = build_repair_prompt(
        request=request,
        candidate_goals=candidate_goals,
        turn_id=turn_id,
        output_type=output_type,
        raw=raw,
        validation_error=validation_error,
    )
    return LayeredPrompt.promote(rendered)


def repair_system_prompt(
    output_type: (
        type[GoalAssociationModelOutput] | type[GoalSegmentationModelOutput]
    ),
) -> str:
    contract_name = (
        "Goal Segmentation"
        if output_type is GoalSegmentationModelOutput
        else "Goal Association"
    )
    return (
        f"You perform one mechanical JSON repair for {contract_name}. Preserve "
        "all authored semantics exactly; never reinterpret, resegment, review, "
        "score, or replace the semantic result. Return only the corrected JSON object."
    )


def system_prompt(
    output_type: (
        type[GoalAssociationModelOutput] | type[GoalSegmentationModelOutput]
    ),
) -> str:
    if output_type is GoalSegmentationModelOutput:
        return (
            "You are Chromie's Goal Association model. No retained Goal candidate is available. "
            "Therefore every current Responsibility is unassociated. Put every supplied local_ref "
            "exactly once in a new_goals identity row, with related_goal_ids=[] and "
            "supersedes_goal_ids=[]. Do not author new Goal meaning or rewrite WHAT. "
            "Trusted code materializes any independent Goal mechanically from UMI after your result. "
            "Return JSON only."
        )
    return (
        "You are Chromie's Goal Association model. GA only associates current UMI Responsibilities "
        "with retained Goal history. For each current Responsibility, choose one supported existing-Goal "
        "association or one new_goals identity row with source_responsibility_refs, related_goal_ids, "
        "and supersedes_goal_ids. Related IDs express supported historical context; superseded IDs "
        "identify only open Goals explicitly replaced by current meaning. Additional independent "
        "work has empty relationship arrays. Terminal Goals can be related but cannot be superseded. "
        "Never create new Goal meaning. Never let an old active Goal "
        "replace the current turn. Current UMI meaning is foreground; retained Goals are continuity evidence. "
        "A conversational Responsibility may associate with a retained conversational/social Goal when the "
        "accepted meaning genuinely continues it. A task Responsibility may likewise continue or modify an "
        "open task Goal. If unrelated, keep it unassociated. Do not use recency, lexical overlap, storage tier, "
        "or candidate presence as proof. A reported emotion or social situation is continuity evidence only "
        "when supplied by accepted context; do not invent motives or internal states. UMI owns WHAT, "
        "Planner owns HOW, SC owns wording. Return JSON only."
    )
