"""P9 oracle: can the graph POTENTIALLY help? (no retrieval, no LLM)

  python scripts/p9_oracle_stats.py --edges-run 2026-10-08_p6_edges_dry --csv p9_graph_reachability_dry.csv

For every rule_exception / cross_ref / expansion question with evidence (annotations/questions/*.jsonl):
  hits(e)  = chunks of the evidence document that contain the quote (evidence_check.chunk_hits, >= 80% words).
  needs>1  = no single chunk contains all evidence items (otherwise the graph is not needed).
  reach    = 1-hop reachability: there is a chunk A hitting some evidence item such that every other evidence item
             has a hit chunk in {A} + neighbours(A) over the allowed edge types (edges taken in both directions).
             This is the upper bound of what 1-hop expansion from ONE seed can collect.
  any_pair = at least one edge (allowed types) between hit chunks of two different evidence items.
Questions whose evidence documents have no edge file / whose evidence has no hit chunk are counted separately.
Output: reports/tables/<csv>, runs/<edges-run>/p9_reachability.md (summary.md of the edges run is not touched).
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

from ragrules.chunking import chunk_document  # noqa: E402
from ragrules.chunking.structural import sort_blocks  # noqa: E402
from ragrules.eval.evidence_check import chunk_hits  # noqa: E402
from ragrules.retrieve.graph_expand import load_edges  # noqa: E402
from ragrules.schemas import Block, Question  # noqa: E402

QTYPES = ["rule_exception", "cross_ref", "expansion"]
ETYPES = ["parent", "explicit_ref", "term_def", "exception_of", "expansion_modifies"]
SETS = {t: {t} for t in ETYPES} | {"explicit_ref+expansion_modifies": {"explicit_ref", "expansion_modifies"},
                                   "all": set(ETYPES)}


def analyse(q, hits: dict[int, set[str]], adj: dict[str, set[tuple[str, str]]], types: set[str]) -> dict:
    n = len(hits)
    sets = list(hits.values())
    single = bool(set.intersection(*sets)) if sets else False

    def nb(a):
        return {b for b, t in adj.get(a, ()) if t in types}

    reach = single
    pair = False
    for i, si in hits.items():
        for a in si:
            ns = nb(a) | {a}
            if all(hits[j] & ns for j in hits if j != i):
                reach = True
            if any(hits[j] & nb(a) for j in hits if j != i):
                pair = True
    return {"single_chunk": single, "reach": reach, "any_pair": pair, "n_evidence": n}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--edges-run", required=True)
    ap.add_argument("--blocks-dir", default=str(ROOT / "runs" / "2026-10-07_parse_pymupdf_layout" / "blocks"))
    ap.add_argument("--method", default="structural")
    ap.add_argument("--questions", default=str(ROOT / "annotations" / "questions"))
    ap.add_argument("--csv", default="p9_graph_reachability.csv")
    a = ap.parse_args(argv)
    run_dir = ROOT / "runs" / a.edges_run
    have = {p.stem for p in (run_dir / "edges").glob("*.jsonl")}

    qs = []
    for f in sorted(Path(a.questions).glob("*.jsonl")):
        for ln in f.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                q = Question(**json.loads(ln))
                if q.qtype in QTYPES and q.evidence:
                    qs.append(q)
    docs = sorted({e.document_id for q in qs for e in q.evidence})
    chunks, skipped_docs = {}, []
    for d in docs:
        p = Path(a.blocks_dir) / f"{d}.jsonl"
        if d not in have or not p.exists():
            skipped_docs.append(d)
            continue
        blocks = sort_blocks([Block(**json.loads(ln)) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()])
        chunks[d] = chunk_document(blocks, a.method)
    edges = load_edges(run_dir, list(chunks))
    adj: dict[str, set] = defaultdict(set)
    for e in edges:
        adj[e.src_chunk_id].add((e.dst_chunk_id, e.type))
        adj[e.dst_chunk_id].add((e.src_chunk_id, e.type))

    rows = defaultdict(lambda: defaultdict(int))
    counts = defaultdict(lambda: defaultdict(int))
    for q in qs:
        c = counts[q.qtype]
        c["questions"] += 1
        if any(e.document_id not in chunks for e in q.evidence):
            c["no_edges_for_doc"] += 1
            continue
        hits = {i: {ch.id for ch in chunks[e.document_id] if chunk_hits(ch, e)} for i, e in enumerate(q.evidence)}
        if any(not h for h in hits.values()):
            c["evidence_unmapped"] += 1
            continue
        c["analysed"] += 1
        multi = not set.intersection(*hits.values())
        if multi:
            c["needs_multi_chunk"] += 1
        for name, types in SETS.items():
            r = analyse(q, hits, adj, types)
            if multi:
                rows[(q.qtype, name)]["reach"] += r["reach"]
                rows[(q.qtype, name)]["any_pair"] += r["any_pair"]

    out_rows = []
    for qt in QTYPES + ["ALL"]:
        for name in SETS:
            keys = QTYPES if qt == "ALL" else [qt]
            an = sum(counts[k]["analysed"] for k in keys)
            mu = sum(counts[k]["needs_multi_chunk"] for k in keys)
            out_rows.append({"qtype": qt, "edge_set": name, "questions": sum(counts[k]["questions"] for k in keys),
                             "analysed": an, "needs_multi_chunk": mu,
                             "reachable_1hop": sum(rows[(k, name)]["reach"] for k in keys),
                             "edge_between_evidence": sum(rows[(k, name)]["any_pair"] for k in keys)})
    tdir = ROOT / "reports" / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    with (tdir / a.csv).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)

    L = [f"# P9 oracle: graph reachability of evidence ({a.edges_run})", "",
         f"Script: `scripts/p9_oracle_stats.py`, chunking `{a.method}`, edges from `runs/{a.edges_run}/edges`, "
         f"{len(edges)} edges in {len(chunks)} documents. Documents without edges (questions skipped): "
         f"{', '.join(skipped_docs) or 'none'}.", "",
         "Upper bound before retrieval: among questions whose evidence is NOT in one chunk, in how many the other "
         "evidence is within 1 hop of one evidence chunk.", "",
         "| qtype | questions | no edges for doc | evidence unmapped | analysed | needs >1 chunk |", "|---|---|---|---|---|---|"]
    for qt in QTYPES:
        c = counts[qt]
        L.append(f"| {qt} | {c['questions']} | {c['no_edges_for_doc']} | {c['evidence_unmapped']} | {c['analysed']} | {c['needs_multi_chunk']} |")
    L += ["", "| qtype | edge set | needs >1 chunk | reachable in 1 hop | edge between evidence |", "|---|---|---|---|---|"]
    for r in out_rows:
        L.append(f"| {r['qtype']} | {r['edge_set']} | {r['needs_multi_chunk']} | {r['reachable_1hop']} | {r['edge_between_evidence']} |")
    (run_dir / "p9_reachability.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
