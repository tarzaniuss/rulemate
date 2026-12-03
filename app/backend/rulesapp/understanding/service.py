"""Generation of the understanding layer as a background job (type `content`, params.kind = "understanding").

For ONE game (its base document): (1) contextual chunks in batches, validated (language, length, truncation, support), one
repair round, stored batch by batch (a crashed or interrupted job resumes with the chunks that have no context yet);
(2) the game model by map-reduce over the chunks (understanding/gamemodel.py), gated and stored (store.save_game_model).
Never a whole document in one request: every request is built for <= REQUEST_CAP tokens including the completion, which every
model of the content chain accepts (limits_system.yaml: 6000 for Groq / local, 16000 for Gemini).
All LLM calls go through the router in system mode: content role model, fallbacks on, background wait for the minute window."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..content import quality
from ..content.common import JSON_MODE, REQUEST_SAFETY, _extract_json
from ..jobs import service as jobs
from ragrules.llm.router import TransportError, estimate_tokens
from . import contexts as ctxmod
from . import gamemodel as gmmod
from . import store

log = logging.getLogger("rulesapp.understanding")

KIND = "understanding"
OPERATION = "understanding"
REQUEST_CAP = 6000            # budget.BASE_CAP: one request incl. max_completion_tokens (see module docstring)
CTX_COMPLETION_MAX = 4000
_LOCK = threading.Lock()
# overridable in tests: {"embed": callable, "router": router}
PROVIDERS: dict[str, Any] = {}


def cache_key(game_id: int, lang: str = store.LANG) -> str:
    return f"{KIND}:{game_id}:{lang}:{store.CTX_VERSION}:{store.GM_VERSION}"


# ------------------------------------------------------------------------------------------------ LLM access
@dataclass
class LLM:
    """JSON generation through the router (system mode): content-role model, fallbacks, retry, call statistics."""
    router: Any
    max_wait_s: float = quality.RETRY_MAX_WAIT_S
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    models: dict[str, int] = field(default_factory=dict)
    max_request: int = 0
    stage: str = "-"

    def json(self, system: str, user: str, completion: int, stage: str) -> dict:
        return self.json_messages([{"role": "system", "content": system}, {"role": "user", "content": user}], completion, stage)

    def json_messages(self, msgs: list[dict], completion: int, stage: str) -> dict:
        if estimate_tokens(msgs) + completion + REQUEST_SAFETY > REQUEST_CAP:
            raise ValueError(f"understanding request exceeds the {REQUEST_CAP}-token cap")
        model = self.router.model_for("content")
        err = ""
        for attempt in (0, 1):
            m2 = msgs if attempt == 0 else msgs + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
            try:
                r = self.router.complete(model, m2, completion, f"{OPERATION}_{stage}", temperature=0, reasoning_effort="low",
                                         response_format=JSON_MODE, use_cache=(attempt == 0), allow_fallback=True,
                                         use_model_params=False, max_wait_s=self.max_wait_s)
            except TransportError as e:
                if e.status != 400:      # the provider could not produce valid JSON: an invalid attempt
                    raise
                err = str(e)[:150]
                continue
            self.calls += 1
            self.prompt_tokens += r.prompt_tokens
            self.completion_tokens += r.completion_tokens
            self.max_request = max(self.max_request, r.prompt_tokens + r.completion_tokens)
            self.models[r.model] = self.models.get(r.model, 0) + 1
            try:
                obj = _extract_json(r.text)
                if isinstance(obj, dict):
                    return obj
                err = "not an object"
            except Exception as e:  # noqa: BLE001
                err = str(e)[:150]
        raise RuntimeError(f"{stage}: invalid JSON twice ({err})")

    def model_label(self) -> str:
        return ",".join(sorted(self.models, key=lambda k: -self.models[k]))[:100] or "-"


# ------------------------------------------------------------------------------------------------ contexts
def _ask_batch(llm: LLM, batch: list[ctxmod.Item], outline_text: str, hints) -> dict[int, str]:
    msgs = ctxmod.build_messages(batch, outline_text, hints)
    got = llm.json_messages(msgs, ctxmod.completion_for(len(batch)), "context")
    return ctxmod.parse_reply(got, len(batch))


def generate_contexts(db: Session, llm: LLM, document_id: str, lang: str, embed, report=lambda p, s=None: None,
                      log_fn: Callable[[str], None] = lambda s: None) -> dict:
    """Missing contexts of the document's chunks (those without a stored row for the current prompt version). Failed items get
    ONE repair round. Every batch is committed at once. Returns counts."""
    rows = [{"id": c.id, "section_path": c.section_path, "pages": list(c.pages or []), "text": c.text}
            for c in store.structural_chunks(db, document_id)]
    items = ctxmod.make_items(rows)
    outline_text = ctxmod.outline(items)
    have = set(store.context_rows(db, document_id, lang))
    pending = [it for it in items if it.chunk_id not in have]
    stats = {"chunks": len(items), "already": len(have), "ok_first": 0, "ok_repair": 0, "failed": 0, "batches": 0}
    hints: dict[str, str] = {}
    done_n = 0
    for attempt in (1, 2):
        failed: list[ctxmod.Item] = []
        batches = ctxmod.make_batches(pending, outline_text, estimate_tokens, hints, limit=REQUEST_CAP - REQUEST_SAFETY)
        for batch in batches:
            stats["batches"] += 1
            try:
                got = _ask_batch(llm, batch, outline_text, hints)
            except (ValueError, RuntimeError) as e:        # oversize or invalid JSON twice: these chunks stay pending
                log_fn(f"  context batch skipped: {str(e)[:100]}")
                got = {}
            good: dict[str, tuple[str, float | None]] = {}
            for n, it in enumerate(batch, 1):
                ctx = got.get(n)
                if not ctx:
                    failed.append(it)
                    hints[it.chunk_id] = "no context was returned for it"
                    continue
                why = ctxmod.validate_static(ctx, lang)
                sc = ctxmod.support_score(embed, ctx, it.text)
                if sc < ctxmod.SUPPORT_THRESHOLD:
                    why.append(f"unsupported({sc:.2f})")
                if why:
                    failed.append(it)
                    hints[it.chunk_id] = ", ".join(why)
                else:
                    good[it.chunk_id] = (ctx, round(sc, 3))
            store.save_contexts(db, document_id, lang, good, llm.model_label())
            stats["ok_first" if attempt == 1 else "ok_repair"] += len(good)
            done_n += len(batch)
            report(10 + min(35, int(35 * done_n / max(1, len(items)))), "contexts")
        pending = failed
        if not pending:
            break
    stats["failed"] = len(pending)
    return stats


# ------------------------------------------------------------------------------------------------ game model
def generate_game_model(db: Session, llm: LLM, game: m.Game, lang: str, embed,
                        log_fn: Callable[[str], None] = lambda s: None) -> dict:
    document_id = game.base_document_id
    rows = store.structural_chunks(db, document_id)
    if not rows:
        return {"status": "no_chunks"}
    cfg = {**gmmod.CFG_DEFAULT, "lang": lang}

    def call(stage, system, user, completion):
        return llm.json(system, user, completion, stage)

    key = gmmod_key(game)
    built = gmmod.build(call, rows, game.title, key, cfg, embed, log_fn)
    row, st = store.save_game_model(db, game.id, document_id, lang, built, llm.model_label())
    return {"status": row.status, "new_complete": st["complete"], **st}


def gmmod_key(game: m.Game) -> str:
    return f"game-{game.id}"


# ------------------------------------------------------------------------------------------------ one game
def run(db: Session, router, game_id: int, lang: str = store.LANG, *, embed=None,
        report=lambda p, s=None: None, log_fn: Callable[[str], None] = lambda s: None) -> dict:
    """Idempotent: complete current-version artefacts are not regenerated. Returns the statistics of this run."""
    game = db.get(m.Game, game_id)
    if game is None or not game.base_document_id:
        return {"game_id": game_id, "skipped": "no_base_document"}
    if embed is None:
        embed = PROVIDERS.get("embed")
    if embed is None:
        from ..ingest import indexer
        embed = indexer.get_encoder()
    llm = LLM(router)
    t0 = time.time()
    before = store.status(db, game_id, lang)
    out: dict[str, Any] = {"game_id": game_id, "title": game.title, "before": before}
    report(5, "understanding: contexts")
    c = store.contexts_status(db, game.base_document_id, lang)
    if c["version"] == store.CTX_VERSION and c["n"] >= c["total"] > 0:
        out["contexts"] = {"skipped": "all chunks have a context"}
    else:
        out["contexts"] = generate_contexts(db, llm, game.base_document_id, lang, embed, report, log_fn)
    report(50, "understanding: game model")
    cur = store.game_model_row(db, game_id, game.base_document_id, lang)
    if cur is not None and cur.status == "complete":
        out["game_model"] = {"skipped": "complete row for the current prompt version"}
    else:
        out["game_model"] = generate_game_model(db, llm, game, lang, embed, log_fn)
    report(95, "understanding: done")
    out.update(after=store.status(db, game_id, lang), llm_calls=llm.calls, prompt_tokens=llm.prompt_tokens,
               completion_tokens=llm.completion_tokens, max_request_tokens=llm.max_request, models=llm.models,
               seconds=round(time.time() - t0, 1))
    return out


# ------------------------------------------------------------------------------------------------ job plumbing
def _active_job(db: Session, game_id: int, key: str) -> m.Job | None:
    db.rollback()
    for j in db.scalars(select(m.Job).where(m.Job.game_id == game_id, m.Job.type == m.JobType.content,
                                            m.Job.status.in_([m.JobState.queued, m.JobState.running]))):
        if (j.params_json or {}).get("cache_key") == key:
            return j
    return None


def enqueue(db: Session, game_id: int, lang: str = store.LANG, *, force: bool = False) -> str | None:
    """Queue ONE understanding job for the game unless the current version is complete (force=True: queue anyway) or a job
    for the same key is already queued/running. Returns the job id or None."""
    game = db.get(m.Game, game_id)
    if game is None:
        raise LookupError(game_id)
    if game.status != m.GameStatus.ready or not game.base_document_id:
        return None
    if not force and store.status(db, game_id, lang).get("current"):
        return None
    key = cache_key(game_id, lang)
    with _LOCK:
        if _active_job(db, game_id, key) is not None:
            return None
        return jobs.create_job(db, "content", game_id, {"kind": KIND, "lang": lang, "cache_key": key}).id


def handler(ctx) -> None:
    from ..deps import get_router
    router = PROVIDERS.get("router") or get_router()
    with ctx._factory() as db:
        out = run(db, router, ctx.game_id, ctx.params.get("lang") or store.LANG, report=ctx.report, log_fn=log.info)
    log.info("understanding job for game %s: %s", ctx.game_id,
             {k: out.get(k) for k in ("llm_calls", "seconds", "contexts", "game_model")})
