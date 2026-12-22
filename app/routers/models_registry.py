from __future__ import annotations

import os
import re
import time
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models import ModelProfile, ModelProfileCreate, ModelProfileUpdate, engine
from app.routers.chat import is_local_host

router = APIRouter(prefix="/api/models", tags=["models"])
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def model_base_is_local(base_url: str) -> bool:
    parsed = urlparse((base_url or "").strip())
    if parsed.scheme not in {"http", "https"}:
        return False
    return is_local_host(parsed.netloc)


def key_presence(profile: ModelProfile) -> bool:
    env_name = profile.api_key_env or "MODEL_API_KEY"
    return bool(os.getenv(env_name))


def serialize_profile(profile: ModelProfile) -> dict:
    return {
        "id": profile.id,
        "name": profile.name,
        "base_url": profile.base_url,
        "model_id": profile.model_id,
        "context_length": profile.context_length,
        "max_tokens": profile.max_tokens,
        "thinking_budget": profile.thinking_budget,
        "precision": profile.precision,
        "api_key_env": profile.api_key_env,
        "api_key_configured": key_presence(profile),
        "enabled": profile.enabled,
        "created_at": profile.created_at.isoformat(),
    }


def valid_api_key_env(value: str | None) -> bool:
    if not value:
        return True
    return bool(ENV_NAME_RE.fullmatch(value.strip()))


@router.get("")
def list_models():
    with Session(engine, expire_on_commit=False) as session:
        profiles = sorted(session.exec(select(ModelProfile)).all(), key=lambda item: item.id or 0)
    return {"status": "ok", "count": len(profiles), "items": [serialize_profile(item) for item in profiles]}


@router.post("")
def create_model(payload: ModelProfileCreate):
    if not model_base_is_local(payload.base_url):
        return JSONResponse(
            status_code=422,
            content={"code": "model_endpoint_not_local", "detail": "staging 仅允许 loopback/RFC1918 模型端点。"},
        )
    if not valid_api_key_env(payload.api_key_env):
        return JSONResponse(
            status_code=422,
            content={"code": "model_api_key_env_invalid", "detail": "api_key_env 只接受环境变量名，绝不存密钥值。"},
        )
    with Session(engine, expire_on_commit=False) as session:
        record = ModelProfile(**payload.model_dump())
        session.add(record)
        try:
            session.commit()
        except IntegrityError:
            return JSONResponse(status_code=409, content={"code": "model_name_duplicate", "detail": "模型配置名已存在。"})
    return JSONResponse(status_code=201, content={"status": "created", "item": serialize_profile(record)})


@router.patch("/{profile_id}")
def update_model(profile_id: int, payload: ModelProfileUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if "base_url" in changes and not model_base_is_local(changes["base_url"]):
        return JSONResponse(
            status_code=422,
            content={"code": "model_endpoint_not_local", "detail": "staging 仅允许 loopback/RFC1918 模型端点。"},
        )
    if "api_key_env" in changes and not valid_api_key_env(changes["api_key_env"]):
        return JSONResponse(
            status_code=422,
            content={"code": "model_api_key_env_invalid", "detail": "api_key_env 只接受环境变量名，绝不存密钥值。"},
        )
    with Session(engine, expire_on_commit=False) as session:
        profile = session.get(ModelProfile, profile_id)
        if not profile:
            raise HTTPException(status_code=404, detail="模型配置不存在")
        for field, value in changes.items():
            setattr(profile, field, value)
        session.add(profile)
        try:
            session.commit()
        except IntegrityError:
            return JSONResponse(
                status_code=409,
                content={"code": "model_name_duplicate", "detail": "模型配置名已存在。"},
            )
        item = serialize_profile(profile)
    return {"status": "updated", "item": item}

@router.post("/{profile_id}/test")
def test_model_connection(profile_id: int):
    with Session(engine, expire_on_commit=False) as session:
        profile = session.get(ModelProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    base_url = profile.base_url.rstrip("/")
    if not model_base_is_local(base_url):
        return JSONResponse(
            status_code=422,
            content={"code": "model_endpoint_not_local", "detail": "测试连接仅允许 loopback/RFC1918 模型端点。"},
        )
    key_env = profile.api_key_env or "MODEL_API_KEY"
    api_key = os.getenv(key_env)
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    started = time.perf_counter()
    try:
        response = httpx.get(f"{base_url}/models", headers=headers, timeout=5.0)
    except httpx.RequestError as exc:
        return JSONResponse(
            status_code=502,
            content={
                "status": "unreachable",
                "reason": type(exc).__name__,
                "api_key_configured": bool(api_key),
            },
        )
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    provider_ids: list[str] = []
    try:
        body = response.json()
        data = body.get("data") if isinstance(body, dict) else None
        if isinstance(data, list):
            provider_ids = [str(item.get("id")) for item in data[:20] if isinstance(item, dict)]
    except ValueError:
        provider_ids = []
    status_value = "ok" if response.status_code == 200 else "model_unhealthy"
    return {
        "status": status_value,
        "http_status": response.status_code,
        "provider_ids": provider_ids,
        "api_key_configured": bool(api_key),
        "latency_ms": latency_ms,
    }
