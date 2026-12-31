from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.accounts import can_access_project, current_account
from app.models import AgentProfile, ProjectChatMessage, ProjectChatReply, ProjectUpload, engine, get_session
from app.project_chat import leader_profile_for, run_leader_bridge, run_project_agent_bridge

router = APIRouter(prefix="/api/projects", tags=["project-member-chat"])


class ProjectChatPayload(BaseModel):
    message: str = Field(min_length=1)
    upload_ids: list[int] = Field(default_factory=list)
    agent_code: str | None = None  # selected project roster member; absent -> default PM leader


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


def serialize_chat_reply(row: ProjectChatReply) -> dict:
    usage = {}
    try:
        usage = json.loads(row.usage_json or "{}")
    except ValueError:
        usage = {}
    return {
        "id": row.id,
        "project_id": row.project_id,
        "user_message_id": row.user_message_id,
        "agent_profile_code": row.agent_profile_code,
        "hermes_profile": row.hermes_profile,
        "role": "assistant",
        "message_text": row.answer_text,  # persisted only after successful verified CLI call
        "session_id": row.session_id,
        "usage": usage if isinstance(usage, dict) else {},
        "created_at": row.created_at.isoformat(),
    }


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
def project_member_chat(
    project_id: int,
    payload: ProjectChatPayload,
    request: Request = ...,
    session: Session = Depends(get_session),
):
    project = _project_or_404(session, project_id)
    _check_access(request, project)
    uploads = _uploads_in_project(session, project_id, payload.upload_ids[:5])
    selected: AgentProfile | None = None
    if (payload.agent_code or "").strip():
        selected = session.exec(
            select(AgentProfile).where(
                AgentProfile.project_id == project.id,
                AgentProfile.code == payload.agent_code.strip(),
            )
        ).first()
        if selected is None:
            raise HTTPException(status_code=404, detail="project_agent_not_found")
        result = run_project_agent_bridge(session, project, selected, uploads, payload.message)
    else:
        result = run_leader_bridge(session, project, uploads, payload.message)
    if result["status"] == "agent_profile_missing":
        raise HTTPException(status_code=409, detail="agent_profile_not_provisioned")
    if result["status"] == "leader_profile_missing":
        raise HTTPException(status_code=409, detail="leader_profile_not_provisioned")
    if result["status"] != "ok":
        raise HTTPException(status_code=502, detail=f"{result.get('status') or 'chat_bridge_failed'}:{result.get('reason') or ''}")
    account = current_account(request)
    row = ProjectChatMessage(
        project_id=project.id,
        account_id=account.id if account else None,
        message_text=payload.message.strip(),
        upload_ids_json=json.dumps(payload.upload_ids[:5]),
        leader_profile=(result.get("hermes_profile") or result.get("leader_profile")),
        session_id=result.get("session_id"),
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError:
        raise HTTPException(status_code=500, detail="chat_user_message_persist_failed") from None
    default_leader = leader_profile_for(session, project.id)
    agent_code = selected.code if selected is not None else (default_leader.code if default_leader else "project-leader")
    reply = ProjectChatReply(
        project_id=project.id,
        user_message_id=row.id or 0,
        agent_profile_code=agent_code,
        hermes_profile=(result.get("hermes_profile") or result.get("leader_profile")),
        answer_text=result.get("answer") or "",
        session_id=result.get("session_id"),
        usage_json=json.dumps(result.get("usage") or {}, ensure_ascii=False),
    )
    session.add(reply)
    try:
        session.commit()
    except IntegrityError:
        raise HTTPException(status_code=500, detail="chat_reply_persist_failed") from None
    return {
        "status": "ok",
        "project_id": project.id,
        "answer": result.get("answer") or "",
        "session_id": result.get("session_id"),
        "leader_profile": (result.get("hermes_profile") or result.get("leader_profile")),
        "agent_code": agent_code,
        "workspace_root": result.get("workspace_root"),
        "usage": result.get("usage"),
        "assistant_text_persisted": True,
        "reason": "成功桥接后用户消息+助手回答均入DB；正文来自真实CLI stdout",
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
        select(ProjectChatMessage).where(ProjectChatMessage.project_id == project.id)
        .order_by(ProjectChatMessage.id.desc())  # type: ignore[attr-defined]
    ).all()
    replies = session.exec(
        select(ProjectChatReply).where(ProjectChatReply.project_id == project.id)
    ).all()
    by_message = {reply.user_message_id: reply for reply in replies}
    items = []
    for row in rows:
        item = serialize_chat_message(row)
        reply = by_message.get(row.id)
        if reply is not None:
            item["reply"] = serialize_chat_reply(reply)
        items.append(item)
    return {
        "status": "ok",
        "project_id": project.id,
        "count": len(rows),
        "items": items,
        "assistant_text_persisted": True,
    }
