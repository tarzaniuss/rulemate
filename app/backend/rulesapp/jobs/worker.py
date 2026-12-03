"""Background worker: a thread inside the backend process.

Handlers in HANDLERS[type] are called as handler(ctx). They MUST be idempotent: after a crash a job
that was `running` is re-queued and executed again from the start.
"""
from __future__ import annotations

import logging
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import sessionmaker

from ..db import get_engine
from . import service

log = logging.getLogger("rulesapp.jobs")


@dataclass
class JobContext:
    job_id: str
    type: str
    game_id: int | None
    params: dict[str, Any]
    _factory: Any = None

    def report(self, progress: int, step: str | None = None) -> None:
        with self._factory() as db:
            service.update_progress(db, self.job_id, progress, step)


Handler = Callable[[JobContext], None]


def _noop(ctx: JobContext) -> None:
    ctx.report(100, "noop")


# Real handlers are registered by S1.4 (prepare_game), S1.5 (classify), S4 (content).
HANDLERS: dict[str, Handler] = {"prepare_game": _noop, "classify": _noop, "content": _noop}

from ..ingest import prepare_game_handler  # noqa: E402  (ingest does not import the worker at runtime)

from ..games import classify_handler  # noqa: E402

HANDLERS["classify"] = classify_handler  # S1.5b
from ..content.service import content_handler  # noqa: E402

HANDLERS["content"] = content_handler  # S4.1
HANDLERS["prepare_game"] = prepare_game_handler  # S1.4a: stages 1-3; S1.4b adds embeddings/Qdrant


class Worker:
    def __init__(self, poll_interval: float = 0.5, handlers: dict[str, Handler] | None = None,
                 name: str = "jobs-worker"):
        self.name = name
        self.poll_interval = poll_interval
        self.handlers = handlers if handlers is not None else HANDLERS
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._factory = sessionmaker(bind=get_engine(), expire_on_commit=False)

    def start(self, requeue: bool = True) -> None:
        """requeue=True only for the first worker at process start (others would re-queue its running job)."""
        if requeue:
            with self._factory() as db:
                n = service.requeue_running(db)
            if n:
                log.info("requeued %d interrupted jobs", n)
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name=self.name, daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)
            self._thread = None

    def run_one(self) -> bool:
        with self._factory() as db:
            job = service.claim_next(db)
        if job is None:
            return False
        ctx = JobContext(job.id, job.type.value, job.game_id, dict(job.params_json or {}), self._factory)
        try:
            self.handlers[ctx.type](ctx)
        except Exception as e:  # noqa: BLE001
            log.error("job %s failed: %s", job.id, traceback.format_exc())
            with self._factory() as db:
                service.fail_job(db, job.id, f"{type(e).__name__}: {e}")
        else:
            with self._factory() as db:
                service.finish_job(db, job.id)
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if self.run_one():
                    continue
            except Exception:  # noqa: BLE001 - DB hiccup: keep the thread alive
                log.exception("worker loop error")
            self._stop.wait(self.poll_interval)
