"""Document order of fragments and citations (step-order bug: context and citations followed the reranker score).
Order = document (base first, then the other documents of the game by id), minimal page of the fragment, position in
the document (the numeric suffix of the chunk id `<doc>:<method>:<n>`). Only the ORDER changes, never the set."""
from __future__ import annotations

from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DocRole, Game, GameDocument


def document_ranks(db: Session, game_id: int) -> dict[str, int]:
    """Rank of every document of the game: base (role base / game.base_document_id) first, then appendices, then
    the rest; ties by document id."""
    game = db.get(Game, game_id)
    base = game.base_document_id if game else None
    rows = db.execute(select(GameDocument.document_id, GameDocument.role)
                      .where(GameDocument.game_id == game_id)).all()

    def key(r):
        d, role = r
        return (0 if d == base else (1 if role == DocRole.base else (2 if role == DocRole.appendix else 3)), d)
    return {d: i for i, (d, _) in enumerate(sorted(rows, key=key))}


def _get(o: Any, k: str):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


def chunk_pos(c: Any) -> int:
    tail = str(_get(c, "id") or "").rsplit(":", 1)[-1]
    return int(tail) if tail.isdigit() else 0


def _rank(doc: str | None, ranks: dict[str, int]) -> int:
    return ranks.get(doc, len(ranks)) if doc is not None else len(ranks)


def chunk_key(c: Any, ranks: dict[str, int]):
    pages = _get(c, "pages") or [1]
    return (_rank(_get(c, "document_id"), ranks), min(pages), chunk_pos(c), str(_get(c, "id") or ""))


def sort_chunks(chunks: Sequence[Any], ranks: dict[str, int] | None = None) -> list[Any]:
    """Document order, duplicates (same id) removed. Without `ranks`: documents in order of first appearance."""
    if ranks is None:
        ranks = {}
        for c in chunks:
            ranks.setdefault(_get(c, "document_id"), len(ranks))
    seen, uniq = set(), []
    for c in chunks:
        cid = _get(c, "id")
        if cid in seen:
            continue
        seen.add(cid)
        uniq.append(c)
    return sorted(uniq, key=lambda c: chunk_key(c, ranks))


def sort_citations(cits: Sequence[Any], chunks: Sequence[Any], ranks: dict[str, int] | None = None) -> list[Any]:
    """Citations (objects with document_id, page, quote) in document order: document -> page -> position of the
    fragment in the document -> position of the quote in the fragment text. Stable for equal keys."""
    if ranks is None:
        ranks = {}
        for c in chunks:
            ranks.setdefault(_get(c, "document_id"), len(ranks))
    big = 10 ** 9

    def key(ci):
        i, c = ci
        doc, page, q = c.document_id, c.page or 1, " ".join((c.quote or "").lower().split())
        probe = q[:30]
        found = []
        for ch in chunks:
            if _get(ch, "document_id") != doc:
                continue
            txt = " ".join((_get(ch, "text") or "").lower().split())
            off = txt.find(probe) if probe else -1
            on_page = page in (_get(ch, "pages") or [])
            found.append(((0 if off >= 0 and on_page else 1 if off >= 0 else 2 if on_page else 3),
                          chunk_pos(ch), max(off, 0)))
        cls, *pos = min(found) if found else (3, big, 0)
        return (_rank(doc, ranks), page, cls >= 2, pos[0], pos[1], i)    # quotes not found in the context go last
    return [c for _, c in sorted(enumerate(cits), key=key)]
