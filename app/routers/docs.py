from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.audit import record_audit

from app.db import get_session
from app.models import DOC_STAGES, DOC_STATUSES, Document, DocumentCreate, DocumentStatusUpdate, DocumentUpdate, Project

router = APIRouter(prefix="/api/docs", tags=["docs"])


@router.get("")
def list_documents(project_id: int | None = None, session: Session = Depends(get_session)):
    statement = select(Document).order_by(Document.id)
    if project_id is not None:
        statement = statement.where(Document.project_id == project_id)
    return session.exec(statement).all()


@router.post("", status_code=201)
def create_document(payload: DocumentCreate, session: Session = Depends(get_session)):
    project = session.get(Project, payload.project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    if payload.stage not in DOC_STAGES:
        raise HTTPException(status_code=400, detail="文档阶段必须是00-08")
    doc = Document(
        project_id=payload.project_id,
        stage=payload.stage,
        title=payload.title.strip(),
        path=(payload.path or None),
        owner=(payload.owner or None),
        content_md=payload.content_md,
    )
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc


@router.get("/{doc_id}")
def get_document(doc_id: int, session: Session = Depends(get_session)):
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.patch("/{doc_id}")
def update_document(doc_id: int, payload: DocumentUpdate, session: Session = Depends(get_session)):
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    changed = False
    if payload.title is not None:
        doc.title = payload.title.strip()
        changed = True
    if payload.path is not None:
        doc.path = payload.path or None
        changed = True
    if payload.owner is not None:
        doc.owner = payload.owner or None
        changed = True
    if payload.content_md is not None:
        doc.content_md = payload.content_md
        changed = True
    if not changed:
        raise HTTPException(status_code=400, detail="没有可更新字段")
    doc.version += 1
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc


@router.patch("/{doc_id}/status")
def update_document_status(doc_id: int, payload: DocumentStatusUpdate, session: Session = Depends(get_session)):
    if payload.status not in DOC_STATUSES:
        raise HTTPException(status_code=400, detail="状态必须是 draft/review/published")
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    previous = doc.status
    doc.status = payload.status
    if payload.status == "published" and previous != "published":
        doc.version += 1
    session.add(doc)
    session.commit()
    record_audit(
        "document_status_change",
        actor=(doc.owner or "anonymous"),
        role="approver" if payload.status in {"review", "published"} else None,
        target_type="document",
        target_id=doc.id,
        detail={"previous": previous, "new": payload.status, "version": doc.version},
    )
    session.refresh(doc)
    return doc
