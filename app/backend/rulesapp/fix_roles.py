"""Data fix: games without a base document get one (`python -m rulesapp.fix_roles`). Idempotent.
A game with no document of role=base: base = games.base_document_id if linked, else the first usable
document (not other_game / failed / scan) by id. Sets game_documents.role=base and games.base_document_id."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .db import get_engine


def fix(db: Session) -> list[str]:
    log: list[str] = []
    for game in db.scalars(select(m.Game).order_by(m.Game.id)):
        rows = db.execute(select(m.GameDocument, m.Document).join(m.Document, m.Document.id == m.GameDocument.document_id)
                          .where(m.GameDocument.game_id == game.id).order_by(m.Document.id)).all()
        bases = [gd for gd, _ in rows if gd.role == m.DocRole.base]
        if bases:
            if game.base_document_id is None:
                game.base_document_id = bases[0].document_id
                log.append(f"game {game.id}: base_document_id set to {game.base_document_id}")
            continue
        usable = [(gd, d) for gd, d in rows if d.kind != m.DocKind.other_game
                  and d.status not in (m.DocStatus.failed, m.DocStatus.unsupported_scan)]
        pick = next((x for x in usable if x[0].document_id == game.base_document_id), usable[0] if usable else None)
        if pick is None:
            log.append(f"game {game.id}: no usable document, skipped")
            continue
        pick[0].role = m.DocRole.base
        game.base_document_id = pick[0].document_id
        log.append(f"game {game.id} ({game.slug}): document {pick[0].document_id} -> role base")
    db.commit()
    return log


def main() -> None:
    with Session(get_engine()) as db:
        log = fix(db)
    print("\n".join(log) if log else "nothing to change")


if __name__ == "__main__":
    main()
