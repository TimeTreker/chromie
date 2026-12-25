from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import logging
import os
import re
import time
from collections import deque
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Iterable, Literal, cast

from orchestrator.runtime.memory_embeddings import MemoryVectorCache
from shared.chromie_contracts.memory import resolve_memory_cognitive_roles
from shared.chromie_runtime.atomic_files import atomic_write_json


logger = logging.getLogger("chromie.orchestrator.memory")


MemoryDisclosureScope = Literal[
    "legacy_context",
    "public",
    "shared_with_audience",
    "private",
    "unknown",
    "self_context",
]
_RELATIONAL_MEMORY_KINDS = {
    "person_identity",
    "person_relationship",
    "shared_experience",
    "relationship_interpretation",
    "interaction_boundary",
}
_DISCLOSURE_SCOPES = {
    "legacy_context",
    "public",
    "shared_with_audience",
    "private",
    "unknown",
    "self_context",
}


def _normalized_refs(value: Iterable[str] | None, *, limit: int = 16) -> list[str]:
    out: list[str] = []
    for item in list(value or [])[:limit]:
        text = compact_text(str(item or ""), limit=160)
        if text and text not in out:
            out.append(text)
    return out


def resolved_audience(value: Iterable[str] | None) -> list[str]:
    """A partial, truncated or malformed audience cannot establish disclosure."""
    if not isinstance(value, Iterable) or isinstance(value, (str, bytes, Mapping)):
        return []
    refs: dict[str, None] = {}
    for ref in value:
        if not isinstance(ref, str) or not ref or len(ref) > 160 or ref != " ".join(ref.split()):
            return []
        refs[ref] = None
        if len(refs) > 16:
            return []
    return list(refs)


def _memory_audience(entry: Mapping[str, Any]) -> frozenset[str] | None:
    """None means unrestricted local recall. An empty grant allows nobody."""
    scope = str(entry.get("disclosure_scope") or "legacy_context").strip()
    if scope in {"legacy_context", "public", "self_context"}:
        return None
    if scope == "shared_with_audience":
        return frozenset(resolved_audience(entry.get("audience_refs")))
    return frozenset()


def inherited_memory_audience(entries: Iterable[Mapping[str, Any]]) -> frozenset[str] | None:
    """Bound a proposal by every Memory input visible to its author."""
    allowed = None
    for entry in entries:
        grant = _memory_audience(entry)
        if grant is not None:
            allowed = grant if allowed is None else allowed & grant
    return allowed


def _memory_prompt_visible(
    entry: dict[str, Any],
    *,
    audience_refs: set[str],
) -> bool:
    """Apply conservative disclosure policy before Memory reaches a model prompt.

    Entries without privacy metadata keep the original disclosure behavior. Privacy-aware relational entries
    default to ``unknown`` and therefore stay out of ordinary model context until an
    owner supplies an explicit disclosure scope. ``shared_with_audience`` requires the
    caller to resolve the complete current audience; an empty/partial audience never
    widens disclosure.
    """

    allowed = _memory_audience(entry)
    return allowed is None or (bool(audience_refs) and audience_refs.issubset(allowed))


def now_ms() -> float:
    return time.time() * 1000.0


def compact_text(text: str | None, *, limit: int = 220) -> str:
    value = " ".join(str(text or "").strip().split())
    if len(value) > limit:
        return value[:limit].rstrip() + "..."
    return value


def _memory_id(scope: str, kind: str, text: str, key: str | None = None) -> str:
    identity = key or text.casefold()
    digest = hashlib.sha1(f"{scope}:{kind}:{identity}".encode("utf-8")).hexdigest()[:12]
    return f"mem_{digest}"


def _activation_tokens(values: Iterable[str]) -> set[str]:
    """Return a bounded lexical cue set for deterministic memory activation.

    This is intentionally not semantic authority. Latin-like text contributes
    word tokens; CJK text contributes adjacent character pairs so an older
    memory can be activated by a shared entity phrase without a vector store or
    a second model call.
    """

    tokens: dict[str, None] = {}
    for raw in list(values)[:32]:
        value = compact_text(str(raw or ""), limit=320).casefold()
        if not value:
            continue
        for token in re.findall(r"[a-z0-9_][a-z0-9_.:-]*", value):
            if len(token) >= 2:
                tokens.setdefault(token[:80])
        cjk = "".join(
            char
            for char in value
            if "\u3400" <= char <= "\u9fff"
        )
        for index in range(max(0, len(cjk) - 1)):
            tokens.setdefault(cjk[index : index + 2])
        if len(cjk) == 1:
            tokens.setdefault(cjk)
        if len(tokens) >= 96:
            break
    return set(list(tokens)[:96])


def _memory_prompt_activation_score(
    entry: dict[str, Any],
    *,
    activation_tokens: set[str],
    activation_subject_refs: set[str],
) -> tuple[int, float]:
    text_tokens = _activation_tokens(
        [
            str(entry.get("kind") or ""),
            str(entry.get("key") or ""),
            str(entry.get("relation") or ""),
            str(entry.get("text") or ""),
        ]
    )
    overlap = activation_tokens & text_tokens
    key_tokens = _activation_tokens([str(entry.get("key") or "")])
    key_overlap = activation_tokens & key_tokens
    subject_refs = {
        compact_text(str(item), limit=160)
        for item in entry.get("subject_refs") or []
        if compact_text(str(item), limit=160)
    }
    subject_overlap = activation_subject_refs & subject_refs
    if not overlap and not subject_overlap:
        return 0, 0.0
    confidence = max(0.0, min(1.0, float(entry.get("confidence") or 0.0)))
    return (
        len(subject_overlap),
        float(len(overlap))
        + (2.0 * len(key_overlap))
        + (0.1 * confidence)
    )


def rank_memory_prompt_entries(
    entries: Iterable[dict[str, Any]],
    *,
    activation_texts: Iterable[str] | None = None,
    activation_subject_refs: Iterable[str] | None = None,
    audience_refs: Iterable[str] | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Select bounded, disclosure-safe Memory by current context, then recency.

    Exact structured subject references outrank lexical coincidence so a trusted
    Situation about ``person:dad`` can activate older public/shared relationship Memory
    even when the current observation text does not repeat the person's name. Privacy
    filtering happens before ranking and is mechanical; it never infers an audience.
    """

    bounded_limit = max(0, int(limit))
    if bounded_limit == 0:
        return []
    resolved_audience_refs = set(resolved_audience(audience_refs))
    items = [
        dict(item)
        for item in entries
        if isinstance(item, dict)
        and _memory_prompt_visible(
            item,
            audience_refs=resolved_audience_refs,
        )
    ]
    return _rank_visible(items, activation_texts, activation_subject_refs, bounded_limit, [0.0] * len(items))


def _rank_visible(
    items: list[dict[str, Any]], activation_texts: Iterable[str] | None,
    activation_subject_refs: Iterable[str] | None, bounded_limit: int, similarities: list[float],
) -> list[dict[str, Any]]:
    if not items or bounded_limit <= 0:
        return []
    activation_tokens = _activation_tokens(list(activation_texts or []))
    resolved_subject_refs = set(
        _normalized_refs(activation_subject_refs, limit=16)
    )
    if not activation_tokens and not resolved_subject_refs and not any(similarities):
        return items[-bounded_limit:]

    ranked: list[tuple[tuple[int, float], int, dict[str, Any]]] = []
    unmatched: list[tuple[int, dict[str, Any]]] = []
    for index, item in enumerate(items):
        score = _memory_prompt_activation_score(
            item,
            activation_tokens=activation_tokens,
            activation_subject_refs=resolved_subject_refs,
        )
        # Subject identity is always the primary sort key. A perfect cosine
        # adds at most the weight of a single exact key token (one plus two).
        score = (score[0], score[1] + 3.0 * similarities[index])
        if score > (0, 0.0):
            ranked.append((score, index, item))
        else:
            unmatched.append((index, item))
    ranked.sort(key=lambda row: (row[0], row[1]), reverse=True)
    # Preserve relevance order, including exact Situation subjects. In a full
    # shared window, reserve the best matching entry for each represented
    # role before filling the remaining slots. Unmatched rows get no quota.
    chosen = set(range(min(len(ranked), bounded_limit)))
    if len(ranked) > bounded_limit and bounded_limit >= 3:
        covered: set[str] = set()
        reserved: set[int] = set()
        for position, (_score, _index, item) in enumerate(ranked):
            roles = set(resolve_memory_cognitive_roles(
                kind=str(item.get("kind") or "note"),
                cognitive_roles=item.get("cognitive_roles"),
            ))
            if roles - covered:
                reserved.add(position)
                covered.update(roles)
            if len(covered) == 3:
                break
        chosen = reserved.union(sorted(chosen - reserved)[:bounded_limit - len(reserved)])
    selected = [ranked[i][2] for i in sorted(chosen)]
    if len(selected) < bounded_limit:
        selected.extend(
            item
            for _index, item in reversed(unmatched)
            if item not in selected
        )
    selected = selected[:bounded_limit]
    logger.debug(
        "memory_activation visible=%d matched=%d selected=%d capacity=%d",
        len(items), len(ranked), len(selected), bounded_limit,
    )
    return selected


_MAX_SUPPORT_GROUPS = 32
_MAX_SUPPORT_SOURCES = 256


@dataclass(frozen=True)
class MemorySupport:
    """One sufficient set of Host inputs. Every member is required together."""

    entry_ids: frozenset[str] = frozenset()
    turn_sids: frozenset[str] = frozenset()
    expires_ms: float | None = None

    def combined(self, other: MemorySupport) -> MemorySupport:
        deadlines = (self.expires_ms, other.expires_ms)
        return MemorySupport(
            self.entry_ids | other.entry_ids, self.turn_sids | other.turn_sids,
            min((t for t in deadlines if t is not None), default=None),
        )


@dataclass
class MemoryEntry:
    scope: str
    kind: str
    text: str
    key: str | None = None
    confidence: float = 0.8
    relation: str | None = None
    subject_refs: list[str] = field(default_factory=list)
    source_person_refs: list[str] = field(default_factory=list)
    source_ref_ids: list[str] = field(default_factory=list)
    audience_refs: list[str] = field(default_factory=list)
    disclosure_scope: MemoryDisclosureScope | None = None
    source_turn_ids: list[str] = field(default_factory=list)
    source_sids: list[str] = field(default_factory=list)
    created_ms: float = field(default_factory=now_ms)
    updated_ms: float = field(default_factory=now_ms)
    update_kind: Literal["correct", "withdraw"] | None = None
    update_history: list[dict[str, Any]] = field(default_factory=list)
    expires_ms: float | None = None
    persistence_policy: str = "ephemeral"
    consent_basis: str | None = None
    cognitive_roles: list[str] | None = None
    safety_note: str = "Memory guides interpretation only; it does not authorize side effects."
    id: str | None = None
    # Host-only ephemeral provenance. Never export this to profiles or prompts.
    _support: tuple[tuple[MemorySupport, MemoryEntry], ...] = field(default=(), init=False, repr=False)

    def __post_init__(self) -> None:
        self.scope = compact_text(self.scope or "session", limit=40)
        self.kind = compact_text(self.kind or "note", limit=60)
        self.key = compact_text(self.key, limit=120) if self.key else None
        self.text = compact_text(self.text, limit=260)
        self.confidence = max(0.0, min(1.0, float(self.confidence)))
        self.relation = compact_text(self.relation, limit=120) if self.relation else None
        self.subject_refs = _normalized_refs(self.subject_refs)
        self.source_person_refs = _normalized_refs(self.source_person_refs)
        self.source_ref_ids = _normalized_refs(self.source_ref_ids)
        self.audience_refs = resolved_audience(self.audience_refs)
        self.cognitive_roles = list(
            resolve_memory_cognitive_roles(
                kind=self.kind,
                cognitive_roles=self.cognitive_roles,
            )
        )
        structured_social = bool(
            self.kind in _RELATIONAL_MEMORY_KINDS
            or self.relation
            or self.subject_refs
            or self.source_person_refs
            or self.audience_refs
        )
        disclosure_scope = str(self.disclosure_scope or "").strip()
        if not disclosure_scope:
            disclosure_scope = "unknown" if structured_social else "legacy_context"
        if disclosure_scope not in _DISCLOSURE_SCOPES:
            raise ValueError(f"unsupported memory disclosure scope: {disclosure_scope}")
        if disclosure_scope == "shared_with_audience" and not self.audience_refs:
            raise ValueError(
                "shared_with_audience Memory requires explicit audience_refs"
            )
        if structured_social and not self.subject_refs:
            raise ValueError(
                "structured relational Memory requires at least one subject_ref"
            )
        self.disclosure_scope = cast(MemoryDisclosureScope, disclosure_scope)
        if self.update_history:
            # Only locally stored event types and instants can survive reload.
            self.update_history = [
                {"kind": event["kind"], "at_ms": event["at_ms"]}
                for event in self.update_history[-8:]
                if isinstance(event, dict) and event.get("kind") in ("correct", "withdraw", "replace")
                and type(event.get("at_ms")) in (int, float) and 0 < event["at_ms"] < 253402214400000
            ]
        if self.update_kind and not self.update_history:
            # Older profiles knew only the most recent operation.
            self.record_update(self.update_kind)
        if not self.id:
            semantic_identity = "|".join(
                [
                    *self.subject_refs,
                    self.relation or "",
                    disclosure_scope,
                ]
            )
            identity_text = (
                f"{self.text}|{semantic_identity}"
                if semantic_identity.strip("|")
                else self.text
            )
            scoped_key = self.key
            if self.key and self.relation == SELF_FACT_RELATION:
                scoped_key = json.dumps([self.key, self.subject_refs, self.audience_refs], separators=(",", ":"))
            elif self.is_relational:
                scoped_key = json.dumps(
                    [self.key or self.text.casefold(), self.disclosure_identity()],
                    separators=(",", ":"),
                )
            self.id = _memory_id(self.scope, self.kind, identity_text, scoped_key)

    def disclosure_identity(self) -> tuple[Any, ...]:
        """Keyed updates and duplicate evidence must refer to the same people."""
        return (self.relation, self.disclosure_scope, sorted(self.subject_refs or []),
                sorted(self.audience_refs or []), sorted(self.source_person_refs or []))

    @property
    def is_relational(self) -> bool:
        return bool(
            self.kind in _RELATIONAL_MEMORY_KINDS
            or self.relation
            or self.subject_refs
            or self.source_person_refs
            or self.audience_refs
        )

    def merge_source(self, *, sid: str | None = None, turn_id: str | None = None) -> None:
        if sid and sid not in self.source_sids:
            self.source_sids.append(sid)
            self.source_sids = self.source_sids[-8:]
        if turn_id and turn_id not in self.source_turn_ids:
            self.source_turn_ids.append(turn_id)
            self.source_turn_ids = self.source_turn_ids[-8:]
        self.updated_ms = now_ms()

    def record_update(self, kind: Literal["correct", "withdraw", "replace"]) -> None:
        """Keep the change to this record separate from its replaceable value."""
        self.update_history = [*self.update_history[-7:], {"kind": kind, "at_ms": self.updated_ms}]

    def to_dict(self) -> dict[str, Any]:
        return {
            **({"update_kind": self.update_kind} if self.update_kind else {}),
            **({"update_history": copy.deepcopy(self.update_history)} if self.update_history else {}),
            "id": self.id,
            "scope": self.scope,
            "kind": self.kind,
            "key": self.key,
            "text": self.text,
            "confidence": self.confidence,
            "relation": self.relation,
            "subject_refs": list(self.subject_refs),
            "source_person_refs": list(self.source_person_refs),
            "source_ref_ids": list(self.source_ref_ids),
            "audience_refs": list(self.audience_refs),
            "disclosure_scope": self.disclosure_scope,
            "source_turn_ids": list(self.source_turn_ids),
            "source_sids": list(self.source_sids),
            "created_ms": self.created_ms,
            "updated_ms": self.updated_ms,
            "expires_ms": self.expires_ms,
            "persistence_policy": self.persistence_policy,
            "consent_basis": self.consent_basis,
            "cognitive_roles": list(self.cognitive_roles or []),
            "safety_note": self.safety_note,
        }

    def to_prompt_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "source_turn_ids": list(self.source_turn_ids),
            "source_sids": list(self.source_sids),
            "persistence_policy": self.persistence_policy,
            "consent_basis": self.consent_basis,
            "expires_ms": self.expires_ms,
            "created_ms": self.created_ms,
            "updated_ms": self.updated_ms,
            "scope": self.scope,
            "kind": self.kind,
            "key": self.key,
            "text": self.text,
            "confidence": self.confidence,
            "cognitive_roles": list(self.cognitive_roles or []),
        }
        if self.update_history:
            labels = {"correct": "The speaker corrected this fact", "withdraw": "The speaker withdrew this fact",
                      "replace": "The recorded value was replaced"}
            events = []
            for event in self.update_history:
                instant = datetime.fromtimestamp(event["at_ms"] / 1000, timezone.utc).astimezone().isoformat()
                events.append(f"{labels[event['kind']]} at {instant}.")
            history = " ".join(events)
            if self.update_kind:
                payload["update_kind"] = self.update_kind
                payload["text"] = history + (
                    " Its contents are no longer retained." if self.update_kind == "withdraw"
                    else f" Current statement: {self.text}"
                )
            else:
                # A keyed store replaces the value, but is not evidence that
                # the speaker explicitly corrected a previous statement.
                payload["update_history"] = history
        if self.relation:
            payload["relation"] = self.relation
        if self.subject_refs:
            payload["subject_refs"] = list(self.subject_refs)
        if self.source_person_refs:
            payload["source_person_refs"] = list(self.source_person_refs)
        if self.source_ref_ids:
            payload["source_ref_ids"] = list(self.source_ref_ids)
        if self.audience_refs:
            payload["audience_refs"] = list(self.audience_refs)
        if self.disclosure_scope != "legacy_context":
            payload["disclosure_scope"] = self.disclosure_scope
        return payload


class MemoryStore:
    def __init__(self, *, max_entries: int = 24) -> None:
        self.max_entries = max(1, int(max_entries))
        # None is a hard reset. Otherwise retire changed or removed identities.
        # Every notification also invalidates scores and outstanding writers.
        self.on_change: Callable[[set[str] | None], None] = lambda _ids: None
        self.on_retire: Callable[[list[MemoryEntry]], None] = lambda _rows: None
        self._entries: Deque[MemoryEntry] = deque(maxlen=self.max_entries)

    def support_for(self, selected: Iterable[Mapping[str, Any]]) -> tuple[MemorySupport, ...]:
        """Freeze transitive support before inference, independent of queue eviction."""
        rows = {row.id: row for row in self._entries}
        alternatives = [MemorySupport()]
        for source in selected:
            identity = source["id"]
            row = rows.get(identity)
            direct = MemorySupport(entry_ids=frozenset([identity]))
            if row and row._support:
                inputs = [direct.combined(group) for group, _ in row._support]
            else:
                inputs = [replace(direct, expires_ms=source.get("expires_ms"))]
            # Alternatives for a single entry are independent. A proposal
            # may use every selected entry, so combine across entries.
            merged: dict[MemorySupport, None] = {}
            for prefix in alternatives:
                for item in inputs:
                    group = prefix.combined(item)
                    merged[group] = None
                    if (len(merged) > _MAX_SUPPORT_GROUPS
                            or len(group.entry_ids) + len(group.turn_sids) > _MAX_SUPPORT_SOURCES):
                        logger.warning("derived_memory_skipped reason=support_capacity")
                        return ()
            alternatives = list(merged)
        return tuple(alternatives)

    def add_derived(self, entry: MemoryEntry, support: tuple[MemorySupport, ...]) -> MemoryEntry | None:
        """Keep independent proposals separate even when recall deduplicates them."""
        if not entry.text or not support:
            return None
        self.prune_expired()
        existing = next((row for row in self._entries if row.id == entry.id), None)
        if existing and existing.disclosure_identity() != entry.disclosure_identity():
            raise ValueError("memory identifier crosses disclosure scopes")
        if existing and not existing._support:
            # An independently stored original already supplies this entry.
            return existing
        proofs = list(existing._support) if existing else []
        for group in support:
            if existing and entry.id in group.entry_ids:
                # Recalling a claim and repeating it is not independent support.
                continue
            bounded = group.combined(MemorySupport(expires_ms=entry.expires_ms))
            if bounded.expires_ms is not None and bounded.expires_ms <= now_ms():
                continue
            if any(prior.entry_ids == bounded.entry_ids and prior.turn_sids == bounded.turn_sids
                   and original.source_ref_ids == entry.source_ref_ids
                   and original.source_turn_ids == entry.source_turn_ids for prior, original in proofs):
                continue
            if (len(proofs) >= _MAX_SUPPORT_GROUPS
                    or len(bounded.entry_ids) + len(bounded.turn_sids) > _MAX_SUPPORT_SOURCES):
                logger.warning("derived_memory_skipped reason=support_capacity")
                return None
            proofs.append((bounded, replace(entry, expires_ms=bounded.expires_ms)))
        if not proofs or (existing and len(proofs) == len(existing._support)):
            return existing
        row = self._supported_entry(proofs)
        if existing:
            self.on_change({entry.id} if entry.id else None)
            self._entries[self._entries.index(existing)] = row
        else:
            self.add(row)
        return row

    @staticmethod
    def _supported_entry(proofs: list[tuple[MemorySupport, MemoryEntry]]) -> MemoryEntry:
        # Present a complete surviving contribution, never a blend of
        # confidence, source references and lifetime from different episodes.
        row = copy.copy(proofs[0][1])
        row._support = tuple(proofs)
        return row

    def withdraw_support(
        self, *, entry_ids: set[str], turn_sids: set[str], now: float | None = None,
    ) -> None:
        retained = []
        changed = set()
        for row in self._entries:
            if row._support:
                remaining = [
                    (group, original) for group, original in row._support
                    if group.entry_ids.isdisjoint(entry_ids) and group.turn_sids.isdisjoint(turn_sids)
                    and (now is None or group.expires_ms is None or group.expires_ms > now)
                ]
                if len(remaining) != len(row._support):
                    if row.id:
                        changed.add(row.id)
                    if not remaining:
                        continue
                    row = self._supported_entry(remaining)
            retained.append(row)
        if changed:
            self._entries = deque(retained, maxlen=self.max_entries)
            self.on_change(changed)

    def clear(self) -> None:
        self.on_change(None)
        self._entries.clear()

    def entries(self) -> list[MemoryEntry]:
        self.prune_expired()
        return list(self._entries)

    def replace(self, entries: Iterable[MemoryEntry]) -> None:
        # A profile refresh replaces the deque atomically. Compare the final
        # entries once so a correction does not erase unrelated vector batches.
        updated = MemoryStore(max_entries=self.max_entries)
        updated.add_many(list(entries))
        current = {row.id: row for row in updated._entries}
        self.on_change({row.id for row in self._entries if row.id and current.get(row.id) != row})
        self._entries = updated._entries

    def remove(self, *, key: str | None = None, entry_id: str | None = None) -> int:
        normalized_key = compact_text(key, limit=120) if key else None
        retained = [
            entry
            for entry in self._entries
            if not (
                (normalized_key is not None and entry.key == normalized_key)
                or (entry_id is not None and entry.id == entry_id)
            )
        ]
        removed = len(self._entries) - len(retained)
        if removed:
            self._retain(retained)
        return removed

    def _retain(self, retained: list[MemoryEntry]) -> None:
        remaining = {row.id for row in retained}
        retired = [row for row in self._entries if row.id not in remaining]
        self.on_change({row.id for row in retired if row.id})
        self._entries = deque(retained, maxlen=self.max_entries)
        self.on_retire(retired)

    def update_personal_fact(
        self, *, target: dict[str, Any], person: str, sid: str, replacement: str | None,
    ) -> bool:
        """Update one version in place. Even an old model-generated key can reveal the value."""
        matches = [entry for entry in self.entries() if entry.id == target.get("id")]
        if len(matches) != 1:
            return False
        entry = matches[0]
        if (not _own_fact(entry) or entry.subject_refs != [person] or entry.kind != "fact"
                or entry.scope != target.get("scope") or entry.updated_ms != target.get("updated_ms")
                or entry.update_kind == "withdraw" or entry.key != target.get("key")
                or entry.source_sids != target.get("source_sids")
                or entry.to_prompt_dict()["text"] != target.get("text")):
            return False
        self.on_change({entry.id} if entry.id else None)
        entry.update_kind = "withdraw" if replacement is None else "correct"
        entry.updated_ms = now_ms()
        entry.record_update(entry.update_kind)
        entry.source_sids = [sid]
        entry.source_turn_ids = []
        entry.source_ref_ids = []
        entry.key = None
        entry.text = replacement if replacement is not None else "The speaker withdrew a personal fact."
        if replacement is None:
            entry.kind = "note"
        return True

    def add(self, entry: MemoryEntry) -> None:
        if not entry.text:
            return
        if entry.key:
            for index, existing in enumerate(self._entries):
                if (
                    existing.scope == entry.scope
                    and existing.kind == entry.kind
                    and (existing.key == entry.key or (
                        existing.update_kind == "correct" and existing.id == entry.id
                        and _own_fact(existing) and _own_fact(entry)
                    ))
                    and existing.disclosure_identity() == entry.disclosure_identity()
                ):
                    self.on_change({existing.id} if existing.id else None)
                    if _own_fact(entry) and entry.kind == "fact":
                        entry.update_history = list(existing.update_history)
                        if existing.text != entry.text:
                            entry.record_update("replace")
                        else:
                            entry.update_kind = existing.update_kind
                    entry.id = existing.id
                    entry.created_ms = existing.created_ms
                    entry.source_sids = [*existing.source_sids, *entry.source_sids][-8:]
                    entry.source_turn_ids = [*existing.source_turn_ids, *entry.source_turn_ids][-8:]
                    self._entries[index] = entry
                    if existing.text != entry.text:
                        self.on_retire([existing])
                    return
        for existing in self._entries:
            if existing.id == entry.id:
                if existing.disclosure_identity() != entry.disclosure_identity():
                    raise ValueError("memory identifier crosses disclosure scopes")
                self.on_change({existing.id} if existing.id else None)
                if (existing.update_kind == "withdraw" and entry.kind == "fact" and entry.key
                        and _own_fact(existing) and _own_fact(entry)
                        and existing.subject_refs == entry.subject_refs):
                    # Attribute identities repeat when the speaker volunteers a
                    # new value after withdrawal. Keep the dated event intact.
                    entry.id = _memory_id(entry.scope, entry.kind, f"{entry.id}|{entry.created_ms}")
                    continue
                existing.confidence = max(existing.confidence, entry.confidence)
                existing.merge_source(
                    sid=entry.source_sids[-1] if entry.source_sids else None,
                    turn_id=entry.source_turn_ids[-1] if entry.source_turn_ids else None,
                )
                return
        evicted = self._entries[0].id if len(self._entries) == self.max_entries else None
        self.on_change({evicted} if evicted else set())
        self._entries.append(entry)

    def add_many(self, entries: list[MemoryEntry]) -> None:
        for entry in entries:
            self.add(entry)

    def snapshot(self) -> list[dict[str, Any]]:
        self.prune_expired()
        return [entry.to_dict() for entry in self._entries]

    def prompt_entries(
        self,
        *,
        limit: int = 8,
        activation_texts: Iterable[str] | None = None,
        activation_subject_refs: Iterable[str] | None = None,
        audience_refs: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:
        self.prune_expired()
        return rank_memory_prompt_entries(
            [entry.to_prompt_dict() for entry in self._entries],
            activation_texts=activation_texts,
            activation_subject_refs=activation_subject_refs,
            audience_refs=audience_refs,
            limit=limit,
        )

    def summary_lines(self, *, limit: int = 8) -> list[str]:
        return [f"- {entry['text']}" for entry in self.prompt_entries(limit=limit)]

    def summary(self, *, limit: int = 8) -> str:
        lines = self.summary_lines(limit=limit)
        return "\n".join(lines) if lines else "None"

    def prune_expired(self, now: float | None = None) -> None:
        current_ms = now if now is not None else now_ms()
        if any(row._support for row in self._entries):
            self.withdraw_support(entry_ids=set(), turn_sids=set(), now=current_ms)
        retained = [
            entry
            for entry in self._entries
            if entry.expires_ms is None or entry.expires_ms > current_ms
        ]
        if len(retained) != len(self._entries):
            self._retain(retained)


PRIMARY_PERSON_REF = "person:primary"
SELF_FACT_RELATION = "self_fact"
PROFILE_CONSENT_BASES = {"explicit_current_turn", "volunteered_current_turn"}


def person_fact_entry(*, person_ref: str, key: str, text: str, sid: str | None, durable: bool) -> MemoryEntry:
    """A lasting fact a person told Chromie about themselves, bound to that person.

    Owner decisions 2026-10-26/27: Chromie keeps it the way a friend remembers, without asking,
    and it belongs to the person who said it: only their own conversations see it (audience).
    Until speaker identification exists, the speaker is the household's primary person.
    """
    return MemoryEntry(
        scope="profile" if durable else "session", kind="fact", key=key, text=text, confidence=0.95,
        relation=SELF_FACT_RELATION, subject_refs=[person_ref], source_person_refs=[person_ref],
        audience_refs=[person_ref], disclosure_scope="shared_with_audience", source_sids=[sid] if sid else [],
        expires_ms=now_ms() + 365 * 86400000.0 if durable else None,
        persistence_policy="durable_with_explicit_consent" if durable else "ephemeral",
        consent_basis="volunteered_current_turn" if durable else None,
        cognitive_roles=["umi", "ga", "planner"],
    )


def bind_personal_entry(entry: MemoryEntry, person: str, *, existing: bool = False) -> MemoryEntry:
    """Attach Host-owned identity to a session preference or consented profile entry."""
    return replace(
        entry, id=entry.id if existing else None, relation=SELF_FACT_RELATION,
        subject_refs=[person], source_person_refs=[person], audience_refs=[person],
        disclosure_scope="shared_with_audience",
    )


def _own_fact(entry: MemoryEntry) -> bool:
    """A person's own fact (subject, source and audience are that one person) may be kept long-term."""
    return (entry.relation == SELF_FACT_RELATION and len(entry.subject_refs) == 1
            and entry.disclosure_scope == "shared_with_audience"
            and entry.kind not in _RELATIONAL_MEMORY_KINDS
            and entry.subject_refs == entry.source_person_refs == entry.audience_refs)


class ProtectedDurableMemoryStore:
    """Atomic owner-local profile memory with restrictive file permissions."""

    schema_version = 1

    def __init__(
        self,
        *,
        enabled: bool,
        path: str | os.PathLike[str],
        max_entries: int = 64,
    ) -> None:
        self.enabled = bool(enabled)
        self.path = Path(path).expanduser()
        self.store = MemoryStore(max_entries=max_entries)
        self.last_error: str | None = None
        self._read_failed = False
        self._disk_stamp: tuple[int, int, int] | None = None
        self.load()

    def load(self) -> None:
        if not self.enabled:
            return
        try:
            if self.path.is_file():
                self._disk_stamp = None
                with self._locked_profile():
                    pass
        except (OSError, ValueError, TypeError) as exc:
            self.store.clear()
            self._read_failed = True
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("durable_memory_load_failed: %s", self.last_error)

    def _stamp(self) -> tuple[int, int, int] | None:
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return None
        return (stat.st_ino, stat.st_mtime_ns, stat.st_size)

    @contextmanager
    def _locked_profile(self):
        # The directory descriptor remains valid across atomic profile-file replacement.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self.path.parent, os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            before = copy.deepcopy(self.store.entries())
            stamp = self._stamp()
            if stamp != self._disk_stamp or self._read_failed:
                if stamp is None:
                    self.store.clear()
                    self._read_failed = False
                else:
                    self._load_locked()
                self._disk_stamp = self._stamp()
            try:
                if self._read_failed:
                    raise ValueError("Protected profile could not be decoded")
                yield
            finally:
                # Observe committed changes, including another manager's
                # writes, only after any failed update has rolled back.
                current = {row.id: row for row in self.store.entries()}
                retired = [row for row in before if row.id not in current
                           or current[row.id].created_ms != row.created_ms
                           or current[row.id].text != row.text
                           or current[row.id].update_history != row.update_history
                           or current[row.id].disclosure_identity() != row.disclosure_identity()]
                if retired:
                    self.store.on_retire(retired)
        finally:
            os.close(descriptor)

    def _load_locked(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or payload.get("schema_version") != self.schema_version:
                raise ValueError("unsupported durable memory schema")
            entries: list[MemoryEntry] = []
            scoped_on_read = False
            for item in payload.get("entries") or []:
                if not isinstance(item, dict):
                    continue
                if item.get("scope") != "profile":
                    continue
                if item.get("persistence_policy") != "durable_with_explicit_consent":
                    continue
                if item.get("consent_basis") not in PROFILE_CONSENT_BASES:
                    continue
                entry = MemoryEntry(
                    scope="profile",
                    kind=str(item.get("kind") or "note"),
                    key=str(item.get("key") or "") or None,
                    text=str(item.get("text") or ""),
                    confidence=float(item.get("confidence") or 0.8),
                    relation=str(item.get("relation") or "") or None,
                    subject_refs=[str(v) for v in item.get("subject_refs") or []],
                    source_person_refs=[
                        str(v) for v in item.get("source_person_refs") or []
                    ],
                    source_ref_ids=[str(v) for v in item.get("source_ref_ids") or []],
                    audience_refs=[str(v) for v in item.get("audience_refs") or []],
                    disclosure_scope=(
                        str(item.get("disclosure_scope") or "") or None
                    ),
                    source_turn_ids=[str(v) for v in item.get("source_turn_ids") or []],
                    source_sids=[str(v) for v in item.get("source_sids") or []],
                    created_ms=float(item.get("created_ms") or now_ms()),
                    updated_ms=float(item.get("updated_ms") or now_ms()),
                    update_kind=item.get("update_kind") if item.get("update_kind") in ("correct", "withdraw") else None,
                    update_history=item["update_history"] if isinstance(item.get("update_history"), list) else [],
                    expires_ms=(
                        float(item["expires_ms"])
                        if item.get("expires_ms") is not None
                        else None
                    ),
                    persistence_policy="durable_with_explicit_consent",
                    consent_basis=(
                        str(item.get("consent_basis") or "") or None
                    ),
                    cognitive_roles=(
                        [str(v) for v in item.get("cognitive_roles") or []]
                        if isinstance(item.get("cognitive_roles"), list)
                        else None
                    ),
                    id=str(item.get("id") or "") or None,
                )
                # Schema 1's unscoped consent records belonged to the primary
                # person. Never adopt them into whichever account opened the file.
                if (not entry.is_relational and entry.disclosure_scope == "legacy_context"
                        and entry.consent_basis == "explicit_current_turn"):
                    entry = bind_personal_entry(entry, PRIMARY_PERSON_REF, existing=True)
                    scoped_on_read = True
                if not _own_fact(entry):
                    raise ValueError("invalid personal profile binding")
                entries.append(entry)
            # Never let the bounded working-store deque truncate other owners
            # when a smaller limit is configured on restart.
            current_ms = now_ms()
            live = [e for e in entries if e.expires_ms is None or e.expires_ms > current_ms]
            if len(live) > self.store.max_entries:
                raise ValueError("profile exceeds configured capacity")
            self.store.replace(live)
            # Apply the legacy binding in RAM until the next real mutation.
            # Expired entries must still be removed from disk on load.
            if (len(self.store.entries()) != len(payload.get("entries") or [])
                    or (not scoped_on_read and payload.get("entries") != self.store.snapshot())):
                self.persist()
            else:
                os.chmod(self.path, 0o600)
            self._read_failed = False
            self.last_error = None
        except (OSError, ValueError, TypeError) as exc:
            self._read_failed = True
            self.store.clear()
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("durable_memory_load_failed: %s", self.last_error)

    def add_many(self, entries: Iterable[MemoryEntry]) -> int:
        if not self.enabled:
            return 0
        entries = list(entries)
        if not entries:
            return 0
        with self._locked_profile():
            return self._add_locked(entries)

    def revision(self) -> tuple[int, int, int] | None:
        """Capture the atomic profile version before an asynchronous proposal."""
        return self._stamp() if self.enabled else None

    def add_if_current(self, entry: MemoryEntry, revision: tuple[int, int, int] | None) -> bool:
        if not self.enabled:
            return False
        with self._locked_profile():
            return self._disk_stamp == revision and bool(self._add_locked([entry]))

    def update_personal_fact_if_current(
        self, *, revision: tuple[int, int, int] | None, target: dict[str, Any],
        person: str, sid: str, replacement: str | None,
    ) -> bool:
        if not self.enabled or revision is None:
            return False
        with self._locked_profile():
            if self._disk_stamp != revision:
                return False
            before = copy.deepcopy(self.store.entries())
            if not self.store.update_personal_fact(target=target, person=person, sid=sid, replacement=replacement):
                return False
            try:
                self.persist()
            except (OSError, ValueError, TypeError):
                self.store.replace(before)
                self._disk_stamp = None
                raise
            return True

    def _add_locked(self, entries: list[MemoryEntry]) -> int:
        accepted = 0
        before = self.store.entries()
        # Stage the entire batch without eviction. Only genuinely new keys
        # consume space, so a full profile can still accept corrections.
        candidate = MemoryStore(max_entries=self.store.max_entries + len(entries))
        candidate.replace(copy.deepcopy(before))
        for entry in entries:
            if (
                entry.scope != "profile"
                or entry.persistence_policy != "durable_with_explicit_consent"
                or entry.consent_basis not in PROFILE_CONSENT_BASES
                or not entry.key
                # Privacy-scoped relational Memory keeps third-party/social relationships session-scoped.
                # Durable relational retention needs a separately qualified principal,
                # deletion, consent, and privacy policy rather than piggybacking on the
                # owner's ordinary profile-memory consent surface. A person's own fact,
                # bound to that person, is the owner-approved exception (2026-10-27).
                or not _own_fact(entry)
            ):
                continue
            candidate.add(entry)
            accepted += 1
        if accepted:
            updated = candidate.entries()
            if len(updated) > self.store.max_entries:
                self.last_error = "profile_capacity_reached"
                logger.warning("durable_memory_capacity_reached limit=%s", self.store.max_entries)
                return 0
            self.store.replace(updated)
            try:
                self.persist()
            except (OSError, ValueError, TypeError):
                self.store.replace(before)
                self._disk_stamp = None
                raise
        return accepted

    def remove(self, *, key: str | None = None, entry_id: str | None = None, person: str | None = None) -> int:
        return self._forget(key=key, entry_id=entry_id, person=person)

    def clear(self, *, person: str | None = None) -> int:
        return self._forget(clear=True, person=person)

    def _forget(self, *, key: str | None = None, entry_id: str | None = None,
                clear: bool = False, person: str | None = None) -> int:
        if not self.enabled:
            return 0
        normalized_key = compact_text(key, limit=120) if key else None
        with self._locked_profile():
            before = self.store.entries()
            retained = []
            for row in before:
                own_entry = person is None or row.audience_refs == [person]
                matches = clear or (normalized_key and row.key == normalized_key) or (entry_id and row.id == entry_id)
                if not (own_entry and matches):
                    retained.append(row)
            # Even forgetting an as-yet unwritten fact invalidates outstanding proposals.
            self.store.replace(retained)
            try:
                self.persist()
            except (OSError, ValueError, TypeError):
                self.store.replace(before)
                self._disk_stamp = None
                raise
            return len(before) - len(retained)

    def refresh(self) -> None:
        if self._readable():
            self.store.prune_expired()

    def _readable(self) -> bool:
        if not self.enabled:
            return False
        try:
            if self._read_failed or self._stamp() != self._disk_stamp:
                with self._locked_profile():
                    pass
            return True
        except (OSError, ValueError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("durable_memory_refresh_failed: %s", self.last_error)
            return False

    def prompt_entries(
        self,
        *,
        limit: int = 8,
        activation_texts: Iterable[str] | None = None,
        activation_subject_refs: Iterable[str] | None = None,
        audience_refs: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:
        return (
            self.store.prompt_entries(
                limit=limit,
                activation_texts=activation_texts,
                activation_subject_refs=activation_subject_refs,
                audience_refs=audience_refs,
            )
            if self._readable()
            else []
        )

    def snapshot(self) -> list[dict[str, Any]]:
        return self.store.snapshot() if self._readable() else []

    def persist(self) -> None:
        if not self.enabled:
            return
        payload = {
            "schema_version": self.schema_version,
            "entries": self.store.snapshot(),
        }
        try:
            atomic_write_json(self.path, payload, mode=0o600)
            self._disk_stamp = self._stamp()
            self.last_error = None
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.error("durable_memory_persist_failed: %s", self.last_error)
            raise



class MemoryPromptBuilder:
    @staticmethod
    def eligible(
        store: MemoryStore, profile: ProtectedDurableMemoryStore, audience_refs: list[str],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        # Refresh the profile first. It can retire working derivatives.
        durable = profile.prompt_entries(limit=profile.store.max_entries, audience_refs=audience_refs)
        working = store.prompt_entries(limit=store.max_entries, audience_refs=audience_refs)
        for entry in working:
            entry.update(memory_tier="working", memory_backing="ram")
        for entry in durable:
            entry.update(memory_tier="long_term", memory_backing="disk")
        return durable, [*durable, *working]

    @classmethod
    def build(
        cls, store: MemoryStore, profile: ProtectedDurableMemoryStore, *, activation_texts: list[str],
        audience_refs: list[str], vectors: MemoryVectorCache, scope: tuple, semantic_query: str,
        activation_subject_refs: list[str] | None = None, limit: int = 12,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Rank once across both bounded tiers, without reversing already ranked ties."""
        durable, visible = cls.eligible(store, profile, audience_refs)
        scores, encoded = vectors.scores(scope, semantic_query, visible)
        if encoded:
            durable, current = cls.eligible(store, profile, audience_refs)
            if current != visible:
                vectors.invalidate()
                logger.warning("memory_semantic_fallback reason=candidates_changed")
                visible = current
                scores = [0.0] * len(current)
        selected = _rank_visible(visible, activation_texts, activation_subject_refs, max(0, int(limit)), scores)
        profile_view = _rank_visible(durable, activation_texts, activation_subject_refs, 8, scores[:len(durable)])
        return selected, profile_view


class MemoryExtractor:
    def extract_user_turn(
        self,
        *,
        sid: str | None,
        text: str,
        metadata: dict[str, Any] | None,
        task_context: dict[str, Any] | None,
    ) -> list[MemoryEntry]:
        metadata = metadata or {}
        entries: list[MemoryEntry] = []
        for item in self._entries_from_metadata(metadata, sid=sid, trusted_disclosure=False):
            entries.append(item)

        patch = self._task_patch(metadata)
        task_scope = "task" if task_context or patch else "session"
        goal = compact_text(str(patch.get("goal") or ""), limit=220)
        if goal:
            entries.append(
                MemoryEntry(
                    scope=task_scope,
                    kind="goal",
                    text=f"Current task: {goal}",
                    confidence=0.9,
                    source_sids=[sid] if sid else [],
                    persistence_policy=str(patch.get("persistence_policy") or "persist_if_unfinished"),
                )
            )

        for claim in self._string_list(patch.get("important_claims") or patch.get("claims")):
            entries.append(
                MemoryEntry(
                    scope=task_scope,
                    kind="claim",
                    text=compact_text(claim, limit=220),
                    confidence=0.85,
                    source_sids=[sid] if sid else [],
                    persistence_policy=str(patch.get("persistence_policy") or "ephemeral"),
                )
            )
        for entity in self._string_list(patch.get("entities"))[:5]:
            entries.append(
                MemoryEntry(
                    scope=task_scope,
                    kind="entity",
                    text=f"Salient entity: {compact_text(entity, limit=120)}",
                    confidence=0.75,
                    source_sids=[sid] if sid else [],
                    persistence_policy="ephemeral",
                )
            )
        constraints = patch.get("constraints")
        if isinstance(constraints, dict):
            for key, value in list(constraints.items())[:6]:
                entries.append(
                    MemoryEntry(
                        scope=task_scope,
                        kind="constraint",
                        text=f"Constraint: {compact_text(str(key), limit=80)}={compact_text(str(value), limit=120)}",
                        confidence=0.85,
                        source_sids=[sid] if sid else [],
                        persistence_policy="ephemeral",
                    )
                )
        for question in self._string_list(patch.get("pending_questions") or patch.get("questions"))[:4]:
            entries.append(
                MemoryEntry(
                    scope=task_scope,
                    kind="pending_question",
                    text=f"Pending question: {compact_text(question, limit=180)}",
                    confidence=0.8,
                    source_sids=[sid] if sid else [],
                    persistence_policy="ephemeral",
                )
            )
        return entries

    def extract_task_outcome(
        self,
        *,
        sid: str | None,
        summary: str,
        status: str,
        trusted: bool,
    ) -> list[MemoryEntry]:
        if not trusted:
            return []
        compact_summary = compact_text(summary or "task", limit=180)
        compact_status = compact_text(status or "unknown", limit=40)
        if compact_status == "done":
            text = f"Runtime confirmed task completed: {compact_summary}"
            confidence = 0.95
        else:
            text = f"Runtime confirmed task status: {compact_summary} is {compact_status}"
            confidence = 0.9
        return [
            MemoryEntry(
                scope="task",
                kind="outcome",
                text=text,
                confidence=confidence,
                source_sids=[sid] if sid else [],
                persistence_policy="ephemeral",
            )
        ]

    def extract_explicit_entries(self, value: Any, *, sid: str | None) -> list[MemoryEntry]:
        raw_entries = value if isinstance(value, list) else [value]
        return self._entries_from_metadata(
            {"extracted_memory": raw_entries},
            sid=sid,
            trusted_disclosure=False,
        )

    def extract_trusted_relational_entries(
        self,
        value: Any,
        *,
        sid: str | None,
    ) -> list[MemoryEntry]:
        """Parse relational Memory after an external source trust/privacy boundary.

        This method does not establish trust itself. Callers must already have resolved
        source provenance and any disclosure/audience policy. It merely prevents ordinary
        model-authored Memory updates from self-promoting private social context to public.
        """

        raw_entries = value if isinstance(value, list) else [value]
        return self._entries_from_metadata(
            {"relational_memory": raw_entries},
            sid=sid,
            trusted_disclosure=True,
        )

    def _entries_from_metadata(
        self,
        metadata: dict[str, Any],
        *,
        sid: str | None,
        trusted_disclosure: bool,
    ) -> list[MemoryEntry]:
        raw_entries: list[Any] = []
        for key in ("extracted_memory", "memory_entries", "relational_memory"):
            value = metadata.get(key)
            if isinstance(value, list):
                raw_entries.extend(value)
        entries: list[MemoryEntry] = []
        for item in raw_entries:
            if not isinstance(item, dict):
                continue
            text = compact_text(str(item.get("text") or ""), limit=260)
            if not text:
                continue
            kind = str(item.get("kind") or "note")
            relation = str(item.get("relation") or "").strip() or None
            subject_refs = self._ref_list(item.get("subject_refs"))
            source_person_refs = self._ref_list(item.get("source_person_refs"))
            source_ref_ids = self._ref_list(item.get("source_ref_ids"))
            audience_refs = resolved_audience(item.get("audience_refs"))
            if item.get("audience_refs") and not audience_refs:
                continue
            structured_social = bool(
                kind in _RELATIONAL_MEMORY_KINDS
                or relation
                or subject_refs
                or source_person_refs
                or audience_refs
            )
            disclosure_scope = str(item.get("disclosure_scope") or "").strip()
            if structured_social and not trusted_disclosure:
                # Ordinary model/interaction Memory cannot grant itself broader
                # disclosure. Restrictive private/unknown labels are safe to retain;
                # any permissive claim is downgraded until a trusted relational source
                # supplies the policy through the dedicated ingress.
                disclosure_scope = (
                    disclosure_scope
                    if disclosure_scope in {"private", "unknown"}
                    else "unknown"
                )
            elif not disclosure_scope:
                disclosure_scope = "unknown" if structured_social else "legacy_context"
            entries.append(
                MemoryEntry(
                    scope=str(item.get("scope") or "session"),
                    kind=kind,
                    key=str(item.get("key") or "") or None,
                    text=text,
                    confidence=float(item.get("confidence") or 0.75),
                    relation=relation,
                    subject_refs=subject_refs,
                    source_person_refs=source_person_refs,
                    source_ref_ids=source_ref_ids,
                    audience_refs=audience_refs,
                    disclosure_scope=disclosure_scope,
                    source_sids=[sid] if sid else [],
                    expires_ms=(
                        now_ms() + float(item.get("retention_days")) * 86400000.0
                        if item.get("retention_days") is not None
                        else None
                    ),
                    persistence_policy=str(item.get("persistence_policy") or "ephemeral"),
                    consent_basis=(
                        str(item.get("consent_basis") or "") or None
                    ),
                    cognitive_roles=(
                        [str(v) for v in item.get("cognitive_roles") or []]
                        if trusted_disclosure and isinstance(item.get("cognitive_roles"), list)
                        else None
                    ),
                )
            )
        return entries

    @staticmethod
    def _ref_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        return _normalized_refs(str(item) for item in value)

    @staticmethod
    def _task_patch(metadata: dict[str, Any]) -> dict[str, Any]:
        patch = metadata.get("task_context_patch") or metadata.get("task_context") or {}
        return patch if isinstance(patch, dict) else {}

    @staticmethod
    def _string_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        return [compact_text(str(item), limit=220) for item in value if compact_text(str(item), limit=220)]
