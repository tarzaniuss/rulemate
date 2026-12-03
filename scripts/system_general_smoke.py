"""Smoke: 3 general questions on Catan (game id 1), real LLM through the router. Prints answers + the context fragments.
  python scripts/system_general_smoke.py   (needs DB + Qdrant + keys in .env; writes nothing to git)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
from sqlalchemy.orm import Session
from rulesapp import schemas_api as S
from rulesapp.db import get_engine
from rulesapp.deps import make_router
from rulesapp.qa import generation, service

QS = ["Розкажи про цю гру", "Яка мета гри?", "Для скількох гравців?"]
orig = generation.answer
ctx = {}
def spy(router, q, chunks, lang, settings=None):
    msgs, used = generation.build_messages(q, chunks, lang, settings)
    ctx["used"] = [(c.pages[0], c.section_path, c.tokens) for c in used]
    ctx["est"] = __import__("ragrules.llm.router", fromlist=["x"]).estimate_tokens(msgs) + generation.GUARD_COMPLETION
    return orig(router, q, chunks, lang, settings)
generation.answer = spy
router = make_router()
out = []
with Session(get_engine()) as db:
    conv = None
    for q in QS:
        r = service.ask(db, router, 1, S.AskRequest(question=q, conversation_id=conv))
        conv = r.conversation_id
        out.append({"q": q, "mode": r.mode, "understood_as": r.understood_as, "refusal": r.refusal, "answer": r.answer,
                    "citations": [c.model_dump() for c in r.citations], "tokens": r.tokens.model_dump(),
                    "est_request_plus_completion": ctx["est"], "context": ctx["used"], "model": r.model})
print(json.dumps(out, ensure_ascii=False, indent=1))
