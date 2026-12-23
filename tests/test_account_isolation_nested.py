from __future__ import annotations


def _register(client, username: str, nickname: str):
    response = client.post(
        "/api/accounts/register",
        json={"username": username, "password": "isolation-pass", "nickname": nickname},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]["id"]


def _logout(client):
    client.post("/api/accounts/logout")


def test_nested_project_docs_and_features_are_account_scoped(client, monkeypatch, tmp_path):
    base = tmp_path / "projects"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(base))

    account_a = _register(client, "iso-a", "隔离账号A")
    project_response = client.post(
        "/api/projects",
        json={"name": "隔离项目A", "slug": "iso-project-a"},
    )
    assert project_response.status_code == 201, project_response.text
    project_a = project_response.json()
    assert project_a["owner_account_id"] == account_a

    doc_response = client.post(
        "/api/docs",
        json={
            "project_id": project_a["id"],
            "stage": "01",
            "title": "A项目需求文档",
            "content_md": "# A 账号私有文档\n\n仅 A 可见。",
        },
    )
    assert doc_response.status_code == 201, doc_response.text
    feature_response = client.post(
        "/api/features",
        json={"project_id": project_a["id"], "title": "A账号私有Feature", "priority": "P1"},
    )
    assert feature_response.status_code == 201, feature_response.text

    _logout(client)
    account_b = _register(client, "iso-b", "隔离账号B")

    nested_agents = client.get(f"/api/projects/{project_a['id']}/agents")
    assert nested_agents.status_code == 404
    docs_query = client.get(f"/api/docs?project_id={project_a['id']}")
    assert docs_query.status_code == 404
    features_query = client.get(f"/api/features?project_id={project_a['id']}")
    assert features_query.status_code == 404

    all_docs = client.get("/api/docs")
    assert all_docs.status_code == 200
    assert len(all_docs.json()) == 0, "B账号不得聚合A账号文档"
    all_features = client.get("/api/features")
    assert all_features.status_code == 200
    assert len(all_features.json()) == 0, "B账号不得聚合A账号Feature"

    _logout(client)
    assert client.get(f"/api/docs?project_id={project_a['id']}").status_code == 404
    assert client.get("/api/docs").json() == []
