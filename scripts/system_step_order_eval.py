"""12 gold questions (5 games, with evidence): real LLM answer through service.ask; compares citation ORDER before
(as the model wrote them) and after (document order) and checks citations against the evidence (no LLM judges).
  python scripts/system_step_order_eval.py out.json"""
import json, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
from sqlalchemy import select
from sqlalchemy.orm import Session
from ragrules.eval.evidence_check import quote_coverage
from rulesapp import models as m, schemas_api as S
from rulesapp.db import get_engine
from rulesapp.deps import make_router
from rulesapp.qa import ordering, service

PER_GAME = {"Catan": 3, "Pandemic": 3, "Carcassonne": 2, "Dominion": 2, "Wingspan": 2}
rows = [json.loads(l) for l in (ROOT / "annotations/questions/dev_uk.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
take, cnt = [], Counter()
for r in rows:
    if r["evidence"] and r["qtype"] in ("fact", "rule_exception") and cnt[r["game"]] < PER_GAME.get(r["game"], 0):
        cnt[r["game"]] += 1
        take.append(r)
rec = {}
orig = ordering.sort_citations
def sc(cits, chunks, ranks=None):
    rec["before"] = [(c.document_id, c.page) for c in cits]
    return orig(cits, chunks, ranks)
ordering.sort_citations = sc
router = make_router()
out = []
with Session(get_engine()) as db:
    for r in take:
        g = db.scalar(select(m.Game).where(m.Game.title == r["game"]))
        docs = [d for d in (r.get("scope") or []) if d != g.base_document_id]
        rec.clear()
        a = service.ask(db, router, g.id, S.AskRequest(question=r["text"], document_ids=docs))
        ev = [(e["document_id"], e["page"]) for e in r["evidence"]]
        after = [(c.document_id, c.page) for c in a.citations]
        page_hit = any(p in ev for p in after)
        text_hit = any(quote_coverage(c.quote, e["quote"]) >= 0.8 for c in a.citations for e in r["evidence"]
                       if c.document_id == e["document_id"] and len(c.quote.split()) >= 4)
        out.append({"id": r["id"], "game": r["game"], "q": r["text"], "refusal": a.refusal, "n_cit": len(after),
                    "evidence": ev, "before": rec.get("before", []), "after": after,
                    "same_set": sorted(rec.get("before", [])) == sorted(after),
                    "page_hit": page_hit, "text_hit": text_hit, "tokens": a.tokens.model_dump()})
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
for o in out:
    print(o["id"], "refusal" if o["refusal"] else "", "page_hit", o["page_hit"], "text_hit", o["text_hit"],
          "before", o["before"], "after", o["after"])
