from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Awaitable, Callable

from .chunker import chunk_pages
from .config import get_settings
from .contextualizer import contextualize_chunks
from .embedder import embed
from .milvus_store import MilvusStore
from .ollama_client import OllamaClient
from .pdf_parser import extract_title, parse_pdf

log = logging.getLogger(__name__)

ProgressCb = Callable[[str, dict], Awaitable[None] | None]


def _doc_id(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


async def ingest_pdf(
    path: Path,
    store: MilvusStore,
    ollama: OllamaClient,
    progress: ProgressCb | None = None,
) -> dict:
    import asyncio

    async def emit(stage: str, data: dict | None = None) -> None:
        if not progress:
            return
        try:
            res = progress(stage, data or {})
            if asyncio.iscoroutine(res):
                await res
        except Exception:
            pass

    s = get_settings()

    await emit("parsing", {"file_name": path.name})
    pages = parse_pdf(path)
    if not pages:
        await emit("done", {"file_name": path.name, "chunks": 0, "skipped": "empty"})
        return {"file_name": path.name, "chunks": 0, "skipped": "empty"}

    title = extract_title(path) or path.stem
    await emit("chunking", {"pages": len(pages)})
    chunks = chunk_pages(pages, chunk_size=s.chunk_size, overlap=s.chunk_overlap)
    if not chunks:
        await emit("done", {"file_name": path.name, "chunks": 0, "skipped": "no_chunks"})
        return {"file_name": path.name, "chunks": 0, "skipped": "no_chunks"}

    await emit("contextualizing", {"done": 0, "total": len(chunks)})

    async def on_ctx_progress(done: int, total: int) -> None:
        await emit("contextualizing", {"done": done, "total": total})

    full_text = "\n\n".join(p.text for p in pages)
    contexts = await contextualize_chunks(
        ollama,
        [c.text for c in chunks],
        title=title,
        full_text=full_text,
        concurrency=2,
        on_progress=on_ctx_progress,
    )

    await emit("embedding", {"total": len(chunks)})
    embed_inputs = [f"{ctx}\n{c.text}" for ctx, c in zip(contexts, chunks)]
    dense_vecs, sparse_vecs = embed(embed_inputs)

    await emit("indexing", {"total": len(chunks)})
    store.delete_by_file(path.name)

    doc_id = _doc_id(path)
    rows = []
    for c, ctx, dv, sv in zip(chunks, contexts, dense_vecs, sparse_vecs):
        rows.append(
            {
                "file_name": path.name,
                "doc_id": doc_id,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "ordinal": c.ordinal,
                "context": ctx[:4000],
                "text": c.text[:8000],
                "dense_vec": dv,
                "sparse_vec": sv,
            }
        )
    store.insert(rows)
    log.info("ingested %s: %d chunks", path.name, len(rows))
    result = {"file_name": path.name, "chunks": len(rows), "doc_id": doc_id, "title": title}
    await emit("done", result)
    return result
