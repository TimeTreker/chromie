"""Optional in-process sentence encoding for Host Memory. Only the Host owns reuse."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np


logger = logging.getLogger("chromie.orchestrator.memory")
MemoryEncoder = Callable[[list[str]], "np.ndarray"]
# Xenova/paraphrase-multilingual-MiniLM-L12-v2, revision 2c4055b12046f11709e9df2c122e59ffbdc2f900.
_MODEL_SHA256 = "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc"
_TOKENIZER_SHA256 = "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441"
_MAX_CANDIDATES = 96
_BATCH_SIZE = 8
_RETRIEVAL_TIMEOUT = 0.5
# Calibrated on the prior bilingual samples only. Applies to this model and pooling.
_MIN_COSINE = 0.50


def _checked_bytes(path: Path, digest: str) -> bytes:
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"unexpected memory encoder artifact: {path.name}")
    return content


class LocalMemoryEncoder:
    """Load the pinned multilingual MiniLM artifacts before accepting turns."""

    def __init__(self, directory: Path) -> None:
        import onnxruntime as ort
        from onnxruntime.capi import onnxruntime_pybind11_state as errors
        from tokenizers import Tokenizer

        self._tokenizer = Tokenizer.from_buffer(_checked_bytes(directory / "tokenizer.json", _TOKENIZER_SHA256))
        self._tokenizer.enable_truncation(max_length=128)
        self._tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            _checked_bytes(directory / "model_quantized.onnx", _MODEL_SHA256),
            sess_options=options, providers=["CPUExecutionProvider"],
        )
        self._errors = (errors.Fail, errors.InvalidArgument, errors.RuntimeException,
                        errors.EPFail, errors.NotImplemented, errors.InvalidGraph)

    def __call__(self, texts: list[str]) -> np.ndarray:
        import numpy as np

        vectors = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = self._tokenizer.encode_batch(texts[start:start + _BATCH_SIZE])
            ids = np.asarray([item.ids for item in batch], dtype=np.int64)
            mask = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
            inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            try:
                hidden, = self._session.run(["last_hidden_state"], inputs)
            except self._errors as exc:
                raise RuntimeError("local Memory encoding failed") from exc
            weights = mask[:, :, None].astype(np.float32)
            vectors.append((hidden * weights).sum(axis=1) / weights.sum(axis=1))
        return np.concatenate(vectors)


@dataclass(frozen=True)
class _Projection:
    scores: list[float]
    tail: np.ndarray | None


def _encode(encoder: MemoryEncoder, texts: list[str], tail: np.ndarray | None) -> _Projection | None:
    """Pure worker input. Quantization and padding depend on the whole eight-row batch."""
    import numpy as np

    try:
        inputs = list(texts) if tail is None else texts[:_BATCH_SIZE]
        matrix = np.asarray(encoder(inputs), dtype=np.float64)
        if matrix.ndim != 2 or matrix.shape[0] != len(inputs) or not 2 <= matrix.shape[1] <= 4096:
            raise ValueError("invalid embedding shape")
        if tail is not None:
            matrix = np.concatenate((matrix, tail))
        if matrix.shape[0] != len(texts):
            raise ValueError("invalid cached embedding shape")
        with np.errstate(all="raise"):
            lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
            if not np.isfinite(lengths).all() or (lengths <= 0).any():
                raise ValueError("invalid embedding norm")
            unit = matrix / lengths
            scores = np.clip(unit[1:] @ unit[0], -1.0, 1.0)
        # Only the pinned encoder guarantees independent batches. Copy to avoid
        # retaining the query vector or sharing writable provider-owned storage.
        if tail is None and isinstance(encoder, LocalMemoryEncoder) and len(texts) > _BATCH_SIZE:
            tail = matrix[_BATCH_SIZE:].copy()
            tail.flags.writeable = False
        return _Projection([float(s) if s >= _MIN_COSINE else 0.0 for s in scores], tail)
    except (ArithmeticError, OSError, RuntimeError, TypeError, ValueError) as exc:
        logger.warning("memory_semantic_fallback reason=%s rows=%d", type(exc).__name__, len(texts) - 1)
        return None


def _inputs(query: str, visible: list[dict[str, Any]]) -> list[str]:
    if not query.strip() or not visible:
        return []
    if len(visible) > _MAX_CANDIDATES:
        logger.warning("memory_semantic_fallback reason=capacity rows=%d", len(visible))
        return []
    return [query[:320], *(str(row.get("text") or "")[:320] for row in visible)]


def semantic_scores(
    encoder: MemoryEncoder | None, query: str, visible: list[dict[str, Any]],
) -> list[float]:
    """Uncached reference used for independent offline score attribution."""
    texts = _inputs(query, visible) if encoder is not None else []
    result = _encode(encoder, texts, None) if encoder is not None and texts else None
    return result.scores if result else [0.0] * len(visible)


def _digest(value: Any) -> bytes:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).digest()


class MemoryVectorCache:
    """One projection per conversation manager. Only the owner reads or publishes it."""

    def __init__(self, encoder: MemoryEncoder | None) -> None:
        self.encoder = encoder
        self._pending: asyncio.Future[_Projection | None] | None = None
        self._generation = 0
        self.invalidate()

    def invalidate(self) -> None:
        self._generation += 1
        self._scope: bytes | None = None
        self._query: bytes | None = None
        self._projection: _Projection | None = None

    def _lookup(self, scope: tuple, query: str, visible: list[dict[str, Any]]) -> tuple[list[str], bytes]:
        if self.encoder is None:
            return [], b""
        if not visible or len(visible) > _MAX_CANDIDATES:
            self.invalidate()
        else:
            identity = _digest((scope, visible))
            if identity != self._scope:
                self.invalidate()
                self._scope = identity
        texts = _inputs(query, visible)
        return texts, _digest(texts[0]) if texts else b""

    def _hit(self, key: bytes) -> bool:
        return self._projection is not None and self._query == key

    def scores(self, scope: tuple, query: str, visible: list[dict[str, Any]]) -> tuple[list[float], bool]:
        """Return scores and whether synchronous inference requires a fresh store read."""
        encoded = False
        texts, key = self._lookup(scope, query, visible)
        if texts and self.encoder is not None and not self._hit(key) and self._pending is None:
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                encoded = True
                generation = self._generation
                result = _encode(self.encoder, texts, self._projection.tail if self._projection else None)
                if generation == self._generation:
                    self._query, self._projection = key, result
            else:
                logger.debug("memory_semantic_fallback reason=unprepared")
        if self._projection is not None and self._query == key:
            return self._projection.scores, encoded
        return [0.0] * len(visible), encoded

    async def prepare(
        self, scope: tuple, query: str, visible: list[dict[str, Any]], *, current: Callable[[], bool],
    ) -> None:
        texts, key = self._lookup(scope, query, visible)
        if not texts or self.encoder is None or self._hit(key):
            return
        if self._pending is not None:
            logger.warning("memory_semantic_fallback reason=busy")
            return
        generation = self._generation
        tail = self._projection.tail if self._projection else None
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _RETRIEVAL_TIMEOUT
        try:
            job = loop.run_in_executor(None, _encode, self.encoder, texts, tail)
        except RuntimeError:
            logger.warning("memory_semantic_fallback reason=executor_unavailable")
            return
        self._pending = job
        job.add_done_callback(self._finished)
        # Cancelling the waiter cannot stop native inference. Keep the slot
        # occupied until the worker exits. Only a live waiter may publish.
        done, _ = await asyncio.wait({job}, timeout=_RETRIEVAL_TIMEOUT)
        if not done or loop.time() > deadline:
            logger.warning("memory_semantic_fallback reason=timeout")
            return
        result = job.result()
        if not current() or generation != self._generation:
            logger.warning("memory_semantic_fallback reason=candidates_changed")
            return
        self._query, self._projection = key, result

    def _finished(self, job: asyncio.Future[_Projection | None]) -> None:
        self._pending = None
        if not job.cancelled() and job.exception() is not None:
            logger.error("memory_encoder_worker_failed type=%s", type(job.exception()).__name__)
