"""/api/auth/* (register, login, logout, me) and /api/me/state (settings, quiz results, chosen expansions)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request, Response
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from ..config import get_settings
from ..db import get_session
from ..deps import browser_key, current_user, require_admin, require_user
from . import service

router = APIRouter(prefix="/api", tags=["auth"])


def _me(u: m.User) -> S.Me:
    return S.Me(id=u.id, email=u.email, name=u.name, is_admin=u.is_admin)


def _set_cookie(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(s.SESSION_COOKIE, token, max_age=s.SESSION_DAYS * 86400, httponly=True, samesite="lax",
                    secure=s.SESSION_COOKIE_SECURE, path="/")


def _fail(e: service.AuthError):
    raise HTTPException(e.status, e.code) from None


@router.post("/auth/register", response_model=S.Me)
def register(body: S.RegisterRequest, response: Response, db: Session = Depends(get_session),
             x_client_id: str | None = Header(None, alias="X-Client-Id")):
    try:
        u = service.register(db, body.email, body.password, body.name)
    except service.AuthError as e:
        _fail(e)
    _set_cookie(response, service.start_session(db, u, browser_key(x_client_id)))
    return _me(u)


@router.post("/auth/login", response_model=S.Me)
def login(body: S.LoginRequest, response: Response, db: Session = Depends(get_session),
          x_client_id: str | None = Header(None, alias="X-Client-Id")):
    try:
        u = service.authenticate(db, body.email, body.password)
    except service.AuthError as e:
        _fail(e)
    _set_cookie(response, service.start_session(db, u, browser_key(x_client_id)))
    return _me(u)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_session)):
    s = get_settings()
    service.end_session(db, request.cookies.get(s.SESSION_COOKIE))
    resp = Response(status_code=204)
    resp.delete_cookie(s.SESSION_COOKIE, path="/")
    return resp


@router.get("/auth/me", response_model=S.Me | None)
def me(user=Depends(current_user)):
    return _me(user) if user is not None else None


@router.patch("/me", response_model=S.Me)
def update_me(body: S.ProfileUpdate, db: Session = Depends(get_session), user=Depends(require_user)):
    try:
        return _me(service.rename(db, user, body.name))
    except service.AuthError as e:
        _fail(e)


@router.post("/me/password", response_model=S.Me)
def change_password(body: S.PasswordChange, response: Response, db: Session = Depends(get_session),
                    user=Depends(require_user)):
    """Other browsers are signed out; this one gets a new session."""
    try:
        service.change_password(db, user, body.current, body.new)
    except service.AuthError as e:
        _fail(e)
    _set_cookie(response, service.start_session(db, user))
    return _me(user)


@router.get("/me/state", response_model=dict[str, Any])
def get_state(db: Session = Depends(get_session), user=Depends(require_user)):
    return service.get_state(db, user)


@router.put("/me/state/{key}", status_code=204)
def put_state(key: str, value: Any = Body(...), db: Session = Depends(get_session), user=Depends(require_user)):
    try:
        service.put_state(db, user, key, value)
    except service.AuthError as e:
        _fail(e)
    return Response(status_code=204)


@router.post("/games/{game_id}/publish", response_model=S.GameListItemVisibility)
def publish(game_id: int, body: S.PublishRequest, db: Session = Depends(get_session), user=Depends(require_admin)):
    """Administrator: move a game into the common library (or back to private)."""
    g = db.get(m.Game, game_id)
    if g is None:
        raise HTTPException(404, "game not found")
    g.is_public = body.public
    db.commit()
    return S.GameListItemVisibility(game_id=g.id, is_public=g.is_public)
