"""Job queue service (SPEC section 8, table `jobs`). All functions take a Session and commit."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Job, JobState, JobType


def create_job(db: Session, type: str, game_id: int | None = None, params: dict[str, Any] | None = None) -> Job:
    job = Job(id=uuid.uuid4().hex, type=JobType(type), game_id=game_id, params_json=params,
              status=JobState.queued, progress=0)
    db.add(job)
    db.commit()
    return job


def get_job(db: Session, job_id: str) -> Job | None:
    return db.get(Job, job_id)


def update_progress(db: Session, job_id: str, progress: int, step: str | None = None) -> None:
    progress = max(0, min(100, int(progress)))
    db.execute(update(Job).where(Job.id == job_id).values(progress=progress, step=step))
    db.commit()


def finish_job(db: Session, job_id: str, step: str | None = None) -> None:
    vals: dict[str, Any] = {"status": JobState.done, "progress": 100, "error": None}
    if step is not None:
        vals["step"] = step
    db.execute(update(Job).where(Job.id == job_id).values(**vals))
    db.commit()


def fail_job(db: Session, job_id: str, error: str) -> None:
    db.execute(update(Job).where(Job.id == job_id).values(status=JobState.failed, error=error[:4000]))
    db.commit()


def requeue_running(db: Session) -> int:
    """Crash recovery: `running` jobs left behind go back to `queued`."""
    res = db.execute(update(Job).where(Job.status == JobState.running).values(status=JobState.queued))
    db.commit()
    return res.rowcount or 0


def claim_next(db: Session) -> Job | None:
    """Atomically take the oldest queued job and mark it running (FOR UPDATE SKIP LOCKED)."""
    job = db.execute(select(Job).where(Job.status == JobState.queued)
                     .order_by(Job.created_at, Job.id).limit(1).with_for_update(skip_locked=True)).scalar_one_or_none()
    if job is None:
        db.rollback()
        return None
    job.status = JobState.running
    job.error = None
    db.commit()
    return job
