"""T9.3: why did the graph give no gain in P9? Causes are computed by code (no LLM, CPU only, no new models).

python scripts/p9_error_analysis.py --out runs/2026-10-09_p9_errors

Reproduces the P9 seed lists (hybrid -> bge-reranker top-30, cached) for scope A, checks that A0/A1 contexts equal
runs/2026-10-09_p9/results.jsonl, and for every question with evidence computes, per missing evidence item:
pool hit (chunk_hits >= 80%), seed rank, edge from a top-30 seed to a hit chunk, fate of that candidate in the graph
selection (trace_expand), a rule-signal heuristic (find_references page/appendix/almanac/name/base cue or a rare shared
term). Output: cases.jsonl (no rule text), config.yaml, reports/tables/p9_error_causes.csv, error_stats.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.chunking import chunk_document  # noqa: E402
from ragrules.chunking.structural import est_tokens  # noqa: E402
from ragrules.enrich.edges import find_references  # noqa: E402
from ragrules.eval.evidence_check import chunk_hits  # noqa: E402
from ragrules.eval.p8_stats import COMPLEX_QTYPES  # noqa: E402
from ragrules.eval.p9 import select_arm  # noqa: E402
from ragrules.eval.p9_errors import CAUSES, classify_item, promote_neighbours, question_cause, trace_expand  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.retrieve.graph_expand import RankedChunk, expand_with_graph, load_edges  # noqa: E402
from ragrules.retrieve.stand import Spec, Stand, load_questions, load_selected  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402
from ragrules.textnorm import words  # noqa: E402

BUDGETS = (2500, 1500)
P9_RUN = "runs/2026-10-09_p9"
# sensitivity variants (fixed here, NOT chosen on questions): they only estimate how many questions a policy change touches
VARIANTS = {"baseline": {}, "preserve_top_n=1": {"preserve_top_n": 1}, "preserve_top_n=0": {"preserve_top_n": 0},
            "decay=0.8": {"score_decay": 0.8}, "decay=1.0": {"score_decay": 1.0},
            "preserve0+decay1.0": {"preserve_top_n": 0, "score_decay": 1.0},
            "limit10+preserve0+decay1.0": {"per_seed_limit": 10, "preserve_top_n": 0, "score_decay": 1.0}}


def rare_terms(chunks) -> dict[str, int]:
    """word -> number of chunks (of the document) containing it; used for the 'shared rare term' signal."""
    df: Counter = Counter()
    for c in chunks:
        df.update({w for w in words(c.text) if len(w) >= 6 and w.isalpha()})
    return df


def rule_signal(src, dst, game: str, df_by_doc: dict[str, Counter]) -> str:
    """Would an explicit RULE have linked src -> dst (or dst -> src)? 'page_ref' | 'ref_cue' | 'shared_term' | 'none'."""
    for a, b in ((src, dst), (dst, src)):
        for kind, key, _ in find_references(a.text, game):
            if kind == "page" and key.isdigit() and int(key) in b.pages:
                return "page_ref"
    for a, b in ((src, dst), (dst, src)):
        for kind, key, _ in find_references(a.text, game):
            if kind in ("appendix", "almanac", "base", "name"):
                return "ref_cue"
    if src.document_id == dst.document_id:
        df = df_by_doc[src.document_id]
        shared = {w for w in set(words(src.text)) & set(words(dst.text)) if len(w) >= 6 and w.isalpha() and df[w] <= 2}
        if shared:
            return "shared_term"
    return "none"


def analyse_question(q, ret, sc, cbi, qedges, budget, df_by_doc, game) -> dict:
    seeds = [RankedChunk(c.id, float(s)) for c, s in zip(ret, sc)]
    a0, _ = select_arm("A0", ret, sc, qedges, cbi, budget)
    a1, _ = select_arm("A1", ret, sc, qedges, cbi, budget)
    a0_ids = [s.chunk.id for s in a0]
    a1_ids = [s.chunk.id for s in a1]
    tr = trace_expand(seeds, qedges, cbi, budget)
    assert tr["selected"] and sorted(tr["selected"]) == sorted(a1_ids), "trace differs from expand_with_graph"
    ctx = set(a0_ids)
    top30 = {c.id: i + 1 for i, c in enumerate(ret)}
    adj: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    for e in qedges:
        adj[e.src_chunk_id][e.dst_chunk_id].add(e.type)
        adj[e.dst_chunk_id][e.src_chunk_id].add(e.type)
    items, causes, hitsets = [], [], []
    pool = list(cbi.values())
    for j, ev in enumerate(q.evidence):
        hits = [c for c in pool if chunk_hits(c, ev)]
        hid = [c.id for c in hits]
        hitsets.append(set(hid))
        found0 = any(h in ctx for h in hid)
        found1 = any(h in set(a1_ids) for h in hid)
        it = {"j": j, "page": ev.page, "document_id": ev.document_id, "n_pool_hits": len(hid), "hit_chunk_ids": hid[:6],
              "found_A0": found0, "found_A1": found1, "seed_ranks": sorted(top30[h] for h in hid if h in top30),
              "hit_tokens": [est_tokens(c.text) for c in hits[:6]]}
        in_top30 = bool(it["seed_ranks"])
        ctx_types, seed_types, fates = set(), set(), []
        for h in hid:
            for u, ts in adj.get(h, {}).items():
                if u in ctx:
                    ctx_types |= ts
                if u in top30:
                    seed_types |= ts
            if h in tr["fate"]:
                fates.append(tr["fate"][h]["outcome"])
            elif h in tr["seed_ids"]:
                fates.append("target_is_seed_never_a_candidate")
        edge_from_seed = bool(seed_types)
        sig = "none"
        if not found0 and hits:
            order = ["page_ref", "ref_cue", "shared_term", "none"]
            sigs = [rule_signal(cbi[u], h, game, df_by_doc) for h in hits[:6] for u in ctx if u in cbi]
            sig = min(sigs or ["none"], key=order.index)
        it.update({"edge_types_from_ctx": sorted(ctx_types), "edge_types_from_seed30": sorted(seed_types),
                   "fate": sorted(set(fates)), "rule_signal": sig})
        it["cause"] = classify_item(n_pool_hits=len(hid), in_ctx=found0, in_top30=in_top30, edge_from_seed=edge_from_seed,
                                    target_nonseed_fate=None, rule_possible=sig in ("page_ref", "ref_cue"))  # shared_term is only informative (spurious in a manual check)
        if it["cause"] == "found" and not found1:
            it["cause"] = "found"
        items.append(it)
        causes.append(it["cause"])
    found_evid = {h for hs, i in zip(hitsets, items) if i["found_A0"] for h in hs if h in ctx}
    for hs, i in zip(hitsets, items):
        if i["found_A0"]:
            continue
        types = sorted({t for h in hs for u in found_evid for t in adj.get(h, {}).get(u, set())})
        i["edge_types_to_found_evidence"] = types          # oracle: the missing item is a neighbour of retrieved evidence
        et = set(i["edge_types_from_seed30"])
        i["edge_kind"] = ("none" if not et else "parent_only" if et <= {"parent"} else "semantic_type_present")
        i["edge_from_ctx"] = bool(i["edge_types_from_ctx"])
    a0_all = float(all(i["found_A0"] for i in items))
    a1_all = float(all(i["found_A1"] for i in items))
    gids = [s.chunk.id for s in a1 if s.origin == "graph"]
    cause = question_cause(causes, a0_all, a1_all, bool(gids))
    gev = [g for g in gids if any(chunk_hits(cbi[g], e) for e in q.evidence)]
    # cheapest cover of all evidence items by hit chunks (does the evidence fit the budget at all?)
    cover = sum(min(i["hit_tokens"]) for i in items if i["hit_tokens"]) if all(i["hit_tokens"] for i in items) else None
    pids = promote_neighbours([c.id for c in ret], a0_ids, qedges, lambda i: est_tokens(cbi[i].text), budget)
    promo_ok = all(any(chunk_hits(cbi[i], e) for i in pids) for e in q.evidence)
    return {"promote_ids_added": [i for i in pids if i not in ctx], "promote_all_found": promo_ok,
            "question_id": q.id, "qtype": q.qtype, "language": q.language, "budget": budget, "n_evidence": len(items),
            "allrec_A0": a0_all, "allrec_A1": a1_all, "cause": cause, "item_causes": causes, "items": items,
            "graph_added": len(gids), "graph_chunk_ids": gids,
            "graph_via": [s.via_edge_type for s in a1 if s.origin == "graph"], "graph_chunks_hit_evidence": len(gev),
            "A0_ids": a0_ids, "A1_ids": a1_ids, "A0_tokens": sum(est_tokens(cbi[i].text) for i in a0_ids),
            "min_cover_tokens": cover, "needs_multi_chunk": not bool(set.intersection(*hitsets)) if hitsets else False}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--selected", default="experiments/p8_selected.yaml")
    a = ap.parse_args(argv)
    sel = load_selected(ROOT / a.selected)
    out = ROOT / a.out
    stand = Stand(sel, "cpu", 16, None, None, ROOT)
    all_q = load_questions([ROOT / p for p in sel["questions"]])
    n_unans = sum(1 for q in all_q if not q.evidence)
    spec = Spec(chunking=sel["chunking"], embedding=sel["embedding"], indexing=sel["indexing"], ctx="none",
                reranker=sel["reranker"])
    cor = stand.corpus(spec.chunking, "none", "all")
    edges_run = ROOT / sel["ctx_run"]
    edge_docs = sorted(d for d in stand.docs if (edges_run / "edges" / f"{d}.jsonl").exists())
    edges = load_edges(edges_run, edge_docs)
    stand.prepare(spec)
    stand.release_embedder()
    df_by_doc = {d: rare_terms(cs) for d, cs in cor.doc_chunks.items()}
    # P9 results for the consistency check
    p9 = {}
    for ln in (ROOT / P9_RUN / "results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(ln)
        if r.get("record") == "retrieval" and r["scope"] == "A":
            p9[(r["arm"], r["budget"], r["question_id"])] = r
    cases, sens, per_q_seed = [], defaultdict(lambda: defaultdict(list)), {}
    for q in stand.questions:
        docs = stand.scope(q, "A", spec.docs_key)
        ret, sc = stand.ranked_chunks(spec, q, "A")
        sc = [float(x) for x in sc]
        cbi = {c.id: c for d in docs for c in cor.doc_chunks.get(d, [])}
        qedges = [e for e in edges if e.src_chunk_id in cbi and e.dst_chunk_id in cbi]
        game = stand.registry[docs[0]].game if docs else ""
        for b in BUDGETS:
            c = analyse_question(q, ret, sc, cbi, qedges, b, df_by_doc, game)
            for arm, key in (("A0", "A0_ids"), ("A1", "A1_ids")):
                assert c[key] == p9[(arm, b, q.id)]["retrieved_chunk_ids"] or sorted(c[key]) == sorted(
                    p9[(arm, b, q.id)]["retrieved_chunk_ids"]), f"mismatch with P9 results: {arm} {b} {q.id}"
            c["no_edge_docs"] = bool(set(docs) - set(edge_docs))
            c["scope_docs"] = docs
            cases.append(c)
            # policy sensitivity: how many questions each variant would change (NOT a selection)
            seeds = [RankedChunk(x.id, s) for x, s in zip(ret, sc)]
            a0_set = set(c["A0_ids"])
            for vn, kw in VARIANTS.items():
                r = expand_with_graph(seeds, qedges, cbi, b, **kw)
                ids = {x.chunk_id for x in r.selected}
                ok = all(any(chunk_hits(cbi[i], e) for i in ids) for e in q.evidence)
                ok0 = c["allrec_A0"] == 1.0
                sens[(b, vn)]["win" if ok and not ok0 else "loss" if ok0 and not ok else "same"].append(q.id)
                sens[(b, vn)]["n_graph_chunks"].append(sum(1 for x in r.selected if x.origin == "graph"))
    stand.close()
    # structural_v2 pool hits (parsing_chunking cases): does v2 give every evidence item a hit chunk?
    v2 = {}
    for q in stand.questions:
        ok_all = True
        for ev in q.evidence:
            f = stand.blocks_dir / f"{ev.document_id}.jsonl"
            ch = stand.doc_chunks_base("structural_v2", ev.document_id)
            ok_all &= any(chunk_hits(c, ev) for c in ch)
        v2[q.id] = ok_all

    out.mkdir(parents=True, exist_ok=True)
    write_config(out, {"stage": "T9.3 P9 error analysis", "selected": a.selected, "p9_run": P9_RUN,
                       "budgets": list(BUDGETS), "n_questions_with_evidence": len(stand.questions),
                       "n_unanswerable_not_analysed": n_unans, "edge_docs": edge_docs, "device": "cpu",
                       "cause_rule": "classify_item/question_cause in ragrules.eval.p9_errors",
                       "sensitivity_variants": VARIANTS, "note": "variants are NOT tuned; counted only"},
                 seed=sel["seed"], extra_packages=["qdrant-client", "torch", "numpy"])
    with (out / "cases.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    # ---- tables
    qt_order = ["fact", "rule_exception", "cross_ref", "expansion", "ukrainian"]
    rows, stats = [], {}

    for b in BUDGETS:
        cb = [c for c in cases if c["budget"] == b]
        stats[f"promote_{b}"] = {"wins": [c["question_id"] for c in cb if c["promote_all_found"] and c["allrec_A0"] < 1],
                                 "losses": [c["question_id"] for c in cb if not c["promote_all_found"] and c["allrec_A0"] == 1],
                                 "questions_changed": sum(1 for c in cb if c["promote_ids_added"])}
    stats.update({"v2_all_items_have_hit": sum(v2.values()), "n": len(v2), "sens": {}})
    for b in BUDGETS:
        cb = [c for c in cases if c["budget"] == b]
        for qt in qt_order + ["ALL"]:
            sub = [c for c in cb if qt == "ALL" or c["qtype"] == qt]
            cnt = Counter(c["cause"] or "complete" for c in sub)
            row = {"budget": b, "qtype": qt, "n": len(sub), "complete_no_graph_needed": cnt.get("complete", 0)}
            for k in CAUSES:
                row[k] = cnt.get(k, 0)
            row["a0_not_complete"] = sum(1 for c in sub if c["allrec_A0"] < 1)
            rows.append(row)
        for vn in VARIANTS:
            s = sens[(b, vn)]
            stats["sens"][f"{b}|{vn}"] = {"wins": len(s["win"]), "losses": len(s["loss"]),
                                          "graph_chunks_total": sum(s["n_graph_chunks"]),
                                          "questions_with_graph_chunks": sum(1 for x in s["n_graph_chunks"] if x),
                                          "win_ids": s["win"], "loss_ids": s["loss"]}
    for b in BUDGETS:
        ee = [c for c in cases if c["budget"] == b and c["cause"] == "edge_exists_not_added"]
        its = [i for c in ee for i in c["items"] if i["cause"] == "edge_exists_not_added"]
        stats[f"edge_exists_{b}"] = {
            "questions": len(ee), "items": len(its),
            "items_target_is_seed": sum(1 for i in its if "target_is_seed_never_a_candidate" in i["fate"]),
            "items_edge_from_ctx": sum(1 for i in its if i["edge_from_ctx"]),
            "items_parent_only": sum(1 for i in its if i["edge_kind"] == "parent_only"),
            "items_semantic_type": sum(1 for i in its if i["edge_kind"] == "semantic_type_present"),
            "items_adjacent_to_found_evidence": sum(1 for i in its if i["edge_types_to_found_evidence"]),
            "questions_all_items_edge_from_ctx": sum(1 for c in ee if all(
                i["edge_from_ctx"] for i in c["items"] if i["cause"] == "edge_exists_not_added")),
            "ids_semantic": [c["question_id"] for c in ee if any(
                i["edge_kind"] == "semantic_type_present" for i in c["items"] if i["cause"] == "edge_exists_not_added")]}
        inc = [c for c in cases if c["budget"] == b and c["allrec_A0"] < 1]
        stats[f"incomplete_{b}"] = {
            "n": len(inc), "multi_chunk_needed": sum(1 for c in inc if c["needs_multi_chunk"]),
            "missing_items": sum(1 for c in inc for i in c["items"] if not i["found_A0"]),
            "missing_items_in_top30": sum(1 for c in inc for i in c["items"] if not i["found_A0"] and i["seed_ranks"]),
            "missing_seed_rank_median": sorted(min(i["seed_ranks"]) for c in inc for i in c["items"]
                                               if not i["found_A0"] and i["seed_ranks"])}
    keys = list(rows[0])
    (ROOT / "reports" / "tables").mkdir(parents=True, exist_ok=True)
    with (ROOT / "reports" / "tables" / "p9_error_causes.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    (out / "error_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    c25 = [c for c in cases if c["budget"] == 2500]
    print("budget 2500 causes:", dict(Counter(c["cause"] or "complete" for c in c25)))
    print("budget 1500 causes:", dict(Counter(c["cause"] or "complete" for c in cases if c["budget"] == 1500)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
