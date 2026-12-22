from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class SessionRef:
    backend_type: str
    external_session_id: str | None = None
    task_id: str | None = None
    workspace_path: Path | None = None
    status: str = "created"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExecutionEvent:
    event_type: str
    payload: dict[str, Any]
    artifact_ref: str | None = None


class BackendUnavailable(RuntimeError):
    """Explicit backend blocker; never synthesize a fake session/artifact."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ExecutionBackend(Protocol):
    backend_type: str

    def create(self, task_id: str | None, workspace_path: Path) -> SessionRef:
        ...

    def initial_events(self, ref: SessionRef) -> list[ExecutionEvent]:
        ...
