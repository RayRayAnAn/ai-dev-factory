from __future__ import annotations


def _register(client, username: str = "template-owner", nickname: str = "模板主"):
    response = client.post(
        "/api/accounts/register",
        json={"username": username, "password": "secret-pass-123", "nickname": nickname},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]


def _owned_project(client):
    created = client.post("/api/projects", json={"name": "Template Project", "slug": "template-project"})
    assert created.status_code == 201, created.text
    return created.json()


def test_role_templates_seed_cards_and_edit(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(tmp_path / "projects"))
    account = _register(client, "role-owner", "角色主")
    project = _owned_project(client)

    cards = client.get("/api/role-templates")
    assert cards.status_code == 200
    body = cards.json()
    assert body["count"] == 7
    codes = [item["code"] for item in body["items"]]
    assert "commander" in codes and "dev-master" in codes
    commander = next(item for item in body["items"] if item["code"] == "commander")
    assert commander["agents_using_count"] == 0
    assert isinstance(commander["skills"], list) and commander["version"] == 1

    agent = client.post(
        "/api/agents",
        json={
            "code": f"role-dev-{account['id']}",
            "template_code": "dev-master",
            "project_id": project["id"],
        },
    )
    assert agent.status_code == 201, agent.text
    item = agent.json()["item"]
    assert "implementation" in item["skills"]
    assert item["mcp_servers"] == []

    counted = client.get("/api/role-templates").json()
    dev_card = next(row for row in counted["items"] if row["code"] == "dev-master")
    assert dev_card["agents_using_count"] == 1

    edited = client.patch(
        "/api/role-templates/dev-master",
        json={
            "name": "开发大师 v23",
            "skills": ["implementation", "self-build-v23"],
            "tools": ["terminal", "git"],
            "mcp_servers": ["filesystem"],
        },
    )
    assert edited.status_code == 200, edited.text
    updated = edited.json()["item"]
    assert updated["version"] == 2
    assert updated["skills"] == ["implementation", "self-build-v23"]
    assert updated["mcp_servers"] == ["filesystem"]

    new_agent = client.post(
        "/api/agents",
        json={
            "code": f"role-dev-edited-{account['id']}",
            "template_code": "dev-master",
            "project_id": project["id"],
        },
    )
    assert new_agent.status_code == 201, new_agent.text
    from_template = new_agent.json()["item"]
    assert from_template["skills"] == ["implementation", "self-build-v23"]
    assert from_template["mcp_servers"] == ["filesystem"]

    using = client.get("/api/role-templates/dev-master/agents")
    assert using.status_code == 200
    using_body = using.json()
    assert using_body["count"] == 2
    assert all(row["project_name"] == project["name"] for row in using_body["items"])


def test_template_edit_requires_account_and_scoped_count(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(tmp_path / "projects"))
    anonymous = client.patch("/api/role-templates/dev-ray", json={"skills": ["x"]})
    assert anonymous.status_code == 401
    assert anonymous.json()["detail"] == "account_login_required"

    _register(client, "count-role-a", "Count A")
    a_project = client.post("/api/projects", json={"name": "A Project", "slug": "count-a-project"}).json()
    agent_a = client.post(
        "/api/agents",
        json={"code": "count-agent-a", "template_code": "dev-ray", "project_id": a_project["id"]},
    )
    assert agent_a.status_code == 201

    client.post("/api/accounts/logout")
    _register(client, "count-role-b", "Count B")
    cards_b = client.get("/api/role-templates").json()
    dev_card_b = next(row for row in cards_b["items"] if row["code"] == "dev-ray")
    assert dev_card_b["agents_using_count"] == 0
