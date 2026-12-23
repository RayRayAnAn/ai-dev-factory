from __future__ import annotations

import json
import os
from typing import Any

from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models import AgentGatewayStart, AgentProfile, AgentProfileCreate, RoleTemplate, engine
from fastapi import APIRouter

router = APIRouter(prefix="/api/agents", tags=["agents"])

AGENT_ROLE_TEMPLATES: list[dict[str, Any]] = [
    {
        "code": "dev-ray",
        "name": "需求分析师/架构师",
        "role_description": "需求分析+技术架构；产出 docs/spec、ADR/API schema/DB migration plan",
        "skills": ["requirements-analysis", "architecture-design"],
        "tools": ["docs-write", "schema-plan"],
    },
    {
        "code": "product-manager",
        "name": "产品经理",
        "role_description": "把需求/架构拆成开发任务计划、验收标准与依赖；不写代码",
        "skills": ["task-decomposition", "acceptance-design"],
        "tools": ["kanban-plan"],
    },
    {
        "code": "dev-master",
        "name": "开发大师",
        "role_description": "实现代码；worktree/分支、自编译+连通测试、commit/MR",
        "skills": ["implementation", "self-build"],
        "tools": ["terminal", "git"],
    },
    {
        "code": "test-master",
        "name": "测试大师",
        "role_description": "单元/案例/E2E测试、覆盖率≥80%；失败回 dev fix",
        "skills": ["unit-testing", "e2e-verification"],
        "tools": ["pytest", "playwright"],
    },
    {
        "code": "code-reviewer",
        "name": "审查大师",
        "role_description": "代码规范/安全/diff审查；通过或整改回 dev",
        "skills": ["code-review", "security-check"],
        "tools": ["diff-inspect"],
    },
    {
        "code": "ci-runner",
        "name": "CI 运行/门禁",
        "role_description": "GitHub hosted Actions / PR checks/rulesets 触发与验证；失败通知人工",
        "skills": ["ci-gating", "pipeline-verification"],
        "tools": ["github-checks"],
    },
    {
        "code": "commander",
        "name": "流程监管/项目Leader",
        "role_description": "协调团队、H1/H2闸门、任务派发与看板监控；不直接写代码",
        "skills": ["flow-supervision", "quality-gate"],
        "tools": ["kanban-orchestrate"],
    },
]


def template_by_code(code: str | None) -> dict[str, Any] | None:
    if not code:
        return None
    for template in AGENT_ROLE_TEMPLATES:
        if template["code"] == code:
            return template
    return None


def serialize_agent(profile: AgentProfile) -> dict:
    try:
        skills = json.loads(profile.skills_json)
    except ValueError:
        skills = []
    try:
        tools = json.loads(profile.tools_json)
    except ValueError:
        tools = []
    try:
        mcp_servers = json.loads(getattr(profile, "mcp_json", "") or "[]")
    except ValueError:
        mcp_servers = []
    return {
        "id": profile.id,
        "code": profile.code,
        "name": profile.name,
        "role_description": profile.role_description,
        "template_code": profile.template_code,
        "project_id": getattr(profile, "project_id", None),
        "leader_flag": bool(getattr(profile, "leader_flag", False)),
        "role_code": getattr(profile, "role_code", None),
        "model_profile_id": profile.model_profile_id,
        "skills": skills if isinstance(skills, list) else [],
        "tools": tools if isinstance(tools, list) else [],
        "mcp_servers": mcp_servers if isinstance(mcp_servers, list) else [],
        "hermes_profile": profile.hermes_profile,
        "status": profile.status,
        "created_at": profile.created_at.isoformat(),
    }


@router.get("/templates")
def agent_templates():
    return {
        "status": "ok",
        "count": len(AGENT_ROLE_TEMPLATES),
        "spawn_supported": False,
        "templates": AGENT_ROLE_TEMPLATES,
    }


@router.get("")
def list_agents():
    with Session(engine, expire_on_commit=False) as session:
        profiles = sorted(session.exec(select(AgentProfile)).all(), key=lambda item: item.id or 0)
    return {"status": "ok", "count": len(profiles), "items": [serialize_agent(item) for item in profiles]}


@router.post("")
def create_agent(payload: AgentProfileCreate):
    template = template_by_code(payload.template_code)
    if payload.template_code and not template:
        return JSONResponse(
            status_code=422,
            content={"code": "agent_template_unknown", "detail": f"未知角色模板：{payload.template_code}"},
        )
    skills_json = payload.skills_json
    tools_json = payload.tools_json
    mcp_json = payload.mcp_json
    if template and skills_json is None:
        skills_json = json.dumps(template["skills"], ensure_ascii=False)
    if template and tools_json is None:
        tools_json = json.dumps(template["tools"], ensure_ascii=False)
    if payload.template_code:
        with Session(engine, expire_on_commit=False) as db_session:
            latest = db_session.exec(
                select(RoleTemplate).where(RoleTemplate.code == payload.template_code)
            ).first()
        if latest is not None:
            template = {
                "code": latest.code,
                "name": latest.name,
                "role_description": latest.role_description,
                "skills": json.loads(latest.skills_json or "[]"),
                "tools": json.loads(latest.tools_json or "[]"),
                "mcp_servers": json.loads(latest.mcp_json or "[]"),
            }
    if template and payload.skills_json is None:
        skills_json = json.dumps(template["skills"], ensure_ascii=False)
    if template and payload.tools_json is None:
        tools_json = json.dumps(template["tools"], ensure_ascii=False)
    name = payload.name or (template["name"] if template else payload.code)
    role_description = payload.role_description or (template["role_description"] if template else "")
    with Session(engine, expire_on_commit=False) as session:
        record = AgentProfile(
            code=payload.code.strip(),
            name=name,
            role_description=role_description,
            template_code=payload.template_code,
            project_id=payload.project_id,
            leader_flag=payload.leader_flag,
            role_code=payload.role_code or payload.template_code,
            model_profile_id=payload.model_profile_id,
            skills_json=skills_json or "[]",
            tools_json=tools_json or "[]",
            mcp_json=mcp_json or (json.dumps(template.get("mcp_servers", []), ensure_ascii=False) if template else "[]"),
            status="unlinked",
        )
        session.add(record)
        try:
            session.commit()
        except IntegrityError:
            return JSONResponse(
                status_code=409,
                content={"code": "agent_code_duplicate", "detail": "AgentProfile code 已存在。"},
            )
    return JSONResponse(status_code=201, content={"status": "created", "item": serialize_agent(record)})


@router.get("/gateway/config")
def gateway_config():
    return {
        "status": "ok",
        "spawn_supported": False,
        "reason": "Hermes gateway 进程 spawn adapter 未接入；HERMES_HOME=profile pin/board DB 未验证前不伪造 running。",
        "port_range": [18000, 18999],
    }


@router.get("/{agent_id}/gateway")
def gateway_status(agent_id: int):
    with Session(engine, expire_on_commit=False) as session:
        profile = session.get(AgentProfile, agent_id)
    if profile is None:
        return JSONResponse(status_code=404, content={"code": "agent_not_found"})
    api_key_env = profile.api_key_env or ""
    return {
        "status": "ok",
        "agent_id": profile.id,
        "code": profile.code,
        "run_status": profile.status,
        "gateway_port": profile.gateway_port,
        "api_key_env": api_key_env or None,
        "api_key_env_set": bool(api_key_env and os.environ.get(api_key_env)),
        "spawn_supported": False,
    }


@router.post("/{agent_id}/gateway/start")
def gateway_start(agent_id: int, payload: AgentGatewayStart):
    port = payload.port or 18000
    if not (18000 <= int(port) <= 18999):
        return JSONResponse(status_code=422, content={"code": "gateway_port_out_of_range"})
    with Session(engine, expire_on_commit=False) as session:
        profile = session.get(AgentProfile, agent_id)
        if profile is None:
            return JSONResponse(status_code=404, content={"code": "agent_not_found"})
        conflict = session.exec(
            select(AgentProfile).where(
                AgentProfile.gateway_port == int(port),
                AgentProfile.id != agent_id,
            )
        ).first()
        if conflict is not None:
            return JSONResponse(
                status_code=409,
                content={"code": "gateway_port_conflict", "detail": f"端口 {port} 已被 agent {conflict.code} 登记。"},
            )
        profile.gateway_port = int(port)
        api_key_env = (payload.api_key_env or "").strip() or None
        profile.api_key_env = api_key_env
        session.add(profile)
        session.commit()
    return {
        "status": "configured_not_started",
        "agent_id": agent_id,
        "gateway_port": int(port),
        "api_key_env": api_key_env or None,
        "spawn_supported": False,
        "reason": "gateway spawn adapter 未接入；仅登记端口/密钥env名，不伪造 running。",
    }


@router.post("/{agent_id}/gateway/stop")
def gateway_stop(agent_id: int):
    with Session(engine, expire_on_commit=False) as session:
        profile = session.get(AgentProfile, agent_id)
        if profile is None:
            return JSONResponse(status_code=404, content={"code": "agent_not_found"})
        if profile.gateway_port is None:
            return JSONResponse(status_code=409, content={"code": "gateway_not_configured"})
        stopped_port = profile.gateway_port
        profile.gateway_port = None
        session.add(profile)
        session.commit()
    return {
        "status": "config_cleared_not_stopped",
        "agent_id": agent_id,
        "gateway_port": stopped_port,
        "spawn_supported": False,
        "reason": "无 live gateway 进程可停止；仅清除端口登记。",
    }
