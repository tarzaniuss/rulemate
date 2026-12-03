"""Game library: list, upload of a user PDF, delete of custom games (SPEC sections 5, 9).

A game is "custom" when its base document has source_url == "local:upload" (no extra DB column, so no
migration: the marker is already needed by ingest, which must not download such files).
"""
from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ragrules.corpus.doc_type import slugify

from .. import models as m
from .. import schemas_api as S
from ..ingest.pipeline import LOCAL_PREFIX, pdf_path
from ..bgg import service as bgg_service
from ..jobs import service as jobs
from ..understanding.public import understanding_for
from .service import _job_for_existing

log = logging.getLogger("rulesapp.games")
LOCAL_UPLOAD = LOCAL_PREFIX + "upload"
MAX_BYTES = 100 * 1024 * 1024


class UploadError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def clean_filename_title(filename: str | None) -> str:
    stem = re.sub(r"\.pdf$", "", (filename or "").replace("\\", "/").split("/")[-1], flags=re.I)
    t = re.sub(r"[\s_]+|(?<=\w)-(?=\w)", " ", stem).strip(" .-")
    return t[:300] or "Uploaded game"


def is_custom(game: m.Game) -> bool:
    return game.base_document is not None and game.base_document.source_url == LOCAL_UPLOAD


def list_games(db: Session, visible=None, user=None) -> list[S.GameListItem]:
    """`visible`: SQL condition on m.Game (users.service.visible_filter); None = every game. `user`: for can_edit."""
    from . import covers
    docs = (select(m.GameDocument.game_id.label("gid"), func.count().label("n"),
                   func.coalesce(func.sum(m.Document.pages), 0).label("pages"))
            .join(m.Document, m.Document.id == m.GameDocument.document_id)
            .where(m.Document.kind != m.DocKind.other_game).group_by(m.GameDocument.game_id).subquery())
    rows = db.execute(
        select(m.Game, docs.c.n, docs.c.pages, m.Document.source_url)
        .outerjoin(docs, docs.c.gid == m.Game.id)
        .outerjoin(m.Document, m.Document.id == m.Game.base_document_id)
        .where(visible if visible is not None else m.Game.id.isnot(None))
        .order_by(case((m.Game.status == m.GameStatus.ready, 0), else_=1), func.lower(m.Game.title), m.Game.id)).all()
    facts = bgg_service.facts_for(db, [g.id for g, *_ in rows])
    und = understanding_for(db, [g for g, *_ in rows])
    mine = set()
    if user is not None and not user.is_admin:
        mine = set(db.scalars(select(m.UserGame.game_id).where(m.UserGame.user_id == user.id)))

    def editable(g, custom):
        return user is not None and (user.is_admin or (not g.is_public and custom and g.id in mine))
    return [S.GameListItem(**covers.apply(facts.get(g.id, {}), g, src == LOCAL_UPLOAD), understanding=und.get(g.id),
                           game_id=g.id, slug=g.slug, title=g.title, status=g.status.value, is_public=g.is_public,
                           documents_count=int(n or 0), pages_total=int(pages or 0), created_at=g.created_at,
                           is_custom=src == LOCAL_UPLOAD, can_edit=editable(g, src == LOCAL_UPLOAD))
            for g, n, pages, src in rows]


def _read_limited(f: BinaryIO) -> bytes:
    buf = bytearray()
    while True:
        part = f.read(1 << 20)
        if not part:
            break
        buf += part
        if len(buf) > MAX_BYTES:
            raise UploadError(413, f"file is larger than {MAX_BYTES // (1 << 20)} MB")
    return bytes(buf)


def _first_page_language(path: Path) -> str | None:
    try:
        import pymupdf
        from ..pdf.fitz_lock import FITZ_LOCK
        from ragrules.corpus.inspect import detect_language
        with FITZ_LOCK, pymupdf.open(str(path)) as pdf:
            text = pdf[0].get_text() if pdf.page_count else ""
        lang = detect_language(text)
        return None if lang == "unknown" else lang
    except Exception:  # noqa: BLE001
        return None


def upload_game(db: Session, filename: str | None, stream: BinaryIO, title: str | None, lang: str = "uk") -> tuple[int, str]:
    if not (filename or "").lower().endswith(".pdf"):
        raise UploadError(400, "only .pdf files are accepted")
    data = _read_limited(stream)
    if not data:
        raise UploadError(400, "the file is empty")
    if data[:5] != b"%PDF-":
        raise UploadError(400, "the file is not a PDF (bad header)")
    sha = hashlib.sha256(data).hexdigest()
    dup = db.scalars(select(m.Document).where(m.Document.sha256 == sha, m.Document.source_url == LOCAL_UPLOAD)).first()
    if dup is not None:
        g = db.scalars(select(m.Game).join(m.GameDocument, m.GameDocument.game_id == m.Game.id)
                       .where(m.GameDocument.document_id == dup.id).order_by(m.Game.id)).first()
        if g is not None:
            return g.id, _job_for_existing(db, g, lang)
    title = (title or "").strip()[:300] or clean_filename_title(filename)
    slug = slugify(title) or "game"
    doc_id = f"{slug[:50]}-{sha[:8]}"
    path = pdf_path(doc_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    pages = 0
    try:
        import pymupdf
        from ..pdf.fitz_lock import FITZ_LOCK
        with FITZ_LOCK, pymupdf.open(str(path)) as pdf:
            pages = pdf.page_count
    except Exception:  # noqa: BLE001
        pages = 0
    if pages < 1:  # (unlink after the file is closed: Windows)
        path.unlink(missing_ok=True)
        raise UploadError(400, "the PDF cannot be opened or has no pages")
    if db.scalars(select(m.Game.id).where(m.Game.slug == slug)).first() is not None:
        slug = f"{slug}-{sha[:8]}"
    doc = db.get(m.Document, doc_id)
    if doc is None:
        doc = m.Document(id=doc_id, title=title, kind=m.DocKind.standalone, source_url=LOCAL_UPLOAD, sha256=sha,
                         language=_first_page_language(path), status=m.DocStatus.new, classified_by="user")
        db.add(doc)
        db.flush()
    game = m.Game(slug=slug, title=title, status=m.GameStatus.preparing, base_document_id=doc_id)
    db.add(game)
    db.flush()
    db.add(m.GameDocument(game_id=game.id, document_id=doc_id, role=m.DocRole.base))
    db.commit()
    return game.id, jobs.create_job(db, "prepare_game", game.id, {"lang": lang}).id


def _delete_qdrant_points(doc_ids: list[str]) -> None:
    from qdrant_client import models
    from ..ingest import indexer
    client = indexer.get_client()
    for c in client.get_collections().collections:
        if not c.name.startswith(indexer.COLLECTION_PREFIX):
            continue
        for d in doc_ids:
            client.delete(c.name, points_selector=models.FilterSelector(filter=models.Filter(must=[
                models.FieldCondition(key="document_id", match=models.MatchValue(value=d))])))


def delete_custom_game(db: Session, game: m.Game) -> None:
    """DB rows (cascade), Qdrant points and PDF files. Caller checks is_custom. Qdrant errors propagate
    before anything is deleted."""
    own = [d for d in game.documents if d.source_url == LOCAL_UPLOAD
           and len(db.scalars(select(m.GameDocument.game_id).where(m.GameDocument.document_id == d.id)).all()) == 1]
    ids = [d.id for d in own]
    gid = game.id
    if ids:
        _delete_qdrant_points(ids)
    game.base_document_id = None
    db.flush()
    db.delete(game)
    for d in own:
        db.delete(d)
    db.commit()
    for i in ids:
        pdf_path(i).unlink(missing_ok=True)
    from .covers import delete_files
    delete_files(gid)
