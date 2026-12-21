"""Optional in-process sentence encoding for Host Memory. No text or vector cache."""
from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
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
        for start in range(0, len(texts), 8):
            batch = self._tokenizer.encode_batch(texts[start:start + 8])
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


def semantic_scores(
    encoder: MemoryEncoder | None, query: str, visible: list[dict[str, Any]],
) -> list[float]:
    """One score per eligible row. An unusable batch never partially reorders Memory."""
    empty = [0.0] * len(visible)
    if encoder is None or not query.strip() or not visible:
        return empty
    if len(visible) > _MAX_CANDIDATES:
        logger.warning("memory_semantic_fallback reason=capacity rows=%d", len(visible))
        return empty
    import numpy as np

    texts = [query[:320], *(str(row.get("text") or "")[:320] for row in visible)]
    try:
        matrix = np.asarray(encoder(texts), dtype=np.float64)
        if matrix.ndim != 2 or matrix.shape[0] != len(visible) + 1 or not 2 <= matrix.shape[1] <= 4096:
            raise ValueError("invalid embedding shape")
        with np.errstate(all="raise"):
            lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
            if not np.isfinite(lengths).all() or (lengths <= 0).any():
                raise ValueError("invalid embedding norm")
            unit = matrix / lengths
            scores = np.clip(unit[1:] @ unit[0], -1.0, 1.0)
    except (ArithmeticError, OSError, RuntimeError, TypeError, ValueError) as exc:
        logger.warning("memory_semantic_fallback reason=%s rows=%d", type(exc).__name__, len(visible))
        return empty
    return [float(score) if score >= _MIN_COSINE else 0.0 for score in scores]
