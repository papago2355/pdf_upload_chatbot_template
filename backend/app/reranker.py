"""
BGE reranker v2-m3. CPU by default, GPU switchable via env RERANKER_DEVICE=cuda.
Lazy-loaded so the API can start before the model is downloaded.
"""
from __future__ import annotations

import logging
import threading

from .config import get_settings

log = logging.getLogger(__name__)

_lock = threading.Lock()
_model = None


def _load():
    global _model
    if _model is not None:
        return _model
    with _lock:
        if _model is not None:
            return _model
        s = get_settings()
        from sentence_transformers import CrossEncoder

        log.info("loading reranker %s on %s", s.reranker_model, s.reranker_device)
        _model = CrossEncoder(s.reranker_model, device=s.reranker_device, trust_remote_code=False)
        return _model


def rerank(query: str, candidates: list[dict], text_key: str = "text", top_n: int | None = None) -> list[dict]:
    if not candidates:
        return []
    model = _load()
    pairs = [(query, c.get(text_key, "") or "") for c in candidates]
    scores = model.predict(pairs, convert_to_numpy=True, show_progress_bar=False)
    for c, s in zip(candidates, scores):
        c["rerank_score"] = float(s)
    candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
    return candidates[:top_n] if top_n else candidates
