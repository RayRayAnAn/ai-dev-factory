from __future__ import annotations


def test_chat_config_never_exposes_key(client, monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "")
    config = client.get("/api/chat/config")
    assert config.status_code == 200
    body = config.json()
    assert body["key_configured"] is False
    assert "api_key" not in body


def test_chat_stream_refuses_when_model_key_missing(client, monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "")
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
    )
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "chat_model_key_not_configured"


def test_chat_sse_line_parser_content_and_reasoning():
    from app.routers.chat import parse_openai_sse_line

    content_event = parse_openai_sse_line(
        'data: {"choices":[{"delta":{"content":"你好"}}]}'
    )
    assert content_event == {"type": "delta", "content": "你好"}

    reasoning_event = parse_openai_sse_line(
        'data: {"choices":[{"delta":{"reasoning_content":"先思考"}}]}'
    )
    assert reasoning_event == {"type": "delta", "reasoning": "先思考"}

    combined = parse_openai_sse_line(
        'data: {"choices":[{"delta":{"content":"答","reasoning_content":"想"}}]}'
    )
    assert combined == {"type": "delta", "reasoning": "想", "content": "答"}

    assert parse_openai_sse_line("data: [DONE]") == {"type": "done"}
    assert parse_openai_sse_line("event: ping") is None
    assert parse_openai_sse_line("data: {broken json") is None


def test_chat_pydantic_limits(client, monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "")
    response = client.post(
        "/api/chat",
        json={"messages": [], "thinking_budget": 128},
    )
    assert response.status_code == 422


def test_local_host_guard_and_nonlocal_block(client, monkeypatch):
    from app.routers.chat import is_local_host

    assert is_local_host("127.0.0.1:8089") is True
    assert is_local_host("localhost") is True
    assert is_local_host("[::1]:8089") is True
    assert is_local_host("d0fe.example.serveousercontent.com") is False

    monkeypatch.setenv("MODEL_API_KEY", "dummy-test-key")
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "ping"}], "thinking_budget": 128},
    )
    # TestClient Host is testserver, so public-host gate must refuse before any upstream call.
    assert response.status_code == 403
    assert response.json()["code"] == "chat_public_host_blocked"
