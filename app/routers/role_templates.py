from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from sqlmodel import Session, select

from app.accounts import current_account
from app.models import AgentProfile, Project, RoleTemplate, RoleTemplateUpdate, engine

router = APIRouter(prefix="/api/role-templates", tags=["role-templates"])

MAX_ITEMS = 50


def _safe_list(raw: str) -> list[str]:
    try:
        value = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _clean_items(items: Optional[list[str]]) -> list[str]:
    if items is None:
        return []
    cleaned = [item.strip() for item in items if isinstance(item, str) and item.strip()]
    if len(cleaned) > MAX_ITEMS:
        raise HTTPException(status_code=422, detail=f"最多{MAX_ITEMS}项")
    return cleaned


def serialize_template(row: RoleTemplate, agents_using_count: int) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "role_description": row.role_description,
        "skills": _safe_list(row.skills_json),
        "tools": _safe_list(row.tools_json),
        "mcp_servers": _safe_list(row.mcp_json),
        "version": row.version,
        "agents_using_count": agents_using_count,
        "updated_at": row.updated_at.isoformat(),
    }


def _seed_defaults(db: Session) -> None:
    if db.exec(select(RoleTemplate)).first() is not None:
        return
    from app.routers.agents import AGENT_ROLE_TEMPLATES
    for item in AGENT_ROLE_TEMPLATES:
        db.add(RoleTemplate(
            code=item["code"],
            name=item["name"],
            role_description=item.get("role_description", ""),
            skills_json=json.dumps(item.get("skills", []), ensure_ascii=False),
            tools_json=json.dumps(item.get("tools", []), ensure_ascii=False),
            mcp_json="[]",
        ))
    db.commit()


def _owned_project_ids(db: Session, account_id: Optional[int]) -> set[int]:
    if account_id is None:
        return set()  # no cookie: template counts are account-scoped false, never aggregate other accounts
    rows = db.exec(
        select(Project.id).where(Project.owner_account_id == account_id, Project.deleted == False)
    ).all()
    return set(rows)


def _agent_rows_for_template(db: Session, code: str, owned_ids: set[int]) -> list[AgentProfile]:
    rows = db.exec(
        select(AgentProfile).where(AgentProfile.template_code == code)
    ).all()
    return sorted(
        [row for row in rows if row.project_id is not None and row.project_id in owned_ids],
        key=lambda item: item.id or 0,
    )


@router.get("")
def list_role_templates(request: Request):
    account = current_account(request)
    with Session(engine, expire_on_commit=False) as db:
        _seed_defaults(db)
        rows = sorted(db.exec(select(RoleTemplate)).all(), key=lambda item: item.id or 0)
        owned_ids = _owned_project_ids(db, account.id if account else None)
        agents_by_code = {}
        for row in db.exec(select(AgentProfile)).all():
            if row.project_id is not None and row.project_id in owned_ids:
                agents_by_code[row.template_code] = agents_by_code.get(row.template_code, 0) + 1
        items = [serialize_template(row, agents_by_code.get(row.code, 0)) for row in rows]
    return {"status": "ok", "count": len(items), "account_scoped": account is not None, "items": items}


@router.get("/{code}/agents")
def template_agents(code: str, request: Request):
    account = current_account(request)
    with Session(engine, expire_on_commit=False) as db:
        template = db.exec(select(RoleTemplate).where(RoleTemplate.code == code)).first()
        if template is None:
            raise HTTPException(status_code=404, detail="role_template_not_found")
        owned_ids = _owned_project_ids(db, account.id if account else None)
        rows = _agent_rows_for_template(db, code, owned_ids)
        projects = {project.id: project.name for project in db.exec(select(Project)).all()}
        from app.routers.agents import serialize_agent
        items = [
            {**serialize_agent(row), "project_name": projects.get(row.project_id) if row.project_id else None}
            for row in rows
        ]
    return {"status": "ok", "code": code, "count": len(items), "account_scoped": account is not None, "items": items}


@router.patch("/{code}")
def update_role_template(code: str, payload: RoleTemplateUpdate, request: Request):
    if current_account(request) is None:
        raise HTTPException(status_code=401, detail="account_login_required")
    with Session(engine, expire_on_commit=False) as db:
        _seed_defaults(db)
        template = db.exec(select(RoleTemplate).where(RoleTemplate.code == code)).first()
        if template is None:
            raise HTTPException(status_code=404, detail="role_template_not_found")
        if payload.name is not None:
            name = payload.name.strip()
            if not name:
                raise HTTPException(status_code=422, detail="模板名不能为空")
            template.name = name[:64]
        if payload.role_description is not None:
            template.role_description = payload.role_description.strip()[:500]
        if payload.skills is not None:
            template.skills_json = json.dumps(_clean_items(payload.skills), ensure_ascii=False)
        if payload.tools is not None:
            template.tools_json = json.dumps(_clean_items(payload.tools), ensure_ascii=False)
        if payload.mcp_servers is not None:
            template.mcp_json = json.dumps(_clean_items(payload.mcp_servers), ensure_ascii=False)
        template.version += 1
        template.updated_at = datetime.now(timezone.utc)
        db.add(template)
        db.commit()
        db.refresh(template)
    return {"status": "updated", "item": serialize_template(template, 0)}
