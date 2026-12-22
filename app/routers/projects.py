from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.db import get_session
from pathlib import Path

from app.models import Project, ProjectCreate, ProjectUpdate

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("")
def list_projects(session: Session = Depends(get_session)):
    statement = select(Project).where(Project.deleted == False).order_by(Project.id)
    return session.exec(statement).all()


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, session: Session = Depends(get_session)):
    slug = payload.slug.strip().lower()
    if not slug:
        raise HTTPException(status_code=400, detail="slug 不能为空")
    existing = session.exec(select(Project).where(Project.slug == slug)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="slug 已存在")
    project = Project(
        name=payload.name.strip(),
        slug=slug,
        workspace_root=payload.workspace_root.strip(),
        repo_owner=(payload.repo_owner or None),
        repo_name=(payload.repo_name or None),
        default_branch=payload.default_branch,
    )
    session.add(project)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="slug 已存在")
    session.refresh(project)
    return project


@router.get("/{project_id}")
def get_project(project_id: int, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


@router.patch("/{project_id}")
def update_project(project_id: int, payload: ProjectUpdate, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    changed = False
    if payload.name is not None:
        project.name = payload.name.strip()
        changed = True
    if payload.workspace_root is not None:
        root = Path(payload.workspace_root.strip()).expanduser().resolve()
        if not root.is_dir():
            raise HTTPException(status_code=400, detail="workspace root 不存在或不是目录")
        project.workspace_root = str(root)
        changed = True
    if payload.repo_owner is not None:
        project.repo_owner = payload.repo_owner or None
        changed = True
    if payload.repo_name is not None:
        project.repo_name = payload.repo_name or None
        changed = True
    if payload.default_branch is not None:
        project.default_branch = payload.default_branch.strip() or "main"
        changed = True
    if payload.board_slug is not None:
        project.board_slug = payload.board_slug or None
        changed = True
    if not changed:
        raise HTTPException(status_code=400, detail="没有可更新字段")
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.delete("/{project_id}")
def soft_delete_project(project_id: int, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    project.deleted = True
    session.add(project)
    session.commit()
    return {"deleted": project_id}
