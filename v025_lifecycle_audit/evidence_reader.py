"""M2 evidence-reader: read-only SQLite access to app e2e DB + Hermes board DB.

ADR-0002: sqlite opened via `file:<path>?mode=ro` URI; no writes, migrations or
schema copies. Missing DB/schema -> honest error class, never guessed ids.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .contract import APP_TABLE_COLUMNS, BOARD_TABLE_COLUMNS


class EvidenceError(Exception):
    """Honest failure carrying the API-schema error_class."""

    def __init__(self, error_class: str, detail: str) -> None:
        super().__init__(detail)
        self.error_class = error_class
        self.detail = detail


def readonly_uri(path: str | Path) -> str:
    resolved = Path(path).expanduser().resolve()
    return "file:" + quote(resolved.as_posix(), safe="/:") + "?mode=ro"


def open_readonly(path: str | Path, error_class_on_missing: str) -> sqlite3.Connection:
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise EvidenceError(
            error_class_on_missing,
            f"evidence DB not found: {resolved}",
        )
    try:
        conn = sqlite3.connect(readonly_uri(resolved), uri=True)
    except sqlite3.Error as exc:  # honest, no retry fabrication
        raise EvidenceError(error_class_on_missing, f"cannot open DB read-only: {exc}")
    conn.row_factory = sqlite3.Row
    return conn


def _table_columns(conn: sqlite3.Connection) -> dict[str, set[str]]:
    tables: dict[str, set[str]] = {}
    for row in conn.execute(
        "select name from sqlite_master where type='table'"
    ).fetchall():
        name = str(row[0])
        cols = {
            str(r[1]) for r in conn.execute(f"pragma table_info('{name}')").fetchall()
        }
        tables[name] = cols
    return tables


def validate_schema(conn: sqlite3.Connection, required: dict[str, tuple[str, ...]],
                     label: str) -> None:
    tables = _table_columns(conn)
    problems: list[str] = []
    for table, columns in required.items():
        if table not in tables:
            problems.append(f"{label}: missing table {table}")
            continue
        absent = [c for c in columns if c not in tables[table]]
        if absent:
            problems.append(f"{label}: table {table} missing columns {absent}")
    if problems:
        raise EvidenceError("schema_mismatch", "; ".join(problems))


def _rows_to_dicts(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, tuple(row))) for row in cursor.fetchall()]


class EvidenceReader:
    """Read-only reader; owns both DB connections and query helpers."""

    def __init__(self, app_db_path: str | Path, board_db_path: str | Path) -> None:
        self.app_conn = open_readonly(app_db_path, "app_db_missing")
        try:
            validate_schema(self.app_conn, APP_TABLE_COLUMNS, "app_db")
            self.board_conn = open_readonly(board_db_path, "board_db_missing")
        except EvidenceError:
            self.app_conn.close()
            raise
        try:
            validate_schema(self.board_conn, BOARD_TABLE_COLUMNS, "board_db")
        except EvidenceError:
            self.app_conn.close()
            self.board_conn.close()
            raise

    def close(self) -> None:
        for conn in (self.app_conn, self.board_conn):
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # --- app DB queries -------------------------------------------------
    def project(self, slug: str) -> dict[str, Any] | None:
        cur = self.app_conn.execute(
            "select id,name,slug,workspace_root,board_slug from project "
            "where slug=? and deleted=0 order by id limit 1",
            (slug,),
        )
        rows = _rows_to_dicts(cur)
        return rows[0] if rows else None

    def feature(self, project_id: int) -> dict[str, Any] | None:
        cur = self.app_conn.execute(
            "select id,project_id,title,module,priority,status,reviewed_by "
            "from feature where project_id=? order by id limit 1",
            (project_id,),
        )
        rows = _rows_to_dicts(cur)
        return rows[0] if rows else None

    def latest_drafts(self, plan_key: str) -> list[dict[str, Any]]:
        version_row = self.app_conn.execute(
            "select max(plan_version) from featuretaskdraft where plan_key=?",
            (plan_key,),
        ).fetchone()
        version = int(version_row[0]) if version_row and version_row[0] is not None else 0
        cur = self.app_conn.execute(
            "select id,feature_id,plan_key,plan_version,role_code,title,"
            "acceptance_criteria_json,dependencies_json,gate_state,dispatch_status,"
            "approved_by_human,reviewer_name from featuretaskdraft "
            "where plan_key=? and plan_version=? order by id",
            (plan_key, version),
        )
        return _rows_to_dicts(cur)

    def gates(self, plan_key: str) -> list[dict[str, Any]]:
        cur = self.app_conn.execute(
            "select id,feature_id,plan_key,gate_code,decision_key,reviewer_name,"
            "approved_at from featureplangatedecision where plan_key=? order by id",
            (plan_key,),
        )
        return _rows_to_dicts(cur)

    def gate_auditlogs(self, feature_id: int) -> list[dict[str, Any]]:
        cur = self.app_conn.execute(
            "select id,action,target_type,target_id,actor,role from auditlog "
            "where action in ('plan_gate_H1','plan_gate_H2') and target_type='feature' "
            "and target_id=? order by id",
            (feature_id,),
        )
        return _rows_to_dicts(cur)

    def links(self, plan_key: str) -> list[dict[str, Any]]:
        cur = self.app_conn.execute(
            "select id,feature_id,plan_key,role_code,hermes_task_id,board_slug,title,"
            "created_at,assignee_profile from kanbantasklink "
            "where plan_key=? order by id",
            (plan_key,),
        )
        return _rows_to_dicts(cur)

    def document_count(self, project_id: int) -> int:
        row = self.app_conn.execute(
            "select count(*) from document where project_id=?",
            (project_id,),
        ).fetchone()
        return int(row[0]) if row else 0

    # --- board DB queries ----------------------------------------------
    def tasks_by_ids(self, task_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not task_ids:
            return {}
        placeholders = ",".join("?" for _ in task_ids)
        cur = self.board_conn.execute(
            f"select id,title,assignee from tasks where id in ({placeholders})",
            tuple(task_ids),
        )
        return {str(r["id"]): dict(r) for r in cur.fetchall()}
