from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlmodel import Session, select

from app.db import get_session
from app.models import ProjectMember, ProjectMemberCreate, Project
from app.rbac import PROJECT_ROLES

router = APIRouter(prefix="/api/projects", tags=["project-members"])


def serialize_member(item: ProjectMember) -> dict:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "member_name": item.member_name,
        "role": item.role,
        "created_at": item.created_at.isoformat(),
    }


@router.get("/{project_id}/members")
def list_members(project_id: int, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None:
        return JSONResponse(status_code=404, content={"code": "project_not_found"})
    items = session.exec(
        select(ProjectMember).where(ProjectMember.project_id == project_id).order_by(ProjectMember.id)
    ).all()
    return {"status": "ok", "project_id": project_id, "count": len(items),
            "items": [serialize_member(item) for item in items]}


@router.post("/{project_id}/members", status_code=201)
def add_member(project_id: int, payload: ProjectMemberCreate, session: Session = Depends(get_session)):
    member_name = payload.member_name.strip()
    role = payload.role.strip().lower()
    if not member_name:
        return JSONResponse(status_code=422, content={"code": "member_name_required"})
    if role not in PROJECT_ROLES:
        return JSONResponse(status_code=422, content={"code": "role_invalid",
                                                     "allowed_roles": sorted(PROJECT_ROLES)})
    project = session.get(Project, project_id)
    if project is None:
        return JSONResponse(status_code=404, content={"code": "project_not_found"})
    existing = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.member_name == member_name,
        )
    ).first()
    if existing is not None:
        return JSONResponse(status_code=409, content={"code": "member_duplicate"})
    member = ProjectMember(project_id=project_id, member_name=member_name, role=role)
    session.add(member)
    session.commit()
    session.refresh(member)
    return serialize_member(member)
