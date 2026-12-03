"""Calibration of app/backend/rulesapp/qa/cite_align.py on real answers (no LLM, real GPU bge-m3 embedder).
Sources: runs/2026-10-18_two_stage_ab/results.jsonl and assistant messages of the rulesapp DB.
Writes reports/system/cite_align_check.md: ~15 answers with markers inserted + numbered quotes, plus a threshold sweep.
Usage: python scripts/system_cite_align_check.py [--n 15] [--threshold 0.50]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app" / "backend"), str(ROOT / "src")]

import numpy as np  # noqa: E402

from rulesapp.qa import cite_align as ca  # noqa: E402


def load_pool() -> list[dict]:
    pool, seen = [], set()
    p = ROOT / "runs" / "2026-10-18_two_stage_ab" / "results.jsonl"
    for line in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("citations") and r["answer"] not in seen:
            seen.add(r["answer"])
            pool.append({"src": f"ab:{r['id']}:{r['variant']}", "q": r["question"], "text": r["answer"], "cits": r["citations"]})
    try:
        from sqlalchemy import select
        from sqlalchemy.orm import Session
        from rulesapp import models as m
        from rulesapp.db import get_engine
        with Session(get_engine()) as s:
            for x in s.scalars(select(m.Message).order_by(m.Message.id)):
                aj = x.answer_json or {}
                if aj.get("citations") and x.text and x.text not in seen:
                    seen.add(x.text)
                    pool.append({"src": f"db:{x.id}", "q": "", "text": x.text, "cits": aj["citations"]})
    except Exception as e:  # noqa: BLE001
        print("DB not available:", type(e).__name__, file=sys.stderr)
    return pool


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--threshold", type=float, default=ca.THRESHOLD)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    from rulesapp.ingest import indexer
    enc = indexer.get_encoder()
    pool = load_pool()
    for r in pool:
        r["sents"] = ca.split_sentences(r["text"])
        r["sc"] = ca.score_matrix(r["text"], r["sents"], r["cits"], enc)
        r["al"] = ca.align_full(r["text"], r["cits"], None, enc, a.threshold)
    if a.dump:
        Path(a.dump).write_text(json.dumps([{"src": r["src"], "cs": r["al"].citation_sentences} for r in pool]), encoding="utf-8")
    # diverse choice: spread over the pool sorted by (number of citations, length)
    cand = sorted((r for r in pool if len(r["cits"]) >= 2), key=lambda r: (len(r["cits"]), len(r["text"])))
    step = max(1, len(cand) / a.n)
    chosen = [cand[int(i * step)] for i in range(min(a.n, len(cand)))]
    out = [f"# Cite-align check (threshold {a.threshold})\n",
           f"Pool: {len(pool)} real answers with citations. Markers [n] = quote n supports the sentence before it. "
           f"Embedder: bge-m3 ({indexer.device()}). Weights: emb {ca.EMB_W}, stems {ca.STEM_W}, numbers {ca.NUM_W}.\n",
           "## Threshold sweep (all answers of the pool)\n", "| thr | citations attached | sentences with marker | avg markers/attached cit |", "|---|---|---|---|"]
    for thr in [0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65]:
        nc = att = ns = nm = nsm = 0
        for r in pool:
            sc = r["sc"]
            for i in range(len(r["cits"])):
                nc += 1
                order = [j for j in np.argsort(-sc[i], kind="stable")[:2] if sc[i, j] >= thr]
                if len(order) == 2 and sc[i, order[1]] < ca.SECOND_RATIO * sc[i, order[0]]:
                    order = order[:1]
                att += bool(order)
                nm += len(order)
            ns += len(r["sents"])
            nsm += len({int(j) for i in range(len(r["cits"])) for j in
                        [k for k in np.argsort(-sc[i])[:2] if sc[i, k] >= thr]})
        out.append(f"| {thr} | {att}/{nc} ({100*att/max(nc,1):.0f}%) | ~{nsm}/{ns} | {nm/max(att,1):.2f} |")
    out.append("\n## Examples\n")
    for r in chosen:
        cits = r["cits"]
        sc = r["sc"]
        al = r["al"]
        order_all = al.citation_sentences
        spans = al.spans
        out.append(f"### {r['src']}  Q: {r['q'] or '-'}\n")
        out.append("```\n" + ca.insert_markers(r["text"], spans) + "\n```")
        for i, c in enumerate(cits):
            top = np.argsort(-sc[i])[:2]
            out.append(f"- [{i+1}] attached to sentences {order_all[i] or 'NONE'}; best scores "
                       f"{[round(float(sc[i, j]), 2) for j in top]} (sent {[int(j) for j in top]})")
            if c.get("quote_translation"):
                out.append(f"  - translation: {c['quote_translation'][:300]}")
            out.append(f"  - original: {c['quote'][:300]}")
        out.append("")
    (ROOT / "reports" / "system" / "cite_align_check.md").write_text("\n".join(out), encoding="utf-8")
    print("pool", len(pool), "chosen", len(chosen))


if __name__ == "__main__":
    main()
