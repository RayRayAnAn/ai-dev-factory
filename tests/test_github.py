import hashlib
import hmac
import json


def test_github_config_and_secretless(client, monkeypatch):
    monkeypatch.delenv("GITHUB_WEBHOOK_SECRET", raising=False)
    config = client.get("/api/github/config")
    assert config.status_code == 200
    body = config.json()
    assert body["secret_configured"] is False
    assert body["accepting_webhooks"] is False

    raw = json.dumps({"zen": "no secret"}).encode()
    response = client.post(
        "/api/github/webhook",
        content=raw,
        headers={"X-GitHub-Delivery": "d-1", "X-GitHub-Event": "ping"},
    )
    assert response.status_code == 503
    assert response.json()["code"] == "github_webhook_secret_not_configured"


def test_github_invalid_signature(client, monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-secret")
    raw = json.dumps({"action": "opened"}).encode()
    response = client.post(
        "/api/github/webhook",
        content=raw,
        headers={
            "X-GitHub-Delivery": "d-bad",
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": "sha256=deadbeef",
        },
    )
    assert response.status_code == 403
    assert response.json()["code"] == "github_signature_invalid"


def test_github_accepted_and_deduplicated(client, monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-secret")
    payload = {
        "action": "opened",
        "ref": "feat/T3-demo",
        "repository": {"full_name": "RayRayAnAn/ai-dev-factory"},
        "pull_request": {"number": 7},
    }
    raw = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(b"test-secret", raw, hashlib.sha256).hexdigest()
    headers = {
        "X-GitHub-Delivery": "d-good-1",
        "X-GitHub-Event": "pull_request",
        "X-Hub-Signature-256": signature,
    }

    first = client.post("/api/github/webhook", content=raw, headers=headers)
    assert first.status_code == 201
    assert first.json()["status"] == "accepted"

    second = client.post("/api/github/webhook", content=raw, headers=headers)
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate"

    deliveries = client.get("/api/github/deliveries")
    assert deliveries.status_code == 200
    body = deliveries.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["delivery_id"] == "d-good-1"
    assert item["repository_full_name"] == "RayRayAnAn/ai-dev-factory"
    assert item["pr_number"] == 7
