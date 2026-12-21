from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BEHAVIOR_MAP = ROOT / "scenarios" / "observable_behaviors.json"

_HARD_LLM_FAILURE_CLASSES = {
    "deadline_exceeded",
    "input_truncated",
    "llm_input_truncated",
    "llm_output_truncated",
    "llm_prompt_truncated",
    "output_truncated",
    "prompt_truncated",
    "request_timeout",
    "stream_incomplete",
    "structured_output_incomplete",
    "timeout",
}
_HARD_LLM_EVENTS = {
    "llm_input_truncated",
    "llm_output_truncated",
    "llm_prompt_truncated",
    "llm_stream_incomplete",
}

_TTS_ORDER_RE = re.compile(r"\border=(\d+)\b")
_TTS_GENERATION_RE = re.compile(r"\bgeneration=(\d+)\b")
_TTS_TEXT_RE = re.compile(r"\btext=(.+)$")


def completed_tts_playback(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Return exact speech which the retained Host workflow says was played.

    Detached result re-entry can schedule speech after the initial interaction
    response has already been materialized.  The session workflow is the Host's
    delivery authority for that speech; reconstructing it here keeps the
    acceptance oracle from treating audible completion wording as absent.
    """

    session = summary.get("session_state")
    if not isinstance(session, dict):
        return []
    events = [
        item
        for item in session.get("workflow_events") or []
        if isinstance(item, dict)
    ]
    pending: list[dict[str, Any]] = []
    delivered: list[dict[str, Any]] = []
    for event_index, item in enumerate(events):
        event = item.get("event")
        message = str(item.get("message") or "")
        order_match = _TTS_ORDER_RE.search(message)
        if not order_match:
            continue
        order = int(order_match.group(1))
        generation_match = _TTS_GENERATION_RE.search(message)
        generation = int(generation_match.group(1)) if generation_match else None
        if event == "tts_schedule":
            text_match = _TTS_TEXT_RE.search(message)
            if not text_match:
                continue
            try:
                text = ast.literal_eval(text_match.group(1).strip())
            except (SyntaxError, ValueError):
                continue
            if isinstance(text, str) and text.strip():
                pending.append({"order": order, "generation": generation, "event_index": event_index,
                                "elapsed_ms": None, "text": text.strip(), "started": False})
            continue
        candidates = [entry for entry in pending if entry["order"] == order
                      and (generation is None or entry["generation"] in (None, generation))]
        if event == "playback_start":
            entry = next((entry for entry in candidates if not entry["started"]), None)
            if entry is not None:
                entry.update(started=True, elapsed_ms=item.get("elapsed_ms"))
            continue
        entry = next((entry for entry in candidates if entry["started"]), next(iter(candidates), None))
        if entry is None:
            continue
        if event == "playback_end":
            # Older retained logs may have only the completion event. Never
            # substitute scheduling time for an observed delivery boundary.
            if entry["started"]:
                entry["end_elapsed_ms"] = item.get("elapsed_ms")
            else:
                entry["elapsed_ms"] = item.get("elapsed_ms")
            delivered.append({key: value for key, value in entry.items() if key != "started"})
            pending.remove(entry)
        elif str(event).startswith("playback_skip") or event in {
            "playback_stream_incomplete", "playback_aborted_by_interrupt",
        }:
            pending.remove(entry)
    return delivered


def _playback_intervals(session: dict[str, Any], chunks: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Keep each played chunk separate. Pauses between chunks are silent."""
    intervals = []
    try:
        origin = datetime.fromisoformat(str(session.get("started_at_utc") or "").replace("Z", "+00:00"))
        if origin.utcoffset() is None:
            return []
        previous_end = origin
        for chunk in chunks:
            start = origin + timedelta(milliseconds=chunk.get("elapsed_ms"))
            end = origin + timedelta(milliseconds=chunk.get("end_elapsed_ms"))
            if start < previous_end or end <= start:
                return []
            intervals.append({"started_at": start.isoformat(), "finished_at": end.isoformat()})
            previous_end = end
    except (ValueError, TypeError, OverflowError):
        return []
    return intervals


def _receipt_elapsed_ms(summary: dict[str, Any], receipt: dict[str, Any]) -> float | None:
    """Compare correlated Host receipts and playback on the same session clock."""
    session = summary.get("session_state") or {}
    try:
        origin, start = (datetime.fromisoformat(str(value or "").replace("Z", "+00:00")) for value in (
            session.get("started_at_utc"), receipt.get("started_at")))
        if origin.utcoffset() is None or start.utcoffset() is None or start < origin:
            return None
        return (start - origin).total_seconds() * 1000
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=4)
def load_behavior_map(path: str | Path = DEFAULT_BEHAVIOR_MAP) -> dict[str, dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported observable behavior map schema")
    behaviors = payload.get("behaviors")
    if not isinstance(behaviors, dict):
        raise ValueError("observable behavior map requires behaviors object")
    return {
        str(capability_id): dict(value)
        for capability_id, value in behaviors.items()
        if isinstance(value, dict)
    }


def observation_type_for_capability(
    capability_id: str,
    behavior_map: dict[str, dict[str, Any]] | None = None,
) -> str:
    behavior_map = behavior_map or load_behavior_map()
    definition = behavior_map.get(str(capability_id or ""), {})
    return str(definition.get("type") or f"capability.{capability_id}")


def observed_capability_args(
    request: dict[str, Any],
    contracts: dict[str, Any],
    *,
    receipt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read explicit args and optional defaults from the exact retained contract.

    This is an acceptance projection, never an execution-argument mutation.
    A receipt, when present, must belong to the same request and contract.
    """
    args = request.get("args")
    args = dict(args) if isinstance(args, dict) else {}
    request_id = request.get("request_id")
    capability_id = request.get("capability_id")
    version = request.get("capability_version")
    contract = contracts.get(request_id) if request_id else None
    if not capability_id or not version or not isinstance(contract, dict):
        return args
    if any(contract.get(key) != request.get(key)
           for key in ("capability_id", "capability_version")):
        return args
    if receipt is not None and any(
        receipt.get(key) != request.get(key)
        for key in ("request_id", "capability_id", "capability_version")
    ):
        return args
    schema = contract.get("input_schema") or {}
    defaults = {
        key: rule["default"]
        for key, rule in schema.get("properties", {}).items()
        if isinstance(rule, dict) and "default" in rule
        and key not in schema.get("required", [])
    }
    return {**defaults, **args}


def collect_observations(
    summary: dict[str, Any],
    *,
    behavior_map: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Normalize user-observable speech and completed Capability effects.

    The map translates runtime capability receipts into stable behavior types.
    It is a test oracle only; production planning never reads it.
    """

    behavior_map = behavior_map or load_behavior_map()
    response = summary.get("interaction_response")
    if not isinstance(response, dict):
        response = {}
    execution = summary.get("execution")
    if not isinstance(execution, dict):
        execution = {}
    execution_results = [
        item
        for item in execution.get("results") or []
        if isinstance(item, dict) and item.get("request_id")
    ]
    execution_by_request = {
        str(item.get("request_id") or ""): item for item in execution_results
    }
    execution_order = {
        str(item.get("request_id") or ""): index
        for index, item in enumerate(execution_results)
    }
    fallback_order = len(execution_order)
    observations: list[dict[str, Any]] = []
    for planned_sequence, skill in enumerate(response.get("capabilities") or []):
        if not isinstance(skill, dict):
            continue
        capability_id = str(
            skill.get("capability_id") or ""
        )
        if not capability_id:
            continue
        definition = behavior_map.get(capability_id, {})
        metadata = skill.get("metadata") if isinstance(skill.get("metadata"), dict) else {}
        receipt = execution_by_request.get(str(skill.get("request_id") or ""))
        args = observed_capability_args(
            skill, summary.get("capability_contracts") or {}, receipt=receipt,
        )
        version = skill.get("capability_version")
        arg_fields = definition.get("arg_fields")
        if not isinstance(arg_fields, list):
            arg_fields = list(args)
        observed_args = {key: args[key] for key in arg_fields if key in args}
        status = str((receipt or {}).get("status") or "planned")
        role = (
            "auxiliary_expression"
            if metadata.get("auxiliary_plan_activity") is True
            else "explicit_user_goal"
            if metadata.get("source_goal_ids")
            else "task_execution"
        )
        request_id = str(skill.get("request_id") or "")
        receipt_elapsed_ms = (
            _receipt_elapsed_ms(summary, receipt)
            if receipt is not None and version and receipt.get("capability_id") == capability_id
            and receipt.get("capability_version") == version else None
        )
        observations.append(
            {
                "sequence": execution_order.get(
                    request_id,
                    fallback_order + planned_sequence,
                ),
                "type": str(definition.get("type") or f"capability.{capability_id}"),
                "domain": str(definition.get("domain") or "capability"),
                "status": status,
                "interaction_role": role,
                "capability_id": capability_id,
                "args": observed_args,
                "request_id": skill.get("request_id"),
                "planned_sequence": planned_sequence,
                **(
                    {key: receipt.get(key) for key in ("started_at", "finished_at")}
                    if receipt is not None and version
                    and receipt.get("capability_id") == capability_id
                    and receipt.get("capability_version") == version
                    else {}
                ),
                **({"_chronology_elapsed_ms": receipt_elapsed_ms} if receipt_elapsed_ms is not None else {}),
            }
        )

    # The long-running social skill is not a capability request: its lifecycle transitions are
    # the observable facts (started, changed, suspended, resumed, ended, not_run).
    for event in summary.get("social_skill_events") or []:
        if not isinstance(event, dict):
            continue
        observations.append({
            "sequence": len(observations), "type": "social_attention.sustained",
            "domain": "social_attention",
            "status": str(event.get("event_type") or "").removeprefix("social_skill_"),
            "interaction_role": "auxiliary_expression", "capability_id": "soridormi.attend_to_person",
            "args": {key: event[key] for key in ("target_ref", "posture", "reason") if key in event},
        })
    skill_state = summary.get("long_running_social_skill")
    if isinstance(skill_state, dict) and skill_state.get("available") is True:
        observations.append({
            "sequence": len(observations), "type": "social_attention.sustained_state",
            "domain": "social_attention", "status": "active" if skill_state.get("active") else "inactive",
            "interaction_role": "auxiliary_expression", "capability_id": "soridormi.attend_to_person",
            "args": {key: skill_state[key] for key in ("target_ref", "posture") if key in skill_state},
        })

    delivered_tts = completed_tts_playback(summary)
    session = summary.get("session_state") or {}
    has_playback_record = any(key in session for key in ("workflow_events", "scheduled_tts", "played_tts"))
    matched_delivery_indices: set[int] = set()
    capability_count = len(response.get("capabilities") or [])
    for planned_sequence, speech in enumerate(response.get("speech") or []):
        if not isinstance(speech, dict):
            continue
        text = str(speech.get("text") or "").strip()
        if not text:
            continue
        metadata = speech.get("metadata") if isinstance(speech.get("metadata"), dict) else {}
        speech_id = str(speech.get("id") or "")
        # Whitespace never distinguishes speech: a Chinese reply played as "！ 你呢？" is the
        # act re-cited as "！你呢？" (live 2026-10-29 counted one utterance twice).
        normalized_text = "".join(text.split()).casefold()
        matching_deliveries = []
        remaining_text = normalized_text
        for index, item in enumerate(delivered_tts):
            if index in matched_delivery_indices:
                continue
            chunk = "".join(str(item.get("text") or "").split()).casefold()
            if remaining_text.startswith(chunk):
                matching_deliveries.append((index, item))
                remaining_text = remaining_text[len(chunk):]
                if not remaining_text:
                    break
            elif matching_deliveries:
                break
        if remaining_text:
            matching_deliveries = []
        matched_delivery_indices.update(index for index, _item in matching_deliveries)
        delivery_elapsed_ms = next(
            (
                item.get("elapsed_ms")
                for _index, item in matching_deliveries
                if item.get("elapsed_ms") is not None
            ),
            None,
        )
        observations.append(
            {
                "sequence": execution_order.get(
                    speech_id,
                    fallback_order + capability_count + planned_sequence,
                ),
                "type": "speech.output",
                "domain": "speech",
                "status": "completed"
                if matching_deliveries or (
                    not has_playback_record
                    and execution_by_request.get(speech_id, {}).get("status") == "completed"
                ) else "planned",
                "interaction_role": "task_response",
                "text": text,
                "metadata": metadata,
                "playback_intervals": _playback_intervals(session, [item for _, item in matching_deliveries]),
                "planned_sequence": planned_sequence,
                **(
                    {"_chronology_elapsed_ms": delivery_elapsed_ms}
                    if delivery_elapsed_ms is not None
                    else {}
                ),
            }
        )

    for playback_index, playback in enumerate(delivered_tts):
        if playback_index in matched_delivery_indices:
            continue
        observations.append(
            {
                "sequence": fallback_order + capability_count + playback["order"],
                "type": "speech.output",
                "domain": "speech",
                "status": "completed",
                "interaction_role": "task_response",
                "text": playback["text"],
                "metadata": {
                    "source": "session_tts_playback",
                    "tts_order": playback["order"],
                    "workflow_event_index": playback["event_index"],
                    "elapsed_ms": playback["elapsed_ms"],
                },
                "planned_sequence": playback["order"],
                "_chronology_elapsed_ms": playback["elapsed_ms"],
            }
        )

    if any(item.get("_chronology_elapsed_ms") is not None for item in observations):
        observations.sort(
            key=lambda item: (
                0 if item.get("_chronology_elapsed_ms") is not None else 1,
                float(item.get("_chronology_elapsed_ms") or 0.0),
                int(item.get("sequence", 0)),
                str(item.get("type") or ""),
            )
        )
    else:
        observations.sort(
            key=lambda item: (
                int(item.get("sequence", 0)),
                str(item.get("type") or ""),
            )
        )
    for item in observations:
        item.pop("_chronology_elapsed_ms", None)
    return observations


def collect_llm_integrity_violations(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Return hard failures for truncated, incomplete, or timed-out LLM calls."""

    violations: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(source: str, event: str, payload: dict[str, Any]) -> None:
        fingerprint = json.dumps(
            [source, event, payload.get("stage"), payload.get("failure_class"), payload.get("message")],
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
        if fingerprint in seen:
            return
        seen.add(fingerprint)
        violations.append({"source": source, "event": event, **payload})

    session = summary.get("session_state")
    if isinstance(session, dict):
        for item in session.get("workflow_events") or []:
            if not isinstance(item, dict):
                continue
            event = str(item.get("event") or "").strip()
            message = str(item.get("message") or "")
            lowered = message.casefold()
            if event in _HARD_LLM_EVENTS or any(
                token in lowered
                for token in (
                    "done_reason=length",
                    "finish_reason=length",
                    "num_predict_exhausted",
                    "prompt_eval_count_reached_num_ctx",
                    "stream_incomplete",
                )
            ):
                add("session_state.workflow_events", event or "llm_integrity_failure", dict(item))

    def scan_metadata(source: str, value: Any) -> None:
        if isinstance(value, dict):
            failure_class = str(value.get("failure_class") or "").strip().casefold()
            event = str(value.get("event") or "").strip().casefold()
            if failure_class in _HARD_LLM_FAILURE_CLASSES or event in _HARD_LLM_EVENTS:
                add(source, event or failure_class, dict(value))
            for key, nested in value.items():
                if key in {"initial_raw_output", "repair_raw_output"}:
                    continue
                scan_metadata(f"{source}.{key}", nested)
        elif isinstance(value, list):
            for index, nested in enumerate(value):
                scan_metadata(f"{source}[{index}]", nested)

    for key in ("cognitive_runtime", "interaction_response"):
        scan_metadata(key, summary.get(key))
    return violations


def observation_matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key in ("type", "domain", "status", "interaction_role"):
        wanted = expected.get(key)
        if wanted not in {None, ""} and actual.get(key) != wanted:
            return False
    expected_args = expected.get("args")
    if isinstance(expected_args, dict):
        actual_args = actual.get("args") if isinstance(actual.get("args"), dict) else {}
        for key, wanted in expected_args.items():
            if actual_args.get(key) != wanted:
                return False
    arg_ranges = expected.get("arg_ranges")
    if isinstance(arg_ranges, dict):
        actual_args = actual.get("args") if isinstance(actual.get("args"), dict) else {}
        for key, bounds in arg_ranges.items():
            actual_value = actual_args.get(key)
            if not isinstance(actual_value, (int, float)) or isinstance(actual_value, bool):
                return False
            if not isinstance(bounds, dict):
                return False
            minimum = bounds.get("min")
            maximum = bounds.get("max")
            if minimum is not None and actual_value < float(minimum):
                return False
            if maximum is not None and actual_value > float(maximum):
                return False
    return True


def _completed_interval(observation: dict[str, Any]) -> tuple[datetime, datetime] | None:
    """Use correlated Runtime receipt lifetimes, never planned order/duration."""
    if observation.get("status") != "completed" or not observation.get("request_id"):
        return None
    try:
        start, end = (
            datetime.fromisoformat(str(observation.get(key) or "").replace("Z", "+00:00"))
            for key in ("started_at", "finished_at")
        )
    except ValueError:
        return None
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        return None
    return start, end


def _execution_intervals_overlap(left: dict[str, Any], right: dict[str, Any]) -> bool:
    if left.get("request_id") == right.get("request_id"):
        return False
    first, second = _completed_interval(left), _completed_interval(right)
    return bool(first and second and max(first[0], second[0]) < min(first[1], second[1]))


def _task_speech_matches(
    actual: list[dict[str, Any]], action: dict[str, Any], relation: str,
) -> bool:
    """Compare the requested reply with a completed action, excluding acknowledgments and updates."""
    motion = _completed_interval(action)
    replies = [
        item for item in actual
        if item.get("type") == "speech.output"
        and item.get("metadata", {}).get("speech_act") == "respond"
        and item["metadata"].get("addressed_need_ids")
    ]
    if not motion or not replies or any(
        reply.get("status") != "completed" or not reply.get("playback_intervals") for reply in replies
    ):
        return False
    chunks = [
        (datetime.fromisoformat(chunk["started_at"]), datetime.fromisoformat(chunk["finished_at"]))
        for reply in replies for chunk in reply["playback_intervals"]
    ]
    if relation == "before":
        return all(end <= motion[0] for _, end in chunks)
    if relation == "after":
        return all(start >= motion[1] for start, _ in chunks)
    return relation == "overlaps" and any(
        max(start, motion[0]) < min(end, motion[1]) for start, end in chunks
    )


def validate_expected_observations(
    actual: list[dict[str, Any]],
    expected: list[dict[str, Any]],
    *,
    sequence: list[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    for item in expected:
        matches = [observation for observation in actual if observation_matches(observation, item)]
        relation = item.get("task_speech_timing")
        if relation is not None:
            matches = [action for action in matches if _task_speech_matches(actual, action, relation)]
        overlap = item.get("overlaps")
        if overlap is not None:
            if not isinstance(overlap, dict) or not overlap:
                errors.append("expected observation overlaps must be a non-empty observation selector")
                continue
            partners = [observation for observation in actual if observation_matches(observation, overlap)]
            matches = [observation for observation in matches
                       if any(_execution_intervals_overlap(observation, partner) for partner in partners)]
        minimum = int(item.get("min_occurrences", 1))
        maximum = item.get("max_occurrences")
        label = item.get("type") or item.get("domain") or item
        if relation is not None:
            label = f"{label} with completed task speech playback {relation} the action"
        if overlap is not None:
            label = f"{label} with completed execution overlap {overlap}"
        if len(matches) < minimum:
            errors.append(
                f"missing expected observation {label!r}: required {minimum}, found {len(matches)}"
            )
        if maximum is not None and len(matches) > int(maximum):
            errors.append(
                f"too many observations {label!r}: maximum {maximum}, found {len(matches)}"
            )

    if sequence:
        actual_types = [str(item.get("type") or "") for item in actual]
        cursor = 0
        for wanted in sequence:
            try:
                cursor = actual_types.index(wanted, cursor) + 1
            except ValueError:
                errors.append(
                    "observation order mismatch: expected subsequence "
                    + " -> ".join(sequence)
                    + "; actual "
                    + " -> ".join(actual_types)
                )
                break
    return errors
