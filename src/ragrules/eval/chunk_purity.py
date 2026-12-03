"""Chunk purity for chunks that hold a gold quote (experiments/layout_figure_split.yaml, metric b).

boxes   = number of distinct blocks (= layout boxes) the chunk is built from;
outside = share of chunk words that do not belong to the "gold block", the block of the chunk that shares the most
          words with the quote (multiset intersection). 0 = the chunk is the quote's own box, near 1 = mostly other text.
"""
from __future__ import annotations

from collections import Counter

from ragrules.schemas import Block, Chunk
from ragrules.textnorm import words


def gold_block(quote: str, chunk: Chunk, blocks_by_id: dict[str, Block]) -> Block | None:
    q = Counter(words(quote))
    best, best_n = None, -1
    for bid in dict.fromkeys(chunk.block_ids):
        b = blocks_by_id.get(bid)
        if b is None:
            continue
        n = sum((q & Counter(words(b.text))).values())
        if n > best_n:
            best, best_n = b, n
    return best


def purity(quote: str, chunk: Chunk, blocks_by_id: dict[str, Block]) -> dict:
    cw = words(chunk.text)
    gb = gold_block(quote, chunk, blocks_by_id)
    if not cw or gb is None:
        return {"boxes": len(set(chunk.block_ids)), "outside": None}
    inside = sum((Counter(cw) & Counter(words(gb.text))).values())
    return {"boxes": len(set(chunk.block_ids)), "outside": 1.0 - inside / len(cw)}
