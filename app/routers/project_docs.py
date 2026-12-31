from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.db import get_session
from app.models import Project

router = APIRouter(prefix="/api/projects", tags=["project-docs"])

TEMPLATES_ROOT = Path(__file__).resolve().parents[2] / "templates" / "lifecycle"
MAX_TREE_FILES = 200


def project_docs_base_root() -> Path:
    raw = os.getenv("PROJECT_DOCS_BASE_ROOT", "/Users/rayray/project-docs")
    return Path(raw).expanduser().resolve()


def _legacy_docs(root: Path) -> Path:
    docs = (root / "docs").resolve()
    if not docs.is_relative_to(root):
        raise HTTPException(status_code=403, detail="docs 路径越出 workspace")
    return docs


def docs_dir_for_project(project: Project) -> Path:
    root = Path(project.workspace_root).expanduser().resolve()
    if project.owner_account_id is None:
        return _legacy_docs(root)
    base = project_docs_base_root()
    account_base = (base / str(project.owner_account_id)).resolve()
    docs = (account_base / project.slug).resolve()
    if not docs.is_relative_to(base):
        raise HTTPException(status_code=403, detail="docs 路径越出独立文档库")
    if docs.is_dir():
        return docs
    legacy = _legacy_docs(root)
    if legacy.is_dir():
        # Existing pre-separation projects keep their readable docs tree; new projects
        # always bootstrap into the independent docs root.
        return legacy
    return docs


def initialize_project_code_root(root: Path, name: str) -> dict:
    """Initialize the code workspace and a Git-safe README/.gitignore."""
    root = root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    readme = root / "README.md"
    ignore = root / ".gitignore"
    created: list[str] = []
    if not readme.exists():
        readme.write_text(
            f"# {name}\n\n"
            "本项目代码目录由 AI Dev Factory 初始化。\n"
            "文档模板位于独立文档库，不随代码 Git 提交推送。\n",
            encoding="utf-8",
        )
        created.append("README.md")
    if not ignore.exists():
        ignore.write_text(
            "# AI Dev Factory: docs are outside this code repo\n"
            "docs/\n.env\nlogs/\n*.pyc\n__pycache__/\n",
            encoding="utf-8",
        )
        created.append(".gitignore")
    return {"status": "initialized" if created else "already_present", "code_root": str(root), "created": created}


def _copy_templates(target: Path) -> dict:
    source = TEMPLATES_ROOT.resolve()
    if not source.is_dir():
        return {"status": "template_missing", "reason": f"模板目录不存在：{source.name}"}
    target = target.expanduser().resolve()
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


def copy_lifecycle_into_docs(docs: Path) -> dict:
    """Copy lifecycle templates into the independent docs directory."""
    docs = docs.expanduser().resolve()
    if not docs.is_dir():
        docs.mkdir(parents=True, exist_ok=True)
    return _copy_templates(docs)


def copy_lifecycle_into_root(root: Path) -> dict:
    """Legacy compatibility for owner-less LAN projects; docs stay under root/docs."""
    return _copy_templates(_legacy_docs(root))


def _project_root(project_id: int, session: Session) -> Project:
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    root = Path(project.workspace_root).expanduser().resolve()
    if not root.is_dir():
        raise HTTPException(status_code=404, detail="workspace 不存在或不是目录")
    return project


@router.post("/{project_id}/bootstrap-docs")
def bootstrap_project_docs(project_id: int, db_session: Session = Depends(get_session)):
    project = _project_root(project_id, db_session)
    docs = docs_dir_for_project(project)
    return copy_lifecycle_into_docs(docs)


@router.get("/{project_id}/docs-tree")
def project_docs_tree(project_id: int, db_session: Session = Depends(get_session)):
    project = _project_root(project_id, db_session)
    docs = docs_dir_for_project(project)
    if not docs.is_dir():
        return {"status": "docs_missing", "reason": "独立文档目录尚未初始化；先 bootstrap-docs"}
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
        "independent_of_git": True,
        "file_count": files_total,
        "groups": [{"stage_dir": key, "files": value} for key, value in sorted(groups.items())],
    }
