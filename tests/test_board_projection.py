from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


TASK_COLUMNS = [
    ("id", "TEXT PRIMARY KEY"),
    ("title", "TEXT NOT NULL"),
    ("status", "TEXT NOT NULL"),
    ("assignee", "TEXT"),
    ("priority", "INTEGER DEFAULT 0"),
    ("project_id", "TEXT"),
    ("branch_name", "TEXT"),
    ("workspace_kind", "TEXT NOT NULL DEFAULT 'scratch'"),
    ("block_kind", "TEXT"),
    ("consecutive_failures", "INTEGER NOT NULL DEFAULT 0"),
    ("claim_lock", "TEXT"),
    ("current_run_id", "INTEGER"),
    ("created_at", "INTEGER NOT NULL DEFAULT 0"),
]


def create_kanban_db(path: Path) -> None:
    con = sqlite3.connect(str(path))
    cur = con.cursor()
    cur.execute(
        "CREATE TABLE tasks (" + ", ".join(f"{name} {kind}" for name, kind in TASK_COLUMNS) + ")"
    )
    cur.execute("CREATE TABLE task_links (parent_id TEXT NOT NULL, child_id TEXT NOT NULL)")
    con.commit()
    con.close()


def insert_task(path: Path, *, task_id: str, title: str, status: str,
                assignee: str | None = None, block_kind: str | None = None,
                claim_lock: str | None = None, current_run_id: int | None = None) -> None:
    con = sqlite3.connect(str(path))
    cur = con.cursor()
    cur.execute(
        "INSERT INTO tasks (id,title,status,assignee,project_id,branch_name,workspace_kind,"
        "block_kind,claim_lock,current_run_id,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            task_id,
            title,
            status,
            assignee,
            "ai-dev-factory",
            f"feat/{task_id}",
            "worktree",
            block_kind,
            claim_lock,
            current_run_id,
            1,
        ),
    )
    con.commit()
    con.close()


@pytest.fixture
def kanban_db(tmp_path, monkeypatch):
    path = tmp_path / "kanban.db"
    create_kanban_db(path)
    monkeypatch.setenv("APP_KANBAN_DB", str(path))
    return path


def test_projection_connected_empty(client, kanban_db):
    response = client.get("/api/cards/projection")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "connected_empty"
    assert set(body["groups"]) == {"needs_you", "working", "idle", "resolved"}
    assert body["counts"]["total"] == 0
    for group in ("needs_you", "working", "idle", "resolved"):
        assert body["groups"][group] == []
        assert body["counts"][group] == 0


def test_projection_maps_real_hermes_statuses(client, kanban_db):
    insert_task(kanban_db, task_id="t_h1", title="T1 需求架构 H1 gate", status="blocked",
                assignee="dev-ray", block_kind="human_gate")
    insert_task(kanban_db, task_id="t_t3", title="T3 实现中", status="running",
                assignee="dev-master", current_run_id=7)
    insert_task(kanban_db, task_id="t_review", title="T5 审查中", status="review",
                assignee="code-reviewer")
    insert_task(kanban_db, task_id="t_todo", title="T2 待派发", status="todo",
                assignee="product-manager")
    insert_task(kanban_db, task_id="t_triage", title="待分解", status="triage")
    insert_task(kanban_db, task_id="t_done", title="T4 测试完成", status="done",
                assignee="test-master")
    insert_task(kanban_db, task_id="t_arch", title="旧任务归档", status="archived")

    response = client.get("/api/cards/projection")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["counts"]["total"] == 7
    assert [t["id"] for t in body["groups"]["needs_you"]] == ["t_h1"]
    assert {t["id"] for t in body["groups"]["working"]} == {"t_t3", "t_review"}
    assert {t["id"] for t in body["groups"]["idle"]} == {"t_todo", "t_triage"}
    assert {t["id"] for t in body["groups"]["resolved"]} == {"t_done", "t_arch"}
    assert body["counts"]["needs_you"] == 1
    assert body["counts"]["working"] == 2
    assert body["counts"]["idle"] == 2
    assert body["counts"]["resolved"] == 2
    # No task bodies/comments are exposed by projection.
    assert "body" not in body["groups"]["needs_you"][0]
    assert "block_kind" == next(k for k in body["groups"]["needs_you"][0] if k == "block_kind")


def test_projection_missing_db_is_explicit_not_fabricated(client, tmp_path, monkeypatch):
    missing = tmp_path / "missing-kanban.db"
    monkeypatch.setenv("APP_KANBAN_DB", str(missing))
    response = client.get("/api/cards/projection")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "adapter_unavailable"
    assert body["counts"]["total"] == 0
    for group in ("needs_you", "working", "idle", "resolved"):
        assert body["groups"][group] == []


def test_projection_named_missing_board_does_not_fall_back(client):
    response = client.get("/api/cards/projection?board=no-such-board")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "adapter_unavailable"
    assert body["board"] == "no-such-board"
    assert body["counts"]["total"] == 0
