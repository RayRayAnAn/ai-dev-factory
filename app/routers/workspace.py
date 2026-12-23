from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, SQLModel

from app.db import get_session
from app.models import Project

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


def _project_root(project_id: int, db_session: Session) -> Path:
    project = db_session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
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
    project_id: int = Query(...),
    path: str = Query(default=""),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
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
    project_id: int = Query(...),
    path: str = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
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
    project_id: int = Query(...),
    action: str = Query(default="status", description="status|log|diff"),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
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
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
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
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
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
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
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
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    root = _project_root(project_id, db_session)
    target, rel = _save_target(root, payload.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail="目标不存在")
    if target.is_dir():
        raise HTTPException(status_code=409, detail="目录删除暂不支持；只删文件")
    target.unlink()
    return {"status": "deleted", "path": rel}
