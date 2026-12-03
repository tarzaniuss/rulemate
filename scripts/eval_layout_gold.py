"""Evaluate parsers on the layout gold.

Usage: python scripts/eval_layout_gold.py --runs runs/2026-10-07_parse_textlayer,runs/... --out runs/2026-10-08_parse_gold/
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval.layout_gold import REGIONS, aggregate, evaluate_page, load_gold  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402


def f(x, pct=False, nd=2):
    if x is None:
        return "n/a"
    return f"{100 * x:.0f}%" if pct else f"{x:.{nd}f}"


def label_of(run_dir: Path) -> str:
    return run_dir.name.split("_parse_")[-1]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gold", default=str(ROOT / "annotations/parsing"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_config(out, {"args": vars(a), "script": "eval_layout_gold.py"}, seed=None)
    gold = load_gold(a.gold)
    total_pages = len(gold)

    results, agg, agg_amb, cover = [], {}, {}, {}
    levels_seen: dict[str, set] = {}
    for rd in [Path(x) for x in a.runs.split(",") if x.strip()]:
        label = label_of(rd)
        cache: dict[str, list] = {}
        pages, pages_amb, missing = [], [], []
        for g in gold:
            doc = g["document_id"]
            if doc not in cache:
                p = rd / "blocks" / f"{doc}.jsonl"
                cache[doc] = read_blocks_jsonl(p) if p.exists() else None
            blocks = cache[doc]
            if blocks is None:
                missing.append(f"{doc}_p{g['page']}")
                continue
            pb = [b for b in blocks if b.page == g["page"]]
            levels_seen.setdefault(label, set()).update(b.header_level for b in pb if b.region == "title")
            r = evaluate_page(g, pb)
            pages.append(r)
            pages_amb.append(evaluate_page(g, pb, include_ambiguous=True))
            results.append({"parser": label, "run": rd.name, **r})
        cover[label] = (len(pages), missing)
        if pages:
            agg[label] = aggregate(pages)
            agg_amb[label] = aggregate(pages_amb)

    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for r in results:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "aggregate.json").write_text(
        json.dumps({"main": agg, "with_ambiguous": agg_amb}, ensure_ascii=False, indent=1), encoding="utf-8")

    L = ["# Layout gold evaluation (T2.8)", "",
         f"Gold: {total_pages} pages of annotations/parsing. Command: `python scripts/eval_layout_gold.py --runs {a.runs} --out {a.out}`.",
         "", "## Main table (ambiguous gold blocks excluded)", "",
         "| parser | pages | title F1 strict | title F1 lenient | levels agree | region macro-acc | sidebar | caption | header_footer | Kendall tau | not found |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for lab, g in agg.items():
        ra = g["region_acc"]
        L.append(f"| {lab} | {cover[lab][0]}/{total_pages} | {f(g['title_strict']['f1'])} | {f(g['title_lenient']['f1'])} | "
                 f"{f(g['levels_agree'], True)} ({g['level_pairs']} pairs) | {f(g['region_macro'])} | {f(ra['sidebar'], True)} | "
                 f"{f(ra['caption'], True)} | {f(ra['header_footer'], True)} | {f(g['kendall_tau'])} ({g['tau_pages']} pg) | {f(g['not_found_pct'] / 100 if g['not_found_pct'] is not None else None, True)} |")
    for lab in cover:
        if lab not in agg:
            L.append(f"| {lab} | 0/{total_pages} | no data | | | | | | | | |")

    for lab, g in agg.items():
        if g["levels_agree"] == 0 and levels_seen.get(lab, set()) <= {1}:
            L += ["", f"Note: levels agree = 0% for {lab} means the parser gives no heading levels "
                      "(every title block has level 1), not that it gets them wrong."]
    L += ["", "## Title precision / recall (strict | lenient)", "", "| parser | P strict | R strict | P lenient | R lenient |", "|---|---|---|---|---|"]
    for lab, g in agg.items():
        s, l = g["title_strict"], g["title_lenient"]
        L.append(f"| {lab} | {f(s['precision'])} | {f(s['recall'])} | {f(l['precision'])} | {f(l['recall'])} |")

    L += ["", "## Region accuracy per class (share of gold blocks of the class labelled correctly; n in header)", ""]
    first = next(iter(agg.values()), None)
    if first:
        L.append("| parser | " + " | ".join(f"{r} (n={first['region_n'][r]})" for r in REGIONS) + " |")
        L.append("|---|" + "---|" * len(REGIONS))
        for lab, g in agg.items():
            L.append(f"| {lab} | " + " | ".join(f(g["region_acc"][r], True) for r in REGIONS) + " |")
        L += ["", "Note: n differs slightly between parsers only if a page is missing; the header shows the first parser."]

    L += ["", "## Same metrics including ambiguous gold blocks", "",
          "| parser | title F1 strict | title F1 lenient | levels agree | region macro-acc | Kendall tau |", "|---|---|---|---|---|---|"]
    for lab, g in agg_amb.items():
        L.append(f"| {lab} | {f(g['title_strict']['f1'])} | {f(g['title_lenient']['f1'])} | {f(g['levels_agree'], True)} | "
                 f"{f(g['region_macro'])} | {f(g['kendall_tau'])} |")

    L += ["", "## Data coverage", ""]
    for lab, (n, miss) in cover.items():
        L.append(f"- {lab}: {n}/{total_pages} pages evaluated" + (f"; no data for: {', '.join(miss)}" if miss else ""))

    L += ["", "## Rules", "",
          "- **Matching**: each gold block is matched to parser blocks of the same page by the share of the GOLD block area covered by the parser block (threshold 0.5); the block with the largest share wins (ties: larger IoU). No pair = `not found`: counts as an error for region and title, and is reported separately (`not found` = unmatched share of non-ambiguous gold blocks).",
          "- **Headings** are scored at heading-line level. Gold headings = gold `title` blocks plus every `heading_text` line of fused blocks (also trailing headings in text blocks). Pure title: found if the best-matching parser block has region=title (same for strict and lenient). Fused heading, strict: a parser `title` block with >= 80% of the heading words AND >= 50% of its own words belonging to the heading (the parser separated the heading line). Lenient: any parser `title` block with >= 80% of the heading words. The glyph after a hair space (U+200A) in `heading_text` is dropped. Precision = used parser title blocks / all parser title blocks on gold pages.",
          "- **Levels**: for strictly found headings with a gold level (for a fused block only its first heading line has one), all pairs with different gold levels: the parser must give the same sign of the difference (equal parser levels = disagreement). n/a if the parser gives no levels (textlayer).",
          "- **Region**: accuracy per class (recall), macro-average over the 7 classes. Fused/trailing-heading blocks are left out of the confusion matrix. Parsers that do not emit picture text get picture = 0% by this rule.",
          "- **Order**: only blocks with score_order=true that have a pair; Kendall tau-b between gold `order` and the parser `order` of the paired block; mean over pages with >= 2 such blocks.",
          "- **Ambiguous** gold blocks are excluded from the main table (and parser titles lying on them are not counted as false positives); the second table includes them.",
          "- Gold is a draft by one annotator plus one reviewer (14 pages); small differences between parsers are not significant."]
    (out / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:20]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
