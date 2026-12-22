from __future__ import annotations


def test_notification_config_and_subscription(client):
    config = client.get("/api/notifications/config").json()
    assert config["delivery_enabled"] is False
    assert "owner_profile_rule" in config

    sub = client.post(
        "/api/notifications",
        json={"platform": "feishu", "chat_id": "oc_00846db3d1051b154ad648fe6d9cb660",
              "user_id": "ou_233bf37baa444fd5fb5fed767e160125", "task_id": "t_notify_v016"},
    )
    assert sub.status_code == 201
    body = sub.json()
    assert body["platform"] == "feishu"
    assert body["task_id"] == "t_notify_v016"
    assert body["owner_profile"] is None
    assert body["cursor"] == 0

    bad_platform = client.post(
        "/api/notifications", json={"platform": "email", "chat_id": "x"}
    )
    assert bad_platform.status_code == 422

    blank_chat = client.post(
        "/api/notifications", json={"platform": "kanban", "chat_id": "  "}
    )
    assert blank_chat.status_code == 422

    listed = client.get("/api/notifications?task_id=t_notify_v016").json()
    assert listed["count"] == 1
    assert listed["delivery_enabled"] is False


def test_job_queue_config_create_cancel_retry(client):
    config = client.get("/api/jobs/config").json()
    assert config["runner_enabled"] is False
    assert sorted(config["job_types"]) == ["commit_message", "compress", "prompt_optimize"]

    created = client.post("/api/jobs", json={"job_type": "compress"})
    assert created.status_code == 201
    job = created.json()
    assert job["job_type"] == "compress"
    assert job["status"] == "queued"
    assert job["runner_enabled"] is False
    assert job["retry_count"] == 0

    bad = client.post("/api/jobs", json={"job_type": "deploy"})
    assert bad.status_code == 422

    cancelled = client.patch(f"/api/jobs/{job['id']}/cancel")
    assert cancelled.status_code == 200
    cancelled_body = cancelled.json()
    assert cancelled_body["status"] == "cancelled"
    assert cancelled_body["cancel_requested"] is True

    again = client.patch(f"/api/jobs/{job['id']}/cancel")
    assert again.status_code == 409
    assert again.json()["detail"] == "job_already_terminal"

    retried = client.patch(f"/api/jobs/{job['id']}/retry")
    assert retried.status_code == 200
    retried_body = retried.json()
    assert retried_body["status"] == "queued"
    assert retried_body["retry_count"] == 1
    assert retried_body["cancel_requested"] is False

    not_retryable = client.patch(f"/api/jobs/{job['id']}/retry")
    assert not_retryable.status_code == 409
    assert not_retryable.json()["detail"] == "job_not_retryable"

    listed = client.get("/api/jobs").json()
    assert listed["count"] == 1
    assert listed["runner_enabled"] is False

    missing = client.patch("/api/jobs/99999/cancel")
    assert missing.status_code == 404
