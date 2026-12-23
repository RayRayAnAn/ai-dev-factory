from __future__ import annotations


def test_agent_gateway_config(client):
    config = client.get("/api/agents/gateway/config").json()
    assert config["spawn_supported"] is False
    assert config["port_range"] == [18000, 18999]


def test_agent_gateway_start_status_stop(client):
    first = client.post(
        "/api/agents", json={"code": "gw-live-a", "name": "Gateway A", "template_code": "dev-master"}
    )
    assert first.status_code == 201
    a_id = first.json()["item"]["id"]

    started = client.post(
        f"/api/agents/{a_id}/gateway/start",
        json={"port": 18005, "api_key_env": "MODEL_API_KEY"},
    )
    assert started.status_code == 200
    body = started.json()
    assert body["status"] == "configured_not_started"
    assert body["gateway_port"] == 18005
    assert body["spawn_supported"] is False
    assert body["api_key_env"] == "MODEL_API_KEY"

    status = client.get(f"/api/agents/{a_id}/gateway").json()
    assert status["run_status"] == "unlinked"
    assert status["gateway_port"] == 18005
    assert status["api_key_env_set"] is False

    second = client.post(
        "/api/agents", json={"code": "gw-live-b", "name": "Gateway B"}
    ).json()["item"]
    conflict = client.post(
        f"/api/agents/{second['id']}/gateway/start", json={"port": 18005}
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "gateway_port_conflict"

    out_of_range = client.post(f"/api/agents/{second['id']}/gateway/start", json={"port": 19999})
    assert out_of_range.status_code == 422
    assert out_of_range.json()["code"] == "gateway_port_out_of_range"

    stopped = client.post(f"/api/agents/{a_id}/gateway/stop")
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "config_cleared_not_stopped"
    cleared = client.get(f"/api/agents/{a_id}/gateway").json()
    assert cleared["gateway_port"] is None

    again = client.post(f"/api/agents/{a_id}/gateway/stop")
    assert again.status_code == 409
    assert again.json()["code"] == "gateway_not_configured"

    missing = client.get("/api/agents/99999/gateway")
    assert missing.status_code == 404
