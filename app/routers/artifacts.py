from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.db import get_session
from app.models import TaskArtifact, TaskArtifactCreate

router = APIRouter(prefix="/api/task-artifacts", tags=["artifacts"])

REQUIRED_EVIDENCE = ["commit_sha", "diff_path", "test_log", "pipeline_url", "coverage"]


def serialize_artifact(item: TaskArtifact) -> dict[str, Any]:
    try:
        missing = json.loads(item.missing_json or "[]")
    except json.JSONDecodeError:
        missing = []
    return {
        "id": item.id,
        "task_id": item.task_id,
        "project_id": item.project_id,
        "commit_sha": item.commit_sha,
        "diff_path": item.diff_path,
        "test_log": item.test_log,
        "pipeline_url": item.pipeline_url,
        "coverage": item.coverage,
        "evidence_status": item.evidence_status,
        "missing_evidence": missing if isinstance(missing, list) else [],
        "created_at": item.created_at.isoformat(),
    }


def evidence_report(payload: TaskArtifactCreate) -> tuple[str, list[str]]:
    values = {
        "commit_sha": (payload.commit_sha or "").strip(),
        "diff_path": (payload.diff_path or "").strip(),
        "test_log": (payload.test_log or "").strip(),
        "pipeline_url": (payload.pipeline_url or "").strip(),
        "coverage": payload.coverage,
    }
    missing = [name for name in REQUIRED_EVIDENCE if values[name] in ("", None)]
    return ("complete" if not missing else "incomplete"), missing


@router.post("", status_code=201)
def create_artifact(payload: TaskArtifactCreate, session: Session = Depends(get_session)):
    task_id = payload.task_id.strip()
    if not task_id:
        raise HTTPException(status_code=422, detail="task_id_required")
    evidence_status, missing = evidence_report(payload)
    artifact = TaskArtifact(
        task_id=task_id,
        project_id=payload.project_id,
        commit_sha=(payload.commit_sha or "").strip() or None,
        diff_path=(payload.diff_path or "").strip() or None,
        test_log=(payload.test_log or "").strip() or None,
        pipeline_url=(payload.pipeline_url or "").strip() or None,
        coverage=payload.coverage,
        evidence_status=evidence_status,
        missing_json=json.dumps(missing, ensure_ascii=False),
    )
    session.add(artifact)
    session.commit()
    session.refresh(artifact)
    return serialize_artifact(artifact)


@router.get("")
def list_artifacts(
    task_id: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
):
    statement = select(TaskArtifact).order_by(TaskArtifact.created_at.desc(), TaskArtifact.id.desc())
    if task_id:
        statement = statement.where(TaskArtifact.task_id == task_id.strip())
    if project_id is not None:
        statement = statement.where(TaskArtifact.project_id == project_id)
    items = session.exec(statement.limit(limit)).all()
    return {"status": "ok", "count": len(items), "items": [serialize_artifact(item) for item in items]}
