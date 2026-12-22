from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


def create_kanban_db(path: Path) -> None:
    con = sqlite3.connect(str(path))
    cur = con.cursor()
    cur.execute(
        "CREATE TABLE tasks ("
        "id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL, "
        "assignee TEXT, priority INTEGER DEFAULT 0, project_id TEXT, branch_name TEXT, "
        "workspace_kind TEXT NOT NULL DEFAULT 'worktree', workspace_path TEXT, "
        "block_kind TEXT, consecutive_failures INTEGER NOT NULL DEFAULT 0, "
        "claim_lock TEXT, current_run_id INTEGER, created_at INTEGER NOT NULL DEFAULT 0)"
    )
    con.commit()
    con.close()


def insert_task(path: Path, *, task_id: str = "t_t3", title: str = "T3 实现",
                status: str = "running", assignee: str = "dev-master") -> None:
    con = sqlite3.connect(str(path))
    cur = con.cursor()
    cur.execute(
        "INSERT INTO tasks (id,title,status,assignee,project_id,branch_name,workspace_kind,"
        "workspace_path,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (
            task_id,
            title,
            status,
            assignee,
            "ai-dev-factory",
            f"feat/{task_id}",
            "worktree",
            "/tmp/task-worktree",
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


def test_execution_config_defaults(client, monkeypatch):
    monkeypatch.setenv("EXECUTION_BACKEND", "hermes")
    monkeypatch.setenv("OPENHANDS_ENABLED", "false")
    response = client.get("/api/execution/config")
    assert response.status_code == 200
    body = response.json()
    assert body["default_backend"] == "hermes"
    assert body["allowed_backends"] == ["hermes", "openhands"]
    assert body["openhands"]["enabled_for_execution"] is False
    assert body["openhands"]["version_pin"] == "1.73.1"


def test_hermes_session_links_real_task(client, project, kanban_db):
    insert_task(kanban_db)
    response = client.post(
        "/api/execution/sessions",
        json={"project_id": project["id"], "task_id": "t_t3"},
    )
    assert response.status_code == 201
    body = response.json()
    session = body["session"]
    assert session["backend_type"] == "hermes"
    assert session["task_id"] == "t_t3"
    assert session["external_session_id"] == "t_t3"
    assert session["status"] == "created"
    assert body["events"][0]["event_type"] == "session_linked"
    assert body["events"][0]["payload"]["status"] == "running"

    listing = client.get(f"/api/execution/sessions?project_id={project['id']}")
    assert listing.status_code == 200
    rows = listing.json()
    assert len(rows) == 1 and rows[0]["task_id"] == "t_t3"

    events = client.get(f"/api/execution/sessions/{session['id']}/events")
    assert events.status_code == 200
    event_rows = events.json()
    assert len(event_rows) == 1 and event_rows[0]["event_type"] == "session_linked"


def test_hermes_missing_task_is_explicit_and_no_session(client, project, kanban_db):
    response = client.post(
        "/api/execution/sessions",
        json={"project_id": project["id"], "task_id": "missing-task"},
    )
    assert response.status_code == 404
    detail = response.json()["detail"]
    assert detail["code"] == "hermes_task_not_found"
    listing = client.get(f"/api/execution/sessions?project_id={project['id']}")
    assert listing.status_code == 200 and listing.json() == []


def test_hermes_task_id_is_required(client, project):
    response = client.post(
        "/api/execution/sessions",
        json={"project_id": project["id"]},
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "hermes_task_required"


def test_openhands_disabled_is_explicit(client, project, monkeypatch):
    monkeypatch.setenv("OPENHANDS_ENABLED", "false")
    response = client.post(
        "/api/execution/sessions",
        json={"project_id": project["id"], "task_id": "t_t3", "backend_type": "openhands"},
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "openhands_backend_disabled"
    listing = client.get(f"/api/execution/sessions?project_id={project['id']}")
    assert listing.status_code == 200 and listing.json() == []


def test_invalid_backend_type(client, project):
    response = client.post(
        "/api/execution/sessions",
        json={"project_id": project["id"], "task_id": "t_t3", "backend_type": "java"},
    )
    assert response.status_code == 400


def test_execution_session_requires_existing_project(client):
    response = client.post(
        "/api/execution/sessions",
        json={"project_id": 99999, "task_id": "t_t3"},
    )
    assert response.status_code == 404
