from __future__ import annotations

import os
from pathlib import Path

APP_VERSION = "0.27-auth-entry-dev"
APP_PORT = int(os.getenv("APP_PORT", "8010"))
DB_PATH_ENV = os.getenv("APP_DB_PATH", ".data/app.db")


def db_file_path() -> Path:
    return Path(DB_PATH_ENV).resolve()
