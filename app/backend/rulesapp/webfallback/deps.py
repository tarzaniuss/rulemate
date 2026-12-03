"""Small dependencies shared by /ask and /ask-web (kept apart to avoid an import cycle)."""
from __future__ import annotations

from fastapi import Request

from . import limits


def get_deps_factory():
    """Override in tests (fake network). Real: Tavily + BGG + Stack Exchange + reranker."""
    from .runtime import make_deps_factory
    return make_deps_factory()


def client_id(request: Request) -> str:
    ip = request.client.host if request.client else None
    return limits.client_hash(ip, request.headers.get("user-agent"))
