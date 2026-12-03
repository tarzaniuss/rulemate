from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_engines: dict[str, object] = {}


def get_engine(url: str | None = None):
    url = url or get_settings().DATABASE_URL
    if url not in _engines:
        _engines[url] = create_engine(url, pool_pre_ping=True)
    return _engines[url]


def get_session() -> Iterator[Session]:
    """FastAPI dependency."""
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as s:
        yield s
