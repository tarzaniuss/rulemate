"""P8 stand without LLM, stage by stage (the pilot plan section P8). Each stage reads the CHOSEN configuration of the
previous stages from experiments/p8_selected.yaml (this script never writes that file; it only prints a
'recommendation by the rule': best all-evidence Recall@5 on group `all`, scope A; within the paired-bootstrap CI of the
best -> the simpler/faster variant).

python scripts/run_p8.py --stage chunking --out runs/2026-10-09_p8_chunking --device cuda
stages: chunking embedding indexing contextualization reranker strategy structural_v2_budget context_curve
Small test: add --limit-docs 3 --limit-questions 10 --device cpu (tables then go to the run directory).
Scope A = Question.scope (main), B = all documents of the game (extra). Unanswerable questions (no evidence) are skipped.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")   # HF_TOKEN for the gated embeddinggemma (never printed)

from ragrules.eval.p8_stats import COMPLEX_QTYPES, SIMPLE_QTYPES, no_loss, p95, recommend, stratified_halves  # noqa: E402
from ragrules.eval.retrieval import (all_recall_at_k, bootstrap_ci, evidence_ranks, ndcg_at_k,  # noqa: E402
                                     paired_diff_ci, recall_at_k, reciprocal_rank)
from ragrules.retrieve.budget import select_adaptive, select_by_tokens, select_top_k  # noqa: E402
from ragrules.retrieve.parent import expand_parent  # noqa: E402
from ragrules.retrieve.stand import Spec, Stand, load_selected  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

STAGES = ["chunking", "embedding", "indexing", "contextualization", "reranker", "strategy", "structural_v2_budget",
          "context_curve"]
RANK_COLS = [("Recall@5", "r5", "ci"), ("Recall@10", "r10", "ci"), ("all-evid Recall@5", "all5", "ci"),
             ("MRR@10", "mrr", "ci"), ("nDCG@10", "ndcg10", "ci"), ("ctx tokens top-5", "ctx5", "tok")]
SEL_COLS = [("Recall (in context)", "rec", "ci"), ("all-evid (in context)", "allrec", "ci"),
            ("context tokens", "tok", "tok"), ("chunks", "n", "mean")]
# "simpler/faster first" tie-break order per stage (fixed in advance)
ORDER = {
    "chunking": ["fixed", "recursive", "structural", "structural_v2", "semantic"],
    "embedding": ["bge-m3", "multilingual-e5-large-instruct", "embeddinggemma-300m", "qwen3-embedding-0.6b"],
    "indexing": ["bm25", "dense", "hybrid"],
    "contextualization": ["none", "path", "llm"],
    "reranker": ["none", "bge-reranker-v2-m3", "qwen3-reranker-0.6b"],
    "strategy": ["topk", "rerank", "parent"],
}


# ---------------------------------------------------------------------------------------------- metrics
def rank_metrics(ret, q):
    """ret = ranked chunks (at least top-10 used). Hit = evidence_check.chunk_hits via eval.retrieval."""
    top = ret[:10]
    ranks = evidence_ranks(top, q.evidence)
    return {"ids": [c.id for c in top], "ranks": ranks, "r1": recall_at_k(ranks, 1), "r5": recall_at_k(ranks, 5),
            "r10": recall_at_k(ranks, 10), "all5": all_recall_at_k(ranks, 5), "mrr": reciprocal_rank(ranks),
            "ndcg10": ndcg_at_k(ranks, 10), "ctx5": float(sum(len(c.text.split()) / 0.75 for c in top[:5]))}


def sel_metrics(sel, tokens, q):
    ranks = evidence_ranks(sel, q.evidence)
    n = len(sel)
    return {"ids": [c.id for c in sel], "ranks": ranks, "rec": recall_at_k(ranks, n), "allrec": all_recall_at_k(ranks, n),
            "tok": float(tokens), "n": float(n)}


def fix_ctx5(ret):   # same token estimate as est_tokens (rounded per chunk)
    from ragrules.chunking.structural import est_tokens
    return float(sum(est_tokens(c.text) for c in ret[:5]))


def rank_variant(stand, spec, extra=None):
    def fn(q, mode):
        ret, _ = stand.ranked_chunks(spec, q, mode)
        m = rank_metrics(ret, q)
        m["ctx5"] = fix_ctx5(ret)
        if extra:
            m.update(extra(ret, q, mode))
        return m
    return fn


# ---------------------------------------------------------------------------------------------- evaluation
def evaluate(stage, variants, qs, modes, rows, model_label):
    per = {}
    for name, fn in variants.items():
        t0 = time.time()
        for mode in modes:
            d = per.setdefault((name, mode), {})
            for q in qs:
                m = fn(q, mode)
                d[q.id] = m
                rows.append({"stage": stage, "variant": name, "scope": mode, "question_id": q.id, "qtype": q.qtype,
                             "language": q.language, "retrieved_chunk_ids": m["ids"], "evidence_ranks": m["ranks"],
                             **{k: round(v, 4) for k, v in m.items() if isinstance(v, float)},
                             "model": model_label, "provider": "local", "date": dt.date.today().isoformat()})
        print(f"  [{stage}] {name}: {len(qs)} questions x {len(modes)} scopes, {time.time() - t0:.1f}s", flush=True)
    return per


def make_groups(qs, kinds):
    g = {"all": [q.id for q in qs]}
    if "lang" in kinds:
        for l in ("uk", "en"):
            ids = [q.id for q in qs if q.language == l]
            if ids:
                g[l] = ids
    if "qtype" in kinds:
        for t in sorted({q.qtype for q in qs}):
            g[f"qtype={t}"] = [q.id for q in qs if q.qtype == t]
    if "sc" in kinds:
        s = [q.id for q in qs if q.qtype in SIMPLE_QTYPES]
        c = [q.id for q in qs if q.qtype in COMPLEX_QTYPES]
        if s:
            g["simple (fact)"] = s
        if c:
            g["complex (exception/cross_ref/expansion)"] = c
    return g


def esc(s):
    return str(s).replace("|", "\\|")


def render(per, names, qs, modes, cols, kinds_a, kinds_b, n_boot, seed):
    md, csv_rows = [], []
    for mode in modes:
        for gname, ids in make_groups(qs, kinds_a if mode == "A" else kinds_b).items():
            md += [f"### Scope {mode}, group `{gname}` (n={len(ids)})", "",
                   "| variant | " + " | ".join(c[0] for c in cols) + " |", "|---|" + "---|" * len(cols)]
            for nm in names:
                cells, row = [], {"scope": mode, "group": gname, "variant": nm, "n": len(ids)}
                for label, key, kind in cols:
                    v = [per[(nm, mode)][i][key] for i in ids]
                    if kind == "ci":
                        m, lo, hi = bootstrap_ci(v, n_boot, seed)
                        cells.append(f"{m:.3f} [{lo:.3f}, {hi:.3f}]")
                        row.update({f"{key}_mean": m, f"{key}_lo": lo, f"{key}_hi": hi})
                    elif kind == "tok":
                        m = statistics.fmean(v)
                        cells.append(f"{m:.0f} (p95 {p95(v):.0f})")
                        row.update({f"{key}_mean": m, f"{key}_p95": p95(v)})
                    else:
                        m = statistics.fmean(v)
                        cells.append(f"{m:.2f}")
                        row[f"{key}_mean"] = m
                md.append(f"| {esc(nm)} | " + " | ".join(cells) + " |")
                csv_rows.append(row)
            md.append("")
    return md, csv_rows


def render_pairs(per, pairs, qs, modes, cols, kinds, n_boot, seed, title="Paired differences (first minus second)"):
    md = [f"### {title}", "", "| scope | group | pair | n | " + " | ".join(c[0] for c in cols if c[2] == "ci") + " |",
          "|---|---|---|---|" + "---|" * sum(1 for c in cols if c[2] == "ci")]
    csv_rows = []
    for mode in modes:
        for gname, ids in make_groups(qs, kinds).items():
            for a, b in pairs:
                cells, row = [], {"scope": mode, "group": gname, "variant": f"{a}-minus-{b}", "n": len(ids)}
                for label, key, kind in cols:
                    if kind != "ci":
                        continue
                    m, lo, hi = paired_diff_ci([per[(a, mode)][i][key] for i in ids],
                                               [per[(b, mode)][i][key] for i in ids], n_boot, seed)
                    cells.append(f"{m:+.3f} [{lo:+.3f}, {hi:+.3f}]")
                    row.update({f"{key}_mean": m, f"{key}_lo": lo, f"{key}_hi": hi})
                md.append(f"| {mode} | {esc(gname)} | {esc(a)} - {esc(b)} | {len(ids)} | " + " | ".join(cells) + " |")
                csv_rows.append(row)
    return md + [""], csv_rows


def recommendation(stage, per, names, qs, key, n_boot, seed):
    vals = {n: [per[(n, "A")][q.id][key] for q in qs] for n in names}
    r = recommend(vals, ORDER[stage], n_boot, seed)
    txt = (f"Recommendation by the rule (stage {stage}; best all-evidence Recall@5, group all, scope A; ties within the "
           f"paired CI -> simpler/faster): **{r['choice']}** (best by mean: {r['best']}; tied with best: "
           f"{', '.join(r['tied'])}). Means: " + ", ".join(f"{k}={v:.3f}" for k, v in r["means"].items()) +
           ". The evaluator decides and updates experiments/p8_selected.yaml.")
    return txt, r


def stats_lines(stand):
    out = ["| index (chunking, ctx, docs, embedding) | chunks | newly embedded | reused index | seconds | chunks/s (new) |",
           "|---|---|---|---|---|---|"]
    for k, s in stand.index_stats.items():
        out.append(f"| {esc(k)} | {s['n_chunks']} | {s['n_embedded_new']} | {s['index_reused']} | {s['seconds']} | "
                   f"{s['chunks_per_s']} |")
    return out + [""]


# ---------------------------------------------------------------------------------------------- stages
def sp(sel, **over):
    base = dict(chunking=sel["chunking"], embedding=sel["embedding"], indexing=sel["indexing"],
                ctx=sel["contextualization"], reranker="none")
    base.update(over)
    return Spec(**base)


def stage_chunking(stand, sel, modes, rows, a):
    md, csv_rows = [], []
    methods = ["fixed", "recursive", "semantic", "structural", "structural_v2"]
    specs = {m: Spec(chunking=m, embedding="bge-m3", indexing="dense") for m in methods}
    for s in specs.values():
        stand.prepare(s)
    stand.release_embedder()

    def extra(ret, q, mode):
        s, t = select_by_tokens(ret, 1500)
        m = sel_metrics(s, t, q)
        return {"b_rec": m["rec"], "b_all": m["allrec"], "b_tok": m["tok"]}
    variants = {m: rank_variant(stand, specs[m], extra) for m in methods}
    qs = stand.questions
    per = evaluate("chunking", variants, qs, modes, rows, "bge-m3")
    cols = RANK_COLS + [("Recall (budget 1500 tok)", "b_rec", "ci"), ("all-evid (budget 1500 tok)", "b_all", "ci"),
                        ("tokens (budget 1500)", "b_tok", "tok")]
    md += ["## Chunking (bge-m3 dense; rank metrics on top-10, plus whole-chunk selection by 1500-token budget)", "",
           "| method | chunks | median tokens | p95 tokens |", "|---|---|---|---|"]
    from ragrules.chunking.structural import est_tokens
    for m in methods:
        t = [est_tokens(c.text) for c in stand.corpus(m).chunks]
        md.append(f"| {m} | {len(t)} | {statistics.median(t):.0f} | {p95(t):.0f} |")
    md.append("")
    m1, c1 = render(per, methods, qs, modes, cols, ("lang", "qtype", "sc"), ("sc",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(m, "structural") for m in methods if m != "structural"], qs, modes, cols,
                          ("sc",), a.n_boot, a.seed, "Paired differences vs structural")
    txt, _ = recommendation("chunking", per, methods, qs, "all5", a.n_boot, a.seed)
    return md + m1 + m2 + stats_lines(stand), c1 + c2, txt


def stage_embedding(stand, sel, modes, rows, a):
    models = ["bge-m3", "qwen3-embedding-0.6b", "multilingual-e5-large-instruct", "embeddinggemma-300m"]
    for m in models:
        stand.prepare(sp(sel, embedding=m, indexing="dense"))
        stand.release_embedder()
    variants = {m: rank_variant(stand, sp(sel, embedding=m, indexing="dense")) for m in models}
    qs = stand.questions
    per = evaluate("embedding", variants, qs, modes, rows, "multi")
    md = [f"## Embedding models on chunking `{sel['chunking']}` (dense)", ""]
    m1, c1 = render(per, models, qs, modes, RANK_COLS, ("lang", "qtype"), ("lang",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(m, "bge-m3") for m in models if m != "bge-m3"], qs, modes, RANK_COLS, ("lang",),
                          a.n_boot, a.seed, "Paired differences vs bge-m3")
    txt, _ = recommendation("embedding", per, models, qs, "all5", a.n_boot, a.seed)
    md += m1 + m2 + ["Indexing speed (device " + a.device + "; chunks/s only where texts were embedded in this run, "
                     "empty = embeddings came from the cache):", ""] + stats_lines(stand)
    return md, c1 + c2, txt


def stage_indexing(stand, sel, modes, rows, a):
    names = ["dense", "bm25", "hybrid"]
    for n in names:
        stand.prepare(sp(sel, indexing=n))
    stand.release_embedder()
    per = evaluate("indexing", {n: rank_variant(stand, sp(sel, indexing=n)) for n in names}, stand.questions, modes,
                   rows, sel["embedding"])
    md = [f"## Indexing on chunking `{sel['chunking']}`, embedding `{sel['embedding']}` (hybrid = RRF k=60, 30+30 candidates)", ""]
    m1, c1 = render(per, names, stand.questions, modes, RANK_COLS, ("lang", "qtype"), ("lang",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(n, "dense") for n in names if n != "dense"], stand.questions, modes, RANK_COLS,
                          ("lang",), a.n_boot, a.seed, "Paired differences vs dense")
    txt, _ = recommendation("indexing", per, names, stand.questions, "all5", a.n_boot, a.seed)
    return md + m1 + m2, c1 + c2, txt


def stage_contextualization(stand, sel, modes, rows, a):
    has_llm = bool(stand.ctx_docs())
    dk = "ctx" if has_llm else "all"
    names = ["none", "path"] + (["llm"] if has_llm else [])
    qs = stand.subset_questions(dk)
    specs = {n: sp(sel, ctx=n, docs_key=dk) for n in names}
    for s in specs.values():
        stand.prepare(s)
    stand.release_embedder()
    per = evaluate("contextualization", {n: rank_variant(stand, s) for n, s in specs.items()}, qs, modes, rows,
                   sel["embedding"])
    md = [f"## Contextualization (indexing `{sel['indexing']}`, chunking `{sel['chunking']}`, embedding `{sel['embedding']}`)", ""]
    if has_llm:
        md += [f"Subset: games with a finished llm-context store ({len(stand.ctx_docs())} documents, {len(qs)} questions); "
               "none/path/llm are reported on the SAME questions.", ""]
        for d, i in stand.ctx_info.get((sel["chunking"], "llm", "ctx"), {}).get("llm", {}).items():
            md.append(f"- llm context coverage {d}: {i}")
        md.append("")
    else:
        md += ["No llm-context store found (runs/.../store/<doc>_ctx_llm.json): variant `llm` skipped; none/path on all questions.", ""]
    m1, c1 = render(per, names, qs, modes, RANK_COLS, ("lang", "qtype"), ("lang",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(n, "none") for n in names if n != "none"], qs, modes, RANK_COLS, ("lang",),
                          a.n_boot, a.seed, "Paired differences vs none")
    txt, _ = recommendation("contextualization", per, names, qs, "all5", a.n_boot, a.seed)
    return md + m1 + m2, c1 + c2, txt


def stage_reranker(stand, sel, modes, rows, a):
    names = ["none", "bge-reranker-v2-m3", "qwen3-reranker-0.6b"]
    qs = stand.questions
    stand.prepare(sp(sel))
    stand.release_embedder()

    def extra(spec):
        def f(ret, q, mode):
            cor = stand.corpus(spec.chunking, spec.ctx, spec.docs_key)
            fs = [cor.by_id[i] for i in stand.rank(spec, q, mode).first_stage_ids]
            return {"ceil30": all_recall_at_k(evidence_ranks(fs, q.evidence), len(fs)) if fs else 0.0}
        return f
    variants = {}
    for n in names:
        s = sp(sel, reranker=n)
        variants[n] = rank_variant(stand, s, extra(s))
    per = evaluate("reranker", variants, qs, modes, rows, "multi")
    cols = RANK_COLS + [("all-evid in first-stage top-30 (ceiling)", "ceil30", "ci")]
    md = [f"## Reranker over first-stage top-{sel['rerank_top']} (chunking `{sel['chunking']}`, embedding `{sel['embedding']}`, "
          f"indexing `{sel['indexing']}`); metrics on the reranked list", ""]
    m1, c1 = render(per, names, qs, modes, cols, ("lang", "qtype"), ("lang",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(n, "none") for n in names if n != "none"], qs, modes, cols, ("lang",),
                          a.n_boot, a.seed, "Paired differences vs none")
    md += m1 + m2 + ["### Seconds per query (scoring ~30 candidates; only calls computed, not served from the score cache)", "",
                     "| reranker | device | calls | s/query |", "|---|---|---|---|"]
    for n in names[1:]:
        t = stand.cache(n).timing(a.device)
        md.append(f"| {n} | {a.device} | {t['n_calls']} | {t['s_per_query']:.3f} |")
    md.append("")
    txt, _ = recommendation("reranker", per, names, qs, "all5", a.n_boot, a.seed)
    return md, c1 + c2, txt


def sel_variant(stand, spec, how, B=None, k=None, core_k=2, thr=None, caps=None):
    def fn(q, mode):
        ret, sc = stand.ranked_chunks(spec, q, mode)
        if how == "k":
            s, t = select_top_k(ret, k)
        elif how == "tok":
            s, t = select_by_tokens(ret, B)
        elif how == "parent":
            cor = stand.corpus(spec.chunking, spec.ctx, spec.docs_key)
            s, t = expand_parent(ret, cor.doc_chunks, B, core_k)
        else:
            s, t = select_adaptive(ret, sc, thr, caps[0], caps[1])
        return sel_metrics(s, t, q)
    return fn


def stage_strategy(stand, sel, modes, rows, a):
    B = sel["context_budget_tokens"]
    base = sp(sel)
    rer = sp(sel, reranker=sel["reranker"])
    stand.prepare(base)
    stand.release_embedder()
    variants = {"topk": sel_variant(stand, base, "tok", B=B)}
    note = ""
    if sel["reranker"] != "none":
        variants["rerank"] = sel_variant(stand, rer, "tok", B=B)
    else:
        note = "Selected reranker is `none`: variant `rerank` skipped; `parent` uses the first-stage order. "
    variants["parent"] = sel_variant(stand, rer, "parent", B=B, core_k=sel["parent_core_k"])
    names = list(variants)
    qs = stand.questions
    per = evaluate("strategy", variants, qs, modes, rows, "multi")
    md = [f"## Strategy at equal context budget {B} est. tokens (whole chunks), chunking `{sel['chunking']}`, "
          f"embedding `{sel['embedding']}`, indexing `{sel['indexing']}`, reranker `{sel['reranker']}`", "",
          note + "Graph expansion is not in this stand (P9).", ""]
    m1, c1 = render(per, names, qs, modes, SEL_COLS, ("lang", "sc"), ("sc",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(n, "topk") for n in names if n != "topk"], qs, modes, SEL_COLS, ("sc",),
                          a.n_boot, a.seed, "Paired differences vs topk")
    txt, _ = recommendation("strategy", per, names, qs, "allrec", a.n_boot, a.seed)
    return md + m1 + m2, c1 + c2, txt.replace("best all-evidence Recall@5", "best all-evidence recall in the context")


def stage_v2_budget(stand, sel, modes, rows, a):
    cfg = sel["structural_v2_budget"]
    ctx = sel["contextualization"] if sel["contextualization"] != "llm" else "none"
    specs = {m: sp(sel, chunking=m, ctx=ctx, reranker=sel["reranker"]) for m in ("structural", "structural_v2")}
    for s in specs.values():
        stand.prepare(s)
    stand.release_embedder()
    variants, pairs, order = {}, [], []
    for tag, how, kw in ([(f"k{k}", "k", {"k": k}) for k in cfg["ks"]] +
                         [(f"tok{b}", "tok", {"B": b}) for b in cfg["token_budgets"]]):
        for m, s in specs.items():
            variants[f"{m}|{tag}"] = sel_variant(stand, s, how, **kw)
            order.append(f"{m}|{tag}")
        pairs.append((f"structural_v2|{tag}", f"structural|{tag}"))
    qs = stand.questions
    per = evaluate("structural_v2_budget", variants, qs, modes, rows, "multi")
    md = [f"## structural vs structural_v2 at equal budget (embedding `{sel['embedding']}`, indexing `{sel['indexing']}`, "
          f"reranker `{sel['reranker']}`, context `{ctx}`)", "",
          "Same budget = same k, or same token budget with whole chunks (tokens per query are reported because chunks of "
          "the two methods have different sizes). No automatic conclusion about v2 is drawn here.", ""]
    m1, c1 = render(per, order, qs, modes, SEL_COLS, ("sc",), ("sc",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, pairs, qs, modes, SEL_COLS + [], ("sc",), a.n_boot, a.seed,
                          "Paired differences structural_v2 minus structural")
    return md + m1 + m2, c1 + c2, "No recommendation printed for this stage (conclusion on v2 is the evaluator's)."


def stage_curve(stand, sel, modes, rows, a):
    cfg = sel["context_curve"]
    dk = "ctx" if sel["contextualization"] == "llm" else "all"
    spec = sp(sel, reranker=sel["reranker"], docs_key=dk)
    qs = stand.subset_questions(dk)
    stand.prepare(spec)
    stand.release_embedder()
    caps = (cfg["adaptive_cap_k"], cfg["adaptive_cap_tokens"])
    variants = {}
    for k in cfg["ks"]:
        variants[f"k{k}"] = sel_variant(stand, spec, "k", k=k)
    for b in cfg["token_budgets"]:
        variants[f"tok{b}"] = sel_variant(stand, spec, "tok", B=b)
    fixed = list(variants)
    thr_grid = cfg["thresholds"].get(sel["reranker"], []) if sel["reranker"] != "none" else []
    for t in thr_grid:
        variants[f"adaptive@{t:g}"] = sel_variant(stand, spec, "adaptive", thr=t, caps=caps)
    per = evaluate("context_curve", variants, qs, modes, rows, "multi")
    qt = {q.id: q.qtype for q in qs}
    h1, h2 = stratified_halves(qt, a.seed)
    simple = [q.id for q in qs if q.qtype in SIMPLE_QTYPES]
    cplx = [q.id for q in qs if q.qtype in COMPLEX_QTYPES]

    def tok_mean(n, ids, mode="A"):
        return statistics.fmean(per[(n, mode)][i]["tok"] for i in ids)
    ref = max(fixed, key=lambda n: tok_mean(n, [q.id for q in qs]))
    allv = lambda n, ids: {i: per[(n, "A")][i]["allrec"] for i in ids}   # noqa: E731

    def crit(n, ids):
        s = [i for i in simple if i in set(ids)]
        c = [i for i in cplx if i in set(ids)]
        return no_loss(allv(n, ids), allv(ref, ids), s, c, a.n_boot, a.seed)
    chosen, why = None, ""
    if thr_grid:
        names_t = [f"adaptive@{t:g}" for t in thr_grid]
        ok = [n for n in names_t if crit(n, h1)["no_loss"]]
        if ok:
            chosen = min(ok, key=lambda n: tok_mean(n, h1))
            why = "lowest mean tokens among thresholds meeting the criterion on half 1"
        else:
            chosen = max(names_t, key=lambda n: (statistics.fmean(per[(n, "A")][i]["allrec"] for i in h1),
                                                 -tok_mean(n, h1)))
            why = "NO threshold met the criterion on half 1; chose the best all-evidence recall (ties: fewer tokens)"
    md = [f"## Context size curve (chunking `{sel['chunking']}`, embedding `{sel['embedding']}`, indexing `{sel['indexing']}`, "
          f"reranker `{sel['reranker']}`, context `{sel['contextualization']}`)", "",
          f"Questions: {len(qs)} (simple {len(simple)}, complex {len(cplx)}, other {len(qs) - len(simple) - len(cplx)}). "
          f"Reference = fixed variant with the most tokens: `{ref}`. Halves (stratified by qtype, seed {a.seed}): "
          f"half 1 = {len(h1)} questions (threshold choice), half 2 = {len(h2)} (report).", ""]
    if thr_grid:
        md += [f"Adaptive: thresholds fixed in advance {thr_grid}, caps {caps[0]} chunks / {caps[1]} tokens, min 1 chunk. "
               f"Chosen on half 1: **{chosen}** ({why}).", ""]
    else:
        md += ["Selected reranker is `none`: the adaptive variant needs reranker scores and is skipped.", ""]
    shown = fixed + ([chosen + " *"] if chosen else [])
    if chosen:
        for mode in modes:
            per[(chosen + " *", mode)] = per[(chosen, mode)]

    def table(ids, title, optimistic=False):
        sub = [q for q in qs if q.id in set(ids)]
        out = [f"### {title}", "", "| variant | mean tokens (p95) | all-evid simple | all-evid complex | Recall all | all-evid all | "
               "no-loss vs ref (simple ok / complex ok) | complex net diff, CI |", "|---|---|---|---|---|---|---|---|"]
        for n in shown:
            nn = n[:-2] if n.endswith(" *") else n
            toks = [per[(nn, "A")][i]["tok"] for i in ids]
            f = lambda g, key: (statistics.fmean(per[(nn, "A")][i][key] for i in g) if g else float("nan"))  # noqa: E731
            sg = [i for i in simple if i in set(ids)]
            cg = [i for i in cplx if i in set(ids)]
            c = crit(nn, ids)
            lab = n + (" (optimistic: threshold chosen on half 1)" if optimistic and n.endswith(" *") else "")
            out.append(f"| {esc(lab)} | {statistics.fmean(toks):.0f} ({p95(toks):.0f}) | {f(sg, 'allrec'):.3f} | "
                       f"{f(cg, 'allrec'):.3f} | {f(ids, 'rec'):.3f} | {f(ids, 'allrec'):.3f} | "
                       f"{'yes' if c['no_loss'] else 'no'} ({'y' if c['simple_ok'] else 'n'}/{'y' if c['complex_ok'] else 'n'}) | "
                       f"{c['complex']['net_diff_count']:+.0f} [{c['complex']['ci_lo']:+.3f}, {c['complex']['ci_hi']:+.3f}] |")
        return out + [""], sub
    t_all, _ = table([q.id for q in qs], "All questions (scope A)", optimistic=True)
    t_h2, _ = table(h2, "Half 2 only (held out from threshold choice, scope A)")
    md += t_all + t_h2
    for title, ids in (("all questions", [q.id for q in qs]), ("half 2", h2)):
        okv = [n for n in fixed if n != ref and crit(n, ids)["no_loss"]]
        okv.sort(key=lambda n: tok_mean(n, ids))
        md.append(f"Smallest fixed budget meeting the no-loss criterion on {title}: "
                  f"**{okv[0] if okv else 'none (or sample too small to distinguish)'}** "
                  f"({tok_mean(okv[0], ids):.0f} mean tokens)." if okv else
                  f"Smallest fixed budget meeting the no-loss criterion on {title}: none "
                  f"(or the sample is too small to distinguish).")
        md.append("")
    md += ["Criterion (PILOT, fixed in advance): complex questions lose <= 1 question of all-evidence recall vs the reference "
           "AND the paired 95% CI of the difference contains 0; simple questions are not worse (net count >= reference).", ""]
    names = shown
    m1, c1 = render(per, names, qs, modes, SEL_COLS, ("sc",), ("sc",), a.n_boot, a.seed)
    m2, c2 = render_pairs(per, [(n, ref) for n in fixed + ([chosen + " *"] if chosen else []) if n != ref], qs, modes,
                          SEL_COLS, ("sc",), a.n_boot, a.seed, f"Paired differences vs {ref}")
    if thr_grid:
        import numpy as np
        allsc = [s for q in qs for s in (stand.rank(spec, q, "A").scores[:30])]
        qn = np.quantile(allsc, [0.1, 0.25, 0.5, 0.75, 0.9])
        md += ["Distribution of reranker scores of the top-30 candidates (scope A): quantiles 10/25/50/75/90% = "
               + ", ".join(f"{x:.2f}" for x in qn), ""]
    return md + m1 + m2, c1 + c2, "No recommendation printed (the budget is chosen by the evaluator from this curve)."


STAGE_FN = {"chunking": stage_chunking, "embedding": stage_embedding, "indexing": stage_indexing,
            "contextualization": stage_contextualization, "reranker": stage_reranker, "strategy": stage_strategy,
            "structural_v2_budget": stage_v2_budget, "context_curve": stage_curve}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=STAGES)
    ap.add_argument("--out", required=True)
    ap.add_argument("--selected", default="experiments/p8_selected.yaml")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--limit-docs", type=int, default=None)
    ap.add_argument("--limit-questions", type=int, default=None)
    ap.add_argument("--scopes", default="A,B")
    ap.add_argument("--n-boot", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    sel = load_selected(ROOT / a.selected)
    a.n_boot = a.n_boot or sel["bootstrap_n"]
    a.seed = sel["seed"] if a.seed is None else a.seed
    modes = a.scopes.split(",")
    t0 = time.time()
    out = ROOT / a.out
    limited = a.limit_docs is not None or a.limit_questions is not None
    stand = Stand(sel, a.device, a.batch_size, a.limit_docs, a.limit_questions, ROOT)
    write_config(out, {"stage": f"P8 {a.stage}", "selected": sel, "device": a.device, "scopes": modes,
                       "limit_docs": a.limit_docs, "limit_questions": a.limit_questions,
                       "n_questions_answerable": len(stand.questions), "n_docs_indexed": len(stand.docs),
                       "bootstrap": {"n": a.n_boot, "seed": a.seed}, "blocks_dir": sel["blocks_dir"],
                       "hit_rule": ">=80% quote words, same document and page (evidence_check.chunk_hits)",
                       "tokens": "est_tokens = words/0.75 of chunk.text"},
                 seed=a.seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy", "bm25s"])
    rows: list[dict] = []
    print(f"stage {a.stage}: {len(stand.questions)} questions, {len(stand.docs)} documents, device {a.device}", flush=True)
    md, csv_rows, rec = STAGE_FN[a.stage](stand, sel, modes, rows, a)
    stand.close()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    head = [f"# P8 stage `{a.stage}`", "",
            f"Questions with evidence: {len(stand.questions)} (unanswerable/without evidence skipped; {stand.n_unans_or_missing} "
            f"dropped for missing documents). Documents indexed: {len(stand.docs)}. Parser blocks: `{sel['blocks_dir']}`. "
            "Hit = chunk of ev.document_id, page and >=80% quote words (evidence_check.chunk_hits). Rank metrics use the "
            f"top-10 list (MRR@10). Brackets = bootstrap 95% CI ({a.n_boot} resamples, seed {a.seed}). Scope A = Question.scope "
            "(main), B = all documents of the game. Tokens = est_tokens (words/0.75).",
            "Limited test run (not a result)." if limited else "", "", "## " + "Recommendation", "", rec, ""]
    foot = ["", f"Runtime: {time.time() - t0:.0f} s, device={a.device}."]
    (out / "summary.md").write_text("\n".join(head + md + foot) + "\n", encoding="utf-8")
    tdir = out if limited else ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    keys = sorted({k for r in csv_rows for k in r}, key=lambda k: (k not in ("scope", "group", "variant", "n"), k))
    with (tdir / f"p8_{a.stage}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(csv_rows)
    print(rec)
    print(f"done {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
