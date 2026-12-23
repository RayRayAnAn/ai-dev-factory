from __future__ import annotations

import json
import os
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

import ipaddress

from app.audit import record_audit
from app.auth import auth_role, check_authorization, model_compute_decision

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=32)
    thinking_budget: int = Field(default=2048, ge=64, le=8192)
    max_tokens: int = Field(default=4096, ge=64, le=16384)


def _model_settings() -> dict:
    return {
        "base_url": os.getenv("MODEL_BASE_URL", "http://127.0.0.1:8000/v1"),
        "api_key": os.getenv("MODEL_API_KEY", ""),
        "model": os.getenv("CHAT_MODEL", "deepseek-v41-oq2e"),
        "thinking_budget_default": int(os.getenv("CHAT_THINKING_BUDGET", "2048")),
    }


def parse_openai_sse_line(line: str) -> Optional[dict]:
    """Return a safe local event for one OpenAI-compatible SSE data line."""
    if not line.startswith("data:"):
        return None
    raw = line[5:].strip()
    if not raw:
        return None
    if raw == "[DONE]":
        return {"type": "done"}
    try:
        chunk = json.loads(raw)
    except json.JSONDecodeError:
        return None
    choices = chunk.get("choices") or []
    if not choices:
        usage = chunk.get("usage")
        return {"type": "done", "usage": usage} if usage else None
    delta = choices[0].get("delta") or {}
    event = {"type": "delta"}
    if delta.get("reasoning_content"):
        event["reasoning"] = delta["reasoning_content"]
    if delta.get("content"):
        event["content"] = delta["content"]
    if len(event) == 1:
        return None
    return event


def _sse(payload: dict) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


def is_local_host(host_header: str) -> bool:
    host = (host_header or "").strip().lower()
    if host.startswith("["):
        end = host.find("]")
        bare = host[: end + 1] if end >= 0 else host
    else:
        bare = host.split(":", 1)[0]
    if bare in {"127.0.0.1", "localhost", "[::1]", "::1"}:
        return True
    try:
        addr = ipaddress.ip_address(bare)
    except ValueError:
        return False
    return isinstance(addr, ipaddress.IPv4Address) and addr.is_private


@router.get("/config")
def chat_config():
    settings = _model_settings()
    return {
        "status": "ok",
        "model": settings["model"],
        "base_url": settings["base_url"],
        "key_configured": bool(settings["api_key"]),
        "thinking_budget_default": settings["thinking_budget_default"],
    }


@router.post("")
def chat_stream(payload: ChatRequest, request: Request):
    allowed, auth_code = check_authorization(request.headers.get("authorization", ""))
    if not allowed:
        record_audit("auth_denied", target_type="chat", detail={"code": auth_code})
        return JSONResponse(
            status_code=503 if auth_code == "auth_token_not_configured" else 401,
            content={
                "detail": f"Chat SSE 认证失败：{auth_code}；拒绝匿名消耗本机模型算力。",
                "code": auth_code,
            },
        )
    compute_allowed, role_code = model_compute_decision()
    if not compute_allowed:
        record_audit(
            "rbac_denied",
            target_type="chat",
            detail={"code": role_code, "actor_role": auth_role()},
        )
        return JSONResponse(
            status_code=503 if role_code == "auth_role_invalid" else 403,
            content={
                "detail": f"Chat RBAC 拒绝：{role_code}；viewer 不消耗本机模型算力。",
                "code": role_code,
            },
        )
    settings = _model_settings()
    if not settings["api_key"]:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "本机模型 API key 未注入运行环境；不会伪造回答。",
                "code": "chat_model_key_not_configured",
            },
        )
    if not is_local_host(request.headers.get("host", "")):
        return JSONResponse(
            status_code=403,
            content={
                "detail": "公网Host未接入JWT/RBAC；禁止匿名消耗本机模型算力。",
                "code": "chat_public_host_blocked",
            },
        )

    upstream_body = {
        "model": settings["model"],
        "messages": [m.model_dump() for m in payload.messages],
        "stream": True,
        "thinking_budget": payload.thinking_budget,
        "max_tokens": payload.max_tokens,
    }

    async def event_stream():
        url = settings["base_url"].rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings['api_key']}",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(connect=10.0, read=600.0, write=30.0, pool=10.0)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", url, json=upstream_body, headers=headers) as response:
                    if response.status_code != 200:
                        await response.aread()
                        yield _sse({
                            "type": "error",
                            "detail": f"上游模型 HTTP {response.status_code}",
                        })
                        return
                    async for line in response.aiter_lines():
                        event = parse_openai_sse_line(line)
                        if not event:
                            continue
                        yield _sse(event)
                        if event["type"] == "done":
                            return
        except httpx.TimeoutException:
            yield _sse({"type": "error", "detail": "上游模型超时"})
        except httpx.HTTPError as exc:
            yield _sse({"type": "error", "detail": f"上游连接失败: {exc.__class__.__name__}"})
        except Exception as exc:
            yield _sse({"type": "error", "detail": f"chat proxy error: {exc.__class__.__name__}"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
