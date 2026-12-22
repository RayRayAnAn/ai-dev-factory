from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GROUPS = ("needs_you", "working", "idle", "resolved")
GROUP_LABELS = {
    "needs_you": "需要你",
    "working": "进行中",
    "idle": "待派发/未领取",
    "resolved": "已完成",
}

# Hermes Kanban canonical statuses:
# triage|todo|ready|running|blocked|review|done|archived
STATUS_TO_GROUP = {
    "triage": "idle",
    "todo": "idle",
    "ready": "idle",
    "running": "working",
    "review": "working",
    "blocked": "needs_you",
    "done": "resolved",
    "archived": "resolved",
}

# Safe task summary fields. Never expose body/comments/error text.
SUMMARY_COLUMNS = (
    "id",
    "title",
    "assignee",
    "status",
    "priority",
    "project_id",
    "branch_name",
    "workspace_kind",
    "block_kind",
    "consecutive_failures",
    "claim_lock",
    "current_run_id",
    "created_at",
)


def default_kanban_db_path() -> Path:
    return Path(os.path.expanduser("~/.hermes/kanban.db"))


def named_board_db_path(board: str) -> Path:
    return Path(os.path.expanduser(f"~/.hermes/kanban/boards/{board}/kanban.db"))


def resolve_kanban_db_path(board: str | None = None) -> tuple[Path, str]:
    """Resolve a Hermes Kanban SQLite DB path.

    Explicit named board -> boards/<slug>/kanban.db.
    No explicit board -> APP_KANBAN_DB env, else ~/.hermes/kanban.db.
    Never silently fall back from an explicitly requested missing board.
    """
    if board and board not in ("", "default"):
        return named_board_db_path(board), board
    env_path = os.getenv("APP_KANBAN_DB")
    if env_path:
        return Path(env_path), board or "default"
    return default_kanban_db_path(), board or "default"


def empty_response(board: str, status: str, reason: str) -> dict[str, Any]:
    return {
        "status": status,
        "board": board,
        "groups": {group: [] for group in GROUPS},
        "counts": {"total": 0, **{group: 0 for group in GROUPS}},
        "status_counts": {},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
    }


def _readonly_connection(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _available_columns(cur: sqlite3.Cursor, table: str) -> set[str]:
    return {row[1] for row in cur.execute(f"PRAGMA table_info({table})")}


def _group_for_task(task: dict[str, Any]) -> str:
    status = (task.get("status") or "").strip().lower()
    if status in {"running", "review"}:
        return "working"
    if status == "blocked":
        return "needs_you"
    if status in {"done", "archived"}:
        return "resolved"
    if status in {"triage", "todo", "ready"}:
        claimed = bool(task.get("claim_lock")) or bool(task.get("current_run_id"))
        return "working" if claimed else "idle"
    # Unknown status remains visibly unassigned rather than fabricated.
    return "idle"


def _link_counts(cur: sqlite3.Cursor, task_ids: list[str]) -> tuple[dict[str, int], dict[str, int]]:
    parent_counts: dict[str, int] = {}
    child_counts: dict[str, int] = {}
    tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "task_links" not in tables:
        return parent_counts, child_counts
    for row in cur.execute("SELECT child_id, COUNT(*) FROM task_links GROUP BY child_id"):
        parent_counts[str(row[0])] = int(row[1])
    for row in cur.execute("SELECT parent_id, COUNT(*) FROM task_links GROUP BY parent_id"):
        child_counts[str(row[0])] = int(row[1])
    return {tid: parent_counts.get(tid, 0) for tid in task_ids}, {
        tid: child_counts.get(tid, 0) for tid in task_ids
    }


def build_board_projection(board: str | None = None, limit: int = 1000) -> dict[str, Any]:
    path, resolved_board = resolve_kanban_db_path(board)
    if not path.exists():
        return empty_response(
            resolved_board,
            "adapter_unavailable",
            f"Hermes Kanban DB not found at configured path: {path}",
        )

    try:
        con = _readonly_connection(path)
        cur = con.cursor()
        tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "tasks" not in tables:
            con.close()
            return empty_response(
                resolved_board,
                "schema_mismatch",
                "SQLite DB exists but has no Hermes Kanban `tasks` table.",
            )
        available = _available_columns(cur, "tasks")
        selected = [col for col in SUMMARY_COLUMNS if col in available]
        total = int(cur.execute("SELECT COUNT(*) FROM tasks").fetchone()[0])
        status_counts: dict[str, int] = {}
        for row in cur.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status"):
            status_counts[str(row[0] or "unknown")] = int(row[1])
        query_cols = ", ".join(selected)
        rows = cur.execute(
            f"SELECT {query_cols} FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        task_ids = [str(row[selected.index("id")]) for row in rows if "id" in selected]
        parent_counts, child_counts = _link_counts(cur, task_ids)
        con.close()
    except sqlite3.Error as exc:
        return empty_response(
            resolved_board,
            "projection_error",
            f"Hermes Kanban DB read failed: {type(exc).__name__}",
        )

    tasks_by_group: dict[str, list[dict[str, Any]]] = {group: [] for group in GROUPS}
    counts_by_group: dict[str, int] = {group: 0 for group in GROUPS}
    for row in rows:
        raw = dict(zip(selected, row))
        task_id = str(raw.get("id", ""))
        summary: dict[str, Any] = {
            "id": task_id,
            "title": str(raw.get("title") or ""),
            "assignee": raw.get("assignee"),
            "status": str(raw.get("status") or ""),
            "priority": raw.get("priority"),
            "project_id": raw.get("project_id"),
            "branch_name": raw.get("branch_name"),
            "workspace_kind": raw.get("workspace_kind"),
            "block_kind": raw.get("block_kind"),
            "consecutive_failures": raw.get("consecutive_failures", 0),
            "claimed": bool(raw.get("claim_lock")) or bool(raw.get("current_run_id")),
            "parent_count": parent_counts.get(task_id, 0),
            "child_count": child_counts.get(task_id, 0),
        }
        group = _group_for_task(summary)
        tasks_by_group[group].append(summary)
        counts_by_group[group] += 1

    truncated = total > len(rows)
    return {
        "status": "connected_empty" if total == 0 else "ok",
        "board": resolved_board,
        "groups": tasks_by_group,
        "group_labels": GROUP_LABELS,
        "counts": {"total": total, **counts_by_group},
        "status_counts": status_counts,
        "truncated": truncated,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
