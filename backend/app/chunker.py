"""
Chunking for Korean + general text.

Character-based sliding window with soft boundaries at sentence-ish delimiters.
Korean uses both Korean punctuation ('다.', '까?', etc.) and western punctuation;
we look for a safe break within a tail window to avoid cutting mid-sentence.
"""
from __future__ import annotations

from dataclasses import dataclass

from .pdf_parser import PageText


_BREAKERS = tuple(".!?…。！？\n")


@dataclass
class Chunk:
    text: str
    page_start: int
    page_end: int
    ordinal: int  # order in document


def _soft_break(text: str, target_end: int, tail: int = 200) -> int:
    """Find a nice break point near target_end (end exclusive)."""
    if target_end >= len(text):
        return len(text)
    lo = max(0, target_end - tail)
    best = target_end
    for i in range(target_end, lo, -1):
        if text[i - 1] in _BREAKERS:
            best = i
            break
    return best


def chunk_pages(pages: list[PageText], chunk_size: int = 900, overlap: int = 120) -> list[Chunk]:
    """Produce chunks across pages, preserving page_start/page_end mapping."""
    if not pages:
        return []

    # Flatten with page offset map.
    parts: list[str] = []
    offsets: list[tuple[int, int, int]] = []  # (start, end, page)
    cursor = 0
    for p in pages:
        if not p.text:
            continue
        piece = p.text + "\n"
        parts.append(piece)
        start = cursor
        cursor += len(piece)
        offsets.append((start, cursor, p.page))
    full = "".join(parts)
    if not full.strip():
        return []

    def page_at(pos: int) -> int:
        for s, e, pg in offsets:
            if s <= pos < e:
                return pg
        return offsets[-1][2]

    chunks: list[Chunk] = []
    i = 0
    ordinal = 0
    n = len(full)
    while i < n:
        end = min(n, i + chunk_size)
        end = _soft_break(full, end)
        if end <= i:  # safety
            end = min(n, i + chunk_size)
        text = full[i:end].strip()
        if text:
            chunks.append(
                Chunk(
                    text=text,
                    page_start=page_at(i),
                    page_end=page_at(max(i, end - 1)),
                    ordinal=ordinal,
                )
            )
            ordinal += 1
        if end >= n:
            break
        i = max(end - overlap, i + 1)
    return chunks
