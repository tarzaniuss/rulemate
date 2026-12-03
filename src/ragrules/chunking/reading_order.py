"""Column-aware reading order for one page (recursive XY-cut). Used by chunk_blocks(column_order=True).

Some layout models return boxes of a two-column page in a zig-zag by height (left heading, right heading, left text,
right text ...), so left- and right-column paragraphs interleave and a chunk glues the body of one box to the lead-in
of another. XY-cut: cut the page at a vertical gutter that no block crosses (left-to-right; tried first, because the lines
of two columns often align and would give false horizontal cuts), else at a horizontal band (top-to-bottom), recurse; a group that cannot be cut is read by (top, left). No per-document rules, no word lists.
"""
from __future__ import annotations

from ragrules.schemas import Block

GUTTER = 8.0      # min width of an empty vertical band to count as a column gutter (pt)
BAND = 0.5        # min height of an empty horizontal band (pt)


def _cut(blocks: list[Block], axis: int, gap: float) -> list[list[Block]] | None:
    lo, hi = (1, 3) if axis == 1 else (0, 2)
    srt = sorted(blocks, key=lambda b: (b.bbox[lo], b.bbox[hi]))
    groups, cur, end = [], [srt[0]], srt[0].bbox[hi]
    for b in srt[1:]:
        if b.bbox[lo] - end >= gap:
            groups.append(cur)
            cur, end = [b], b.bbox[hi]
        else:
            cur.append(b)
            end = max(end, b.bbox[hi])
    groups.append(cur)
    return groups if len(groups) > 1 else None


MAX_SPANNERS = 4  # at most this many page-wide blocks (title, picture) are taken out to expose a column gutter


def xy_order(blocks: list[Block]) -> list[Block]:
    if len(blocks) <= 1:
        return list(blocks)
    groups = _cut(blocks, 0, GUTTER)
    if groups:
        return [b for g in groups for b in xy_order(g)]
    # no gutter: page-wide blocks (full-width title, picture, table) may hide it. Take out the widest ones one by one until a
    # gutter appears; they then separate the page into bands read top to bottom (spanners in their own place).
    rest, span = list(blocks), []
    for _ in range(min(MAX_SPANNERS, len(blocks) - 2)):
        w = max(rest, key=lambda b: b.bbox[2] - b.bbox[0])
        rest.remove(w)
        span.append(w)
        if rest and _cut(rest, 0, GUTTER):
            span.sort(key=lambda b: (b.bbox[1], b.bbox[0]))
            out, bands, edge = [], [[] for _ in span], []
            for b in rest:                       # band k = blocks entirely above spanner k (and not above k-1); blocks inside a spanner follow it
                k = next((i for i, w2 in enumerate(span) if b.bbox[3] <= w2.bbox[1] + 2.0), len(span))
                (edge if k == len(span) else bands[k]).append(b)
            for k, w2 in enumerate(span):
                out += xy_order(bands[k]) + [w2]
            return out + xy_order(edge)
    groups = _cut(blocks, 1, BAND)
    if groups:
        return [b for g in groups for b in xy_order(g)]
    return sorted(blocks, key=lambda b: (b.bbox[1], b.bbox[0]))


def column_reading_order(blocks: list[Block]) -> list[Block]:
    """blocks sorted by (page, order) -> same blocks, each page in XY-cut order, `order` renumbered 0..n-1."""
    by: dict[int, list[Block]] = {}
    for b in blocks:
        by.setdefault(b.page, []).append(b)
    out: list[Block] = []
    for p in sorted(by):
        out += xy_order(by[p])
    return [b.model_copy(update={"order": i}) for i, b in enumerate(out)]
