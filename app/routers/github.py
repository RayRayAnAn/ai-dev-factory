from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlmodel import Session, select

from app.models import GitHubDelivery, engine

router = APIRouter(prefix="/api/github", tags=["github"])


def webhook_secret() -> str:
    return (os.getenv("GITHUB_WEBHOOK_SECRET") or "").strip()


def safe_metadata(payload: dict[str, Any]) -> dict[str, Any]:
    repository = payload.get("repository") if isinstance(payload.get("repository"), dict) else {}
    pull_request = payload.get("pull_request") if isinstance(payload.get("pull_request"), dict) else {}
    pr_number = pull_request.get("number")
    return {
        "repository_full_name": repository.get("full_name"),
        "action": payload.get("action"),
        "ref": payload.get("ref"),
        "pr_number": pr_number if isinstance(pr_number, int) else None,
    }


@router.get("/config")
def github_config():
    with Session(engine) as session:
        total = len(session.exec(select(GitHubDelivery)).all())
    secret = webhook_secret()
    return {
        "secret_configured": bool(secret),
        "accepting_webhooks": bool(secret),
        "deliveries_total": total,
    }


@router.post("/webhook")
async def github_webhook(request: Request):
    secret = webhook_secret()
    if not secret:
        return JSONResponse(
            status_code=503,
            content={
                "code": "github_webhook_secret_not_configured",
                "detail": "GITHUB_WEBHOOK_SECRET 未配置；拒绝接收 GitHub 事件。",
            },
        )

    raw = await request.body()
    signature = (request.headers.get("x-hub-signature-256") or "").strip()
    if not signature:
        return JSONResponse(
            status_code=400,
            content={"code": "github_signature_missing", "detail": "缺少 X-Hub-Signature-256。"},
        )
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return JSONResponse(
            status_code=403,
            content={"code": "github_signature_invalid", "detail": "HMAC 签名校验失败。"},
        )

    delivery_id = (request.headers.get("x-github-delivery") or "").strip()
    if not delivery_id:
        return JSONResponse(
            status_code=400,
            content={"code": "github_delivery_id_missing", "detail": "缺少 X-GitHub-Delivery。"},
        )
    event_type = (request.headers.get("x-github-event") or "unknown").strip()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse(
            status_code=400,
            content={"code": "github_payload_invalid_json", "detail": "Webhook body 不是有效 JSON。"},
        )
    if not isinstance(payload, dict):
        return JSONResponse(
            status_code=400,
            content={"code": "github_payload_not_object", "detail": "Webhook body 必须是 JSON object。"},
        )

    metadata = safe_metadata(payload)
    with Session(engine) as session:
        existing = session.exec(
            select(GitHubDelivery).where(GitHubDelivery.delivery_id == delivery_id)
        ).first()
        if existing:
            return JSONResponse(
                status_code=200,
                content={"status": "duplicate", "delivery_id": delivery_id, "event_type": existing.event_type},
            )
        record = GitHubDelivery(delivery_id=delivery_id, event_type=event_type, **metadata)
        session.add(record)
        session.commit()
    return JSONResponse(
        status_code=201,
        content={"status": "accepted", "delivery_id": delivery_id, "event_type": event_type},
    )


@router.get("/deliveries")
def github_deliveries(limit: int = 20):
    limit = max(1, min(50, limit))
    with Session(engine) as session:
        records = sorted(
            session.exec(select(GitHubDelivery)).all(),
            key=lambda item: item.received_at,
            reverse=True,
        )
    items = [
        {
            "delivery_id": item.delivery_id,
            "event_type": item.event_type,
            "repository_full_name": item.repository_full_name,
            "action": item.action,
            "ref": item.ref,
            "pr_number": item.pr_number,
            "received_at": item.received_at.isoformat(),
        }
        for item in records[:limit]
    ]
    return {"status": "ok", "total": len(records), "items": items}
