"""Context selection: whole chunks only (never cut). Tokens = chunking.structural.est_tokens(chunk.text).
All functions take chunks ALREADY in rank order and return (selected chunks, total est. tokens)."""
from __future__ import annotations

from ragrules.chunking.structural import est_tokens
from ragrules.schemas import Chunk


def tok(c: Chunk) -> int:
    return est_tokens(c.text)


def select_top_k(ranked: list[Chunk], k: int) -> tuple[list[Chunk], int]:
    sel = list(ranked[:k])
    return sel, sum(tok(c) for c in sel)


def select_by_tokens(ranked: list[Chunk], budget: int, min_one: bool = True) -> tuple[list[Chunk], int]:
    """Take chunks by rank while the NEXT one still fits into the budget; stop at the first one that does not
    (no skipping to smaller chunks further down, so the rank order is respected). The first chunk is always
    taken if min_one (a single chunk is <= 512 est. tokens by construction)."""
    sel: list[Chunk] = []
    total = 0
    for c in ranked:
        t = tok(c)
        if total + t > budget and not (min_one and not sel):
            break
        sel.append(c)
        total += t
    return sel, total


def select_adaptive(ranked: list[Chunk], scores: list[float], threshold: float, cap_k: int = 8,
                    cap_tokens: int = 2500) -> tuple[list[Chunk], int]:
    """By rank while reranker score >= threshold, at most cap_k chunks and cap_tokens tokens, at least 1 chunk."""
    sel: list[Chunk] = []
    total = 0
    for c, s in zip(ranked, scores):
        t = tok(c)
        if sel and (s < threshold or len(sel) >= cap_k or total + t > cap_tokens):
            break
        sel.append(c)
        total += t
    return sel, total
