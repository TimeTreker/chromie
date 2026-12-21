from __future__ import annotations

import hashlib
import json
import logging
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Callable

from shared.chromie_contracts.situation import (
    CURRENT_SPEAKER_RELATION,
    SituationInterpretation,
    SituationProjection,
    SituationSourceRef,
)
from shared.chromie_contracts.user_turn import (
    ContextReference,
    GatewayContextSnapshot,
)

from .input_normalization import aware_clock_now
from .protective_reflex import GatewayTurnCapture


logger = logging.getLogger(__name__)
_PerceptionRead = Callable[[], tuple[datetime, SituationSourceRef, tuple[SituationInterpretation, ...]] | None]


class ContextAssembly:
    """Build one bounded, source-attributed context snapshot before admission."""

    CONTEXT_SOURCES = {
        "conversation_id": "orchestrator.conversation_state",
        "session_memory": "orchestrator.conversation_state",
        "history": "orchestrator.conversation_state",
        "pending_tasks": "orchestrator.conversation_state",
        "active_pending_tasks": "orchestrator.conversation_state",
        "active_task_contexts": "orchestrator.conversation_state",
        "active_task_snapshots": "orchestrator.conversation_state",
        "active_goal_snapshots": "orchestrator.conversation_state",
        "working_goal_memory": "orchestrator.conversation_state",
        "long_term_goal_memory": "orchestrator.conversation_state",
        "user_meaning_goal_context": "orchestrator.conversation_state",
        "goal_association_candidates": "orchestrator.conversation_state",
        "recent_goal_snapshots": "orchestrator.conversation_state",
        "current_task_context": "orchestrator.conversation_state",
        "interaction_engagement": "orchestrator.attention_policy",
        "interaction_context": "orchestrator.interaction_ledger",
        "mind": "orchestrator.mind",
        "robot_state": "orchestrator.runtime_state",
        "recent_tool_evidence": "orchestrator.conversation_state",
        "verified_tool_memory_index": "orchestrator.conversation_state",
        "discourse_referents": "orchestrator.conversation_state",
        "discourse_focus": "orchestrator.conversation_state",
    }

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._perception: dict[str, tuple[int, _PerceptionRead]] = {}

    def register_perception_source(
        self, owner: str, *, max_age_ms: int, read: _PerceptionRead,
    ) -> None:
        """Host-only binding to an adapter's non-blocking, disclosure-safe local snapshot."""
        if not isinstance(owner, str) or not owner or len(owner) > 160 or owner != " ".join(owner.split()):
            raise ValueError("invalid perception owner")
        if owner in self._perception or len(self._perception) >= 8:
            raise ValueError("duplicate perception owner or full source budget")
        if type(max_age_ms) is not int or max_age_ms < 1 or not callable(read):
            raise ValueError("perception source requires a positive age limit and a reader")
        self._perception[owner] = (max_age_ms, read)

    def _capture_perception(
        self, context: dict[str, Any], *, turn_id: str, now: datetime, capacity: int,
    ) -> list[ContextReference]:
        """Admit optional observations whole. Never overwrite the Host's existing scene."""
        references: list[ContextReference] = []
        if not self._perception:
            return references
        previous = context.get("situation")
        scene = SituationProjection.model_validate(previous) if previous is not None else None
        sources = list(scene.source_refs) if scene else []
        facts = list(scene.interpretations) if scene else []
        for owner, (age_limit, read) in self._perception.items():
            if len(references) >= capacity or len(facts) >= 12 or len(sources) >= 16:
                logger.debug("context_source owner=%s omitted=capacity", owner)
                continue
            try:
                sample = read()
                if sample is None:
                    continue
                observed, source, rows = sample
                if not isinstance(observed, datetime) or observed.utcoffset() is None:
                    raise ValueError("unbound observation time")
                age = (now - observed).total_seconds() * 1000
                if not 0 <= age <= age_limit:
                    logger.debug("context_source owner=%s omitted=age", owner)
                    continue
                if not isinstance(source, SituationSourceRef) or source.kind != "perception" or source.owner != owner:
                    raise ValueError("invalid perception provenance")
                if any(ref.owner == owner or ref.reference_id == source.reference_id for ref in sources):
                    raise ValueError("conflicting perception source")
                if not isinstance(rows, tuple) or not rows or len(rows) + len(facts) > 12:
                    raise ValueError("invalid observation count")
                seen = {fact.interpretation_id for fact in facts}
                for row in rows:
                    if (not isinstance(row, SituationInterpretation)
                            or row.source_refs != [source.reference_id] or row.relevance_goal_ids
                            or row.interpretation_id in seen or row.relation == CURRENT_SPEAKER_RELATION
                            or row.epistemic_status != "established"):
                        raise ValueError("invalid observation binding")
                    seen.add(row.interpretation_id)
                reference = ContextReference(
                    context_type="situation", source=owner, captured_at=observed,
                    reference_id="ctx_perception_" + hashlib.sha256(
                        source.reference_id.encode("utf-8")
                    ).hexdigest()[:24], freshness="current", age_ms=int(age),
                )
            except (LookupError, OSError, RuntimeError, TypeError, ValueError) as exc:
                # An optional adapter may fail independently. Its exception
                # message can contain private measurements or account data.
                logger.warning("context_source owner=%s omitted=%s", owner, type(exc).__name__)
                continue
            references.append(reference)
            sources.append(source)
            facts.extend(rows)
        if references:
            data = scene.semantic_payload() if scene else {}
            data.update(turn_id=turn_id, source_refs=sources, interpretations=facts)
            context["situation"] = SituationProjection.create(**data).prompt_projection()
        return references

    def assemble(
        self,
        capture: GatewayTurnCapture,
        context: dict[str, Any] | None,
    ) -> GatewayContextSnapshot:
        copied = self.project_context(context)
        captured_at = aware_clock_now(self._clock)
        references = self._references(copied, captured_at=captured_at)
        augmented = dict(copied)
        extra = self._capture_perception(
            augmented, turn_id=capture.turn_id, now=captured_at, capacity=32 - len(references),
        )
        encoded = self._encode(augmented)
        if extra and len(encoded) > 262144:
            # Optional scene observations may not displace required turn state.
            logger.warning("context_source omitted=snapshot_budget count=%d", len(extra))
            encoded = self._encode(copied)
        else:
            copied = augmented
            references = (*references, *extra)
        return GatewayContextSnapshot(
            turn_id=capture.turn_id,
            session_id=capture.session_id,
            conversation_id=capture.conversation_id,
            captured_at=captured_at,
            context=copied,
            references=references,
            digest=hashlib.sha256(encoded).hexdigest(),
        )

    @staticmethod
    def _encode(context: dict[str, Any]) -> bytes:
        return json.dumps(
            context, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
        ).encode("utf-8")

    @classmethod
    def project_context(
        cls,
        context: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Remove duplicate aggregate state before creating the bounded snapshot.

        ``VoiceAssistant.build_context`` retains the complete Conversation State
        aggregate for downstream compatibility while also publishing the leaf
        projections used by the maintained Core. Copying both into the Gateway
        snapshot double-counts the same semantic state and lets a bounded
        conversation grow past the snapshot byte contract. Context Assembly owns
        this projection for Gateway and Social Cognition
        ingress: top-level leaf owners win, while aggregate-only legacy
        callers are mechanically flattened without reinterpreting their meaning.
        """

        source = context if isinstance(context, dict) else {}
        conversation = source.get("conversation")
        projected = {
            key: deepcopy(value)
            for key, value in source.items()
            if key
            not in {
                "conversation",
                # These values are already owned by the retained ``mind`` object.
                "core_principles",
                "long_term_goals",
                "experience_tuning_policy",
                # These values are already owned by ``session_memory``.
                "memory_summary",
                "extracted_memory",
                # Full retained task history is not Gateway/Core ingress state;
                # active snapshots/context carry the current continuity evidence.
                "task_contexts",
            }
        }
        if isinstance(conversation, dict):
            for key in cls.CONTEXT_SOURCES:
                if key in projected or key not in conversation:
                    continue
                projected[key] = deepcopy(conversation[key])
        # Legacy callers may supply these facts without their canonical owner.
        # Removing an absent owner's only projection would lose required facts.
        for owner, leaves in {
            "mind": ("core_principles", "long_term_goals", "experience_tuning_policy"),
            "session_memory": ("memory_summary", "extracted_memory"),
        }.items():
            if owner not in projected:
                for key in leaves:
                    if key in source:
                        projected[key] = deepcopy(source[key])
        return projected

    def _references(
        self,
        context: dict[str, Any],
        *,
        captured_at: datetime,
    ) -> tuple[ContextReference, ...]:
        references: list[ContextReference] = []
        for context_type, source in self.CONTEXT_SOURCES.items():
            if context_type not in context:
                continue
            value = context.get(context_type)
            digest = hashlib.sha256(
                json.dumps(
                    value,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                ).encode("utf-8")
            ).hexdigest()[:20]
            references.append(
                ContextReference(
                    context_type=context_type,
                    reference_id=f"ctx_{context_type}_{digest}",
                    source=source,
                    captured_at=captured_at,
                    freshness="current",
                    age_ms=0,
                )
            )
        return tuple(references)


__all__ = ["ContextAssembly"]
