from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx

from app.execution.base import BackendUnavailable, ExecutionEvent, SessionRef


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class OpenHandsAgentServerAdapter:
    """Optional REST adapter to a running OpenHands Agent Server.

    Default disabled. It never modifies the OpenHands backend source and requires
    a configured Agent Server LLM profile; otherwise it reports an explicit blocker.
    The session API key is read from env/Vault only, never logged or returned.
    """

    backend_type = "openhands"

    def __init__(self) -> None:
        self.base_url = os.getenv("OPENHANDS_AGENT_SERVER_URL", "http://127.0.0.1:18000").rstrip("/")
        self.version_pin = os.getenv("OPENHANDS_VERSION_PIN", "1.73.1")
        self.enabled = _env_bool("OPENHANDS_ENABLED", False)
        self.session_key = os.getenv("OPENHANDS_SESSION_KEY")

    def probe(self) -> dict[str, Any]:
        """Read-only health/version probe; works even when opt-in is disabled."""
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.get(f"{self.base_url}/server_info")
            if response.status_code != 200:
                return {"status": "unreachable", "http_status": response.status_code}
            body = response.json()
        except httpx.HTTPError as exc:
            return {"status": "unreachable", "error_type": type(exc).__name__}
        actual_version = str(body.get("version") or "")
        return {
            "status": "ok",
            "enabled_for_execution": self.enabled,
            "url": self.base_url,
            "title": body.get("title"),
            "version": actual_version,
            "sdk_version": body.get("sdk_version"),
            "tools_version": body.get("tools_version"),
            "python_version": body.get("python_version"),
            "version_pin": self.version_pin,
            "compatible_with_pin": actual_version == self.version_pin,
        }

    def _auth_headers(self) -> dict[str, str]:
        if not self.session_key:
            raise BackendUnavailable(
                "openhands_session_key_missing",
                "OPENHANDS_SESSION_KEY missing; provide via env/Vault, not DB/log/frontend",
            )
        return {"X-Session-API-Key": self.session_key}

    def _active_profile(self, client: httpx.Client) -> str:
        response = client.get(f"{self.base_url}/api/agent-profiles", headers=self._auth_headers())
        if response.status_code != 200:
            raise BackendUnavailable(
                "openhands_profiles_unreadable",
                f"Agent Server agent-profiles returned HTTP {response.status_code}",
            )
        active = response.json().get("active_agent_profile_id")
        if not active:
            raise BackendUnavailable(
                "openhands_active_profile_missing", "Agent Server has no active agent profile"
            )
        return str(active)

    def create(self, task_id: str | None, workspace_path: Path) -> SessionRef:
        if not self.enabled:
            raise BackendUnavailable(
                "openhands_backend_disabled",
                "OpenHands execution opt-in disabled; default backend remains Hermes",
            )
        payload = {
            "workspace": {"working_dir": str(workspace_path)},
        }
        try:
            with httpx.Client(timeout=20.0) as client:
                active_profile = self._active_profile(client)
                payload["agent_profile_id"] = active_profile
                response = client.post(
                    f"{self.base_url}/api/conversations",
                    headers={**self._auth_headers(), "Content-Type": "application/json"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise BackendUnavailable("openhands_unreachable", f"Agent Server unreachable: {type(exc).__name__}")
        if response.status_code in (401, 403):
            raise BackendUnavailable("openhands_auth_failed", f"Agent Server auth HTTP {response.status_code}")
        if response.status_code == 422:
            detail = response.json().get("detail")
            message = ""
            if isinstance(detail, dict):
                message = str(detail.get("message") or "")
            elif isinstance(detail, list) and detail:
                message = str((detail[0] or {}).get("msg") or "")
            code = "openhands_profile_unconfigured" if "profile" in message.lower() else "openhands_create_validation_failed"
            raise BackendUnavailable(code, message or f"Agent Server conversation validation HTTP 422")
        if response.status_code != 200:
            raise BackendUnavailable(
                "openhands_create_failed", f"Agent Server conversation create HTTP {response.status_code}"
            )
        body = response.json()
        conversation_id = str(body.get("id") or "")
        if not conversation_id:
            raise BackendUnavailable(
                "openhands_no_conversation_handle", "Agent Server create returned no conversation id"
            )
        return SessionRef(
            backend_type=self.backend_type,
            external_session_id=conversation_id,
            task_id=task_id,
            workspace_path=workspace_path,
            status=str(body.get("execution_status") or "created"),
            metadata={
                "title": body.get("title"),
                "agent_profile_id": active_profile,
            },
        )

    def initial_events(self, ref: SessionRef) -> list[ExecutionEvent]:
        return [
            ExecutionEvent(
                event_type="session_created",
                payload={
                    "conversation_id": ref.external_session_id,
                    "task_id": ref.task_id,
                    "workspace_path": str(ref.workspace_path) if ref.workspace_path else None,
                    "agent_profile_id": ref.metadata.get("agent_profile_id"),
                },
            )
        ]
