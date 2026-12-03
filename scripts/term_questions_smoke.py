"""Real-LLM smoke for term questions (Gemini via router, system mode). Writes reports/system/term_questions_smoke.md.
Run: conda run -n rag python scripts/term_questions_smoke.py   (needs DB + Qdrant + .env; deletes its own conversations)"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from rulesapp import models as m  # noqa: E402
from rulesapp import schemas_api as S  # noqa: E402
from rulesapp.db import get_engine  # noqa: E402
from rulesapp.deps import make_router  # noqa: E402
from rulesapp.qa import retrieval, service, terms  # noqa: E402

CASES = [  # (game slug, [questions asked in ONE conversation])
    ("ark-nova", ["що таке маркер привабливості"]),
    ("ark-nova", ["коли гра закінчується", "що таке маркер привабливості"]),
    ("game-of-thrones-hbo", ["що таке жетон влади"]),
    ("catan", ["що таке розбійник"]),
    ("wingspan", ["що таке яйце-бонус"]),
]
out, conv_ids = ["# Term questions smoke (real Gemini)", "",
                 f"Date: {time.strftime('%Y-%m-%d')}. Script: scripts/term_questions_smoke.py. "
                 "'before' = plain dense retrieval of the same question (2500-token budget), 'after' = what the "
                 "term mode actually sent to the model.", ""], []
cap = {}
orig_multi, orig_plain = retrieval.retrieve_multi, retrieval.retrieve


def spy_multi(*a, **k):
    r = orig_multi(*a, **k)
    cap["after"] = r
    cap["queries"] = a[4]
    return r


def spy_plain(*a, **k):
    r = orig_plain(*a, **k)
    cap["after"] = r
    return r


retrieval.retrieve_multi, retrieval.retrieve = spy_multi, spy_plain
router = make_router()
with Session(get_engine(), expire_on_commit=False) as db:
    for slug, qs in CASES:
        g = db.scalar(select(m.Game).where(m.Game.slug == slug))
        conv = None
        out.append(f"## {g.title}: " + " -> ".join(f"\"{q}\"" for q in qs))
        for q in qs:
            cap.clear()
            before = orig_plain(db, g.id, [], q, mode="dense", budget_tokens=2500)
            req = S.AskRequest(question=q, conversation_id=conv)
            t0 = time.perf_counter()
            r = service.ask(db, router, g.id, req)
            wall = time.perf_counter() - t0
            conv = r.conversation_id
            if conv not in conv_ids:
                conv_ids.append(conv)
            aft = cap.get("after")
            msg = db.get(m.Message, r.message_id)
            pg = lambda res: sorted({p for c in res.chunks for p in c.pages})  # noqa: E731
            out += [f"### Q: {q}", f"- mode: {r.mode}; refusal: {r.refusal}; model: {r.model}; "
                    f"time: {wall:.1f}s (retrieval {r.timings.retrieval_s}s, generation {r.timings.generation_s}s); "
                    f"tokens: {r.tokens.prompt}+{r.tokens.completion}",
                    f"- fragments before: {len(before.chunks)} (pages {pg(before)}); after: "
                    f"{len(aft.chunks) if aft else '?'} (pages {pg(aft) if aft else '?'})",
                    f"- search queries: {cap.get('queries')}", f"- terms saved: {msg.answer_json.get('terms')}",
                    "- answer:", "", "> " + r.answer.replace("\n", "\n> "), "",
                    "- citations: " + "; ".join(f"p.{c.page} ({'ok' if c.verified else c.verified})" for c in r.citations), ""]
            print(slug, q, r.mode, r.refusal, round(wall, 1), flush=True)
    for cid in conv_ids:                       # leave no smoke conversations in the dev DB
        c = db.get(m.Conversation, cid)
        if c:
            db.delete(c)
    db.commit()
Path("reports/system/term_questions_smoke.md").write_text("\n".join(out), encoding="utf-8")
