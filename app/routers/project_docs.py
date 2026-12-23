from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from app.db import get_session
from app.models import Project
from app.accounts import visible_project_ids

router = APIRouter(prefix="/api/projects", tags=["project-docs"])

TEMPLATES_ROOT = Path(__file__).resolve().parents[2] / "templates" / "lifecycle"
MAX_TREE_FILES = 200


def _project_root(project_id: int, session: Session) -> Path:
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    root = Path(project.workspace_root).expanduser().resolve()
    if not root.is_dir():
        raise HTTPException(status_code=404, detail="workspace 不存在或不是目录")
    return root


def _docs_root(root: Path) -> Path:
    docs = (root / "docs").resolve()
    if not docs.is_relative_to(root):
        raise HTTPException(status_code=403, detail="docs 路径越出 workspace")
    return docs


def copy_lifecycle_into_root(root: Path) -> dict:
    """Copy the 38 lifecycle templates into root/docs; safe-root checked."""
    source = TEMPLATES_ROOT.resolve()
    if not source.is_dir():
        return {"status": "template_missing", "reason": f"模板目录不存在：{source.name}"}
    target = _docs_root(root)
    copied = 0
    skipped = 0
    for src in sorted(source.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(source)
        dest = target / rel
        if not dest.is_relative_to(target):
            raise HTTPException(status_code=403, detail="模板路径越出 docs")
        if dest.exists():
            skipped += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied += 1
    return {
        "status": "bootstrapped" if copied else "already_present",
        "docs_root": str(target),
        "copied_files": copied,
        "skipped_existing": skipped,
    }


@router.post("/{project_id}/bootstrap-docs")
def bootstrap_project_docs(project_id: int, db_session: Session = Depends(get_session)):
    root = _project_root(project_id, db_session)
    return copy_lifecycle_into_root(root)


@router.get("/{project_id}/docs-tree")
def project_docs_tree(project_id: int, db_session: Session = Depends(get_session)):
    root = _project_root(project_id, db_session)
    docs = _docs_root(root)
    if not docs.is_dir():
        return {"status": "docs_missing", "reason": "项目 workspace 尚无 docs/；先 bootstrap-docs"}
    groups: dict[str, list[dict]] = {}
    files_total = 0
    for item in sorted(docs.rglob("*")):
        if not item.is_file():
            continue
        rel = str(item.relative_to(docs)).replace("\\", "/")
        top = rel.split("/")[0]
        size = item.stat().st_size
        groups.setdefault(top, []).append({"path": rel, "size": size})
        files_total += 1
        if files_total >= MAX_TREE_FILES:
            break
    return {
        "status": "ok",
        "docs_root": str(docs),
        "file_count": files_total,
        "groups": [{"stage_dir": key, "files": value} for key, value in sorted(groups.items())],
    }
