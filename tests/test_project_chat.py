from __future__ import annotations

import json
from pathlib import Path

from sqlmodel import Session, select


def _setup_leader_project(client, monkeypatch, tmp_path):
    base = tmp_path / "projects"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(base))
    reg = client.post("/api/accounts/register",
                      json={"username": "chat-a", "password": "chat-pass", "nickname": "Chat Owner"})
    assert reg.status_code == 201, reg.text
    project = client.post("/api/projects", json={"name": "Chat Project", "slug": "leader-chat-project"})
    assert project.status_code == 201, project.text
    body = project.json()
    agent = client.post(f"/api/projects/{body['id']}/agents",
                        json={"code": "chat-leader", "template_code": "commander",
                              "role_code": "commander", "leader_flag": True})
    assert agent.status_code == 201, agent.text
    from app.models import AgentProfile, engine
    with Session(engine) as session:
        row = session.exec(select(AgentProfile).where(AgentProfile.project_id == body["id"])).first()
        row.hermes_profile = "chat-smoke-leader-ns"
        row.status = "configured"
        session.add(row)
        session.commit()
    return body


def _upload(client, project_id: int):
    response = client.post(
        f"/api/projects/{project_id}/uploads",
        files={"file": ("chat-attachment.txt", "附件CHAT-SMOKE-XYZ 需求文本".encode("utf-8"), "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()["item"]["id"]


def test_project_chat_bridge_response_and_db_policy(client, monkeypatch, tmp_path):
    project = _setup_leader_project(client, monkeypatch, tmp_path)
    upload_id = _upload(client, project["id"])

    def fake_bridge(session, project_row, uploads, message):
        assert [row.id for row in uploads] == [upload_id]
        assert "附件CHAT-SMOKE-XYZ" in uploads[0].extracted_text
        return {"status": "ok", "answer": "ANSWER-CHAT-SMOKE-XYZ", "session_id": "fake-session-1",
                "leader_profile": "chat-smoke-leader-ns", "workspace_root": project["workspace_root"],
                "usage": {"api_calls": 2, "output_tokens": 9}}

    monkeypatch.setattr("app.routers.project_chat.run_leader_bridge", fake_bridge)
    response = client.post(f"/api/projects/{project['id']}/chat",
                           json={"message": "请读取附件回答唯一token", "upload_ids": [upload_id]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == "ANSWER-CHAT-SMOKE-XYZ"
    assert body["session_id"] == "fake-session-1" and body["assistant_text_persisted"] is True
    assert body["leader_profile"] == "chat-smoke-leader-ns"
    assert body["agent_code"] == "chat-leader"

    from app.models import ProjectChatMessage, ProjectChatReply, engine
    with Session(engine) as session:
        rows = session.exec(select(ProjectChatMessage)).all()
        assert len(rows) == 1
        row = rows[0]
        assert "附件CHAT-SMOKE-XYZ" not in row.message_text, "user message only"
        assert json.loads(row.upload_ids_json) == [upload_id]
        assert row.session_id == "fake-session-1"
        replies = session.exec(select(ProjectChatReply)).all()
        assert len(replies) == 1 and replies[0].answer_text == "ANSWER-CHAT-SMOKE-XYZ"
        assert replies[0].agent_profile_code == "chat-leader"

    history = client.get(f"/api/projects/{project['id']}/chat").json()
    assert history["count"] == 1 and history["assistant_text_persisted"] is True
    item = history["items"][0]
    assert item["session_id"] == "fake-session-1"
    assert item["reply"]["role"] == "assistant" and item["reply"]["message_text"] == "ANSWER-CHAT-SMOKE-XYZ"


def test_chat_leader_missing_and_cli_failure(client, monkeypatch, tmp_path):
    base = tmp_path / "projects"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(base))
    reg = client.post("/api/accounts/register",
                      json={"username": "chat-no-leader", "password": "chat-pass2", "nickname": "No Leader"})
    assert reg.status_code == 201, reg.text
    project = client.post("/api/projects", json={"name": "No Leader Project", "slug": "no-leader-chat"}).json()
    missing = client.post(f"/api/projects/{project['id']}/chat", json={"message": "hi"})
    assert missing.status_code == 409 and missing.json()["detail"] == "leader_profile_not_provisioned"

    agent = client.post(f"/api/projects/{project['id']}/agents",
                        json={"code": "chat-no-leader-agent", "template_code": "commander",
                              "role_code": "commander", "leader_flag": True})
    assert agent.status_code == 201, agent.text
    from app.models import AgentProfile, engine
    with Session(engine) as session:
        row = session.exec(select(AgentProfile).where(AgentProfile.project_id == project["id"])).first()
        row.hermes_profile = "fake-leader-ns"
        session.add(row); session.commit()
    monkeypatch.setattr("app.routers.project_chat.run_leader_bridge",
                        lambda session, row, uploads, message: {"status": "leader_bridge_failed",
                                                                "reason": "cli_failed_or_incomplete"})
    failed = client.post(f"/api/projects/{project['id']}/chat", json={"message": "hi"})
    assert failed.status_code == 502 and "leader_bridge_failed" in failed.json()["detail"]
    assert client.get(f"/api/projects/{project['id']}/chat").json()["count"] == 0, "failure must not fake history"


def test_chat_attachment_cross_project_and_account_gate(client, monkeypatch, tmp_path):
    project = _setup_leader_project(client, monkeypatch, tmp_path)
    upload_id = _upload(client, project["id"])
    missing_attachment = client.post(f"/api/projects/{project['id']}/chat",
                                     json={"message": "x", "upload_ids": [99999]})
    assert missing_attachment.status_code == 404 and missing_attachment.json()["detail"] == "attachment_not_in_project"

    client.post("/api/accounts/logout")
    reg_b = client.post("/api/accounts/register",
                        json={"username": "chat-b", "password": "chat-pass-b", "nickname": "Chat B"})
    assert reg_b.status_code == 201, reg_b.text
    cross = client.post(f"/api/projects/{project['id']}/chat",
                        json={"message": "cross", "upload_ids": [upload_id]})
    assert cross.status_code == 404
