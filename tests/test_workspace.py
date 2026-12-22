from __future__ import annotations

import subprocess


def _project_for_root(client, tmp_path):
    created = client.post(
        "/api/projects",
        json={
            "name": "Workspace Demo",
            "slug": f"workspace-demo-{tmp_path.name}",
            "workspace_root": str(tmp_path),
        },
    )
    assert created.status_code == 201
    return created.json()


def test_workspace_list_read_and_secret_block(client, tmp_path):
    project = _project_for_root(client, tmp_path)
    (tmp_path / "README.md").write_text("# Workspace\nhello", encoding="utf-8")
    (tmp_path / ".env").write_text("SESSION_KEY=[REDACTED]", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('ok')\n", encoding="utf-8")

    listing = client.get("/api/workspace/files", params={"project_id": project["id"]})
    assert listing.status_code == 200
    body = listing.json()
    names = {item["name"] for item in body["items"]}
    assert "README.md" in names
    assert "src" in names
    assert ".env" not in names

    readme = client.get(
        "/api/workspace/file",
        params={"project_id": project["id"], "path": "README.md"},
    )
    assert readme.status_code == 200
    assert "hello" in readme.json()["content"]

    secret = client.get(
        "/api/workspace/file",
        params={"project_id": project["id"], "path": ".env"},
    )
    assert secret.status_code == 403

    traversal = client.get(
        "/api/workspace/file",
        params={"project_id": project["id"], "path": "../outside.txt"},
    )
    assert traversal.status_code == 403


def test_workspace_binary_file_is_not_returned_as_text(client, tmp_path):
    project = _project_for_root(client, tmp_path)
    (tmp_path / "image.bin").write_bytes(b"\x00\x01binary")
    response = client.get(
        "/api/workspace/file",
        params={"project_id": project["id"], "path": "image.bin"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "binary_unavailable"
    assert "content" not in body


def test_workspace_git_honest_unavailable_and_real_repo(client, tmp_path):
    project = _project_for_root(client, tmp_path)
    no_repo = client.get(
        "/api/workspace/git",
        params={"project_id": project["id"], "action": "status"},
    )
    assert no_repo.status_code == 200
    assert no_repo.json()["status"] == "git_unavailable"

    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True)
    (tmp_path / "README.md").write_text("repo", encoding="utf-8")
    status = client.get(
        "/api/workspace/git",
        params={"project_id": project["id"], "action": "status"},
    )
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "available"
    assert "README.md" in body["output"]

    bad_action = client.get(
        "/api/workspace/git",
        params={"project_id": project["id"], "action": "shell"},
    )
    assert bad_action.status_code == 400


def test_workspace_missing_project(client):
    response = client.get("/api/workspace/files", params={"project_id": 99999})
    assert response.status_code == 404
