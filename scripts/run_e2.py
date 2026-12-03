"""E2 (S2.2b): retrieval variant dense / hybrid / hybrid_w05 / language switch, rule in experiments/e2.yaml.

Reuses ragrules.retrieve.stand and scripts/run_p8.py helpers (indexes, BM25, reranker scores are cached on disk).
The language switch and weighted RRF live here / in ragrules.eval.e2_rule, not in the system service (that is S2.4a).
Output: runs/<date>_e2/{config.yaml,results.jsonl,summary.md}, reports/tables/e2_*.csv.

  python scripts/run_e2.py --dry-run                                  # no GPU: counts, cache status
  python scripts/run_e2.py --out runs/smoke_e2 --limit-questions 3    # smoke: first N questions of every set
  python scripts/run_e2.py --out runs/<date>_e2                       # full run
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
import run_p8 as p8  # noqa: E402
import yaml  # noqa: E402

from ragrules.eval.e2_rule import decide, switch_indexing, weighted_rrf  # noqa: E402
from ragrules.retrieve.budget import select_by_tokens  # noqa: E402
from ragrules.retrieve.dense import search  # noqa: E402
from ragrules.retrieve.stand import Ranked, Stand, load_questions, load_selected  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

COLS = [("all-evid (in context)", "allrec", "ci"), ("Recall@5", "r5", "ci"), ("MRR", "mrr", "ci"),
        ("context tokens", "tok", "tok")]


def weighted_rank(stand: Stand, spec, q, mode, bm25_w):
    """Weighted-RRF first stage (dense weight 1, BM25 weight bm25_w), then the same rerank as Stand.rank."""
    key = ("w", spec, mode, q.id, bm25_w)
    if key in stand._rank:
        return stand._rank[key]
    n = stand.sel["first_stage_candidates"]
    docs = stand.scope(q, mode, spec.docs_key)
    ids = []
    if docs:
        d = search(stand.dense(spec), stand._qvec[spec.embedding][q.id], docs, k=n)
        b = [i for i, _ in stand.bm25(spec).search(q.text, docs, k=n)]
        ids = weighted_rrf([d, b], [1.0, bm25_w], n=n)
    cor = stand.corpus(spec.chunking, spec.ctx, spec.docs_key)
    if not ids:
        r = Ranked(ids, [], ids)
    else:
        texts = [cor.by_id[i].text for i in ids[:stand.sel["rerank_top"]]]
        cache = stand.cache(spec.reranker)
        try:
            sc = cache.scores(None, q.text, texts)
        except RuntimeError:
            sc = cache.scores(stand._get_reranker(spec.reranker), q.text, texts)
        order = sorted(range(len(texts)), key=lambda i: (-sc[i], i))
        r = Ranked([ids[i] for i in order], [sc[i] for i in order], ids)
    stand._rank[key] = r
    return r


def make_variant(stand, vcfg, specs, B):
    kind = vcfg["first_stage"]

    def fn(q, mode):
        cor = stand.corpus(specs["hybrid"].chunking)
        if kind in ("dense", "hybrid"):
            ret, _ = stand.ranked_chunks(specs[kind], q, mode)
        elif kind == "language_switch":
            langs = [stand.registry[d].language for d in stand.scope(q, mode)]
            ret, _ = stand.ranked_chunks(specs[switch_indexing(q.language, langs)], q, mode)
        else:
            r = weighted_rank(stand, specs["hybrid"], q, mode, vcfg["bm25_weight"])
            ret = [cor.by_id[i] for i in r.ids]
        rm = p8.rank_metrics(ret, q)
        s, t = select_by_tokens(ret, B)
        return {**p8.sel_metrics(s, t, q), "r5": rm["r5"], "mrr": rm["mrr"], "r1": rm["r1"]}
    return fn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_e2")
    ap.add_argument("--config", default="experiments/e2.yaml")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--limit-questions", type=int, default=None, help="smoke: first N questions of every set")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    sel = load_selected(ROOT / cfg["pipeline"]["selected"])
    sets = cfg["question_sets"]
    sel["questions"] = list(dict.fromkeys(p for ps in sets.values() for p in ps))
    B, mode = cfg["pipeline"]["token_budget"], cfg["pipeline"]["scope"]
    sel["context_budget_tokens"] = B
    n_boot, seed = cfg["bootstrap"]["n"], cfg["bootstrap"]["seed"]
    t0 = time.time()
    stand = Stand(sel, a.device, a.batch_size, None, None, ROOT)
    by_id = {q.id: q for q in stand.questions}
    set_ids = {}
    for name, paths in sets.items():
        ids = [q.id for q in load_questions([ROOT / p for p in paths]) if q.language == name and q.id in by_id]
        set_ids[name] = ids[:a.limit_questions] if a.limit_questions else ids
    qs = [by_id[i] for ids in set_ids.values() for i in ids]
    print(f"E2: {len(qs)} questions, {len(stand.docs)} docs; per set: " + str({n: len(v) for n, v in set_ids.items()}),
          flush=True)
    specs = {k: p8.sp(sel, chunking=cfg["pipeline"]["chunking"], ctx="none", reranker=cfg["pipeline"]["reranker"],
                      indexing=k) for k in ("dense", "hybrid")}
    if a.dry_run:
        from ragrules.embed import dense as emb
        s = specs["hybrid"]
        cor = stand.corpus(s.chunking)
        n_new = emb.count_uncached([emb.EMBEDDERS[s.embedding]["doc"] + t for t in cor.texts],
                                   emb.EMBEDDERS[s.embedding]["id"], ROOT / emb.CACHE_ROOT)
        print(f"  {s.chunking}: {len(cor.chunks)} chunks, {n_new} not in embedding cache (0 = no GPU embedding needed)")
        print(f"  variants: {[v['name'] for v in cfg['variants']]}; budget {B}; device would be {a.device}; nothing written.")
        return
    limited = a.limit_questions is not None
    out = ROOT / a.out
    write_config(out, {"stage": "E2 retrieval variants", "e2_config": cfg, "selected": sel, "device": a.device,
                       "limit_questions": a.limit_questions, "n_questions": len(qs), "n_docs_indexed": len(stand.docs),
                       "blocks_dir": sel["blocks_dir"]},
                 seed=seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy", "bm25s"])
    stand.prepare(specs["hybrid"])
    stand.release_embedder()
    variants = {v["name"]: make_variant(stand, v, specs, B) for v in cfg["variants"]}
    order = list(variants)
    rows: list[dict] = []
    per = p8.evaluate("e2", variants, qs, [mode], rows, "none")
    set_of = {i: n for n, ids in set_ids.items() for i in ids}
    md = [f"# E2 retrieval variants (bge-m3 + bge-reranker-v2-m3, structural, budget {B} tok, scope {mode})", "",
          "Limited smoke run (not a result)." if limited else "",
          f"Questions: {', '.join(f'{n}={len(v)}' for n, v in set_ids.items())}; documents indexed: {len(stand.docs)}. "
          f"Metrics: all-evidence recall in the context, Recall@5 and MRR of the reranked list. Brackets = bootstrap 95% CI "
          f"({n_boot}, seed {seed}). Polish is reported only, it is not in the rule.", ""]
    verdict = None
    if set_ids["en"] and set_ids["uk"]:
        def g(n):
            return {v: [per[(v, mode)][i]["allrec"] for i in set_ids[n]] for v in order}
        verdict = decide(g("en"), g("uk"), cfg["rule"]["tie_order"], n_boot, seed)
        md += ["## Decision by the rule fixed in experiments/e2.yaml", "",
               f"**Choice: `{verdict['choice']}`** (best by min(EN, UA) = `{verdict['best']}`; tied with best within the CI: "
               f"{', '.join(verdict['tied'])}; tie -> simplest). The architect records the decision.", "",
               "| variant | min(EN, UA) all-evidence | diff to best [95% CI] |", "|---|---|---|"]
        md += [f"| {v} | {verdict['score'][v]:.3f} | {d[0]:+.3f} [{d[1]:+.3f}, {d[2]:+.3f}] |"
               for v, d in verdict["diff_to_best"].items()] + [""]
    csvs = {}
    pairs = [(v, order[0]) for v in order[1:]]
    for n, ids in set_ids.items():
        sub = [by_id[i] for i in ids]
        if not sub:
            continue
        m1, c1 = p8.render(per, order, sub, [mode], COLS, ("lang",), ("lang",), n_boot, seed)
        m2, c2 = p8.render_pairs(per, pairs, sub, [mode], COLS, ("lang",), n_boot, seed,
                                 f"Paired differences vs {order[0]}, set `{n}`")
        md += [f"## Set `{n}` (n={len(sub)})", ""] + m1 + m2
        csvs[f"e2_{n}"] = [{"set": n, **r} for r in c1 + c2]
    md += p8.stats_lines(stand) + [f"Runtime: {time.time() - t0:.0f} s, device={a.device}."]
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            r["set"] = set_of.get(r["question_id"])
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    if verdict:
        csvs["e2_decision"] = [{"variant": v, "min_en_uk": verdict["score"][v], "diff_mean": d[0], "diff_lo": d[1],
                                "diff_hi": d[2], "chosen": v == verdict["choice"]}
                               for v, d in verdict["diff_to_best"].items()]
    tdir = out if limited else ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    first = ("set", "scope", "group", "variant", "n")
    for name, rr in csvs.items():
        keys = sorted({k for r in rr for k in r}, key=lambda k: (k not in first, k))
        with (tdir / f"{name}.csv").open("w", encoding="utf-8", newline="\n") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rr)
    stand.close()
    print(f"choice: {verdict['choice'] if verdict else None}; done {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
