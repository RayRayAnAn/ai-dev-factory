from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session as DbSession, select

from app.db import get_session
from app.execution.base import BackendUnavailable
from app.execution.config import ALLOWED_BACKENDS, default_backend_type
from app.execution.hermes_backend import HermesExecutionBackend, event_payload_json
from app.execution.openhands_adapter import OpenHandsAgentServerAdapter
from app.models import ExecutionEvent, ExecutionSession, ExecutionSessionCreate, Project

router = APIRouter(prefix="/api/execution", tags=["execution"])


def _backend_unavailable(exc: BackendUnavailable) -> HTTPException:
    status = 404 if exc.code == "hermes_task_not_found" else 400
    if exc.code in {
        "kanban_db_unavailable",
        "kanban_schema_mismatch",
        "openhands_backend_disabled",
        "openhands_session_key_missing",
        "openhands_profile_unconfigured",
        "openhands_profiles_unreadable",
        "openhands_active_profile_missing",
        "openhands_auth_failed",
        "openhands_unreachable",
    }:
        status = 409
    return HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})


def _event_dict(event: ExecutionEvent) -> dict:
    try:
        payload = json.loads(event.payload_json)
    except json.JSONDecodeError:
        payload = {"_unparseable": True}
    return {
        "id": event.id,
        "session_id": event.session_id,
        "seq": event.seq,
        "event_type": event.event_type,
        "payload": payload,
        "artifact_ref": event.artifact_ref,
        "created_at": event.created_at.isoformat(),
    }


@router.get("/config")
def execution_config():
    adapter = OpenHandsAgentServerAdapter()
    return {
        "default_backend": default_backend_type(),
        "allowed_backends": sorted(ALLOWED_BACKENDS),
        "openhands": {
            "enabled_for_execution": adapter.enabled,
            "url": adapter.base_url,
            "version_pin": adapter.version_pin,
            "session_key_configured": bool(adapter.session_key),
        },
    }


@router.get("/openhands/probe")
def openhands_probe():
    """Read-only probe; does not require execution opt-in or create a conversation."""
    return OpenHandsAgentServerAdapter().probe()


@router.post("/sessions", status_code=201)
def create_execution_session(
    payload: ExecutionSessionCreate,
    db_session: DbSession = Depends(get_session),
):
    project = db_session.get(Project, payload.project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")

    backend_type = (payload.backend_type or default_backend_type()).strip().lower()
    if backend_type not in ALLOWED_BACKENDS:
        raise HTTPException(status_code=400, detail=f"不支持 backend_type={backend_type}")
    workspace_path = Path(project.workspace_root)

    if backend_type == "hermes":
        adapter: HermesExecutionBackend | OpenHandsAgentServerAdapter = HermesExecutionBackend()
    else:
        adapter = OpenHandsAgentServerAdapter()

    try:
        ref = adapter.create(payload.task_id, workspace_path)
    except BackendUnavailable as exc:
        raise _backend_unavailable(exc) from None

    record = ExecutionSession(
        project_id=project.id,
        task_id=ref.task_id,
        backend_type=ref.backend_type,
        external_session_id=ref.external_session_id,
        workspace_path=str(ref.workspace_path) if ref.workspace_path else None,
        status=ref.status,
    )
    db_session.add(record)
    db_session.flush()
    events = adapter.initial_events(ref)
    for seq, event in enumerate(events):
        db_session.add(
            ExecutionEvent(
                session_id=record.id,
                seq=seq,
                event_type=event.event_type,
                payload_json=event_payload_json(event),
                artifact_ref=event.artifact_ref,
            )
        )
    db_session.commit()
    db_session.refresh(record)
    event_rows = db_session.exec(
        select(ExecutionEvent).where(ExecutionEvent.session_id == record.id)
    ).all()
    return {"session": record.model_dump(mode="json"), "events": [_event_dict(e) for e in event_rows]}


@router.get("/sessions")
def list_execution_sessions(
    project_id: Optional[int] = Query(default=None),
    db_session: DbSession = Depends(get_session),
):
    statement = select(ExecutionSession).order_by(ExecutionSession.id.desc())
    if project_id is not None:
        statement = statement.where(ExecutionSession.project_id == project_id)
    return [row.model_dump(mode="json") for row in db_session.exec(statement).all()]


@router.get("/sessions/{session_id}")
def get_execution_session(session_id: int, db_session: DbSession = Depends(get_session)):
    record = db_session.get(ExecutionSession, session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="执行会话不存在")
    return record.model_dump(mode="json")


@router.get("/sessions/{session_id}/events")
def list_execution_events(session_id: int, db_session: DbSession = Depends(get_session)):
    record = db_session.get(ExecutionSession, session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="执行会话不存在")
    rows = db_session.exec(
        select(ExecutionEvent)
        .where(ExecutionEvent.session_id == session_id)
        .order_by(ExecutionEvent.seq, ExecutionEvent.id)
    ).all()
    return [_event_dict(e) for e in rows]
