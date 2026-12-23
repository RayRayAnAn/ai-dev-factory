from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlmodel import Session

from app.audit import record_audit
from app.auth import auth_mode, auth_role_valid, auth_status, check_authorization
from app.db import get_session
from app.models import Project
from app.routers.chat import is_local_host
from app.routers.workspace import SKIP_DIRS, _is_sensitive, _project_root, _relative_target

router = APIRouter(prefix="/api/workspace", tags=["terminal"])

ALLOWED_COMMANDS = ["pwd", "ls", "git_status", "git_log", "git_diff"]
MAX_OUTPUT = 32 * 1024


def _terminal_enabled() -> bool:
    return os.getenv("TERMINAL_ENABLED", "false").strip().lower() == "true"


def execute_read_only(root: Path, command: str, path: str = "") -> dict:
    if command not in ALLOWED_COMMANDS:
        return {"status": "denied", "detail": "command 不在只读 allowlist"}
    if command == "pwd":
        return {"status": "ok", "output": str(root)}
    if command == "ls":
        target, rel = _relative_target(root, path)
        if not target.is_dir():
            return {"status": "not_found", "detail": "目录不存在"}
        names = []
        try:
            for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if child.name.lower() in SKIP_DIRS:
                    continue
                item_rel = str(child.relative_to(root)).replace("\\", "/")
                if _is_sensitive(item_rel):
                    continue
                names.append(child.name + ("/" if child.is_dir() else ""))
        except OSError as exc:
            return {"status": "error", "detail": f"目录不可读: {exc.__class__.__name__}"}
        return {"status": "ok", "output": "\n".join(names[:200])}

    probe = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if probe.returncode != 0:
        return {"status": "git_unavailable", "detail": "workspace 不是 Git 仓库"}
    args = {
        "git_status": ["status", "--porcelain=v1", "--branch"],
        "git_log": ["log", "-5", "--format=%h %s"],
        "git_diff": ["diff", "--no-color", "--unified=3"],
    }[command]
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=8,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "detail": "git 命令超时"}
    output = result.stdout[-MAX_OUTPUT:]
    return {
        "status": "ok" if result.returncode == 0 else "git_error",
        "output": output,
        "error_class": result.stderr.splitlines()[0][:180] if result.returncode != 0 and result.stderr else None,
    }


@router.get("/terminal/config")
def terminal_config():
    enabled = _terminal_enabled()
    status_body = auth_status()
    return {
        "status": "ok",
        "enabled": enabled,
        "allowlist": ALLOWED_COMMANDS,
        "auth_mode": auth_mode(),
        "token_configured": status_body["token_configured"],
        "reason_if_disabled": None if enabled else "JWT/RBAC 未接入；公网阶段默认关闭，只保留安全骨架",
    }


@router.websocket("/terminal")
async def terminal_socket(
    websocket: WebSocket,
    project_id: int = Query(...),
    db_session: Session = Depends(get_session),
):
    await websocket.accept()
    allowed, auth_code = check_authorization(websocket.headers.get("authorization", ""))
    if not allowed:
        record_audit(
            "auth_denied",
            target_type="terminal_ws",
            target_id=project_id,
            detail={"code": auth_code},
        )
        await websocket.send_json({"type": "error", "detail": auth_code})
        await websocket.close(code=1008)
        return
    if not auth_role_valid():
        record_audit(
            "rbac_denied",
            target_type="terminal_ws",
            target_id=project_id,
            detail={"code": "auth_role_invalid"},
        )
        await websocket.send_json({"type": "error", "detail": "auth_role_invalid"})
        await websocket.close(code=1008)
        return
    if not is_local_host(websocket.headers.get("host", "")):
        await websocket.send_json({"type": "error", "detail": "terminal_public_host_blocked"})
        await websocket.close(code=1008)
        return
    if not _terminal_enabled():
        await websocket.send_json({"type": "error", "detail": "terminal_disabled"})
        await websocket.close(code=1008)
        return
    try:
        root = _project_root(project_id, db_session)
    except HTTPException as exc:
        await websocket.send_json({"type": "error", "detail": str(exc.detail)})
        await websocket.close(code=1008)
        return

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "消息必须是 JSON"})
                continue
            command = str(message.get("command", ""))
            path = str(message.get("path", ""))
            result = execute_read_only(root, command, path)
            record_audit(
                "terminal_command",
                target_type="project",
                target_id=project_id,
                detail={"command": command, "path": path[:200], "status": result["status"]},
            )
            await websocket.send_json({"type": "result", "command": command, **result})
    except WebSocketDisconnect:
        return
