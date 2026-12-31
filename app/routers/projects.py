from __future__ import annotations

import os
import re
import shutil
import socket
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
    ProjectAgentBinding,
    ProjectCreate,
    ProjectEnvironment,
    ProjectFullCreate,
    ProjectMember,
    ProjectTeamMemberInput,
    ProjectUpdate,
    RoleTemplate,
    TaskArtifact,
)
from app.hermes_lifecycle import remove_project_hermes_state
from app.routers.project_docs import (
    copy_lifecycle_into_root,
    copy_lifecycle_into_docs,
    docs_dir_for_project,
    initialize_project_code_root,
)
from app.routers.role_templates import _seed_defaults

router = APIRouter(prefix="/api/projects", tags=["projects"])


def project_base_root() -> Path:
    raw = os.getenv("PROJECT_BASE_ROOT", "/Users/rayray/projects")
    return Path(raw).expanduser().resolve()


def serialize_project(project: Project) -> dict:
    docs_path = docs_dir_for_project(project)
    return {
        "id": project.id,
        "name": project.name,
        "slug": project.slug,
        "owner_account_id": project.owner_account_id,
        "workspace_root": project.workspace_root,
        "docs_root": str(docs_path),
        "docs_independent_of_git": not docs_path.is_relative_to(Path(project.workspace_root).resolve()),
        "repo_owner": project.repo_owner or None,
        "repo_name": project.repo_name or None,
        "default_branch": project.default_branch,
        "board_slug": project.board_slug or None,
        "deleted": project.deleted,
        "created_at": project.created_at.isoformat(),
    }


def serialize_environment(env: Optional[ProjectEnvironment]) -> dict:
    if env is None:
        return {"status": "unconfigured", "reason": "项目尚未保存环境配置"}
    return {
        "status": "ok",
        "project_id": env.project_id,
        "description_md": env.description_md,
        "git_url": env.git_url or None,
        "constraints_md": env.constraints_md,
        "database_kind": env.database_kind or None,
        "database_url": env.database_url or None,  # no plaintext password in this registry
        "database_user": env.database_user or None,
        "db_password_env": env.db_password_env or None,  # env-var name only
        "frontend_type": env.frontend_type,
        "frontend_directory": env.frontend_directory or None,
        "frontend_stack": env.frontend_stack,
        "frontend_port": env.frontend_port,
        "backend_type": env.backend_type,
        "backend_directory": env.backend_directory or None,
        "backend_jdk_version": env.backend_jdk_version or None,
        "backend_root_package": env.backend_root_package or None,
        "backend_runtime_context": env.backend_runtime_context or None,
        "backend_stack": env.backend_stack,
        "backend_log_path": env.backend_log_path or None,
        "backend_port": env.backend_port,
        "runtime_host": env.runtime_host,
    }


def _clean_git_url(raw: Optional[str]) -> Optional[str]:
    value = (raw or "").strip()
    if not value:
        return None
    if len(value) > 1024:
        raise HTTPException(status_code=422, detail="Git地址过长")
    if "://" in value and "@" in value.split("://", 1)[1].split("/", 1)[0] and ":" in value.split("://", 1)[1].split("@", 1)[0]:
        raise HTTPException(status_code=422, detail="Git地址不得内嵌用户名/密码；私库用SSH或令牌环境变量")
    return value


def _check_port(value: Optional[int], label: str) -> int:
    if value is None or not isinstance(value, int):
        raise HTTPException(status_code=422, detail=f"{label}必填，1–65535")
    if value < 1 or value > 65535:
        raise HTTPException(status_code=422, detail=f"{label}需1–65535")
    return value


def _repo_from_git_url(value: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not value:
        return None, None
    raw = value.strip().rstrip("/")
    if raw.endswith(".git"):
        raw = raw[:-4]
    parts = [part for part in re.split(r"[/:]", raw) if part and part not in {"https", "http", "ssh", "git", "com"}]
    if len(parts) >= 2 and parts[-1] != "github":
        return parts[-2], parts[-1]
    return None, None


def _project_or_visible(session: Session, project_id: int, request: Request) -> Project:
    account = current_account(request)
    project = session.get(Project, project_id)
    if not _owner_visible(project, account.id if account else None):
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    return project


@router.post("/full", status_code=201)
def create_project_full(payload: ProjectFullCreate, request: Request, session: Session = Depends(get_session)):
    account = current_account(request)
    if account is None:
        raise HTTPException(status_code=401, detail="请先登录后再创建项目")
    slug = payload.slug.strip().lower()
    name = payload.name.strip()
    if not name or not slug:
        raise HTTPException(status_code=422, detail="项目名称与项目标识必填")
    if session.exec(select(Project).where(Project.slug == slug)).first() is not None:
        raise HTTPException(status_code=409, detail="项目标识已存在")
    _seed_defaults(session)
    default_branch = (payload.default_branch or "main").strip() or "main"
    git_url = _clean_git_url(payload.git_url)
    repo_owner, repo_name = _repo_from_git_url(git_url)
    front_port = _check_port(payload.environment.frontend_port, "前端端口")
    back_port = _check_port(payload.environment.backend_port, "后端端口")

    workspace_root = str(_account_owned_root(account.id, slug, None))
    project = Project(
        name=name,
        slug=slug,
        owner_account_id=account.id,
        workspace_root=workspace_root,
        repo_owner=repo_owner,
        repo_name=repo_name,
        default_branch=default_branch,
        board_slug=slug,
    )
    session.add(project)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="项目标识已存在") from None

    env = ProjectEnvironment(
        project_id=project.id or 0,
        description_md=(payload.description or "").strip(),
        git_url=git_url,
        constraints_md=(payload.environment.constraints_md or "").strip(),
        database_kind=(payload.environment.database_kind or None),
        database_url=(payload.environment.database_url or "").strip() or None,
        database_user=(payload.environment.database_user or "").strip() or None,
        db_password_env=(payload.environment.db_password_env or "").strip() or None,  # name only
        frontend_type=(payload.environment.frontend_type or "vue3").strip(),
        frontend_directory=(payload.environment.frontend_directory or "").strip() or None,
        frontend_stack=(payload.environment.frontend_stack or "Vue3/Vite/Tailwind").strip(),
        frontend_port=front_port,
        backend_type=(payload.environment.backend_type or "fastapi").strip(),
        backend_directory=(payload.environment.backend_directory or "").strip() or None,
        backend_jdk_version=(payload.environment.backend_jdk_version or "").strip() or None,
        backend_root_package=(payload.environment.backend_root_package or "").strip() or None,
        backend_runtime_context=(payload.environment.backend_runtime_context or "").strip() or None,
        backend_stack=(payload.environment.backend_stack or "FastAPI/Uvicorn/SQLite").strip(),
        backend_log_path=(payload.environment.backend_log_path or "").strip() or None,
        backend_port=back_port,
    )
    session.add(env)

    members = list(payload.team_members or [])
    if not any(member.leader_flag for member in members):
        members.insert(0, ProjectTeamMemberInput(
            role_code="product-manager", template_code="product-manager",
            employee_name="项目经理 Agent", leader_flag=True,
        ))
    leaders = [member for member in members if member.leader_flag]
    if len(leaders) != 1:
        raise HTTPException(status_code=422, detail="项目团队只允许一个默认PM Leader")
    leader = leaders[0]
    if (leader.template_code or leader.role_code).strip() != "product-manager":
        raise HTTPException(status_code=422, detail="默认PM Leader角色必须为product-manager")
    allowed_roles = {"dev-ray", "product-manager", "dev-master", "test-master", "code-reviewer", "ci-runner"}
    roles_seen: set[str] = set()
    created_agents: list[AgentProfile] = []
    for index, member in enumerate(members):
        role_code = (member.template_code or member.role_code or "").strip()
        if role_code not in allowed_roles:
            raise HTTPException(status_code=422, detail=f"团队成员角色未知：{role_code}")
        if role_code in roles_seen:
            raise HTTPException(status_code=422, detail=f"团队成员角色重复：{role_code}")
        roles_seen.add(role_code)
        template = session.exec(select(RoleTemplate).where(RoleTemplate.code == role_code)).first()
        if template is None:
            raise HTTPException(status_code=422, detail=f"角色模板尚未初始化：{role_code}")
        bound_id = member.bound_account_id if member.bound_account_id is not None else account.id
        if bound_id != account.id:
            raise HTTPException(status_code=422, detail="当前MVP只允许绑定项目 owner 账号")
        code = f"{slug}-pm-leader" if member.leader_flag else f"{slug}-{role_code}-{index + 1}"
        employee_name = (member.employee_name or "").strip() or template.name
        profile = AgentProfile(
            code=code,
            name=employee_name[:64],
            role_description=(member.soul_md or template.role_description or "").strip(),
            template_code=role_code,
            project_id=project.id,
            leader_flag=bool(member.leader_flag),
            role_code=role_code,
            model_profile_id=member.model_profile_id,
            skills_json=template.skills_json or "[]",
            tools_json=template.tools_json or "[]",
            mcp_json=template.mcp_json or "[]",
            api_key_env=(member.api_key_env or "").strip() or None,
            status="unlinked",
        )
        session.add(profile)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            raise HTTPException(status_code=409, detail="项目团队成员代号已存在") from None
        session.add(ProjectAgentBinding(
            project_id=project.id,
            agent_profile_id=profile.id or 0,
            bound_account_id=bound_id,
            soul_md=(member.soul_md or "").strip(),
        ))
        created_agents.append(profile)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="项目或团队成员标识冲突") from None
    session.refresh(project)
    code_init = initialize_project_code_root(Path(project.workspace_root).resolve(), project.name)
    docs_init = copy_lifecycle_into_docs(docs_dir_for_project(project))
    init_info = {
        **docs_init,
        "code_root": str(code_init["code_root"]),
        "readme_status": code_init["status"],
    }
    body = serialize_project(project)
    body["environment"] = serialize_environment(session.exec(
        select(ProjectEnvironment).where(ProjectEnvironment.project_id == project.id)
    ).first())
    from app.routers.agents import serialize_agent
    body["team"] = {
        "status": "ok",
        "count": len(created_agents),
        "leader_code": leader_profile_from_members(created_agents),
        "items": [serialize_agent(item) for item in created_agents],
    }
    body["workspace_init"] = init_info
    return body


def leader_profile_from_members(items: list[AgentProfile]) -> Optional[str]:
    for item in items:
        if item.leader_flag:
            return item.code
    return None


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
        code_init = initialize_project_code_root(Path(project.workspace_root).resolve(), project.name)
        docs_init = copy_lifecycle_into_docs(docs_dir_for_project(project))
        init_info = {
            **docs_init,
            "code_root": str(code_init["code_root"]),
            "readme_status": code_init["status"],
        }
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


@router.get("/{project_id}/environment")
def get_project_environment(project_id: int, request: Request, session: Session = Depends(get_session)):
    project = _project_or_visible(session, project_id, request)
    env = session.exec(select(ProjectEnvironment).where(ProjectEnvironment.project_id == project.id)).first()
    return serialize_environment(env)


@router.get("/{project_id}/runtime")
def get_project_runtime(project_id: int, request: Request, session: Session = Depends(get_session)):
    project = _project_or_visible(session, project_id, request)
    env = session.exec(select(ProjectEnvironment).where(ProjectEnvironment.project_id == project.id)).first()
    if env is None:
        return {"status": "unconfigured", "reason": "项目尚未保存前端/后端端口配置"}
    host = env.runtime_host or "127.0.0.1"

    def probe(port: Optional[int]) -> dict:
        if port is None or not (1 <= int(port) <= 65535):
            return {"address": f"{host}:未配置", "status": "unconfigured"}
        address = f"{host}:{port}"
        try:
            with socket.create_connection((host, int(port)), timeout=0.35):
                return {"address": address, "status": "online"}
        except OSError:
            return {"address": address, "status": "offline"}

    front = probe(env.frontend_port)
    back = probe(env.backend_port)
    return {
        "status": "ok",
        "project_id": project.id,
        "runtime_host": host,
        "frontend": {"type": env.frontend_type, "stack": env.frontend_stack, **front},
        "backend": {"type": env.backend_type, "stack": env.backend_stack,
                    "runtime_context": env.backend_runtime_context or None, **back},
        "reason": "online only when a real TCP probe succeeds; offline is honest",
    }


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
    docs_path = docs_dir_for_project(project)
    base = project_base_root()
    if not root.is_relative_to(base) or root == base:
        raise HTTPException(status_code=403, detail="delete_outside_project_base")

    hermes_cascade = remove_project_hermes_state(session, project_id)

    removed_workspace = False
    if root.is_dir():
        shutil.rmtree(root)
        removed_workspace = True
    removed_docs = False
    if docs_path.is_dir() and not docs_path.is_relative_to(root):
        shutil.rmtree(docs_path)
        removed_docs = True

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
        "docs_root": str(docs_path),
        "removed_workspace_files": removed_workspace,
        "removed_docs_files": removed_docs,
        "db_deleted_counts": counts,
        "hermes_cascade": hermes_cascade,
    }
