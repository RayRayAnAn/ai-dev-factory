from __future__ import annotations

from fastapi import APIRouter, Header, Query

from app.auth import auth_status, check_authorization
from app.routers.chat import is_local_host

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/status")
def status():
    body = auth_status()
    return {"status": "ok", **body}


@router.get("/probe")
def probe(host: str = Query(""), authorization: str | None = Header(None, alias="Authorization")):
    allowed, code = check_authorization(authorization or "")
    return {
        "status": "ok",
        "allowed": allowed,
        "code": code,
        "local_host": is_local_host(host),
    }
