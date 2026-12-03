"""P9: graph vs no graph at an EQUAL token budget (retrieval only, no LLM) + context export for P10.

python scripts/run_p9.py --out runs/2026-10-09_p9 --device cuda
P9 repeat (pool mode, fixed config): --config experiments/p9_repeat.yaml; control questions come from its
questions_control (or --questions-extra) and are reported as dataset "control".
Small test: --limit-questions 10 --device cpu (tables then go to the run directory, not to reports/tables).

All arms start from ONE seed list: hybrid(30+30) -> bge-reranker top-30 (experiments/p8_selected.yaml, the P8 stand and
its reranker score cache). Whole chunks only, budget in est. tokens.
  A0 = rerank top by budget (select_by_tokens, as strategy=rerank); A1 = expand_with_graph, all edge types, same budget
  (preserve_top_n=3, constants of graph_expand; nothing tuned); abl_* = one edge group; A0skip = control without edges
  but with the same seed packing as the graph arms (a seed that does not fit is skipped, not a stop); A0 k=8 (reference).
Budgets: main = context_budget_tokens (2500), secondary 1500. Scope A main, B extra. Questions without evidence
(unanswerable) get no metrics but get contexts. Outputs: config.yaml, results.jsonl (no rule text), summary.md,
contexts_A0.jsonl / contexts_A1.jsonl (FULL RULE TEXT, kept out of git: .gitignore has runs/*/*), reports/tables/p9_*.csv.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import importlib.util
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from ragrules.chunking.structural import est_tokens  # noqa: E402
from ragrules.eval.evidence_check import chunk_hits  # noqa: E402
from ragrules.eval.p8_stats import COMPLEX_QTYPES, SIMPLE_QTYPES, p95  # noqa: E402
from ragrules.eval.p9 import ARM_EDGES, Sel, contexts_line, p9_verdict, select_arm, win_loss  # noqa: E402
from ragrules.eval.retrieval import (all_recall_at_k, bootstrap_ci, evidence_ranks, ndcg_at_k,  # noqa: E402
                                     paired_diff_ci, recall_at_k, reciprocal_rank)
from ragrules.generate import load_contexts, validate_contexts  # noqa: E402
from ragrules.retrieve.graph_expand import RankedChunk, expand_reserved, load_edges  # noqa: E402
from ragrules.retrieve.stand import Spec, Stand, load_questions, load_selected  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

ARMS = list(ARM_EDGES)    # A0, A0skip, A1, abl_*
PAIRS = [("A1", "A0"), ("A1", "A0skip"), ("abl_parent", "A0skip"), ("abl_ref_exp", "A0skip"),
         ("abl_exception", "A0skip"), ("abl_termdef", "A0skip")]
CX = "complex (rule_exception+cross_ref+expansion)"
SH = "simple (fact)"
SHOWN = ("all", CX, SH)
METRICS = (("rec", "recall"), ("allrec", "allevid"), ("mrr", "mrr"), ("ndcg", "ndcg"))


def metrics(sel: list[Sel], tokens: int, q) -> dict:
    ch = [s.chunk for s in sel]
    ranks = evidence_ranks(ch, q.evidence)
    n = len(ch)
    return {"ids": [c.id for c in ch], "ranks": ranks, "origins": [s.origin for s in sel],
            "via": [s.via_edge_type for s in sel], "rec": recall_at_k(ranks, n), "allrec": all_recall_at_k(ranks, n),
            "mrr": reciprocal_rank(ranks), "ndcg": ndcg_at_k(ranks, max(n, 1)), "tok": float(tokens), "n": float(n)}


def make_groups(qs, noedge: set[str]) -> dict[str, list[str]]:
    g = {"all": [q.id for q in qs]}
    for l in ("en", "uk"):
        g[l] = [q.id for q in qs if q.language == l]
    for t in ("fact", "rule_exception", "cross_ref", "expansion", "ukrainian"):
        g[f"qtype={t}"] = [q.id for q in qs if q.qtype == t]
    g[CX] = [q.id for q in qs if q.qtype in COMPLEX_QTYPES]
    g[SH] = [q.id for q in qs if q.qtype in SIMPLE_QTYPES]
    g["all, without pandemic-on-the-brink scope"] = [q.id for q in qs if q.id not in noedge]
    g["complex, without pandemic-on-the-brink scope"] = [q.id for q in qs if q.qtype in COMPLEX_QTYPES and q.id not in noedge]
    g["only pandemic-on-the-brink scope (no edges)"] = [q.id for q in qs if q.id in noedge]
    return {k: v for k, v in g.items() if v}


def load_oracle():
    spec = importlib.util.spec_from_file_location("p9_oracle_stats", ROOT / "scripts" / "p9_oracle_stats.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def esc(s):
    return str(s).replace("|", "\\|")


EXPLORE_QTYPES = ("fact", "rule_exception", "cross_ref", "expansion", "unanswerable", "ukrainian")
EXPLORE_FILES = {"control": "annotations/questions/control.jsonl", "control2": "annotations/questions/control2.jsonl"}


def explore_select(arm, types, ret, sc, qedges, cbi, b, reserve, score_fn):
    """Arm A0skip (types == []) -> greedy skip packing (reserved algorithm with no edges = exactly the old control);
    other arms -> expand_reserved. Returns (list[Sel], tokens)."""
    seeds = [RankedChunk(c.id, float(s)) for c, s in zip(ret, sc)]
    r = expand_reserved(seeds, qedges if types else [], cbi, b, edge_types=set(types), reserve=reserve,
                        cand_score_fn=score_fn)
    return [Sel(cbi[x.chunk_id], x.origin, x.via_edge_type) for x in r.selected], r.tokens


def main_explore(a, rcfg, sel, seed, t0):
    """EXPLORATORY / POST-HOC reserved-slots run (experiments/p9_explore.yaml). Arms E2 vs A0skip, scope A, dev + control + control2."""
    n_boot = 2000
    seed = 0
    budgets = [int(b) for b in rcfg["budgets"]]
    reserve = int(rcfg["reserve_slots"])
    arm_edges = {k: frozenset(v) for k, v in rcfg["arms"].items()}
    px, py = tuple(rcfg["primary"])
    found = {k: p for k, p in EXPLORE_FILES.items() if (ROOT / p).exists()}
    for k, p in EXPLORE_FILES.items():
        if k not in found:
            print(f"WARNING: {p} not found: running without dataset {k}", flush=True)
    ds_of: dict[str, str] = {}
    for k, p in found.items():
        for q in load_questions([ROOT / p]):
            ds_of[q.id] = k
    sel = dict(sel, questions=list(sel["questions"]) + list(found.values()))
    limited = a.limit_questions is not None
    out = ROOT / a.out
    edges_run = ROOT / (a.edges_run or sel["ctx_run"])
    stand = Stand(sel, a.device, a.batch_size, None, a.limit_questions, ROOT)
    all_q = load_questions([ROOT / p for p in sel["questions"]])
    ev_qs = list(stand.questions)
    ev_ids = {q.id for q in ev_qs}
    unans = [q for q in all_q if not q.evidence and q.id not in ev_ids]
    if limited:
        unans = [q for q in unans if set(q.scope or []) <= set(stand.docs)][:3]
    unans_ok = [q for q in unans if stand.scope(q, "A")]
    stand.questions = ev_qs + unans_ok
    stand.qmap = {q.id: q for q in stand.questions}
    spec = Spec(chunking=sel["chunking"], embedding=sel["embedding"], indexing=sel["indexing"],
                ctx=sel["contextualization"] if sel["contextualization"] != "llm" else "none", reranker=sel["reranker"])
    cor = stand.corpus(spec.chunking, spec.ctx, spec.docs_key)
    edge_docs = sorted(d for d in stand.docs if (edges_run / "edges" / f"{d}.jsonl").exists())
    noedge_docs = sorted(d for d in stand.docs if d not in set(edge_docs))
    edges = load_edges(edges_run, edge_docs)
    edge_counts = {t: sum(1 for e in edges if e.type == t)
                   for t in ("parent", "explicit_ref", "term_def", "exception_of", "expansion_modifies")}
    write_config(out, {"stage": "P9 EXPLORATORY reserved_slots (post-hoc)", "explore_config": rcfg, "question_files": found,
                       "selected": sel, "device": a.device, "budgets": budgets, "limit_questions": a.limit_questions,
                       "n_questions_with_evidence": len(ev_qs), "n_questions_total": len(stand.questions),
                       "edges_run": str(edges_run.relative_to(ROOT)), "edge_files_found": edge_docs,
                       "pandemic_on_the_brink_edges_present": any("pandemic" in d for d in edge_docs),
                       "docs_without_edges": noedge_docs, "edge_counts": edge_counts,
                       "arms": {k: sorted(v) for k, v in arm_edges.items()}, "bootstrap": {"n": n_boot, "seed": seed},
                       "tokens": "est_tokens = words/0.75 of chunk.text",
                       "hit_rule": ">=80% quote words, same document and page (evidence_check.chunk_hits)"},
                 seed=seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy", "bm25s"])
    print(f"P9 explore: {len(ev_qs)} questions with evidence + {len(unans_ok)} without; edge files {len(edge_docs)}, "
          f"edges {len(edges)}; device {a.device}", flush=True)
    stand.prepare(spec)
    stand.release_embedder()

    per: dict[tuple, dict[str, dict]] = defaultdict(dict)      # (arm, budget) -> qid -> metrics
    graph_fill: dict[tuple, dict] = defaultdict(dict)           # (arm, budget) -> qid -> list of (chunk id, edge type)
    rows: list[dict] = []
    date = dt.date.today().isoformat()
    qtype_of = {q.id: q.qtype for q in stand.questions}
    cache = stand.cache(spec.reranker)
    for qi, q in enumerate(stand.questions, 1):
        docs = stand.scope(q, "A", spec.docs_key)
        if not docs:
            continue
        ret, sc = stand.ranked_chunks(spec, q, "A")
        sc = [float(x) for x in sc]
        cbi = {c.id: c for d in docs for c in cor.doc_chunks.get(d, [])}
        qedges = [e for e in edges if e.src_chunk_id in cbi and e.dst_chunk_id in cbi]

        def score_fn(ids, q=q, cbi=cbi):
            texts = [cbi[i].text for i in ids]
            try:
                s = cache.scores(None, q.text, texts)
            except RuntimeError:
                s = cache.scores(stand._get_reranker(spec.reranker), q.text, texts)
            return dict(zip(ids, s))

        for b in budgets:
            for arm, types in arm_edges.items():
                s, t = explore_select(arm, types, ret, sc, qedges, cbi, b, reserve, score_fn)
                assert t <= b and sum(est_tokens(x.chunk.text) for x in s) == t, (q.id, arm, b, t)
                gf = [(x.chunk.id, x.via_edge_type) for x in s if x.origin == "graph"]
                graph_fill[(arm, b)][q.id] = gf
                has_ev = bool(q.evidence)
                rec = {"record": "retrieval", "arm": arm, "scope": "A", "budget": b, "question_id": q.id, "qtype": q.qtype,
                       "language": q.language, "dataset": ds_of.get(q.id, "dev"), "has_evidence": has_ev,
                       "retrieved_chunk_ids": [x.chunk.id for x in s], "origins": [x.origin for x in s],
                       "via_edge_types": [x.via_edge_type for x in s], "context_tokens": t, "n_chunks": len(s),
                       "within_budget": t <= b, "graph_chunks": [c for c, _ in gf],
                       "model": f"{sel['embedding']}+{sel['reranker']}", "provider": "local", "date": date}
                if has_ev:
                    m = metrics(s, t, q)
                    m["rec5"] = recall_at_k(m["ranks"], 5)
                    m["allrec5"] = all_recall_at_k(m["ranks"], 5)
                    per[(arm, b)][q.id] = m
                    rec.update({"evidence_ranks": m["ranks"], "rec": m["rec"], "rec5": m["rec5"], "allrec": m["allrec"],
                                "allrec5": m["allrec5"]})
                rows.append(rec)
        if qi % 10 == 0:
            print(f"  {qi}/{len(stand.questions)} questions, {time.time() - t0:.0f}s", flush=True)
    stand.close()

    # ---------------------------------------------------------------- statistics
    ev_by = {q.id: q for q in ev_qs}
    ds_names = [d for d in ("dev", "control", "control2") if any(ds_of.get(q.id, "dev") == d for q in stand.questions)]
    md = ["# P9 EXPLORATORY: reserved graph places (E2 vs A0skip)", "",
          "**EXPLORATORY / POST-HOC (not a criterion; does not change H5)**", "",
          f"Config fixed before the run: `{a.config}`. Mode reserved_slots: K = chunks packed by A0skip; K-{reserve} seeds "
          f"(greedy skip, reranker order) + {reserve} places reserved for the best-scored (own bge-reranker score) 1-hop graph "
          f"candidates from the active seeds; if fewer fit, the next seeds fill the places. Equal budget. Scope A, retrieval only. "
          f"Edges: `{edges_run.relative_to(ROOT)}` ({len(edges)} edges {edge_counts}); edge files: {len(edge_docs)} documents; "
          f"pandemic-on-the-brink edges present: {any('pandemic' in d for d in edge_docs)}; documents without edge file: "
          f"{', '.join(noedge_docs) or 'none'}. Questions with evidence {len(ev_qs)} "
          f"({', '.join(f'{d} {sum(1 for q in ev_qs if ds_of.get(q.id, 'dev') == d)}' for d in ds_names)}). "
          f"Wins/losses = all-evidence recall (over the whole context) false->true / true->false for {px} vs {py}. "
          f"Recall@5 = any evidence in the first 5 chunks of the context (ordered by reranker score); Recall@k = any evidence in "
          f"the whole context. Differences with a paired bootstrap 95% CI ({n_boot} resamples, seed {seed}); no significance claim.", ""]
    csv_all: dict[int, list[dict]] = {}
    for b in budgets:
        px_d, py_d = per.get((px, b), {}), per.get((py, b), {})
        groups: list[tuple[str, list[str]]] = [("all", [q.id for q in ev_qs if q.id in px_d])]
        groups += [(f"dataset={d}", [q.id for q in ev_qs if q.id in px_d and ds_of.get(q.id, "dev") == d]) for d in ds_names]
        groups += [(f"qtype={t}", [q.id for q in ev_qs if q.id in px_d and q.qtype == t]) for t in EXPLORE_QTYPES]
        crow = []
        md += [f"## Budget {b}" + (" (main)" if b == budgets[0] else ""), "",
               f"| group | n | wins | losses | all-evid {py} | all-evid {px} | Recall@5 diff [CI] | Recall@k diff [CI] | all-evid diff [CI] |",
               "|---|---|---|---|---|---|---|---|---|"]
        for gname, ids_ in groups:
            row = {"budget": b, "group": gname, "n": len(ids_), "arm_x": px, "arm_y": py}
            if ids_:
                w, l = win_loss({i: px_d[i]["allrec"] for i in ids_}, {i: py_d[i]["allrec"] for i in ids_}, ids_)
                row.update({"wins": len(w), "losses": len(l), "allrec_y": statistics.fmean(py_d[i]["allrec"] for i in ids_),
                            "allrec_x": statistics.fmean(px_d[i]["allrec"] for i in ids_)})
                for key, nm in (("rec5", "recall5"), ("rec", "recallk"), ("allrec", "allevid")):
                    m, lo, hi = paired_diff_ci([px_d[i][key] for i in ids_], [py_d[i][key] for i in ids_], n_boot, seed)
                    row.update({f"{nm}_diff": m, f"{nm}_lo": lo, f"{nm}_hi": hi})
                md.append(f"| {esc(gname)} | {len(ids_)} | {len(w)} | {len(l)} | {row['allrec_y']:.3f} | {row['allrec_x']:.3f} | "
                          + " | ".join(f"{row[f'{nm}_diff']:+.3f} [{row[f'{nm}_lo']:+.3f}, {row[f'{nm}_hi']:+.3f}]"
                                       for nm in ("recall5", "recallk", "allevid")) + " |")
            else:
                row.update({"wins": 0, "losses": 0})
                md.append(f"| {esc(gname)} | 0 | - | - | - | - | - | - | - |")
            crow.append(row)
        csv_all[b] = crow
        md += ["", "Questions without evidence (unanswerable) have no recall metric (n=0 above); their contexts are included in the "
               "graph-fill statistics below.", ""]
        # changed questions
        ids_all = [q.id for q in ev_qs if q.id in px_d]
        wl_w, wl_l = win_loss({i: px_d[i]["allrec"] for i in ids_all}, {i: py_d[i]["allrec"] for i in ids_all}, ids_all)
        ids_diff = [i for i in ids_all if px_d[i]["ids"] != py_d[i]["ids"]]
        md += [f"### Changed questions, budget {b}", "",
               f"All-evidence wins ({len(wl_w)}): {', '.join(f'{i} [{ds_of.get(i, 'dev')}, {qtype_of[i]}]' for i in wl_w) or '-'}",
               "", f"All-evidence losses ({len(wl_l)}): {', '.join(f'{i} [{ds_of.get(i, 'dev')}, {qtype_of[i]}]' for i in wl_l) or '-'}", "",
               f"Context differs from {py} on {len(ids_diff)} of {len(ids_all)} questions with evidence. Per-question direction "
               f"(all-evidence {py}->{px}; Recall@5; Recall@k; evidence chunk-set changed):", "",
               "| question | dataset | qtype | all-evid | Recall@5 | Recall@k | direction |", "|---|---|---|---|---|---|---|"]
        for i in ids_diff:
            x, y = px_d[i], py_d[i]
            d = ("WIN" if x["allrec"] > y["allrec"] else "LOSS" if x["allrec"] < y["allrec"] else
                 "recall@k up" if x["rec"] > y["rec"] else "recall@k down" if x["rec"] < y["rec"] else
                 "recall@5 up" if x["rec5"] > y["rec5"] else "recall@5 down" if x["rec5"] < y["rec5"] else "same metrics")
            md.append(f"| {i} | {ds_of.get(i, 'dev')} | {qtype_of[i]} | {y['allrec']:.0f}->{x['allrec']:.0f} | "
                      f"{y['rec5']:.0f}->{x['rec5']:.0f} | {y['rec']:.0f}->{x['rec']:.0f} | {d} |")
        md.append("")
        # graph fill
        gf = graph_fill[(px, b)]
        allq = [q.id for q in stand.questions if q.id in gf]
        filled = [i for i in allq if gf[i]]
        by_t: dict[str, int] = defaultdict(int)
        for i in filled:
            for t in {t for _, t in gf[i]}:
                by_t[t] += 1
        nplaces = sum(len(gf[i]) for i in allq)
        md += [f"### Graph fill, budget {b} ({px})", "",
               f"Questions where at least one reserved place was filled by a graph candidate: {len(filled)} of {len(allq)} "
               f"({100 * len(filled) / max(len(allq), 1):.1f}%); graph chunks placed in total: {nplaces} "
               f"(max {reserve} per question). Questions per edge type (a question counts once per type): "
               f"{', '.join(f'{t}={n}' for t, n in sorted(by_t.items())) or 'none'}.", ""]
        for d in ds_names:
            dq = [i for i in allq if ds_of.get(i, "dev") == d]
            md.append(f"- {d}: {sum(1 for i in dq if gf[i])} of {len(dq)} questions with a graph place")
        md.append("")
        # unanswerable contexts changed
        unans_chg = [i for i in allq if i not in px_d and gf[i]]
        md += [f"Questions without evidence with a graph place: {', '.join(unans_chg) or '-'}", ""]
    md.append(f"Runtime: {time.time() - t0:.0f} s, device={a.device}. Per-question rows: results.jsonl.")

    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for b, crow in csv_all.items():
            for r in crow:
                f.write(json.dumps({"record": "paired", **r}, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    tdir = out if limited else ROOT / "reports" / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    for b, crow in csv_all.items():
        keys = sorted({k for r in crow for k in r}, key=lambda k: (k not in ("budget", "group", "n", "arm_x", "arm_y"), k))
        with (tdir / f"p9_explore_{b}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(crow)
    print(f"explore done {time.time() - t0:.0f}s -> {a.out}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--selected", default="experiments/p8_selected.yaml")
    ap.add_argument("--edges-run", default=None, help="default: ctx_run of p8_selected.yaml (runs/2026-10-08_p6_enrich)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--limit-questions", type=int, default=None)
    ap.add_argument("--scopes", default="A,B")
    ap.add_argument("--n-boot", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--config", default=None, help="P9 repeat: experiments/p9_repeat.yaml (pool mode, own arms/pairs/budgets)")
    ap.add_argument("--questions-extra", nargs="*", default=None,
                    help="control question files (default: questions_control of --config); reported as dataset 'control'")
    a = ap.parse_args(argv)
    t0 = time.time()
    sel = load_selected(ROOT / a.selected)
    n_boot = a.n_boot or sel["bootstrap_n"]
    seed = sel["seed"] if a.seed is None else a.seed
    modes = a.scopes.split(",")
    rcfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8")) if a.config else None
    if rcfg is not None and rcfg.get("mode") == "reserved_slots":
        return main_explore(a, rcfg, sel, seed, t0)
    repeat = rcfg is not None
    main_b = int(sel["context_budget_tokens"])
    budgets = [main_b, 1500]
    arm_edges = ARM_EDGES
    pairs = PAIRS
    primary = ("A1", "A0")
    ctx_arms = ["A0", "A1"]
    if repeat:
        budgets = [int(b) for b in rcfg["budgets"]]
        main_b = budgets[0]
        arm_edges = {k: frozenset(v) for k, v in rcfg["arms"].items()}
        pairs = [tuple(x) for x in rcfg["pairs"]]
        primary = tuple(rcfg["primary"])
        ctx_arms = list(rcfg["context_arms"])
    arms_all = list(arm_edges)
    extra = a.questions_extra if a.questions_extra is not None else (rcfg["questions_control"] if repeat else [])
    extra_found = [p for p in extra if (ROOT / p).exists()]
    for p in extra:
        if p not in extra_found:
            print(f"WARNING: control question file {p} not found: running with the dev set only", flush=True)
    if extra_found:
        sel = dict(sel, questions=list(sel["questions"]) + extra_found)
    control_ids = {q.id for q in load_questions([ROOT / p for p in extra_found])} if extra_found else set()
    limited = a.limit_questions is not None
    out = ROOT / a.out
    edges_run = ROOT / (a.edges_run or sel["ctx_run"])

    stand = Stand(sel, a.device, a.batch_size, None, a.limit_questions, ROOT)
    # unanswerable questions (no evidence): no metrics, but they get contexts. Stand skips them: add them to its list.
    all_q = load_questions([ROOT / p for p in sel["questions"]])
    ev_qs = list(stand.questions)
    ev_ids = {q.id for q in ev_qs}
    unans = [q for q in all_q if not q.evidence and q.id not in ev_ids]
    if limited:
        unans = [q for q in unans if set(q.scope or []) <= set(stand.docs)][:3]
    unans_ok = [q for q in unans if stand.scope(q, "A")]
    stand.questions = ev_qs + unans_ok
    stand.qmap = {q.id: q for q in stand.questions}
    spec = Spec(chunking=sel["chunking"], embedding=sel["embedding"], indexing=sel["indexing"],
                ctx=sel["contextualization"] if sel["contextualization"] != "llm" else "none", reranker=sel["reranker"])
    cor = stand.corpus(spec.chunking, spec.ctx, spec.docs_key)
    edge_docs = sorted(d for d in stand.docs if (edges_run / "edges" / f"{d}.jsonl").exists())
    noedge_docs = {d for d in stand.docs if d not in set(edge_docs)}
    edges = load_edges(edges_run, edge_docs)
    edge_counts = {t: sum(1 for e in edges if e.type == t)
                   for t in ("parent", "explicit_ref", "term_def", "exception_of", "expansion_modifies")}
    write_config(out, {"stage": "P9 repeat (pool mode)" if repeat else "P9 graph vs no graph at equal budget",
                       "repeat_config": rcfg, "control_files": extra_found, "selected": sel, "device": a.device,
                       "scopes": modes, "budgets": budgets, "k_reference": 8, "limit_questions": a.limit_questions,
                       "n_questions_with_evidence": len(ev_qs), "n_questions_total_contexts": len(stand.questions),
                       "n_unanswerable_without_scope_docs": len(unans) - len(unans_ok),
                       "edges_run": str(edges_run.relative_to(ROOT)), "edge_files_found": edge_docs,
                       "docs_without_edges": sorted(noedge_docs), "edge_counts": edge_counts,
                       "graph_params": "graph_expand defaults: max_hops=1, per_seed_limit=3, decay=0.5, preserve_top_n=3, "
                                       "EDGE_WEIGHT as in the module (not tuned)",
                       "arms": {k: (sorted(v) if v is not None else "no graph") for k, v in arm_edges.items()},
                       "bootstrap": {"n": n_boot, "seed": seed}, "tokens": "est_tokens = words/0.75 of chunk.text",
                       "hit_rule": ">=80% quote words, same document and page (evidence_check.chunk_hits)"},
                 seed=seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy", "bm25s"])
    print(f"P9: {len(ev_qs)} questions with evidence + {len(unans_ok)} without; docs {len(stand.docs)}; "
          f"edge files {len(edge_docs)}, edges {len(edges)}; device {a.device}", flush=True)

    stand.prepare(spec)
    stand.release_embedder()

    per: dict[tuple, dict[str, dict]] = defaultdict(dict)     # (arm, mode, budget label) -> qid -> metrics
    rows: list[dict] = []
    ctx_lines: dict[str, list[dict]] = {x: [] for x in ctx_arms}
    noedge_q: dict[str, set[str]] = {m: set() for m in modes}
    date = dt.date.today().isoformat()
    for qi, q in enumerate(stand.questions, 1):
        has_ev = bool(q.evidence)
        for mode in modes:
            if mode == "B" and not has_ev:
                continue
            docs = stand.scope(q, mode, spec.docs_key)
            if not docs:
                continue
            if set(docs) & noedge_docs:
                noedge_q[mode].add(q.id)
            ret, sc = stand.ranked_chunks(spec, q, mode)
            sc = [float(x) for x in sc]
            cbi = {c.id: c for d in docs for c in cor.doc_chunks.get(d, [])}
            qedges = [e for e in edges if e.src_chunk_id in cbi and e.dst_chunk_id in cbi]
            plan = [(arm, b, None) for b in budgets for arm in arms_all] + ([] if repeat else [("A0", None, 8)])
            for arm, b, k in plan:
                s, t = select_arm(arm, ret, sc, qedges, cbi, b, k, arm_edges=arm_edges, pool=repeat)
                if repeat:
                    assert t <= b and sum(est_tokens(x.chunk.text) for x in s) == t, (q.id, arm, b, t)
                if mode == "A" and b == main_b and arm in ctx_lines:
                    ctx_lines[arm].append(contexts_line(q.id, s, t))
                if not has_ev:
                    continue
                m = metrics(s, t, q)
                label = b if b is not None else "k8"
                per[(arm, mode, label)][q.id] = m
                rows.append({"record": "retrieval", "arm": arm, "scope": mode, "budget": label, "question_id": q.id,
                             "qtype": q.qtype, "language": q.language, "retrieved_chunk_ids": m["ids"],
                             "origins": m["origins"], "via_edge_types": m["via"], "evidence_ranks": m["ranks"],
                             "rec": m["rec"], "allrec": m["allrec"], "mrr": round(m["mrr"], 4),
                             "ndcg": round(m["ndcg"], 4), "dataset": "control" if q.id in control_ids else "dev",
                             "context_tokens": int(m["tok"]), "n_chunks": int(m["n"]),
                             "within_budget": b is None or m["tok"] <= b, "scope_has_no_edges": q.id in noedge_q[mode],
                             "model": f"{sel['embedding']}+{sel['reranker']}", "provider": "local", "date": date})
        if qi % 10 == 0:
            print(f"  {qi}/{len(stand.questions)} questions, {time.time() - t0:.0f}s", flush=True)
    stand.close()

    # ---------------------------------------------------------------- statistics
    qs_by = {q.id: q for q in ev_qs}
    csv_rows: list[dict] = []
    md: list[str] = []
    pair_rows: list[dict] = []
    wl_rows: list[dict] = []
    verdicts: dict = {}
    dev_qs = [q for q in ev_qs if q.id not in control_ids]
    ctl_qs = [q for q in ev_qs if q.id in control_ids]
    datasets = [("dev", dev_qs)] + ([("control", ctl_qs)] if ctl_qs else []) if repeat else [("all", ev_qs)]
    px, py = primary

    def group_row(arm, mode, label, gname, ids):
        d = per[(arm, mode, label)]
        row = {"scope": mode, "budget": label, "group": gname, "arm": arm, "n": len(ids)}
        for key, nm in METRICS:
            m, lo, hi = bootstrap_ci([d[i][key] for i in ids], n_boot, seed)
            row.update({f"{nm}_mean": m, f"{nm}_lo": lo, f"{nm}_hi": hi})
        tk = [d[i]["tok"] for i in ids]
        row.update({"tokens_mean": statistics.fmean(tk), "tokens_p95": p95(tk), "tokens_max": max(tk),
                    "over_budget": sum(1 for x in tk if isinstance(label, int) and x > label)})
        return row

    for dsname, dq in datasets:
        tag = f"[{dsname}] " if repeat else ""
        for mode in modes:
            gs = make_groups(dq, noedge_q[mode])
            for label in budgets + ([] if repeat else ["k8"]):
                arms = [x for x in (arms_all if label != "k8" else ["A0"]) if (x, mode, label) in per]
                for gname, ids in gs.items():
                    shown = gname in SHOWN or (mode == "A" and label == main_b)
                    if shown and arms:
                        md += [f"#### {tag}scope {mode}, budget {label}, group `{gname}` (n={len(ids)})", "",
                               "| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |",
                               "|---|---|---|---|---|---|---|---|"]
                    for arm in arms:
                        r = group_row(arm, mode, label, gname, ids)
                        if repeat:
                            r["dataset"] = dsname
                        csv_rows.append(r)
                        if shown:
                            cells = [f"{r[f'{nm}_mean']:.3f} [{r[f'{nm}_lo']:.3f}, {r[f'{nm}_hi']:.3f}]" for _, nm in METRICS]
                            md.append(f"| {arm} | " + " | ".join(cells) +
                                      f" | {r['tokens_mean']:.0f} ({r['tokens_p95']:.0f}) | {r['tokens_max']:.0f} | {r['over_budget']} |")
                    if shown and arms:
                        md.append("")
                    if label == "k8":
                        continue
                    for x, y in pairs:
                        dx, dy = per.get((x, mode, label)), per.get((y, mode, label))
                        if not dx or not dy:
                            continue
                        row = {"scope": mode, "budget": label, "group": gname, "arm": f"{x}-minus-{y}", "n": len(ids)}
                        if repeat:
                            row["dataset"] = dsname
                        for key, nm in (("allrec", "allevid"), ("rec", "recall")):
                            m, lo, hi = paired_diff_ci([dx[i][key] for i in ids], [dy[i][key] for i in ids], n_boot, seed)
                            row.update({f"{nm}_mean": m, f"{nm}_lo": lo, f"{nm}_hi": hi})
                        w, l = win_loss({i: dx[i]["allrec"] for i in ids}, {i: dy[i]["allrec"] for i in ids}, ids)
                        row.update({"wins": len(w), "losses": len(l), "net_questions": len(w) - len(l)})
                        csv_rows.append(row)
                        pair_rows.append(row)
                        wl_rows.append({"record": "paired", "dataset": dsname, "pair": f"{x}-minus-{y}", "scope": mode,
                                        "budget": label, "group": gname, "n": len(ids), "wins": w, "losses": l,
                                        "net": len(w) - len(l)})

    # ---------------------------------------------------------------- verdict (primary pair, all-evidence recall)
    cplx = [q.id for q in ev_qs if q.qtype in COMPLEX_QTYPES]      # all questions (oracle)
    for dsname, dq in datasets:
        cp = [q.id for q in dq if q.qtype in COMPLEX_QTYPES]
        sm = [q.id for q in dq if q.qtype in SIMPLE_QTYPES]
        for mode in modes:
            for label in budgets:
                if (px, mode, label) not in per:
                    continue
                a1, a0 = per[(px, mode, label)], per[(py, mode, label)]
                wc, lc = win_loss({i: a1[i]["allrec"] for i in cp}, {i: a0[i]["allrec"] for i in cp}, cp)
                ws, ls = win_loss({i: a1[i]["allrec"] for i in sm}, {i: a0[i]["allrec"] for i in sm}, sm)
                nc, ns = len(wc) - len(lc), len(ws) - len(ls)
                verdicts[(dsname, mode, label)] = {
                    "verdict": p9_verdict(nc, ns), "complex_n": len(cp), "complex_net": nc, "complex_wins": wc,
                    "complex_losses": lc, "fact_n": len(sm), "fact_net": ns, "fact_wins": ws, "fact_losses": ls}
    mv = verdicts.get((datasets[-1][0] if repeat else "all", "A", main_b))     # repeat: MAIN conclusion = control if present
    no_reserve = None
    if repeat and ctl_qs and ("A0skip", "A", main_b) in per:
        base = per[("A0skip", "A", main_b)]
        cand = [q.id for q in ctl_qs if len(q.evidence) >= 2 and base[q.id]["allrec"] < 1]
        no_reserve = {"n_multi_evidence": sum(1 for q in ctl_qs if len(q.evidence) >= 2), "n_incomplete_in_base": len(cand),
                      "ids": cand}

    # ---------------------------------------------------------------- oracle (upper bound of 1-hop reachability)
    orc = load_oracle()
    adj: dict[str, set] = defaultdict(set)
    for e in edges:
        adj[e.src_chunk_id].add((e.dst_chunk_id, e.type))
        adj[e.dst_chunk_id].add((e.src_chunk_id, e.type))
    orc_md = ["| edge set | complex analysed | need >1 chunk | reachable in 1 hop (upper bound) | "
              "A0 all-evidence (of the needing ones) | A1 all-evidence (of the needing ones) |", "|---|---|---|---|---|---|"]
    orc_rows = []
    ed = set(edge_docs)
    hitsets = {}
    for i in ([] if repeat else cplx):
        q = qs_by[i]
        if not all(e.document_id in ed for e in q.evidence):
            continue
        h = {j: {c.id for c in cor.doc_chunks.get(e.document_id, []) if chunk_hits(c, e)} for j, e in enumerate(q.evidence)}
        if all(h.values()):
            hitsets[i] = h
    for name, types in ({} if repeat else orc.SETS).items():
        need = reach = a0n = a1n = 0
        for qid, h in hitsets.items():
            if set.intersection(*h.values()):
                continue
            need += 1
            reach += orc.analyse(qs_by[qid], h, adj, types)["reach"]
            if ("A0", "A", main_b) in per:
                a0n += per[("A0", "A", main_b)][qid]["allrec"]
                a1n += per[("A1", "A", main_b)][qid]["allrec"]
        orc_md.append(f"| {name} | {len(hitsets)} | {need} | {reach} | {a0n:.0f} | {a1n:.0f} |")
        orc_rows.append({"scope": "A", "budget": main_b, "group": "oracle: complex needing >1 chunk, edge docs only",
                         "arm": f"oracle:{name}", "n": need, "reachable_1hop": reach})

    # ---------------------------------------------------------------- write
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows + wl_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for (dsname, mode, label), v in verdicts.items():
            f.write(json.dumps({"record": "verdict", "dataset": dsname, "scope": mode, "budget": label,
                                "arm": f"{px}-minus-{py}", **v}, ensure_ascii=False) + "\n")
        if no_reserve is not None:
            f.write(json.dumps({"record": "control_reserve", **no_reserve}, ensure_ascii=False) + "\n")
    for arm in ctx_lines:
        with (out / f"contexts_{arm}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for r in ctx_lines[arm]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        c = load_contexts(out / f"contexts_{arm}.jsonl")
        errs = validate_contexts(c, [q.id for q in stand.questions])
        print(f"contexts_{arm}.jsonl: {'OK' if not errs else errs[:5]} ({len(c)} questions)")
    over_all = sum(r["over_budget"] for r in csv_rows if r.get("group") == "all" and "over_budget" in r)
    nq = {d: (len([q for q in dq if q.qtype in COMPLEX_QTYPES]), len([q for q in dq if q.qtype in SIMPLE_QTYPES]))
          for d, dq in datasets}
    title = "P9 REPEAT (pool mode): graph vs no graph at an equal context budget" if repeat else \
        "P9: graph vs no graph at an equal context budget"
    main_ds = datasets[-1][0] if repeat else "all"
    head = [f"# {title}", "",
            f"Retrieval only, no LLM. Seed = hybrid(30+30) -> `{sel['reranker']}` top-{sel['rerank_top']}; chunking `{sel['chunking']}`, "
            f"embedding `{sel['embedding']}`; whole chunks; budgets {budgets} est. tokens (main {main_b}). Edges: "
            f"`{edges_run.relative_to(ROOT)}` ({len(edges)} edges {edge_counts}; documents without an edge file: "
            f"{', '.join(sorted(noedge_docs)) or 'none'}). Graph parameters = constants of `retrieve/graph_expand.py` "
            f"(max_hops 1, per_seed_limit 3, decay 0.5, preserve_top_n 3), not tuned. Questions with evidence {len(ev_qs)} "
            f"({'; '.join(f'{d}: complex {c}, fact {s_}' for d, (c, s_) in nq.items())}); unanswerable questions get contexts only. "
            f"Brackets = bootstrap 95% CI ({n_boot}, seed {seed}). Hit = chunk of the evidence document, page, >=80% quote words. "
            f"MRR/nDCG are over the displayed context order (graph chunks sit by their normalised score). Control `A0skip`: no "
            f"edges, same seed packing as the graph arms (a seed that does not fit is skipped), so `{px} - {py}` isolates the "
            f"graph itself. Over-budget cases (group all, all arms/scopes/budgets; must be 0): {over_all}.", ""]
    if repeat:
        head += ["Arms (edge types): " + "; ".join(f"`{k}` {sorted(v) or 'none'}" for k, v in arm_edges.items()) +
                 f". Config fixed before the run: `{a.config}`. **MAIN conclusion = dataset `control`"
                 f"{'' if ctl_qs else ' (ABSENT in this run: dev only, no conclusion)'}; `dev` is diagnostics only** "
                 f"(the changes were motivated by dev questions).", ""]
    head += ["**Limited test run (not a result).**" if limited else "", ""]
    if repeat and ctl_qs:
        if no_reserve and no_reserve["n_incomplete_in_base"] == 0:
            head += ["**control has no reserve**: no control question with >=2 evidence items that A0skip does not already "
                     f"find in full (multi-evidence questions: {no_reserve['n_multi_evidence']}). A gain is impossible by design.", ""]
        elif no_reserve:
            head += [f"Control reserve: {no_reserve['n_incomplete_in_base']} of {no_reserve['n_multi_evidence']} multi-evidence "
                     f"control questions are incomplete in A0skip: {', '.join(no_reserve['ids'])}.", ""]
    for (dsname, mode, label), v in verdicts.items():
        if (dsname, mode, label) == (main_ds, "A", main_b):
            head += [f"## P9 criterion ({dsname}, scope A, budget {main_b}, {px} vs {py}, all-evidence recall)", "",
                     f"**Verdict: {v['verdict']}.** Complex ({v['complex_n']}): {px} finds all evidence on {len(v['complex_wins'])} "
                     f"more questions and on {len(v['complex_losses'])} fewer (net {v['complex_net']:+d}; criterion: net >= 3). "
                     f"Fact ({v['fact_n']}): +{len(v['fact_wins'])}/-{len(v['fact_losses'])} (net {v['fact_net']:+d}; must be >= 0).", "",
                     f"- complex wins: {', '.join(v['complex_wins']) or '-'}", f"- complex losses: {', '.join(v['complex_losses']) or '-'}",
                     f"- fact wins: {', '.join(v['fact_wins']) or '-'}", f"- fact losses: {', '.join(v['fact_losses']) or '-'}", ""]
    others = [(k, v) for k, v in verdicts.items() if k != (main_ds, "A", main_b)]
    if others:
        head += ["Other datasets / scopes / budgets:", ""]
        for (dsname, mode, label), v in others:
            head.append(f"- {dsname}, scope {mode}, budget {label}: {v['verdict']} (complex net {v['complex_net']:+d} "
                        f"[+{len(v['complex_wins'])}/-{len(v['complex_losses'])}], fact net {v['fact_net']:+d}); "
                        f"complex wins {', '.join(v['complex_wins']) or '-'}; losses {', '.join(v['complex_losses']) or '-'}")
        head.append("")
    pt = ["## Paired differences (all-evidence recall; wins/losses = number of questions)", "",
          "| dataset | scope | budget | group | pair | n | all-evid diff [CI] | Recall diff [CI] | wins | losses |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in pair_rows:
        if r["group"] in (SH, CX, "all", "complex, without pandemic-on-the-brink scope"):
            pt.append(f"| {r.get('dataset', 'all')} | {r['scope']} | {r['budget']} | {esc(r['group'])} | {r['arm']} | {r['n']} | "
                      f"{r['allevid_mean']:+.3f} [{r['allevid_lo']:+.3f}, {r['allevid_hi']:+.3f}] | {r['recall_mean']:+.3f} "
                      f"[{r['recall_lo']:+.3f}, {r['recall_hi']:+.3f}] | {r['wins']} | {r['losses']} |")
    pt.append("")
    tail = ([] if repeat else
            ["## Oracle of reachability (upper bound)", "",
             "Complex questions whose evidence documents have edges. Among those whose evidence is NOT inside one chunk: in how many the "
             "other evidence lies within 1 hop of one evidence chunk (`scripts/p9_oracle_stats.py::analyse`, the same edges). "
             "The last two columns: what retrieval actually achieved on those questions (scope A, main budget).", ""] + orc_md) + [
            "", f"Runtime: {time.time() - t0:.0f} s, device={a.device}. Wins/losses by question id: results.jsonl "
                "(records `paired`, `verdict`)."]
    (out / "summary.md").write_text("\n".join(head + pt + ["## Tables", ""] + md + tail) + "\n", encoding="utf-8")
    tdir = out if limited else ROOT / "reports" / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    allrows = csv_rows + orc_rows
    keys = sorted({k for r in allrows for k in r}, key=lambda k: (k not in ("dataset", "scope", "budget", "group", "arm", "n"), k))
    pre = "p9r" if repeat else "p9"
    for fname, part in ((f"{pre}_graph_vs_nograph.csv", [r for r in allrows if not r["group"].startswith("qtype=")]),
                        (f"{pre}_by_qtype.csv", [r for r in allrows if r["group"].startswith("qtype=")])):
        with (tdir / fname).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(part)
    print(f"verdict: {mv['verdict'] if mv else 'n/a'}; done {time.time() - t0:.0f}s -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
