"""Term notes (i) for content cards and the read-path cleanup of stored content (DECISIONS 48).

1. `clean`: every served overview / checklist / quiz goes through `common.drop_foreign_parens` (no LLM). Rows made
   before the parentheses rule (DECISIONS 47) are still served - e.g. a newer generation failed the quality gate and
   the key serves the previous complete row (`service._alias_previous`) - so the cleanup cannot live only in the
   generators.
2. `attach`: overview paragraphs and checklist items get the same (i) notes as chat answers (qa/term_notes.build, no
   LLM): the game's remembered term translations, game-model key concepts and the rulebook's dictionary entries.
   Built once per row and stored in its json (`term_notes_v`); the rule sentences of documents in another language
   are translated by ONE batched call per row (as in chat), in the background, so opening the tab never waits for it.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.attributes import flag_modified

from .. import models as m
from .. import schemas_api as S
from .common import drop_foreign_parens

NOTES_VERSION = "tn1"
KINDS = ("overview", "checklist")
TRANSLATE_ASYNC = True          # tests run the translation inline
log = logging.getLogger("rulesapp")


def _units(kind: str, data: dict) -> list[dict]:
    """The text units of a card that carry marks: overview paragraphs, checklist items."""
    return list((data or {}).get("paragraphs" if kind == "overview" else "items") or [])


def clean(kind: str, data: dict) -> dict:
    """A copy of the stored json without original-language words in parentheses (idempotent)."""
    data = dict(data or {})
    if kind == "overview":
        data["paragraphs"] = [{**p, "text": drop_foreign_parens(p.get("text") or ""),
                               "heading": drop_foreign_parens(p["heading"]) if p.get("heading") else p.get("heading")}
                              for p in data.get("paragraphs") or []]
    elif kind == "checklist":
        data["items"] = [{**it, "text": drop_foreign_parens(it.get("text") or "")} for it in data.get("items") or []]
    elif kind == "quiz":
        qs = []
        for q in data.get("questions") or []:
            q = dict(q)
            q["question"] = drop_foreign_parens(q.get("question") or "")
            if q.get("explanation"):
                q["explanation"] = drop_foreign_parens(q["explanation"])
            q["options"] = [drop_foreign_parens(o) for o in q.get("options") or []]
            qs.append(q)
        data["questions"] = qs
    return data


def _pages(u: dict) -> list[tuple[str, int]]:
    if u.get("sources"):
        return [(s["document_id"], s["page"]) for s in u["sources"] if s.get("document_id") and s.get("page")]
    return [(u["document_id"], u["page"])] if u.get("document_id") and u.get("page") else []


def build_notes(db: Session, row: m.Content, data: dict) -> list[list[dict]]:
    """Notes per unit (offsets into the unit's `text`); one mark per term in the whole card (its first occurrence)."""
    from ..qa import service as qa_service
    from ..qa import term_notes, terms
    game = db.get(m.Game, row.game_id)
    units = _units(row.kind.value, data)
    if game is None or not units:
        return [[] for _ in units]
    docs = {d for u in units for d, _ in _pages(u)}
    if not docs and not game.base_document_id:
        return [[] for _ in units]
    all_docs = docs | ({game.base_document_id} if game.base_document_id else set())
    methods = set(db.scalars(select(m.Chunk.method).where(m.Chunk.document_id.in_(all_docs),
                                                          m.Chunk.method != "figdesc").distinct()))
    concepts, more, entries = qa_service.note_sources(db, game, docs, methods)
    memory = terms.load_memory(db, game.id, row.lang)
    out, seen = [], set()
    for u in units:
        text = u.get("text") or ""
        # remembered translations of this game that the unit uses (the generator's own `terms` in chat answers)
        used = [{"original": o, "translation": tr} for o, tr in memory.items() if term_notes.find_anchor(text, tr)]
        pages = _pages(u)
        chunks = []
        if pages and methods:
            for d, p in pages:
                chunks += [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == d,
                                                                       m.Chunk.method.in_(methods)))
                           if p in (c.pages or [])]
        notes = term_notes.build(text, used, chunks, {c.id for c in chunks}, concepts, more, entries, row.lang)
        keep = []
        for n in notes:
            k = term_notes._norm(n["original"])
            if k in seen:
                continue
            seen.add(k)
            keep.append(n)
        out.append(keep)
    return out


def attach(db: Session, row: m.Content, router_factory=None) -> None:
    """Make sure the row carries cleaned text and term notes of NOTES_VERSION (stored once; no LLM here)."""
    kind = row.kind.value
    if kind not in KINDS or (row.json or {}).get("term_notes_v") == NOTES_VERSION:
        return
    from ..config import get_settings
    if not get_settings().TERM_NOTES:
        return
    try:
        data = clean(kind, row.json)
        per_unit = build_notes(db, row, data)
        for u, notes in zip(_units(kind, data), per_unit):
            u["term_notes"] = notes
        data["term_notes_v"] = NOTES_VERSION
        data["term_notes_translated"] = not any(n.get("sentence") for ns in per_unit for n in ns)
        row.json = data
        flag_modified(row, "json")
        db.commit()
    except Exception:  # noqa: BLE001 - never break serving the content
        db.rollback()
        log.exception("content term notes failed")
        return
    if not row.json.get("term_notes_translated"):
        if TRANSLATE_ASYNC:
            threading.Thread(target=_translate_bg, args=(db.get_bind(), row.id, router_factory), daemon=True).start()
        else:
            translate(db, row, router_factory)


def _translate_bg(bind, row_id: int, router_factory) -> None:
    try:
        with sessionmaker(bind=bind, expire_on_commit=False)() as db:
            row = db.get(m.Content, row_id)
            if row is not None:
                translate(db, row, router_factory)
    except Exception:  # noqa: BLE001
        log.exception("content term notes translation failed")


def translate(db: Session, row: m.Content, router_factory=None) -> None:
    """One batched call: translations of the notes' rule sentences from documents in another language (the chat's
    `_translate_notes`: the same code check as quote translations). Tried once per row; a failure leaves originals."""
    from ..qa import service as qa_service
    from ..qa import terms
    kind = row.kind.value
    data = dict(row.json or {})
    if data.get("term_notes_translated"):
        return
    units = _units(kind, data)
    notes = [S.TermNote(**n) for u in units for n in u.get("term_notes") or []]
    try:
        if router_factory is None:
            from ..deps import get_router
            router_factory = get_router
        qa_service._translate_notes(db, notes, row.lang, router_factory(), terms.load_memory(db, row.game_id, row.lang))
    except Exception:  # noqa: BLE001
        log.exception("content term notes translation failed")
    it = iter(notes)
    for u in units:
        u["term_notes"] = [next(it).model_dump() for _ in u.get("term_notes") or []]
    data["term_notes_translated"] = True
    row.json = data
    flag_modified(row, "json")
    db.commit()


def response_json(kind: str, data: Any) -> dict:
    """What the API serves for a stored row: cleaned text (rows of any age). A row with notes was cleaned when they
    were built: it is served as stored, so the notes' offsets stay valid."""
    if kind in KINDS and (data or {}).get("term_notes_v"):
        return data
    return clean(kind, data)
