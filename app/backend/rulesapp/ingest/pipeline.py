"""Stages 1-3 of `prepare_game`: PDF download (sha256), scan check, pymupdf_layout parse, chunking -> `chunks`.

Idempotent: a re-run with the same PDF (sha256) and method that already has chunks does nothing heavy.
Network goes through `fetch_pdf` (monkeypatch-able). Stage 4 (embeddings + Qdrant) is in `indexer.py`.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import yaml
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from ..config import REPO_ROOT, get_settings
from ..db import get_engine
from ..models import Chunk, DocKind, Document, DocStatus, Game, GameDocument, GameStatus

if TYPE_CHECKING:
    from ..jobs.worker import JobContext

log = logging.getLogger("rulesapp.ingest")

DEFAULT_METHOD = "structural"
SCAN_MIN_CHARS = 50       # same rule as ragrules.corpus.inspect.inspect_pdf
SCAN_PAGE_SHARE = 0.5
PARSER = "pymupdf_layout"
LOCAL_PREFIX = "local:"


def default_method() -> str:
    """Chunking method from experiments/p8_selected.yaml (`chunking:`), fallback `structural`."""
    try:
        d = yaml.safe_load((REPO_ROOT / "experiments" / "p8_selected.yaml").read_text(encoding="utf-8"))
        return str(d.get("chunking") or DEFAULT_METHOD)
    except Exception:  # noqa: BLE001
        return DEFAULT_METHOD


def fetch_pdf(url: str) -> bytes:
    """Network access point (mock in tests)."""
    from ragrules.corpus.api import request_with_retry
    r = request_with_retry(url)
    r.raise_for_status()
    return r.content


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def pdf_path(doc_id: str) -> Path:
    return get_settings().DATA_DIR / "pdfs" / f"{doc_id}.pdf"


def download_document(doc: Document) -> tuple[Path, str, bool]:
    """Ensure DATA_DIR/pdfs/<id>.pdf exists; returns (path, sha256, downloaded).
    An existing file is kept when its sha matches doc.sha256 (or when there is no source_url)."""
    path = pdf_path(doc.id)
    if (doc.source_url or "").startswith(LOCAL_PREFIX):  # user upload: the file is already in place, never fetched
        if not path.exists():
            raise ValueError(f"{doc.id}: uploaded PDF is missing on disk")
        return path, sha256_file(path), False
    if path.exists():
        sha = sha256_file(path)
        if (doc.sha256 and sha == doc.sha256) or not doc.source_url:
            return path, sha, False
    if not doc.source_url:
        raise ValueError(f"{doc.id}: no source_url and no local PDF")
    content = fetch_pdf(doc.source_url)
    if content[:5] != b"%PDF-":
        raise ValueError(f"{doc.id}: response is not a PDF")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(content)
    tmp.replace(path)
    return path, sha256_file(path), True


def check_text_layer(path: Path) -> tuple[int, bool]:
    """(pages, is_scan): scan = more than 50% of pages with < 50 chars of text."""
    import pymupdf
    from ..pdf.fitz_lock import FITZ_LOCK
    with FITZ_LOCK, pymupdf.open(str(path)) as pdf:
        n = pdf.page_count
        low = sum(1 for p in pdf if len(p.get_text().strip()) < SCAN_MIN_CHARS)
    return n, n > 0 and low / n > SCAN_PAGE_SHARE


def parse_blocks_and_chunk(path: Path, doc_id: str, method: str):
    """(chunks, blocks) from the pilot parser + chunker."""
    from ragrules.chunking import chunk_document
    from ragrules.parsing.base import get_parser, normalize_order
    blocks = normalize_order(get_parser(PARSER).parse(path, doc_id))
    return chunk_document(blocks, method), blocks


def parse_and_chunk(path: Path, doc_id: str, method: str):
    return parse_blocks_and_chunk(path, doc_id, method)[0]


def chunk_bboxes(chunks, blocks) -> dict[str, dict[str, list[list[float]]]]:
    """chunk id -> {"<page>": [[x0,y0,x1,y1], ...]}: the member blocks' boxes per page (PDF points).
    A block split over several chunks contributes its whole box to each (coarse but never wrong)."""
    by_id = {b.id: b for b in blocks}
    out: dict[str, dict[str, list[list[float]]]] = {}
    for c in chunks:
        d: dict[str, list[list[float]]] = {}
        for bid in c.block_ids:
            b = by_id.get(bid)
            if b is not None:
                d.setdefault(str(b.page), []).append([round(float(v), 2) for v in b.bbox])
        out[c.id] = d
    return out


def ingest_document(session: Session, doc_id: str, method: str | None = None, on_step=None) -> dict:
    """Stages 1-3 for one document. Returns {"status", "chunks", "downloaded", "skipped"}.
    `on_step(name)` is told when the next stage starts ("ocr", "parse"): the preparation screen ticks them off."""
    step = on_step or (lambda _name: None)
    from ragrules.chunking.structural import est_tokens
    method = method or default_method()
    doc = session.get(Document, doc_id)
    if doc is None:
        raise KeyError(f"document {doc_id!r} not found")
    doc.status = DocStatus.preparing
    session.commit()
    try:
        old_sha = doc.sha256
        path, sha, downloaded = download_document(doc)
        step("parse")
        n_pages, is_scan = check_text_layer(path)
        scan_copy = path.with_name(f"{doc_id}.scan.pdf")       # kept original of a recognised scan
        if is_scan:
            from . import ocr
            if ocr.available():
                step("ocr")
                if not scan_copy.exists():
                    scan_copy.write_bytes(path.read_bytes())
                ocr.ocr_pdf(scan_copy, path)
                sha = sha256_file(path)
                n_pages, is_scan = check_text_layer(path)
                if not is_scan and not doc.language:
                    doc.language = _text_language(path)
        recognised = not is_scan and scan_copy.exists()
        doc.sha256, doc.pages, doc.is_scan = sha, n_pages, is_scan or recognised   # is_scan + ready = recognised text
        if is_scan:
            doc.status = DocStatus.unsupported_scan
            session.execute(delete(Chunk).where(Chunk.document_id == doc_id))
            session.commit()
            return {"status": "unsupported_scan", "chunks": 0, "downloaded": downloaded, "skipped": False}
        have = session.scalar(select(func.count()).select_from(Chunk).where(
            Chunk.document_id == doc_id, Chunk.method == method)) or 0
        if have and old_sha == sha:  # same PDF, chunks already there
            session.commit()
            return {"status": "preparing", "chunks": have, "downloaded": downloaded, "skipped": True}
        chunks, blocks = parse_blocks_and_chunk(path, doc_id, method)
        boxes = chunk_bboxes(chunks, blocks)
        session.execute(delete(Chunk).where(Chunk.document_id == doc_id, Chunk.method.in_((method, "figdesc"))))  # new parse: old figure regions are stale
        session.add_all([
            Chunk(id=c.id, document_id=doc_id, method=method, pages=list(c.pages),
                  section_path=" > ".join(c.section_path) or None, text=c.text, tokens=est_tokens(c.text),
                  bbox=boxes.get(c.id) or None)
            for c in chunks])
        session.commit()
        return {"status": "preparing", "chunks": len(chunks), "downloaded": downloaded, "skipped": False}
    except Exception:
        session.rollback()
        doc = session.get(Document, doc_id)
        doc.status = DocStatus.failed
        session.commit()
        raise


def prepare_game_documents(session: Session, game_id: int) -> list[str]:
    """Documents of the game to ingest (other_game ones are skipped)."""
    return list(session.scalars(
        select(Document.id).join(GameDocument, GameDocument.document_id == Document.id)
        .where(GameDocument.game_id == game_id, Document.kind != DocKind.other_game).order_by(Document.id)))


def set_game_status(session: Session, game_id: int | None, status: GameStatus | None = None) -> None:
    """status=None -> recompute: ready when all prepared documents are ready/unsupported_scan, failed if any failed."""
    if not game_id:
        return
    game = session.get(Game, game_id)
    if game is None:
        return
    if status is None:
        ids = prepare_game_documents(session, game_id)
        sts = [session.get(Document, i).status for i in ids]
        if any(x == DocStatus.failed for x in sts):
            status = GameStatus.failed
        elif all(x in (DocStatus.ready, DocStatus.unsupported_scan) for x in sts):
            status = GameStatus.ready
        else:
            status = GameStatus.preparing
    game.status = status
    session.commit()


class IndexIncomplete(RuntimeError):
    """Qdrant holds a different number of points for the document than the DB has chunks."""


def verify_indexed(session: Session, doc_id: str, method: str, client=None, collection: str | None = None) -> int:
    """Exact point count in Qdrant for the document must equal its chunks in the DB; returns the count."""
    from qdrant_client import models
    from . import indexer
    want = session.scalar(select(func.count()).select_from(Chunk).where(
        Chunk.document_id == doc_id, Chunk.method == method)) or 0
    client = client or indexer.get_client()
    name = collection or indexer.collection_name(method)
    got = 0
    if client.collection_exists(name):
        got = client.count(name, count_filter=models.Filter(
            must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=doc_id))],
            must_not=[models.FieldCondition(key="kind", match=models.MatchValue(value="figure"))]), exact=True).count
    if got != want:
        raise IndexIncomplete(f"{doc_id}: {got} points in Qdrant, {want} chunks in DB")
    return want


def index_stage(session: Session, doc_id: str, method: str) -> dict:
    """Stage 4: embeddings + Qdrant; document -> ready only when Qdrant count == DB chunks, failed otherwise."""
    from .indexer import index_document
    try:
        res = index_document(session, doc_id, method)
        verify_indexed(session, doc_id, method)
    except Exception:
        session.rollback()
        session.get(Document, doc_id).status = DocStatus.failed
        session.commit()
        raise
    session.get(Document, doc_id).status = DocStatus.ready
    session.commit()
    return res


def prepare_game_handler(ctx: JobContext) -> None:
    """Worker handler for job type `prepare_game` (stages 1-4).
    Params: {"method": str?, "document_ids": [str]?}; default = all documents of ctx.game_id."""
    method = ctx.params.get("method") or default_method()
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    with factory() as db:
        ids = ctx.params.get("document_ids") or (prepare_game_documents(db, ctx.game_id) if ctx.game_id else [])
        set_game_status(db, ctx.game_id, GameStatus.preparing)
    if not ids:
        ctx.report(100, "no documents")
        with factory() as db:
            set_game_status(db, ctx.game_id)
        return
    try:
        for i, doc_id in enumerate(ids):
            n = f"({i + 1}/{len(ids)})"
            ctx.report(int(100 * i / len(ids)), f"download {doc_id} {n}")

            def on_step(name: str, i=i, doc_id=doc_id, n=n) -> None:
                ctx.report(int(100 * (i + 0.2) / len(ids)), f"{name} {doc_id} {n}")

            with factory() as db:
                res = ingest_document(db, doc_id, method, on_step=on_step)
            log.info("ingest %s: %s", doc_id, res)
            if res["status"] != "unsupported_scan":
                ctx.report(int(100 * (i + 0.6) / len(ids)), f"index {doc_id} ({i + 1}/{len(ids)})")
                with factory() as db:
                    log.info("index %s: %s", doc_id, index_stage(db, doc_id, method))
    except Exception:
        with factory() as db:
            set_game_status(db, ctx.game_id, GameStatus.failed)
        raise
    with factory() as db:
        set_game_status(db, ctx.game_id)
        _classify_recognised(db, ctx.game_id, ids)
        _fail_if_only_scans(db, ctx.game_id, ids)
    ctx.report(100, "ingest done")
    _prewarm_content(factory, ctx.game_id, ctx.params.get("lang") or "uk")
    _queue_understanding(factory, ctx.game_id)
    _bgg_stage(factory, ctx.game_id)
    _figdesc_stage(factory, ids, ctx)


def _text_language(path: Path) -> str | None:
    """Language of the first pages' text (for recognised scans: an uploaded scan has none)."""
    import pymupdf
    from ragrules.corpus.inspect import detect_language
    from ..pdf.fitz_lock import FITZ_LOCK
    with FITZ_LOCK, pymupdf.open(str(path)) as pdf:
        text = " ".join(pdf[i].get_text() for i in range(min(3, pdf.page_count)))
    lang = detect_language(text)
    return None if lang == "unknown" else lang


def _figdesc_stage(factory, ids: list[str], ctx) -> None:
    """Figure descriptions after the game is ready (their quota / errors never fail the preparation; figdesc/pipeline.py)."""
    if not get_settings().FIGDESC_INGEST:
        return
    from ..figdesc.pipeline import figdesc_stage
    for doc_id in ids:
        ctx.report(100, f"figure descriptions {doc_id}")
        figdesc_stage(factory, doc_id)


def _classify_recognised(db: Session, game_id: int | None, ids: list[str]) -> None:
    """A scan gets its text only here (OCR), so a classification attempted before found no text and stored nothing:
    classify the recognised, still unclassified documents now."""
    if not game_id:
        return
    todo = [i for i in ids if (d := db.get(Document, i)) is not None and d.status == DocStatus.ready
            and d.is_scan and not d.classified_by]
    game = db.get(Game, game_id)
    if todo and game is not None:
        from ..jobs import service as jobs
        jobs.create_job(db, "classify", game_id, {"document_ids": todo, "base_document_id": game.base_document_id,
                                                  "base_title": game.title})


def requeue_unrecognised_scans(db: Session) -> list[str]:
    """Scans marked unsupported before OCR was available (no kept `<id>.scan.pdf` = never recognised): queue their
    preparation again, one job per game. Nothing happens when OCR is not installed. Returns the created job ids."""
    from . import ocr
    if not ocr.available():
        return []
    from ..jobs import service as jobs
    from ..models import Job, JobState, JobType
    by_game: dict[int, list[str]] = {}
    rows = db.execute(select(Document.id, GameDocument.game_id).join(GameDocument, GameDocument.document_id == Document.id)
                      .where(Document.status == DocStatus.unsupported_scan, Document.kind != DocKind.other_game)
                      .order_by(Document.id)).all()
    for doc_id, game_id in rows:
        if not pdf_path(doc_id).with_name(f"{doc_id}.scan.pdf").exists():
            by_game.setdefault(game_id, []).append(doc_id)
    out = []
    for game_id, doc_ids in by_game.items():
        busy = db.scalars(select(Job.id).where(Job.game_id == game_id, Job.type == JobType.prepare_game,
                                               Job.status.in_([JobState.queued, JobState.running]))).first()
        if busy is None:
            out.append(jobs.create_job(db, "prepare_game", game_id, {"document_ids": doc_ids}).id)
            log.info("OCR retry for game %s: %s", game_id, doc_ids)
    return out


def _fail_if_only_scans(db: Session, game_id: int | None, ids: list[str]) -> None:
    """A user-uploaded PDF without a text layer: the game cannot be used, say why (job error)."""
    docs = [db.get(Document, i) for i in ids]
    scans = [d for d in docs if d.status == DocStatus.unsupported_scan and (d.source_url or "").startswith(LOCAL_PREFIX)]
    if scans and not any(d.status == DocStatus.ready for d in docs):
        set_game_status(db, game_id, GameStatus.failed)
        raise RuntimeError("unsupported_scan: the PDF has no text layer (looks scanned) and it could not be recognised")


def _queue_understanding(factory, game_id: int | None) -> None:
    """Queue the understanding job (contextual chunks + game model) once the game is ready; never fails the prepare job."""
    if not game_id or not get_settings().UNDERSTANDING_AUTO:
        return
    try:
        from ..understanding import service as understanding
        with factory() as db:
            log.info("understanding job for game %s: %s", game_id, understanding.enqueue(db, game_id))
    except Exception:  # noqa: BLE001
        log.exception("understanding job could not be queued for game %s", game_id)


def _default_bgg_fetcher():
    from ..bgg.client import BggFetcher
    return BggFetcher(token=get_settings().BGG_API_TOKEN)


def _bgg_stage(factory, game_id: int | None, fetcher_factory=_default_bgg_fetcher, embed=None) -> None:
    """Match the ready game with BoardGameGeek (cover + reference facts, game_external auto/review). Skipped without a
    token or with BGG_AUTO_MATCH off; confirmed/rejected rows stay as they are (bgg/service.match_game). Network errors,
    the daily request budget etc. are only logged: the preparation and the game status are never affected."""
    s = get_settings()
    if not game_id or not s.BGG_AUTO_MATCH or not s.BGG_API_TOKEN:
        return
    try:
        from ..bgg import service as bgg
        with factory() as db:
            game = db.get(Game, game_id)
            if game is None or game.status != GameStatus.ready:
                return
            row = bgg.match_game(db, game, fetcher_factory(), embed=embed)
            log.info("BGG match for game %s: %s bgg_id=%s", game_id, row.status, row.bgg_id)
    except Exception:  # noqa: BLE001
        log.exception("BGG match failed for game %s (preparation not affected)", game_id)


def _prewarm_content(factory, game_id: int | None, lang: str = "uk") -> None:
    """Queue background content generation once the game is ready (never fails the prepare job)."""
    if not game_id or not get_settings().CONTENT_PREWARM:
        return
    try:
        from ..content.service import enqueue_prewarm
        with factory() as db:
            game = db.get(Game, game_id)
            if game is not None and game.status == GameStatus.ready:
                log.info("content prewarm for game %s: %s", game_id, enqueue_prewarm(db, game_id, langs=(lang,)))
    except Exception:  # noqa: BLE001
        log.exception("content prewarm failed for game %s", game_id)
