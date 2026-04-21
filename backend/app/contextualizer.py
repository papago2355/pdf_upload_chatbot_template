"""
Anthropic-style contextual retrieval: for each chunk, prepend a short LLM-
generated context that situates the chunk within the whole document.

We prompt in Korean+English so the LLM produces a structured tag regardless
of source language. Kept short (~1-3 sentences) to stay fast.
"""
from __future__ import annotations

import asyncio

from .ollama_client import OllamaClient


_SYS = (
    "You generate a short contextual preface that situates a document chunk "
    "inside the whole document. Output MUST be inside a single <context>...</context> "
    "tag. 1-3 sentences. Language: match the chunk's language (Korean if Korean). "
    "Be specific: section topic, subject entity, and what this chunk adds. "
    "Do NOT quote the chunk verbatim. Do NOT add anything outside the tag."
)

_USER_TMPL = """<document_title>{title}</document_title>
<document_summary>
{doc_summary}
</document_summary>
<chunk>
{chunk}
</chunk>

Return the <context>...</context> tag only."""


def _build_doc_summary(full_text: str, max_chars: int = 3500) -> str:
    # A cheap summary: head + tail slices. Robust and deterministic.
    if len(full_text) <= max_chars:
        return full_text
    half = max_chars // 2
    return full_text[:half] + "\n...\n" + full_text[-half:]


async def contextualize_chunks(
    client: OllamaClient,
    chunks: list[str],
    title: str,
    full_text: str,
    concurrency: int = 2,
    on_progress: "callable | None" = None,
) -> list[str]:
    """Return a list of <context>...</context> strings, same length as chunks.

    If on_progress is provided, it's called with (done, total) after each chunk.
    """
    doc_summary = _build_doc_summary(full_text)
    sem = asyncio.Semaphore(concurrency)
    total = len(chunks)
    done = 0
    lock = asyncio.Lock()

    async def one(chunk: str) -> str:
        nonlocal done
        async with sem:
            prompt = _USER_TMPL.format(title=title or "Untitled", doc_summary=doc_summary, chunk=chunk)
            try:
                out = await client.generate(prompt=prompt, system=_SYS, temperature=0.1)
            except Exception as e:  # pragma: no cover
                out = f"<context>(context generation failed: {e.__class__.__name__})</context>"
            out = out.strip()
            if "<context>" not in out:
                out = f"<context>{out}</context>"
        async with lock:
            done += 1
            if on_progress:
                try:
                    res = on_progress(done, total)
                    if asyncio.iscoroutine(res):
                        await res
                except Exception:
                    pass
        return out

    return await asyncio.gather(*(one(c) for c in chunks))
