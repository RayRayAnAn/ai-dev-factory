from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, Session, SQLModel, create_engine

DB_PATH = os.getenv("APP_DB_PATH", ".data/app.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    slug: str = Field(index=True, unique=True)
    workspace_root: str
    repo_owner: Optional[str] = None
    repo_name: Optional[str] = None
    default_branch: str = "main"
    board_slug: Optional[str] = None
    deleted: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class Feature(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    title: str
    module: Optional[str] = None
    priority: str = "M"
    status: str = "待审查"  # 待审查/待派发/开发中
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Document(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    stage: str = "00"
    title: str
    path: Optional[str] = None
    version: int = 1
    status: str = "draft"  # draft/review/published
    owner: Optional[str] = None
    content_md: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ExecutionSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    task_id: Optional[str] = None  # Hermes Kanban card id; not duplicated as a task table
    backend_type: str = "hermes"  # hermes/openhands/acp
    external_session_id: Optional[str] = None
    agent_profile_code: Optional[str] = None
    workspace_path: Optional[str] = None
    status: str = "created"  # created/running/paused/interrupted/done/failed/unavailable
    started_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)


class ExecutionEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(index=True)
    seq: int = 0
    event_type: str
    payload_json: str = ""
    artifact_ref: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class GitHubDelivery(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    delivery_id: str = Field(index=True, unique=True)
    event_type: str
    repository_full_name: Optional[str] = None
    action: Optional[str] = None
    ref: Optional[str] = None
    pr_number: Optional[int] = None
    received_at: datetime = Field(default_factory=utcnow)


class ExecutionSessionCreate(SQLModel):
    project_id: int
    task_id: Optional[str] = None
    backend_type: Optional[str] = None  # omitted -> EXECUTION_BACKEND env default


class ProjectCreate(SQLModel):
    name: str
    slug: str
    workspace_root: str
    repo_owner: Optional[str] = None
    repo_name: Optional[str] = None
    default_branch: str = "main"


class ProjectUpdate(SQLModel):
    name: Optional[str] = None
    workspace_root: Optional[str] = None
    repo_owner: Optional[str] = None
    repo_name: Optional[str] = None
    default_branch: Optional[str] = None
    board_slug: Optional[str] = None


class FeatureCreate(SQLModel):
    project_id: int
    title: str
    module: Optional[str] = None
    priority: str = "M"


class FeatureStatusUpdate(SQLModel):
    status: str


class DocumentCreate(SQLModel):
    project_id: int
    stage: str = "00"
    title: str
    path: Optional[str] = None
    owner: Optional[str] = None
    content_md: str = ""


class DocumentUpdate(SQLModel):
    title: Optional[str] = None
    path: Optional[str] = None
    owner: Optional[str] = None
    content_md: Optional[str] = None


class DocumentStatusUpdate(SQLModel):
    status: str


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session


FEATURE_STATUSES = {"待审查", "待派发", "开发中"}
DOC_STAGES = {f"{i:02d}" for i in range(9)}
DOC_STATUSES = {"draft", "review", "published"}
