"""Catalog search: our DB games + rule-book.org results (cached 24 h in files).

Cache: JSON files in `<CACHE_DIR>/catalog_search/<sha1(normalized q)>.json` (simplest option, no
migration). Entry = {"ts": epoch seconds, "results": [{id,name,link,language}, ...]}; TTL 24 h.
Network goes through `fetch_api` (module-level, easy to monkeypatch in tests).

Rules:
- games: DB games whose normalized title/slug or any document title contains the normalized query.
  Ordered ready first, then preparing/new/failed, then by title.
- api_results: API documents. Status: the game's status if the document is linked to a game (game_id set),
  else the document's own status when known (preparing/failed/ready) else `new`. `new` documents get
  prepare_estimate_min = PREPARE_ESTIMATE_MIN (SPEC 5.2: fast stage <= 2 min for a typical game).
- dedup: an API document that belongs to a game already listed in `games` is not repeated.
- if the API is unreachable, `api_results` is empty (games still returned); failure is not cached.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ragrules.corpus import api as rb_api
from ragrules.textnorm import normalize

from .. import models as m
from .. import schemas_api as S
from ..config import get_settings

log = logging.getLogger(__name__)
CACHE_TTL_S = 24 * 3600
PREPARE_ESTIMATE_MIN = 2.0
_RANK = {"ready": 0, "preparing": 1, "new": 2, "failed": 3}


def fetch_api(q: str) -> list[dict]:
    """Network call (patched in tests). Returns raw `results` items of the API."""
    r = rb_api.request_with_retry(rb_api.BASE_URL, params={"search": q})
    r.raise_for_status()
    return list((r.json() or {}).get("results") or [])


def _cache_path(nq: str) -> Path:
    return get_settings().CACHE_DIR / "catalog_search" / (hashlib.sha1(nq.encode()).hexdigest() + ".json")


def api_results_cached(q: str, now: float | None = None) -> tuple[list[dict], bool]:
    """-> (raw results, from_cache). Raises on network failure."""
    now = time.time() if now is None else now
    p = _cache_path(normalize(q))
    if p.exists():
        try:
            e = json.loads(p.read_text(encoding="utf-8"))
            if now - e["ts"] < CACHE_TTL_S:
                return e["results"], True
        except (ValueError, KeyError, OSError):
            pass
    res = fetch_api(q)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"ts": now, "results": res}, ensure_ascii=False), encoding="utf-8")
    return res, False


def _matches(nq: str, *texts: str) -> bool:
    return any(nq in normalize(t) for t in texts if t)


def search(db: Session, q: str, visible=None) -> S.CatalogSearchResponse:
    """`visible`: SQL condition on m.Game for the current user (users.service.visible_filter); None = all games.
    A catalog document of a game the user cannot see is offered as new: adding it opens the prepared game."""
    nq = normalize(q)
    games = db.scalars(select(m.Game).where(visible if visible is not None else m.Game.id.isnot(None))).all()
    seen = {g.id for g in games}
    found: list[tuple[m.Game, int]] = []
    for g in games:
        titles = [g.title, g.slug] + [d.title for d in g.documents]
        if _matches(nq, *titles):
            found.append((g, len(g.game_documents)))
    found.sort(key=lambda x: (_RANK[x[0].status.value], normalize(x[0].title)))
    out_games = [S.CatalogGame(game_id=g.id, slug=g.slug, title=g.title, status=g.status.value,
                               documents_count=n) for g, n in found]
    listed = {g.id for g, _ in found}

    try:
        raw, cached = api_results_cached(q)
    except Exception as e:  # noqa: BLE001 - API down must not break local search
        log.warning("rule-book.org search failed: %s", e)
        raw, cached = [], False

    items = []
    for e in rb_api.parse_results({"results": raw}):
        doc = db.get(m.Document, e.api_id)
        gid, status = None, "new"
        if doc is not None:
            link = db.scalars(select(m.GameDocument).where(m.GameDocument.document_id == doc.id)).first()
            if link is not None and link.game_id not in seen:
                link = None                      # someone else's private game: shown as a new document
                doc = None
            if link is not None:
                if link.game_id in listed:
                    continue  # already shown as a game
                gid = link.game_id
                status = db.get(m.Game, gid).status.value
            elif doc is not None and doc.status.value in ("preparing", "ready", "failed"):
                status = doc.status.value
        items.append(S.CatalogApiResult(
            api_id=e.api_id, title=e.title, language=e.api_language, status=status, game_id=gid,
            prepare_estimate_min=PREPARE_ESTIMATE_MIN if status == "new" else None))
    items.sort(key=lambda r: _RANK[r.status])  # stable: API order within a status
    return S.CatalogSearchResponse(query=q, games=out_games, api_results=items, cached=cached)
