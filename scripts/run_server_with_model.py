#!/usr/bin/env python3
"""Local staging launcher: inject the model key from Hermes config into env, never print it."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CONFIG_PATH = Path(os.environ.get(
    "HERMES_CONFIG_PATH",
    "/Users/rayray/.hermes/profiles/allcontrol/config.yaml",
))
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def read_model_key(config_path: Path) -> str:
    text = config_path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "api_key" in line.lower() and ":" in line:
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return ""


def main() -> None:
    key = read_model_key(CONFIG_PATH)
    if not key:
        print("MODEL_API_KEY absent in config; chat will return honest 503", file=sys.stderr)
    env = os.environ.copy()
    if key:
        env["MODEL_API_KEY"] = key
    env.setdefault("MODEL_BASE_URL", "http://127.0.0.1:8000/v1")
    env.setdefault("CHAT_MODEL", "deepseek-v41-oq2e")
    env.setdefault("TERMINAL_ENABLED", "true")
    env.setdefault("APP_HOST", "0.0.0.0")
    env["APP_PORT"] = os.environ.get("APP_PORT", "8089")
    print(
        f"starting uvicorn host={env['APP_HOST']} port={env['APP_PORT']} key_injected={bool(key)} terminal_enabled={env['TERMINAL_ENABLED']}",
        file=sys.stderr,
    )
    os.execve(
        str(PROJECT_ROOT / ".venv/bin/uvicorn"),
        [
            "uvicorn",
            "app.main:app",
            "--host",
            env["APP_HOST"],
            "--port",
            env["APP_PORT"],
        ],
        env,
    )


if __name__ == "__main__":
    main()
