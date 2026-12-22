from __future__ import annotations

import os


ALLOWED_BACKENDS = {"hermes", "openhands"}


def default_backend_type() -> str:
    raw = os.getenv("EXECUTION_BACKEND", "hermes").strip().lower()
    return raw if raw in ALLOWED_BACKENDS else "hermes"


def openhands_enabled() -> bool:
    raw = os.getenv("OPENHANDS_ENABLED", "false").strip().lower()
    return raw in {"1", "true", "yes", "on"}
