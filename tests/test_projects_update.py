from __future__ import annotations


def test_project_workspace_and_repo_update(client, tmp_path):
    created = client.post(
        "/api/projects",
        json={"name": "Before", "slug": f"update-demo-{tmp_path.name}", "workspace_root": "/tmp"},
    ).json()

    updated = client.patch(
        f"/api/projects/{created['id']}",
        json={
            "name": "After",
            "workspace_root": str(tmp_path),
            "repo_owner": "RayRayAnAn",
            "repo_name": "ai-dev-factory-demo",
            "default_branch": "feat/demo",
            "board_slug": "ai-dev-factory-demo",
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "After"
    assert body["workspace_root"] == str(tmp_path)
    assert body["repo_owner"] == "RayRayAnAn"
    assert body["repo_name"] == "ai-dev-factory-demo"
    assert body["default_branch"] == "feat/demo"
    assert body["board_slug"] == "ai-dev-factory-demo"

    read_back = client.get(f"/api/projects/{created['id']}")
    assert read_back.json()["workspace_root"] == str(tmp_path)


def test_project_update_rejects_missing_workspace(client):
    project = client.post(
        "/api/projects",
        json={"name": "Missing root", "slug": "missing-root-demo", "workspace_root": "/tmp"},
    ).json()
    response = client.patch(
        f"/api/projects/{project['id']}",
        json={"workspace_root": "/this/path/does/not/exist"},
    )
    assert response.status_code == 400


def test_project_update_empty_payload(client):
    project = client.post(
        "/api/projects",
        json={"name": "Empty update", "slug": "empty-update-demo", "workspace_root": "/tmp"},
    ).json()
    response = client.patch(f"/api/projects/{project['id']}", json={})
    assert response.status_code == 400
