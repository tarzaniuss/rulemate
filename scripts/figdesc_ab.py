"""Answer A/B for figure descriptions (experiments/figure_descriptions.yaml).

A = current pipeline (rulesapp.qa.service.ask) on a SCRATCH in-memory DB + in-memory Qdrant built from the PDFs with the app's own
ingest code (chunks = parse + structural chunking, bge-m3 vectors). B = the same + the figdesc chunks (kept descriptions of
runs/2026-11-17_figdesc/results.jsonl) in the candidate pool. Same embedder, reranker, planner, generator (product chat model).
The live app DB and Qdrant are never read or written. Understanding layers (hrag) are off in both arms (the scratch DB has none).

  python scripts/figdesc_ab.py run [--ids a,b] [--arms A,B]      # LLM; resumes; out runs/<date>_figdesc_ab/results.jsonl
  python scripts/figdesc_ab.py pairs                              # blind pairs annotations/figdesc_pairs.md + figdesc_key.json
"""
from __future__ import annotations

import argparse
import re
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]

FIGRUN = ROOT / "runs" / "2026-11-17_figdesc" / "results.jsonl"
OUT = ROOT / "runs" / "2026-11-17_figdesc_ab"
QFILE = ROOT / "annotations" / "figdesc_questions.jsonl"
GAMES = {"Ark Nova": "ark-nova", "Pandemic": "pandemic"}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def questions() -> list[dict]:
    qs = {q["id"]: q for q in load_jsonl(ROOT / "annotations" / "questions" / "quality_demo.jsonl")}
    out = []
    for q in load_jsonl(QFILE):
        base = qs.get(q["id"], {})
        m = {**base, **q}
        if not m.get("gold") and m.get("key_facts"):
            m["gold"] = " | ".join(f["fact"] for f in m["key_facts"])
        out.append(m)
    return out


def figdesc_rows(strict: bool = False) -> list[dict]:
    """strict (B2, amendment_2): no unverified numbers (roman numerals RI.. excepted), no 'unclear' / 'uncertain' in the text."""
    rows = [r for r in load_jsonl(FIGRUN) if r.get("keep") and not r.get("error")]
    if strict:
        rows = [r for r in rows if all(n.startswith("R") for n in r.get("unverified_numbers") or [])
                and not re.search(r"(unclear|uncertain)", r["description"], re.I)]
    return rows


FIG_CAP = 3


def cap_figdesc(cands: list, kept_text_scores_budget_fn, budget, guaranteed, orig) -> list:
    """B2 selection: text chunks are selected as usual; the lowest kept text score is the bar for figdesc chunks; at most FIG_CAP
    of them (best score first) join the pool and compete by rank. `cands` is filtered in place (later stages use it too)."""
    text = [c for c in cands if ":figdesc:" not in c.id]
    sel_text = orig(text, budget, guaranteed)
    scores = [c.rerank_score for c in sel_text if c.rerank_score is not None]
    bar = min(scores) if scores else None
    figs = [c for c in cands if ":figdesc:" in c.id and bar is not None and c.rerank_score is not None and c.rerank_score >= bar]
    figs = sorted(figs, key=lambda c: -c.rerank_score)[:FIG_CAP]
    keep = {c.id for c in text} | {c.id for c in figs}
    cands[:] = [c for c in cands if c.id in keep]
    return orig(cands, budget, guaranteed)


class Scratch:
    """In-memory sqlite + two in-memory Qdrant clients (A without, B with figdesc points)."""

    def __init__(self, strict: bool = False):
        self.strict = strict
        from qdrant_client import QdrantClient, models as qm
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool
        from rulesapp import models as m
        from rulesapp.db import Base
        from rulesapp.ingest import indexer, pipeline
        self.m, self.qm, self.indexer = m, qm, indexer
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(eng)
        self.db = sessionmaker(bind=eng, expire_on_commit=False)()
        self.A, self.B = QdrantClient(":memory:"), QdrantClient(":memory:")
        enc = indexer.get_encoder()
        self._memo: dict[str, list[float]] = {}

        def cached(texts):
            import numpy as np
            todo = [t for t in dict.fromkeys(texts) if t not in self._memo]
            if todo:
                for t, v in zip(todo, np.asarray(enc(todo), dtype=np.float32)):
                    self._memo[t] = v
            return np.stack([self._memo[t] for t in texts])
        self.enc = cached
        self.game_ids: dict[str, int] = {}
        for title, slug in GAMES.items():
            g = m.Game(slug=slug, title=title, status=m.GameStatus.ready, base_document_id=None)
            self.db.add(g)
            self.db.flush()
            d = m.Document(id=slug, title=f"{title} rulebook", kind=m.DocKind.standalone, language="en",
                           source_url="local:scratch", status=m.DocStatus.new)
            self.db.add(d)
            self.db.flush()
            g.base_document_id = slug
            self.db.add(m.GameDocument(game_id=g.id, document_id=slug, role=m.DocRole.base))
            self.db.commit()
            pipeline.ingest_document(self.db, slug, "structural")     # parse + chunk + Chunk rows (PDF from data/pdfs)
            self.db.get(m.Document, slug).status = m.DocStatus.ready
            self.db.commit()
            for c in (self.A, self.B):
                indexer.index_document(self.db, slug, "structural", encode=self.enc, client=c)
            self.game_ids[title] = g.id
        self.add_figdesc()

    def add_figdesc(self):
        from ragrules.chunking.structural import est_tokens
        from rulesapp.figdesc import describe as F
        m, qm, ix = self.m, self.qm, self.indexer
        rows = figdesc_rows(self.strict)
        for n, r in enumerate(rows):
            slug = r["game"]
            cid = f"{slug}:figdesc:{r['id'].split(':')[-1]}"
            text = F.chunk_text(r["page"], r["description"])
            sp = r.get("title") or None
            self.db.add(m.Chunk(id=cid, document_id=slug, method="figdesc", pages=[r["page"]], section_path=sp,
                                text=text, tokens=est_tokens(text), bbox={str(r["page"]): [r["bbox"]]}))
        self.db.commit()
        if not rows:
            return
        import numpy as np
        from sqlalchemy import select
        chs = list(self.db.scalars(select(m.Chunk).where(m.Chunk.method == "figdesc").order_by(m.Chunk.id)))
        vecs = np.asarray(self.enc([c.text for c in chs]), dtype=np.float32)
        vecs = vecs / np.maximum(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-12)
        self.B.upsert(ix.collection_name("structural"), points=[
            qm.PointStruct(id=ix.point_id(c.id), vector=vecs[i].tolist(), payload={
                "game_ids": [self.game_ids[next(t for t, s in GAMES.items() if s == c.document_id)]],
                "document_id": c.document_id, "chunk_id": c.id, "pages": list(c.pages), "section_path": c.section_path,
                "text_sha": ix.text_sha(c.text)}) for i, c in enumerate(chs)])
        self.n_figdesc = len(chs)


def ask_arm(sc: Scratch, router, q: dict, arm: str) -> dict:
    from rulesapp import schemas_api as S
    from rulesapp.qa import generation, service
    used_box: list = []
    orig = generation.build_messages

    def spy(*a, **k):
        r = orig(*a, **k)
        used_box.append([c.id for c in r[1]])
        return r
    generation.build_messages = spy
    from rulesapp.qa import retrieval
    orig_sel = retrieval.select_with_slots
    if arm == "B2":
        retrieval.select_with_slots = lambda cands, budget, guaranteed=(), **k: cap_figdesc(
            cands, None, budget, guaranteed, lambda c, b, g: orig_sel(c, b, g, **k))
    try:
        req = S.AskRequest(question=q["text"], document_ids=[])
        r = service.ask(sc.db, router, sc.game_ids[q["game"]], req, qdrant=sc.A if arm == "A" else sc.B, hrag="off")
    finally:
        retrieval.select_with_slots = orig_sel
        generation.build_messages = orig
    used = used_box[-1] if used_box else []
    fig_used = [i for i in used if ":figdesc:" in i]
    return {"id": q["id"], "arm": arm, "game": q["game"], "question": q["text"], "answer": r.answer, "refusal": r.refusal,
            "citations": [c.model_dump() for c in r.citations], "model": r.model, "context_chunk_ids": used,
            "figdesc_in_context": fig_used,
            "figdesc_cited": [c.chunk_id for c in r.citations if c.chunk_id and ":figdesc:" in c.chunk_id],
            "tokens": r.tokens.model_dump(), "understood_as": r.understood_as}


def cmd_run(a):
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from rulesapp.deps import make_router
    router = make_router()
    OUT.mkdir(parents=True, exist_ok=True)
    rf = OUT / "results.jsonl"
    done = {(r["id"], r["arm"]) for r in load_jsonl(rf) if not r.get("error")}
    qs = questions()
    if a.ids:
        qs = [q for q in qs if q["id"] in a.ids.split(",")]
    sc = Scratch(strict="B2" in a.arms)
    print("scratch ready; figdesc chunks:", getattr(sc, "n_figdesc", 0), flush=True)
    for q in qs:
        for arm in a.arms.split(","):
            if (q["id"], arm) in done:
                continue
            try:
                row = ask_arm(sc, router, q, arm)
            except Exception as e:  # noqa: BLE001
                row = {"id": q["id"], "arm": arm, "error": f"{type(e).__name__}: {str(e)[:300]}"}
                print("ERROR", row, flush=True)
            with rf.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(q["id"], arm, "figdesc in ctx:", row.get("figdesc_in_context"), "cited:", row.get("figdesc_cited"), flush=True)


def cmd_pairs(a):
    arm = a.arm
    sfx = "2" if arm == "B2" else ""
    rows = {(r["id"], r["arm"]): r for r in load_jsonl(OUT / "results.jsonl") if not r.get("error")}
    qs = [q for q in questions() if (q["id"], "A") in rows and (q["id"], arm) in rows]
    rnd = random.Random(20261117)
    key, L = {}, ["# Blind pairs: figure descriptions (answer 1 / answer 2, order random)", "",
                  "For each pair: which answer is better (correct, complete, clear)? Mark 1, 2 or tie; note any wrong statement.", ""]
    for n, q in enumerate(qs, 1):
        a_first = rnd.random() < 0.5
        first, second = (rows[(q["id"], "A")], rows[(q["id"], arm)]) if a_first else (rows[(q["id"], arm)], rows[(q["id"], "A")])
        key[f"P{n:02d}"] = {"id": q["id"], "1": "A" if a_first else arm, "2": arm if a_first else "A",
                            "B_figdesc_in_context": rows[(q["id"], arm)]["figdesc_in_context"],
                            "B_figdesc_cited": rows[(q["id"], arm)]["figdesc_cited"],
                            "A_figdesc_in_context": rows[(q["id"], "A")]["figdesc_in_context"]}
        L += [f"## P{n:02d} - {q['game']}", "", f"**Question:** {q['text']}", ""]
        if q.get("gold"):
            L += [f"**Gold (rulebook):** {q['gold']}", ""]
        for k, r in ((1, first), (2, second)):
            L += [f"### Answer {k}", "", r["answer"], ""]
    (ROOT / "annotations" / f"figdesc_pairs{sfx}.md").write_text("\n".join(L), encoding="utf-8")
    (ROOT / "annotations" / f"figdesc_key{sfx}.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    # "used a figdesc chunk": the chunk was in the model context AND the answer differs from arm A
    for k, v in key.items():
        a_ans = rows[(v["id"], "A")]["answer"].strip()
        b_ans = rows[(v["id"], arm)]["answer"].strip()
        v["answers_differ"] = a_ans != b_ans
        v["B_n_figdesc_in_context"] = len(v["B_figdesc_in_context"])
    (ROOT / "annotations" / f"figdesc_key{sfx}.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    nb = sum(1 for v in key.values() if v["B_figdesc_in_context"])
    print(f"pairs: {len(key)}; B with figdesc chunk in context: {nb}; cited: {sum(1 for v in key.values() if v['B_figdesc_cited'])}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "pairs"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--arms", default="A,B")
    ap.add_argument("--arm", default="B")
    a = ap.parse_args()
    {"run": cmd_run, "pairs": cmd_pairs}[a.cmd](a)
