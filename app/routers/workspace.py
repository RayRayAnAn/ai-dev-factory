from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlmodel import Session, SQLModel, select

from app.accounts import can_access_project, current_account
from app.db import get_session
from app.models import GitOperation, Project

router = APIRouter(prefix="/api/workspace", tags=["workspace"])

MAX_FILE_BYTES = 256 * 1024
MAX_ENTRIES = 200
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", "dist", ".data"}
SENSITIVE_NAMES = {".env", ".env.local", "api-key.txt", "github.env"}
SENSITIVE_SUFFIXES = (".env", ".pem", ".key")
SENSITIVE_PARTS = {".hermes", "secrets", ".ssh"}


class FileSaveRequest(SQLModel):
    path: str
    content: str = ""


class FileRenameRequest(SQLModel):
    path: str
    new_path: str


class FileCopyRequest(SQLModel):
    path: str
    new_path: str


class FileDeleteRequest(SQLModel):
    path: str


class GitOperationRequest(SQLModel):
    action: str  # init|fetch|pull
    branch: Optional[str] = None


def _project_root(project_id: int, request: Request, db_session: Session) -> Path:
    project = db_session.get(Project, project_id)
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    root = Path(project.workspace_root).expanduser().resolve()
    if not root.is_dir():
        raise HTTPException(status_code=404, detail="workspace 不存在或不是目录")
    return root


def _relative_target(root: Path, requested_path: str) -> tuple[Path, str]:
    rel = (requested_path or "").strip().lstrip("/")
    target = (root / rel).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status_code=403, detail="路径越出 project workspace")
    return target, rel


def _is_sensitive(rel: str) -> bool:
    parts = [p for p in rel.split("/") if p]
    for part in parts:
        lower = part.lower()
        if lower in SKIP_DIRS or lower in SENSITIVE_NAMES or lower in SENSITIVE_PARTS:
            return True
        if lower.endswith(SENSITIVE_SUFFIXES):
            return True
    return False


@router.get("/files")
def list_workspace_files(
    request: Request,
    project_id: int = Query(...),
    path: str = Query(default=""),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    target, rel = _relative_target(root, path)
    if not target.is_dir():
        raise HTTPException(status_code=404, detail="目录不存在")
    items = []
    try:
        children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"目录不可读: {exc.__class__.__name__}") from None
    for child in children[:MAX_ENTRIES]:
        name = child.name
        if name.lower() in SKIP_DIRS:
            continue
        item_rel = str(child.relative_to(root)).replace("\\", "/")
        if _is_sensitive(item_rel):
            continue
        try:
            stat = child.stat()
        except OSError:
            continue
        items.append({
            "name": name,
            "path": item_rel,
            "type": "dir" if child.is_dir() else "file",
            "size": stat.st_size,
            "modified_at": int(stat.st_mtime),
        })
    return {
        "status": "ok",
        "root": str(root),
        "path": rel,
        "parent": "" if not rel else "/".join(rel.split("/")[:-1]),
        "items": items,
    }


@router.get("/file")
def read_workspace_file(
    request: Request,
    project_id: int = Query(...),
    path: str = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    target, rel = _relative_target(root, path)
    if _is_sensitive(rel):
        raise HTTPException(status_code=403, detail="敏感路径不可读取")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    size = target.stat().st_size
    if size > MAX_FILE_BYTES:
        return {"status": "too_large", "path": rel, "size": size}
    raw = target.read_bytes()
    if b"\x00" in raw[:4096]:
        return {"status": "binary_unavailable", "path": rel, "size": size}
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        return {"status": "binary_unavailable", "path": rel, "size": size}
    return {"status": "ok", "path": rel, "size": size, "content": content}


@router.get("/git")
def workspace_git(
    request: Request,
    project_id: int = Query(...),
    action: str = Query(default="status", description="status|log|diff"),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    probe = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if probe.returncode != 0:
        return {"status": "git_unavailable", "message": "workspace 不是 Git 仓库", "action": action}
    commands = {
        "status": ["git", "-C", str(root), "status", "--porcelain=v1", "--branch"],
        "log": ["git", "-C", str(root), "log", "-5", "--format=%h %s"],
        "diff": ["git", "-C", str(root), "diff", "--no-color", "--unified=3"],
    }
    if action not in commands:
        raise HTTPException(status_code=400, detail="action 必须是 status/log/diff")
    try:
        result = subprocess.run(commands[action], capture_output=True, text=True, timeout=8)
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "action": action}
    output = result.stdout[-32768:]
    return {
        "status": "available" if result.returncode == 0 else "git_error",
        "action": action,
        "output": output,
        "error_class": result.stderr.splitlines()[0][:180] if result.returncode != 0 and result.stderr else None,
    }


GIT_OPERATION_ACTIONS = {"init", "fetch", "pull"}
REMOTE_BASE_SSH443 = "ssh://git@ssh.github.com:443"


def _repo_url(project: Project) -> Optional[str]:
    owner = re.sub(r"[^A-Za-z0-9_.-]", "", (project.repo_owner or "").strip())
    repo = re.sub(r"[^A-Za-z0-9_.-]", "", (project.repo_name or "").strip())
    if not owner or not repo:
        return None
    return f"{REMOTE_BASE_SSH443}/{owner}/{repo}.git"


def _run_git(root: Path, args: list[str], timeout: int = 30) -> dict:
    command = ["git", "-C", str(root), *args]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "status": "timeout", "exit_code": None, "stdout": "", "stderr_class": "TimeoutExpired"}
    stderr_line = result.stderr.splitlines()[0][:300] if result.returncode != 0 and result.stderr else None
    return {
        "ok": result.returncode == 0,
        "status": "ok" if result.returncode == 0 else "failed",
        "exit_code": result.returncode,
        "stdout": (result.stdout or "")[-8192:],
        "stderr_class": stderr_line,
    }


def _record_git_operation(
    session: Session,
    project_id: int,
    actor_account_id: Optional[int],
    action: str,
    branch: str,
    remote_url: Optional[str],
    result: dict,
    head_sha: Optional[str] = None,
) -> GitOperation:
    record = GitOperation(
        project_id=project_id,
        actor_account_id=actor_account_id,
        action=action,
        branch=branch,
        remote_url=remote_url,
        result_status=result["status"],
        head_sha=head_sha,
        output_summary=(result.get("stdout") or "")[-4096:],
        error_class=result.get("stderr_class"),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


@router.post("/git-operation")
def run_git_operation(
    payload: GitOperationRequest,
    request: Request,
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    project = db_session.get(Project, project_id)
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    action = (payload.action or "").strip().lower()
    if action not in GIT_OPERATION_ACTIONS:
        raise HTTPException(status_code=400, detail=f"action 必须是 {sorted(GIT_OPERATION_ACTIONS)}")
    branch = re.sub(r"[^A-Za-z0-9._/-]", "", (payload.branch or project.default_branch or "main").strip())
    if not branch:
        raise HTTPException(status_code=400, detail="branch 为空")
    root = _project_root(project_id, request, db_session)
    remote_url = _repo_url(project)
    account = current_account(request)
    actor_id = account.id if account else None

    probe = _run_git(root, ["rev-parse", "--is-inside-work-tree"], timeout=5)
    is_repo = probe["ok"]
    if action == "init":
        init = _run_git(root, ["init"], timeout=10)
        if not init["ok"]:
            record = _record_git_operation(db_session, project_id, actor_id, action, branch, remote_url, init)
            return {"status": record.result_status, "action": action, "record_id": record.id,
                    "error_class": record.error_class}
        remote_added = False
        if remote_url:
            add_remote = _run_git(root, ["remote", "add", "origin", remote_url], timeout=8)
            remote_added = add_remote["ok"]
        head_probe = _run_git(root, ["rev-parse", "HEAD"], timeout=5)
        head_sha = (head_probe.get("stdout") or "").strip() if head_probe["ok"] else None
        record = _record_git_operation(db_session, project_id, actor_id, action, branch, remote_url,
                                       {"status": "ok", "stdout": init.get("stdout") or ""}, head_sha)
        return {"status": "ok", "action": action, "record_id": record.id, "remote_url": remote_url,
                "remote_added": remote_added, "head_sha": head_sha}
    if not is_repo:
        record = _record_git_operation(db_session, project_id, actor_id, action, branch, remote_url,
                                       {"status": "no_git", "stdout": "", "stderr_class": probe.get("stderr_class")})
        return {"status": "no_git", "action": action, "record_id": record.id,
                "reason": "workspace 不是 Git 仓库；先 init"}
    if remote_url:
        origin_probe = _run_git(root, ["remote", "get-url", "origin"], timeout=5)
        if not origin_probe["ok"]:
            add_remote = _run_git(root, ["remote", "add", "origin", remote_url], timeout=8)
            if not add_remote["ok"]:
                record = _record_git_operation(db_session, project_id, actor_id, action, branch, remote_url, add_remote)
                return {"status": "failed", "action": action, "record_id": record.id,
                        "error_class": record.error_class}
    if action == "fetch":
        result = _run_git(root, ["fetch", "--no-tags", "origin", branch], timeout=35)
        head_probe = _run_git(root, ["rev-parse", "FETCH_HEAD"], timeout=5)
        head_ref = (head_probe.get("stdout") or "").strip() if result["ok"] and head_probe["ok"] else None
    else:
        result = _run_git(root, ["pull", "--ff-only", "origin", branch], timeout=35)
        head_probe = _run_git(root, ["rev-parse", "HEAD"], timeout=5)
        head_ref = (head_probe.get("stdout") or "").strip() if result["ok"] and head_probe["ok"] else None
    record = _record_git_operation(db_session, project_id, actor_id, action, branch, remote_url, result, head_ref)
    return {
        "status": record.result_status,
        "action": action,
        "record_id": record.id,
        "remote_url": remote_url,
        "head_sha": head_ref,
        "output_head": (result.get("stdout") or "")[:240],
        "error_class": record.error_class,
    }


@router.get("/git-operations")
def list_git_operations(
    request: Request,
    project_id: int = Query(...),
    limit: int = Query(default=20, ge=1, le=100),
    db_session: Session = Depends(get_session),
):
    project = db_session.get(Project, project_id)
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    rows = db_session.exec(
        select(GitOperation)
        .where(GitOperation.project_id == project_id)
        .order_by(GitOperation.id.desc())
        .limit(limit)
    ).all()
    items = [
        {
            "id": row.id,
            "project_id": row.project_id,
            "actor_account_id": row.actor_account_id,
            "action": row.action,
            "branch": row.branch,
            "remote_url": row.remote_url,
            "result_status": row.result_status,
            "head_sha": row.head_sha,
            "output_head": (row.output_summary or "")[:240],
            "error_class": row.error_class,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]
    return {"status": "ok", "project_id": project_id, "count": len(items), "items": items}


def _save_target(root: Path, requested_path: str) -> tuple[Path, str]:
    target, rel = _relative_target(root, requested_path)
    if not rel:
        raise HTTPException(status_code=403, detail="不能写 workspace 根目录本身")
    if _is_sensitive(rel):
        raise HTTPException(status_code=403, detail="敏感路径不可写入")
    return target, rel


@router.post("/file-save")
def save_workspace_file(
    payload: FileSaveRequest,
    request: Request,
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    target, rel = _save_target(root, payload.path)
    encoded = payload.content.encode("utf-8")
    if len(encoded) > MAX_FILE_BYTES:
        return {"status": "too_large", "path": rel, "size": len(encoded)}
    if target.exists() and not target.is_file():
        raise HTTPException(status_code=409, detail="目标是目录，不能按文件保存")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(encoded)
    return {
        "status": "saved",
        "path": rel,
        "size": len(encoded),
        "sha256": hashlib.sha256(encoded).hexdigest(),
    }


@router.post("/file-rename")
def rename_workspace_file(
    payload: FileRenameRequest,
    request: Request,
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    source, rel_source = _save_target(root, payload.path)
    dest, rel_dest = _save_target(root, payload.new_path)
    if not source.is_file():
        raise HTTPException(status_code=404, detail="源文件不存在")
    if dest.exists():
        raise HTTPException(status_code=409, detail="目标已存在，不覆盖")
    dest.parent.mkdir(parents=True, exist_ok=True)
    source.rename(dest)
    return {"status": "renamed", "from": rel_source, "to": rel_dest}


@router.post("/file-copy")
def copy_workspace_file(
    payload: FileCopyRequest,
    request: Request,
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    source, rel_source = _save_target(root, payload.path)
    dest, rel_dest = _save_target(root, payload.new_path)
    if not source.is_file():
        raise HTTPException(status_code=404, detail="源文件不存在")
    if source.stat().st_size > MAX_FILE_BYTES:
        return {"status": "too_large", "path": rel_source, "size": source.stat().st_size}
    if dest.exists():
        raise HTTPException(status_code=409, detail="目标已存在，不覆盖")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
    return {"status": "copied", "from": rel_source, "to": rel_dest}


@router.post("/file-delete")
def delete_workspace_file(
    payload: FileDeleteRequest,
    request: Request,
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, request, db_session)
    target, rel = _save_target(root, payload.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail="目标不存在")
    if target.is_dir():
        raise HTTPException(status_code=409, detail="目录删除暂不支持；只删文件")
    target.unlink()
    return {"status": "deleted", "path": rel}
