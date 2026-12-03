"""Adds checked quote translations to quiz banks that are already stored (the quiz prompt keeps quotes in the original
language; content/quiz.translate_missing now runs for new banks, this script applies the same step to existing ones).
Only quiz rows with a difficulty level (the current banks) are touched; questions are not regenerated.

  python scripts/system_quiz_translate_backfill.py [--dry-run]"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")


def main() -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from sqlalchemy.orm.attributes import flag_modified

    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.content import quiz
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import terms

    dry = "--dry-run" in sys.argv
    router = None if dry else make_router()
    with Session(get_engine()) as db:
        rows = [r for r in db.scalars(select(m.Content).where(m.Content.kind == m.ContentKind.quiz).order_by(m.Content.id))
                if (r.json or {}).get("level")]
        for r in rows:
            content = S.QuizContent(**r.json)
            ids = {q.document_id for q in content.questions}
            same = {d.id for d in db.scalars(select(m.Document).where(m.Document.id.in_(ids))) if d.language == r.lang}
            need = sum(1 for q in content.questions if q.document_id not in same and not q.quote_translation)
            print(f"{r.id} {r.game.slug} {r.lang} {content.level}: {len(content.questions)} questions, {need} need a translation",
                  flush=True)
            if dry or not need:
                continue
            qs, ok, bad = quiz.translate_missing(router, router.model_for(quiz.ROLE), content.questions, same, r.lang,
                                                 terms.load_memory(db, r.game_id, r.lang))
            r.json = content.model_copy(update={"questions": qs}).model_dump(mode="json")
            flag_modified(r, "json")
            db.commit()
            print(f"   translated {ok}, rejected by the check {bad}", flush=True)


if __name__ == "__main__":
    main()
