from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import Session, select

from app.accounts import can_access_project, current_account
from app.models import ProjectUpload, engine, get_session
from app.uploads import UploadValidationError, save_project_upload, serialize_upload, validate_filename, validate_size

router = APIRouter(prefix="/api/projects", tags=["project-uploads"])


def _project_or_404(session: Session, project_id: int):
    from app.models import Project
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


def _check_access(request: Request, project) -> None:
    if not can_access_project(request, project):
        raise HTTPException(status_code=404, detail="project_not_visible_for_account")


def _root(project) -> "Path":
    from pathlib import Path
    root = Path(project.workspace_root).expanduser().resolve()
    if not root.is_dir():
        raise HTTPException(status_code=409, detail="project_workspace_missing")
    return root


@router.post("/{project_id}/uploads", status_code=201)
def upload_project_file(
    project_id: int,
    request: Request,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
):
    project = _project_or_404(session, project_id)
    _check_access(request, project)
    try:
        safe_name, ext, kind = validate_filename(file.filename or "")
    except UploadValidationError as exc:
        raise HTTPException(status_code=422, detail=f"{exc.code}:{exc.detail}") from None
    data = file.file.read()
    try:
        validate_size(kind, len(data))
    except UploadValidationError as exc:
        raise HTTPException(status_code=413 if exc.code == "file_too_large" else 422,
                            detail=f"{exc.code}:{exc.detail}") from None
    mime_type = file.content_type or "application/octet-stream"
    account = current_account(request)
    try:
        record = save_project_upload(session, project, account.id if account else None,
                                     safe_name, kind, mime_type, data)
    except UploadValidationError as exc:
        raise HTTPException(status_code=409 if exc.code == "project_workspace_missing" else 422,
                            detail=f"{exc.code}:{exc.detail}") from None
    return {"status": "uploaded", "item": serialize_upload(record, project_id)}


@router.get("/{project_id}/uploads")
def list_project_uploads(
    project_id: int,
    request: Request = ...,
    session: Session = Depends(get_session),
):
    project = _project_or_404(session, project_id)
    _check_access(request, project)
    rows = session.exec(
        select(ProjectUpload).where(ProjectUpload.project_id == project_id)
        .order_by(ProjectUpload.id.desc())  # type: ignore[attr-defined]
    ).all()
    return {
        "status": "ok",
        "project_id": project_id,
        "count": len(rows),
        "items": [serialize_upload(row, project_id) for row in rows],
    }


@router.get("/{project_id}/uploads/{upload_id}")
def download_project_upload(
    project_id: int,
    upload_id: int,
    request: Request = ...,
    session: Session = Depends(get_session),
):
    project = _project_or_404(session, project_id)
    _check_access(request, project)
    record = session.get(ProjectUpload, upload_id)
    if record is None or record.project_id != project_id:
        raise HTTPException(status_code=404, detail="upload_not_found")
    root = _root(project)
    target = (root / record.rel_path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="upload_file_missing_or_unsafe")
    return FileResponse(target, media_type=record.mime_type or "application/octet-stream",
                        filename=record.filename)
