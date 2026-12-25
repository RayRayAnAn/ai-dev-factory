from __future__ import annotations


def test_root_serves_mobile_index(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.text.lower()
    assert "viewport" in html
    assert "ai dev factory" in html


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db_healthy"] is True
    assert body["version"] == "0.27-auth-entry-dev"


def test_project_create_list_and_duplicate(client):
    payload = {"name": "Demo", "slug": "demo", "workspace_root": "/tmp/demo"}
    first = client.post("/api/projects", json=payload)
    assert first.status_code == 201
    project_id = first.json()["id"]

    duplicate = client.post("/api/projects", json={**payload, "slug": "DEMO"})
    assert duplicate.status_code == 409

    listing = client.get("/api/projects")
    assert listing.status_code == 200
    items = listing.json()
    assert any(item["id"] == project_id for item in items)


def test_project_soft_delete(client):
    created = client.post(
        "/api/projects",
        json={"name": "Delete Me", "slug": "delete-me", "workspace_root": "/tmp/delete"},
    ).json()
    response = client.delete(f"/api/projects/{created['id']}")
    assert response.status_code == 200
    listing = client.get("/api/projects").json()
    assert all(item["id"] != created["id"] for item in listing)


def test_feature_create_and_status(client, project):
    created = client.post(
        "/api/features",
        json={"project_id": project["id"], "title": "Project registry CRUD", "module": "projects"},
    )
    assert created.status_code == 201
    feature = created.json()
    assert feature["status"] == "待审查"

    invalid = client.patch(f"/api/features/{feature['id']}/status", json={"status": "bad"})
    assert invalid.status_code == 400

    updated = client.patch(f"/api/features/{feature['id']}/status", json={"status": "开发中"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "开发中"


def test_feature_requires_existing_project(client):
    response = client.post("/api/features", json={"project_id": 99999, "title": "bad"})
    assert response.status_code == 404


def test_document_create_get_and_stage_validation(client, project):
    invalid = client.post(
        "/api/docs",
        json={"project_id": project["id"], "stage": "99", "title": "bad"},
    )
    assert invalid.status_code == 400

    created = client.post(
        "/api/docs",
        json={
            "project_id": project["id"],
            "stage": "00",
            "title": "立项文档",
            "content_md": "# 立项\n内容",
        },
    )
    assert created.status_code == 201
    doc = created.json()

    read_back = client.get(f"/api/docs/{doc['id']}")
    assert read_back.status_code == 200
    body = read_back.json()
    assert body["title"] == "立项文档"
    assert "内容" in body["content_md"]


def test_cards_adapter_is_explicit_not_fabricated(client):
    response = client.get("/api/cards")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "adapter_unavailable"
    assert body["items"] == []
