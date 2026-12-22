"""Paired offline Memory retrieval measurements. Run with python -m benchmarks.modules.memory_retrieval."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import random
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory import MemoryEntry, _activation_tokens, _memory_prompt_activation_score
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


async def _prepared(state, cue):
    if not await state.prepare_memory(current_text=cue):
        raise ValueError("unexpected conversation change")
    return state.session_memory(current_text=cue)


def _verify(reference, actual, reader, scores):
    # The two independent readers have different conversation identities.
    if actual != {**reference, "conversation_id": actual["conversation_id"]}:
        raise ValueError("cached Memory projection differs from full encoding")
    projection = reader._vectors._projection
    if projection is None or projection.scores != scores:
        raise ValueError("missing or mismatched semantic scores")


def _project(path, owner, cue, values, encoder, *, warm=None):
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
    if warm is not None:
        runner, reader, times = warm
        started = time.perf_counter()
        projected = runner.run(_prepared(reader, cue))
        times.append((time.perf_counter() - started) * 1000)
        _verify(session, projected, reader, scores)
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


def _latency(samples):
    return {"n": len(samples), "median_ms": round(statistics.median(samples), 3),
            "p95_ms": round(statistics.quantiles(samples, n=100, method="inclusive")[94], 3)}


def measure(path, sample, order, encoder, *, runner=None):
    values = _seed(path, sample, order)
    methods = {"keyword": None, "hybrid": encoder}
    metrics = {name: {} for name in methods}
    timings = {name: [] for name in methods}
    records = []
    if runner is not None:
        timings["async_reuse"] = []
    for owner in PEOPLE:
        warm = (runner, _open(path, owner, [owner], encoder), timings["async_reuse"]) if runner is not None else None
        for label, index, cue, target in _queries(sample):
            record = {"group": label, "item": index, "owner": owner}
            for name, model in methods.items():
                roles, elapsed = _project(path, owner, cue, values, model, warm=warm if model else None)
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
    latency = {name: _latency(samples) for name, samples in timings.items()}
    return {"metrics": metrics, "latency": latency, "restricted_checks": 4, "records": records}


def _inputs(samples, size):
    values = [row[1] for group in samples.values() for row in group["queries"]]
    values.extend(text for group in samples.values() for text in group["distractors"])
    queries = [row[4] for group in samples.values() for row in group["queries"]][:20]
    if len(values) < size or len(set(queries)) != 20:
        raise ValueError("insufficient distinct fixture inputs")
    return values[:size], queries


def _performance(path, samples, encoder, runner, size):
    """Alternate order for fresh full encoding and cached retrieval on identical rows."""
    values, queries = _inputs(samples, size)
    full = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path, memory_encoder=encoder)
    for i, text in enumerate(values[:min(64, size)]):
        full.record_personal_fact(sid="fixture", key=f"slot_{i}", text=text)
    warm = ConversationStateManager(durable_memory_enabled=True, durable_memory_path=path, memory_encoder=encoder)
    for i, text in enumerate(values[64:size], 64):
        row = MemoryEntry(scope="session", kind="note", key=f"slot_{i}", text=text)
        full._memory_store.add(row)
        warm._memory_store.add(row)
    if len(full._memory_store.entries()) + len(full._durable_memory.snapshot()) != size:
        raise ValueError("incorrect fixture size")
    timings = {name: [] for name in ("full", "changed_query", "same_query")}
    runner.run(_prepared(warm, queries[-1]))
    for i, cue in enumerate(queries):
        full._vectors.invalidate()
        for name in (("full", "changed_query") if i % 2 else ("changed_query", "full")):
            started = time.perf_counter()
            if name == "full":
                reference = full.session_memory(current_text=cue)
            else:
                projected = runner.run(_prepared(warm, cue))
            timings[name].append(1000 * (time.perf_counter() - started))
        if full._vectors._projection is None:
            raise ValueError("reference lookup failed")
        _verify(reference, projected, warm, full._vectors._projection.scores)
        started = time.perf_counter()
        repeated = runner.run(_prepared(warm, cue))
        timings["same_query"].append(1000 * (time.perf_counter() - started))
        _verify(reference, repeated, warm, full._vectors._projection.scores)
    return {name: _latency(times) for name, times in timings.items()}


class _CountingEncoder(LocalMemoryEncoder):
    """Count submitted rows without changing the underlying MiniLM batches."""

    def __init__(self, model: LocalMemoryEncoder):
        self.model = model
        self.rows = 0

    def __call__(self, texts):
        self.rows += len(texts)
        return self.model(texts)


def _updates(samples, encoder, runner, size):
    """Alternate full scoring and asynchronous incremental scoring after each edit."""
    import numpy as np

    values, queries = _inputs(samples, size)
    counted = _CountingEncoder(encoder)
    warm = ConversationStateManager(memory_encoder=counted, max_memory_entries=size + 1)
    full = ConversationStateManager(memory_encoder=encoder, max_memory_entries=size + 1)
    store = warm._memory_store

    def put(key, text):
        store.add(MemoryEntry(scope="session", kind="note", key=key, text=text))

    for i, text in enumerate(values):
        put(f"item_{i}", text)
    warm.session_memory(current_text=queries[-1])
    timings = {}
    for case in ("correct_middle", "append", "remove_last", "rotate_first"):
        timings[case] = {"full": [], "incremental": [], "encoded_rows": [], "total_rows": []}

    def pair(case, cue, index):
        samples = timings[case]
        full._memory_store.replace(store.entries())
        full._vectors.invalidate()
        counted.rows = 0
        for name in (("full", "incremental") if index % 2 else ("incremental", "full")):
            started = time.perf_counter()
            if name == "full":
                reference = full.session_memory(current_text=cue)
            else:
                actual = runner.run(_prepared(warm, cue))
            samples[name].append(1000 * (time.perf_counter() - started))
        if full._vectors._projection is None:
            raise ValueError("reference lookup failed")
        _verify(reference, actual, warm, full._vectors._projection.scores)
        for k, vector in full._vectors._batches.items():
            if not np.array_equal(vector, warm._vectors._batches.get(k)):
                raise ValueError("incremental vector differs from full batch")
        samples["encoded_rows"].append(counted.rows)
        samples["total_rows"].append(1 + len(store.entries()))

    for i, cue in enumerate(queries):
        put(f"item_{size // 2}", f"{values[size // 2]} revision {i}")
        pair("correct_middle", cue, i)
        put("extra", values[i % size])
        pair("append", cue, i)
        store.remove(key="extra")
        pair("remove_last", cue, i)
    for i, cue in enumerate(queries):
        store.remove(key=f"item_{i}")
        put(f"replacement_{i}", values[i % size])
        pair("rotate_first", cue, i)
    for counts in timings.values():
        for method in ("full", "incremental"):
            counts[method] = _latency(counts[method])
        for field in ("encoded_rows", "total_rows"):
            counts[field] = sorted(set(counts[field]))
    return timings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--order", choices=("all", "oldest", "newest", "shuffled"), default="all")
    parser.add_argument("--verify-cache", action="store_true",
                        help="Check async score and projection parity, then measure stable and changing profiles")
    args = parser.parse_args()
    inputs = DATA.read_bytes()
    samples = json.loads(inputs)
    encoder = LocalMemoryEncoder(args.model_dir)
    orders = ["oldest", "shuffled", "newest"] if args.order == "all" else [args.order]
    result = {"fixture_sha256": hashlib.sha256(inputs).hexdigest(), "results": {}}
    with tempfile.TemporaryDirectory() as tmp, asyncio.Runner() as runner:
        for name, sample in samples.items():
            result["results"][name] = {
                order: measure(Path(tmp) / f"{name}-{order}", sample, order, encoder,
                               runner=runner if args.verify_cache else None) for order in orders
            }
        if args.verify_cache:
            result["performance"] = {
                str(n): _performance(Path(tmp) / str(n), samples, encoder, runner, n)
                for n in (1, 8, 30, 64, 88)
            }
            result["updates"] = {str(n): _updates(samples, encoder, runner, n) for n in (30, 88)}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
