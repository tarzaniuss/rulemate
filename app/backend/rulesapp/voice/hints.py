"""Per-game hint for the speech recogniser: the game title and its terms (key concepts of the game model + remembered
term translations), so that Whisper writes game terms as the rules do. Built from stored data only, same for every game."""
from __future__ import annotations

from typing import Callable

from sqlalchemy.orm import Session

from .. import models as m

MAX_TOKENS = 160


def game_terms(db: Session, game: m.Game, lang: str) -> list[str]:
    """Distinct terms, the game model first (as written in the rules, then its plain Ukrainian name for uk)."""
    from ..qa import terms as qterms
    from ..understanding import store as ustore
    out: list[str] = []

    def add(t):
        t = (t or "").strip()
        if t and len(t) <= 60 and t.lower() not in {x.lower() for x in out}:
            out.append(t)
    try:
        row = ustore.best_game_model(db, game.id, game.base_document_id, ustore.LANG) if game.base_document_id else None
    except Exception:  # noqa: BLE001
        db.rollback()
        row = None
    for k in ((row.json or {}).get("game_model") or {}).get("key_concepts") or [] if row else []:
        if isinstance(k, dict):
            add(k.get("name_as_in_rules"))
            if lang == "uk":
                add(k.get("plain_ukrainian_name"))
    for orig, tr in qterms.load_memory(db, game.id, lang).items():
        add(orig)
        add(tr)
    return out


def build_hint(title: str, terms: list[str], lang: str, count: Callable[[str], int]) -> str:
    """'<title>, <term>, <term>, ...' with as many terms as fit in MAX_TOKENS (count = tokenizer length). A plain list:
    Whisper treats the prompt as preceding speech and copies a heading-like prompt ("Гра «X». Терміни:") into its
    output, a bare list it does not."""
    text = title.strip()
    for t in terms:
        cand = f"{text}, {t}" if text else t
        if count(cand + ".") > MAX_TOKENS:
            break
        text = cand
    return text + "." if text else ""
