"""Re-score finished parse runs from blocks/ on disk (no re-parsing) with two reference variants.

full    = words of page.get_text("text")  (as in the original runs)
content = same, without spans < 4 pt and without rotated lines (|dir_y| > 0.3)

Usage: python scripts/rescore_loss_variants.py
Writes reports/tables/p2_loss_two_variants.csv (full corpus, 6 runs; mineru_vlm on its 18 documents).
`lost` and `invented` must always be read together: a duplicated word never reduces `lost`.
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pymupdf  # noqa: E402

from ragrules.eval.parse_coverage import content_reference_words, page_coverage  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402
from ragrules.textnorm import words  # noqa: E402

RUNS = {
    "textlayer": "2026-10-07_parse_textlayer",
    "pymupdf_layout": "2026-10-07_parse_pymupdf_layout",
    "layout_residual_geom": "2026-10-08_parse_layout_residual_geom",
    "layout_residual": "2026-10-08_parse_layout_residual",
    "docling": "2026-10-08_parse_docling",
    "mineru": "2026-10-08_parse_mineru",
    "mineru_vlm": "2026-10-08_parse_mineru_vlm",
}
CSV = ROOT / "reports" / "tables" / "p2_loss_two_variants.csv"
_REG: dict | None = None
_REF: dict[str, dict[int, tuple[list[str], list[str]]]] = {}


def registry() -> dict:
    global _REG
    if _REG is None:
        _REG = {json.loads(x)["id"]: json.loads(x) for x in
                (ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
    return _REG


def refs(doc_id: str) -> dict[int, tuple[list[str], list[str]]]:
    """page -> (full words, content-only words), cached."""
    if doc_id not in _REF:
        row = registry()[doc_id]
        pdf = ROOT / (row.get("local_path") or f"data/pdfs/{doc_id}.pdf")
        out = {}
        with pymupdf.open(pdf) as doc:
            for i, pg in enumerate(doc, 1):
                out[i] = (words(pg.get_text("text")), content_reference_words(pg.get_text("dict")))
        _REF[doc_id] = out
    return _REF[doc_id]


def run_pages(run: str) -> list[tuple[str, int]]:
    last: dict = {}
    for ln in (ROOT / "runs" / run / "results.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            last[(r["document_id"], r["page"])] = r
    return [k for k, r in last.items() if not r.get("error")]


def rescore(run: str, docs: set[str] | None = None) -> list[dict]:
    """Per page: {"document_id","page","full": coverage, "content": coverage}."""
    out, cache = [], {}
    for doc, page in run_pages(run):
        if docs is not None and doc not in docs:
            continue
        if doc not in cache:
            p = ROOT / "runs" / run / "blocks" / f"{doc}.jsonl"
            cache[doc] = read_blocks_jsonl(p) if p.exists() else []
        blocks = [b for b in cache[doc] if b.page == page]
        full, cont = refs(doc)[page]
        out.append({"document_id": doc, "page": page,
                    "full": page_coverage(full, blocks), "content": page_coverage(cont, blocks)})
    return out


def aggregate(pages: list[dict], variant: str) -> dict:
    cov = [p[variant] for p in pages]
    sc = [c for c in cov if not c["empty_page"]]
    ref = sum(c["ref_words"] for c in sc)
    outw = sum(c["output_words"] for c in sc)

    def tot(k):
        return sum(c[k] for c in sc)

    pct = lambda a, b: 100.0 * a / b if b else None  # noqa: E731
    lp = [c["lost_pct"] for c in sc]
    return {
        "pages": len(cov), "scored_pages": len(sc),
        "lost_total_pct": pct(tot("lost"), ref),
        "lost_pct_mean": statistics.fmean(lp) if lp else None,
        "share_pages_lost_le_1pct": sum(x <= 1.0 for x in lp) / len(lp) if lp else None,
        "invented_pct_of_ref": pct(tot("invented"), ref),
        "duplicates_pct_of_output": pct(tot("invented_dup"), outw),
        "absent_pct_of_output": pct(tot("invented_new"), outw),
        "invented_pct_of_output": pct(tot("invented"), outw),
        "in_pictures_pct_of_ref": pct(tot("in_pictures"), ref),
    }


AGG_COLS = ["pages", "scored_pages", "lost_total_pct", "lost_pct_mean", "share_pages_lost_le_1pct",
            "invented_pct_of_ref", "duplicates_pct_of_output", "absent_pct_of_output",
            "invented_pct_of_output", "in_pictures_pct_of_ref"]


def main() -> int:
    vlm_docs = {d for d, _ in run_pages(RUNS["mineru_vlm"])}
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["scope", "parser", "reference", *AGG_COLS])
        for lab, run in RUNS.items():
            scopes = [("subset_18docs", vlm_docs)]
            if lab != "mineru_vlm":
                scopes.append(("full_corpus", None))
            for scope, docs in scopes:
                pages = rescore(run, docs)
                for var in ("full", "content"):
                    a = aggregate(pages, var)
                    w.writerow([scope, lab, var, *[("" if a[c] is None else round(a[c], 4) if isinstance(a[c], float) else a[c])
                                                   for c in AGG_COLS]])
            print(lab, "done")
    write_config(ROOT / "runs" / "2026-10-08_parse_subset_compare",
                 {"rescore_script": "rescore_loss_variants.py"}, seed=None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
