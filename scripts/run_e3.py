"""E3 (S2.1): structural vs structural_v2 in the full P8 pipeline at EQUAL token budgets, rule in experiments/e3.yaml.

Reuses scripts/run_p8.py helpers and ragrules.retrieve.stand (indexes/reranker scores are cached on disk; embedding only
happens when an index is missing). Output: runs/<date>_e3/{config.yaml,results.jsonl,summary.md}, reports/tables/e3_*.csv.

  python scripts/run_e3.py --dry-run                                       # no GPU: counts, cache status, chunking cost
  python scripts/run_e3.py --out runs/smoke_e3 --limit-questions 3         # smoke (tables go to the run dir)
  python scripts/run_e3.py --out runs/<date>_e3                            # full run
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_p8 as p8  # noqa: E402  (reuse: evaluate, sel_variant, render, render_pairs, sp)
import yaml  # noqa: E402

from ragrules.chunking import chunk_document  # noqa: E402
from ragrules.chunking.structural import est_tokens  # noqa: E402
from ragrules.eval.e3_rule import chunk_stats, decide, group_ids  # noqa: E402
from ragrules.eval.retrieval import paired_diff_ci  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.retrieve.stand import Stand, load_questions, load_selected  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

BASE, V2 = "structural", "structural_v2"


def chunking_cost(stand):
    out = {}
    for m in (BASE, V2):
        toks, t0 = [], time.perf_counter()
        for d in stand.docs:
            ch = chunk_document(read_blocks_jsonl(stand.blocks_dir / f"{d}.jsonl"), m)
            toks += [est_tokens(c.text) for c in ch]
        out[m] = {**chunk_stats(toks), "chunking_seconds": round(time.perf_counter() - t0, 2)}
    return out


def cost_md(cost):
    md = ["## Cost of structural_v2 (separate report, not part of the rule)", "",
          "| method | chunks | total tokens | mean | median | p95 | share < 40 tok | chunking s (fresh, CPU) |",
          "|---|---|---|---|---|---|---|---|"]
    for m, s in cost.items():
        md.append(f"| {m} | {s['n']} | {s['total_tokens']} | {s['mean']:.0f} | {s['median']:.0f} | {s['p95']:.0f} | "
                  f"{s['share_lt40']:.1%} | {s['chunking_seconds']} |")
    r = cost[V2]["n"] / max(cost[BASE]["n"], 1)
    return md + ["", f"v2 / structural chunks ratio: {r:.2f} (embedding work scales with chunk count).", ""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_e3")
    ap.add_argument("--config", default="experiments/e3.yaml")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--limit-questions", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    sel = load_selected(ROOT / cfg["pipeline"]["selected"])
    sets = cfg["question_sets"]
    sel["questions"] = [p for ps in sets.values() for p in ps]
    sel["context_budget_tokens"] = max(cfg["equal_budget"]["token_budgets"])
    n_boot, seed = cfg["bootstrap"]["n"], cfg["bootstrap"]["seed"]
    budgets, mode, metric = cfg["equal_budget"]["token_budgets"], cfg["pipeline"]["scope"], cfg["metric"]
    t0 = time.time()
    stand = Stand(sel, a.device, a.batch_size, None, a.limit_questions, ROOT)
    qs = stand.questions
    set_of = {}
    for name, paths in sets.items():
        for q in load_questions([ROOT / p for p in paths]):
            set_of.setdefault(q.id, name)
    print(f"E3: {len(qs)} questions, {len(stand.docs)} docs; per set: " +
          str({n: sum(1 for q in qs if set_of.get(q.id) == n) for n in sets}), flush=True)
    cost = chunking_cost(stand)
    print(json.dumps(cost), flush=True)
    specs = {m: p8.sp(sel, chunking=m, ctx="none", reranker=sel["reranker"]) for m in (BASE, V2)}
    if a.dry_run:
        from ragrules.embed import dense as emb
        for m, s in specs.items():
            cor = stand.corpus(m)
            n_new = emb.count_uncached([emb.EMBEDDERS[s.embedding]["doc"] + t for t in cor.texts],
                                       emb.EMBEDDERS[s.embedding]["id"], ROOT / emb.CACHE_ROOT)
            print(f"  {m}: {len(cor.chunks)} chunks, {n_new} not in embedding cache (0 = no GPU embedding needed)")
        print(f"dry-run ok, device would be {a.device}; nothing written.")
        return
    limited = a.limit_questions is not None
    out = ROOT / a.out
    write_config(out, {"stage": "E3 structural vs structural_v2", "e3_config": cfg, "selected": sel, "device": a.device,
                       "limit_questions": a.limit_questions, "n_questions": len(qs),
                       "n_docs_indexed": len(stand.docs), "chunking_cost": cost, "blocks_dir": sel["blocks_dir"]},
                 seed=seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy", "bm25s"])
    for s in specs.values():
        stand.prepare(s)
    stand.release_embedder()
    variants, order = {}, []
    for b in budgets:
        for m, s in specs.items():
            variants[f"{m}|tok{b}"] = p8.sel_variant(stand, s, "tok", B=b)
            order.append(f"{m}|tok{b}")
    rows: list[dict] = []
    per = p8.evaluate("e3", variants, qs, [mode], rows, "multi")
    # rule on the pooled set
    groups = group_ids(qs, cfg["groups"])
    diffs, drows = {}, []
    for b in budgets:
        for g, ids in groups.items():
            x = [per[(f"{V2}|tok{b}", mode)][i][metric] for i in ids]
            y = [per[(f"{BASE}|tok{b}", mode)][i][metric] for i in ids]
            m, lo, hi = paired_diff_ci(x, y, n_boot, seed)
            diffs[(str(b), g)] = m
            drows.append({"budget": b, "group": g, "n": len(ids), "diff_mean": m, "diff_lo": lo, "diff_hi": hi})
    verdict = decide(diffs, V2, BASE)
    md = [f"# E3 structural vs structural_v2 (equal token budgets {budgets}, scope {mode})", "",
          "Limited smoke run (not a result)." if limited else "",
          f"Questions with evidence: {len(qs)}; documents: {len(stand.docs)}; stack: {sel['embedding']} + {sel['indexing']} + "
          f"{sel['reranker']}, context `none`, whole chunks by rank under the budget. Metric: all-evidence recall in the "
          f"context. Brackets = paired bootstrap 95% CI ({n_boot}, seed {seed}).", "",
          "## Decision by the rule fixed in experiments/e3.yaml (pooled dev + control + control2)", "",
          f"**Choice: `{verdict['choice']}`** ({verdict['reason']}). Cells where v2 is worse: {verdict['worse'] or 'none'}. "
          f"Cells where v2 is better: {verdict['better'] or 'none'}. (The architect records the decision.)", "",
          "| budget | group | n | v2 - structural |", "|---|---|---|---|"]
    md += [f"| {r['budget']} | {r['group']} | {r['n']} | {r['diff_mean']:+.3f} [{r['diff_lo']:+.3f}, {r['diff_hi']:+.3f}] |"
           for r in drows] + [""]
    csvs = {"e3_decision": drows}
    pairs = [(f"{V2}|tok{b}", f"{BASE}|tok{b}") for b in budgets]
    for label, sub in [("pooled", qs)] + [(n, [q for q in qs if set_of.get(q.id) == n]) for n in sets]:
        if not sub:
            continue
        m1, c1 = p8.render(per, order, sub, [mode], p8.SEL_COLS, ("lang", "sc"), ("sc",), n_boot, seed)
        m2, c2 = p8.render_pairs(per, pairs, sub, [mode], p8.SEL_COLS, ("lang", "sc"), n_boot, seed,
                                 f"Paired differences v2 - structural, set `{label}`")
        md += [f"## Set `{label}` (n={len(sub)})", ""] + m1 + m2
        csvs[f"e3_{label}"] = [{"set": label, **r} for r in c1 + c2]
    md += cost_md(cost) + p8.stats_lines(stand) + [f"Runtime: {time.time() - t0:.0f} s, device={a.device}."]
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            r["set"] = set_of.get(r["question_id"])
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    csvs["e3_cost"] = [{"method": m, **s} for m, s in cost.items()]
    tdir = out if limited else ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    first = ("set", "scope", "group", "budget", "variant", "method", "n")
    for name, rr in csvs.items():
        keys = sorted({k for r in rr for k in r}, key=lambda k: (k not in first, k))
        with (tdir / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rr)
    stand.close()
    print(f"choice: {verdict['choice']} ({verdict['reason']}); done {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
