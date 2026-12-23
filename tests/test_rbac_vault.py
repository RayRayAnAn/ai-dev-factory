from __future__ import annotations

import pytest
from cryptography.fernet import Fernet


WORKSPACE = "/tmp"


def test_project_members_registry(client):
    project = client.post(
        "/api/projects",
        json={"name": "RBAC Project", "slug": "rbac-project", "workspace_root": WORKSPACE},
    ).json()

    admin = client.post(
        f"/api/projects/{project['id']}/members",
        json={"member_name": "ray-admin", "role": "admin"},
    )
    assert admin.status_code == 201
    body = admin.json()
    assert body["role"] == "admin"
    assert body["project_id"] == project["id"]

    approver = client.post(
        f"/api/projects/{project['id']}/members",
        json={"member_name": "review-master", "role": "approver"},
    )
    assert approver.status_code == 201

    duplicate = client.post(
        f"/api/projects/{project['id']}/members",
        json={"member_name": "ray-admin", "role": "viewer"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "member_duplicate"

    invalid_role = client.post(
        f"/api/projects/{project['id']}/members",
        json={"member_name": "someone", "role": "owner"},
    )
    assert invalid_role.status_code == 422
    assert invalid_role.json()["code"] == "role_invalid"

    blank = client.post(
        f"/api/projects/{project['id']}/members", json={"member_name": "  ", "role": "viewer"}
    )
    assert blank.status_code == 422

    missing_project = client.post("/api/projects/99999/members", json={"member_name": "x"})
    assert missing_project.status_code == 404

    listed = client.get(f"/api/projects/{project['id']}/members").json()
    assert listed["count"] == 2
    roles = {row["member_name"]: row["role"] for row in listed["items"]}
    assert roles == {"ray-admin": "admin", "review-master": "approver"}


def test_gate_and_review_rbac_enforced(client):
    project = client.post(
        "/api/projects",
        json={"name": "Gate RBAC", "slug": "gate-rbac", "workspace_root": WORKSPACE},
    ).json()
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"member_name": "review-master", "role": "approver"},
    )
    feature = client.post(
        "/api/features",
        json={"project_id": project["id"], "title": "RBAC gated feature", "priority": "M"},
    ).json()
    plan = client.post(f"/api/features/{feature['id']}/plan", json={})
    assert plan.status_code == 201

    outsider_gate = client.post(
        f"/api/features/{feature['id']}/plan/H1", json={"reviewer_name": "outsider"}
    )
    assert outsider_gate.status_code == 403
    assert outsider_gate.json()["code"] == "role_forbidden"

    allowed_gate = client.post(
        f"/api/features/{feature['id']}/plan/H1", json={"reviewer_name": "review-master"}
    )
    assert allowed_gate.status_code == 200

    outsider_review = client.post(
        f"/api/features/{feature['id']}/review", json={"reviewer_name": "outsider"}
    )
    assert outsider_review.status_code == 403

    allowed_review = client.post(
        f"/api/features/{feature['id']}/review", json={"reviewer_name": "review-master"}
    )
    assert allowed_review.status_code == 200
    assert allowed_review.json()["feature"]["reviewed_by"] == "review-master"


def test_doc_approval_rbac_enforced(client):
    project = client.post(
        "/api/projects",
        json={"name": "Doc RBAC", "slug": "doc-rbac", "workspace_root": WORKSPACE},
    ).json()
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"member_name": "review-master", "role": "approver"},
    )
    doc = client.post(
        "/api/docs",
        json={"project_id": project["id"], "stage": "07", "title": "RBAC doc"},
    ).json()

    outsider = client.post(
        f"/api/docs/{doc['id']}/approve", json={"reviewer_name": "outsider", "decision": "approved"}
    )
    assert outsider.status_code == 403
    assert outsider.json()["code"] == "role_forbidden"

    allowed = client.post(
        f"/api/docs/{doc['id']}/approve", json={"reviewer_name": "review-master", "decision": "approved"}
    )
    assert allowed.status_code == 201


def test_vault_config_store_list_verify(client, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("APP_VAULT_KEY", key)

    config = client.get("/api/vault/config").json()
    assert config["encryption_enabled"] is True
    assert config["plaintext_storage"] is False
    assert config["value_echo"] is False

    stored = client.post("/api/vault/secrets", json={"name": "model_api_live", "value": "s3cr3t-token"})
    assert stored.status_code == 201
    body = stored.json()
    assert "value" not in body and "ciphertext" not in body
    assert body["plaintext_storage"] is False

    duplicate = client.post("/api/vault/secrets", json={"name": "model_api_live", "value": "other"})
    assert duplicate.status_code == 409

    listed = client.get("/api/vault/secrets").json()
    assert listed["count"] == 1
    item = listed["items"][0]
    assert "value" not in item and "ciphertext" not in item
    assert item["name"] == "model_api_live"

    matched = client.post(f"/api/vault/secrets/{item['id']}/verify", json={"name": "x", "value": "s3cr3t-token"})
    assert matched.status_code == 200
    assert matched.json()["matches"] is True

    mismatch = client.post(f"/api/vault/secrets/{item['id']}/verify", json={"name": "x", "value": "wrong"})
    assert mismatch.status_code == 200
    assert mismatch.json()["matches"] is False


def test_vault_requires_key(client, monkeypatch):
    monkeypatch.delenv("APP_VAULT_KEY", raising=False)
    config = client.get("/api/vault/config").json()
    assert config["encryption_enabled"] is False
    blocked = client.post("/api/vault/secrets", json={"name": "k", "value": "v"})
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "vault_key_unavailable"
