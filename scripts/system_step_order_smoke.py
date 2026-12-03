"""Step-order smoke (real LLM via router, <= 6000 tokens/request): context order + citation order for sequence questions.
  python scripts/system_step_order_smoke.py [out.json]   (needs DB + Qdrant + keys in .env; nothing is written to git)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
from sqlalchemy.orm import Session
from rulesapp import schemas_api as S
from rulesapp.db import get_engine
from rulesapp.deps import make_router
from rulesapp.qa import generation, ordering, service

CASES = [(12, "Як почати гру?"), (1, "Як почати гру?"), (3, "Як підготуватись до гри?")]
if len(sys.argv) > 2:
    CASES = [CASES[int(i)] for i in sys.argv[2].split(',')]
rec = {}
orig_bm, orig_sc = generation.build_messages, ordering.sort_citations
def bm(question, chunks, *a, **k):
    msgs, used = orig_bm(question, chunks, *a, **k)
    rec["rank_order"] = [(c.document_id, min(c.pages), c.id.rsplit(":", 1)[-1]) for c in chunks]
    rec["context"] = [(c.document_id, min(c.pages), c.id.rsplit(":", 1)[-1]) for c in used]
    return msgs, used
def sc(cits, chunks, ranks=None):
    rec["model_order"] = [(c.document_id, c.page, c.quote[:60]) for c in cits]
    return orig_sc(cits, chunks, ranks)
generation.build_messages, ordering.sort_citations = bm, sc
router = make_router()
out = []
with Session(get_engine()) as db:
    for gid, q in CASES:
        rec.clear()
        r = service.ask(db, router, gid, S.AskRequest(question=q))
        out.append({"game": gid, "q": q, "mode": r.mode, "refusal": r.refusal, "answer": r.answer, "tokens": r.tokens.model_dump(),
                    "model": r.model, **rec, "citations": [(c.document_id, c.page, c.verified, c.quote) for c in r.citations]})
Path(sys.argv[1] if len(sys.argv) > 1 else "step_order_smoke.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
