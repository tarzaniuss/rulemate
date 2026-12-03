"""T2.10f: block-order audit for every parser (no GPU, no re-parse).
Per parser: share of docs with unique `order`, file already in (page, order) order, structural pages/chunk
with the OLD sort (by `order` only) vs the NEW sort (page, order), share of docs whose chunks (id, block_ids, text)
are unchanged by the fix, chunks spanning > 2 pages. Writes runs/2026-10-08_p8_order_audit/summary.md and
reports/tables/p8_order_audit.csv."""
from __future__ import annotations

import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import ragrules.chunking.structural as st  # noqa: E402
from ragrules.chunking.structural import chunk_blocks, pages_span_warnings  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402

RUNS = {"pymupdf_layout": "2026-10-07_parse_pymupdf_layout", "layout_residual": "2026-10-08_parse_layout_residual",
        "mineru": "2026-10-08_parse_mineru", "textlayer": "2026-10-07_parse_textlayer",
        "pymupdf_layout2": "2026-10-08_parse_pymupdf_layout2", "layout_residual2": "2026-10-08_parse_layout_residual2",
        "mineru_fallback": "2026-10-08_parse_mineru_fallback", "docling": "2026-10-08_parse_docling",
        "mineru_vlm": "2026-10-08_parse_mineru_vlm"}


def chunk_old(blocks):
    """Pre-fix behaviour: sort by global `order` only."""
    orig = st.sort_blocks
    st.sort_blocks = lambda bl: sorted(bl, key=lambda b: b.order)
    try:
        return chunk_blocks(blocks)
    finally:
        st.sort_blocks = orig


def ppc(chunks):
    return [len(c.pages) for c in chunks]


def main():
    out = ROOT / "runs/2026-10-08_p8_order_audit"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, run in RUNS.items():
        files = sorted((ROOT / "runs" / run / "blocks").glob("*.jsonl"))
        if not files:
            continue
        uniq = inorder = same = 0
        old_p, new_p = [], []
        old_span = new_span = nchunks = 0
        for f in files:
            bl = read_blocks_jsonl(f)
            if not bl:
                continue
            uniq += len({b.order for b in bl}) == len(bl)
            keys = [(b.page, b.order) for b in bl]
            inorder += keys == sorted(keys)
            co, cn = chunk_old(bl), chunk_blocks(bl)
            same += [(c.id, c.block_ids, c.text) for c in co] == [(c.id, c.block_ids, c.text) for c in cn]
            old_p += ppc(co)
            new_p += ppc(cn)
            old_span += len(pages_span_warnings(co))
            new_span += len(pages_span_warnings(cn))
            nchunks += len(cn)
        n = sum(1 for f in files if read_blocks_jsonl(f))
        rows.append({"parser": name, "docs": n, "unique_order_share": uniq / n, "file_in_page_order_share": inorder / n,
                     "pages_per_chunk_old": statistics.fmean(old_p), "pages_per_chunk_new": statistics.fmean(new_p),
                     "docs_chunks_unchanged_share": same / n, "chunks": nchunks,
                     "chunks_gt2pages_old": old_span, "chunks_gt2pages_new": new_span})
    cols = list(rows[0])
    with (ROOT / "reports/tables/p8_order_audit.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rows)
    md = ["# T2.10f: block order audit (structural chunking, old = sort by `order`, new = sort by (page, order))", "",
          "Computed by scripts/p8_order_audit.py from the stored blocks of each parser run (data not modified).", "",
          "| parser | docs | unique order | file in (page, order) order | pages/chunk old | pages/chunk new | docs with unchanged chunks | chunks >2 pages old | new |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['parser']} | {r['docs']} | {r['unique_order_share']:.1%} | {r['file_in_page_order_share']:.1%} | "
                  f"{r['pages_per_chunk_old']:.2f} | {r['pages_per_chunk_new']:.2f} | {r['docs_chunks_unchanged_share']:.1%} | "
                  f"{r['chunks_gt2pages_old']} | {r['chunks_gt2pages_new']} |")
    md += ["", "Chunk ids are `<doc>:structural:<index>` (positional), so they depend on order only through the chunk sequence; "
           "'unchanged' = same (id, block_ids, text) list for the document."]
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
