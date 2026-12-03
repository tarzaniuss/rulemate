"""Real /pdf and /highlight endpoints (replace the stubs). PDFs are served from DATA_DIR/pdfs only."""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

import pymupdf as fitz
from fastapi import Depends, APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from .. import schemas_api as S
from ..config import get_settings
from ..deps import document_access
from .fitz_lock import FITZ_LOCK
from .highlight import highlight_pdf_ex

router = APIRouter(prefix="/api", tags=["pdf"])
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")


def pdf_path(document_id: str) -> Path:
    if not _SAFE_ID.match(document_id) or ".." in document_id:
        raise HTTPException(404, "document not found")
    base = (get_settings().DATA_DIR / "pdfs").resolve()
    p = (base / f"{document_id}.pdf").resolve()
    if p.parent != base or not p.is_file():
        raise HTTPException(404, "document not found")
    return p


@router.get("/documents/{document_id}/pdf", dependencies=[Depends(document_access)])
def get_pdf(document_id: str):
    # FileResponse (starlette >= 0.39) handles Range requests
    return FileResponse(pdf_path(document_id), media_type="application/pdf")


def _chunk_region(document_id: str, page: int, quote: str, chunk_id: str | None):
    """Level 3: stored chunk boxes on this page (needs chunks.bbox; silently none if absent)."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from ..db import get_engine
    from ..models import Chunk
    from .highlight import pick_chunk_region
    try:
        with Session(get_engine()) as db:
            rows = db.execute(select(Chunk.id, Chunk.text, Chunk.bbox, Chunk.pages).where(
                Chunk.document_id == document_id)).all()
    except Exception:  # no DB / column not migrated yet
        return None
    # figure descriptions are not text of the page: only the one that was cited (chunk_id) may give a region
    rows = [(i, t, bb) for i, t, bb, pgs in rows if page in (pgs or []) and (i == chunk_id or ":figdesc:" not in i)]
    return pick_chunk_region(quote, page, rows, chunk_id)


@router.get("/documents/{document_id}/highlight", dependencies=[Depends(document_access)], response_model=S.HighlightResponse)
def highlight(document_id: str, page: int = Query(ge=1), quote: str = Query(min_length=1),
              chunk_id: str | None = Query(None, description="retrieved chunk this quote came from (fallback region)")):
    if chunk_id and ":figdesc:" in chunk_id:      # a figure description: the quote is not page text, show the figure's box (no text search)
        pdf = pdf_path(document_id)
        hit = _chunk_region(document_id, page, quote, chunk_id)
        with FITZ_LOCK, fitz.open(pdf) as doc:
            size = (doc[page - 1].rect.width, doc[page - 1].rect.height) if 1 <= page <= doc.page_count else None
        if size is None:
            raise HTTPException(404, "page out of range")
        rects = hit[1] if hit and hit[0] == chunk_id else []
        return S.HighlightResponse(rects=[S.Rect(x0=a, y0=b, x1=c, y1=d) for a, b, c, d in rects], page=page, page_size=size,
                                   kind="chunk" if rects else "none", coverage=None, requested_page=page, page_corrected=False)
    with FITZ_LOCK:
        res = highlight_pdf_ex(pdf_path(document_id), page, quote)
    if res is None:
        raise HTTPException(404, "page out of range")
    rects, kind, cov, shown = res.rects, res.kind, res.coverage, page
    size = res.page_size
    if kind == "none":   # citations carry the first page of a multi-page chunk: try page+1, then page-1
        with FITZ_LOCK:
            alts = [(n, highlight_pdf_ex(pdf_path(document_id), n, quote)) for n in (page + 1, page - 1) if n >= 1]
        alts = [(n, r) for n, r in alts if r is not None and r.rects]
        ok = [(n, r) for n, r in alts if r.kind == "exact"] or              [(n, r) for n, r in sorted(alts, key=lambda a: -(a[1].coverage or 0)) if (r.coverage or 0) >= 0.6][:1]
        if ok:
            shown, r = ok[0]
            rects, kind, cov, size = r.rects, r.kind, r.coverage, r.page_size
    if kind == "none":
        hit = _chunk_region(document_id, page, quote, chunk_id)
        if hit:
            rects, kind, cov = hit[1], "chunk", None
    return S.HighlightResponse(rects=[S.Rect(x0=a, y0=b, x1=c, y1=d) for a, b, c, d in rects],
                               page=shown, page_size=size, kind=kind, coverage=cov,
                               requested_page=page, page_corrected=shown != page)


# ---------- page images (fast viewing of heavy PDFs) ----------

HEAVY_BYTES = 12 * 1024 * 1024
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_render_count = 0  # for tests: number of actual renders
# MuPDF is not thread-safe: concurrent renders of different pages crash the process (access violation)
_render_lock = threading.Lock()


def is_heavy(document_id: str) -> bool:
    try:
        return pdf_path(document_id).stat().st_size > HEAVY_BYTES
    except HTTPException:
        return False


def _lock_for(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def _render(pdf: Path, page: int, scale: float, out: Path) -> bool:
    global _render_count
    with FITZ_LOCK, fitz.open(pdf) as doc:       # MuPDF is not thread-safe: one render at a time
        if not 1 <= page <= doc.page_count:
            return False
        pix = doc[page - 1].get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        data = pix.tobytes("jpeg", jpg_quality=82)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f"{out.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)
    _render_count += 1
    return True


@router.get("/documents/{document_id}/page-image", dependencies=[Depends(document_access)])
def page_image(request: Request, document_id: str, page: int = Query(ge=1),
               scale: float = Query(1.6, ge=1.0, le=3.0)):
    pdf = pdf_path(document_id)
    scale = min(3.0, max(1.0, round(scale / 0.2) * 0.2))
    scale = round(scale, 1)
    out = get_settings().DATA_DIR / "page_cache" / document_id / f"{page}@{scale}.jpg"
    if not out.is_file():
        with _lock_for(str(out)):
            if not out.is_file() and not _render(pdf, page, scale, out):
                raise HTTPException(404, "page out of range")
    st = out.stat()
    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
    headers = {"ETag": etag, "Cache-Control": "public, max-age=604800"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(out.read_bytes(), media_type="image/jpeg", headers=headers)


THUMB_SCALE = 0.25  # ~150 px wide for a letter page: sharp at the ~70 px thumbnail on 2x screens


def _cached_jpeg(request: Request, out: Path) -> Response:
    st = out.stat()
    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
    headers = {"ETag": etag, "Cache-Control": "public, max-age=604800"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(out.read_bytes(), media_type="image/jpeg", headers=headers)


@router.get("/documents/{document_id}/page-thumb", dependencies=[Depends(document_access)])
def page_thumb(request: Request, document_id: str, page: int = Query(ge=1)):
    """A small picture of one page for the page strip in the Rules tab (rendered once, then cached)."""
    pdf = pdf_path(document_id)
    out = get_settings().DATA_DIR / "page_cache" / document_id / f"{page}@thumb.jpg"
    if not out.is_file():
        with _lock_for(str(out)):
            if not out.is_file() and not _render(pdf, page, THUMB_SCALE, out):
                raise HTTPException(404, "page out of range")
    return _cached_jpeg(request, out)
