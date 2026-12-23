from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from typing import Optional

from pypdf import PdfReader
from sqlmodel import Session

DOC_EXTS = {".pdf", ".docx", ".md", ".txt"}
IMAGE_EXTS = {".png", ".jpg", ".webp"}
MAX_DOC_BYTES = 20 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
TEXT_CAP = 200_000


class UploadValidationError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail or code


def validate_filename(raw_name: str) -> tuple[str, str, str]:
    raw = (raw_name or "").replace("\\", "/")
    base = Path(raw).name.strip()
    if not base:
        raise UploadValidationError("upload_filename_empty")
    lower = base.lower()
    if ".env" in lower or lower.endswith(".key") or ".ssh" in lower:
        raise UploadValidationError("unsafe_secret_filename", "拒绝 .env/*.key/.ssh 上传")
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120]
    ext = Path(safe).suffix.lower()
    if ext in DOC_EXTS:
        return safe, ext, "doc"
    if ext in IMAGE_EXTS:
        return safe, ext, "image"
    raise UploadValidationError("upload_extension_not_allowed", f"白名单：{sorted(DOC_EXTS | IMAGE_EXTS)}")


def validate_size(kind: str, size: int) -> None:
    limit = MAX_IMAGE_BYTES if kind == "image" else MAX_DOC_BYTES
    if size <= 0:
        raise UploadValidationError("upload_empty")
    if size > limit:
        raise UploadValidationError("file_too_large", f"{kind} 上限 {limit} bytes，实际 {size}")


def extract_text(safe_name: str, data: bytes) -> tuple[str, str, str]:
    ext = Path(safe_name).suffix.lower()
    try:
        if ext == ".pdf":
            reader = PdfReader(BytesIO(data))
            if getattr(reader, "is_encrypted", False):
                try:
                    reader.decrypt("")
                except Exception:
                    return "extract_unavailable", "", "pdf_encrypted"
            chunks: list[str] = []
            for page in reader.pages:
                try:
                    chunks.append(page.extract_text() or "")
                except Exception as exc:
                    return "extract_unavailable", "", f"pdf_page_extract_failed:{type(exc).__name__}"
            text = "\n".join(chunks)[:TEXT_CAP]
            return "ok", text, ""
        if ext == ".docx":
            with __import__("zipfile").ZipFile(BytesIO(data)) as archive:
                if "word/document.xml" not in archive.namelist():
                    return "extract_unavailable", "", "docx_word_document_missing"
                root = ET.fromstring(archive.read("word/document.xml"))
            chunks = [node.text or "" for node in root.iter() if node.tag.endswith("}t")]
            text = "\n".join(chunks)[:TEXT_CAP]
            return "ok", text, ""
        if ext in {".md", ".txt"}:
            text = data.decode("utf-8", errors="replace")[:TEXT_CAP]
            return "ok", text, ""
        if ext in IMAGE_EXTS:
            return "image_path", "", ""
    except Exception as exc:
        return "extract_unavailable", "", f"extractor_failed:{type(exc).__name__}"
    return "extract_unavailable", "", f"no_extractor_for:{ext}"


def safe_workspace_root(project) -> Path:
    root = Path(project.workspace_root).expanduser().resolve()
    if not root.is_dir():
        raise UploadValidationError("project_workspace_missing", str(root))
    return root


def save_project_upload(
    session: Session,
    project,
    uploader_account_id: Optional[int],
    safe_name: str,
    kind: str,
    mime_type: str,
    data: bytes,
) -> object:
    from app.models import ProjectUpload
    root = safe_workspace_root(project)
    sha256 = hashlib.sha256(data).hexdigest()
    directory = (root / "uploads" / sha256[:12]).resolve()
    if not directory.is_relative_to(root):
        raise UploadValidationError("upload_path_outside_safe_root")
    directory.mkdir(parents=True, exist_ok=True)
    target = (directory / safe_name).resolve()
    if not target.is_relative_to(root):
        raise UploadValidationError("upload_path_outside_safe_root")
    target.write_bytes(data)
    text_status, extracted_text, reason = extract_text(safe_name, data)
    record = ProjectUpload(
        project_id=project.id,
        uploader_account_id=uploader_account_id,
        filename=safe_name,
        rel_path=target.relative_to(root).as_posix(),
        sha256=sha256,
        size=len(data),
        mime_type=mime_type or "application/octet-stream",
        kind=kind,
        text_status=text_status,
        extracted_text=extracted_text,
        extract_reason=reason,
    )
    session.add(record)
    session.commit()
    return record


def serialize_upload(record, project_id: int) -> dict:
    from app.models import ProjectUpload
    assert isinstance(record, ProjectUpload)
    return {
        "id": record.id,
        "project_id": record.project_id,
        "filename": record.filename,
        "rel_path": record.rel_path,
        "sha256": record.sha256,
        "size": record.size,
        "mime_type": record.mime_type,
        "kind": record.kind,
        "text_status": record.text_status,
        "extract_reason": record.extract_reason,
        "text_preview": record.extracted_text[:300],
        "download_url": f"/api/projects/{project_id}/uploads/{record.id}",
        "created_at": record.created_at.isoformat(),
    }
