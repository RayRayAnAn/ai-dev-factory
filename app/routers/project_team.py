from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, select

from app.accounts import can_access_project
from app.db import get_session
from app.hermes_lifecycle import remove_agent_hermes_state
from app.models import AgentProfile, AgentProfileCreate, Project, ProjectAgentBinding, RoleTemplate, engine
from app.routers.agents import serialize_agent
from app.routers.role_templates import _seed_defaults

router = APIRouter(prefix="/api/projects", tags=["project-teams"])

PROJECT_ROLES = {
    "commander",
    "dev-ray",
    "product-manager",
    "dev-master",
    "test-master",
    "code-reviewer",
    "ci-runner",
}


class TeamAgentUpdate(SQLModel):
    leader_flag: Optional[bool] = None
    role_code: Optional[str] = None


def _project_or_404(session: Session, project_id: int, request: Request) -> Project:
    project = session.get(Project, project_id)
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    return project


def _project_agents(session: Session, project_id: int) -> list[AgentProfile]:
    statement = select(AgentProfile).where(AgentProfile.project_id == project_id)
    return sorted(session.exec(statement).all(), key=lambda item: (not item.leader_flag, item.id or 0))


def _has_other_leader(session: Session, project_id: int, exclude_id: Optional[int] = None) -> bool:
    statement = select(AgentProfile).where(
        AgentProfile.project_id == project_id,
        AgentProfile.leader_flag == True,  # noqa: E712
    )
    for profile in session.exec(statement).all():
        if exclude_id is None or profile.id != exclude_id:
            return True
    return False


@router.get("/{project_id}/agents")
def list_project_agents(project_id: int, request: Request):
    with Session(engine, expire_on_commit=False) as session:
        _project_or_404(session, project_id, request)
        profiles = _project_agents(session, project_id)
    return {"status": "ok", "count": len(profiles), "items": [serialize_agent(item) for item in profiles]}


@router.post("/{project_id}/agents", status_code=201)
def create_project_agent(project_id: int, payload: AgentProfileCreate, request: Request):
    role_code = (payload.role_code or payload.template_code or "").strip()
    if role_code not in PROJECT_ROLES:
        raise HTTPException(status_code=422, detail=f"项目角色未知：{role_code or 'empty'}；允许 {sorted(PROJECT_ROLES)}")
    with Session(engine, expire_on_commit=False) as session:
        project = _project_or_404(session, project_id, request)
        if payload.leader_flag and _has_other_leader(session, project_id):
            raise HTTPException(status_code=409, detail="该项目已有 leader；一个项目只允许一个 leader")
        _seed_defaults(session)
        template = session.exec(
            select(RoleTemplate).where(RoleTemplate.code == (payload.template_code or role_code))
        ).first()
        bound_id = payload.bound_account_id if payload.bound_account_id is not None else project.owner_account_id
        if bound_id != project.owner_account_id:
            raise HTTPException(status_code=422, detail="当前MVP只允许绑定项目 owner 账号")
        record = AgentProfile(
            code=payload.code.strip(),
            name=payload.name or (template.name if template else role_code),
            role_description=payload.role_description or (template.role_description if template else ""),
            template_code=payload.template_code,
            project_id=project_id,
            leader_flag=payload.leader_flag,
            role_code=role_code,
            model_profile_id=payload.model_profile_id,
            skills_json=payload.skills_json or (template.skills_json if template else "[]"),
            tools_json=payload.tools_json or (template.tools_json if template else "[]"),
            mcp_json=payload.mcp_json or (template.mcp_json if template else "[]"),
            api_key_env=(payload.api_key_env or "").strip() or None,
            status="unlinked",  # no live spawn claim until verified
        )
        session.add(record)
        try:
            session.flush()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="AgentProfile code 已存在") from None
        session.add(ProjectAgentBinding(
            project_id=project_id,
            agent_profile_id=record.id or 0,
            bound_account_id=bound_id,
            soul_md=(payload.soul_md or "").strip(),
        ))
        try:
            session.commit()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="AgentProfile code 已存在") from None
    return {"status": "created", "spawn_supported": False, "item": serialize_agent(record)}


@router.patch("/{project_id}/agents/{agent_id}")
def update_project_agent(project_id: int, agent_id: int, payload: TeamAgentUpdate, request: Request):
    with Session(engine, expire_on_commit=False) as session:
        _project_or_404(session, project_id, request)
        profile = session.get(AgentProfile, agent_id)
        if profile is None or profile.project_id != project_id:
            raise HTTPException(status_code=404, detail="项目 Agent 不存在")
        if payload.role_code is not None:
            role = payload.role_code.strip()
            if role not in PROJECT_ROLES:
                raise HTTPException(status_code=422, detail=f"项目角色未知：{role}")
            profile.role_code = role
        if payload.leader_flag is True:
            if _has_other_leader(session, project_id, exclude_id=agent_id):
                raise HTTPException(status_code=409, detail="该项目已有 leader；一个项目只允许一个 leader")
            profile.leader_flag = True
        elif payload.leader_flag is False:
            profile.leader_flag = False
        session.add(profile)
        session.commit()
    return {"status": "updated", "item": serialize_agent(profile)}


@router.delete("/{project_id}/agents/{agent_id}")
def delete_project_agent(
    project_id: int,
    agent_id: int,
    request: Request,
    confirm: Optional[str] = Query(None),
):
    with Session(engine, expire_on_commit=False) as session:
        project = _project_or_404(session, project_id, request)
        profile = session.get(AgentProfile, agent_id)
        if profile is None or profile.project_id != project_id:
            raise HTTPException(status_code=404, detail="项目 Agent 不存在")
        expected = (confirm or "").strip()
        if expected != profile.code:
            raise HTTPException(status_code=409, detail="team_delete_confirmation_required")
        if profile.leader_flag and not _has_other_leader(session, project_id, exclude_id=agent_id):
            raise HTTPException(status_code=409, detail="leader_reassign_required：先提拔另一成员为 leader 再删")
        lifecycle = remove_agent_hermes_state(session, project_id, profile)
        namespace = profile.hermes_profile
        session.delete(profile)
        session.commit()
    return {
        "status": "hard_deleted",
        "agent_id": agent_id,
        "code": profile.code,
        "hermes_profile": namespace,
        "db_deleted_counts": {"agent_profile": 1},
        "hermes_lifecycle": lifecycle,
    }


@router.get("/{project_id}/team")
def project_team(project_id: int, request: Request):
    with Session(engine, expire_on_commit=False) as session:
        _project_or_404(session, project_id, request)
        profiles = _project_agents(session, project_id)
    leader = next((item for item in profiles if item.leader_flag), None)
    return {
        "status": "ok",
        "project_id": project_id,
        "member_count": len(profiles),
        "leader_code": leader.code if leader else None,
        "spawn_supported": False,
        "reason": "项目团队 registry 已接；Hermes profile/gateway 真实 spawn 仍需 HERMES_HOME+board pin smoke 证据。",
        "members": [serialize_agent(item) for item in profiles],
    }
