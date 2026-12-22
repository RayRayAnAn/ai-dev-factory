from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.execution.base import BackendUnavailable, ExecutionEvent, SessionRef
from app.projection.board_projection import resolve_kanban_db_path


class HermesExecutionBackend:
    """Default backend: link an execution session to a real Hermes Kanban card.

    It never launches or mutates the Hermes worker; Hermes dispatcher/gates remain
    authoritative. This control-plane record only captures verifiable task identity.
    """

    backend_type = "hermes"

    def _load_task(self, db_path: Path, task_id: str) -> dict[str, Any]:
        if not db_path.exists():
            raise BackendUnavailable(
                "kanban_db_unavailable", f"Hermes Kanban DB not found at {db_path}"
            )
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        cur = con.cursor()
        tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "tasks" not in tables:
            con.close()
            raise BackendUnavailable(
                "kanban_schema_mismatch", "SQLite DB exists but has no Hermes Kanban `tasks` table"
            )
        available = {row[1] for row in cur.execute("PRAGMA table_info(tasks)")}
        selected = [
            col
            for col in (
                "id", "title", "status", "assignee", "branch_name",
                "workspace_kind", "workspace_path", "project_id", "block_kind",
            )
            if col in available
        ]
        query_cols = ", ".join(selected)
        row = cur.execute(f"SELECT {query_cols} FROM tasks WHERE id = ?", (task_id,)).fetchone()
        con.close()
        if row is None:
            raise BackendUnavailable(
                "hermes_task_not_found", f"Hermes task `{task_id}` not found in configured board DB"
            )
        return dict(zip(selected, row))

    def create(self, task_id: str | None, workspace_path: Path) -> SessionRef:
        if not task_id:
            raise BackendUnavailable(
                "hermes_task_required", "Default Hermes backend requires a real Kanban task_id"
            )
        db_path, _board = resolve_kanban_db_path(None)
        task = self._load_task(db_path, task_id)
        effective_workspace = Path(str(task.get("workspace_path") or workspace_path))
        metadata = {
            "title": str(task.get("title") or ""),
            "status": str(task.get("status") or ""),
            "assignee": task.get("assignee"),
            "branch_name": task.get("branch_name"),
            "workspace_kind": task.get("workspace_kind"),
            "project_id": task.get("project_id"),
        }
        return SessionRef(
            backend_type=self.backend_type,
            external_session_id=str(task.get("id") or task_id),
            task_id=task_id,
            workspace_path=effective_workspace,
            status="created",
            metadata=metadata,
        )

    def initial_events(self, ref: SessionRef) -> list[ExecutionEvent]:
        payload = {"task_id": ref.task_id, "external_session_id": ref.external_session_id,
                   **ref.metadata}
        return [
            ExecutionEvent(
                event_type="session_linked",
                payload=payload,
                artifact_ref=None,
            )
        ]


def event_payload_json(event: ExecutionEvent) -> str:
    return json.dumps(event.payload, ensure_ascii=False, sort_keys=True)
