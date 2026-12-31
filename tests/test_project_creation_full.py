from __future__ import annotations

import json
from pathlib import Path

from sqlmodel import Session, select


def _register(client):
    response = client.post(
        "/api/accounts/register",
        json={"username": "full-project-owner", "password": "full-pass-1", "nickname": "Full Owner"},
    )
    assert response.status_code == 201, response.text
    return response.json()["account"]


def test_full_project_creation_atomic_default_pm_and_env(client, monkeypatch, tmp_path):
    base = tmp_path / "projects"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(base))
    monkeypatch.setenv("PROJECT_DOCS_BASE_ROOT", str(tmp_path / "project-docs"))
    account = _register(client)
    payload = {
        "name": "Full Project",
        "slug": "full-project-20261231",
        "description": "项目简介：真实创建默认PM与环境。",
        "git_url": "ssh://git@ssh.github.com:443/RayRayAnAn/ai-dev-factory.git",
        "default_branch": "main",
        "environment": {
            "constraints_md": "只允许本机运行；失败不自动合并。",
            "database_kind": "sqlite",
            "database_url": ".data/app.db",
            "database_user": "",
            "db_password_env": "APP_DB_PASSWORD_ENV",
            "frontend_type": "vue3",
            "frontend_directory": "frontend/src",
            "frontend_stack": "Vue3/Vite/Tailwind",
            "frontend_port": 9698,
            "backend_type": "fastapi",
            "backend_directory": "app",
            "backend_stack": "FastAPI/Uvicorn/SQLite",
            "backend_log_path": ".data/app.log",
            "backend_port": 10241,
        },
        "team_members": [
            {
                "role_code": "product-manager",
                "template_code": "product-manager",
                "employee_name": "项目经理 Agent",
                "leader_flag": True,
                "bound_account_id": account["id"],
                "soul_md": "协调团队与H1/H2闸门，不直接写代码。",
            },
            {
                "role_code": "test-master",
                "template_code": "test-master",
                "employee_name": "测试负责人小周",
                "leader_flag": False,
                "bound_account_id": account["id"],
                "soul_md": "单元/案例/E2E；失败回开发修复。",
            },
        ],
    }
    created = client.post("/api/projects/full", json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    project_id = body["id"]
    assert body["repo_owner"] == "RayRayAnAn" and body["repo_name"] == "ai-dev-factory"
    assert body["environment"]["status"] == "ok" and body["environment"]["frontend_port"] == 9698
    assert body["team"]["count"] == 2 and body["team"]["leader_code"] == "full-project-20261231-pm-leader"
    assert any(item["leader_flag"] and item["role_code"] == "product-manager" for item in body["team"]["items"])
    workspace = Path(body["workspace_root"]).resolve()
    assert workspace.is_relative_to((base / str(account["id"])).resolve())
    docs = Path(body["docs_root"]).resolve()
    assert docs.is_relative_to((tmp_path / "project-docs" / str(account["id"])).resolve())
    assert (docs / "00立项阶段" / "README.md").exists()
    assert not docs.is_relative_to(workspace)
    assert (workspace / "README.md").is_file()

    env = client.get(f"/api/projects/{project_id}/environment")
    assert env.status_code == 200 and env.json()["db_password_env"] == "APP_DB_PASSWORD_ENV"
    runtime = client.get(f"/api/projects/{project_id}/runtime")
    assert runtime.status_code == 200
    assert runtime.json()["frontend"]["status"] in {"online", "offline"}
    assert runtime.json()["backend"]["address"].endswith("10241")

    from app.models import AgentProfile, ProjectAgentBinding, engine
    with Session(engine) as session:
        agents = session.exec(
            select(AgentProfile).where(AgentProfile.project_id == project_id)
        ).all()
        bindings = session.exec(
            select(ProjectAgentBinding).where(ProjectAgentBinding.project_id == project_id)
        ).all()
    assert len(agents) == 2 and len(bindings) == 2
    leader = next(item for item in agents if item.leader_flag)
    assert leader.code == "full-project-20261231-pm-leader"
    test_agent = next(item for item in agents if not item.leader_flag)
    assert test_agent.code == "full-project-20261231-test-master-2"
    binding = next(item for item in bindings if item.agent_profile_id == test_agent.id)
    assert binding.soul_md.startswith("单元/案例/E2E")


def test_full_project_requires_env_ports_and_default_pm(client, monkeypatch):
    monkeypatch.setenv("PROJECT_BASE_ROOT", "/tmp/full-project-base")
    _register(client)
    missing_ports = client.post("/api/projects/full", json={
        "name": "No Port Project",
        "slug": "no-port-project",
        "environment": {"frontend_stack": "Vue3", "backend_stack": "FastAPI"},
    })
    assert missing_ports.status_code == 422
    assert "前端端口" in missing_ports.json()["detail"]

    wrong_leader = client.post("/api/projects/full", json={
        "name": "Wrong Leader",
        "slug": "wrong-leader-project",
        "environment": {"frontend_port": 9698, "backend_port": 10241},
        "team_members": [{"role_code": "commander", "template_code": "commander",
                          "employee_name": "Commander", "leader_flag": True}],
    })
    assert wrong_leader.status_code == 422
