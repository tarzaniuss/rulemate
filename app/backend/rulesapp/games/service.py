"""Game creation from a chosen API document and the game card (SPEC 5.1 p.2-5, section 9).

create_game: an already known document -> its game, no LLM. Otherwise classify the document (1 LLM
call chain), find the base game, search relatives by the base title (cached 24 h), pre-filter them
without LLM (normalized title/slug contains the base name, <= MAX_RELATIVES), then queue a `classify`
job (base + relatives that are not classified yet) followed by `prepare_game`.
"""
from __future__ import annotations

import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ragrules.corpus import api as rb_api
from ragrules.corpus.doc_type import norm_name, slugify

from .. import models as m
from .. import schemas_api as S
from ..bgg import service as bgg_service
from ..catalog.service import api_results_cached
from ..jobs import service as jobs
from ..understanding.public import understanding_for
from ..pdf.api import is_heavy
from .classify import classify_document
from .roles import role_for_kind

log = logging.getLogger("rulesapp.games")
MAX_RELATIVES = 10


class ApiEntryNotFound(Exception):
    pass


def clean_title(t: str) -> str:
    return re.sub(r"[\s:\-–]*\b(rule ?books?|rules)\b\s*$", "", t or "", flags=re.I).strip() or (t or "")


def lookup_entry(api_id: str) -> rb_api.GameEntry | None:
    """The API has no get-by-id: search by the id (cached 24 h) and take the exact match."""
    raw, _ = api_results_cached(api_id)
    return next((e for e in rb_api.parse_results({"results": raw}) if e.api_id == api_id), None)


def _ensure_document(db: Session, entry: rb_api.GameEntry) -> m.Document:
    doc = db.get(m.Document, entry.api_id)
    if doc is None:
        doc = m.Document(id=entry.api_id, title=entry.title, source_url=entry.pdf_url,
                         language=entry.api_language, status=m.DocStatus.new, kind=m.DocKind.unknown)
        db.add(doc)
        db.flush()
    return doc


def is_relative(base_title: str, entry: rb_api.GameEntry) -> bool:
    """LLM-free pre-filter: normalized title/slug contains the normalized base name."""
    nb = norm_name(base_title)
    return bool(nb) and (nb in norm_name(entry.title) or slugify(base_title) in entry.api_id)


def find_relatives(base_title: str) -> list[rb_api.GameEntry]:
    try:
        raw, _ = api_results_cached(base_title)
    except Exception as e:  # noqa: BLE001  API down: no relatives, the game is still created
        log.warning("relatives search failed: %s", e)
        return []
    return [e for e in rb_api.parse_results({"results": raw}) if is_relative(base_title, e)]


def _link(db: Session, game: m.Game, doc: m.Document, role: m.DocRole) -> None:
    gd = db.get(m.GameDocument, (game.id, doc.id))
    if gd is None:
        db.add(m.GameDocument(game_id=game.id, document_id=doc.id, role=role))
    else:
        gd.role = role


def _role_of(doc: m.Document, base_id: str | None) -> m.DocRole:
    if doc.id == base_id:
        return m.DocRole.base
    if not doc.classified_by:
        return m.DocRole.unknown
    return role_for_kind(doc.kind, is_base=doc.id == base_id)


def _job_for_existing(db: Session, game: m.Game, lang: str = "uk") -> str:
    last = db.scalars(select(m.Job).where(m.Job.game_id == game.id, m.Job.type == m.JobType.prepare_game)
                      .order_by(m.Job.created_at.desc())).first()
    if last is not None and last.status != m.JobState.failed:
        return last.id
    return jobs.create_job(db, "prepare_game", game.id, {"lang": lang}).id


def _existing_game(db: Session, doc_id: str) -> m.Game | None:
    return db.scalars(select(m.Game).join(m.GameDocument, m.GameDocument.game_id == m.Game.id)
                      .where(m.GameDocument.document_id == doc_id).order_by(m.Game.id)).first()


def create_game(db: Session, router, api_id: str, lang: str = "uk") -> tuple[int, str]:
    doc = db.get(m.Document, api_id)
    if doc is not None:
        g = _existing_game(db, api_id)
        if g is not None:  # remembered forever: no LLM
            return g.id, _job_for_existing(db, g, lang)
    if doc is None:
        entry = lookup_entry(api_id)
        if entry is None:
            raise ApiEntryNotFound(api_id)
        doc = _ensure_document(db, entry)
        db.commit()

    res = classify_document(db, doc, router)
    base_id: str | None
    if res.kind == m.DocKind.standalone:
        base_id, base_title = doc.id, clean_title(doc.title)
    elif res.base_api_id and res.kind != m.DocKind.unknown:
        base_entry = lookup_entry(res.base_api_id) if db.get(m.Document, res.base_api_id) is None else None
        base_doc = db.get(m.Document, res.base_api_id) or (_ensure_document(db, base_entry) if base_entry else None)
        base_id = base_doc.id if base_doc else None
        base_title = clean_title(base_doc.title if base_doc else (res.base_title or res.base_game or doc.title))
    elif res.kind == m.DocKind.unknown:
        base_id, base_title = None, clean_title(doc.title)
    else:
        base_id, base_title = None, clean_title(res.base_game or doc.title)

    if base_id is None:  # unknown / error / base not found: the document the user created the game from is the base
        base_id = doc.id
    slug = slugify(base_title) or slugify(doc.id) or "game"
    game = (db.scalars(select(m.Game).where(m.Game.base_document_id == base_id)).first() if base_id else None) \
        or db.scalars(select(m.Game).where(m.Game.slug == slug)).first()
    if game is not None:  # the base game is known: just add this document
        if game.base_document_id is None:
            game.base_document_id = doc.id
        _link(db, game, doc, _role_of(doc, game.base_document_id))
        db.commit()
        cls = [doc.id] if not doc.classified_by else []
        if cls:
            jobs.create_job(db, "classify", game.id, {"document_ids": cls, "base_document_id": game.base_document_id,
                                                      "base_title": game.title})
        job = jobs.create_job(db, "prepare_game", game.id, {"document_ids": [doc.id], "lang": lang})
        return game.id, job.id

    game = m.Game(slug=slug, title=base_title, status=m.GameStatus.preparing, base_document_id=base_id)
    db.add(game)
    db.flush()
    members: list[m.Document] = []
    base_doc = db.get(m.Document, base_id) if base_id else None
    if base_doc is not None:
        members.append(base_doc)
    if doc not in members:
        members.append(doc)
    if base_id:  # relatives only when the base is known (otherwise the name is a guess)
        n = 0
        for e in find_relatives(base_title):
            if n >= MAX_RELATIVES:
                break
            if e.api_id in {d.id for d in members}:
                continue
            rel = db.get(m.Document, e.api_id)
            if rel is not None and rel.kind == m.DocKind.other_game:
                continue
            members.append(rel or _ensure_document(db, e))
            n += 1
    for d in members:
        _link(db, game, d, _role_of(d, base_id))
    db.commit()
    pending = [d.id for d in members if not d.classified_by]
    if pending:
        jobs.create_job(db, "classify", game.id, {"document_ids": pending, "base_document_id": base_id,
                                                  "base_title": base_title})
    job = jobs.create_job(db, "prepare_game", game.id, {"lang": lang})
    return game.id, job.id


# ---------- card ----------

def _gdoc(d: m.Document, role: m.DocRole) -> S.GameDocument:
    return S.GameDocument(
        id=d.id, title=d.title, kind=d.kind.value, role=role.value, language=d.language, pages=d.pages,
        status=d.status.value, classified_by=d.classified_by, evidence_ok=d.evidence_ok,
        evidence_quote=d.evidence_quote, base_document_id=d.base_document_id,
        heavy=is_heavy(d.id), ocr=bool(d.is_scan and d.status == m.DocStatus.ready))


def build_card(db: Session, game: m.Game, user=None) -> S.GameCard:
    from . import covers
    groups: dict[str, list[S.GameDocument]] = {k: [] for k in S.DocumentGroups.model_fields}
    rows = db.execute(select(m.Document, m.GameDocument.role)
                      .join(m.GameDocument, m.GameDocument.document_id == m.Document.id)
                      .where(m.GameDocument.game_id == game.id, m.Document.kind != m.DocKind.other_game)
                      .order_by(m.Document.title, m.Document.id)).all()
    for d, role in rows:
        groups[role.value].append(_gdoc(d, role))
    job = db.scalars(select(m.Job).where(m.Job.game_id == game.id,
                                         m.Job.status.in_([m.JobState.queued, m.JobState.running]))
                     .order_by(m.Job.created_at.desc())).first()
    profile = S.GameProfile.model_validate(game.profile_json) if game.profile_json else None
    classify_job = db.scalars(select(m.Job.id).where(m.Job.game_id == game.id, m.Job.type == m.JobType.classify,
                                                     m.Job.status.in_([m.JobState.queued, m.JobState.running]))).first()
    unclassified = any(not d.classified_by and d.status != "unsupported_scan"
                       for ds in groups.values() for d in ds)
    return S.GameCard(classification_pending=classify_job is not None or unclassified, id=game.id, slug=game.slug, title=game.title, status=game.status.value,
                      is_public=game.is_public,
                      job_id=job.id if job else None, documents=S.DocumentGroups(**groups), profile=profile,
                      players=profile.players if profile else None,
                      ask_ready=game.status == m.GameStatus.ready,
                      understanding=understanding_for(db, [game])[game.id],
                      can_edit=covers.can_edit(db, user, game),
                      **covers.apply(bgg_service.facts_for(db, [game.id]).get(game.id, {}), game, covers.is_custom(game)))
