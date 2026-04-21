from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .config import get_settings
from .ingest import ingest_pdf
from .milvus_store import MilvusStore
from .ollama_client import OllamaClient
from .rag import SYSTEM_PROMPT, build_rag_messages, retrieve

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("chatbot")

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "pdfs"
DATA_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="RAG Chatbot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_store: MilvusStore | None = None
_ollama: OllamaClient | None = None


def store() -> MilvusStore:
    global _store
    if _store is None:
        _store = MilvusStore()
    return _store


def ollama() -> OllamaClient:
    global _ollama
    if _ollama is None:
        _ollama = OllamaClient()
    return _ollama


@app.on_event("startup")
async def _startup() -> None:
    """Warm caches so first user request is fast."""
    import asyncio

    async def warm_reranker() -> None:
        try:
            from .reranker import _load as load_rr  # type: ignore

            await asyncio.to_thread(load_rr)
            log.info("reranker warm")
        except Exception:
            log.exception("reranker warm failed")

    async def warm_embedder() -> None:
        try:
            from .embedder import _load as load_em  # type: ignore

            await asyncio.to_thread(load_em)
            log.info("embedder warm")
        except Exception:
            log.exception("embedder warm failed")

    async def warm_ollama() -> None:
        try:
            await ollama().generate(prompt="hi", temperature=0.0)
            log.info("ollama warm")
        except Exception:
            log.exception("ollama warm failed")

    asyncio.create_task(warm_reranker())
    asyncio.create_task(warm_embedder())
    asyncio.create_task(warm_ollama())


@app.on_event("shutdown")
async def _shutdown() -> None:
    if _ollama is not None:
        await _ollama.aclose()


@app.get("/api/health")
async def health() -> dict:
    s = get_settings()
    return {
        "ok": True,
        "llm_model": s.ollama_llm_model,
        "embed_model": s.ollama_embed_model,
        "collection": s.milvus_collection,
        "reranker": {"model": s.reranker_model, "device": s.reranker_device},
    }


@app.get("/api/files")
async def list_files() -> dict:
    return {"files": store().list_files()}


@app.delete("/api/files/{file_name}")
async def delete_file(file_name: str) -> dict:
    n = store().delete_by_file(file_name)
    # also remove the PDF from disk if exists
    p = DATA_DIR / file_name
    if p.exists():
        p.unlink()
    return {"deleted": n, "file_name": file_name}


@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="only .pdf files are supported")
    dest = DATA_DIR / file.filename
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        info = await ingest_pdf(dest, store(), ollama())
    except Exception as e:
        log.exception("ingest failed")
        raise HTTPException(status_code=500, detail=f"ingest failed: {e.__class__.__name__}: {e}")
    return info


@app.post("/api/upload/stream")
async def upload_pdf_stream(file: UploadFile = File(...)) -> StreamingResponse:
    import asyncio

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="only .pdf files are supported")
    dest = DATA_DIR / file.filename
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    async def progress(stage: str, data: dict) -> None:
        await queue.put((stage, data))

    async def worker() -> None:
        try:
            await ingest_pdf(dest, store(), ollama(), progress=progress)
        except Exception as e:
            log.exception("ingest failed")
            await queue.put(("error", {"error": f"{e.__class__.__name__}: {e}"}))
        finally:
            await queue.put(None)

    task = asyncio.create_task(worker())

    async def gen():
        while True:
            item = await queue.get()
            if item is None:
                break
            stage, data = item
            yield f"event: {stage}\ndata: " + json.dumps(data, ensure_ascii=False) + "\n\n"
        await task  # ensure task is finalized

    return StreamingResponse(gen(), media_type="text/event-stream")


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest) -> StreamingResponse:
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages required")
    user_msgs = [m for m in req.messages if m.role == "user"]
    if not user_msgs:
        raise HTTPException(status_code=400, detail="no user message")
    query = user_msgs[-1].content

    try:
        hits = await retrieve(query, store(), ollama())
    except Exception as e:
        log.exception("retrieve failed")
        raise HTTPException(status_code=500, detail=f"retrieve failed: {e.__class__.__name__}: {e}")

    history = [m.model_dump() for m in req.messages[:-1]]
    messages = build_rag_messages(history, query, hits)

    sources = [
        {
            "file_name": h.get("file_name"),
            "page_start": h.get("page_start"),
            "page_end": h.get("page_end"),
            "ordinal": h.get("ordinal"),
            "score": h.get("rerank_score", h.get("score")),
            "snippet": (h.get("text") or "")[:400],
        }
        for h in hits
    ]

    async def gen():
        # First frame: sources metadata.
        yield "event: sources\ndata: " + json.dumps({"sources": sources}, ensure_ascii=False) + "\n\n"
        try:
            async for chunk in ollama().chat_stream(messages, system=SYSTEM_PROMPT):
                yield "event: token\ndata: " + json.dumps({"t": chunk}, ensure_ascii=False) + "\n\n"
        except Exception as e:
            log.exception("generation failed")
            payload = json.dumps(
                {"error": f"{e.__class__.__name__}: {e}"}, ensure_ascii=False
            )
            yield "event: error\ndata: " + payload + "\n\n"
            return
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
