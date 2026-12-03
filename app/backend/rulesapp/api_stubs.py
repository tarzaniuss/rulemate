"""Stub endpoints for SPEC section 9 returning fixtures (rulesapp/fixtures/*.json).

Each router is replaceable by a real implementation without touching schemas_api.py:
swap the router in ROUTERS (used by main.create_app()). The PDF is generated on the fly
(no real rules PDF is stored).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import JSONResponse

from . import schemas_api as S

FIX = Path(__file__).parent / "fixtures"


@lru_cache
def _fx(name: str) -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


catalog = APIRouter(prefix="/api", tags=["catalog"])
games = APIRouter(prefix="/api", tags=["games"])
qa = APIRouter(prefix="/api", tags=["qa"])
content = APIRouter(prefix="/api", tags=["content"])
pdf = APIRouter(prefix="/api", tags=["pdf"])
jobs = APIRouter(prefix="/api", tags=["jobs"])


@catalog.get("/catalog/search", response_model=S.CatalogSearchResponse)
def catalog_search(q: str = Query(min_length=2)):
    return {**_fx("catalog_search"), "query": q}


@games.patch("/documents/{document_id}", response_model=S.GameDocument)
def patch_document(document_id: str, body: S.DocumentPatch):
    for docs in _fx("game_card")["documents"].values():
        for d in docs:
            if d["id"] == document_id:
                return {**d, **body.model_dump(exclude_none=True, exclude={"game_id"})}
    raise HTTPException(404, "document not found")


@jobs.get("/jobs/{job_id}", response_model=S.JobStatus)
def get_job(job_id: str):
    return {**_fx("job"), "id": job_id}


@qa.post("/games/{game_id}/ask", response_model=S.AskResponse)
def ask(game_id: int, body: S.AskRequest):
    # stub rule: a question mentioning "harbor" gets the refusal-with-hint fixture
    return _fx("ask_refusal" if "harbor" in body.question.lower() else "ask_answer")


@qa.post("/messages/{message_id}/feedback", response_model=S.FeedbackResponse)
def feedback(message_id: int, body: S.FeedbackRequest):
    return {"ok": True, "message_id": message_id}


@content.get("/games/{game_id}/content/{kind}", response_model=S.ContentResponse,
             responses={202: {"model": S.ContentResponse}})
def get_content(game_id: int, kind: S.ContentKind, docs: str = "", settings: str = "", lang: str = "en"):
    # stub rule: settings=pending simulates a not-yet-generated item (202 + job_id)
    if settings == "pending":
        return JSONResponse(status_code=202, content={**_fx("content_pending"), "kind": kind, "lang": lang})
    return {**_fx(f"content_{kind}"), "lang": lang}


def _sample_pdf() -> bytes:
    import fitz
    doc = fitz.open()
    for n in range(1, 4):
        page = doc.new_page()
        page.insert_text((72, 100), f"Sample rules page {n}", fontsize=14)
        page.insert_text((72, 140), "Each player draws 5 cards.", fontsize=11)
    out = doc.tobytes()
    doc.close()
    return out


@pdf.get("/documents/{document_id}/pdf")
def get_pdf(document_id: str):
    return Response(_sample_pdf(), media_type="application/pdf")


@pdf.get("/documents/{document_id}/highlight", response_model=S.HighlightResponse)
def highlight(document_id: str, page: int = Query(ge=1), quote: str = Query(min_length=1)):
    import fitz
    doc = fitz.open(stream=_sample_pdf(), filetype="pdf")
    if page > doc.page_count:
        raise HTTPException(404, "page out of range")
    pg = doc[page - 1]
    rects = [S.Rect(x0=r.x0, y0=r.y0, x1=r.x1, y1=r.y1) for r in pg.search_for(quote)]
    return S.HighlightResponse(rects=rects, page=page, page_size=(pg.rect.width, pg.rect.height))


ROUTERS = [catalog, games, qa, content, pdf, jobs]
