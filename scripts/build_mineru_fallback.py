"""Build the mineru_fallback parser run from finished runs (no PDF parsing, coverage re-scored).

python scripts/build_mineru_fallback.py [--fallback-run runs/2026-10-08_parse_pymupdf_layout2]
    [--threshold 2.0] [--out runs/2026-10-08_parse_mineru_fallback]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from run_parse import _fmt, load_results, pdf_path_for, write_summary  # noqa: E402
from ragrules.corpus.registry import load_registry  # noqa: E402
from ragrules.eval.parse_coverage import page_coverage, summarize  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl, write_blocks_jsonl  # noqa: E402
from ragrules.parsing.mineru_fallback import DEFAULT_THRESHOLD, NAME, compose_blocks, page_uses_fallback  # noqa: E402
from ragrules.parsing.textlayer import page_words  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

PRIMARY = "runs/2026-10-08_parse_mineru"
SENS = (1.0, 2.0, 5.0, 10.0)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary-run", default=PRIMARY)
    ap.add_argument("--fallback-run", default="runs/2026-10-08_parse_pymupdf_layout2")
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--registry", default="data/registry.jsonl")
    ap.add_argument("--out", default="runs/2026-10-08_parse_mineru_fallback")
    a = ap.parse_args(argv)
    prim, fb, out = ROOT / a.primary_run, ROOT / a.fallback_run, ROOT / a.out
    registry = ROOT / a.registry
    reg = [e.model_dump() for e in load_registry(registry)]
    docs = [r for r in reg if not r.get("is_scan") and not r.get("error")]
    prim_rows = load_results(prim / "results.jsonl")
    fb_rows = load_results(fb / "results.jsonl")
    rows_by = defaultdict(dict)
    for r in prim_rows:
        rows_by[r["document_id"]][r["page"]] = r
    out_rows, src_log, per_doc = [], [], {}
    run_id = out.name
    for d in docs:
        did = d["id"]
        pb, fbp = prim / "blocks" / f"{did}.jsonl", fb / "blocks" / f"{did}.jsonl"
        if not pb.exists():
            print(f"skip {did}: no mineru blocks", file=sys.stderr)
            continue
        pages = sorted(p for p in rows_by[did] if p > 0)
        blocks, src = compose_blocks(read_blocks_jsonl(pb), read_blocks_jsonl(fbp) if fbp.exists() else [],
                                     rows_by[did], a.threshold, pages)
        write_blocks_jsonl(blocks, out / "blocks" / f"{did}.jsonl")
        pdf = pdf_path_for(d, registry)
        for p in pages:
            cov = page_coverage(page_words(pdf, p), [b for b in blocks if b.page == p])
            r = {"run_id": run_id, "parser": NAME, "document_id": did, "page": p, **cov,
                 "latency_s": rows_by[did][p].get("latency_s"), "latency_mode": "from_mineru_run", "error": None,
                 "source": src[p], "mineru_lost_pct": rows_by[did][p].get("lost_pct"),
                 "created_at": dt.datetime.now(dt.timezone.utc).isoformat()}
            out_rows.append(r)
        per_doc[did] = (sum(1 for p in pages if src[p] == "fallback"), len(pages))
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_config(out, {"args": vars(a), "parser": NAME, "rule": "page lost_pct(mineru) > threshold -> fallback blocks",
                       "threshold": a.threshold, "primary_run": a.primary_run, "fallback_run": a.fallback_run},
                 seed=0)
    write_summary(out, NAME, out_rows)
    # ---- extra summary sections
    n = len(out_rows)
    nfb = sum(1 for r in out_rows if r["source"] == "fallback")
    lines = ["", f"## Fallback usage (threshold lost_pct > {a.threshold})", "",
             f"Pages on fallback ({Path(a.fallback_run).name}): {nfb} of {n} ({100 * nfb / n:.1f}%).", "",
             "### Top-10 documents by share of fallback pages", "", "| document | fallback pages | pages | share |",
             "|---|---|---|---|"]
    for did, (k, t) in sorted(per_doc.items(), key=lambda x: (-x[1][0] / max(x[1][1], 1), x[0]))[:10]:
        lines.append(f"| {did} | {k} | {t} | {100 * k / max(t, 1):.0f}% |")
    keys = [("lost_pct_mean", "lost % per page, mean"), ("lost_pct_median", "lost % per page, median"),
            ("lost_total_pct", "lost % total"), ("invented_total_pct", "invented % total"),
            ("share_pages_lost_le_1pct", "share pages lost<=1%")]
    cols = {NAME: summarize(out_rows), "mineru": summarize(prim_rows), Path(a.fallback_run).name.replace("2026-10-08_parse_", ""): summarize(fb_rows)}
    lines += ["", "### Text completeness (same functions as T2.5)", "",
              "| metric | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for k, label in keys:
        lines.append(f"| {label} | " + " | ".join(_fmt(c[k]) for c in cols.values()) + " |")

    def dups(rows):
        sc = [r for r in rows if not r.get("error") and not r.get("empty_page")]
        if any("invented_dup" not in r for r in sc):   # older runs have no duplicate split
            return None, None
        ref = sum(r["ref_words"] for r in sc)
        return 100 * sum(r.get("invented_dup", 0) for r in sc) / ref, 100 * sum(r.get("invented_new", 0) for r in sc) / ref
    lines.append("| duplicates % total (invented_dup) | " + " | ".join(_fmt(dups(rw)[0]) for rw in (out_rows, prim_rows, fb_rows)) + " |")
    lines.append("| invented new (not in text layer) % total | " + " | ".join(_fmt(dups(rw)[1]) for rw in (out_rows, prim_rows, fb_rows)) + " |")
    lines += ["", "### Sensitivity (counts only): pages that would go to fallback", "", "| threshold | pages | share |", "|---|---|---|"]
    prow = [r for r in prim_rows if r["page"] > 0]
    for t in SENS:
        k = sum(1 for r in prow if page_uses_fallback(r, t))
        lines.append(f"| {t:g}% | {k} | {100 * k / len(prow):.1f}% |")
    with (out / "summary.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"fallback pages {nfb}/{n} ({100 * nfb / n:.1f}%), docs {len(per_doc)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
