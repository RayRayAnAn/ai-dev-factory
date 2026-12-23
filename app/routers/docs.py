from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlmodel import Session, select

from app.audit import record_audit

from app.db import get_session
from app.accounts import can_access_project, visible_project_ids
from app.models import DOC_STAGES, DOC_STATUSES
from app.models import DocApproval
from app.models import DocApproveCreate
from app.models import Document, DocumentCreate
from app.models import DocumentStatusUpdate
from app.models import DocumentUpdate
from app.models import DocVersion
from app.models import Project

router = APIRouter(prefix="/api/docs", tags=["docs"])


@router.get("")
def list_documents(project_id: int | None = None, request: Request = ..., session: Session = Depends(get_session)):
    visible_ids = visible_project_ids(request, session)
    if project_id is not None and int(project_id) not in visible_ids:
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    statement = select(Document).where(Document.project_id.in_(visible_ids)).order_by(Document.id)
    return session.exec(statement).all()


@router.post("", status_code=201)
def create_document(payload: DocumentCreate, request: Request = ..., session: Session = Depends(get_session)):
    project = session.get(Project, payload.project_id)
    if not can_access_project(request, project):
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


@router.post("/{doc_id}/approve", status_code=201)
def approve_document(
    doc_id: int,
    payload: DocApproveCreate,
    session: Session = Depends(get_session),
):
    reviewer_name = payload.reviewer_name.strip()
    if not reviewer_name:
        raise HTTPException(status_code=422, detail="reviewer_name_required")
    if payload.decision not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="decision 必须是 approved/rejected")
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    from app.rbac import approval_allowed

    if not approval_allowed(session, doc.project_id, reviewer_name):
        return JSONResponse(
            status_code=403,
            content={"code": "role_forbidden",
                     "detail": f"成员 {reviewer_name} 在项目 {doc.project_id} 无 approver/admin 角色。"},
        )
    approval = DocApproval(
        doc_id=doc.id,
        version=doc.version,
        reviewer_name=reviewer_name,
        decision=payload.decision,
    )
    session.add(approval)
    session.commit()
    record_audit(
        f"document_{payload.decision}",
        actor=reviewer_name,
        role="approver",
        target_type="document",
        target_id=doc.id,
        detail={"version": doc.version, "decision": payload.decision},
    )
    session.refresh(approval)
    return {"status": "recorded", "doc_id": doc.id, "version": approval.version,
            "reviewer_name": reviewer_name, "decision": payload.decision}


@router.get("/{doc_id}/versions")
def list_doc_versions(doc_id: int, session: Session = Depends(get_session)):
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    rows = session.exec(
        select(DocVersion).where(DocVersion.doc_id == doc_id).order_by(DocVersion.version.desc())
    ).all()
    return {"status": "ok", "doc_id": doc_id, "count": len(rows),
            "items": [{"version": r.version, "status": r.status, "approver": r.approver,
                       "created_at": r.created_at.isoformat()} for r in rows]}


@router.get("/{doc_id}/approvals")
def list_doc_approvals(doc_id: int, session: Session = Depends(get_session)):
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    rows = session.exec(
        select(DocApproval).where(DocApproval.doc_id == doc_id).order_by(DocApproval.id.desc())
    ).all()
    return {"status": "ok", "doc_id": doc_id, "count": len(rows),
            "items": [{"id": r.id, "version": r.version, "reviewer_name": r.reviewer_name,
                       "decision": r.decision, "created_at": r.created_at.isoformat()} for r in rows]}


@router.patch("/{doc_id}/status")
def update_document_status(doc_id: int, payload: DocumentStatusUpdate, session: Session = Depends(get_session)):
    if payload.status not in DOC_STATUSES:
        raise HTTPException(status_code=400, detail="状态必须是 draft/review/published")
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    previous = doc.status
    approver_name: str | None = None
    if payload.status == "published" and previous != "published":
        approved = session.exec(
            select(DocApproval).where(
                DocApproval.doc_id == doc.id,
                DocApproval.version == doc.version,
                DocApproval.decision == "approved",
            )
        ).first()
        if approved is None:
            return JSONResponse(
                status_code=409,
                content={
                    "code": "doc_approval_required",
                    "detail": f"文档 v{doc.version} 无 approved 审批记录；禁止跳过人工评审直接发布。",
                },
            )
        approver_name = approved.reviewer_name
        doc.status = payload.status
        doc.version += 1
        snapshot = DocVersion(
            doc_id=doc.id,
            version=doc.version,
            status="published",
            content_md=doc.content_md,
            approver=approver_name,
        )
        session.add(snapshot)
    else:
        doc.status = payload.status
    session.add(doc)
    session.commit()
    record_audit(
        "document_status_change",
        actor=(doc.owner or approver_name or "anonymous"),
        role="approver" if payload.status in {"review", "published"} else None,
        target_type="document",
        target_id=doc.id,
        detail={"previous": previous, "new": payload.status, "version": doc.version},
    )
    session.refresh(doc)
    return doc
