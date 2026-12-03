import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.config import get_settings
from rulesapp.db import Base, get_engine
from rulesapp.jobs import service
from rulesapp.jobs.worker import Worker


@pytest.fixture()
def db():
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        yield s


def _wait(db, job_id, states=("done", "failed"), t=10):
    end = time.time() + t
    while time.time() < end:
        db.expire_all()
        j = service.get_job(db, job_id)
        if j.status.value in states:
            return j
        time.sleep(0.05)
    raise AssertionError("timeout")


def _run(db, job, handlers):
    w = Worker(0.05, handlers)
    w.start()
    try:
        return _wait(db, job.id)
    finally:
        w.stop()


def test_job_runs_with_progress(db):
    seen = []

    def h(ctx):
        ctx.report(40, "half")
        with Session(get_engine()) as s:
            j = service.get_job(s, ctx.job_id)
            seen.append((j.status.value, j.progress, j.step))
        assert ctx.params == {"a": 1}

    j = _run(db, service.create_job(db, "classify", None, {"a": 1}), {"classify": h})
    assert j.status.value == "done" and j.progress == 100
    assert seen == [("running", 40, "half")]


def test_handler_error_marks_failed(db):
    def h(ctx):
        raise ValueError("boom")

    j = _run(db, service.create_job(db, "content"), {"content": h})
    assert j.status.value == "failed" and "boom" in j.error


def test_running_job_resumes_after_crash(db):
    j = service.create_job(db, "prepare_game")
    j.status = m.JobState.running
    j.progress = 50
    db.commit()
    calls = []
    j = _run(db, j, {"prepare_game": lambda ctx: calls.append(ctx.job_id)})
    assert j.status.value == "done" and calls == [j.id]


def test_no_double_execution(db):
    calls = []
    lock = threading.Lock()

    def h(ctx):
        time.sleep(0.05)
        with lock:
            calls.append(ctx.job_id)

    ids = [service.create_job(db, "classify").id for _ in range(6)]
    ws = [Worker(0.05, {"classify": h}) for _ in range(2)]

    def loop(w):
        while w.run_one():
            pass

    ts = [threading.Thread(target=loop, args=(w,)) for w in ws]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(calls) == sorted(ids)


def test_get_job_endpoint(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "JOBS_WORKER_ENABLED", False)
    from rulesapp.main import create_app
    j = service.create_job(db, "classify", None, None)
    with TestClient(create_app()) as c:
        r = c.get(f"/api/jobs/{j.id}")
        assert r.status_code == 200
        assert r.json() == {"id": j.id, "type": "classify", "status": "queued", "progress": 0,
                            "step": None, "error": None, "game_id": None}
        assert c.get("/api/jobs/nope").status_code == 404
