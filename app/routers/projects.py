from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.accounts import current_account
from app.db import get_session
from app.models import (
    AgentProfile,
    DocApproval,
    DocVersion,
    Document,
    ExecutionEvent,
    ExecutionSession,
    Feature,
    FeatureHistory,
    FeaturePlanGateDecision,
    FeatureTaskDraft,
    KanbanTaskLink,
    Project,
    ProjectCreate,
    ProjectMember,
    ProjectUpdate,
    TaskArtifact,
)
from app.hermes_lifecycle import remove_project_hermes_state
from app.routers.project_docs import copy_lifecycle_into_root

router = APIRouter(prefix="/api/projects", tags=["projects"])


def project_base_root() -> Path:
    raw = os.getenv("PROJECT_BASE_ROOT", "/Users/rayray/projects")
    return Path(raw).expanduser().resolve()


def serialize_project(project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "slug": project.slug,
        "owner_account_id": project.owner_account_id,
        "workspace_root": project.workspace_root,
        "repo_owner": project.repo_owner or None,
        "repo_name": project.repo_name or None,
        "default_branch": project.default_branch,
        "board_slug": project.board_slug or None,
        "deleted": project.deleted,
        "created_at": project.created_at.isoformat(),
    }


def _owner_visible(project: Optional[Project], account_id: Optional[int]) -> bool:
    if project is None or project.deleted:
        return False
    if account_id is None:
        # No cookie may see legacy LAN registry only; product-owned projects require login.
        return project.owner_account_id is None
    return project.owner_account_id == account_id


def _account_owned_root(account_id: int, slug: str, requested: Optional[str]) -> Path:
    base = project_base_root()
    account_base = (base / str(account_id)).resolve()
    if requested and requested.strip():
        root = Path(requested.strip()).expanduser().resolve()
        if not root.is_relative_to(account_base):
            raise HTTPException(status_code=403, detail="workspace_outside_account_root")
    else:
        root = (account_base / slug).resolve()
    if not root.is_relative_to(base):
        raise HTTPException(status_code=403, detail="workspace_outside_project_base")
    account_base.mkdir(parents=True, exist_ok=True)
    root.mkdir(parents=True, exist_ok=True)
    try:
        account_base.chmod(0o755)
        root.chmod(0o755)
    except OSError:
        pass  # existing repo dir may already be owner-writable; read remains OS-governed
    return root


@router.get("")
def list_projects(request: Request, session: Session = Depends(get_session)):
    account = current_account(request)
    statement = select(Project).where(Project.deleted == False).order_by(Project.id)
    if account is not None:
        statement = select(Project).where(
            Project.deleted == False,
            Project.owner_account_id == account.id,
        ).order_by(Project.id)
    else:
        statement = select(Project).where(
            Project.deleted == False,
            Project.owner_account_id == None,  # legacy LAN registry only; no cross-account leak
        ).order_by(Project.id)
    rows = session.exec(statement).all()
    return [serialize_project(row) for row in rows]


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, request: Request, session: Session = Depends(get_session)):
    slug = payload.slug.strip().lower()
    if not slug:
        raise HTTPException(status_code=400, detail="slug 不能为空")
    existing = session.exec(select(Project).where(Project.slug == slug)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="slug 已存在")
    account = current_account(request)
    init_info: Optional[dict] = None
    if account is not None:
        root = _account_owned_root(account.id, slug, payload.workspace_root)
        workspace_root = str(root)
    else:
        raw_root = (payload.workspace_root or "").strip()
        if not raw_root:
            raise HTTPException(status_code=400, detail="legacy 项目必须提供 workspace root")
        workspace_root = raw_root
    project = Project(
        name=payload.name.strip(),
        slug=slug,
        owner_account_id=account.id if account else None,
        workspace_root=workspace_root,
        repo_owner=(payload.repo_owner or None),
        repo_name=(payload.repo_name or None),
        default_branch=payload.default_branch,
        board_slug=(payload.board_slug or slug),
    )
    session.add(project)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="slug 已存在")
    session.refresh(project)
    if account is not None:
        init_info = copy_lifecycle_into_root(Path(project.workspace_root).resolve())
    body = serialize_project(project)
    if init_info is not None:
        body["workspace_init"] = init_info
    return body


@router.get("/{project_id}")
def get_project(project_id: int, request: Request, session: Session = Depends(get_session)):
    account = current_account(request)
    project = session.get(Project, project_id)
    if not _owner_visible(project, account.id if account else None):
        raise HTTPException(status_code=404, detail="项目不存在")
    return serialize_project(project)


@router.patch("/{project_id}")
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    request: Request,
    session: Session = Depends(get_session),
):
    account = current_account(request)
    project = session.get(Project, project_id)
    if not _owner_visible(project, account.id if account else None):
        raise HTTPException(status_code=404, detail="项目不存在")
    changed = False
    if payload.name is not None:
        project.name = payload.name.strip()
        changed = True
    if payload.workspace_root is not None:
        root = Path(payload.workspace_root.strip()).expanduser().resolve()
        if not root.is_dir():
            raise HTTPException(status_code=400, detail="workspace root 不存在或不是目录")
        if account is not None:
            account_base = (project_base_root() / str(account.id)).resolve()
            if not root.is_relative_to(account_base):
                raise HTTPException(status_code=403, detail="workspace_outside_account_root")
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
    return serialize_project(project)


def _delete_by(db: Session, model, conditions) -> int:
    rows = db.exec(select(model).where(*conditions)).all()
    for row in rows:
        db.delete(row)
    return len(rows)


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    request: Request,
    hard: bool = Query(False),
    confirm: Optional[str] = Query(None),
    session: Session = Depends(get_session),
):
    account = current_account(request)
    project = session.get(Project, project_id)
    if not _owner_visible(project, account.id if account else None):
        raise HTTPException(status_code=404, detail="项目不存在")
    if not hard:
        project.deleted = True
        session.add(project)
        session.commit()
        return {"deleted": project_id}

    expected = (confirm or "").strip().lower()
    if expected != project.slug:
        raise HTTPException(status_code=409, detail="delete_confirmation_required")
    root = Path(project.workspace_root).expanduser().resolve()
    base = project_base_root()
    if not root.is_relative_to(base) or root == base:
        raise HTTPException(status_code=403, detail="delete_outside_project_base")

    hermes_cascade = remove_project_hermes_state(session, project_id)

    removed_workspace = False
    if root.is_dir():
        shutil.rmtree(root)
        removed_workspace = True

    feature_ids = [
        row.id for row in session.exec(
            select(Feature).where(Feature.project_id == project_id)
        ).all() if row.id is not None
    ]
    doc_ids = [
        row.id for row in session.exec(
            select(Document).where(Document.project_id == project_id)
        ).all() if row.id is not None
    ]
    session_ids = [
        row.id for row in session.exec(
            select(ExecutionSession).where(ExecutionSession.project_id == project_id)
        ).all() if row.id is not None
    ]
    counts: dict[str, int] = {}
    if feature_ids:
        counts["kanban_task_link"] = _delete_by(session, KanbanTaskLink, [KanbanTaskLink.feature_id.in_(feature_ids)])
        counts["feature_task_draft"] = _delete_by(session, FeatureTaskDraft, [FeatureTaskDraft.feature_id.in_(feature_ids)])
        counts["feature_plan_gate"] = _delete_by(session, FeaturePlanGateDecision, [FeaturePlanGateDecision.feature_id.in_(feature_ids)])
        counts["feature_history"] = _delete_by(session, FeatureHistory, [FeatureHistory.feature_id.in_(feature_ids)])
    if doc_ids:
        counts["doc_version"] = _delete_by(session, DocVersion, [DocVersion.doc_id.in_(doc_ids)])
        counts["doc_approval"] = _delete_by(session, DocApproval, [DocApproval.doc_id.in_(doc_ids)])
    if session_ids:
        counts["execution_event"] = _delete_by(session, ExecutionEvent, [ExecutionEvent.session_id.in_(session_ids)])
        counts["execution_session"] = _delete_by(session, ExecutionSession, [ExecutionSession.project_id == project_id])
    counts["task_artifact"] = _delete_by(session, TaskArtifact, [TaskArtifact.project_id == project_id])
    counts["document"] = _delete_by(session, Document, [Document.project_id == project_id])
    counts["feature"] = _delete_by(session, Feature, [Feature.project_id == project_id])
    counts["project_member"] = _delete_by(session, ProjectMember, [ProjectMember.project_id == project_id])
    counts["agent_profile"] = _delete_by(session, AgentProfile, [AgentProfile.project_id == project_id])

    project.deleted = True
    session.add(project)
    session.commit()
    return {
        "status": "hard_deleted",
        "deleted": project_id,
        "workspace_root": str(root),
        "removed_workspace_files": removed_workspace,
        "db_deleted_counts": counts,
        "hermes_cascade": hermes_cascade,
    }
