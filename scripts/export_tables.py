"""Export stage tables to reports/tables/*.csv (repeatable).

p2_parse_coverage.csv  - one row per parser, computed from results.jsonl via summarize()
p2_parse_gold.csv      - from runs/2026-10-08_parse_gold_v2/aggregate.json (fallback: _parse_gold)
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ragrules.eval.parse_coverage import summarize  # noqa: E402

OUT = ROOT / "reports" / "tables"
def _cov_runs() -> list[str]:
    """Auto-discover runs/*_parse_* with results.jsonl (gold evaluations excluded);
    unfinished runs (no summary.md) are skipped later with a message."""
    names = [p.name for p in sorted((ROOT / "runs").glob("*_parse_*"))
             if (p / "results.jsonl").exists() and not p.name.endswith("_parse_gold")
             and "_parse_gold_" not in p.name]
    return names
COV_COLS = ["run_id", "parser", "pages", "failures", "empty_pages", "scored_pages", "lost_pct_mean",
            "lost_pct_median", "share_pages_lost_le_1pct", "share_pages_lost_le_1pct_all", "invented_total_pct", "picture_total_pct",
            "sec_per_page_mean", "sec_per_page_p95", "latency_mode"]
GOLD_COLS = ["parser", "pages", "title_f1_strict", "title_f1_lenient", "levels_agree", "region_macro",
             "sidebar", "caption", "header_footer", "kendall_tau", "not_found_pct"]


def write(path: Path, cols, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path} ({len(rows)} rows)")


def coverage():
    rows = []
    for name in _cov_runs():
        run = ROOT / "runs" / name
        if not (run / "summary.md").exists():
            print(f"skip {name}: no summary.md (run not finished)")
            continue
        data = [json.loads(x) for x in (run / "results.jsonl").read_text(encoding="utf-8").splitlines()
                if x.strip()]
        s = summarize(data)
        modes = sorted({r.get("latency_mode") for r in data if r.get("latency_mode")})
        rows.append({"run_id": name, "parser": name.split("_parse_")[-1],
                     **{k: s[k] for k in COV_COLS[2:14]}, "latency_mode": "+".join(modes)})
    write(OUT / "p2_parse_coverage.csv", COV_COLS, rows)


def gold():
    p = ROOT / "runs" / "2026-10-08_parse_gold" / "aggregate.json"
    v2 = ROOT / "runs" / "2026-10-08_parse_gold_v2" / "aggregate.json"
    p = v2 if v2.exists() else p
    main = json.loads(p.read_text(encoding="utf-8"))["main"]
    rows = []
    for lab, g in main.items():
        ra = g["region_acc"]
        rows.append({"parser": lab, "pages": g["n_pages"], "title_f1_strict": g["title_strict"]["f1"],
                     "title_f1_lenient": g["title_lenient"]["f1"], "levels_agree": g["levels_agree"],
                     "region_macro": g["region_macro"], "sidebar": ra["sidebar"], "caption": ra["caption"],
                     "header_footer": ra["header_footer"], "kendall_tau": g["kendall_tau"],
                     "not_found_pct": g["not_found_pct"]})
    write(OUT / "p2_parse_gold.csv", GOLD_COLS, rows)


if __name__ == "__main__":
    coverage()
    gold()
