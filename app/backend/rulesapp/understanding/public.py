"""Read-only understanding status for the UI (GET /api/games, GET /api/games/{id}). No LLM, cheap DB reads."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from . import store

_ACTIVE = (m.JobState.queued, m.JobState.running)


def _jobs_by_game(db: Session, game_ids: list[int]) -> dict[int, list[m.Job]]:
    out: dict[int, list[m.Job]] = {}
    if not game_ids:
        return out
    rows = db.scalars(select(m.Job).where(m.Job.game_id.in_(game_ids), m.Job.type == m.JobType.content)
                      .order_by(m.Job.created_at.desc())).all()
    for j in rows:
        if (j.params_json or {}).get("kind") == "understanding":
            out.setdefault(j.game_id, []).append(j)
    return out


def understanding_for(db: Session, games: list[m.Game]) -> dict[int, S.UnderstandingStatus]:
    jobs = _jobs_by_game(db, [g.id for g in games])
    res: dict[int, S.UnderstandingStatus] = {}
    for g in games:
        js = jobs.get(g.id, [])
        active = next((j for j in js if j.status in _ACTIVE), None)
        if active is not None:
            res[g.id] = S.UnderstandingStatus(status="building", progress=int(active.progress or 0))
            continue
        try:
            complete = bool(store.status(db, g.id).get("complete"))
        except Exception:  # noqa: BLE001  (status is informational; never break the games list)
            complete = False
        if complete:
            res[g.id] = S.UnderstandingStatus(status="ready")
        elif js and js[0].status == m.JobState.failed:
            res[g.id] = S.UnderstandingStatus(status="failed")
        else:
            res[g.id] = S.UnderstandingStatus(status="missing")
    return res
