from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import __version__
from .config import get_settings
from .db import get_engine
from .deps import LIMITS_SYSTEM
from .schemas_api import StatusResponse


def _models() -> list[str]:
    import yaml
    cfg = yaml.safe_load(LIMITS_SYSTEM.read_text(encoding="utf-8"))
    return sorted({m for p in cfg["providers"].values() for m in p["models"]})


def _db_ok() -> bool:
    try:
        with get_engine().connect() as c:
            c.execute(text("select 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


def _qdrant_ok(url: str) -> bool:
    import httpx
    try:
        return httpx.get(f"{url}/healthz", timeout=2).status_code == 200
    except Exception:  # noqa: BLE001
        return False


def _warmup() -> None:
    """Load bge-m3 and the reranker once, so the first question is not slow."""
    import logging
    import time
    t0 = time.time()
    try:
        from .ingest import indexer
        from .qa import retrieval
        indexer.default_encoder()
        retrieval.default_rerank()
        logging.getLogger("rulesapp").info("models warmed up in %.1fs", time.time() - t0)
    except Exception:  # noqa: BLE001
        logging.getLogger("rulesapp").exception("warmup failed (models will load on first question)")


def _retry_scans() -> None:
    """Scans marked unsupported before OCR was installed are prepared again (ingest.pipeline.requeue_unrecognised_scans)."""
    import logging

    from sqlalchemy.orm import Session
    try:
        from .db import get_engine
        from .ingest.pipeline import requeue_unrecognised_scans
        with Session(get_engine()) as db:
            requeue_unrecognised_scans(db)
    except Exception:  # noqa: BLE001
        logging.getLogger("rulesapp").exception("OCR retry of old scans failed")


def create_app() -> FastAPI:
    s = get_settings()
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        workers = []
        if s.RULESAPP_LLM == "real":
            import litellm  # noqa: F401  # import once, before threads start (parallel first import can deadlock)
        if s.JOBS_WORKER_ENABLED:
            from .jobs import Worker
            for i in range(max(1, s.JOBS_WORKERS)):
                w = Worker(name=f"jobs-worker-{i}")
                w.start(requeue=(i == 0))
                workers.append(w)
            if s.OCR_ENABLED:
                import threading
                threading.Thread(target=_retry_scans, name="ocr-retry", daemon=True).start()
        if s.WARMUP_MODELS:
            import threading
            threading.Thread(target=_warmup, name="warmup", daemon=True).start()
        yield
        for w in workers:
            w.stop()

    app = FastAPI(title="rulesapp", version=__version__, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=s.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"],
                       allow_credentials=True)

    @app.get("/api/status", response_model=StatusResponse, tags=["status"])
    def status() -> dict:
        return {"version": __version__, "llm_mode": s.RULESAPP_LLM, "models": _models(),
                "db": "ok" if _db_ok() else "error", "qdrant": "ok" if _qdrant_ok(s.QDRANT_URL) else "error"}

    from .api_stubs import ROUTERS  # replace with real routers module by module
    from .catalog.api import router as catalog_router
    from .games.api import router as games_router
    from .jobs.api import router as jobs_router
    from .pdf.api import router as pdf_router
    from .qa.api import router as qa_router
    from .content.api import router as content_router
    app.include_router(content_router)  # real /content/overview first; other kinds fall through to the stubs
    for r in ROUTERS:
        if r.tags not in (["jobs"], ["catalog"], ["pdf"], ["qa"]):  # jobs, catalog, pdf, qa: real routers below
            app.include_router(r)
    app.include_router(jobs_router)
    app.include_router(catalog_router)
    app.include_router(games_router)  # POST /games, GET /games/{id}; PATCH /documents still a stub
    app.include_router(pdf_router)
    app.include_router(qa_router)
    from .conversations.api import router as conversations_router
    app.include_router(conversations_router)
    from .voice.api import router as voice_router
    app.include_router(voice_router)
    from .users.api import router as users_router
    app.include_router(users_router)
    from .webfallback.api import router as web_router
    app.include_router(web_router)  # always registered; answers 404 web_fallback_disabled while the switch is off
    return app


app = create_app()
