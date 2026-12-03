"""One-off cleanup of stored overview / checklist / quiz rows: for elements whose source document is in the language of
the row, drop parentheses that only repeat the preceding word ("суді (суд)"), the same code step
(content.common.drop_echo_parens) that new generations now run. No LLM calls.

  python scripts/system_echo_parens_cleanup.py [--dry-run]"""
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
    from rulesapp.content.common import drop_echo_parens
    from rulesapp.db import get_engine

    dry = "--dry-run" in sys.argv
    with Session(get_engine()) as db:
        lang_of = {d.id: d.language for d in db.scalars(select(m.Document))}
        kinds = (m.ContentKind.overview, m.ContentKind.checklist, m.ContentKind.quiz)
        total = 0
        for r in db.scalars(select(m.Content).where(m.Content.kind.in_(kinds))):
            j = r.json or {}
            changed = 0
            for el in j.get("paragraphs") or j.get("items") or j.get("questions") or []:
                doc = el.get("document_id") or ((el.get("sources") or [{}])[0] or {}).get("document_id")
                if not doc or lang_of.get(doc) != r.lang:
                    continue
                for f in ("text", "question", "explanation"):
                    if isinstance(el.get(f), str) and (new := drop_echo_parens(el[f])) != el[f]:
                        print(f"{r.id} {r.game.slug} {r.kind.value}: {el[f][:90]!r} -> {new[:90]!r}")
                        el[f], changed = new, changed + 1
                if isinstance(el.get("options"), list):
                    new_opts = [drop_echo_parens(o) if isinstance(o, str) else o for o in el["options"]]
                    if new_opts != el["options"]:
                        print(f"{r.id} {r.game.slug} quiz options: {el['options']} -> {new_opts}")
                        el["options"], changed = new_opts, changed + 1
            if changed and not dry:
                r.json = j
                flag_modified(r, "json")
            total += changed
        if not dry:
            db.commit()
        print(f"changed fields: {total}{' (dry run)' if dry else ''}")


if __name__ == "__main__":
    main()
