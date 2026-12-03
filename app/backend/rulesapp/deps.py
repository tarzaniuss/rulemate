from __future__ import annotations

from functools import lru_cache
import uuid
from pathlib import Path

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from ragrules.llm.router import Router

from .config import REPO_ROOT, get_settings
from .db import get_session

LIMITS_SYSTEM = Path(__file__).with_name("limits_system.yaml")


def make_router() -> Router:
    s = get_settings()
    cache = s.CACHE_DIR
    transport = None
    if s.RULESAPP_LLM == "fake":
        from .fake_llm import fake_transport
        transport = fake_transport
        cache = REPO_ROOT / "cache" / "fake"   # fake answers must not pollute the real cache/usage counters
    return Router(limits_path=LIMITS_SYSTEM, cache_dir=cache, ledger_path=cache / "ledger.jsonl",
                  transport=transport, mode="system")


@lru_cache
def get_router() -> Router:
    return make_router()


def current_user(request: Request, db: Session = Depends(get_session)):
    """The signed-in user (session cookie) or None for a guest (DECISIONS 35)."""
    if not hasattr(request.state, "user"):
        from .users.service import user_by_token
        request.state.user = user_by_token(db, request.cookies.get(get_settings().SESSION_COOKIE))
    return request.state.user


def require_user(user=Depends(current_user)):
    if user is None:
        raise HTTPException(401, "sign in required")
    return user


def require_admin(user=Depends(require_user)):
    if not user.is_admin:
        raise HTTPException(403, "administrator only")
    return user


def game_access(game_id: int, db: Session = Depends(get_session), user=Depends(current_user)) -> None:
    """Dependency for /games/{game_id}/...: a private game of other users is 'not found'."""
    from . import models as m
    from .users.service import can_see
    game = db.get(m.Game, game_id)
    if game is not None and not can_see(db, user, game):
        raise HTTPException(404, "game not found")


def document_access(document_id: str, db: Session = Depends(get_session), user=Depends(current_user)) -> None:
    from .users.service import document_visible
    if not document_visible(db, user, document_id):
        raise HTTPException(404, "document not found")


def get_client_key(x_client_id: str | None = Header(None, alias="X-Client-Id",
                                                   description="Anonymous client id (uuid4, kept by the frontend)"),
                   user=Depends(current_user)) -> str | None:
    """Owner key for conversation history: "user:<id>" when signed in, else the anonymous browser id (uuid). Missing
    -> None (legacy, no owner); bad format -> 422."""
    if user is not None:
        from .users.service import owner_key
        return owner_key(user)
    return browser_key(x_client_id)


def browser_key(x_client_id: str | None) -> str | None:
    if x_client_id is None or not x_client_id.strip():
        return None
    try:
        return str(uuid.UUID(x_client_id.strip()))
    except ValueError:
        raise HTTPException(422, "X-Client-Id must be a UUID")
