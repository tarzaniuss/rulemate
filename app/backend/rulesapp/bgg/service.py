"""DB side of the BGG matching: run a match for a game, confirm/reject, API facts, review sheet.

Protection rules: `confirmed` and `rejected` rows are never re-matched; `refresh=True` only refreshes the metadata
of a confirmed row (same bgg_id). To change a human decision use confirm()/reject()."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from . import client, match

BGG_URL = "https://boardgamegeek.com/boardgame/{}"
SHOWN = (m.ExternalStatus.auto, m.ExternalStatus.confirmed)


def is_custom(game: m.Game) -> bool:
    from ..games import library
    return library.is_custom(game)


def _apply_thing(row: m.GameExternal, t: dict) -> None:
    row.bgg_id, row.bgg_name, row.year = t["id"], t["name"], t.get("year")
    row.min_players, row.max_players = t.get("min_players"), t.get("max_players")
    row.playing_time, row.min_age = t.get("playing_time"), t.get("min_age")
    row.thumbnail_url, row.image_url = t.get("thumbnail"), t.get("image")
    row.description = (t.get("description") or "")[:match.DESC_MAX] or None
    row.fetched_at = datetime.now(timezone.utc)


def _clear_facts(row: m.GameExternal) -> None:
    for f in ("bgg_id", "bgg_name", "year", "min_players", "max_players", "playing_time", "min_age",
              "thumbnail_url", "image_url", "description"):
        setattr(row, f, None)


def rule_text(db: Session, game: m.Game) -> dict[str, str]:
    if not game.base_document_id:
        return {"head": "", "tail": "", "strict": "", "book": ""}
    doc = db.get(m.Document, game.base_document_id)
    rows = db.execute(select(m.Chunk.pages, m.Chunk.text).where(m.Chunk.document_id == game.base_document_id, m.Chunk.method != "figdesc")).all()
    return match.split_rule_text([(list(p or []), t) for p, t in rows], doc.pages if doc else None)


def semantic_scores(things: list[dict], book: str, embed=None, words: int = 1500, desc_chars: int = 1000) -> dict[int, float]:
    """bge-m3 cosine between each BGG description (first ~1000 chars) and the first ~1500 words of our rulebook.
    embed=None -> the app's encoder (GPU); embed=False -> skipped. Returns {} when unavailable."""
    import numpy as np
    descs = [(t["id"], (t.get("description") or "")[:desc_chars]) for t in things if t.get("description")]
    if embed is False or not descs or not book.strip():
        return {}
    if embed is None:
        try:
            from ..ingest import indexer
            embed = indexer.get_encoder()
        except Exception:  # noqa: BLE001
            return {}
    vecs = np.asarray(embed([" ".join(book.split()[:words])] + [d for _, d in descs]), dtype="float32")
    vecs = vecs / np.maximum(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-9)
    return {i: float(vecs[0] @ vecs[k + 1]) for k, (i, _) in enumerate(descs)}


def match_game(db: Session, game: m.Game, fetcher, force: bool = False, embed=None) -> m.GameExternal:
    """Match one game and write its game_external row. confirmed/rejected rows are never re-matched;
    auto/review rows are re-evaluated every run (cached HTTP). force on a confirmed row refreshes metadata only."""
    row = db.scalars(select(m.GameExternal).where(m.GameExternal.game_id == game.id)).first()
    if row is not None and row.status == m.ExternalStatus.confirmed:
        if force and row.bgg_id:
            things = fetcher.things([row.bgg_id])
            if things:
                _apply_thing(row, things[0])
                db.commit()
        return row
    if row is not None and row.status == m.ExternalStatus.rejected:
        return row
    txt = rule_text(db, game)
    things = client.find_candidates(fetcher, game.title)
    ctx = {"head": txt["head"], "tail": txt["tail"], "strict": txt["strict"], "sem": semantic_scores(things, txt["book"], embed)}
    dec = match.decide(game.title, things, ctx, is_custom=is_custom(game))
    if row is None:
        row = m.GameExternal(game_id=game.id)
        db.add(row)
    best = dec["best"]
    row.status = m.ExternalStatus.auto if dec["status"] == "auto" else m.ExternalStatus.review
    row.confidence = dec["confidence"]
    row.signals = {"decision": dec["status"], "reason": dec["reason"], "canonical": dec["canonical"],
                   "candidates": dec["candidates"], "agreed": best["corroborations"] if best else [],
                   "contradicted": best["contradicted"] if best else [], "name_match": best["name_match"] if best else None,
                   "query": match.clean_title(game.title)}
    _clear_facts(row)
    if dec["status"] == "no_match" or best is None:
        row.fetched_at = datetime.now(timezone.utc)
    else:
        _apply_thing(row, next(t for t in things if t["id"] == best["id"]))
    db.commit()
    return row


def confirm(db: Session, game_id: int, bgg_id: int, fetcher) -> m.GameExternal:
    things = fetcher.things([bgg_id])
    if not things:
        raise ValueError(f"BGG item {bgg_id} not found")
    row = db.scalars(select(m.GameExternal).where(m.GameExternal.game_id == game_id)).first()
    if row is None:
        row = m.GameExternal(game_id=game_id)
        db.add(row)
    _apply_thing(row, things[0])
    row.status = m.ExternalStatus.confirmed
    row.confidence = 1.0
    sig = dict(row.signals or {})
    sig["confirmed_by"] = "human"
    row.signals = sig
    db.commit()
    return row


def reject(db: Session, game_id: int) -> m.GameExternal:
    row = db.scalars(select(m.GameExternal).where(m.GameExternal.game_id == game_id)).first()
    if row is None:
        row = m.GameExternal(game_id=game_id)
        db.add(row)
    row.status = m.ExternalStatus.rejected
    db.commit()
    return row


# ---------- API ----------

def facts_for(db: Session, game_ids: list[int]) -> dict[int, dict]:
    """game_id -> ExternalFacts kwargs, only for auto/confirmed rows."""
    if not game_ids:
        return {}
    rows = db.scalars(select(m.GameExternal).where(m.GameExternal.game_id.in_(game_ids),
                                                   m.GameExternal.status.in_(SHOWN))).all()
    out = {}
    for r in rows:
        out[r.game_id] = {"cover_url": r.image_url or r.thumbnail_url, "cover_thumb_url": r.thumbnail_url or r.image_url,
                          "min_players": r.min_players, "max_players": r.max_players,
                          "playing_time": r.playing_time, "min_age": r.min_age,
                          "bgg_url": BGG_URL.format(r.bgg_id) if r.bgg_id else None, "bgg_status": r.status.value}
    return out


# ---------- review sheet ----------

def review_sheet(db: Session) -> str:
    """Only real review cases (decision review) plus a one-line list of games with no BGG match."""
    games = db.scalars(select(m.Game).order_by(m.Game.id)).all()
    rows = {r.game_id: r for r in db.scalars(select(m.GameExternal)).all()}
    out = ["# BGG review sheet", "",
           "Only games the system could not decide. Confirm: `python scripts/bgg_confirm.py GAME_ID BGG_ID`; "
           "reject: `python scripts/bgg_confirm.py --reject GAME_ID`.", ""]
    n, nomatch = 0, []
    for g in games:
        r = rows.get(g.id)
        if r is None or r.status != m.ExternalStatus.review:
            continue
        sig = r.signals or {}
        if sig.get("decision") == "no_match":
            nomatch.append(f"[{g.id}] {g.title} ({sig.get('reason')})")
            continue
        n += 1
        out += [f"## [{g.id}] {g.title}", "", f"- our document: `{g.base_document_id}`", f"- reason: {sig.get('reason')}", ""]
        for i, c in enumerate(sig.get("candidates") or [], 1):
            out += [f"{i}. **{c['name']}** ({c.get('year')}) - BGG id {c['id']}, players {c.get('min_players')}-{c.get('max_players')}, "
                    f"age {c.get('min_age')}+, rated by {c.get('usersrated')}, rank {c.get('rank')}",
                    f"   - name: {c['name_match']}; corroborations: {c.get('corroborations') or '-'}; "
                    f"contradicted: {c.get('contradicted') or '-'}; semantic: {c.get('semantic')}; credits: {c.get('credits') or '-'}",
                    f"   - {BGG_URL.format(c['id'])}  thumbnail: {c.get('thumbnail')}"]
        out.append("")
    if n == 0:
        out.append("Nothing to review.")
        out.append("")
    if nomatch:
        out += ["## No BGG match", ""] + [f"- {x}" for x in nomatch] + [""]
    return "\n".join(out) + "\n"
