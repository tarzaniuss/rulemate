"""Users, sessions, game visibility and per-user state (DECISIONS 35)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .. import models as m
from ..config import get_settings
from .security import hash_password, new_token, token_hash, verify_password

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8
STATE_KEY = re.compile(r"^(settings|quiz:\d+|selected:\d+)$")
MAX_STATE_BYTES = 64_000


class AuthError(ValueError):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


def owner_key(user: m.User) -> str:
    """Conversations of a signed-in user are stored under this key (`conversations.client_id`)."""
    return f"user:{user.id}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def register(db: Session, email: str, password: str, name: str | None = None) -> m.User:
    email = (email or "").strip().lower()
    if not EMAIL.match(email) or len(email) > 254:
        raise AuthError(422, "bad_email")
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(422, "short_password")
    if db.scalars(select(m.User).where(m.User.email == email)).first() is not None:
        raise AuthError(409, "email_taken")
    name = " ".join((name or "").split())[:80] or email.split("@")[0][:80]
    u = m.User(email=email, name=name, password_hash=hash_password(password))
    db.add(u)
    db.commit()
    return u


def authenticate(db: Session, email: str, password: str) -> m.User:
    u = db.scalars(select(m.User).where(m.User.email == (email or "").strip().lower())).first()
    if u is None or not verify_password(password or "", u.password_hash):
        raise AuthError(401, "bad_credentials")
    return u


def start_session(db: Session, user: m.User, client_key: str | None = None) -> str:
    """New session token (the cookie value). The browser's guest conversations move into the account."""
    token = new_token()
    db.add(m.UserSession(token_hash=token_hash(token), user_id=user.id,
                         expires_at=_now() + timedelta(days=get_settings().SESSION_DAYS)))
    if client_key and not client_key.startswith("user:"):
        db.execute(update(m.Conversation).where(m.Conversation.client_id == client_key)
                   .values(client_id=owner_key(user)))
    db.commit()
    return token


def end_session(db: Session, token: str | None) -> None:
    if token:
        s = db.get(m.UserSession, token_hash(token))
        if s is not None:
            db.delete(s)
            db.commit()


def user_by_token(db: Session, token: str | None) -> m.User | None:
    if not token:
        return None
    s = db.get(m.UserSession, token_hash(token))
    if s is None:
        return None
    exp = s.expires_at if s.expires_at.tzinfo else s.expires_at.replace(tzinfo=timezone.utc)
    if exp < _now():
        db.delete(s)
        db.commit()
        return None
    return s.user


def set_password(db: Session, user: m.User, password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(422, "short_password")
    user.password_hash = hash_password(password)
    db.execute(m.UserSession.__table__.delete().where(m.UserSession.user_id == user.id))   # sign out everywhere
    db.commit()


def rename(db: Session, user: m.User, name: str) -> m.User:
    name = " ".join((name or "").split())[:80]
    if not name:
        raise AuthError(422, "empty_name")
    user.name = name
    db.commit()
    return user


def change_password(db: Session, user: m.User, current: str, new: str) -> None:
    """The user's own change: the current password is checked; every session ends (the caller starts a fresh one here)."""
    if not verify_password(current or "", user.password_hash):
        raise AuthError(403, "wrong_password")
    set_password(db, user, new)


# ---------------------------------------------------------------- games
def visible_filter(user: m.User | None):
    """SQL condition on m.Game: public, or on this user's shelf (an administrator sees every game)."""
    if user is None:
        return m.Game.is_public.is_(True)
    if user.is_admin:
        return m.Game.id.isnot(None)
    mine = select(m.UserGame.game_id).where(m.UserGame.user_id == user.id)
    return or_(m.Game.is_public.is_(True), m.Game.id.in_(mine))


def can_see(db: Session, user: m.User | None, game: m.Game) -> bool:
    if game.is_public or (user is not None and user.is_admin):
        return True
    return on_shelf(db, user, game.id)


def on_shelf(db: Session, user: m.User | None, game_id: int) -> bool:
    return user is not None and db.get(m.UserGame, (user.id, game_id)) is not None


def add_to_shelf(db: Session, user: m.User, game: m.Game, *, new: bool) -> None:
    """A game the user added: a new game becomes private; an existing private game gets this user too (the
    preparation is shared, the shelf is not); a public game needs nothing."""
    if new:
        game.is_public = False
    if not game.is_public and db.get(m.UserGame, (user.id, game.id)) is None:
        db.add(m.UserGame(user_id=user.id, game_id=game.id))
    db.commit()


def document_visible(db: Session, user: m.User | None, document_id: str) -> bool:
    """A document is visible when it belongs to a visible game (or to no game at all)."""
    gids = list(db.scalars(select(m.GameDocument.game_id).where(m.GameDocument.document_id == document_id)))
    if not gids:
        return True
    return db.scalars(select(m.Game.id).where(m.Game.id.in_(gids), visible_filter(user))).first() is not None


# ---------------------------------------------------------------- per-user state
def get_state(db: Session, user: m.User) -> dict:
    return {r.key: r.json for r in db.scalars(select(m.UserState).where(m.UserState.user_id == user.id))}


def put_state(db: Session, user: m.User, key: str, value) -> None:
    import json
    if not STATE_KEY.match(key):
        raise AuthError(422, "bad_key")
    if len(json.dumps(value)) > MAX_STATE_BYTES:
        raise AuthError(413, "too_large")
    row = db.get(m.UserState, (user.id, key))
    if row is None:
        db.add(m.UserState(user_id=user.id, key=key, json=value))
    else:
        row.json = value
        row.updated_at = _now()
    db.commit()
