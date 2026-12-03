"""Content service: cache lookup (table `content`), job creation (type `content`), the job handler, GET endpoint logic."""
from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from .. import models as m
from .. import schemas_api as S
from ..jobs import service as jobs
from ..qa import retrieval
from . import checklist, overview, quality, quiz, support, term_marks
from .common import cache_key

DEFAULT_LANG = "uk"
IMPLEMENTED = ("overview", "checklist", "quiz")
PROMPT_VERSIONS = {"overview": overview.PROMPT_VERSION, "checklist": checklist.PROMPT_VERSION,
                   "quiz": quiz.PROMPT_VERSION}
# overridable in tests: {"embed":..., "rerank":..., "qdrant":..., "router":...}; empty -> library defaults
PROVIDERS: dict[str, Any] = {}


class GameNotFound(Exception):
    pass


class GameNotReady(Exception):
    pass


class BadDocuments(Exception):
    def __init__(self, ids):
        super().__init__(f"documents not in this game: {', '.join(ids)}")


def _params(kind: str, settings: dict) -> dict:
    if kind == "quiz":      # one cached question bank per difficulty level
        return {"level": quiz.norm_level((settings or {}).get("level"))}
    return {}   # other kinds do not depend on the settings (checklist ignores the number of players)


def resolve(db: Session, game_id: int, kind: str, docs: list[str], settings: dict, lang: str) -> tuple[str, list[str]]:
    game = db.get(m.Game, game_id)
    if game is None:
        raise GameNotFound(game_id)
    if game.status != m.GameStatus.ready:
        raise GameNotReady(game_id)
    in_game = set(db.scalars(select(m.GameDocument.document_id).where(m.GameDocument.game_id == game_id)))
    bad = [d for d in docs if d not in in_game]
    if bad:
        raise BadDocuments(bad)
    scope = sorted(retrieval.scope_for(db, game_id, docs))
    return cache_key(game_id, kind, scope, _params(kind, settings), lang, PROMPT_VERSIONS[kind]), scope


def get_cached(db: Session, key: str) -> m.Content | None:
    return db.scalar(select(m.Content).where(m.Content.cache_key == key))


def to_response(row: m.Content) -> S.ContentResponse:
    model_cls = {"checklist": S.ChecklistContent, "quiz": S.QuizContent}.get(row.kind.value, S.OverviewContent)
    return S.ContentResponse(kind=row.kind.value, status="ready", lang=row.lang,
                             content=model_cls.model_validate(term_marks.response_json(row.kind.value, row.json)), model=row.model,
                             provider=row.provider, prompt_version=row.prompt_version)


def find_or_create_job(db: Session, game_id: int, kind: str, docs: list[str], settings: dict, lang: str,
                       key: str, prewarm: bool = False, replace: bool = False) -> m.Job:
    """One active job per cache key (repeated GETs while generating return the same job_id)."""
    with _JOB_LOCK:   # parallel requests (several tabs) must not both pass the check
        j = _active_job(db, game_id, key)
        if j is not None:
            return j
        params = {"kind": kind, "docs": docs, "settings": settings, "lang": lang, "cache_key": key}
        if prewarm:
            params["prewarm"] = True
        if replace:
            params["replace"] = True
        return jobs.create_job(db, "content", game_id, params)


_JOB_LOCK = threading.Lock()


def _active_job(db: Session, game_id: int, key: str) -> m.Job | None:
    db.rollback()   # fresh snapshot
    for j in db.scalars(select(m.Job).where(m.Job.game_id == game_id, m.Job.type == m.JobType.content,
                                            m.Job.status.in_([m.JobState.queued, m.JobState.running]))):
        if (j.params_json or {}).get("cache_key") == key:
            return j
    return None


PREWARM_LANGS = ("uk",)   # default: only the language the user chose (callers pass langs=(lang,))
PREWARM_KINDS = ("overview", "quiz")


def enqueue_prewarm(db: Session, game_id: int, langs=PREWARM_LANGS, kinds=PREWARM_KINDS,
                    max_jobs: int | None = None) -> list[str]:
    """Queue background generation of overview+quiz for the base documents (docs=[]) in the chosen language(s).
    Idempotent (cached or already queued/running keys are skipped); at most `max_jobs` prewarm jobs per game.
    Checklist is not pre-generated (general steps only). Returns ids of created jobs."""
    from ..config import get_settings
    cap = get_settings().CONTENT_PREWARM_MAX if max_jobs is None else max_jobs
    made = db.scalar(select(func.count()).select_from(m.Job).where(
        m.Job.game_id == game_id, m.Job.type == m.JobType.content,
        m.Job.params_json["prewarm"].as_boolean().is_(True))) or 0
    created: list[str] = []
    for lang in langs:
        for kind in kinds:
            if made + len(created) >= cap:
                return created
            key, _ = resolve(db, game_id, kind, [], {}, lang)
            if get_cached(db, key) is not None or _active_job(db, game_id, key) is not None:
                continue
            created.append(find_or_create_job(db, game_id, kind, [], {}, lang, key, prewarm=True).id)
    return created


def run_generation(db: Session, router, game_id: int, kind: str, docs: list[str], lang: str, key: str,
                   report=lambda p, s=None: None, settings: dict | None = None, replace: bool = False,
                   model: str | None = None, accept_equal: bool = False) -> m.Content:
    """Idempotent: if the key is already cached, nothing is generated (unless replace=True: regeneration of an
    incomplete row; the stored result is replaced only if the new one is better). Quality gate: see quality.gate.
    Offline regeneration only (defaults keep the product behaviour): `model` = preferred first model instead of the
    role model; `accept_equal` = a COMPLETE new result with the same number of sections also replaces the stored one."""
    row = get_cached(db, key)
    if row is not None and not replace:
        return row
    p = PROVIDERS
    report(10, "selecting fragments")
    kw = dict(embed=p.get("embed"), rerank=p.get("rerank"), qdrant=p.get("qdrant"))
    fn = {"checklist": checklist.generate_checklist, "quiz": quiz.generate_quiz}.get(kind, overview.generate_overview)

    preferred = model

    def gen(model=None, max_wait_s=None):
        model = model or preferred
        extra = {"level": (settings or {}).get("level")} if kind == "quiz" else {}
        content, g, scope = fn(db, router, game_id, docs, lang, model=model, max_wait_s=max_wait_s, **kw, **extra)
        if support.ENABLED and kind in ("overview", "checklist"):    # every sentence must follow from its citation
            ctx = support.Ctx(db=db, router=router, game_id=game_id, scope=scope, lang=lang, model=g.model,
                              max_wait_s=max_wait_s, embed=kw["embed"], rerank=kw["rerank"], qdrant=kw["qdrant"])
            content, _ = support.check_card(kind, content, ctx)
        return content, g, scope

    old = quality_of(row) if row is not None else None
    attempts = (old[2] if old else 0) + 1
    prev = previous_complete(db, game_id, kind, lang, key, settings)     # a complete row of an older prompt version, if any
    try:
        game = db.get(m.Game, game_id)
        content, g, scope, q = quality.gate(kind, router, gen, attempts=attempts, lang=lang, title=game.title if game else None,
                                            corpus_for=lambda sc: "\n".join(db.scalars(select(m.Chunk.text).where(
                                                m.Chunk.document_id.in_(list(sc)), m.Chunk.method != "figdesc"))))
    except Exception:  # noqa: BLE001 - generation failed (e.g. invalid JSON twice): keep serving the previous row
        if prev is None or row is not None:
            raise
        return _alias_previous(db, prev, game_id, kind, key, lang, attempts)
    report(90, "saving")
    data = {**content.model_dump(), "quality": q}
    if row is None and not q["complete"] and prev is not None:
        return _alias_previous(db, prev, game_id, kind, key, lang, attempts)    # never replace complete with incomplete
    if row is None:
        row = m.Content(game_id=game_id, kind=m.ContentKind(kind), cache_key=key, lang=lang, json=data,
                        model=g.model, provider=g.provider, prompt_version=PROMPT_VERSIONS[kind])
        db.add(row)
    elif (q["complete"], q["sections"]) > (old[0], old[1]) or (
            accept_equal and q["complete"] and (q["complete"], q["sections"]) == (old[0], old[1])):
        # a complete stored row is never replaced by a worse one
        row.json, row.model, row.provider, row.prompt_version = data, g.model, g.provider, PROMPT_VERSIONS[kind]
    else:   # not better: keep the stored result, only remember that a regeneration was tried
        row.json = {**row.json, "quality": {**(row.json.get("quality") or {}), "complete": old[0], "sections": old[1],
                                            "attempts": attempts}}
    db.commit()
    return row


def previous_complete(db: Session, game_id: int, kind: str, lang: str, key: str,
                      settings: dict | None = None) -> m.Content | None:
    """Latest stored row of the same game/kind/language (another prompt version) that passes the gate by counting.
    Quiz: only a row of the same difficulty level (rows made before the levels count as the default level)."""
    want = quiz.norm_level((settings or {}).get("level")) if kind == "quiz" else None
    rows = db.scalars(select(m.Content).where(m.Content.game_id == game_id, m.Content.kind == m.ContentKind(kind),
                                              m.Content.lang == lang, m.Content.cache_key != key)
                      .order_by(m.Content.id.desc()))
    for r in rows:
        if want is not None and quiz.norm_level((r.json or {}).get("level")) != want:
            continue
        try:
            if quality_of(r)[0] and quality.assess(kind, r.json, lang)[0]:
                return r
        except Exception:  # noqa: BLE001 - unreadable old row: not a candidate
            continue
    return None


def _alias_previous(db: Session, prev: m.Content, game_id: int, kind: str, key: str, lang: str, attempts: int) -> m.Content:
    """The new generation failed the gate: the current key serves the previous complete content (its own prompt_version
    stays on the row, so it is visible that it is older) instead of an incomplete card."""
    q = {**((prev.json or {}).get("quality") or {}), "complete": True, "attempts": attempts, "kept_previous": True}
    row = m.Content(game_id=game_id, kind=m.ContentKind(kind), cache_key=key, lang=lang, json={**prev.json, "quality": q},
                    model=prev.model, provider=prev.provider, prompt_version=prev.prompt_version)
    db.add(row)
    db.commit()
    return row


def quality_of(row: m.Content) -> tuple[bool, int, int]:
    """(complete, sections, attempts) of a stored row; rows without `quality` (older versions) are evaluated by counting."""
    q = (row.json or {}).get("quality")
    if q is not None and "complete" in q:
        return bool(q["complete"]), int(q.get("sections", 0)), int(q.get("attempts", 1))
    complete, n = quality.assess(row.kind.value, row.json)
    return complete, n, 1


LAZY_MAX_ATTEMPTS = 2   # the first generation + one lazy regeneration; more only by the regen script


def lazy_regen_allowed(router, row: m.Content) -> bool:
    """Incomplete cached row, not yet regenerated lazily, and at least one of the content models has >= 25% budget."""
    complete, _, attempts = quality_of(row)
    if complete or attempts >= LAZY_MAX_ATTEMPTS:
        return False
    return any(quality.budget_left(router, mdl) >= quality.MIN_BUDGET_LEFT
               for mdl in (quality.MODEL_GEMINI_31, quality.MODEL_GEMINI, quality.MODEL_GPT_OSS))


def _regen_failed_before(db: Session, game_id: int, key: str) -> bool:
    db.rollback()
    return any((j.params_json or {}).get("cache_key") == key and (j.params_json or {}).get("replace")
               for j in db.scalars(select(m.Job).where(m.Job.game_id == game_id, m.Job.type == m.JobType.content,
                                                       m.Job.status == m.JobState.failed)))


def maybe_regen(db: Session, game_id: int, row: m.Content, docs: list[str], settings: dict, lang: str, key: str) -> None:
    """Called when an incomplete row is served: queue ONE background regeneration (the old row is still served)."""
    from ..deps import get_router
    try:
        router = PROVIDERS.get("router") or get_router()
        if lazy_regen_allowed(router, row) and not _regen_failed_before(db, game_id, key):
            find_or_create_job(db, game_id, row.kind.value, docs, settings, lang, key, replace=True)
    except Exception:  # noqa: BLE001 - never break serving the cached content
        pass


def content_handler(ctx) -> None:
    from ..deps import get_router
    p = ctx.params
    if p.get("kind") == "understanding":          # contextual chunks + game model (understanding/service.py)
        from ..understanding import service as understanding
        return understanding.handler(ctx)
    router = PROVIDERS.get("router") or get_router()
    with ctx._factory() as db:
        run_generation(db, router, ctx.game_id, p["kind"], p.get("docs", []), p["lang"], p["cache_key"],
                       report=ctx.report, settings=p.get("settings"), replace=bool(p.get("replace")))
