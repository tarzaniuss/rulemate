"""Content prewarm after `ready`, job dedup across tabs, two workers without double execution (fake LLM)."""
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from rulesapp import models as m
from rulesapp import prewarm
from rulesapp.config import get_settings
from rulesapp.content import quiz, service
from rulesapp.db import get_engine
from rulesapp.ingest import pipeline
from rulesapp.jobs.worker import HANDLERS, Worker
from test_content import db, world  # noqa: F401  (fixtures)


def _jobs(db, gid):
    db.rollback()
    return list(db.scalars(select(m.Job).where(m.Job.game_id == gid, m.Job.type == m.JobType.content)))


def test_prewarm_after_ready_and_idempotent(world, db, monkeypatch):
    _app, _c, gid, calls, _ = world
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    monkeypatch.setattr(get_settings(), "CONTENT_PREWARM", False)
    pipeline._prewarm_content(factory, gid)
    assert _jobs(db, gid) == []                       # disabled -> nothing
    monkeypatch.setattr(get_settings(), "CONTENT_PREWARM", True)
    pipeline._prewarm_content(factory, gid, "en")
    js = _jobs(db, gid)
    assert sorted((j.params_json["kind"], j.params_json["lang"]) for j in js) == [("overview", "en"), ("quiz", "en")]
    assert all(j.params_json["docs"] == [] and j.params_json["prewarm"] for j in js)
    pipeline._prewarm_content(factory, gid, "en")    # repeated -> no duplicates (already queued)
    assert len(_jobs(db, gid)) == 2
    # two workers run the queue: every job exactly once
    ws = [Worker(0.05, HANDLERS) for _ in range(2)]
    ts = [threading.Thread(target=lambda w=w: [None for _ in iter(w.run_one, False)]) for w in ws]
    [t.start() for t in ts]
    [t.join() for t in ts]
    n = len(calls)                  # overview (1 call) + quiz bank (split calls over parts of the rules + top-ups)
    assert 1 + 2 <= n <= 1 + quiz.MAX_CALLS
    assert {j.status.value for j in _jobs(db, gid)} == {"done"}
    pipeline._prewarm_content(factory, gid, "en")    # cached -> nothing new
    assert len(_jobs(db, gid)) == 2 and len(calls) == n     # idempotent: no new calls


def test_prewarm_default_lang_uk(world, db):
    _app, _c, gid, _calls, _ = world
    assert len(service.enqueue_prewarm(db, gid)) == 2
    assert sorted((j.params_json["kind"], j.params_json["lang"]) for j in _jobs(db, gid)) == [
        ("overview", "uk"), ("quiz", "uk")]


def test_prewarm_cap_and_not_ready(world, db):
    _app, _c, gid, _calls, _ = world
    assert len(service.enqueue_prewarm(db, gid, langs=("uk", "en"), max_jobs=3)) == 3
    assert service.enqueue_prewarm(db, gid, max_jobs=3) == []   # cap counts existing prewarm jobs
    g = db.get(m.Game, gid)
    g.status = m.GameStatus.preparing
    db.commit()
    import pytest
    with pytest.raises(service.GameNotReady):
        service.enqueue_prewarm(db, gid, max_jobs=9)


def test_parallel_requests_share_one_job(world, db):
    _app, c, gid, calls, _ = world
    url = f"/api/games/{gid}/content/overview?lang=uk"
    with ThreadPoolExecutor(8) as ex:
        ids = {r.json()["job_id"] for r in ex.map(lambda _: c.get(url), range(8))}
    assert len(ids) == 1
    assert len(_jobs(db, gid)) == 1


def test_prewarm_cli(world, db, capsys):
    _app, _c, gid, _calls, _ = world
    assert prewarm.main(["--game", str(gid)]) == 0
    assert "queued 2" in capsys.readouterr().out
    assert prewarm.main(["--game", str(gid)]) == 0
    assert "queued 0" in capsys.readouterr().out
    assert db.scalar(select(func.count()).select_from(m.Job).where(m.Job.game_id == gid)) == 2
