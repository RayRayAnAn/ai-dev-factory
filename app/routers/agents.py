from __future__ import annotations

import json
from typing import Any

from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models import AgentProfile, AgentProfileCreate, engine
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
    return {
        "id": profile.id,
        "code": profile.code,
        "name": profile.name,
        "role_description": profile.role_description,
        "template_code": profile.template_code,
        "model_profile_id": profile.model_profile_id,
        "skills": skills if isinstance(skills, list) else [],
        "tools": tools if isinstance(tools, list) else [],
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
    if template and skills_json is None:
        skills_json = json.dumps(template["skills"], ensure_ascii=False)
    if template and tools_json is None:
        tools_json = json.dumps(template["tools"], ensure_ascii=False)
    name = payload.name or (template["name"] if template else payload.code)
    role_description = payload.role_description or (template["role_description"] if template else "")
    with Session(engine, expire_on_commit=False) as session:
        record = AgentProfile(
            code=payload.code.strip(),
            name=name,
            role_description=role_description,
            template_code=payload.template_code,
            model_profile_id=payload.model_profile_id,
            skills_json=skills_json or "[]",
            tools_json=tools_json or "[]",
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
