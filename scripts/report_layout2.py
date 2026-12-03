"""Table reports/tables/p2_hybrid_v2.csv (coverage, both reference variants) + promotion counts.

Usage: python scripts/report_layout2.py  (after the pymupdf_layout2 / layout_residual2 runs exist)
Promotion counts: picture blocks of pymupdf_layout (same ids/order) vs pymupdf_layout2.
"""
from __future__ import annotations

import csv
import glob
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from rescore_loss_variants import AGG_COLS, aggregate, rescore  # noqa: E402

from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402

RUNS = {
    "textlayer": "2026-10-07_parse_textlayer",
    "pymupdf_layout": "2026-10-07_parse_pymupdf_layout",
    "layout_residual": "2026-10-08_parse_layout_residual",
    "pymupdf_layout2": "2026-10-08_parse_pymupdf_layout2",
    "layout_residual2": "2026-10-08_parse_layout_residual2",
}


def promotions() -> dict:
    gold = set()
    for f in glob.glob(str(ROOT / "annotations/parsing/*.json")):
        g = json.load(open(f, encoding="utf-8"))
        gold.add((g["document_id"], g["page"]))
    res = {"corpus": Counter(), "gold": Counter()}
    for f in sorted(glob.glob(str(ROOT / "runs" / RUNS["pymupdf_layout2"] / "blocks" / "*.jsonl"))):
        doc = Path(f).stem
        new = read_blocks_jsonl(Path(f))
        old = {b.id.replace(":pymupdf_layout:", ":X:"): b
               for b in read_blocks_jsonl(ROOT / "runs" / RUNS["pymupdf_layout"] / "blocks" / f"{doc}.jsonl")}
        for b in new:
            o = old.get(b.id.replace(":pymupdf_layout2:", ":X:"))
            if o is None or o.region != "picture":
                continue
            for scope in ("corpus",) + ((("gold",)) if (doc, b.page) in gold else ()):
                res[scope][b.region] += 1
    return {k: dict(v) for k, v in res.items()}


def main() -> int:
    out = ROOT / "reports/tables/p2_hybrid_v2.csv"
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["scope", "parser", "reference", *AGG_COLS])
        for lab, run in RUNS.items():
            pages = rescore(run, None)
            for var in ("full", "content"):
                a = aggregate(pages, var)
                w.writerow(["full_corpus", lab, var, *[("" if a[c] is None else round(a[c], 4) if isinstance(a[c], float) else a[c]) for c in AGG_COLS]])
            print(lab, "done")
    print(json.dumps(promotions()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
