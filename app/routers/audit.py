from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select

from app.db import get_session
from app.models import AuditLog

router = APIRouter(prefix="/api/audit", tags=["audit"])


def serialize_audit(item: AuditLog) -> dict[str, Any]:
    detail: Any = item.detail_json
    if item.detail_json:
        try:
            detail = json.loads(item.detail_json)
        except json.JSONDecodeError:
            detail = item.detail_json
    return {
        "id": item.id,
        "actor": item.actor,
        "role": item.role,
        "action": item.action,
        "target_type": item.target_type,
        "target_id": item.target_id,
        "detail": detail,
        "created_at": item.created_at.isoformat(),
    }


@router.get("")
def list_audit(
    limit: int = Query(50, ge=1, le=200),
    action: str | None = Query(None),
    session: Session = Depends(get_session),
):
    statement = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if action:
        statement = statement.where(AuditLog.action == action.strip()[:120])
    items = session.exec(statement.limit(limit)).all()
    return {"status": "ok", "count": len(items), "items": [serialize_audit(item) for item in items]}
