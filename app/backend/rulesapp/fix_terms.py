"""Data fix for the term memory in messages.answer_json["terms"] (`python -m rulesapp.fix_terms [--apply]`).
Dry-run by default (prints what would change); --apply writes. Idempotent.
Per entry: adds the missing `lang` (old records: messages.lang, else script guess). Removes entries that fail the
language/meaning check: Ukrainian translation with Latin letters or without Cyrillic; Cyrillic translation tagged with a Latin-script language; translation == original.
Per (game, lang, original) with several different translations: the most frequent stays, the rest are removed
(a tie keeps the newest)."""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from . import models as m
from .db import get_engine
from .qa.terms import _entry_lang

_LAT = re.compile(r"[A-Za-z]")
_CYR = re.compile(r"[Ѐ-ӿ]")


def bad_reason(t: dict, lang: str) -> str | None:
    tr, o = str(t.get("translation") or ""), str(t.get("original") or "")
    if not tr or not o:
        return "empty field"
    if tr.strip().lower() == o.strip().lower():
        return "translation equals original"
    if lang != "uk" and _CYR.search(tr) and lang in ("en", "pl", "de", "fr", "es", "it"):
        return f"Cyrillic translation tagged as {lang}"
    if lang == "uk":
        if _LAT.search(tr):
            return "Latin letters in Ukrainian translation"
        if not _CYR.search(tr):
            return "no Cyrillic in Ukrainian translation"
    return None


def plan(db: Session) -> tuple[list[str], dict[int, list]]:
    """(log lines, {message id: new terms list}) for messages that change."""
    log: list[str] = []
    new: dict[int, list] = {}
    games = db.scalars(select(m.Game.id).order_by(m.Game.id)).all()
    for gid in games:
        rows = db.execute(select(m.Message.id, m.Message.answer_json, m.Message.lang)
                          .join(m.Conversation, m.Conversation.id == m.Message.conversation_id)
                          .where(m.Conversation.game_id == gid, m.Message.role == m.MessageRole.assistant)
                          .order_by(m.Message.id)).all()
        kept: dict[int, list] = {}
        cnt: Counter = Counter()
        newest: dict[tuple, int] = {}
        for mid, aj, ml in rows:
            for t in (aj or {}).get("terms") or []:
                if not isinstance(t, dict):
                    continue
                lang = _entry_lang(t, ml)
                why = bad_reason(t, lang)
                if why:
                    log.append(f"game {gid} msg {mid}: remove {t.get('original')!r} -> {t.get('translation')!r} ({why})")
                    continue
                kept.setdefault(mid, []).append({**t, "lang": lang})
                key = (lang, t["original"], t["translation"])
                cnt[key] += 1
                newest[key] = mid
        best: dict[tuple, tuple] = {}
        for (lang, o, tr), n in cnt.items():
            cur = best.get((lang, o))
            if cur is None or (n, newest[(lang, o, tr)]) > (cur[0], newest[(lang, o, cur[1])]):
                best[(lang, o)] = (n, tr)
        for mid, aj, ml in rows:
            if not (aj or {}).get("terms"):
                continue
            final = []
            for t in kept.get(mid, []):
                if best[(t["lang"], t["original"])][1] != t["translation"]:
                    log.append(f"game {gid} msg {mid}: remove {t['original']!r} -> {t['translation']!r} "
                               f"(other translation {best[(t['lang'], t['original'])][1]!r} is more frequent)")
                    continue
                final.append(t)
            if final != aj["terms"]:
                new[mid] = final
                n_lang = sum(1 for t in aj["terms"] if isinstance(t, dict) and not t.get("lang"))
                if n_lang:
                    log.append(f"game {gid} msg {mid}: lang added on {n_lang} entries")
    return log, new


def apply(db: Session, new: dict[int, list]) -> None:
    for mid, terms in new.items():
        msg = db.get(m.Message, mid)
        msg.answer_json = {**msg.answer_json, "terms": terms}
        flag_modified(msg, "answer_json")
    db.commit()


def main(argv: list[str] | None = None) -> None:
    do_apply = "--apply" in (sys.argv[1:] if argv is None else argv)
    with Session(get_engine()) as db:
        log, new = plan(db)
        print("\n".join(log) if log else "nothing to change")
        print(f"{len(new)} message(s) {'updated' if do_apply else 'would change (dry-run; use --apply)'}")
        if do_apply and new:
            apply(db, new)


if __name__ == "__main__":
    main()
