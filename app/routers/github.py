from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlmodel import Session, select

from app.models import GitHubDelivery, engine

router = APIRouter(prefix="/api/github", tags=["github"])

REPO_ROOT = Path(__file__).resolve().parents[2]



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

def git_read(root: Path, args: list[str]) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=3.0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    if completed.returncode != 0:
        return False, (completed.stderr or "").strip()
    return True, (completed.stdout or "").strip()


def workflow_jobs(root: Path) -> tuple[bool, bool, list[str]]:
    workflow_path = root / ".github" / "workflows" / "ci.yml"
    if not workflow_path.exists():
        return False, True, []
    try:
        body = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return True, False, []
    jobs = body.get("jobs") if isinstance(body, dict) else None
    if not isinstance(jobs, dict):
        return True, False, []
    return True, True, sorted(str(name) for name in jobs.keys())


def ruleset_checks(root: Path) -> tuple[bool, bool, list[str]]:
    ruleset_path = root / ".github" / "rulesets" / "main-protection.json"
    if not ruleset_path.exists():
        return False, True, []
    try:
        body = json.loads(ruleset_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True, False, []
    if not isinstance(body, dict) or body.get("target") != "branch":
        return True, False, []
    rules = body.get("rules")
    if not isinstance(rules, list):
        return True, False, []
    contexts: list[str] = []
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("type") != "required_status_checks":
            continue
        params = rule.get("parameters")
        checks = params.get("required_status_checks") if isinstance(params, dict) else None
        if isinstance(checks, list):
            contexts.extend(
                str(check.get("context")) for check in checks if isinstance(check, dict) and check.get("context")
            )
    return True, True, sorted(contexts)


@router.get("/repo-readiness")
def github_repo_readiness():
    root = REPO_ROOT
    workflow_exists, workflow_valid, jobs = workflow_jobs(root)
    ruleset_exists, ruleset_valid, required_checks = ruleset_checks(root)

    if not workflow_exists or not ruleset_exists:
        return {
            "status": "repo_skeleton_missing",
            "workflow_exists": workflow_exists,
            "ruleset_exists": ruleset_exists,
            "actions_green": False,
            "reason": "仓库缺少 CI workflow 或 ruleset；不伪造 PR checks。",
        }
    if not workflow_valid or not ruleset_valid:
        return {
            "status": "repo_skeleton_invalid",
            "workflow_exists": True,
            "ruleset_exists": True,
            "actions_green": False,
            "reason": "workflow YAML 或 ruleset JSON 无效；不伪造 PR checks。",
        }

    checks_match = all(context in jobs for context in required_checks)
    if not checks_match:
        return {
            "status": "repo_skeleton_invalid",
            "workflow_exists": True,
            "jobs": jobs,
            "ruleset_exists": True,
            "required_status_checks": required_checks,
            "required_checks_match": False,
            "remote_configured": False,
            "remote_names": [],
            "head_commit": None,
            "actions_green": False,
            "reason": "ruleset required status checks 与 workflow jobs 不匹配；拒绝伪造PR门禁。",
        }
    git_ok, remote_text = git_read(root, ["remote"])
    head_ok, head_commit = git_read(root, ["rev-parse", "--short", "HEAD"])
    remote_names = sorted(remote_text.split()) if git_ok and remote_text else []
    remote_configured = bool(remote_names)
    status_value = "repo_ready_not_pushed" if not remote_configured else "remote_configured_actions_unverified"
    return {
        "status": status_value,
        "workflow_exists": True,
        "jobs": jobs,
        "ruleset_exists": True,
        "required_status_checks": required_checks,
        "required_checks_match": checks_match,
        "remote_configured": remote_configured,
        "remote_names": remote_names,  # names only; never echo URLs/credentials
        "head_commit": head_commit if head_ok else None,
        "actions_green": False,  # no GitHub hosted Actions evidence yet
        "reason": (
            "本地CI/ruleset骨架已校验，但repo未创建/推送远端；没有hosted Actions绿证，不伪造PR check结论。"
            if not remote_configured
            else "远端已配置但尚未取得hosted Actions实际绿证；不伪造PR check结论。"
        ),
    }