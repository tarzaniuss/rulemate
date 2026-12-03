"""Table-of-contents / index chunks (no LLM): dot leaders, page-number lists, almost no letters. Such chunks carry
no rules; they are dropped at selection time (retrieval candidates, anchors, section expansion), not at indexing."""
from __future__ import annotations

import re

_LEADER_RE = re.compile(r"(?:\.\s?){4,}")                      # ". . . . ." or "....."
_LINE_PAGE_RE = re.compile(r"[\w)»\"”.]\s*[.\s·…]*\s*\*{0,2}\d{1,3}\*{0,2}\s*\|?\s*$")


def toc_features(text: str) -> dict:
    t = text or ""
    flat = re.sub(r"\s+", "", t)
    n = max(len(flat), 1)
    leaders = sum(len(re.sub(r"\s+", "", m.group(0))) for m in _LEADER_RE.finditer(t))
    letters = sum(ch.isalpha() for ch in flat)
    lines = [ln.strip() for ln in re.split(r"[\n|]", t) if ln.strip()]
    paged = sum(1 for ln in lines if _LINE_PAGE_RE.search(ln) and len(ln) < 90)
    return {"leader_share": leaders / n, "letter_share": letters / n,
            "paged_lines": paged / max(len(lines), 1), "n_lines": len(lines)}


def is_toc_chunk(text: str) -> bool:
    """Mostly dot leaders (>= 25% of the characters), or a list of lines ending in page numbers (>= 6 lines, >= 70%
    of them) with few letters, or an extremely low letter share (< 30%) in a text of some length."""
    f = toc_features(text)
    if len(re.sub(r"\s+", "", text or "")) < 40:
        return False
    if f["leader_share"] >= 0.25:
        return True
    if f["n_lines"] >= 6 and f["paged_lines"] >= 0.7 and f["letter_share"] < 0.75:
        return True
    return f["letter_share"] < 0.30
