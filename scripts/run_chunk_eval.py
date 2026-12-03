"""P3 / T3.2: compare the 4 chunking methods on the documents that contain layout-gold pages.

python scripts/run_chunk_eval.py [--device cpu] [--blocks runs/2026-10-08_parse_pymupdf_layout2/blocks]
Output: runs/2026-10-08_chunk_eval/{config.yaml,results.jsonl,summary.md}, reports/tables/p3_chunk_eval.csv
Metrics are defined in ragrules/eval/chunk_eval.py. results.jsonl holds no rule text (ids, numbers, headings).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.chunking import METHODS, chunk_document  # noqa: E402
from ragrules.chunking.semantic import DEFAULT_MODEL, MAX_TOKENS, MIN_TOKENS, PERCENTILE  # noqa: E402
from ragrules.eval.chunk_eval import chunk_boundary_metrics, ref_sentences, section_correctness  # noqa: E402
from ragrules.eval.layout_gold import load_gold  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402


CAUSES = ["ok", "wording", "stray_glyphs", "ancestor", "wrong_path", "unmatched"]


def pct(x, nd=1):
    return "n/a" if x is None else f"{100 * x:.{nd}f}%"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", default="runs/2026-10-08_parse_pymupdf_layout2/blocks")
    ap.add_argument("--gold", default="annotations/parsing")
    ap.add_argument("--out", default="runs/2026-10-08_chunk_eval")
    ap.add_argument("--table", default="reports/tables/p3_chunk_eval.csv")
    ap.add_argument("--device", default="cpu", help="device for the semantic method's embedder")
    ap.add_argument("--semantic-model", default=DEFAULT_MODEL)
    ap.add_argument("--methods", default=",".join(METHODS))
    a = ap.parse_args(argv)
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    methods = a.methods.split(",")

    # keep the previous run as "attempt 1" (tagged rows + copies of summary/config/table); this run is attempt 2
    old_rows: list[dict] = []
    rj = out / "results.jsonl"
    if rj.exists():
        for line in rj.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            r.setdefault("attempt", 1)
            old_rows.append(r)
        for src, dst in ((out / "summary.md", out / "summary_attempt1.md"), (out / "config.yaml", out / "config_attempt1.yaml"),
                         (ROOT / a.table, ROOT / a.table.replace(".csv", "_attempt1.csv"))):
            if src.exists() and not dst.exists():
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        old_rows = [r for r in old_rows if r["attempt"] == 1]

    gold = load_gold(ROOT / a.gold)
    gold_pages: dict[str, set[int]] = defaultdict(set)
    for g in gold:
        gold_pages[g["document_id"]].add(g["page"])
    docs = sorted(gold_pages)
    write_config(out, {"stage": "P3 chunking evaluation", "blocks_dir": a.blocks, "parser": "pymupdf_layout2",
                       "documents": docs, "gold_pages": {d: sorted(p) for d, p in gold_pages.items()},
                       "methods": methods, "device": a.device,
                       "params": {"fixed": {"size": 500, "overlap": 50}, "recursive": {"max_tokens": 400, "min_tokens": 200},
                                  "semantic": {"model": a.semantic_model, "percentile": PERCENTILE,
                                               "min_tokens": MIN_TOKENS, "max_tokens": MAX_TOKENS},
                                  "structural": {"target": 350, "hard_cap": 512, "min_flush": 80}}},
                 seed=0, extra_packages=["sentence-transformers", "torch", "numpy"])

    rows: list[dict] = []
    sec_rows: list[dict] = []
    for d in docs:
        blocks = read_blocks_jsonl(ROOT / a.blocks / f"{d}.jsonl")
        refs = ref_sentences(blocks)
        for m in methods:
            params = {"device": a.device, "model": a.semantic_model} if m == "semantic" else {}
            chunks = chunk_document(blocks, m, **params)
            for scope, pages in (("document", None), ("gold_pages", gold_pages[d])):
                met = chunk_boundary_metrics(chunks, refs, pages)
                rows.append({"document_id": d, "method": m, "scope": scope, **met,
                             "n_chunks_doc": len(chunks)})
            for g in (x for x in gold if x["document_id"] == d):
                for r in section_correctness(g, blocks, chunks):
                    sec_rows.append({"document_id": d, "method": m, "page": g["page"], **r})
        print("done", d, flush=True)

    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in old_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for r in rows:
            f.write(json.dumps({"kind": "boundary", "attempt": 2, **r}, ensure_ascii=False) + "\n")
        for r in sec_rows:
            f.write(json.dumps({"kind": "section_path", "attempt": 2, **r}, ensure_ascii=False) + "\n")

    # ---- aggregates (pooled over documents; medians/p95 of tokens pooled via per-doc values are not exact,
    # so token stats are recomputed from the per-document rows weighted: report doc-level median of medians)
    import statistics
    table = []
    for m in methods:
        for scope in ("document", "gold_pages"):
            rs = [r for r in rows if r["method"] == m and r["scope"] == scope]
            ns = sum(r["n_sentences"] for r in rs)
            nc = sum(r["n_chunks"] for r in rs)
            cut = sum(r["chunk_ends_mid"] for r in rs)
            lost = sum(r["sentences_lost"] for r in rs)
            em = sum((r["end_mid_rate"] or 0) * r["n_chunks"] for r in rs)
            sm = sum((r["start_mid_rate"] or 0) * r["n_chunks"] for r in rs)
            ss = [r for r in sec_rows if r["method"] == m]
            row = {"method": m, "scope": scope, "n_docs": len(rs), "n_chunks": nc, "n_sentences": ns,
                   "sentence_cut_rate": cut / ns if ns else None, "sentence_lost_rate": lost / ns if ns else None, "end_mid_rate": em / nc if nc else None,
                   "start_mid_rate": sm / nc if nc else None,
                   "tokens_median_of_docs": statistics.median([r["tokens_median"] for r in rs if r["tokens_median"] is not None]),
                   "tokens_p95_max_over_docs": max(r["tokens_p95"] for r in rs if r["tokens_p95"] is not None),
                   "tokens_max": max(r["tokens_max"] for r in rs if r["tokens_max"] is not None),
                   "chunks_per_doc_median": statistics.median([r["n_chunks_doc"] for r in rs]),
                   "section_n": len(ss) if scope == "gold_pages" else None,
                   **{f"section_{t}_{k}": ((sum(r[f"{t}_{k}"] for r in ss) / len(ss)) if ss and scope == "gold_pages" else None)
                      for t in ("block", "chunk") for k in ("strict", "fuzzy")},
                   "section_unmatched": (sum(not r["matched"] for r in ss) / len(ss)) if ss and scope == "gold_pages" else None}
            if ss and scope == "gold_pages":
                for t in ("block", "chunk"):
                    mt = [r for r in ss if r[f"{t}_cause"] != "unmatched"]
                    row[f"section_{t}_found_n"] = len(mt)
                    for k in ("strict", "fuzzy"):
                        row[f"section_{t}_{k}_found_only"] = sum(r[f"{t}_{k}"] for r in mt) / len(mt) if mt else None
                    row[f"section_{t}_leaf_fuzzy"] = sum(r[f"{t}_leaf_fuzzy"] for r in ss) / len(ss)
                    for c in CAUSES:
                        row[f"section_{t}_cause_{c}"] = sum(r[f"{t}_cause"] == c for r in ss)
            table.append(row)
    tp = ROOT / a.table
    tp.parent.mkdir(parents=True, exist_ok=True)
    with open(tp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in table for k in r)))
        w.writeheader()
        w.writerows(table)

    L = ["# P3 / T3.2: chunking methods on the layout-gold documents (attempt 2: geometric section_path)", "",
         f"Blocks: `{a.blocks}` (pymupdf_layout2). Documents ({len(docs)}): {', '.join(docs)}. Gold pages: 14.",
         "Attempt 1 (sequential heading stack) is kept in `summary_attempt1.md` and as rows with `attempt: 1` in results.jsonl.",
         "Semantic embedder: " + f"{a.semantic_model} on {a.device}; params fixed in advance "
         f"(percentile {PERCENTILE}, min {MIN_TOKENS}, max {MAX_TOKENS} tokens).",
         "Metrics: `ragrules/eval/chunk_eval.py` (definitions in its docstring). Tokens = est. (0.75 words/token).", "",
         "Caveats (read before the numbers):",
         "- `fixed` is implemented as 500 TOKENS (= 375 words by the 0.75 words/token estimate) with overlap 50 tokens, "
         "NOT 500 characters as written in the pilot plan. This is a deviation from the plan.",
         "- `semantic` and `recursive` use the same sentence segmentation (`chunking.sentences`) as the reference of the "
         "sentence metric, so for them the metric is almost tautological (their near-zero cut rate says little). "
         "The informative comparison is structural vs fixed.",
         "- The 'whole documents' rows cover the 10 documents that contain gold pages (not the whole corpus).", ""]
    for scope, title in (("document", "Whole documents (PRIMARY for cut sentences)"),
                         ("gold_pages", "Chunks/sentences touching the 14 gold pages (supplementary)")):
        L += [f"## {title}", "",
              "| method | chunks | sentences | sentences cut (chunk ends mid-sentence / sentences) | sentences lost (intact in no chunk) | chunks ending mid-sentence | chunks starting mid-sentence | tokens median (of docs) | max p95 over docs | chunks/doc median |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for r in (t for t in table if t["scope"] == scope):
            L.append(f"| {r['method']} | {r['n_chunks']} | {r['n_sentences']} | {pct(r['sentence_cut_rate'])} | "
                     f"{pct(r['sentence_lost_rate'], 2)} | {pct(r['end_mid_rate'])} | {pct(r['start_mid_rate'])} | {r['tokens_median_of_docs']:.0f} | "
                     f"{r['tokens_p95_max_over_docs']:.0f} | {r['chunks_per_doc_median']:.0f} |")
        L.append("")
    gp = [t for t in table if t["scope"] == "gold_pages"]
    st = [t for t in gp if t["method"] == "structural"]
    L += ["## section_path correctness (gold blocks on the 14 gold pages)", "",
          "Denominator 'all' = every scored gold block (unmatched ones count as wrong); 'found' = only blocks the parser "
          "found (block level: a parser block matches; chunk level: and it is in a chunk). strict = the leaf (nearest "
          "heading, no ancestors) equals the gold section; leaf-fuzzy = only the leaf is compared fuzzily; fuzzy = ANY "
          "path element matches (all words of one inside the other, <= 3 extra words).", "",
          "| method | level | n all | n found | strict (all) | strict (found) | leaf-fuzzy (all) | fuzzy any-element (all) | fuzzy any-element (found) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in gp:
        for t in ("block", "chunk"):
            if r["method"] != "structural" and t == "chunk":
                continue
            L.append(f"| {r['method']} | {t} | {r['section_n']} | {r[f'section_{t}_found_n']} | {pct(r[f'section_{t}_strict'])} | "
                     f"{pct(r[f'section_{t}_strict_found_only'])} | {pct(r[f'section_{t}_leaf_fuzzy'])} | "
                     f"{pct(r[f'section_{t}_fuzzy'])} | {pct(r[f'section_{t}_fuzzy_found_only'])} |")
    L += ["", "fixed/recursive/semantic have no section_path by design (empty); their block-level rows come from block "
          "headings and are identical to structural's, so chunk rows are listed for structural only.", ""]
    if st:
        t = st[0]
        L += ["### Causes of errors (structural; counts of the 243 gold blocks)", "",
              "ok = leaf equals gold. wording = parser leaf is a longer/shorter wording of the gold heading (matching problem, "
              "e.g. 'bird powers' vs 'Bird Powers: Food Related'). stray_glyphs = same, but the difference is single "
              "characters/digits in the parser heading text. ancestor / wrong_path = REAL path errors. unmatched = no parser "
              "block/chunk found for the gold block.", "",
              "| level | " + " | ".join(CAUSES) + " |", "|---|" + "---|" * len(CAUSES)]
        for lv in ("block", "chunk"):
            L.append(f"| {lv} | " + " | ".join(str(t[f"section_{lv}_cause_{c}"]) for c in CAUSES) + " |")
        L += ["", "Per page (counts in the order: " + " / ".join(CAUSES) + "):", "",
              "| page | n | block level | chunk level |", "|---|---|---|---|"]
        sp = [r for r in sec_rows if r["method"] == "structural"]
        for key in sorted({(r["document_id"], r["page"]) for r in sp}):
            pr = [r for r in sp if (r["document_id"], r["page"]) == key]
            cells = ["/".join(str(sum(r[f"{lv}_cause"] == c for r in pr)) for c in CAUSES) for lv in ("block", "chunk")]
            L.append(f"| {key[0]} p{key[1]} | {len(pr)} | {cells[0]} | {cells[1]} |")
        L.append("")
    fx = [t for t in table if t["method"] == "fixed" and t["scope"] == "document"]
    sd = [t for t in table if t["method"] == "structural" and t["scope"] == "document"]
    sg = [t for t in gp if t["method"] == "structural"]
    fg = [t for t in gp if t["method"] == "fixed"]
    if st and fx and sd:
        ok_cut = sd[0]["sentence_cut_rate"] < fx[0]["sentence_cut_rate"]
        ok_sec = (st[0]["section_block_strict"] or 0) >= 0.9
        L += ["## P3 criteria (threshold unchanged)", "",
              f"- sentences cut, structural < fixed, WHOLE documents (primary): {pct(sd[0]['sentence_cut_rate'])} vs {pct(fx[0]['sentence_cut_rate'])} -> {'MET' if ok_cut else 'NOT MET'}"
              f" (gold pages, supplementary: {pct(sg[0]['sentence_cut_rate'])} vs {pct(fg[0]['sentence_cut_rate'])})",
              f"- section_path correct for >= 90% of gold blocks (block level, strict, denominator {st[0]['section_n']}): {pct(st[0]['section_block_strict'])} -> {'MET' if ok_sec else 'NOT MET'}"
              f" (found-only {pct(st[0]['section_block_strict_found_only'])}; leaf-fuzzy {pct(st[0]['section_block_leaf_fuzzy'])}; "
              f"chunk level strict {pct(st[0]['section_chunk_strict'])}, found-only {pct(st[0]['section_chunk_strict_found_only'])}, "
              f"any-element fuzzy {pct(st[0]['section_chunk_fuzzy'])})", ""]
    (out / "summary.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
