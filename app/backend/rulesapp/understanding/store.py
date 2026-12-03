"""Storage, quality gate and loaders of the understanding layer (tables chunk_context, game_model).

Cache key = (document/game, language, prompt version): a new prompt version creates NEW rows, the older ones stay. The answer
path (ask) reads the CURRENT version if it is complete, else the newest older complete one ("keep the previous complete").
A complete game_model row is never replaced by an incomplete one (same rule as the content table)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..content import quality
from ..qa import langcheck
from . import contexts as ctxmod
from . import gamemodel as gmmod

LANG = "uk"
CTX_VERSION = ctxmod.PROMPT_VERSION
GM_VERSION = gmmod.PROMPT_VERSION
# Gate thresholds. Contexts: the two stage-1 runs validated 26/29 (0.90) and 24/25 (0.96) chunks (reports/system/hrag_stage1_
# contexts.md); a document is "complete" from 0.80. Game model: both stage-2 models had essence >= 2, turn_flow >= 3, key
# concepts >= 9 and a dropped share of 0.07 of the checked sentences (reports/system/hrag_stage2_game_model.md); the minimum
# for "complete" is below the observed values, the dropped share reuses the content gate's limit.
CTX_MIN_COVERAGE = 0.80
GM_MIN_ESSENCE, GM_MIN_TURN_FLOW, GM_MIN_CONCEPTS = 1, 2, 5
GM_MAX_DROPPED_SHARE = quality.MAX_DROPPED_SHARE


# ------------------------------------------------------------------------------------------------ chunks / contexts
def structural_chunks(db: Session, document_id: str) -> list[m.Chunk]:
    return list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == document_id, m.Chunk.method == "structural")))


def context_rows(db: Session, document_id: str, lang: str, version: str = CTX_VERSION) -> dict[str, m.ChunkContext]:
    return {r.chunk_id: r for r in db.scalars(select(m.ChunkContext).where(
        m.ChunkContext.document_id == document_id, m.ChunkContext.lang == lang, m.ChunkContext.prompt_version == version))}


def save_contexts(db: Session, document_id: str, lang: str, items: dict[str, tuple[str, float | None]], model: str | None,
                  version: str = CTX_VERSION) -> int:
    """Insert validated contexts {chunk_id: (text, support)}; chunks that already have one for this key are left alone."""
    have = set(context_rows(db, document_id, lang, version))
    n = 0
    for cid, (text, support) in items.items():
        if cid in have or not (text or "").strip():
            continue
        db.add(m.ChunkContext(chunk_id=cid, document_id=document_id, lang=lang, text=text.strip(), support=support,
                              prompt_version=version, model=model))
        n += 1
    db.commit()
    return n


def contexts_status(db: Session, document_id: str, lang: str = LANG) -> dict:
    """{version, n, total, share, complete} of the best version: the current one if complete, else the newest older one that
    is complete, else the current one (incomplete)."""
    total = db.scalar(select(func.count()).select_from(m.Chunk).where(
        m.Chunk.document_id == document_id, m.Chunk.method == "structural")) or 0
    counts = dict(db.execute(select(m.ChunkContext.prompt_version, func.count()).where(
        m.ChunkContext.document_id == document_id, m.ChunkContext.lang == lang)
        .group_by(m.ChunkContext.prompt_version)).all())

    def info(v: str) -> dict:
        n = int(counts.get(v, 0))
        share = n / total if total else 0.0
        return {"version": v, "n": n, "total": total, "share": round(share, 3),
                "complete": total > 0 and share >= CTX_MIN_COVERAGE}

    if info(CTX_VERSION)["complete"]:
        return info(CTX_VERSION)
    for v in sorted((v for v in counts if v != CTX_VERSION), reverse=True):
        if info(v)["complete"]:
            return info(v)
    return info(CTX_VERSION)


def contexts_for(db: Session, chunk_ids: list[str], lang: str, version: str) -> dict[str, str]:
    if not chunk_ids:
        return {}
    return {r.chunk_id: r.text for r in db.scalars(select(m.ChunkContext).where(
        m.ChunkContext.chunk_id.in_(chunk_ids), m.ChunkContext.lang == lang, m.ChunkContext.prompt_version == version))}


# ------------------------------------------------------------------------------------------------ game model
def assess_game_model(built: dict, lang: str = LANG) -> tuple[bool, dict]:
    """Quality gate of a built game model (no LLM): enough essence / turn flow / key concepts, a small share of dropped
    sentences, and no statement with a wrong language or mixed script (the build already verified them; this guards rows
    that are edited or produced by another code version)."""
    gm = built.get("game_model") or {}
    v = built.get("verification") or {}
    checked = sum(int((v.get(k) or {}).get("checked", 0)) for k in ("map", "reduce"))
    dropped = sum(int((v.get(k) or {}).get("dropped", 0)) for k in ("map", "reduce"))
    share = dropped / checked if checked else 1.0
    texts = [e["text"] for k in ("essence", "turn_flow", "setup_overview", "end_and_scoring", "common_pitfalls")
             for e in gm.get(k, [])] + [c.get("role_in_play", "") for c in gm.get("key_concepts", [])]
    bad = [t for t in texts if langcheck.mixed_script_words(t) or langcheck.check(t, lang) == "wrong"]
    st = {"essence": len(gm.get("essence", [])), "turn_flow": len(gm.get("turn_flow", [])),
          "key_concepts": len(gm.get("key_concepts", [])), "units": len(built.get("retrieval_units") or []),
          "checked": checked, "dropped": dropped, "dropped_share": round(share, 3), "bad_text": len(bad)}
    complete = (st["essence"] >= GM_MIN_ESSENCE and st["turn_flow"] >= GM_MIN_TURN_FLOW
                and st["key_concepts"] >= GM_MIN_CONCEPTS and share <= GM_MAX_DROPPED_SHARE and not bad)
    st["complete"] = complete
    return complete, st


def game_model_row(db: Session, game_id: int, document_id: str, lang: str, version: str = GM_VERSION) -> m.GameModel | None:
    return db.scalar(select(m.GameModel).where(m.GameModel.game_id == game_id, m.GameModel.document_id == document_id,
                                               m.GameModel.lang == lang, m.GameModel.prompt_version == version))


def best_game_model(db: Session, game_id: int, document_id: str, lang: str = LANG) -> m.GameModel | None:
    """A complete row: the current prompt version, else the newest older one. None if no complete row exists."""
    rows = list(db.scalars(select(m.GameModel).where(
        m.GameModel.game_id == game_id, m.GameModel.document_id == document_id, m.GameModel.lang == lang,
        m.GameModel.status == "complete").order_by(m.GameModel.id.desc())))
    cur = [r for r in rows if r.prompt_version == GM_VERSION]
    return (cur or rows or [None])[0]


def save_game_model(db: Session, game_id: int, document_id: str, lang: str, built: dict, model: str | None,
                    version: str = GM_VERSION) -> tuple[m.GameModel, dict]:
    """Gate + store. Same key: a stored complete row is never replaced by an incomplete one; otherwise the new result
    replaces it only if it is better (complete beats incomplete, then more units). Returns (row, stats)."""
    complete, st = assess_game_model(built, lang)
    payload = {k: built[k] for k in ("game_model", "section_summaries", "verification", "reduce_inputs") if k in built}
    units = built.get("retrieval_units") or []
    row = game_model_row(db, game_id, document_id, lang, version)
    status = "complete" if complete else "incomplete"
    if row is None:
        row = m.GameModel(game_id=game_id, document_id=document_id, lang=lang, prompt_version=version, status=status,
                          json=payload, units=units, quality=st, model=model, attempts=1)
        db.add(row)
    else:
        old = (row.status == "complete", int((row.quality or {}).get("units", 0)))
        row.attempts = (row.attempts or 1) + 1
        if (complete, st["units"]) > old:
            row.status, row.json, row.units, row.quality, row.model = status, payload, units, st, model
        else:
            row.quality = {**(row.quality or {}), "kept_previous": True, "last_attempt": st}
    db.commit()
    return row, st


# ------------------------------------------------------------------------------------------------ status (scripts, hook)
def status(db: Session, game_id: int, lang: str = LANG) -> dict:
    game = db.get(m.Game, game_id)
    doc = game.base_document_id if game else None
    if not doc:
        return {"game_id": game_id, "complete": False, "current": False, "reason": "no_base_document"}
    c = contexts_status(db, doc, lang)
    row = best_game_model(db, game_id, doc, lang)
    cur = game_model_row(db, game_id, doc, lang)
    gm = {"version": row.prompt_version if row else None, "complete": row is not None,
          "current_version_complete": bool(cur and cur.status == "complete"),
          "current_version_status": cur.status if cur else None}
    return {"game_id": game_id, "document_id": doc, "contexts": c, "game_model": gm,
            "complete": c["complete"] and gm["complete"],
            "current": c["version"] == CTX_VERSION and c["complete"] and gm["current_version_complete"]}


# ------------------------------------------------------------------------------------------------ the answer path
_UNIT_VECS: dict[tuple, np.ndarray] = {}


@dataclass
class Assets:
    """What ask() needs for V3: contexts of chunks, retrieval units of the game model (embedded lazily, cached)."""
    db: Session
    lang: str
    ctx_version: str
    units: list[dict]
    units_key: tuple

    def contexts(self, chunk_ids: list[str]) -> dict[str, str]:
        return contexts_for(self.db, list(chunk_ids), self.lang, self.ctx_version)

    def units_and_vecs(self, embed: Callable[[list[str]], Any]) -> tuple[list[dict], np.ndarray]:
        key = (*self.units_key, id(embed))
        if key not in _UNIT_VECS:
            if len(_UNIT_VECS) > 64:
                _UNIT_VECS.clear()
            v = np.asarray(embed([f"{u.get('title', '')}. {u['text']}" for u in self.units]), dtype=np.float32)
            v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
            _UNIT_VECS[key] = v
        return self.units, _UNIT_VECS[key]


def load_assets(db: Session, game: m.Game, lang: str, any_lang: bool = False) -> tuple[Assets | None, str | None]:
    """(assets, None) if the game has a complete game model AND complete contexts in the answer language; else
    (None, reason). Never raises: any problem is a reason (the caller falls back to the plain V0 path).
    any_lang (Settings.HRAG_ALL_LANGS): the artefacts are built in LANG only; for a question in another language they are
    used anyway (the generator still answers in the question's language, the notes are only background for it)."""
    try:
        if lang != LANG:
            if not any_lang:
                return None, f"language_not_built({lang})"
            lang = LANG
        doc = game.base_document_id
        if not doc:
            return None, "no_base_document"
        c = contexts_status(db, doc, lang)
        if not c["complete"]:
            return None, f"contexts_incomplete({c['n']}/{c['total']})"
        row = best_game_model(db, game.id, doc, lang)
        if row is None:
            return None, "game_model_missing"
        if not row.units:
            return None, "game_model_without_units"
        return Assets(db, lang, c["version"], list(row.units), (row.id, str(row.updated_at))), None
    except Exception as e:  # noqa: BLE001
        db.rollback()
        return None, f"error({type(e).__name__})"
