"""P8 step 1: choose the parser. Structural chunking + bge-m3 dense retrieval (Qdrant local) per parser,
retrieval metrics on the question sets for scope A (Question.scope) and B (whole game).

python scripts/run_p8_parser_choice.py --parsers pymupdf_layout,layout_residual,mineru,textlayer \
    --questions annotations/questions/bgg.jsonl,annotations/questions/agent.jsonl --device cpu
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.chunking.fixed import fixed_chunks  # noqa: E402
from ragrules.chunking.structural import chunk_blocks, est_tokens  # noqa: E402
from ragrules.corpus.registry import load_registry  # noqa: E402
from ragrules.embed.dense import embed_texts  # noqa: E402
from ragrules.eval.retrieval import (all_recall_at_k, bootstrap_ci, evidence_ranks, paired_diff_ci,  # noqa: E402
                                     recall_at_k, reciprocal_rank)
from ragrules.index.qdrant_index import build_index  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.retrieve.dense import scope_docs, search  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

RUN_DIRS = {
    "pymupdf_layout": "runs/2026-10-07_parse_pymupdf_layout",
    "layout_residual": "runs/2026-10-08_parse_layout_residual",
    "mineru": "runs/2026-10-08_parse_mineru",
    "textlayer": "runs/2026-10-07_parse_textlayer",
    "pymupdf_layout2": "runs/2026-10-08_parse_pymupdf_layout2",
    "layout_residual2": "runs/2026-10-08_parse_layout_residual2",
    "mineru_fallback": "runs/2026-10-08_parse_mineru_fallback",
}
END_OK = tuple(".!?:;…\"'”’)]")


def load_questions(paths):
    qs, seen = [], set()
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if line.strip():
                q = Question.model_validate(json.loads(line))
                if q.id not in seen:
                    seen.add(q.id)
                    qs.append(q)
    return qs


def esc(name):   # "|" would break markdown table cells
    return name.replace("|", "\\|")


def fmt(m, lo, hi):
    return f"{m:.3f} [{lo:.3f}, {hi:.3f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parsers", default="pymupdf_layout,layout_residual,mineru,textlayer")
    ap.add_argument("--questions", default="annotations/questions/bgg.jsonl,annotations/questions/agent.jsonl")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--chunking", choices=["structural", "fixed500"], default="structural")
    ap.add_argument("--extra-questions", default=None,
                    help="comma-separated jsonl; stratum `extra`, not part of group `all`")
    ap.add_argument("--base", default=None, help="base parser of the paired differences (default pymupdf_layout)")
    ap.add_argument("--out", default=None, help="default: runs/2026-10-08_p8_parser_choice_v2 (structural) / "
                                                "..._fixed500")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    t0 = time.time()
    fixed = a.chunking == "fixed500"
    suffix = "fixed500" if fixed else "v2"
    out = ROOT / (a.out or f"runs/2026-10-08_p8_parser_choice_{suffix}")
    parsers = a.parsers.split(",")
    if a.base and a.base not in parsers:
        raise SystemExit(f"--base {a.base!r} is not among --parsers")
    main_qs = load_questions([ROOT / p for p in a.questions.split(",")])
    main_ids = {q.id for q in main_qs}
    extra_qs = ([q for q in load_questions([ROOT / p for p in a.extra_questions.split(",")]) if q.id not in main_ids]
                if a.extra_questions else [])
    extra_ids = {q.id for q in extra_qs}
    questions = main_qs + extra_qs

    def disp(p):   # name used in outputs/index dirs; keeps fixed500 apart from structural
        return f"{p}|fixed500" if fixed else p
    reg = load_registry(ROOT / "data/registry.jsonl")
    game_docs: dict[str, list[str]] = defaultdict(list)
    doc_game = {}
    for e in reg:
        game_docs[e.game].append(e.id)
        doc_game[e.id] = e.game
    answerable = [q for q in questions if q.evidence]
    n_unans = sum(1 for q in questions if not q.evidence)
    anomalies: list[str] = []
    qdocs = {e.document_id for q in answerable for e in q.evidence}

    write_config(out, {"stage": f"P8 parser choice ({a.chunking} chunking + bge-m3 dense)", "parsers": parsers,
                       "questions": a.questions, "device": a.device, "run_dirs": {p: RUN_DIRS[p] for p in parsers},
                       "n_questions": len(questions), "n_answerable": len(answerable),
                       "n_unanswerable_skipped": n_unans, "k_max": 10, "bootstrap": {"n": 2000, "seed": a.seed},
                       "embedding_model": "BAAI/bge-m3", "chunking": ("fixed 500/50 est. tokens (no structure)" if fixed else "structural (target 350, cap 512 est. tokens)"),
                       "extra_questions": a.extra_questions, "n_extra": len(extra_qs), "base": a.base},
                 seed=a.seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy"])

    qvecs = embed_texts([q.text for q in questions], device=a.device, batch_size=a.batch_size)
    qvec = {q.id: qvecs[i] for i, q in enumerate(questions)}

    rows: list[dict] = []
    per: dict[tuple, dict] = {}   # (parser, mode, qid) -> metrics
    stats: dict[str, dict] = {}
    for parser in parsers:
        bdir = ROOT / RUN_DIRS[parser] / "blocks"
        chunks, missing = [], []
        have = {p.stem for p in bdir.glob("*.jsonl")}
        for e in reg:
            if e.id not in have:
                missing.append(e.id)
                continue
            blocks = read_blocks_jsonl(bdir / f"{e.id}.jsonl")
            chunks += fixed_chunks(blocks, 500, 50) if fixed else chunk_blocks(blocks)
        extra = sorted(have - {e.id for e in reg})
        if missing:
            anomalies.append(f"{parser}: {len(missing)} registry docs without blocks: {missing[:10]}")
        if extra:
            anomalies.append(f"{parser}: blocks for docs not in registry: {extra}")
        gone = sorted(qdocs - {c.document_id for c in chunks})
        if gone:
            anomalies.append(f"{parser}: evidence docs not in index: {gone}")
        toks = [est_tokens(c.text) for c in chunks]
        stats[disp(parser)] = {
            "chunks": len(chunks), "docs": len({c.document_id for c in chunks}),
            "median_tokens": statistics.median(toks), "p95_tokens": sorted(toks)[int(0.95 * (len(toks) - 1))],
            "max_tokens": max(toks), "pages_per_chunk": statistics.fmean(len(c.pages) for c in chunks),
            "mid_sentence_share": sum(1 for c in chunks if not c.text.rstrip().endswith(END_OK)) / len(chunks),
            "section_path_share": sum(1 for c in chunks if c.section_path) / len(chunks)}
        print(f"[{parser}] {len(chunks)} chunks, embedding...", flush=True)
        vecs = embed_texts([c.text for c in chunks], device=a.device, batch_size=a.batch_size)
        client = build_index(ROOT / "data" / f"qdrant_{disp(parser).replace('|', '_')}", chunks, vecs)
        by_id = {c.id: c for c in chunks}
        for q in answerable:
            for mode in ("A", "B"):
                docs = scope_docs(q, mode, game_docs, doc_game)
                ids = search(client, qvec[q.id], docs, k=10)
                ret = [by_id[i] for i in ids]
                ranks = evidence_ranks(ret, q.evidence)
                ctx5 = sum(est_tokens(c.text) for c in ret[:5])
                m = {"r1": recall_at_k(ranks, 1), "r5": recall_at_k(ranks, 5), "r10": recall_at_k(ranks, 10),
                     "all5": all_recall_at_k(ranks, 5), "mrr": reciprocal_rank(ranks), "ctx5": ctx5}
                per[(disp(parser), mode, q.id)] = m
                rows.append({"question_id": q.id, "parser": disp(parser), "scope_mode": mode, "n_scope_docs": len(docs),
                             "evidence_ranks": ranks, "retrieved_chunk_ids": ids, "context_tokens_top5": ctx5,
                             "model": "BAAI/bge-m3", "provider": "local", "date": "2026-10-08"})
        client.close()

    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---------- aggregation ----------
    qmap = {q.id: q for q in answerable}
    # `all` and its sub-groups = questions from --questions only; extra questions form the separate stratum `extra`
    groups = {"all": lambda q: q.id in main_ids, "uk": lambda q: q.id in main_ids and q.language == "uk",
              "en": lambda q: q.id in main_ids and q.language == "en"}
    for qt in sorted({q.qtype for q in answerable if q.id in main_ids}):
        groups[f"qtype={qt}"] = (lambda t: lambda q: q.id in main_ids and q.qtype == t)(qt)
    if extra_ids:
        groups["extra"] = lambda q: q.id in extra_ids
    names = [disp(p) for p in parsers]
    csv_rows = []
    md = ["# P8 step 1: parser choice (structural chunking + bge-m3 dense, Qdrant local)", "",
          f"Chunking: {a.chunking}. Group `all` = {len(main_ids)} questions of --questions; extra stratum = {len(extra_ids)} questions. "
          f"Questions: {len(questions)} loaded, {len(answerable)} with evidence, {n_unans} unanswerable skipped (no evidence). "
          "Hit = chunk of ev.document_id, page and >=80% quote words (evidence_check.chunk_hits). Ranks within top-10 only, "
          "so MRR is MRR@10. Brackets = bootstrap 95% CI (2000 resamples, seed 0). "
          "Scope A = Question.scope, B = all documents of the game. Context tokens = word-based estimate (0.75 words/token).", ""]
    md += ["## Chunk statistics", "", "| parser | chunks | docs | median tok | p95 tok | max tok | pages/chunk | ends mid-sentence | non-empty section_path |",
           "|---|---|---|---|---|---|---|---|---|"]
    for p in names:
        s = stats[p]
        md.append(f"| {esc(p)} | {s['chunks']} | {s['docs']} | {s['median_tokens']:.0f} | {s['p95_tokens']} | {s['max_tokens']} | "
                  f"{s['pages_per_chunk']:.2f} | {s['mid_sentence_share']:.1%} | {s['section_path_share']:.1%} |")
    md.append("")
    for mode in ("A", "B"):
        for gname, gf in groups.items():
            qids = [q.id for q in answerable if gf(q)]
            if not qids:
                continue
            md += [f"## Scope {mode}, group `{gname}` (n={len(qids)})", "",
                   "| parser | Recall@1 | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | mean ctx tokens top-5 |",
                   "|---|---|---|---|---|---|---|"]
            for p in names:
                v = {k: [per[(p, mode, i)][k] for i in qids] for k in ("r1", "r5", "r10", "all5", "mrr", "ctx5")}
                ci = {k: bootstrap_ci(v[k], 2000, a.seed) for k in v}
                md.append(f"| {esc(p)} | {ci['r1'][0]:.3f} | {fmt(*ci['r5'])} | {ci['r10'][0]:.3f} | {fmt(*ci['all5'])} | "
                          f"{fmt(*ci['mrr'])} | {ci['ctx5'][0]:.0f} |")
                csv_rows.append({"scope": mode, "group": gname, "parser": p, "n": len(qids),
                                 **{f"{k}_mean": ci[k][0] for k in ci},
                                 **{f"{k}_lo": ci[k][1] for k in ci}, **{f"{k}_hi": ci[k][2] for k in ci}})
            md.append("")
    base = disp(a.base) if a.base else (disp("pymupdf_layout") if "pymupdf_layout" in parsers else names[0])
    if base not in names:
        raise SystemExit(f"--base {a.base!r} is not among --parsers")
    md += [f"## Paired differences vs {base} (parser minus {base}; paired bootstrap over questions)", "",
           "| scope | group | parser | n | dRecall@5 | dAll-evid Recall@5 | dMRR@10 |", "|---|---|---|---|---|---|---|"]
    for mode in ("A", "B"):
        for gname in ("all", "uk") + (("extra",) if extra_ids else ()):
            qids = [q.id for q in answerable if groups[gname](q)]
            if not qids:
                continue
            for p in names:
                if p == base:
                    continue
                d = {k: paired_diff_ci([per[(p, mode, i)][k] for i in qids], [per[(base, mode, i)][k] for i in qids],
                                       2000, a.seed) for k in ("r5", "all5", "mrr")}
                md.append(f"| {mode} | {gname} | {esc(p)} | {len(qids)} | {fmt(*d['r5'])} | {fmt(*d['all5'])} | {fmt(*d['mrr'])} |")
                csv_rows.append({"scope": mode, "group": gname, "parser": f"{p}-minus-{base}", "n": len(qids),
                                 **{f"{k}_mean": d[k][0] for k in d}, **{f"{k}_lo": d[k][1] for k in d},
                                 **{f"{k}_hi": d[k][2] for k in d}})
    md += ["", "## Anomalies", ""] + ([f"- {x}" for x in anomalies] or ["- none"])
    md += ["", f"Runtime: {time.time() - t0:.0f} s, device={a.device}."]
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    tdir = ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    keys = sorted({k for r in csv_rows for k in r}, key=lambda k: (k not in ("scope", "group", "parser", "n"), k))
    with (tdir / f"p8_parser_choice_{suffix}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(csv_rows)
    print("done", f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
