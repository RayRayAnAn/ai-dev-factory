from __future__ import annotations


def test_document_content_update_and_lifecycle(client, project):
    created = client.post(
        "/api/docs",
        json={
            "project_id": project["id"],
            "stage": "02",
            "title": "架构文档草稿",
            "content_md": "# 初始内容",
        },
    )
    assert created.status_code == 201
    doc = created.json()
    assert doc["version"] == 1
    assert doc["status"] == "draft"

    updated = client.patch(
        f"/api/docs/{doc['id']}",
        json={"content_md": "# 修订内容\nADR-001", "owner": "dev-ray"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert "ADR-001" in body["content_md"]
    assert body["owner"] == "dev-ray"
    assert body["version"] == 2

    invalid_status = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "bad"})
    assert invalid_status.status_code == 400

    review = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "review"})
    assert review.status_code == 200
    assert review.json()["status"] == "review"
    assert review.json()["version"] == 2

    approval = client.post(
        f"/api/docs/{doc['id']}/approve",
        json={"reviewer_name": "review-master", "decision": "approved"},
    )
    assert approval.status_code == 201
    assert approval.json()["version"] == 2

    published = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert published.status_code == 200
    body = published.json()
    assert body["status"] == "published"
    assert body["version"] == 3


def test_document_update_rejects_empty_payload(client, project):
    created = client.post(
        "/api/docs",
        json={"project_id": project["id"], "stage": "00", "title": "立项"},
    ).json()
    empty = client.patch(f"/api/docs/{created['id']}", json={})
    assert empty.status_code == 400


def test_document_patch_missing(client):
    missing = client.patch("/api/docs/99999", json={"title": "x"})
    assert missing.status_code == 404
