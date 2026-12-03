"""Compare parsers on the subset S of documents that the (stopped) MinerU-VLM run covers.

Usage: python scripts/compare_parsers_subset.py
Writes reports/tables/p2_subset_mineru_vlm.csv and runs/2026-10-08_parse_subset_compare/{summary.md,config.yaml}.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval.parse_coverage import summarize  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import rescore_loss_variants as rv  # noqa: E402

RUNS = {
    "textlayer": "2026-10-07_parse_textlayer",
    "pymupdf_layout": "2026-10-07_parse_pymupdf_layout",
    "layout_residual_geom": "2026-10-08_parse_layout_residual_geom",
    "layout_residual": "2026-10-08_parse_layout_residual",
    "docling": "2026-10-08_parse_docling",
    "mineru": "2026-10-08_parse_mineru",
    "mineru_vlm": "2026-10-08_parse_mineru_vlm",
}
OUT = ROOT / "runs" / "2026-10-08_parse_subset_compare"
CSV = ROOT / "reports" / "tables" / "p2_subset_mineru_vlm.csv"
COLS = ["pages", "failures", "empty_pages", "scored_pages", "lost_pct_mean", "lost_pct_median",
        "share_pages_lost_le_1pct", "lost_total_pct", "invented_total_pct", "picture_total_pct",
        "sec_per_page_mean", "sec_per_page_p95"]


def load_rows(run: str) -> list[dict]:
    """Rows of a run; if a page occurs twice (retries) the last one wins."""
    p = ROOT / "runs" / run / "results.jsonl"
    last: dict[tuple, dict] = {}
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            last[(r["document_id"], r["page"])] = r
    return list(last.values())


def subset_summary(rows: list[dict], docs: set[str]) -> dict:
    """Summary on rows of `docs`; pages with an error are excluded from means and counted in `failures`."""
    sub = [r for r in rows if r["document_id"] in docs]
    ok = [r for r in sub if not r.get("error")]
    s = summarize(ok)
    s["pages"] = len(sub)
    s["failures"] = len(sub) - len(ok)
    return s


def f(v, nd=2):
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def main() -> int:
    vlm = load_rows(RUNS["mineru_vlm"])
    docs = {r["document_id"] for r in vlm}
    pages_S = {(r["document_id"], r["page"]) for r in vlm}
    table, modes = {}, {}
    for lab, run in RUNS.items():
        rows = load_rows(run)
        table[lab] = subset_summary(rows, docs)
        sub = [r for r in rows if r["document_id"] in docs]
        modes[lab] = sorted({str(r.get("latency_mode")) for r in sub})
        pg = rv.rescore(run, docs)
        for var in ("full", "content"):
            for k, v in rv.aggregate(pg, var).items():
                table[lab][f"{var}_{k}"] = v
        table[lab]["missing_pages"] = len(pages_S - {(r["document_id"], r["page"]) for r in sub})
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        NEW = [f"{v}_{c}" for v in ("full", "content") for c in rv.AGG_COLS[2:]]
        w.writerow(["parser", *COLS, "missing_pages", "latency_mode", *NEW])
        for lab, s in table.items():
            w.writerow([lab, *[("" if s[c] is None else s[c]) for c in COLS], s["missing_pages"], "/".join(modes[lab]),
                        *[("" if s[c] is None else s[c]) for c in NEW]])
    TWO = ["", "## Two loss variants, invented and duplicates (same 188 pages)", "",
           "`full` = reference is all text-layer words (as in the original runs). `content` = reference without spans < 4 pt and without "
           "rotated lines (|dir_y| > 0.3). The `textlayer` row under `content` is not a quality score: the textlayer parser outputs the "
           "decorative words that `content` removes, so they count as invented.",
           "", "**Loss and invented must always be read together.** `lost` is a multiset difference, so repeating a word that is present never "
           "reduces `lost` (and never covers a different missing word); it only raises `invented`. A parser that dumps text twice would "
           "show low loss and high invented/duplicates.", "",
           "Excess output words (in non-picture blocks) are split into duplicates (extra copies of words that exist in the reference) and "
           "absent (words not in the reference at all); both as % of output words.", "",
           "| parser | lost total % full | lost total % content | lost mean % full | lost mean % content | invented % of ref (full) | "
           "invented % of ref (content) | duplicates % of output (full / content) | absent % of output (full / content) |",
           "|---|---|---|---|---|---|---|---|---|"]
    for lab, s in table.items():
        TWO.append(f"| {lab} | {f(s['full_lost_total_pct'])} | {f(s['content_lost_total_pct'])} | {f(s['full_lost_pct_mean'])} | "
                   f"{f(s['content_lost_pct_mean'])} | {f(s['full_invented_pct_of_ref'])} | {f(s['content_invented_pct_of_ref'])} | "
                   f"{f(s['full_duplicates_pct_of_output'])} / {f(s['content_duplicates_pct_of_output'])} | "
                   f"{f(s['full_absent_pct_of_output'])} / {f(s['content_absent_pct_of_output'])} |")
    TWO += ["", "Full-corpus numbers for the 6 complete runs: `reports/tables/p2_loss_two_variants.csv` (`scripts/rescore_loss_variants.py`).", ""]
    x, y = table["mineru_vlm"]["sec_per_page_mean"], table["pymupdf_layout"]["sec_per_page_mean"]
    L = [f"# Parser comparison on the MinerU-VLM subset ({len(docs)} documents, {len(pages_S)} pages)", "",
         "Script: `python scripts/compare_parsers_subset.py`. The MinerU-VLM run was stopped by hand after 18 of 48 documents "
         "because of speed, so all parsers are restricted to these documents. Pages with an error are excluded from means "
         "and counted in `failures`; `missing_pages` = pages of the subset absent from that run.", "",
         "Latency mode: PyMuPDF-based parsers and textlayer measure per page; docling, mineru and mineru_vlm only "
         "record the whole-document time divided by pages (`whole_doc_avg`), so their p95 is a p95 over document "
         "averages repeated per page, not a true per-page p95. Modes per run are in the last column.", "",
         "| parser | pages | failures | missing | scored | lost mean % | lost median % | pages lost<=1% | lost total % | invented total % | in pictures % | s/page mean | s/page p95 | latency mode |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for lab, s in table.items():
        L.append(f"| {lab} | {s['pages']} | {s['failures']} | {s['missing_pages']} | {s['scored_pages']} | {f(s['lost_pct_mean'])} | "
                 f"{f(s['lost_pct_median'])} | {f(100 * s['share_pages_lost_le_1pct'] if s['share_pages_lost_le_1pct'] is not None else None, 0)}% | "
                 f"{f(s['lost_total_pct'])} | {f(s['invented_total_pct'])} | {f(s['picture_total_pct'])} | "
                 f"{f(s['sec_per_page_mean'], 3)} | {f(s['sec_per_page_p95'], 3)} | {'/'.join(modes[lab])} |")
    L += ["", f"MinerU 2.5 is unsuitable for the system in speed on this hardware: {x:.1f} s/page vs {y:.2f} s/page "
              f"(mean over the {len(pages_S)} pages; pymupdf_layout, per-page timing; mineru_vlm is a whole-document average).", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(L + TWO), encoding="utf-8")
    write_config(OUT, {"script": "compare_parsers_subset.py", "runs": RUNS, "subset_docs": sorted(docs)}, seed=None)
    print("\n".join(L + TWO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
