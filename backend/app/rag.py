from __future__ import annotations

from .config import get_settings
from .embedder import embed_one
from .milvus_store import MilvusStore
from .ollama_client import OllamaClient  # noqa: F401  (kept for API symmetry)
from .reranker import rerank


SYSTEM_PROMPT = (
    "You are a helpful assistant that answers ONLY using the provided context snippets. "
    "If the answer is not present in the context, say you don't know. "
    "Answer in the language of the user's question (Korean if Korean). "
    "Cite sources inline as [파일명 p.PAGE] or [filename p.PAGE] for each claim."
)


def build_context_block(hits: list[dict]) -> str:
    lines: list[str] = []
    for i, h in enumerate(hits, 1):
        pg = h.get("page_start")
        pg2 = h.get("page_end")
        page_str = f"p.{pg}" if pg == pg2 else f"p.{pg}-{pg2}"
        fn = h.get("file_name", "?")
        ctx = (h.get("context") or "").strip()
        text = (h.get("text") or "").strip()
        lines.append(f"[{i}] {fn} {page_str}\n{ctx}\n{text}")
    return "\n\n---\n\n".join(lines)


async def retrieve(query: str, store: MilvusStore, _ollama: OllamaClient) -> list[dict]:
    s = get_settings()
    q_dense, q_sparse = embed_one(query)
    cand = store.hybrid_search(
        query_dense=q_dense,
        query_sparse=q_sparse,
        top_k_dense=s.top_k_dense,
        top_k_sparse=s.top_k_sparse,
        limit=max(s.top_k_dense, s.top_k_sparse),
    )
    if not cand:
        return []
    reranked = rerank(query, cand, text_key="text", top_n=s.top_k_final)
    return reranked


def build_rag_messages(history: list[dict], query: str, hits: list[dict]) -> list[dict]:
    ctx_block = build_context_block(hits) if hits else "(no retrieved context)"
    user_turn = (
        "다음은 문서에서 검색된 컨텍스트입니다 / Retrieved context:\n\n"
        f"{ctx_block}\n\n"
        "위 컨텍스트만 사용하여 질문에 답하세요.\n"
        f"질문: {query}"
    )
    msgs = list(history or [])
    msgs.append({"role": "user", "content": user_turn})
    return msgs
