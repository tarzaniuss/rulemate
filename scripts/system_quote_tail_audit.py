"""Quote tail audit (experiments/quote_tail_audit.yaml): does a quote stop before a sentence of the same passage that
continues the topic, while the text does not say it? No LLM calls; bge-m3 similarities.

  python scripts/system_quote_tail_audit.py run      -> runs/2026-11-21_quote_tail_audit/{results.jsonl,config.yaml,summary.md}
                                                       + annotations/quote_tail_check.md (hand check sheet)"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

OUT = ROOT / "runs" / "2026-11-21_quote_tail_audit"
CFG = ROOT / "experiments" / "quote_tail_audit.yaml"
SHEET = ROOT / "annotations" / "quote_tail_check.md"
COVER, TAIL_N, MIN_WORDS, MIN_ALPHA = 0.6, 2, 5, 0.6
SIM_QUOTE, IN_TEXT = 0.55, 0.70
MIN_MESSAGE_ID = 1900


def sentences(text: str) -> list[str]:
    from ragrules.chunking.sentences import split_sentences
    from ragrules.textnorm import prenormalize
    return split_sentences(prenormalize(text or ""))


def tail_of(quote: str, chunk_text: str) -> list[str]:
    """Next TAIL_N sentences after the last sentence the quote covers ([] if the quote ends the chunk / not found)."""
    from ragrules.textnorm import prenormalize, words
    qw = set(words(prenormalize(quote)))
    ss = sentences(chunk_text)
    last = -1
    for i, s in enumerate(ss):
        w = words(s)
        if w and sum(x in qw for x in w) / len(w) >= COVER:
            last = i
    if last < 0:
        return []
    out = []
    for s in ss[last + 1:last + 1 + TAIL_N]:
        w = words(s)
        if len(w) < MIN_WORDS or sum(x.isalpha() for x in w) / len(w) < MIN_ALPHA:
            break                                     # OCR noise / table cells: the passage is over
        out.append(s)
    return out


def best_chunk(db, doc_id: str, page: int | None, quote: str):
    from ragrules.eval.evidence_check import quote_coverage
    from sqlalchemy import select
    from rulesapp import models as m
    best, bc = 0.0, None
    for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id, m.Chunk.method == "structural")):
        cov = quote_coverage(quote, c.text)
        if cov > best or (cov == best and bc is not None and page in (c.pages or []) and page not in (bc.pages or [])):
            best, bc = cov, c
    return bc if best >= 0.8 else None


def collect(db):
    from sqlalchemy import select
    from rulesapp import models as m
    items = []
    chunks = {}

    def chunk(cid):
        if cid not in chunks:
            chunks[cid] = db.get(m.Chunk, cid)
        return chunks[cid]
    games = {g.id: g.slug for g in db.scalars(select(m.Game))}
    q = (select(m.Message, m.Conversation.game_id).join(m.Conversation)
         .where(m.Message.role == m.MessageRole.assistant).order_by(m.Message.id))
    for msg, gid in db.execute(q):
        aj = msg.answer_json or {}
        if aj.get("refusal") or not msg.text or msg.id < MIN_MESSAGE_ID:     # amendment_1: current pipeline only
            continue
        for c in aj.get("citations") or []:
            ch = chunk(c.get("chunk_id")) if c.get("chunk_id") else None
            if ch is None or not c.get("quote"):
                continue
            items.append({"source": "answer", "id": msg.id, "game": games.get(gid), "quote": c["quote"],
                          "chunk_id": ch.id, "chunk_text": ch.text, "text": msg.text})
    for kind in (m.ContentKind.overview, m.ContentKind.checklist):
        newest = {}
        for r in db.scalars(select(m.Content).where(m.Content.kind == kind, m.Content.lang == "uk").order_by(m.Content.id)):
            newest[r.game_id] = r
        for gid, r in newest.items():
            els = (r.json or {}).get("paragraphs") or (r.json or {}).get("items") or []
            for i, el in enumerate(els):
                src = (el.get("sources") or [{}])[0]          # overview paragraphs keep document/page in "sources"
                doc_id, page = el.get("document_id") or src.get("document_id"), el.get("page") or src.get("page")
                if not el.get("quote") or not doc_id:
                    continue
                ch = best_chunk(db, doc_id, page, el["quote"])
                if ch is None:
                    continue
                items.append({"source": kind.value, "id": f"{r.id}:{i}", "game": games.get(gid), "quote": el["quote"],
                              "chunk_id": ch.id, "chunk_text": ch.text,
                              "text": " ".join(x for x in (el.get("heading"), el.get("text")) if x)})
    return items


def run() -> None:
    import numpy as np
    from sqlalchemy.orm import Session

    from ragrules import runmeta
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer

    OUT.mkdir(parents=True, exist_ok=True)
    runmeta.write_config(OUT, {"experiment": "quote_tail_audit", "config_file": str(CFG.relative_to(ROOT)),
                               "thresholds": {"sim_quote": SIM_QUOTE, "in_text": IN_TEXT, "cover": COVER}})
    enc = indexer.get_encoder()

    def unit(v):
        v = np.asarray(v, dtype=np.float32)
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    with Session(get_engine()) as db:
        items = collect(db)
    rows = []
    for it in items:
        tail = tail_of(it["quote"], it["chunk_text"])
        rec = {k: it[k] for k in ("source", "id", "game", "chunk_id", "quote", "text")}
        rec["tail"] = []
        if tail:
            ts = sentences(it["text"]) or [it["text"]]
            v = unit(enc(tail + [it["quote"]] + ts))
            tv, qv, sv = v[:len(tail)], v[len(tail)], v[len(tail) + 1:]
            for s, t in zip(tail, tv):
                rec["tail"].append({"sentence": s, "sim_quote": round(float(t @ qv), 3),
                                    "in_text": round(float((sv @ t).max()), 3)})
        rec["candidate"] = any(t["sim_quote"] >= SIM_QUOTE and t["in_text"] < IN_TEXT for t in rec["tail"])
        rows.append(rec)
    (OUT / "results.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")

    by_src, by_game = defaultdict(Counter), defaultdict(Counter)
    for r in rows:
        for c, key in ((by_src, r["source"]), (by_game, r["game"])):
            c[key]["n"] += 1
            c[key]["tail"] += bool(r["tail"])
            c[key]["cand"] += r["candidate"]
    L = ["# Quote tail audit (no LLM)", "", "Protocol: experiments/quote_tail_audit.yaml", "",
         "| source | citations | quote not at the end of its passage | candidate: topic continues, text silent |",
         "|---|---|---|---|"]
    for k, c in sorted(by_src.items()):
        L.append(f"| {k} | {c['n']} | {c['tail']} | {c['cand']} ({c['cand'] / max(c['n'], 1):.0%}) |")
    L += ["", "| game | citations | candidates |", "|---|---|---|"]
    for k, c in sorted(by_game.items(), key=lambda x: -x[1]["n"]):
        L.append(f"| {k} | {c['n']} | {c['cand']} ({c['cand'] / max(c['n'], 1):.0%}) |")
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))

    # hand check sheet: 40 candidates + 20 near non-candidates, shuffled together (the reader does not know which is which)
    rnd = random.Random(7)
    cands = [r for r in rows if r["candidate"]]
    near = [r for r in rows if not r["candidate"] and any(t["sim_quote"] >= 0.45 for t in r["tail"])]
    pick = [("c", r) for r in rnd.sample(cands, min(40, len(cands)))] + [("n", r) for r in rnd.sample(near, min(20, len(near)))]
    rnd.shuffle(pick)
    S, key = ["# Quote tail: hand check", "", "Per item: is a NEXT sentence a rule about the same topic that the text should have said? yes/no", ""], []
    for n, (grp, r) in enumerate(pick, 1):
        key.append({"item": n, "group": grp, "source": r["source"], "id": r["id"]})
        S += [f"## {n} ({r['game']}, {r['source']})", f"**Text:** {r['text'][:900]}", "", f"**Quote:** {r['quote']}", ""]
        S += [f"**Next:** {t['sentence']}" for t in r["tail"]] + [""]
    SHEET.write_text("\n".join(S), encoding="utf-8")
    (OUT / "check_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    run()
