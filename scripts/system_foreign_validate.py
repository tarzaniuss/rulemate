"""Validation of the foreign-word retry with a REAL model (a handful of calls; nothing is written to the DB).

  python scripts/system_foreign_validate.py --out runs/<dir>/foreign_validation.json [--answers] [--card]

--answers: for each stored answer with a known leak, the first reply is the STORED leaky answer (injected, no call), the
           targeted retry goes to the real model (1 call each) through qa/generation.answer; context = the stored chunks.
--card:    one fresh checklist of a game whose stored card had leaks (1 call), then the card foreign check on it.
Model: gemini-3.5-flash-lite (the system's answer model), no cache. Keys come from .env via the router; never printed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

MODEL = "gemini-3.5-flash-lite"
CASES = [("runs/2026-10-20_demo_final_v12", "qd_arknova_01"), ("runs/2026-10-20_demo_langfix_b", "qx_catan_start")]
CARD_GAME, CARD_KIND = "catan", "checklist"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--answers", action="store_true")
    ap.add_argument("--card", action="store_true")
    a = ap.parse_args()
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from ragrules.llm.router import LLMResponse
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import foreign, generation
    from rulesapp.qa.retrieval import RetrievedChunk
    db = Session(get_engine())
    router = make_router()
    res: dict = {"model": MODEL, "real_calls": 0, "answers": [], "card": None}

    class Inject:
        """Router proxy: the first answer call returns the stored reply, later calls go to the real router."""
        def __init__(self, first_text):
            self.first, self.done = first_text, False

        def __getattr__(self, n):
            return getattr(router, n)

        def complete(self, model, messages, mct, operation, **kw):
            if not self.done:
                self.done = True
                return LLMResponse(text=self.first, model=MODEL, provider="gemini", prompt_tokens=0, completion_tokens=0, latency_s=0.0)
            res["real_calls"] += 1
            kw["use_cache"] = False
            return router.complete(model, messages, mct, operation, **kw)

    if a.answers:
        for run, qid in CASES:
            rec = next(json.loads(x) for x in (ROOT / run / "results.jsonl").read_text(encoding="utf-8").splitlines()
                       if x.strip() and json.loads(x)["id"] == qid)
            rows = {c.id: c for c in db.scalars(select(m.Chunk).where(m.Chunk.id.in_(rec["context_chunk_ids"])))}
            chunks = [RetrievedChunk(c, rows[c].document_id, rows[c].pages, rows[c].section_path, rows[c].text, 1.0, rows[c].tokens)
                      for c in rec["context_chunk_ids"] if c in rows]
            first = json.dumps({"answer": rec["answer"], "refusal": False, "terms": [],
                                "citations": [{"doc": c["document_id"], "page": c["page"], "quote": c["quote"],
                                               "quote_translation": c.get("quote_translation")} for c in rec["citations"]]},
                               ensure_ascii=False)
            game = db.scalar(select(m.Game).where(m.Game.title == rec["game"]))
            out = generation.answer(Inject(first), rec.get("understood_as") or rec["question"], chunks, rec.get("lang") or "uk",
                                    coverage=False, game_title=rec["game"])
            res["answers"].append({"run": run, "id": qid, "before": rec["answer"], "after": out.answer, "foreign": out.foreign,
                                   "citations_before": len(rec["citations"]), "citations_after": len(out.citations),
                                   "verified_after": sum(1 for c in out.citations if c.verified)})
    if a.card:
        from rulesapp.content import checklist, quality
        game = db.scalar(select(m.Game).where(m.Game.slug == CARD_GAME))
        docs = list(db.scalars(select(m.GameDocument.document_id).where(m.GameDocument.game_id == game.id)))
        from rulesapp.ingest import indexer
        from rulesapp.qa import retrieval
        res["real_calls"] += 1
        content, g, scope = checklist.generate_checklist(db, router, game.id, [], "uk", embed=indexer.get_encoder(),
                                                         rerank=retrieval.default_rerank(), model=MODEL)
        corpus = "\n".join(db.scalars(select(m.Chunk.text).where(m.Chunk.document_id.in_(list(scope)))))
        pr = quality.text_problems("checklist", content, "uk", corpus, game.title)
        res["card"] = {"game": game.title, "model": g.model, "items": len(content.items), "problems": pr,
                       "texts": [i.text for i in content.items]}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("real calls:", res["real_calls"])


if __name__ == "__main__":
    main()
