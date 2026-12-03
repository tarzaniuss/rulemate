"""P3 / T3.4: 'nearest heading' metric on chunks + rule variants of the structural chunker (attempt 3).

python scripts/run_section_nearest.py
Writes into runs/2026-10-08_chunk_eval/ (attempt 1/2 files are kept: summary_attempt2.md, config_attempt2.yaml; rows of
attempt 3 are appended to results.jsonl with kind "nearest_heading") and reports/tables/p3_section_nearest.csv.
Metric definitions: docstring block in ragrules/eval/chunk_eval.py (T3.4). No GPU, no LLM.
"""
from __future__ import annotations

import csv
import json
import logging
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
logging.disable(logging.WARNING)

from ragrules.chunking.structural import chunk_blocks, est_tokens  # noqa: E402
from ragrules.eval.chunk_eval import chunk_boundary_metrics, nearest_heading_rows, ref_sentences  # noqa: E402
from ragrules.eval.layout_gold import load_gold  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

BLOCKS = "runs/2026-10-08_parse_pymupdf_layout2/blocks"
OUT = ROOT / "runs/2026-10-08_chunk_eval"
TABLE = ROOT / "reports/tables/p3_section_nearest.csv"
BASE, V2 = "structural (base)", "structural_v2 (clean+flush any)"
# variants fixed in advance; "structural_v2" = clean + flush any heading (== ragrules.chunking.STRUCTURAL_V2)
VARIANTS = {
    BASE: {},
    "+clean_headings": dict(clean_headings=True),
    "+flush level<=1": dict(heading_flush_level=1),
    "+flush level<=2": dict(heading_flush_level=2),
    "+flush level<=3": dict(heading_flush_level=3),
    "+flush any heading": dict(heading_flush_level=9),
    "+split_on_path_change": dict(split_on_path_change=True),
    V2: dict(clean_headings=True, heading_flush_level=9),
    "clean+flush any+path_change": dict(clean_headings=True, heading_flush_level=9, split_on_path_change=True),
}
CAUSES = ["ok", "wording", "multi_section", "wrong_path", "ancestor", "heading_not_title", "unmatched"]
LEVELS = ["chunk_start", "chunk_end", "block"]


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def main() -> int:
    gold = load_gold(ROOT / "annotations/parsing")
    docs = sorted({g["document_id"] for g in gold})
    blocks = {d: read_blocks_jsonl(ROOT / BLOCKS / f"{d}.jsonl") for d in docs}
    refs = {d: ref_sentences(blocks[d]) for d in docs}

    for src, dst in ((OUT / "summary.md", OUT / "summary_attempt2.md"), (OUT / "config.yaml", OUT / "config_attempt2.yaml")):
        if src.exists() and not dst.exists():
            dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    rj = OUT / "results.jsonl"
    old = [ln for ln in rj.read_text(encoding="utf-8").splitlines() if '"kind": "nearest_heading"' not in ln]
    write_config(OUT, {"stage": "P3 / T3.4 nearest heading on chunks (attempt 3)", "blocks_dir": BLOCKS, "parser": "pymupdf_layout2",
                       "documents": docs, "variants": VARIANTS,
                       "criterion": "chunk_start nearest heading >= 85% (strict and soft reported)"},
                 seed=0, extra_packages=[])

    res, rows_out, per_variant_rows, tab = {}, [], {}, []
    for name, kw in VARIANTS.items():
        rows, toks, nch, cut, ns = [], [], 0, 0, 0
        for d in docs:
            ch = chunk_blocks(blocks[d], **kw)
            nch += len(ch)
            toks += [est_tokens(c.text) for c in ch]
            m = chunk_boundary_metrics(ch, refs[d], None)
            cut += m["chunk_ends_mid"]
            ns += m["n_sentences"]
            for g in gold:
                if g["document_id"] == d:
                    for r in nearest_heading_rows(g, blocks[d], ch):
                        r.update(document_id=d, page=g["page"])
                        rows.append(r)
        per_variant_rows[name] = rows
        n = len(rows)
        found = [r for r in rows if r["matched"]]
        agg = {"n_gold_blocks": n, "n_found": len(found), "chunks_10docs": nch,
               "tokens_median": statistics.median(toks), "sentence_cut_rate": cut / ns,
               "causes": Counter(r["cause"] for r in rows)}
        for lv in LEVELS:
            for k in ("strict", "soft", "leaf_fuzzy"):
                agg[f"{lv}_{k}"] = sum(r[f"{lv}_{k}"] for r in rows) / n
            for k in ("strict", "soft"):
                agg[f"{lv}_{k}_found"] = sum(r[f"{lv}_{k}"] for r in found) / len(found)
        res[name] = agg
        for r in rows:
            rows_out.append({"kind": "nearest_heading", "attempt": 3, "variant": name, **r})
        for lv in LEVELS:
            tab.append({"variant": name, "pred": lv, "n_gold_blocks": n, "n_found": len(found),
                        "strict_all": agg[f"{lv}_strict"], "soft_all": agg[f"{lv}_soft"],
                        "leaf_fuzzy_all": agg[f"{lv}_leaf_fuzzy"],
                        "strict_found": agg[f"{lv}_strict_found"], "soft_found": agg[f"{lv}_soft_found"],
                        "chunks_10docs": nch, "tokens_median": agg["tokens_median"],
                        "sentence_cut_rate": agg["sentence_cut_rate"],
                        **{f"cause_{c}": agg["causes"].get(c, 0) for c in CAUSES}})
    with open(rj, "w", encoding="utf-8") as f:
        for ln in old:
            f.write(ln + "\n")
        for r in rows_out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    with open(TABLE, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(tab[0]))
        w.writeheader()
        w.writerows(tab)

    corpus = {}
    for nm, kw in (("structural (base)", {}), ("structural_v2", VARIANTS[V2])):
        toks, nch, nd = [], 0, 0
        for fpath in sorted((ROOT / BLOCKS).glob("*.jsonl")):
            ch = chunk_blocks(read_blocks_jsonl(fpath), **kw)
            nd += 1
            nch += len(ch)
            toks += [est_tokens(c.text) for c in ch]
        toks.sort()
        corpus[nm] = (nd, nch, statistics.median(toks), toks[int(0.95 * (len(toks) - 1))],
                      sum(t < 40 for t in toks) / len(toks))

    base, v2 = res[BASE], res[V2]
    L = ["# P3 / T3.4: nearest heading on chunks (attempt 3)", "",
         "Attempt 1 (`summary_attempt1.md`) and attempt 2 (`summary_attempt2.md`; rows with `attempt: 1/2` in results.jsonl) are kept. "
         "This attempt adds the 'nearest heading' metric (definition and normalisation: comment block T3.4 in "
         "`src/ragrules/eval/chunk_eval.py`, fixed before the numbers were seen) and optional chunker rules (flags in "
         "`chunk_blocks`, default = old behaviour; `structural_v2` = clean_headings + heading_flush_level=9).", "",
         f"Population: {base['n_gold_blocks']} gold blocks (14 pages, 10 documents) with a gold section; denominator = all of them "
         f"(parser found {base['n_found']}; the rest count as wrong). Criterion set in advance: nearest heading on CHUNKS "
         "(chunk_start = path of the chunk, what the real system stores) >= 85%. strict = equality after normalisation; "
         "soft = strict or word-subset with <= 2 extra words. Ancestors are never accepted.", "",
         "## Variants (chunk_start; sizes and cut rate over the whole text of the 10 documents)", "",
         "| variant | chunk_start strict | chunk_start soft | old leaf-fuzzy | strict (found only) | soft (found only) | chunks | median tokens | sentences cut |",
         "|---|---|---|---|---|---|---|---|---|"]
    for nm, a in res.items():
        L.append(f"| {nm} | {pct(a['chunk_start_strict'])} | {pct(a['chunk_start_soft'])} | {pct(a['chunk_start_leaf_fuzzy'])} | "
                 f"{pct(a['chunk_start_strict_found'])} | {pct(a['chunk_start_soft_found'])} | {a['chunks_10docs']} | "
                 f"{a['tokens_median']:.0f} | {pct(a['sentence_cut_rate'])} |")
    L += ["", "## Other prediction points (base and structural_v2)", "",
          "chunk_end = path in force at the chunk's last block; block = path at the matched block itself (no chunking effect).", "",
          "| variant | level | strict | soft | old leaf-fuzzy |", "|---|---|---|---|---|"]
    for nm in (BASE, V2):
        for lv in LEVELS:
            a = res[nm]
            L.append(f"| {nm} | {lv} | {pct(a[f'{lv}_strict'])} | {pct(a[f'{lv}_soft'])} | {pct(a[f'{lv}_leaf_fuzzy'])} |")
    L += ["", "## Causes (counts at chunk_start; ok = strict)", "",
          "unmatched = no parser block/chunk; multi_section = the block's own path is right but the chunk starts in an earlier section; "
          "wording = soft only; heading_not_title = parser did not type the gold heading as title; "
          "ancestor / wrong_path = path errors.", "",
          "| variant | " + " | ".join(CAUSES) + " |", "|---|" + "---|" * len(CAUSES)]
    for nm, a in res.items():
        L.append(f"| {nm} | " + " | ".join(str(a["causes"].get(c, 0)) for c in CAUSES) + " |")
    L += ["", "## Per page (chunk_start, counts of gold blocks) base vs structural_v2", "",
          "| page | n | base strict | base soft | v2 strict | v2 soft |", "|---|---|---|---|---|---|"]
    bykey = defaultdict(lambda: defaultdict(list))
    for nm in (BASE, V2):
        for r in per_variant_rows[nm]:
            bykey[(r["document_id"], r["page"])][nm].append(r)
    for key in sorted(bykey):
        b, v = bykey[key][BASE], bykey[key][V2]
        L.append(f"| {key[0]} p{key[1]} | {len(b)} | {sum(r['chunk_start_strict'] for r in b)} | "
                 f"{sum(r['chunk_start_soft'] for r in b)} | {sum(r['chunk_start_strict'] for r in v)} | "
                 f"{sum(r['chunk_start_soft'] for r in v)} |")
    L += ["", "## Remaining path errors in structural_v2 (wrong_path / ancestor / heading_not_title)", ""]
    seen = set()
    for r in per_variant_rows[V2]:
        if r["cause"] in ("wrong_path", "ancestor", "heading_not_title"):
            k = (r["document_id"], r["page"], r["gold"], r["chunk_start_leaf"], r["cause"])
            if k not in seen:
                seen.add(k)
                L.append(f"- {r['document_id']} p{r['page']} [{r['cause']}] gold `{r['gold']}` vs chunk `{r['chunk_start_leaf']}` "
                         f"(block path `{r['block_leaf']}`)")
    L += ["", "## Whole corpus side effects (50 documents, pymupdf_layout2 blocks)", "",
          "| chunker | docs | chunks | median tokens | p95 tokens | chunks < 40 tokens |", "|---|---|---|---|---|---|"]
    for nm, (nd, nch, med, p95, small) in corpus.items():
        L.append(f"| {nm} | {nd} | {nch} | {med:.0f} | {p95} | {pct(small)} |")
    L += ["", "## Criterion", "",
          f"- chunk_start nearest heading >= 85% (strict, normalised): base {pct(base['chunk_start_strict'])} -> v2 "
          f"{pct(v2['chunk_start_strict'])}: {'MET' if v2['chunk_start_strict'] >= 0.85 else 'NOT MET'}",
          f"- soft: base {pct(base['chunk_start_soft'])} -> v2 {pct(v2['chunk_start_soft'])}: "
          f"{'MET' if v2['chunk_start_soft'] >= 0.85 else 'NOT MET'}",
          f"- ceiling at block level (no chunking effect): strict {pct(base['block_strict'])}, soft {pct(base['block_soft'])}; "
          "the 35 'wording' blocks of wingspan-european-expansion p4 (gold 'Bird Powers' vs parser 'Bird Powers: Food Related') "
          "can only ever be soft matches", ""]
    (OUT / "summary_attempt3.md").write_text("\n".join(L), encoding="utf-8")
    (OUT / "summary.md").write_text("\n".join(L) + "\nAttempt 2 summary (boundary metrics, P3 criteria): `summary_attempt2.md`.\n",
                                    encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
