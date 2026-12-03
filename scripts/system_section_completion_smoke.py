"""Section-completion smoke (real LLM via router, <= 6000 tokens/request): context pages, answer, `continues`.
  python scripts/system_section_completion_smoke.py [out.json]   (needs DB + Qdrant + keys in .env)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
from sqlalchemy.orm import Session
from rulesapp import schemas_api as S
from rulesapp.db import get_engine
from rulesapp.deps import make_router
from rulesapp.qa import generation, service
from ragrules.llm.router import estimate_tokens

CASES = [(12, "як почати гру?"), (1, "Як почати гру?"), (3, "як підготуватись до гри?")]
rec = {}
orig_bm, orig_ans = generation.build_messages, generation.answer
def bm(question, chunks, *a, **k):
    msgs, used = orig_bm(question, chunks, *a, **k)
    rec["offered"] = len(chunks)
    rec["context"] = [(c.id.rsplit(":", 1)[-1], c.pages, c.section_path, c.tokens) for c in used]
    rec["request_tokens_est"] = estimate_tokens(msgs) + generation.GUARD_COMPLETION
    return msgs, used
def ans(*a, **k):
    r = orig_ans(*a, **k)
    rec["parse_failed"], rec["retried"] = r.parse_failed, r.retried
    return r
generation.build_messages, generation.answer = bm, ans
router = make_router()
out = []
with Session(get_engine()) as db:
    for gid, q in CASES:
        rec.clear()
        r = service.ask(db, router, gid, S.AskRequest(question=q))
        out.append({"game": gid, "q": q, "mode": r.mode, "refusal": r.refusal, "answer": r.answer,
                    "continues": r.continues.model_dump() if r.continues else None, "tokens": r.tokens.model_dump(),
                    "model": r.model, **rec, "citations": [(c.document_id, c.page, c.verified, c.quote) for c in r.citations]})
Path(sys.argv[1] if len(sys.argv) > 1 else "section_completion_smoke.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
