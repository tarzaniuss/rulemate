"""Documents named in the question (no LLM): "Що додає Pandemic: On the Brink?" searches that expansion even if the
user did not select it. Match = the distinctive part of Document.title (title without the game title and generic words
such as Rulebook / Expansion / the / and) appears as a whole-word sequence in the question, case-insensitive; '&' = 'and'."""
from __future__ import annotations

import re
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from . import retrieval

GENERIC = {"rulebook", "rulebooks", "rules", "rule", "book", "expansion", "expansions", "the", "a", "an", "and", "of",
           "game", "games", "edition", "manual", "guide", "english", "ukrainian", "version", "base", "board", "pdf",
           "правила", "гра", "гри"}
MIN_CHARS = 4


def _words(s: str | None) -> list[str]:
    return re.findall(r"\w+", (s or "").lower().replace("&", " and "), re.U)


def distinctive(title: str, game_title: str | None) -> list[str]:
    drop = GENERIC | set(_words(game_title))
    words = [w for w in _words(title) if w not in drop]
    named = [w for w in words if not w.isdigit()]      # "Expansion 3": the edition number is not part of the name
    return named or words


def _contains(hay: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(hay[i:i + n] == needle for i in range(len(hay) - n + 1))


def find_named(db: Session, game_id: int, question: str, document_ids: Sequence[str] = ()) -> list[m.Document]:
    """Documents of this game that are not in the search scope but are named in `question`."""
    game = db.get(m.Game, game_id)
    if game is None:
        return []
    in_scope = set(retrieval.scope_for(db, game_id, document_ids))
    q = [w for w in _words(question) if w not in GENERIC]
    out = []
    rows = db.execute(select(m.Document).join(m.GameDocument, m.GameDocument.document_id == m.Document.id)
                      .where(m.GameDocument.game_id == game_id).order_by(m.Document.id)).scalars()
    for d in rows:
        if d.id in in_scope or d.id == game.base_document_id:
            continue
        if d.kind == m.DocKind.other_game or d.status in (m.DocStatus.failed, m.DocStatus.unsupported_scan):
            continue
        key = distinctive(d.title, game.title)
        if len("".join(key)) >= MIN_CHARS and _contains(q, key):
            out.append(d)
    return out
