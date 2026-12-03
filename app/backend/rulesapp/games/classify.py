"""classify_document: DB-aware wrapper over ragrules.corpus.doc_type (logic unchanged; SPEC 5.3).

Mapping to the DB kind:
- call error / step 1 unparseable / evidence_not_found / supports == False without correction -> unknown
- the found base is not the base of this game (when a game context `base_api_id` is given) -> other_game
- otherwise the returned type.
Errors raised by the call itself (quota, network) or a missing text layer are NOT stored as a decision:
classified_by stays NULL so the document can be classified again later; `quota=True` tells the caller to stop.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ragrules.corpus import doc_type as dt
from ragrules.llm import router as R

from .. import models as m
from ..config import get_settings
from ..ingest.pipeline import download_document

log = logging.getLogger("rulesapp.games")

MODEL = "openai/gpt-oss-120b"
EFFORT = "low"
N_PAGES = 3
MIN_TEXT_CHARS = 50


@dataclass
class Classification:
    kind: m.DocKind
    base_game: str | None = None
    base_api_id: str | None = None      # api id of the matched base game (None = not matched / standalone)
    base_title: str | None = None
    evidence_ok: bool | None = None
    evidence_quote: str | None = None
    model: str | None = None
    error: str | None = None
    quota: bool = False                 # daily limit / retries exhausted: caller should stop
    persisted: bool = False             # decision stored with classified_by
    raw: dict[str, Any] = field(default_factory=dict)


def first_pages_text(doc: m.Document, n: int = N_PAGES) -> list[str]:
    """Text layer of the first pages; downloads the PDF first when it is not stored yet."""
    import pymupdf
    path, sha, _ = download_document(doc)
    if not doc.sha256:
        doc.sha256 = sha
    from ..pdf.fitz_lock import FITZ_LOCK
    with FITZ_LOCK, pymupdf.open(str(path)) as pdf:
        return [pdf[i].get_text() for i in range(min(n, pdf.page_count))]


def _overlap(a: str | None, b: str | None) -> bool:
    na, nb = dt.norm_name(a or ""), dt.norm_name(b or "")
    return bool(na and nb and (na in nb or nb in na))


def map_kind(doc_id: str, r: dict, base_api_id: str | None = None, base_title: str | None = None) -> m.DocKind:
    """SPEC 5.3 mapping of a doc_type.classify_document result."""
    if r.get("error") or r.get("evidence_not_found") or not r.get("final_kind"):
        return m.DocKind.unknown
    chk = r.get("check") or {}
    if chk.get("supports") is False and r["final_kind"] == r.get("kind"):
        return m.DocKind.unknown
    final = m.DocKind(r["final_kind"])
    if base_api_id and doc_id != base_api_id:
        base = r.get("base_document_id")
        if final == m.DocKind.standalone:
            return m.DocKind.other_game        # a separate game, not the base of this one
        if base is not None:
            return final if base == base_api_id else m.DocKind.other_game
        # base not matched in the API: accept only when the model's name is the game's name
        return final if _overlap(r.get("base_game"), base_title) else m.DocKind.unknown
    return final


def _is_quota(e: Exception) -> bool:
    return isinstance(e, (R.DailyLimitExceeded, R._Exhausted, R.BudgetExceeded)) or (
        isinstance(e, R.TransportError) and e.status == 429)


def classify_document(session: Session, doc: m.Document, router, *, base_api_id: str | None = None,
                      base_title: str | None = None, pages: list[str] | None = None, search_fn=None,
                      known_ids=None, model: str = MODEL, effort: str | None = EFFORT,
                      cache_dir: str | Path | None = None) -> Classification:
    """Classify `doc`, store the result in `doc` (committed) and return it."""
    try:
        pages = pages if pages is not None else first_pages_text(doc)
    except Exception as e:  # noqa: BLE001  download / PDF problems are transient: nothing stored
        session.commit()
        return Classification(m.DocKind.unknown, error=f"text: {type(e).__name__}: {str(e)[:200]}")
    if sum(len(p.strip()) for p in pages) < MIN_TEXT_CHARS:
        session.commit()
        return Classification(m.DocKind.unknown, error="no text layer")   # no LLM call, nothing stored
    if search_fn is None:
        from ragrules.corpus import api as rb_api

        from ..catalog.service import api_results_cached

        def search_fn(q):
            return rb_api.parse_results({"results": api_results_cached(q)[0]})
    if known_ids is None:
        known_ids = [i for (i,) in session.query(m.Document.id).all()]
    cache_dir = cache_dir or get_settings().CACHE_DIR / "api_search"
    try:
        r = dt.classify_document({"id": doc.id, "title": doc.title}, pages, router, model,
                                 reasoning_effort=effort, search_fn=search_fn, known_ids=known_ids,
                                 cache_dir=cache_dir)
    except Exception as e:  # noqa: BLE001
        log.warning("classify %s failed: %s", doc.id, e)
        return Classification(m.DocKind.unknown, error=f"{type(e).__name__}: {str(e)[:200]}", quota=_is_quota(e))

    kind = map_kind(doc.id, r, base_api_id, base_title)
    models = (r.get("usage") or {}).get("models") or [model]
    ev = r.get("evidence") or {}
    bm = r.get("base_match") or {}
    doc.kind = kind
    doc.classified_by = "model:" + ",".join(models)
    doc.evidence_ok = bool(r.get("kind")) and not r.get("evidence_not_found", True)
    doc.evidence_quote = (ev.get("quote") or None) if r.get("kind") else None
    b = r.get("base_document_id")
    doc.base_document_id = b if b and b != doc.id and session.get(m.Document, b) is not None else None
    session.commit()
    return Classification(kind, base_game=r.get("base_game"), base_api_id=b, base_title=bm.get("title"),
                          evidence_ok=doc.evidence_ok, evidence_quote=doc.evidence_quote,
                          model=doc.classified_by, error=r.get("error"), persisted=True, raw=r)
