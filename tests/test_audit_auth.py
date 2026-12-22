from __future__ import annotations


def test_auth_status_default_none(client):
    response = client.get("/api/auth/status")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "none"
    assert body["token_configured"] is False
    assert body["role_default"] is None
    assert body["reason"] is None


def test_auth_probe_token_mode(client, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("APP_AUTH_ROLE", "approver")

    status = client.get("/api/auth/status").json()
    assert status["mode"] == "token"
    assert status["token_configured"] is True
    assert status["role_default"] == "approver"

    no_header = client.get("/api/auth/probe").json()
    assert no_header["allowed"] is False
    assert no_header["code"] == "auth_token_required"

    bad = client.get("/api/auth/probe", headers={"Authorization": "Bearer wrong"}).json()
    assert bad["allowed"] is False
    assert bad["code"] == "auth_token_invalid"

    good = client.get("/api/auth/probe", headers={"Authorization": "Bearer dummy-test-token"}).json()
    assert good["allowed"] is True
    assert good["code"] is None


def test_chat_token_gate_before_host(client, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("MODEL_API_KEY", "dummy-model-key")

    denied = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
    )
    assert denied.status_code == 401
    assert denied.json()["code"] == "auth_token_required"

    audit = client.get("/api/audit?action=auth_denied").json()
    assert audit["count"] >= 1
    assert any(item["target_type"] == "chat" for item in audit["items"])

    allowed = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer dummy-test-token"},
        json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
    )
    # TestClient Host is testserver (not local), so the public-host gate follows auth.
    assert allowed.status_code == 403
    assert allowed.json()["code"] == "chat_public_host_blocked"


def test_terminal_config_reports_auth_mode(client, monkeypatch):
    default = client.get("/api/workspace/terminal/config").json()
    assert default["auth_mode"] == "none"
    assert default["token_configured"] is False

    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    token = client.get("/api/workspace/terminal/config").json()
    assert token["auth_mode"] == "token"
    assert token["token_configured"] is True
    assert "api_token" not in token


def test_terminal_ws_rejects_invalid_token(client, project, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("TERMINAL_ENABLED", "true")

    with client.websocket_connect(
        f"/api/workspace/terminal?project_id={project['id']}",
        headers={"Authorization": "Bearer wrong"},
    ) as ws:
        message = ws.receive_json()
    assert message["type"] == "error"
    assert message["detail"] == "auth_token_invalid"

    audit = client.get("/api/audit?action=auth_denied").json()
    assert any(item["target_type"] == "terminal_ws" for item in audit["items"])


def test_gate_approval_writes_audit(client):
    project = client.post(
        "/api/projects",
        json={"name": "Audit Gate Project", "slug": "audit-gate-project", "workspace_root": "/tmp"},
    ).json()
    feature = client.post(
        "/api/features",
        json={"project_id": project["id"], "title": "Audit gate feature", "priority": "M"},
    ).json()
    plan = client.post(f"/api/features/{feature['id']}/plan", json={"approved_by_human": False})
    assert plan.status_code == 201

    gate = client.post(
        f"/api/features/{feature['id']}/plan/H1",
        json={"reviewer_name": "audit-ray"},
    )
    assert gate.status_code == 200
    assert gate.json()["human_gates"][0]["state"] == "approved_by_human"

    audit = client.get("/api/audit?action=plan_gate_H1").json()
    assert audit["count"] == 1
    item = audit["items"][0]
    assert item["actor"] == "audit-ray"
    assert item["role"] == "approver"
    assert item["target_type"] == "feature"
    assert item["detail"]["gate_code"] == "H1"


def test_document_publish_writes_audit(client, project):
    doc = client.post(
        "/api/docs",
        json={
            "project_id": project["id"],
            "stage": "07",
            "title": "发布审计文档",
            "owner": "dev-ray",
            "content_md": "# 发布记录",
        },
    ).json()
    approval = client.post(
        f"/api/docs/{doc['id']}/approve",
        json={"reviewer_name": "review-master", "decision": "approved"},
    )
    assert approval.status_code == 201
    published = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert published.status_code == 200

    audit = client.get("/api/audit?action=document_status_change").json()
    assert audit["count"] >= 1
    item = [row for row in audit["items"] if row["target_id"] == doc["id"]][0]
    assert item["actor"] == "dev-ray"
    assert item["detail"]["previous"] == "draft"
    assert item["detail"]["new"] == "published"
