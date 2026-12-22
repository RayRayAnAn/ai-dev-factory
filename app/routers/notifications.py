from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import NotificationSub, NotificationSubCreate

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

PLATFORMS = {"feishu", "kanban"}


def serialize_sub(item: NotificationSub) -> dict[str, Any]:
    return {
        "id": item.id,
        "platform": item.platform,
        "chat_id": item.chat_id,
        "user_id": item.user_id,
        "task_id": item.task_id,
        "owner_profile": item.owner_profile,  # empty by default; no fake named adapter
        "last_event": item.last_event,
        "cursor": item.cursor,
        "created_at": item.created_at.isoformat(),
    }


@router.get("/config")
def notification_config():
    return {
        "status": "ok",
        "delivery_enabled": False,
        "reason": "Feishu/Kanban 通知投递 runner 未接入；仅登记订阅，不伪造事件送达。",
        "owner_profile_rule": "notifier owner 默认置空；named adapter HERMES_HOME=profile dir 未验证前不填。",
    }


@router.post("", status_code=201)
def create_subscription(payload: NotificationSubCreate, session: Session = Depends(get_session)):
    platform = payload.platform.strip().lower()
    chat_id = payload.chat_id.strip()
    if platform not in PLATFORMS:
        raise HTTPException(status_code=422, detail="platform 必须是 feishu/kanban")
    if not chat_id:
        raise HTTPException(status_code=422, detail="chat_id_required")
    sub = NotificationSub(
        platform=platform,
        chat_id=chat_id,
        user_id=(payload.user_id or "").strip() or None,
        task_id=(payload.task_id or "").strip() or None,
    )
    session.add(sub)
    session.commit()
    session.refresh(sub)
    return serialize_sub(sub)


@router.get("")
def list_subscriptions(
    task_id: Optional[str] = None,
    platform: Optional[str] = None,
    session: Session = Depends(get_session),
):
    statement = select(NotificationSub).order_by(NotificationSub.id)
    if task_id:
        statement = statement.where(NotificationSub.task_id == task_id.strip())
    if platform:
        statement = statement.where(NotificationSub.platform == platform.strip().lower())
    items = session.exec(statement).all()
    return {"status": "ok", "count": len(items), "delivery_enabled": False,
            "items": [serialize_sub(item) for item in items]}
