"""Live check of the figure descriptions through the real ask path (rulesapp.qa.service.ask against the live DB / Qdrant, real
models through the router, system mode). 4 questions; answers + the chunks that entered the context are saved to
runs/2026-11-18_figdesc_live/{results.jsonl,answers.md}. The conversations it creates (client id below) are deleted at the end.

  python scripts/system_figdesc_live.py"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
OUT = ROOT / "runs" / "2026-11-18_figdesc_live"
CLIENT = "00000000-0000-4000-8000-0000f19d0001"
QUESTIONS = [
    ("ark-nova", "Чим відрізняється сторона I від сторони II в дії Build (Будівництво) в Ark Nova?"),
    ("ark-nova", "Скільки коштує вольєр на 4 клітинки і кіоск, чи можна обидва за одну дію Build?"),
    ("pandemic", "Як розставити гру Pandemic на трьох гравців?"),
    ("catan", "Що відбувається, коли випадає сімка?"),
]


def main() -> None:
    from sqlalchemy import delete, select
    from sqlalchemy.orm import Session

    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import generation, service

    OUT.mkdir(parents=True, exist_ok=True)
    router = make_router()
    used_box: list = []
    orig = generation.build_messages

    def spy(*a, **k):
        r = orig(*a, **k)
        used_box.append([c.id for c in r[1]])
        return r
    generation.build_messages = spy
    rows = []
    with Session(get_engine()) as db:
        games = {g.slug: g for g in db.scalars(select(m.Game))}
        for slug, q in QUESTIONS:
            used_box.clear()
            try:
                r = service.ask(db, router, games[slug].id, S.AskRequest(question=q), client_key=CLIENT)
                row = {"game": slug, "question": q, "answer": r.answer, "refusal": r.refusal, "model": r.model, "mode": r.mode,
                       "citations": [c.model_dump() for c in r.citations], "context_chunk_ids": used_box[-1] if used_box else None,
                       "figdesc_in_context": [i for i in (used_box[-1] if used_box else []) if ":figdesc:" in i]}
            except Exception as e:  # noqa: BLE001
                row = {"game": slug, "question": q, "error": f"{type(e).__name__}: {str(e)[:300]}"}
            rows.append(row)
            print(slug, "|", row.get("error") or f"figdesc in context: {row['figdesc_in_context']}", flush=True)
        ids = [c.id for c in db.scalars(select(m.Conversation).where(m.Conversation.client_id == CLIENT))]
        if ids:
            db.execute(delete(m.Conversation).where(m.Conversation.id.in_(ids)))
            db.commit()
    (OUT / "results.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    L = ["# Live figdesc check (2026-11-18)", ""]
    for r in rows:
        L += [f"## {r['game']}: {r['question']}", ""]
        if r.get("error"):
            L += [f"ERROR {r['error']}", ""]
            continue
        L += [f"model {r['model']}; mode {r['mode']}; figdesc in context: {r['figdesc_in_context']}", "", r["answer"], ""]
        for i, c in enumerate(r["citations"], 1):
            L.append(f"- [{i}] p.{c['page']} kind={c.get('kind')} verified={c['verified']} chunk={c['chunk_id']}: {c['quote'][:200]}")
        L.append("")
    (OUT / "answers.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
