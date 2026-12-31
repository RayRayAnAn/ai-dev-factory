from __future__ import annotations

import re
import shutil
import subprocess
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query, Request
from app.accounts import current_account

router = APIRouter(prefix="/api/git", tags=["git-branches"])

MAX_REMOTE_CHARS = 1024
MAX_BRANCHES = 120


def _safe_remote(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        raise HTTPException(status_code=422, detail="Git地址必填")
    if len(value) > MAX_REMOTE_CHARS:
        raise HTTPException(status_code=422, detail="Git地址过长")
    if "\n" in value or "\r" in value:
        raise HTTPException(status_code=422, detail="Git地址含非法字符")
    parsed = urlparse(value)
    scheme = (parsed.scheme or "").lower()
    if parsed.password:
        raise HTTPException(status_code=422, detail="Git地址不得内嵌密码；私库用SSH/令牌环境变量")
    if scheme in {"http", "https"} and parsed.username:
        raise HTTPException(status_code=422, detail="Git地址不得内嵌用户名；私库用SSH/令牌环境变量")
    if scheme not in {"http", "https", "ssh", "file"} and not re.match(r"^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[^\s]+$", value):
        raise HTTPException(status_code=422, detail="Git地址需 http/https/ssh/file 或 git@host:path")
    return value


def _git_binary() -> str:
    found = shutil.which("git")
    if not found:
        raise HTTPException(status_code=503, detail="本机 git 不可用")
    return found


def _parse_heads(stdout: str) -> list[str]:
    branches = []
    for line in stdout.splitlines():
        parts = line.strip().split("\t")
        if len(parts) < 2:
            continue
        ref = parts[1]
        prefix = "refs/heads/"
        if not ref.startswith(prefix):
            continue
        name = ref[len(prefix):].strip()
        if name and name not in branches:
            branches.append(name)
    return sorted(branches)[:MAX_BRANCHES]


@router.get("/branches")
def remote_branches(request: Request, remote_url: str = Query(...)):
    if current_account(request) is None:
        raise HTTPException(status_code=401, detail="请先登录后再加载 Git 分支")
    remote = _safe_remote(remote_url)
    git_bin = _git_binary()
    try:
        proc = subprocess.run(
            [git_bin, "ls-remote", "--heads", remote],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="branch_list_timeout:20s") from None
    except OSError as exc:
        raise HTTPException(status_code=503, detail=f"branch_list_git_unavailable:{type(exc).__name__}") from None
    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""
        raise HTTPException(status_code=502, detail=f"branch_list_failed:{err[:160] or proc.returncode}")
    items = _parse_heads(proc.stdout or "")
    if not items:
        raise HTTPException(status_code=502, detail="branch_list_empty:远端无分支或权限不足")
    return {
        "status": "ok",
        "remote_url": remote,
        "count": len(items),
        "items": [{"name": name} for name in items],
    }
