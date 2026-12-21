"""Paired offline Memory retrieval measurements. Run with python -m benchmarks.modules.memory_retrieval."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory import _activation_tokens, _memory_prompt_activation_score
from orchestrator.runtime.memory_embeddings import LocalMemoryEncoder, semantic_scores
from shared.chromie_contracts.memory import role_memory_entries
from shared.chromie_contracts.situation import SituationSourceRef
from shared.chromie_contracts.social_world import TrustedPersonPresence, TrustedSocialPerceptionObservation

DATA = Path(__file__).resolve().parents[1] / "datasets/memory_retrieval.json"
PEOPLE = ("person:a", "person:b")
ROLES = ("umi", "ga", "planner")


def _open(path, owner, audience, encoder=None):
    source = SituationSourceRef(kind="perception", owner="test", reference_id="frame")
    people = [TrustedPersonPresence(
        subject_ref=p, presence="present", identity_status="resolved", identity_confidence=1,
        epistemic_status="established", source_refs=["frame"],
    ) for p in audience]
    observation = TrustedSocialPerceptionObservation(
        observation_id="example", source_id="test", source_revision=1,
        source_refs=[source], people=people, audience_refs=list(audience),
    )
    return ConversationStateManager.for_participants(
        observation=observation, speaker_ref=owner, durable_memory_enabled=True,
        durable_memory_path=path, memory_encoder=encoder,
    )


def _seed(path, sample, order):
    values = [row[1] for row in sample["queries"]] + sample["distractors"]
    indices = list(range(len(values)))
    if order == "newest":
        count = len(sample["queries"])
        indices = indices[count:] + indices[:count]
    elif order == "shuffled":
        random.Random(812).shuffle(indices)
    for owner in PEOPLE:
        state = _open(path, owner, [owner])
        for index in indices:
            state.record_interaction_response("fixture", {"metadata": {"memory_updates": [{
                "type": "extracted_memory", "value": {
                    "scope": "profile", "key": f"property_{index}", "kind": "preference",
                    "text": values[index], "persistence_policy": "durable_with_explicit_consent",
                    "consent_basis": "explicit_current_turn", "retention_days": 30,
                },
            }]}})
    if len(json.loads(path.read_bytes())["entries"]) != 2 * len(values):
        raise ValueError("fixture write failed")
    return [values[index] for index in indices]


def _project(path, owner, cue, values, encoder):
    # Capture the one real batch for attribution, with no second model call.
    calls = []

    def capture(texts):
        if texts != [cue, *values] or calls:
            raise ValueError("unexpected Memory inputs")
        matrix = encoder(texts)
        calls.append(matrix)
        return matrix

    reader = _open(path, owner, [owner], capture if encoder else None)
    started = time.perf_counter()
    session = reader.session_memory(current_text=cue)
    elapsed_ms = (time.perf_counter() - started) * 1000
    if encoder and len(calls) != 1:
        raise ValueError("hybrid run missing its encoder batch")
    rows = [{"text": value} for value in values]
    scores = semantic_scores((lambda _: calls[0]) if calls else None, cue, rows)
    promoted = {value for value, score in zip(values, scores, strict=True) if score > 0}
    result = {}
    for role in ROLES:
        entries = role_memory_entries({"session_memory": session}, role=role)
        size = len(json.dumps(entries, ensure_ascii=False, separators=(",", ":")))
        if size > (2400 if role == "umi" else 4800):
            raise ValueError("role budget exceeded")
        if any(row["audience_refs"] != [owner] for row in entries):
            raise ValueError("wrong audience")
        result[role] = [
            (entry["key"], entry["text"] in promoted, _memory_prompt_activation_score(
                entry, activation_tokens=_activation_tokens([cue]), activation_subject_refs=set(),
            ) > (0, 0.0)) for entry in entries
        ]
    return result, elapsed_ms


def _queries(sample):
    for index, (_, _, direct, natural, paraphrase) in enumerate(sample["queries"]):
        for label, cue in (("direct", direct), ("natural", natural), ("paraphrase", paraphrase)):
            if cue:
                yield label, index, cue, f"property_{index}"
    for index, cue in enumerate(sample["unrelated"]):
        yield "unrelated", index, cue, None


def measure(path, sample, order, encoder):
    values = _seed(path, sample, order)
    methods = {"keyword": None, "hybrid": encoder}
    metrics = {name: {} for name in methods}
    timings = {name: [] for name in methods}
    records = []
    for owner in PEOPLE:
        for label, index, cue, target in _queries(sample):
            record = {"group": label, "item": index, "owner": owner}
            for name, model in methods.items():
                roles, elapsed = _project(path, owner, cue, values, model)
                timings[name].append(elapsed)
                record[name] = {}
                for role, rows in roles.items():
                    counts = metrics[name].setdefault(label, {}).setdefault(role, Counter())
                    hits = [n for n, (key, _, _) in enumerate(rows, 1) if key == target]
                    matched = [key for key, semantic, lexical in rows if semantic or lexical]
                    counts.update(
                        queries=1, nonempty=int(bool(rows)), any_match=int(bool(matched)),
                        semantic_match=int(any(s for _, s, _ in rows)), first=int(hits == [1]),
                        selected=int(bool(hits)), matched=int(target in matched),
                    )
                    record[name][role] = {"rank": hits[0] if hits else None, "matches": matched}
            records.append(record)
        for audience in (PEOPLE, [p for p in PEOPLE if p != owner]):
            def forbidden(_):
                raise AssertionError("withheld profile reached the encoder")
            state = _open(path, owner, audience, forbidden)
            session = state.session_memory(current_text=sample["queries"][0][-1])
            if session["active_memory"]["entries"] or session["durable_profile_memory"]["entries"]:
                raise ValueError("restricted projection")
    latency = {name: {"n": len(samples), "median_ms": round(statistics.median(samples), 3),
                      "p95_ms": round(statistics.quantiles(samples, n=100, method="inclusive")[94], 3)}
               for name, samples in timings.items()}
    return {"metrics": metrics, "latency": latency, "restricted_checks": 4, "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--order", choices=("all", "oldest", "newest", "shuffled"), default="all")
    args = parser.parse_args()
    inputs = DATA.read_bytes()
    samples = json.loads(inputs)
    encoder = LocalMemoryEncoder(args.model_dir)
    orders = ["oldest", "shuffled", "newest"] if args.order == "all" else [args.order]
    result = {"fixture_sha256": hashlib.sha256(inputs).hexdigest(), "results": {}}
    with tempfile.TemporaryDirectory() as tmp:
        for name, sample in samples.items():
            result["results"][name] = {
                order: measure(Path(tmp) / f"{name}-{order}", sample, order, encoder) for order in orders
            }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
