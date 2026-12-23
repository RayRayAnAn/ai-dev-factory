from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from app.accounts import can_access_project
from app.db import get_session
from app.models import Project
from app.provisioning import provision_project_profiles

router = APIRouter(prefix="/api/projects", tags=["project-agent-provision"])


@router.post("/{project_id}/provision-profiles")
def provision_profiles(project_id: int, request: Request = ..., session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    if project.owner_account_id is None:
        raise HTTPException(status_code=409, detail="account_required_for_provision")
    result = provision_project_profiles(session, project_id)
    if result.get("status") == "team_empty":
        raise HTTPException(status_code=400, detail="项目团队为空；先建7角色+leader")
    if result.get("status") == "model_source_failed":
        raise HTTPException(status_code=503, detail="Hermes model 源配置不可用")
    return result
