from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from sqlmodel import Session

from app.models import engine


def _register(client, username: str = "prov-a", nickname: str = "Provision A"):
    response = client.post(
        "/api/accounts/register",
        json={"username": username, "password": "provision-pass", "nickname": nickname},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]["id"]


def _fake_profile_create(command, **kwargs):
    assert command[1:3] == ["profile", "create"], command
    profile_dir = Path(os.environ["HERMES_PROFILES_ROOT"]) / command[3]
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / "SOUL.md").write_text("fake generated soul\n", encoding="utf-8")
    return subprocess.CompletedProcess(command, 0, stdout=f"Profile '{command[3]}' created", stderr="")


def test_provision_endpoint_really_writes_profile_files_and_manifest(client, monkeypatch, tmp_path):
    project_base = tmp_path / "projects"
    profiles_root = tmp_path / "hermes" / "profiles"
    source_profile_dir = profiles_root / "src"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(project_base))
    monkeypatch.setenv("HERMES_PROFILES_ROOT", str(profiles_root))
    monkeypatch.setenv("HERMES_MODEL_SOURCE_PROFILE", "src")
    source_profile_dir.mkdir(parents=True)
    (source_profile_dir / "config.yaml").write_text(
        "model:\n  default: smoke-model\n  base_url: http://127.0.0.1:8000/v1\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("app.provisioning.subprocess.run", _fake_profile_create)

    account_id = _register(client)
    project_response = client.post(
        "/api/projects",
        json={"name": "Provision Project", "slug": "provision-project"},
    )
    assert project_response.status_code == 201, project_response.text
    project = project_response.json()
    assert project["owner_account_id"] == account_id

    client.get("/api/role-templates")
    roles = [
        {"code": "provision-commander", "template_code": "commander", "role_code": "commander", "leader_flag": True},
        {"code": "provision-devmaster", "template_code": "dev-master", "role_code": "dev-master"},
        {"code": "provision-testmaster", "template_code": "test-master", "role_code": "test-master"},
    ]
    for payload in roles:
        created = client.post(f"/api/projects/{project['id']}/agents", json=payload)
        assert created.status_code == 201, created.text

    response = client.post(f"/api/projects/{project['id']}/provision-profiles")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] in {"provisioned", "provisioned_existing"}, body
    assert body["counts"]["agents"] == 3, body
    assert body["counts"]["created"] == 3, body
    assert body["leader_count"] == 1 and body["single_leader_enforced"] is True, body
    assert body["spawn_supported_for_project_tasks"] is False

    for record in body["records"]:
        namespace = record["namespace"]
        assert namespace.isalnum() and namespace.startswith(f"a{account_id}p{project['id']}")
        assert "provisionproject" in namespace, "slug must isolate same DB ids across deployments"
        profile_dir = profiles_root / namespace
        assert (profile_dir / "config.yaml").exists()
        config_text = (profile_dir / "config.yaml").read_text(encoding="utf-8")
        assert "default: smoke-model" in config_text and "api_key:" not in config_text
        assert (profile_dir / "SOUL.md").exists()
        assert (profile_dir / "skills" / "project-role" / "SKILL.md").exists()
        assert record["mcp_state"] == "mcp_unconfigured"
        assert record["skills_count_local"] >= 3, "role named skills + generic protocol must exist"
        manifest_path = Path(project["workspace_root"]) / "agents" / namespace / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["hermes_profile"] == namespace
        assert manifest["feishu_env_copied"] is False
        for declared_skill in manifest["skills"]:
            local_name = declared_skill.lower().replace(" ", "-")
            assert (profile_dir / "skills" / local_name / "SKILL.md").exists(), declared_skill
        assert len(manifest["local_skills"]) == record["skills_count_local"]

    team = client.get(f"/api/projects/{project['id']}/team").json()
    assert team["spawn_supported"] is False, "provision alone must not claim project task spawn"
    assert team["member_count"] == 3
    for member in team["members"]:
        assert member["hermes_profile"], "real profile namespace must bind back to roster"
        assert member["status"] == "configured", "not running; configured profile only"
    leader_member = next(member for member in team["members"] if member["leader_flag"])
    assert "flow-supervision" in leader_member["skills"], "latest role template skills must sync to roster"


