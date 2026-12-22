from __future__ import annotations

import hmac
import os


AUTH_MODES = {"none", "token"}


def auth_mode() -> str:
    raw = (os.getenv("APP_AUTH_MODE", "none") or "").strip().lower()
    return raw if raw in AUTH_MODES else "unknown"


def configured_token() -> str:
    return (os.getenv("APP_API_TOKEN") or "").strip()


def auth_role() -> str:
    return (os.getenv("APP_AUTH_ROLE", "admin") or "").strip() or "admin"


def auth_status() -> dict:
    mode = auth_mode()
    configured = bool(configured_token())
    return {
        "mode": mode,
        "token_configured": configured if mode == "token" else False,
        "role_default": auth_role() if mode == "token" and configured else None,
        "reason": (
            None
            if mode in AUTH_MODES and (mode == "none" or configured)
            else ("auth_token_not_configured" if mode == "token" else "auth_mode_invalid")
        ),
    }


def check_authorization(header: str) -> tuple[bool, str | None]:
    """Validate a Bearer header against APP_API_TOKEN (secret never echoed)."""
    mode = auth_mode()
    if mode == "none":
        return True, None
    if mode != "token":
        return False, "auth_mode_invalid"
    token = configured_token()
    if not token:
        return False, "auth_token_not_configured"
    raw = (header or "").strip()
    if not raw:
        return False, "auth_token_required"
    scheme, _, provided = raw.partition(" ")
    if scheme.lower() != "bearer" or not provided:
        return False, "auth_token_required"
    if not hmac.compare_digest(token.encode("utf-8"), provided.encode("utf-8")):
        return False, "auth_token_invalid"
    return True, None
