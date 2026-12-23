from __future__ import annotations


def _register(client, username: str, nickname: str):
    response = client.post(
        "/api/accounts/register",
        json={"username": username, "password": "owner-pass", "nickname": nickname},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]["id"]


def test_provision_legacy_owner_null_is_account_required(client, tmp_path):
    workspace = tmp_path / "legacy-workspace"
    legacy = client.post(
        "/api/projects",
        json={"name": "Legacy Provision", "slug": "legacy-provision", "workspace_root": str(workspace)},
    )
    assert legacy.status_code == 201, legacy.text
    project = legacy.json()
    assert project["owner_account_id"] is None

    response = client.post(f"/api/projects/{project['id']}/provision-profiles")
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "account_required_for_provision"


def test_provision_cross_account_nested_is_404(client, monkeypatch, tmp_path):
    base = tmp_path / "projects"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(base))
    _register(client, "prov-owner-a", "Provision Owner A")
    created = client.post("/api/projects", json={"name": "Owner Project", "slug": "owner-provision-project"})
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    client.post("/api/accounts/logout")
    _register(client, "prov-owner-b", "Provision Owner B")

    response = client.post(f"/api/projects/{project_id}/provision-profiles")
    assert response.status_code == 404, response.text
