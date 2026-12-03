"""GET /api/games/{id}/content/overview (real). Other kinds stay stubs (api_stubs.py) until S4.3+."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .. import schemas_api as S
from ..db import get_session
from ..deps import game_access
from . import service, term_marks

router = APIRouter(prefix="/api", tags=["content-real"])


@router.get("/games/{game_id}/content/overview", dependencies=[Depends(game_access)], response_model=S.ContentResponse,
            responses={202: {"model": S.ContentResponse}})
def get_overview(game_id: int, docs: str = "", settings: str = Query("", description="JSON object or empty"),
                 lang: str = service.DEFAULT_LANG, db: Session = Depends(get_session)):
    return _get("overview", game_id, docs, settings, lang, db)


@router.get("/games/{game_id}/content/checklist", dependencies=[Depends(game_access)], response_model=S.ContentResponse,
            responses={202: {"model": S.ContentResponse}})
def get_checklist(game_id: int, docs: str = "", settings: str = Query("", description="JSON object or empty; ignored for the checklist"),
                  lang: str = service.DEFAULT_LANG, db: Session = Depends(get_session)):
    return _get("checklist", game_id, docs, settings, lang, db)


@router.get("/games/{game_id}/content/quiz", dependencies=[Depends(game_access)], response_model=S.ContentResponse,
            responses={202: {"model": S.ContentResponse}})
def get_quiz(game_id: int, docs: str = "", settings: str = Query("", description="JSON object or empty"),
             lang: str = service.DEFAULT_LANG, db: Session = Depends(get_session)):
    return _get("quiz", game_id, docs, settings, lang, db)


def _get(kind: str, game_id: int, docs: str, settings: str, lang: str, db: Session):
    doc_ids = sorted({d.strip() for d in docs.split(",") if d.strip()})
    try:
        st = json.loads(settings) if settings.strip().startswith("{") else {}
    except ValueError:
        raise HTTPException(422, "settings must be a JSON object")
    try:
        key, _scope = service.resolve(db, game_id, kind, doc_ids, st, lang)
    except service.GameNotFound:
        raise HTTPException(404, "game not found")
    except service.GameNotReady:
        raise HTTPException(409, "The game is not ready yet: its rules are still being prepared.")
    except service.BadDocuments as e:
        raise HTTPException(422, str(e))
    row = service.get_cached(db, key)
    if row is not None:
        service.maybe_regen(db, game_id, row, doc_ids, st, lang, key)   # incomplete row: ONE background regeneration
        term_marks.attach(db, row, service.PROVIDERS.get("router") and (lambda: service.PROVIDERS["router"]))
        return service.to_response(row)
    job = service.find_or_create_job(db, game_id, kind, doc_ids, st, lang, key)
    body = S.ContentResponse(kind=kind, status="pending", lang=lang, job_id=job.id)
    return JSONResponse(status_code=202, content=body.model_dump())
