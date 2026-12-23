def test_agent_templates(client):
    response = client.get("/api/agents/templates")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 7
    assert body["spawn_supported"] is False
    codes = [item["code"] for item in body["templates"]]
    assert codes == ["dev-ray", "product-manager", "dev-master", "test-master", "code-reviewer", "ci-runner", "commander"]


def test_agent_profile_create_and_list(client):
    created = client.post(
        "/api/agents",
        json={"code": "dev-ray-local", "template_code": "dev-ray"},
    )
    assert created.status_code == 201
    item = created.json()["item"]
    assert item["status"] == "unlinked"
    assert item["name"] == "需求分析师/架构师"
    assert "requirements-analysis" in item["skills"]

    listing = client.get("/api/agents")
    assert listing.status_code == 200
    body = listing.json()
    assert body["count"] == 1
    assert body["items"][0]["code"] == "dev-ray-local"


def test_agent_profile_duplicate_and_bad_template(client):
    client.post("/api/agents", json={"code": "dev-master-local", "template_code": "dev-master"})
    duplicate = client.post("/api/agents", json={"code": "dev-master-local"})
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "agent_code_duplicate"

    bad = client.post("/api/agents", json={"code": "unknown-local", "template_code": "no-such-role"})
    assert bad.status_code == 422
    assert bad.json()["code"] == "agent_template_unknown"
