from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, RequestTooLarge, TransportError, _Exhausted

from .. import schemas_api as S
from ..config import get_settings
from ..db import get_session
from ..deps import game_access, get_client_key, get_router
from ..qa.api import get_rerank
from . import limits, service
from .deps import client_id, get_deps_factory  # noqa: F401

router = APIRouter(prefix="/api", tags=["web-fallback"])
log = logging.getLogger("rulesapp")


def _disabled() -> HTTPException:
    return HTTPException(404, {"code": "web_fallback_disabled", "message": "Web fallback is switched off."})


def _detail(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def run_web(db: Session, llm, game_id: int, body: S.WebAskRequest, *, client: str, factory, rerank,
            client_key: str | None = None) -> S.WebAnswerResponse:
    """Service call with errors mapped to HTTP (used by the endpoint; auto mode catches HTTPException)."""
    try:
        return service.ask_web(db, llm, game_id, body, client=client, deps_factory=factory, rerank=rerank,
                                client_key=client_key)
    except service.GameNotFound:
        raise HTTPException(404, "game not found")
    except service.ConversationNotFound:
        raise HTTPException(404, "conversation not found")
    except service.MessageNotFound:
        raise HTTPException(404, "message not found")
    except service.BadDocuments as e:
        raise HTTPException(422, str(e))
    except service.CreditsExhausted:
        raise HTTPException(429, _detail("web_credits_exhausted",
                                         "The monthly limit of web searches is used up. The web search is available again next month."))
    except service.ClientLimit:
        raise HTTPException(429, _detail("web_client_limit", "Daily limit of web searches reached. Try again tomorrow."))
    except (service.WebUnavailable, RequestTooLarge, DailyLimitExceeded, _Exhausted, BudgetExceeded, TransportError):
        raise HTTPException(503, _detail("web_fallback_unavailable",
                                         "The web search is temporarily unavailable. Try again later."))


@router.get("/web-fallback/status", response_model=S.WebFallbackStatus)
def web_status(request: Request, db: Session = Depends(get_session)):
    return service.status(db, client_id(request))


@router.post("/games/{game_id}/ask-web", dependencies=[Depends(game_access)], response_model=S.WebAnswerResponse)
def ask_web(game_id: int, body: S.WebAskRequest, request: Request, db: Session = Depends(get_session),
            llm=Depends(get_router), factory=Depends(get_deps_factory), rerank=Depends(get_rerank),
            client_key=Depends(get_client_key)):
    if not get_settings().WEB_FALLBACK_ENABLED:
        raise _disabled()
    return run_web(db, llm, game_id, body, client=client_id(request), factory=factory, rerank=rerank,
                   client_key=client_key)
