from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from app.hermes_lifecycle import _hermes_bin


def _register(client, username: str = "delete-owner", nickname: str = "删除主"):
    response = client.post(
        "/api/accounts/register",
        json={"username": username, "password": "secret-pass-123", "nickname": nickname},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]


def test_hard_project_delete_cascades_workspace_and_db(client, tmp_path, monkeypatch):
    if not Path(_hermes_bin()).exists():
        pytest.skip("Hermes CLI unavailable on hosted CI")
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("PROJECT_DOCS_BASE_ROOT", str(tmp_path / "project-docs"))
    account = _register(client, "hard-delete-owner", "Hard Delete")
    project_response = client.post(
        "/api/projects",
        json={"name": "Delete Me", "slug": "delete-me-project"},
    )
    assert project_response.status_code == 201, project_response.text
    project = project_response.json()
    root = Path(project["workspace_root"])
    docs = Path(project["docs_root"])
    assert (docs / "00立项阶段" / "README.md").exists()

    leader = client.post(
        "/api/agents",
        json={
            "code": f"delete-leader-{account['id']}",
            "template_code": "commander",
            "role_code": "commander",
            "leader_flag": True,
            "project_id": project["id"],
        },
    )
    assert leader.status_code == 201, leader.text

    feature = client.post(
        "/api/features",
        json={"project_id": project["id"], "title": "Delete fixture feature"},
    )
    assert feature.status_code == 201
    doc = client.post(
        "/api/docs",
        json={"project_id": project["id"], "title": "Delete fixture doc", "stage": "00"},
    )
    assert doc.status_code == 201

    no_confirm = client.delete(f"/api/projects/{project['id']}?hard=true")
    assert no_confirm.status_code == 409
    assert no_confirm.json()["detail"] == "delete_confirmation_required"

    wrong_slug = client.delete(f"/api/projects/{project['id']}?hard=true&confirm=wrong-slug")
    assert wrong_slug.status_code == 409

    deleted = client.delete(f"/api/projects/{project['id']}?hard=true&confirm=delete-me-project")
    assert deleted.status_code == 200, deleted.text
    body = deleted.json()
    assert body["status"] == "hard_deleted"
    assert body["removed_workspace_files"] is True
    assert not root.exists()
    assert body.get("removed_docs_files") is True
    assert not docs.exists()
    counts = body["db_deleted_counts"]
    assert counts["agent_profile"] == 1
    assert counts["feature"] == 1
    assert counts["document"] == 1

    after = client.get(f"/api/projects/{project['id']}")
    assert after.status_code == 404
    agents = client.get(f"/api/projects/{project['id']}/agents")
    assert agents.status_code == 404


def test_hard_delete_rejects_root_outside_project_base(client, project):
    response = client.delete(f"/api/projects/{project['id']}?hard=true&confirm={project['slug']}")
    assert response.status_code == 403
    assert response.json()["detail"] == "delete_outside_project_base"


def test_soft_delete_still_honest(client, project):
    deleted = client.delete(f"/api/projects/{project['id']}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": project["id"]}
    listed = client.get("/api/projects").json()
    assert all(item["id"] != project["id"] for item in listed)
