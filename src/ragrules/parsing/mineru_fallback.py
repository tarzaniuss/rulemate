"""mineru_fallback: MinerU blocks, but pages where MinerU loses much text are taken from a fallback parser.

Works on finished runs (like the hybrid parsers it composes ready blocks, no PDF parsing here).
Rule per page: lost_pct(MinerU, T2.5 metric from the mineru run's results.jsonl) > threshold -> all blocks of
the page come from the fallback run (default pymupdf_layout2); otherwise MinerU blocks. No MinerU row / row with
error / lost_pct None -> fallback; fallback page empty -> keep MinerU. Blocks are renumbered per document
(order 0..n, id <doc>:mineru_fallback:p<page>:b<i>), parser = "mineru_fallback". The source of each page is
returned in `sources` ({page: "mineru" | "fallback"}).
"""
from __future__ import annotations

from collections import defaultdict

from ragrules.schemas import Block

DEFAULT_THRESHOLD = 2.0
NAME = "mineru_fallback"


def page_uses_fallback(row: dict | None, threshold: float) -> bool:
    if row is None or row.get("error"):
        return True
    if row.get("lost_pct") is None:      # empty reference page: nothing to lose, keep MinerU
        return False
    return row["lost_pct"] > threshold


def compose_blocks(primary: list[Block], fallback: list[Block], rows: dict[int, dict],
                   threshold: float = DEFAULT_THRESHOLD, pages: list[int] | None = None
                   ) -> tuple[list[Block], dict[int, str]]:
    """rows: {page: results row of the primary run}. pages: pages to cover (default: all pages seen anywhere)."""
    by_p, by_f = defaultdict(list), defaultdict(list)
    for b in sorted(primary, key=lambda b: b.order):
        by_p[b.page].append(b)
    for b in sorted(fallback, key=lambda b: b.order):
        by_f[b.page].append(b)
    if pages is None:
        pages = sorted(set(by_p) | set(by_f) | set(rows))
    out: list[Block] = []
    sources: dict[int, str] = {}
    for p in pages:
        use_fb = page_uses_fallback(rows.get(p), threshold) and bool(by_f.get(p))
        src = by_f[p] if use_fb else by_p.get(p, [])
        sources[p] = "fallback" if use_fb else "mineru"
        for b in src:
            out.append(b)
    # renumber
    res: list[Block] = []
    cnt: dict[int, int] = defaultdict(int)
    for n, b in enumerate(out):
        j = cnt[b.page]
        cnt[b.page] += 1
        res.append(b.model_copy(update={"id": f"{b.document_id}:{NAME}:p{b.page}:b{j}", "order": n, "parser": NAME}))
    return res, sources
