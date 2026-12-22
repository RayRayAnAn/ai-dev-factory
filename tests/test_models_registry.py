import app.routers.models_registry as models_router


class FakeResponse:
    status_code = 200

    def json(self):
        return {"data": [{"id": "deepseek-v41-oq2e"}, {"id": "qwen38-27b-bf16"}]}


def test_models_empty_and_create(client):
    empty = client.get("/api/models")
    assert empty.status_code == 200
    assert empty.json()["count"] == 0

    created = client.post(
        "/api/models",
        json={
            "name": "V4.1-oQ2e local",
            "base_url": "http://127.0.0.1:8000/v1",
            "model_id": "deepseek-v41-oq2e",
            "context_length": 1048576,
            "precision": "oQ2e",
        },
    )
    assert created.status_code == 201
    body = created.json()["item"]
    assert body["api_key_configured"] is False

    duplicate = client.post(
        "/api/models",
        json={"name": "V4.1-oQ2e local", "base_url": "http://127.0.0.1:8000/v1"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "model_name_duplicate"


def test_model_rejects_non_local_endpoint(client):
    response = client.post(
        "/api/models",
        json={"name": "Public model", "base_url": "https://api.openai.com/v1"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "model_endpoint_not_local"


def test_model_update(client):
    created = client.post(
        "/api/models",
        json={"name": "Local update", "base_url": "http://127.0.0.1:8000/v1"},
    ).json()["item"]
    updated = client.patch(
        f"/api/models/{created['id']}",
        json={"context_length": 262144, "thinking_budget": 1024},
    )
    assert updated.status_code == 200
    body = updated.json()["item"]
    assert body["context_length"] == 262144
    assert body["thinking_budget"] == 1024


def test_model_test_connection_no_secret_echo(client, monkeypatch):
    created = client.post(
        "/api/models",
        json={"name": "Local test", "base_url": "http://127.0.0.1:8000/v1"},
    ).json()["item"]
    monkeypatch.setenv("MODEL_API_KEY", "sk-test-secret")
    monkeypatch.setattr(models_router.httpx, "get", lambda *args, **kwargs: FakeResponse())

    response = client.post(f"/api/models/{created['id']}/test")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["provider_ids"] == ["deepseek-v41-oq2e", "qwen38-27b-bf16"]
    assert body["api_key_configured"] is True
    text = response.text
    assert "sk-test-secret" not in text
