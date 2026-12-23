from __future__ import annotations


def test_auth_status_invalid_role(client, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("APP_AUTH_ROLE", "root")

    body = client.get("/api/auth/status").json()
    assert body["mode"] == "token"
    assert body["token_configured"] is True
    assert body["role_default"] is None
    assert body["reason"] == "auth_role_invalid"


def test_chat_role_matrix_viewer_denied(client, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("APP_AUTH_ROLE", "viewer")
    monkeypatch.setenv("MODEL_API_KEY", "dummy-model-key")

    denied = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer dummy-test-token"},
        json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "role_forbidden_model_compute"

    audit = client.get("/api/audit?action=rbac_denied").json()
    assert audit["count"] >= 1
    assert any(item["target_type"] == "chat" for item in audit["items"])


def test_chat_invalid_role_rejected(client, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("APP_AUTH_ROLE", "root")
    monkeypatch.setenv("MODEL_API_KEY", "dummy-model-key")

    denied = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer dummy-test-token"},
        json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
    )
    assert denied.status_code == 503
    assert denied.json()["code"] == "auth_role_invalid"


def test_terminal_ws_rejects_invalid_role(client, project, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("APP_AUTH_ROLE", "root")
    monkeypatch.setenv("TERMINAL_ENABLED", "true")

    with client.websocket_connect(
        f"/api/workspace/terminal?project_id={project['id']}",
        headers={"Authorization": "Bearer dummy-test-token"},
    ) as ws:
        message = ws.receive_json()
    assert message["type"] == "error"
    assert message["detail"] == "auth_role_invalid"


def test_chat_admin_and_approver_allowed_past_role_gate(client, monkeypatch):
    monkeypatch.setenv("APP_AUTH_MODE", "token")
    monkeypatch.setenv("APP_API_TOKEN", "dummy-test-token")
    monkeypatch.setenv("MODEL_API_KEY", "dummy-model-key")

    for role in ("admin", "approver", "dev"):
        monkeypatch.setenv("APP_AUTH_ROLE", role)
        response = client.post(
            "/api/chat",
            headers={"Authorization": "Bearer dummy-test-token"},
            json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
        )
        # TestClient Host is testserver (not local), so authorized roles reach the public-host gate next.
        assert response.status_code == 403
        assert response.json()["code"] == "chat_public_host_blocked"
