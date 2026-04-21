"""
Korean-aware PDF parser.

Strategy:
- PyMuPDF (fitz) is robust with CJK when fonts are embedded — which covers most
  modern Korean PDFs. We also try pymupdf4llm's markdown extraction which
  preserves layout/structure (headings, lists, tables) better than raw text.
- We normalize NFC (Hangul composition) and clean up soft-hyphens / dangling
  whitespace that frequently appear in Korean technical PDFs.
- Per-page text is returned with page numbers so we can cite sources.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import fitz  # pymupdf


_SOFT_HYPHEN = "­"
_ZERO_WIDTH = re.compile(r"[​-‏﻿]")
_MULTI_WS = re.compile(r"[ \t]+")
_MULTI_NL = re.compile(r"\n{3,}")


def _clean_korean_text(t: str) -> str:
    if not t:
        return ""
    t = unicodedata.normalize("NFC", t)
    t = t.replace(_SOFT_HYPHEN, "")
    t = _ZERO_WIDTH.sub("", t)
    # Korean PDFs often have broken line wraps mid-sentence; collapse spaces.
    t = _MULTI_WS.sub(" ", t)
    t = _MULTI_NL.sub("\n\n", t)
    return t.strip()


@dataclass
class PageText:
    page: int  # 1-indexed
    text: str


def parse_pdf(path: str | Path) -> list[PageText]:
    """Return list of PageText with cleaned text per page."""
    path = str(path)
    pages: list[PageText] = []
    with fitz.open(path) as doc:
        for i, page in enumerate(doc):
            # "blocks" preserves reading order better than plain "text" for
            # multi-column Korean docs; fall back to text if blocks are empty.
            blocks = page.get_text("blocks") or []
            if blocks:
                # block = (x0, y0, x1, y1, text, block_no, block_type)
                blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                raw = "\n".join(b[4] for b in blocks if isinstance(b[4], str))
            else:
                raw = page.get_text("text") or ""
            pages.append(PageText(page=i + 1, text=_clean_korean_text(raw)))
    return pages


def extract_title(path: str | Path) -> str | None:
    try:
        with fitz.open(str(path)) as doc:
            meta_title = (doc.metadata or {}).get("title")
            if meta_title and meta_title.strip():
                return meta_title.strip()
    except Exception:
        pass
    return None
