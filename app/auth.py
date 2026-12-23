from __future__ import annotations

import hmac
import os


AUTH_MODES = {"none", "token"}
AUTH_ROLES = {"admin", "approver", "dev", "viewer"}
MODEL_COMPUTE_ROLES = {"admin", "approver", "dev"}


def auth_mode() -> str:
    raw = (os.getenv("APP_AUTH_MODE", "none") or "").strip().lower()
    return raw if raw in AUTH_MODES else "unknown"


def configured_token() -> str:
    return (os.getenv("APP_API_TOKEN") or "").strip()


def auth_role_raw() -> str:
    return (os.getenv("APP_AUTH_ROLE", "admin") or "").strip()


def auth_role() -> str:
    return auth_role_raw() or "admin"


def auth_role_valid(role: str | None = None) -> bool:
    return (auth_role() if role is None else role) in AUTH_ROLES


def model_compute_decision(role: str | None = None) -> tuple[bool, str | None]:
    """Token-mode role gate for Chat model compute; none mode stays permissive LAN."""
    if auth_mode() != "token":
        return True, None
    chosen = auth_role() if role is None else role
    if chosen not in AUTH_ROLES:
        return False, "auth_role_invalid"
    if chosen not in MODEL_COMPUTE_ROLES:
        return False, "role_forbidden_model_compute"
    return True, None


def auth_status() -> dict:
    mode = auth_mode()
    configured = bool(configured_token())
    role_ok = auth_role_valid() if mode == "token" and configured else True
    reason: str | None = None
    if mode not in AUTH_MODES:
        reason = "auth_mode_invalid"
    elif mode == "token" and not configured:
        reason = "auth_token_not_configured"
    elif mode == "token" and not role_ok:
        reason = "auth_role_invalid"
    return {
        "mode": mode,
        "token_configured": configured if mode == "token" else False,
        "role_default": auth_role() if mode == "token" and configured and role_ok else None,
        "reason": reason,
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
