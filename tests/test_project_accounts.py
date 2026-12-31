from __future__ import annotations

import json
from pathlib import Path


def _register(client, username: str = "owner-a", nickname: str = "Owner A"):
    response = client.post(
        "/api/accounts/register",
        json={"username": username, "password": "secret-pass-123", "nickname": nickname},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]


def _create_owned_project(client, slug: str):
    response = client.post(
        "/api/projects",
        json={"name": "Owned Project", "slug": slug},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_account_owned_project_auto_directory_and_docs(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("PROJECT_DOCS_BASE_ROOT", str(tmp_path / "project-docs"))
    account = _register(client, "project-owner", "项目主")
    project = _create_owned_project(client, "auto-dir-project")

    assert project["owner_account_id"] == account["id"]
    root = Path(project["workspace_root"])
    assert root.is_relative_to(tmp_path / "projects" / str(account["id"]))
    assert root.is_dir()
    init = project["workspace_init"]
    assert init["status"] == "bootstrapped"
    assert init["copied_files"] == 38
    docs = Path(project["docs_root"])
    assert (docs / "00立项阶段" / "README.md").exists()
    assert not docs.is_relative_to(root)
    tree = client.get(f"/api/projects/{project['id']}/docs-tree")
    assert tree.status_code == 200
    assert tree.json()["file_count"] == 38


def test_cross_account_project_404_and_scoped_list(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("PROJECT_DOCS_BASE_ROOT", str(tmp_path / "project-docs"))
    a = _register(client, "scope-a", "Scope A")
    created = _create_owned_project(client, "private-project-a")

    client.post("/api/accounts/logout")
    b = _register(client, "scope-b", "Scope B")

    listed = client.get("/api/projects")
    assert listed.status_code == 200
    ids = {item["id"] for item in listed.json()}
    assert created["id"] not in ids

    cross = client.get(f"/api/projects/{created['id']}")
    assert cross.status_code == 404
    patch = client.patch(f"/api/projects/{created['id']}", json={"name": "Hijack"})
    assert patch.status_code == 404
    deleted = client.delete(f"/api/projects/{created['id']}")
    assert deleted.status_code == 404
    assert a["id"] != b["id"]


def test_legacy_project_hidden_from_logged_account(client, project):
    assert client.get("/api/projects").status_code == 200
    _register(client, "legacy-viewer", "Legacy Viewer")
    listed = client.get("/api/projects").json()
    assert all(item["owner_account_id"] is None for item in listed) and not listed
    legacy_get = client.get(f"/api/projects/{project['id']}")
    assert legacy_get.status_code == 404


def test_account_owned_project_rejects_outside_root(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("PROJECT_DOCS_BASE_ROOT", str(tmp_path / "project-docs"))
    _register(client, "root-guard", "Root Guard")
    response = client.post(
        "/api/projects",
        json={
            "name": "Outside Root",
            "slug": "outside-root-project",
            "workspace_root": str(tmp_path / "elsewhere"),
        },
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "workspace_outside_account_root"
