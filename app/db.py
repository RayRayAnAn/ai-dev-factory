from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlmodel import Session, SQLModel, create_engine

DB_PATH = os.getenv("APP_DB_PATH", ".data/app.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def init_db() -> None:
    # Importing the model module registers every table on SQLModel.metadata.
    from app.models import Document, Feature, Project  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
