from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ...clients.inference_runtime import InferenceRuntime
from ...clients.model_client_factory import warm_model_client
from ...inference_compute import user_meaning_interpreter_compute_class
from ...settings import agent_service_settings

from shared.chromie_contracts.memory import role_memory_context, role_memory_entries

from shared.chromie_contracts.user_turn import user_turn_source_span_schema, user_turn_source_tokens


from shared.chromie_contracts.core_interpretation import responsibility_binding_material_value


from ...prompt_projection import bounded_json, required_json
from .errors import InterpretationUnavailableError
from .schema import (
    UserMeaningInterpretationDecision,
    UserMeaningInterpretationRequest,
)


logger = logging.getLogger("chromie.agent.user_meaning_interpreter.llm")


# These keys belong either to downstream lifecycle/HOW authority or to the retired
# route/intent compatibility architecture. They are never semantic evidence for UMI.
_FORBIDDEN_CONTEXT_KEYS = frozenset(
    {
        "supersedes_goal_ids",
        "covers_goal_ids",
        "plan_id",
        "canonical_plan_id",
        "canonical_plan_fingerprint",
        "work_item_id",
        "execution_binding",
        "execution_lane",
        "provider_id",
        "capability_id",
        "skill_id",
        "tool_name",
        "route",
        "routes",
        "route_decision",
        "intent",
        "last_intent",
    }
)

_FORBIDDEN_MODEL_OUTPUT_FIELDS = frozenset(
    {
        "route",
        "routes",
        "intent",
        "agents",
        "actions",
        "candidate_capabilities",
        "capability_id",
        "skill_id",
        "tool_name",
        "provider_id",
        "activities",
        "activity",
        "primary_activity",
        "work",
        "work_items",
        "plan",
        "plan_steps",
        "steps",
        "execution_lane",
        "realization",
        "coordination",
        "speak_first",
        "progress",
        "response_text",
        "memory_update",
        "task_id",
        "goal_id",
        "plan_id",
    }
)


class _UserMeaningInterpretationAuthorityViolation(ValueError):
    """User Meaning Interpretation attempted to claim downstream identity/authority."""


class _UserMeaningInterpretationSemanticStructureViolation(
    _UserMeaningInterpretationAuthorityViolation
):
    """The DTO shape is valid but does not preserve atomic source meaning."""


def _without_user_meaning_interpretation_authority(value: Any) -> Any:
    """Strip downstream authority and retired route classifications from context."""

    if isinstance(value, dict):
        return {
            key: _without_user_meaning_interpretation_authority(item)
            for key, item in value.items()
            if str(key).strip().casefold() not in _FORBIDDEN_CONTEXT_KEYS
        }
    if isinstance(value, list):
        return [_without_user_meaning_interpretation_authority(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_without_user_meaning_interpretation_authority(item) for item in value)
    return value


def _extract_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        fence = re.fullmatch(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
        if fence is None:
            raise ValueError("incomplete model JSON fence")
        text = fence.group(1)

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate model JSON field: {key}")
            result[key] = value
        return result

    def reject_constant(value: str) -> Any:
        raise ValueError(f"non-finite model JSON value: {value}")

    value = json.loads(text, strict=False, object_pairs_hook=unique_object, parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError("model response JSON is not an object")
    return value


def _source_tokens(text: str) -> list[dict[str, Any]]:
    """Compatibility-free shared transport tokenization for source provenance."""

    return user_turn_source_tokens(text)


def _user_meaning_interpretation_source_turn_provenance(
    request: UserMeaningInterpretationRequest,
) -> dict[str, Any]:
    """Return exact admitted wording once, without ambient Gateway metadata."""

    original_text = request.text
    envelope = request.turn_envelope
    if envelope is not None:
        original_text = envelope.original_input.text
    else:
        context_envelope = request.context.get("user_turn_envelope")
        if isinstance(context_envelope, dict):
            original_input = context_envelope.get("original_input")
            candidate = (
                original_input.get("text")
                if isinstance(original_input, dict)
                else None
            )
            if (
                isinstance(candidate, str)
                and candidate
                and " ".join(candidate.strip().split()) == request.text
            ):
                original_text = candidate
    return {
        "original_text": original_text,
        "speaker_role": "user",
        "addressee": "Chromie",
        "authority": "read_only_source_provenance",
    }


def _derive_source_span_starts(
    request: UserMeaningInterpretationRequest,
    parsed: dict[str, Any],
) -> None:
    """Complete a cited span whose start the model left out.

    Each Responsibility names the first and last token of the words it depends on.
    When only the end is named, the span starts right after the previous cited
    end in source order (the first at the turn's start), so end-only output still
    reads as it did. Responsibilities may share words: a Responsibility ending on
    an already cited token, with no start of its own, starts where that one does.
    """

    tokens = _source_tokens(request.text)
    index_by_ref = {str(item["ref"]): index for index, item in enumerate(tokens)}
    cited = []
    for item in parsed.get("responsibilities") or []:
        evidence = item.get("source_evidence") if isinstance(item, dict) else None
        end_ref = str(evidence.get("source_end_token_ref") or "").strip() if isinstance(evidence, dict) else ""
        if end_ref in index_by_ref:
            cited.append((index_by_ref[end_ref], evidence))
    cited.sort(key=lambda pair: pair[0])
    previous_start = 0
    previous_end = -1
    for end, evidence in cited:
        authored = str(evidence.get("source_start_token_ref") or "").strip()
        if authored in index_by_ref:
            start = index_by_ref[authored]
        else:
            start = previous_end + 1 if previous_end < end else previous_start
            evidence["source_start_token_ref"] = str(tokens[min(start, end)]["ref"])
        previous_start, previous_end = start, end


def _validate_primary_source_evidence(
    request: UserMeaningInterpretationRequest,
    parsed: dict[str, Any],
) -> None:
    """Validate primary UMI citations without interpreting or repairing WHAT."""

    tokens = _source_tokens(request.text)
    by_ref = {str(item["ref"]): item for item in tokens}
    index_by_ref = {
        str(item["ref"]): index for index, item in enumerate(tokens)
    }
    responsibilities = parsed.get("responsibilities")
    if not isinstance(responsibilities, list):
        return

    seen: dict[tuple[int, int, str], str] = {}
    for index, item in enumerate(responsibilities):
        if not isinstance(item, dict):
            continue
        local_ref = str(item.get("local_ref") or f"index:{index}").strip()
        evidence = item.get("source_evidence")
        if not isinstance(evidence, dict):
            raise ValueError(
                "primary User Meaning Interpretation Responsibility lacks source_evidence: "
                f"{local_ref}"
            )
        start_ref = str(evidence.get("source_start_token_ref") or "").strip()
        end_ref = str(evidence.get("source_end_token_ref") or "").strip()
        if start_ref not in by_ref or end_ref not in by_ref:
            raise ValueError(
                "primary User Meaning Interpretation source_evidence cited an unknown "
                f"authoritative token ref: {local_ref}:{start_ref}:{end_ref}"
            )
        start = index_by_ref[start_ref]
        end = index_by_ref[end_ref]
        if start > end:
            raise ValueError(
                "primary User Meaning Interpretation source_evidence token endpoints are "
                f"reversed: {local_ref}:{start_ref}:{end_ref}"
            )
        key = (start, end, " ".join(str(item.get("outcome") or "").split()).casefold())
        if key in seen:
            # Shared words may carry distinct meanings (news and the feeling about it);
            # the same words with the same outcome are one Responsibility stated twice.
            raise _UserMeaningInterpretationSemanticStructureViolation(
                "primary User Meaning Interpretation repeats one Responsibility over the same "
                f"source span: {seen[key]}:{local_ref}"
            )
        seen[key] = local_ref


def _bounded_json(value: Any, *, max_chars: int = 4000) -> str:
    return bounded_json(value, max_chars)


def _bounded_json_array(value: list[Any], *, max_chars: int = 4000) -> str:
    return bounded_json(value, max_chars)


def _short_hash(value: Any) -> str:
    try:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except TypeError:
        text = str(value)
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:12]


def _json_log(value: Any, *, max_chars: int = 1600) -> str:
    return _bounded_json(value, max_chars=max_chars)


def _payload_message_texts(payload: dict[str, Any]) -> tuple[str, str, str]:
    system_parts: list[str] = []
    user_parts: list[str] = []
    all_parts: list[str] = []
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return "", "", ""
    for message in messages:
        if not isinstance(message, dict):
            continue
        content = str(message.get("content") or "")
        all_parts.append(content)
        role = str(message.get("role") or "")
        if role == "system":
            system_parts.append(content)
        elif role == "user":
            user_parts.append(content)
    return "\n".join(system_parts), "\n".join(user_parts), "\n".join(all_parts)


def _compact_goal_meaning_context(
    context: dict[str, Any], *, limit: int = 4
) -> list[dict[str, Any]]:
    """Expose bounded Goal semantics for language understanding without Goal identity.

    UMI may use retained meaning to understand ellipsis, correction, confirmation, and
    references such as "that one". Canonical Goal IDs, versions, task IDs, execution
    state, provider state and Work are intentionally absent; GA alone owns continuity
    identity.
    """

    explicit = context.get("user_meaning_goal_context")
    if isinstance(explicit, list):
        raw = explicit
    else:
        # UMI may consume bounded currently active/restored Goal meaning, but it does
        # not perform candidate retrieval across the retained Goal store. GA owns that
        # broader continuity comparison. Recent terminal Goals remain available to GA,
        # not as ambient UMI authority.
        active = context.get("active_goal_snapshots")
        raw = active if isinstance(active, list) else []
    compact: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw[-max(1, limit) :]:
        if not isinstance(item, dict):
            continue
        goal = item.get("goal") if isinstance(item.get("goal"), dict) else item
        description = " ".join(str(goal.get("description") or item.get("description") or "").split())
        if not description:
            continue
        key = description.casefold()
        if key in seen:
            continue
        seen.add(key)
        metadata = goal.get("metadata") if isinstance(goal.get("metadata"), dict) else {}
        gaps = item.get("open_information_gaps")
        if not isinstance(gaps, list):
            gaps = []
        goal_object = (
            copy.deepcopy(goal.get("object"))
            if isinstance(goal.get("object"), dict)
            else {}
        )
        goal_bindings = goal_object.get("bindings")
        if isinstance(goal_bindings, dict):
            goal_object["bindings"] = {
                str(name): responsibility_binding_material_value(value)
                for name, value in goal_bindings.items()
            }
        compact.append(
            {
                "description": description[:320],
                "object": goal_object,
                "constraints": (
                    goal.get("constraints")
                    if isinstance(goal.get("constraints"), dict)
                    else {}
                ),
                "output_mode": metadata.get("output_mode"),
                "pending_clarification": [
                    {
                        "description": " ".join(str(gap.get("description") or "").split())[:220],
                        "preferred_resolution": gap.get("preferred_resolution"),
                    }
                    for gap in gaps[:4]
                    if isinstance(gap, dict) and str(gap.get("description") or "").strip()
                ],
                "last_user_update": " ".join(
                    str(item.get("last_user_update") or "").split()
                )[:260],
            }
        )
    return compact


def _compact_discourse_semantic_context(
    context: dict[str, Any], *, limit: int = 8
) -> list[dict[str, Any]]:
    """Expose salient conversational entities without canonical referent identity.

    UMI needs human-level semantic focus to understand pronouns, omitted repeated
    subjects and corrections. Stable referent IDs, scope IDs, Goal IDs and source
    turn IDs belong to GA/Host continuity and are intentionally stripped here.
    """

    raw = context.get("discourse_referents")
    if not isinstance(raw, list):
        return []
    by_id = {
        str(item.get("referent_id") or "").strip(): item
        for item in raw
        if isinstance(item, dict) and str(item.get("referent_id") or "").strip()
    }
    focus = context.get("discourse_focus")
    focus_ids = [
        str(item).strip()
        for item in focus
        if str(item or "").strip() in by_id
    ] if isinstance(focus, list) else []
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for referent_id in [*reversed(focus_ids), *reversed(list(by_id))]:
        if referent_id in seen:
            continue
        seen.add(referent_id)
        item = by_id[referent_id]
        canonical = " ".join(str(item.get("canonical_value") or "").split())
        entity_type = " ".join(str(item.get("entity_type") or "").split())
        if not canonical or not entity_type:
            continue
        aliases = [
            " ".join(str(value).split())[:120]
            for value in list(item.get("aliases") or [])[:4]
            if str(value or "").strip()
        ]
        ordered.append({
            "entity_type": entity_type[:80],
            "canonical_value": canonical[:220],
            "aliases": aliases,
            "status": str(item.get("status") or "background"),
            "confidence": item.get("confidence"),
            "salience": "focus" if referent_id in focus_ids else "context",
        })
        if len(ordered) >= max(1, int(limit)):
            break
    return ordered


def _compact_situation_context(context: dict[str, Any]) -> dict[str, Any]:
    """Expose only trusted bounded situation/perception evidence already in context.

    Discourse semantics are projected separately without stable referent identity.
    This projection never turns perception into a user request. Provider/Capability/
    Work identity is recursively removed before the model sees it.
    """

    projected: dict[str, Any] = {}
    for key in (
        "situation",
        "interaction_engagement",
        "robot_state",
        "current_environment",
        "current_body_state",
    ):
        value = context.get(key)
        if value in (None, "", [], {}):
            continue
        projected[key] = _without_user_meaning_interpretation_authority(value)
    return projected


def _compact_interaction_context(context: dict[str, Any]) -> dict[str, Any]:
    raw = context.get("interaction_context")
    if not isinstance(raw, dict):
        return {}
    # Interaction history is evidence for what Chromie has already said/done socially;
    # it is never permission to import Goal or execution identity into UMI meaning.
    return _without_user_meaning_interpretation_authority(raw)


def _compact_recent_dialogue(
    context: dict[str, Any], *, limit: int = 6
) -> list[dict[str, Any]]:
    """Project only accepted surface dialogue; never retired route/intent labels."""

    raw = context.get("history")
    if not isinstance(raw, list):
        return []
    compact: list[dict[str, Any]] = []
    for item in raw[-max(1, int(limit)) :]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue
        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        if role == "user" and metadata.get("cognitive_gateway_admission") == "suppress":
            continue
        text = " ".join(str(item.get("text") or "").strip().split())
        if not text:
            continue
        projected: dict[str, Any] = {"role": role, "text": text[:260]}
        if role == "user":
            semantic_status = " ".join(str(metadata.get("semantic_status") or "").split())
            if semantic_status:
                projected["semantic_status"] = semantic_status
        else:
            source = " ".join(str(metadata.get("source") or "").split())
            if source:
                projected["source"] = source
        compact.append(projected)
    return compact


def _most_recent_assistant_utterance(
    context: dict[str, Any],
) -> dict[str, Any] | None:
    """Expose one accepted speaker-role fact without interpreting the new turn."""

    for item in reversed(_compact_recent_dialogue(context)):
        if item.get("role") == "assistant":
            return {
                "status": "available",
                "speaker": "Chromie",
                "role": "assistant",
                "text": item["text"],
            }
    return None


def _admitted_turn_clock(request: UserMeaningInterpretationRequest) -> str | None:
    """Project the trusted Gateway receipt instant, never a guessed local timezone."""
    if request.turn_envelope is not None:
        return request.turn_envelope.received_at.isoformat()
    envelope = request.context.get("user_turn_envelope")
    raw = envelope.get("received_at") if isinstance(envelope, dict) else None
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.isoformat() if parsed.tzinfo is not None else None


def _applied_output_stop(request: UserMeaningInterpretationRequest) -> str:
    """Project the Host's already applied output-stop reflex, so UMI reads only the rest of the turn.

    Live 2026-10-29: "嘘，安静一会儿，我在打电话。" was silenced by the reflex, then interpreted
    again as a request to keep quiet and planned as stand_idle.
    """
    envelope = (request.turn_envelope.model_dump(mode="json") if request.turn_envelope is not None
                else request.context.get("user_turn_envelope"))
    reflex = envelope.get("reflex") if isinstance(envelope, dict) else None
    if not (isinstance(reflex, dict) and envelope.get("admission") == "reflex_and_admit"
            and reflex.get("action") == "interrupt" and reflex.get("cancellation_scope") == "output_only"):
        return ""
    control = {"control": reflex.get("trigger"), "scope": "output_only"}
    return (
        "Protective control already applied (trusted Host fact, not a request): "
        f"{json.dumps(control, separators=(',', ':'))}. Chromie has already gone quiet as asked: the "
        "deterministic control fulfils the request to stop talking or be quiet, so no Responsibility restates it. "
        "Interpret what remains after the output stop. If nothing else is requested, zero Responsibilities "
        "is valid. For each remaining requested effect, decide who must act on it: if choosing or executing "
        "Work is needed, request planner with that Responsibility ref. Keeping speech off does not fulfill "
        "a separate task. An explanation of why silence is wanted is context, not a task.\n\n"
    )


def _user_meaning_interpretation_identity_context(mind: Any) -> str:
    identity: dict[str, Any] = {}
    if isinstance(mind, dict):
        raw_identity = mind.get("identity")
        if isinstance(raw_identity, dict):
            identity.update(
                {
                    key: raw_identity.get(key)
                    for key in (
                        "name",
                        "kind",
                        "age_description",
                        "family_role",
                        "model_identity_boundary",
                    )
                    if raw_identity.get(key) not in (None, "", [], {})
                }
            )
        self_model = mind.get("self_model")
        speaker = self_model.get("speaker_entity") if isinstance(self_model, dict) else None
        if isinstance(speaker, dict):
            for key in ("name", "kind"):
                if speaker.get(key) not in (None, "", [], {}):
                    identity[key] = speaker.get(key)
    profile = {"self_identity": identity or {"name": "Chromie"}}
    return (
        f"{required_json(profile, max_chars=1200, label='User Meaning Interpretation identity')}\n"
        "These semantic self facts may resolve identity or self-reference. "
        "Presentation style and internal profile identifiers are intentionally absent."
    )


class UserMeaningInterpreter:
    def __init__(self, *, primary: InferenceRuntime, deeper: InferenceRuntime, warm: InferenceRuntime,
                 num_ctx: int = 4096, num_predict: int = 512,
                 keep_alive: str | None = None, prompt_path: Path | None = None) -> None:
        self.primary = primary
        self.deeper = deeper
        self.warm = warm
        self.model = primary.model
        self.deep_model = deeper.model
        self.timeout_s = primary.timeout_ms / 1000
        self.num_ctx = max(2048, int(num_ctx))
        self.num_predict = max(32, num_predict)
        self.keep_alive = (keep_alive or "").strip() or None
        self.prompt_path = prompt_path or Path(__file__).parent / "prompts" / "user_meaning_interpreter_system.txt"
        self.debug_raw_output = agent_service_settings.user_meaning_interpreter_debug_raw
        self.debug_prompt = agent_service_settings.user_meaning_interpreter_debug_prompt

    def load_system_prompt(self) -> str:
        try:
            return self.prompt_path.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            logger.warning("User Meaning Interpreter system prompt not found: %s", self.prompt_path)
            return (
                "You are Chromie's User Meaning Interpretation model. Understand only WHAT the "
                "human means, propose bounded non-standing cognitive authorities, and return "
                "provider-neutral responsibilities, confidence, remaining semantic "
                "uncertainties, and cognitive_requests as JSON."
            )

    def build_system_prompt(self, request: UserMeaningInterpretationRequest) -> str:
        return self.load_system_prompt()

    def build_interpretation_user_prompt(
        self, request: UserMeaningInterpretationRequest
    ) -> str:
        mind = request.context.get("mind", {})
        recent_dialogue = _compact_recent_dialogue(request.context)
        goal_meaning_context = _compact_goal_meaning_context(request.context)
        discourse_semantics = _compact_discourse_semantic_context(request.context)
        situation_context = _compact_situation_context(request.context)
        interaction_context = _compact_interaction_context(request.context)
        prior_assistant_utterance = _most_recent_assistant_utterance(request.context)
        applied_stop = _applied_output_stop(request)
        # Keep the full history available for references, but do not highlight
        # a proposal as the preceding turn once the user has spoken again.
        user_spoke_last = (
            prior_assistant_utterance is not None and recent_dialogue[-1]["role"] == "user"
            and not applied_stop
        )
        prior_assistant_context = (
            "Context-only most recent accepted Chromie/assistant utterance JSON "
            "(evidence, not a current-turn obligation):"
            f"{_bounded_json(prior_assistant_utterance, max_chars=420)}\n"
            if prior_assistant_utterance is not None and not user_spoke_last
            else ""
        )
        dialogue_guidance = (
            "Use the complete current turn. The person has already spoken since the last assistant "
            "message. Do not treat it as an outstanding offer. "
            if user_spoke_last else
            "First resolve the current expression against the immediately preceding conversational "
            "proposition, preserve the complete requested result of that meaning. An acceptance of "
            "an offered effect, or a selection answering which effect/resource is wanted, requests that "
            "effect with its still-applicable object and recipient. Represent the effect itself, not an "
            "acknowledgement of agreement, a promise, gratitude, or the fact that a choice was made. "
            "Agreement to information alone only acknowledges that information; it does not request an "
            "effect or reopen an older help question. The current expression and its immediately preceding "
            "proposition define the new meaning; an older Goal description is continuity evidence, not a "
            "substitute current obligation. Refusal, deferral and conditions constrain whether the effect "
            "is requested now. Politeness accompanying one accepted effect does not create an independent "
            "speech Responsibility. "
        )
        clock = _admitted_turn_clock(request)
        clock_context = (
            "Trusted Gateway receipt instant (context, never the user's local timezone): "
            + clock + "\nPreserve the user's scheduling meaning in the outcome. "
            "Planner owns time conversion and activation planning.\n"
            if clock is not None else ""
        )
        # Count independent requests on the admitted source. A timestamp alone
        # supplies timing context, and a fulfilled output stop is never a task.
        personal_change = (
            "A single change to one personal fact is ONE outcome. Keep the person's explanation, "
            "restatement or privacy boundary together with that change in one Responsibility, "
            "citing the whole request. Preserve whether the person corrects a value, withdraws it "
            "or only asks about it. Do not infer a change to their life. Keep any independent "
            "question or action as its own outcome.\n\n"
            if not applied_stop and any(
                entry.get("kind") == "fact" and entry.get("relation") == "self_fact"
                for entry in role_memory_entries(request.context, role="umi")
            ) else ""
        )
        current_fact = (
            "When grounding time, distinguish an action's own duration or finish notification from a "
            "separate question about the world now. Keep the former together. For an independent current "
            "fact AND an action write TWO responsibilities, even if ordered. Each is useful on its own. "
            "Include the timing relation in the later outcome. Example: '先鞠躬，再告诉我现在室温多少。' "
            "→ r1 鞠躬。r2 鞠躬之后告知当前室温。Background alone never creates a request.\n\n"
            if request.turn_envelope is not None and not applied_stop else ""
        )
        # A previous proposal can resolve an ellipsis. It must not silently
        # narrow a new, fully specified request to the proposed alternative.
        current_scope = (
            "\n最后以开头的本轮原话为准：若对方已经明确说出完整请求，保留本轮所有内容、约束和数量。"
            "即使上一轮有不同提议，也不要擅自把本轮完整请求改为接受上一轮提议。"
            "只有本轮确实省略了对象或内容时，才用对话补足。每项委托只写一次，不得重复编号。"
            if prior_assistant_utterance is not None and not applied_stop else ""
        )
        # Keep the source and its citations first on every input path.
        # The envelope supplies evidence without changing the section order.
        return (
            "Current Turn:\n"
            "IMMUTABLE SOURCE TURN JSON (exact Gateway wording; read-only; "
            "User Meaning Interpretation owns current-turn WHAT):\n"
            f"{json.dumps(_user_meaning_interpretation_source_turn_provenance(request), ensure_ascii=False, separators=(',', ':'))}\n"
            f"language_hint={request.language or 'auto'}\n\n"
            f"{applied_stop}"
            f"{clock_context}"
            "Authoritative source tokens (each Responsibility.source_evidence names the first "
            "and last token of the words it depends on):\n"
            f"{required_json(_source_tokens(request.text), None, label='UMI authoritative source tokens')}\n\n"
            "Bounded Identity Context:\n"
            f"{_user_meaning_interpretation_identity_context(mind)}\n\n"
            "Working Conversational Memory (read-only human meaning, not Goal identity):\n"
            "Active Goal meaning JSON (semantic continuity hints only; no canonical Goal identity):"
            f"{_bounded_json_array(goal_meaning_context, max_chars=1800)}\n"
            "Recent accepted dialogue JSON:"
            f"{_bounded_json_array(recent_dialogue, max_chars=2200)}\n"
            f"{prior_assistant_context}"
            "Salient discourse semantics JSON (human entities/focus only; no referent or Goal IDs):"
            f"{_bounded_json_array(discourse_semantics, max_chars=1600)}\n"
            "Situation/perception context JSON (evidence only; never a new request):"
            f"{_bounded_json(situation_context, max_chars=2200)}\n"
            "Interaction context JSON (what Chromie has already communicated):"
            f"{_bounded_json(interaction_context, max_chars=1800)}\n"
            f"{role_memory_context(request.context, role='umi')}"
            f"{dialogue_guidance}"
            "Resolve ellipsis, pronouns and "
            "omitted details from bounded context before interpretation. Preserve the complete resolved "
            "WHAT without canonical Goal/referent identity; GA owns association. Context alone never "
            "authorizes a new effect: the current expression must accept, select, request or modify it.\n\n"
            f"{personal_change}"
            "Construct each Responsibility as a complete human outcome, including any condition or "
            "before/after/while relation to another requested effect. Name that other effect in the "
            "outcome itself: splitting a sentence must not sever its relations. List position, source "
            "tokens and a cognitive-request rationale do not preserve a relation omitted from WHAT. "
            "Preserve all requested effects without duplicating them or adding order the person did "
            "not request. A complete compound outcome is valid; Planner owns Activity decomposition. "
            "Do not emit bindings or execution steps.\n\n"
            f"{current_fact}"
            "Apply the system meaning-and-cognitive-orchestration contract to this "
            "authoritative turn and bounded human-meaning Context. Return one complete "
            f"schema-valid JSON decision only.{current_scope}"
        )

    @staticmethod
    def _user_meaning_interpretation_response_schema(
        *, admitted_turn: str = "",
    ) -> dict[str, Any]:
        """Expose complete meaning and provenance, without downstream contracts.

        The shared Responsibility also carries retained canonical projections used
        by other owners. None of those defaults grant UMI model-write authority.
        """
        schema = UserMeaningInterpretationDecision.model_json_schema()
        # Uncertainty is decided before the meaning and confidence after it: a leading
        # confidence of 1.0 committed the model to resolving "那个" from whatever it perceived,
        # and the resolved outcome then left no uncertainty (live 2026-10-16).
        schema["required"] = [
            "meaning_uncertainties", "responsibilities", "confidence",
            "cognitive_requests",
        ]
        schema["properties"] = {
            name: schema["properties"][name] for name in schema["required"]
        }
        item = schema["$defs"]["CognitiveResponsibilityProposal"]
        fields = ("local_ref", "outcome", "value_review", "confidence", "source_evidence")
        properties = {name: item["properties"][name] for name in fields}
        properties["local_ref"] = {"type": "string", "enum": [f"r{i}" for i in range(1, 13)]}
        properties["outcome"]["description"] = (
            "Complete natural-language user request with every material detail, in the source language. "
            "Never a category name, code or underscore-separated identifier."
        )
        properties["value_review"] = {"type": "boolean", "description": properties["value_review"]["description"]}
        properties["source_evidence"] = {"$ref": "#/$defs/ResponsibilitySourceEvidence"}
        schema["$defs"]["CognitiveResponsibilityProposal"] = {
            "type": "object", "additionalProperties": False,
            "properties": properties, "required": list(fields),
        }
        schema["properties"]["responsibilities"]["maxItems"] = 12
        uncertainty = schema["$defs"]["UserMeaningUncertainty"]
        uncertainty["properties"] = {
            name: uncertainty["properties"][name]
            for name in ("local_ref", "kind", "description", "responsibility_refs")
        }
        uncertainty["required"] = [
            "local_ref", "kind", "description", "responsibility_refs"
        ]
        uncertainty["properties"]["local_ref"] = {
            "type": "string", "enum": [f"u{i}" for i in range(1, 13)],
        }
        uncertainty["properties"]["responsibility_refs"]["items"] = {
            "type": "string", "enum": [f"r{i}" for i in range(1, 13)],
        }
        schema["properties"]["meaning_uncertainties"]["maxItems"] = 12
        activation = schema["$defs"]["CognitiveActivationRequest"]
        activation["properties"] = {
            name: activation["properties"][name]
            for name in ("authority", "responsibility_refs")
        }
        activation["required"] = [
            "authority", "responsibility_refs"
        ]
        activation["properties"]["authority"] = {
            "type": "string",
            "enum": ["goal_association", "planner"],
        }
        activation["properties"]["responsibility_refs"]["items"] = {
            "type": "string", "enum": [f"r{i}" for i in range(1, 13)],
        }
        schema["properties"]["cognitive_requests"]["description"] = (
            "Bounded non-standing cognitive activation requests. Runtime mechanically wakes "
            "Social Cognition once for every fresh admitted addressed turn, so UMI must not "
            "encode that standing activation. Select Goal Association and/or Planner only "
            "when their own cognition is useful for the accepted meaning."
        )
        schema["properties"]["cognitive_requests"]["minItems"] = 0
        schema["properties"]["cognitive_requests"]["maxItems"] = 2
        token_refs = [token["ref"] for token in _source_tokens(admitted_turn)]
        if token_refs:
            # Each Responsibility names the first and last token of the words it depends
            # on. Only the end is required: an absent start is derived from the previous
            # cited end, so end-only output still reads as before. Spans may share words
            # (news and the feeling about it in one clause); provenance is where the
            # words are, not a partition of the turn.
            schema["$defs"]["ResponsibilitySourceEvidence"] = {
                "type": "object",
                "properties": {
                    "source_start_token_ref": {"type": "string", "enum": token_refs},
                    "source_end_token_ref": {"type": "string", "enum": token_refs},
                },
                "required": ["source_end_token_ref"],
                "additionalProperties": False,
            }
        return schema

    def build_interpretation_payload(
        self, request: UserMeaningInterpretationRequest
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "think": False,
            "messages": [
                {"role": "system", "content": self.build_system_prompt(request)},
                {"role": "user", "content": self.build_interpretation_user_prompt(request)},
            ],
            "options": {
                "temperature": 0,
                "top_p": 0.9,
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
            },
            "format": self._user_meaning_interpretation_response_schema(admitted_turn=request.text),
        }
        if self.keep_alive:
            payload["keep_alive"] = self.keep_alive
        return payload

    def build_deep_interpretation_payload(
        self, request: UserMeaningInterpretationRequest,
    ) -> dict[str, Any]:
        """One source-based depth delegation; never review a previous UMI answer."""
        payload = self.build_interpretation_payload(request)
        payload["model"] = self.deep_model
        payload["messages"][0]["content"] += (
            "\n\nDeep User Meaning Interpretation: resolve consequential ambiguity from the "
            "original turn and bounded context only. Preserve uncertainty when that "
            "evidence is insufficient. Keep the same human-meaning-only contract. Missing "
            "capability inputs and execution choices belong to Planner."
        )
        return payload

    @staticmethod
    def _requires_deep_semantic_interpretation(
        decision: UserMeaningInterpretationDecision,
    ) -> bool:
        """Escalate only genuinely unresolved meaning within UMI authority.

        A schema-valid compound result is not ambiguous merely because it preserves
        multiple independently satisfiable outcomes. Source-provenance
        validation protects the handoff; Planner owns HOW
        complexity after the accepted WHAT handoff.
        """

        return bool(decision.meaning_uncertainties)

    @staticmethod
    def _validate_interpretation_content(
        request: UserMeaningInterpretationRequest,
        content: str,
        *,
        response_schema: dict[str, Any] | None = None,
    ) -> UserMeaningInterpretationDecision:
        parsed = _extract_json_object(content)
        if "cognitive_requests" not in parsed:
            raise ValueError("UMI model output must author cognitive_requests")
        if set(parsed) - {
            "confidence", "responsibilities", "meaning_uncertainties",
            "cognitive_requests",
        }:
            raise _UserMeaningInterpretationAuthorityViolation(
                "UMI output contains fields outside meaning/cognitive-orchestration authority"
            )
        proposals = parsed.get("responsibilities")
        fields = {
            "local_ref", "outcome", "value_review", "confidence", "source_evidence",
        }
        required_fields = fields
        for item in proposals if isinstance(proposals, list) else []:
            if not isinstance(item, dict):
                continue  # Closed DTO handles malformed objects.
            if set(item) - fields:
                raise _UserMeaningInterpretationAuthorityViolation(
                    "UMI owns contextual human meaning only; downstream fields are forbidden: "
                    + ",".join(sorted(set(item) - fields))
                )
            if "source_evidence" not in item:
                raise ValueError("UMI Responsibility lacks source_evidence")
            if required_fields - set(item):
                raise ValueError("UMI requires authored meaning, value_review, confidence and source evidence")
            if not isinstance(item.get("value_review"), bool):
                raise ValueError("UMI Responsibility must state value_review")
            for name in ("local_ref", "outcome"):
                if not isinstance(item[name], str) or not item[name].strip():
                    raise ValueError(f"User Meaning Interpretation requires authored {name}")
            if item["local_ref"] not in {f"r{i}" for i in range(1, 13)}:
                raise ValueError("UMI requires a declared turn-local Responsibility reference")
            if isinstance(item["confidence"], bool) or not isinstance(item["confidence"], (int, float)):
                raise ValueError("UMI requires numeric Responsibility confidence")
        for activation in parsed.get("cognitive_requests") or []:
            if isinstance(activation, dict) and set(activation) - {"authority", "responsibility_refs"}:
                raise _UserMeaningInterpretationAuthorityViolation(
                    "UMI cognitive activation contains downstream rationale or fields"
                )
        _derive_source_span_starts(request, parsed)
        decision = UserMeaningInterpretationDecision.model_validate(parsed)
        _validate_primary_source_evidence(request, parsed)
        return decision

    async def _accept_or_deepen_interpretation(
        self,
        request: UserMeaningInterpretationRequest,
        decision: UserMeaningInterpretationDecision,
    ) -> UserMeaningInterpretationDecision:
        if not self._requires_deep_semantic_interpretation(decision):
            return decision
        logger.info(
            "user_meaning_interpretation_deep_escalation sid=%s reason=%s",
            request.sid,
            "material_semantic_uncertainty",
        )
        try:
            payload = self.build_deep_interpretation_payload(request)
            data = await self._chat_logged(
                payload,
                stage="user_meaning_interpretation_deep",
                request=request,
            )
            decision = self._validate_interpretation_content(
                request,
                str(data.get("message", {}).get("content") or ""),
                response_schema=payload["format"],
            )
            return decision
        except Exception as exc:
            raise InterpretationUnavailableError(
                "invalid_deep_user_meaning_interpretation: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

    async def interpret_user_meaning(
        self, request: UserMeaningInterpretationRequest
    ) -> UserMeaningInterpretationDecision:
        try:
            payload = self.build_interpretation_payload(request)
            data = await self._chat_logged(
                payload,
                stage="user_meaning_interpretation",
                request=request,
            )
        except Exception as exc:
            raise InterpretationUnavailableError(
                f"user_meaning_interpreter_error:{type(exc).__name__}: {exc}"
            ) from exc

        content = str(data.get("message", {}).get("content") or "")
        try:
            decision = self._validate_interpretation_content(request, content, response_schema=payload["format"])
            return await self._accept_or_deepen_interpretation(request, decision)
        except _UserMeaningInterpretationSemanticStructureViolation as exc:
            logger.warning(
                "Fast User Meaning Interpretation lost primary semantic/source structure "
                "sid=%s error=%s; failing closed",
                request.sid,
                exc,
            )
            raise InterpretationUnavailableError(
                "invalid_primary_user_meaning_interpretation_semantics: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

        except _UserMeaningInterpretationAuthorityViolation as exc:
            logger.warning(
                "Fast User Meaning Interpretation crossed semantic authority sid=%s "
                "error=%s; failing closed",
                request.sid,
                exc,
            )
            raise InterpretationUnavailableError(
                "invalid_primary_user_meaning_interpretation_authority: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

        except (ValueError, ValidationError) as exc:
            logger.warning(
                "Invalid WHAT-only User Meaning Interpretation DTO sid=%s error=%s "
                "content=%r; failing closed",
                request.sid,
                exc,
                content[:500],
            )
            raise InterpretationUnavailableError(
                "invalid_primary_user_meaning_interpretation_contract: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

    def _log_payload_profile(
        self,
        payload: dict[str, Any],
        *,
        stage: str,
        request: UserMeaningInterpretationRequest | None = None,
    ) -> None:
        system_text, user_text, all_text = _payload_message_texts(payload)
        profile = {
            "stage": stage,
            "compute_class": user_meaning_interpreter_compute_class(stage).value,
            "sid": request.sid if request is not None else None,
            "model": payload.get("model"),
            "prompt_chars": self._payload_prompt_chars(payload),
            "system_chars": len(system_text),
            "user_chars": len(user_text),
            "system_hash": _short_hash(system_text),
            "user_hash": _short_hash(user_text),
            "num_predict": (payload.get("options") or {}).get("num_predict"),
            "num_ctx": (payload.get("options") or {}).get("num_ctx"),
            "what_only_contract": all(
                token in all_text
                for token in ("WHAT", "responsibilities", "meaning_uncertainties")
            ),
            "capability_catalog_present": "Common Ability Catalog" in all_text,
        }
        logger.info("user_meaning_interpreter_prompt_profile %s", _json_log(profile, max_chars=2200))
        if self.debug_prompt:
            logger.info(
                "user_meaning_interpreter_prompt_debug stage=%s sid=%s system=%r user=%r",
                stage,
                request.sid if request is not None else None,
                system_text[:12000],
                user_text[:12000],
            )

    def _log_response_summary(
        self,
        data: dict[str, Any],
        *,
        stage: str,
        request: UserMeaningInterpretationRequest | None = None,
    ) -> None:
        content = str(data.get("message", {}).get("content") or "")
        parsed: dict[str, Any] | None = None
        try:
            parsed = _extract_json_object(content)
        except (ValueError, json.JSONDecodeError):
            pass
        summary = {
            "stage": stage,
            "sid": request.sid if request is not None else None,
            "model": data.get("model"),
            "done": data.get("done"),
            "done_reason": data.get("done_reason"),
            "prompt_eval_count": data.get("prompt_eval_count"),
            "eval_count": data.get("eval_count"),
            "json_object": parsed is not None,
            "responsibility_count": len(parsed.get("responsibilities") or []) if parsed else None,
            "confidence": parsed.get("confidence") if parsed else None,
            "meaning_uncertainty_count": len(parsed.get("meaning_uncertainties") or []) if parsed else None,
            "forbidden_fields": sorted(
                field for field in _FORBIDDEN_MODEL_OUTPUT_FIELDS if parsed and field in parsed
            ),
        }
        logger.info("user_meaning_interpreter_llm_raw_summary %s", _json_log(summary, max_chars=2200))
        if self.debug_raw_output:
            logger.info(
                "user_meaning_interpreter_llm_raw_output stage=%s sid=%s raw=%r",
                stage,
                request.sid if request is not None else None,
                content[:8000],
            )

    async def warm_model(self, *, timeout_s: float | None = None) -> dict[str, Any]:
        return await warm_model_client(self.warm, num_ctx=self.num_ctx, timeout_s=timeout_s)

    async def _chat(self, payload: dict[str, Any], *, stage: str, turn_id: str | None = None) -> dict[str, Any]:
        client = self.deeper if stage == "user_meaning_interpretation_deep" else self.primary
        messages = payload["messages"]
        system = messages[0]["content"] if messages[0]["role"] == "system" else None
        result = await client.generate(
            messages[-1]["content"], system=system, options=payload["options"],
            response_format=payload.get("format", "text"), prompt_family=stage,
            turn_id=turn_id, completion_evidence=True,
        )
        if not isinstance(result, dict):
            raise ValueError("Missing inference completion evidence")
        return result

    async def _chat_logged(
        self, payload: dict[str, Any], *, stage: str,
        request: UserMeaningInterpretationRequest | None = None,
    ) -> dict[str, Any]:
        self._log_payload_profile(payload, stage=stage, request=request)
        data = await self._chat(payload, stage=stage, turn_id=request.sid if request else None)
        self._log_response_summary(data, stage=stage, request=request)
        return data

    @staticmethod
    def _payload_prompt_chars(payload: dict[str, Any]) -> int:
        total = 0
        for message in payload.get("messages") or []:
            if isinstance(message, dict):
                total += len(str(message.get("content") or ""))
        return total
