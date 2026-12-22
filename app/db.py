from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.engine.url import make_url

DB_PATH = os.getenv("APP_DB_PATH", ".data/app.db")
ENV_DATABASE_URL = (os.getenv("APP_DATABASE_URL") or "").strip()
DATABASE_URL = ENV_DATABASE_URL if ENV_DATABASE_URL else f"sqlite:///{DB_PATH}"

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=_connect_args)


def db_backend() -> str:
    """Report the SQLAlchemy dialect driver only (never credentials/URL)."""
    try:
        return make_url(DATABASE_URL).get_backend_name()
    except Exception:
        return "unknown"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def init_db() -> None:
    # Importing the model module registers every table on SQLModel.metadata.
    from app.models import Document, Feature, Project  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
