"""
BGE-M3 embedder: produces dense + sparse (lexical) vectors in one pass.

Why BGE-M3 (not Ollama + BM25):
- Multilingual, strong on Korean.
- Sparse output is a semantically-weighted bag-of-tokens — Milvus can index
  it as SPARSE_FLOAT_VECTOR for lexical-style hybrid search, without needing
  Milvus 2.5's BM25 Function (we're on Milvus 2.4.11).

Device controlled via RERANKER_DEVICE (shared knob). CPU by default.
"""
from __future__ import annotations

import logging
import threading
from typing import Iterable

from .config import get_settings

log = logging.getLogger(__name__)

_lock = threading.Lock()
_model = None
DENSE_DIM = 1024


def _load():
    global _model
    if _model is not None:
        return _model
    with _lock:
        if _model is not None:
            return _model
        from FlagEmbedding import BGEM3FlagModel

        s = get_settings()
        use_fp16 = s.reranker_device.startswith("cuda")
        log.info("loading BGE-M3 embedder on %s (fp16=%s)", s.reranker_device, use_fp16)
        _model = BGEM3FlagModel(
            "BAAI/bge-m3",
            use_fp16=use_fp16,
            device=s.reranker_device,
        )
        return _model


def _as_sparse_dict(lw: dict) -> dict:
    # FlagEmbedding returns {token_id(str): weight(float32)}; Milvus accepts
    # dict[int, float]. Coerce keys and drop zero/near-zero entries.
    out: dict[int, float] = {}
    for k, v in lw.items():
        try:
            idx = int(k)
        except (TypeError, ValueError):
            continue
        fv = float(v)
        if fv > 1e-6:
            out[idx] = fv
    return out


def embed(texts: list[str]) -> tuple[list[list[float]], list[dict]]:
    """Return (dense_vectors, sparse_dicts) for a list of texts."""
    if not texts:
        return [], []
    model = _load()
    out = model.encode(
        texts,
        batch_size=8,
        max_length=8192,
        return_dense=True,
        return_sparse=True,
        return_colbert_vecs=False,
    )
    dense = [list(map(float, v)) for v in out["dense_vecs"]]
    sparse = [_as_sparse_dict(lw) for lw in out["lexical_weights"]]
    return dense, sparse


def embed_one(text: str) -> tuple[list[float], dict]:
    d, s = embed([text])
    return d[0], s[0]
