from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session, utcnow
from app.models import JobQueue, JobQueueCreate

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

JOB_TYPES = {"compress", "prompt_optimize", "commit_message"}
TERMINAL_STATES = {"done", "failed", "cancelled"}


def serialize_job(item: JobQueue) -> dict[str, Any]:
    try:
        payload = json.loads(item.payload_json or "{}")
    except json.JSONDecodeError:
        payload = {}
    return {
        "id": item.id,
        "job_type": item.job_type,
        "status": item.status,
        "retry_count": item.retry_count,
        "cancel_requested": item.cancel_requested,
        "payload": payload if isinstance(payload, dict) else {},
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


@router.get("/config")
def jobs_config():
    return {
        "status": "ok",
        "runner_enabled": False,
        "reason": "持久 job runner 未接入；队列登记 only，不伪造执行/完成。",
        "job_types": sorted(JOB_TYPES),
    }


@router.post("", status_code=201)
def create_job(payload: JobQueueCreate, session: Session = Depends(get_session)):
    job_type = payload.job_type.strip().lower()
    if job_type not in JOB_TYPES:
        raise HTTPException(status_code=422, detail="job_type 必须是 compress/prompt_optimize/commit_message")
    job = JobQueue(job_type=job_type, status="queued")
    session.add(job)
    session.commit()
    session.refresh(job)
    return {**serialize_job(job), "runner_enabled": False}


@router.get("")
def list_jobs(status: Optional[str] = None, session: Session = Depends(get_session)):
    statement = select(JobQueue).order_by(JobQueue.id.desc())
    if status:
        statement = statement.where(JobQueue.status == status.strip().lower())
    items = session.exec(statement).all()
    return {"status": "ok", "count": len(items), "runner_enabled": False,
            "items": [serialize_job(item) for item in items]}


@router.patch("/{job_id}/cancel")
def cancel_job(job_id: int, session: Session = Depends(get_session)):
    job = session.get(JobQueue, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job不存在")
    if job.status in TERMINAL_STATES:
        raise HTTPException(status_code=409, detail="job_already_terminal")
    job.cancel_requested = True
    job.status = "cancelled"
    job.updated_at = utcnow()
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)


@router.patch("/{job_id}/retry")
def retry_job(job_id: int, session: Session = Depends(get_session)):
    job = session.get(JobQueue, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job不存在")
    if job.status not in {"failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="job_not_retryable")
    job.retry_count += 1
    job.cancel_requested = False
    job.status = "queued"
    job.updated_at = utcnow()
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)
