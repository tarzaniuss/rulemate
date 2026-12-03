from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import schemas_api as S
from ..db import get_session
from . import service

router = APIRouter(prefix="/api", tags=["jobs"])


@router.get("/jobs/{job_id}", response_model=S.JobStatus)
def get_job(job_id: str, db: Session = Depends(get_session)):
    job = service.get_job(db, job_id)
    if job is None:
        raise HTTPException(404, "job not found")
    return {"id": job.id, "type": job.type.value, "status": job.status.value, "progress": job.progress,
            "step": job.step, "error": job.error, "game_id": job.game_id}
