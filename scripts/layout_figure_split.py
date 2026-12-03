"""Experiment experiments/layout_figure_split.yaml: B0 (current) vs B1 (figure blocks) vs B2 (B1 + geometric break).

No LLM, no live DB/Qdrant: PDFs are read from --pdfs, layouts are cached in --cache (pickle, so B0/B1/B2 share ONE layout
pass per PDF), embeddings/reranking run in memory on the GPU.

  python scripts/layout_figure_split.py --pdfs ./data/pdfs --cache <dir> --out runs/<date>_layout_figure_split
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pickle
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

QUESTIONS = ROOT / "annotations" / "questions" / "quality_demo.jsonl"
THRESH = 0.8
BUDGETS = (2500, 6000)
N_CAND = 30
VARIANTS = {
    "B0": ({"figure_blocks": False}, {}),
    "B1": ({"figure_blocks": True}, {"figure_chunks": True}),
    "B2": ({"figure_blocks": True}, {"figure_chunks": True, "geometric_break": True, "split_on_path_change": True}),
}


def parse_variants(pdf: Path, doc: str, cache: Path):
    """(B0 blocks, B1 blocks) from one cached layout pass."""
    from ragrules.parsing.base import normalize_order
    from ragrules.parsing.pymupdf_layout import PyMuPDFLayoutParser
    import pymupdf
    cp = cache / f"{doc}.layout.pkl"
    if cp.exists():
        layout = pickle.loads(cp.read_bytes())
    else:
        with pymupdf.open(str(pdf)) as d:
            n = d.page_count
        layout = PyMuPDFLayoutParser()._layout_pages(pdf, list(range(1, n + 1)))
        cp.write_bytes(pickle.dumps(layout))
    out = {}
    for name, flag in (("B0", False), ("B1", True)):
        p = PyMuPDFLayoutParser(figure_blocks=flag)
        p._layout_pages = lambda *_a, **_k: layout          # reuse the cached layout
        out[name] = normalize_order(p.parse(pdf, doc))
    return out


def parse_cov(pdf: Path, blocks) -> dict:
    from ragrules.eval.parse_coverage import page_coverage
    by: dict[int, list] = {}
    for b in blocks:
        by.setdefault(b.page, []).append(b)
    ref = lost = 0
    import pymupdf
    from ragrules.eval.parse_coverage import content_reference_words
    with pymupdf.open(str(pdf)) as d:
        for pno in range(1, d.page_count + 1):
            rw = content_reference_words(d[pno - 1].get_text("dict"))
            c = page_coverage(rw, by.get(pno, []))
            ref += c["ref_words"]
            lost += c["lost"]
    return {"ref_words": ref, "lost": lost}


def load_questions():
    return [json.loads(x) for x in QUESTIONS.read_text(encoding="utf-8").splitlines() if x.strip()]


class Dense:
    def __init__(self):
        from ragrules.embed.dense import MODEL_NAME, get_model
        from ragrules.retrieve.rerank import Reranker
        import torch
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = get_model(dev, MODEL_NAME, "float16")
        self.rr = Reranker("bge-reranker-v2-m3", dev, batch_size=16)
        self.cache: dict[str, object] = {}

    def enc(self, texts):
        import numpy as np
        miss = [t for t in dict.fromkeys(texts) if t not in self.cache]
        if miss:
            v = self.model.encode(miss, batch_size=16, normalize_embeddings=True, convert_to_numpy=True,
                                  show_progress_bar=False)
            for t, x in zip(miss, v):
                self.cache[t] = x
        return np.stack([self.cache[t] for t in texts])


def retrieve(dn: Dense, q: str, chunks, budgets):
    import numpy as np
    from ragrules.retrieve.budget import select_by_tokens
    emb = dn.enc([c.text for c in chunks])
    qv = dn.enc([q])[0]
    top = np.argsort(-(emb @ qv))[:N_CAND]
    cand = [chunks[i] for i in top]
    sc = dn.rr.score(q, [c.text for c in cand])
    order = sorted(range(len(cand)), key=lambda i: -sc[i])
    ranked = [cand[i] for i in order]
    return {b: select_by_tokens(ranked, b)[0] for b in budgets}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdfs", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_layout_figure_split")
    ap.add_argument("--only", default=None, help="comma list of document ids (debug)")
    a = ap.parse_args(argv)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    from ragrules.chunking import chunk_document
    from ragrules.eval.chunk_purity import purity
    from ragrules.eval.evidence_check import quote_coverage

    pdfs = sorted(Path(a.pdfs).glob("*.pdf"))
    if a.only:
        keep = set(a.only.split(","))
        pdfs = [p for p in pdfs if p.stem in keep]
    docs: dict[str, dict] = {}        # doc -> {"blocks": {B: [...]}, "chunks": {B: [...]}}
    rows = []
    for p in pdfs:
        t0 = time.time()
        doc = p.stem
        try:
            bl = parse_variants(p, doc, cache)
        except Exception as e:  # noqa: BLE001
            print("FAILED", doc, e, flush=True)
            rows.append({"doc": doc, "error": str(e)})
            continue
        ch = {v: chunk_document(bl["B1" if v != "B0" else "B0"], "structural", **VARIANTS[v][1]) for v in VARIANTS}
        docs[doc] = {"blocks": bl, "chunks": ch}
        row = {"doc": doc, "blocks_figure": sum(b.region == "figure" for b in bl["B1"]),
               "figure_words": sum(len(b.text.split()) for b in bl["B1"] if b.region == "figure")}
        for k, blocks in (("B0", bl["B0"]), ("B1", bl["B1"])):
            row[f"parse_{k}"] = parse_cov(p, blocks)
        for v in VARIANTS:
            cs = ch[v]
            row[f"chunks_{v}"] = len(cs)
            row[f"fig_chunks_{v}"] = sum(":fig:" in c.id for c in cs)
            row[f"words_{v}"] = sum(len(c.text.split()) for c in cs)
        rows.append(row)
        print(f"{doc} {time.time() - t0:.0f}s fig_blocks={row['blocks_figure']} chunks={[row[f'chunks_{v}'] for v in VARIANTS]}",
              flush=True)

    # ---- gold facts: purity + retrieval replica
    qs = load_questions()
    dn = Dense()
    facts = []
    for q in qs:
        scope = [d for d in dict.fromkeys(list(q.get("scope") or []) + [f["document_id"] for f in q.get("key_facts") or []])
                 if d in docs]
        sels = {v: retrieve(dn, q["text"], [c for d in scope for c in docs[d]["chunks"][v]], BUDGETS)
                for v in VARIANTS} if any(f["document_id"] in docs for f in q.get("key_facts") or []) else {}
        for f in q.get("key_facts") or []:
            if f["document_id"] not in docs:
                continue
            rec = {"q": q["id"], "doc": f["document_id"], "page": f.get("page"), "quote": f["quote"]}
            for v in VARIANTS:
                mine = [c for c in docs[f["document_id"]]["chunks"][v]]
                covs = [(quote_coverage(f["quote"], c.text), i) for i, c in enumerate(mine)]
                bc, bi = max(covs, key=lambda x: (x[0], -x[1]))
                rec[f"holds_{v}"] = bc >= THRESH - 1e-9
                rec[f"cov_{v}"] = round(bc, 3)
                if rec[f"holds_{v}"]:
                    byid = {b.id: b for b in docs[f["document_id"]]["blocks"]["B0" if v == "B0" else "B1"]}
                    rec[f"purity_{v}"] = purity(f["quote"], mine[bi], byid)
                    rec[f"chunk_{v}"] = mine[bi].id
                    rec[f"text_{v}"] = mine[bi].text
                for bud, s in sels[v].items():
                    rec[f"hit{bud}_{v}"] = any(c.document_id == f["document_id"] and quote_coverage(f["quote"], c.text) >= THRESH - 1e-9
                                              for c in s)
            facts.append(rec)
        print("retrieval", q["id"], flush=True)

    (out / "results.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [{"kind": "doc", **r} for r in rows]
                + [{"kind": "fact", **f} for f in facts]), encoding="utf-8")
    (out / "summary.md").write_text(summary(rows, facts), encoding="utf-8")
    from ragrules.runmeta import write_config
    write_config(out, {"experiment": "experiments/layout_figure_split.yaml", "pdfs": str(a.pdfs), "budgets": list(BUDGETS),
                       "n_candidates": N_CAND, "threshold": THRESH, "llm_calls": 0, "variants": list(VARIANTS)}, seed=0)
    print("done ->", out)
    return 0


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "-"


def summary(rows, facts) -> str:
    ok = [r for r in rows if "error" not in r]
    L = ["# layout_figure_split: B0 / B1 / B2", "", f"documents parsed: {len(ok)}; failed: {len(rows) - len(ok)}; gold facts: {len(facts)}", ""]
    L += ["## Retrieval replica and chunk_holds (gold facts)", "", "| metric | B0 | B1 | B2 |", "|---|---|---|---|"]
    n = len(facts)
    for key, lab in (("holds_{}", "some chunk holds quote"), ("hit2500_{}", "hit in context, budget 2500"),
                     ("hit6000_{}", "hit in context, budget 6000")):
        L.append(f"| {lab} | " + " | ".join(pct(sum(f[key.format(v)] for f in facts), n) for v in VARIANTS) + " |")
    L += ["", "## Purity (best chunk that holds each gold quote; facts held by this variant)", "",
          "| metric | B0 | B1 | B2 |", "|---|---|---|---|"]
    for lab, fn in (("n chunks measured", lambda v: len([f for f in facts if f"purity_{v}" in f])),
                    ("mean distinct boxes", lambda v: statistics.fmean([f[f"purity_{v}"]["boxes"] for f in facts if f"purity_{v}" in f] or [0])),
                    ("mean outside share", lambda v: statistics.fmean([f[f"purity_{v}"]["outside"] for f in facts
                                                                      if f"purity_{v}" in f and f[f"purity_{v}"]["outside"] is not None] or [0]))):
        L.append(f"| {lab} | " + " | ".join(f"{fn(v):.3f}" if isinstance(fn(v), float) else str(fn(v)) for v in VARIANTS) + " |")
    L += ["", "## Parse coverage and chunks per document", "",
          "| doc | fig blocks | fig words | lost B0 | lost B1 | chunks B0/B1/B2 | fig chunks | words B0/B1/B2 |", "|---|---|---|---|---|---|---|---|"]
    for r in ok:
        L.append(f"| {r['doc']} | {r['blocks_figure']} | {r['figure_words']} | {r['parse_B0']['lost']}/{r['parse_B0']['ref_words']} | "
                 f"{r['parse_B1']['lost']}/{r['parse_B1']['ref_words']} | {r['chunks_B0']}/{r['chunks_B1']}/{r['chunks_B2']} | "
                 f"{r['fig_chunks_B1']} | {r['words_B0']}/{r['words_B1']}/{r['words_B2']} |")
    for k in ("B0", "B1"):
        ref = sum(r[f"parse_{k}"]["ref_words"] for r in ok)
        lost = sum(r[f"parse_{k}"]["lost"] for r in ok)
        L.append(f"\nTotal lost {k}: {lost}/{ref} = {100 * lost / ref:.3f}%")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
