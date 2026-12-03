from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, RequestTooLarge, TransportError, _Exhausted

from .. import schemas_api as S
from ..config import get_settings
from ..db import get_session
from ..deps import game_access, get_client_key, get_router
from ..webfallback.deps import client_id, get_deps_factory
from . import service

router = APIRouter(prefix="/api", tags=["qa"])

log = logging.getLogger("rulesapp")
_UNAVAILABLE = (DailyLimitExceeded, _Exhausted, BudgetExceeded, TransportError)


def get_embed():
    """Override in tests; None -> retrieval default (bge-m3)."""
    return None


def get_rerank():
    return None


def get_qdrant():
    return None


@router.post("/games/{game_id}/ask", dependencies=[Depends(game_access)], response_model=S.AskResponse)
def ask(game_id: int, body: S.AskRequest, request: Request, db: Session = Depends(get_session),
        llm=Depends(get_router), embed=Depends(get_embed), rerank=Depends(get_rerank), qdrant=Depends(get_qdrant),
        factory=Depends(get_deps_factory), client_key=Depends(get_client_key)):
    try:
        resp = service.ask(db, llm, game_id, body, embed=embed, rerank=rerank, qdrant=qdrant, client_key=client_key)
        return _with_web_fallback(resp, body, request, db, llm, game_id, rerank, factory, client_key)
    except service.GameNotFound:
        raise HTTPException(404, "game not found")
    except service.ConversationNotFound:
        raise HTTPException(404, "conversation not found")
    except service.GameNotReady:
        raise HTTPException(409, "The game is not ready yet: its rules are still being prepared. Try again later.")
    except service.NotIndexed:
        raise HTTPException(409, "The rules are still being indexed. Try again in a minute.")
    except service.BadDocuments as e:
        raise HTTPException(422, str(e))
    except RequestTooLarge as e:
        raise HTTPException(422, f"question is too long: {e}")
    except _UNAVAILABLE:
        raise HTTPException(503, "All answer models are temporarily unavailable (limits reached). Try again later.")


def _with_web_fallback(resp: S.AskResponse, body: S.AskRequest, request: Request, db: Session, llm, game_id: int,
                       rerank, factory, client_key=None):
    """Switch OFF (default): the response is exactly the old one (the two new keys are absent from the JSON).
    ON + refusal: mode=button -> web_fallback_available=true; mode=auto -> the web answer is added as `web`."""
    s = get_settings()
    extra = {"web", "web_fallback_available"}
    if s.WEB_FALLBACK_ENABLED and resp.refusal:
        resp.web_fallback_available = True
        if s.WEB_FALLBACK_MODE == "auto":
            from ..webfallback import api as wapi
            try:
                resp.web = wapi.run_web(
                    db, llm, game_id,
                    S.WebAskRequest(question=resp.understood_as or body.question, document_ids=body.document_ids,
                                    conversation_id=resp.conversation_id, message_id=resp.message_id),
                    client=client_id(request), factory=factory, rerank=rerank, client_key=client_key)
            except HTTPException as e:       # limits / unavailable: the refusal stays, the button stays available
                log.info("auto web fallback skipped: %s", e.detail)
    if resp.web is not None:
        extra.discard("web")
    if resp.web_fallback_available is not None:
        extra.discard("web_fallback_available")
    return JSONResponse(resp.model_dump(mode="json", exclude=extra))


@router.post("/messages/{message_id}/followups", response_model=S.FollowupsResponse)
def followups(message_id: int, db: Session = Depends(get_session), llm=Depends(get_router)):
    """Follow-up question chips for an answer (one small call on the first request, stored afterwards)."""
    from . import followups as fu
    qs = fu.suggest(db, llm, message_id)
    if qs is None:
        raise HTTPException(404, "message not found")
    return {"message_id": message_id, "questions": qs}


@router.post("/messages/{message_id}/feedback", response_model=S.FeedbackResponse)
def feedback(message_id: int, body: S.FeedbackRequest, db: Session = Depends(get_session)):
    try:
        service.add_feedback(db, message_id, body.value, body.comment)
    except service.MessageNotFound:
        raise HTTPException(404, "message not found")
    return {"ok": True, "message_id": message_id}
