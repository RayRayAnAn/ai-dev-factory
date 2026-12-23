from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.accounts import can_access_project, current_account
from app.models import ProjectChatMessage, ProjectUpload, engine, get_session
from app.project_chat import run_leader_bridge

router = APIRouter(prefix="/api/projects", tags=["project-leader-chat"])


class ProjectChatPayload(BaseModel):
    message: str = Field(min_length=1)
    upload_ids: list[int] = Field(default_factory=list)


def _project_or_404(session: Session, project_id: int):
    from app.models import Project
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


def _check_access(request: Request, project) -> None:
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="project_not_visible_for_account")


def _uploads_in_project(session: Session, project_id: int, upload_ids: list[int]) -> list:
    if not upload_ids:
        return []
    rows = session.exec(
        select(ProjectUpload).where(ProjectUpload.id.in_(upload_ids), ProjectUpload.project_id == project_id)
    ).all()
    if len(rows) != len(set(upload_ids)):
        raise HTTPException(status_code=404, detail="attachment_not_in_project")
    by_id = {row.id: row for row in rows}
    return [by_id[uid] for uid in upload_ids]


def serialize_chat_message(row: ProjectChatMessage) -> dict:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "account_id": row.account_id,
        "role": row.role,
        "message_text": row.message_text,  # user text only; assistant body never persisted
        "upload_ids": json.loads(row.upload_ids_json or "[]"),
        "leader_profile": row.leader_profile,
        "session_id": row.session_id,
        "created_at": row.created_at.isoformat(),
    }


@router.post("/{project_id}/chat")
def project_leader_chat(
    project_id: int,
    payload: ProjectChatPayload,
    request: Request = ...,
    session: Session = Depends(get_session),
):
    project = _project_or_404(session, project_id)
    _check_access(request, project)
    uploads = _uploads_in_project(session, project_id, payload.upload_ids[:5])
    result = run_leader_bridge(session, project, uploads, payload.message)
    if result["status"] == "leader_profile_missing":
        raise HTTPException(status_code=409, detail="leader_profile_not_provisioned")
    if result["status"] != "ok":
        raise HTTPException(status_code=502, detail=f"leader_bridge_failed:{result.get('reason') or result['status']}")
    account = current_account(request)
    row = ProjectChatMessage(
        project_id=project_id,
        account_id=account.id if account else None,
        message_text=payload.message.strip(),
        upload_ids_json=json.dumps(payload.upload_ids[:5]),
        leader_profile=result.get("leader_profile"),
        session_id=result.get("session_id"),
    )
    session.add(row)
    session.commit()
    return {
        "status": "ok",
        "project_id": project_id,
        "answer": result.get("answer") or "",
        "session_id": result.get("session_id"),
        "leader_profile": result.get("leader_profile"),
        "workspace_root": result.get("workspace_root"),
        "usage": result.get("usage"),
        "assistant_text_persisted": False,
        "reason": "DB仅存用户消息+session；Hermes正文不复制",
    }


@router.get("/{project_id}/chat")
def project_chat_history(
    project_id: int,
    request: Request = ...,
    session: Session = Depends(get_session),
):
    project = _project_or_404(session, project_id)
    _check_access(request, project)
    rows = session.exec(
        select(ProjectChatMessage).where(ProjectChatMessage.project_id == project_id)
        .order_by(ProjectChatMessage.id.desc())  # type: ignore[attr-defined]
    ).all()
    return {
        "status": "ok",
        "project_id": project_id,
        "count": len(rows),
        "items": [serialize_chat_message(row) for row in rows],
        "assistant_text_persisted": False,
    }
