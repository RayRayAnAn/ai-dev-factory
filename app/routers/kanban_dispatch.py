from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.db import get_session
from app.models import AgentProfile, Feature, FeatureHistory, FeatureTaskDraft, KanbanTaskLink, Project, engine
from app.routers.features import gate_decisions

router = APIRouter(prefix="/api/features", tags=["kanban-dispatch"])

HERMES_CLI = os.getenv("HERMES_CLI_PATH") or shutil.which("hermes") or "/opt/hermes-tools/hermes-agent/bin/hermes"
ROLE_ORDER = ["dev-ray", "product-manager", "dev-master", "test-master", "code-reviewer", "ci-runner"]


def _run_cli(args: list[str], timeout: int = 25) -> dict[str, Any]:
    try:
        result = subprocess.run([HERMES_CLI, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": "cli_timeout", "exit_code": None, "stdout": "", "stderr": ""}
    return {
        "ok": result.returncode == 0,
        "exit_code": result.returncode,
        "stdout": result.stdout[-32768:],
        "stderr": result.stderr.splitlines()[0][:300] if result.returncode != 0 and result.stderr else "",
    }


def _boards(slug: Optional[str] = None) -> dict[str, Any]:
    result = _run_cli(["kanban", "boards", "list", "--json"], timeout=15)
    if not result["ok"]:
        return {"status": "cli_unavailable", "reason": result.get("stderr") or result["code"]}
    try:
        boards = json.loads(result["stdout"])
    except ValueError:
        return {"status": "cli_unparsed", "reason": "boards list --json 输出不可解析"}
    if slug is None:
        return {"status": "ok", "boards": boards}
    exists = any(item.get("slug") == slug for item in boards if isinstance(item, dict))
    return {"status": "ok", "exists": exists, "boards": boards}


def _ensure_board(project: Project) -> dict[str, Any]:
    slug = project.slug.strip().lower()
    listing = _boards(slug)
    if listing["status"] != "ok":
        return {"status": "board_unavailable", "reason": listing["reason"], "slug": slug}
    if not listing["exists"]:
        created = _run_cli(["kanban", "boards", "create", slug, "--name", project.name], timeout=20)
        if not created["ok"]:
            return {"status": "board_create_failed", "slug": slug, "reason": created.get("stderr") or created["code"]}
    projects = _run_cli(["project", "list"], timeout=15)
    has_project = projects["ok"] and project.name in (projects.get("stdout") or "")
    if not has_project:
        created = _run_cli(
            ["project", "create", project.name, str(project.workspace_root), "--board", slug],
            timeout=25,
        )
        if not created["ok"]:
            return {"status": "project_create_failed", "slug": slug, "reason": created.get("stderr") or created["code"]}
    return {"status": "ok", "slug": slug}


def _latest_plan(session: Session, feature_id: int) -> tuple[str, list[FeatureTaskDraft]]:
    rows = session.exec(
        select(FeatureTaskDraft).where(FeatureTaskDraft.feature_id == feature_id)
    ).all()
    if not rows:
        return "", []
    latest_version = max(row.plan_version for row in rows)
    latest_key = next(row.plan_key for row in rows if row.plan_version == latest_version)
    return latest_key, sorted(
        [row for row in rows if row.plan_key == latest_key],
        key=lambda item: (ROLE_ORDER.index(item.role_code) if item.role_code in ROLE_ORDER else 99, item.id or 0),
    )


def _role_profiles(session: Session, project_id: int) -> dict[str, str]:
    agents = session.exec(
        select(AgentProfile).where(
            AgentProfile.project_id == project_id,
            AgentProfile.hermes_profile != None,  # noqa: E711 — only provisioned namespaces
        )
    ).all()
    mapping: dict[str, str] = {}
    for agent in sorted(agents, key=lambda item: (not item.leader_flag, item.id or 0)):
        role = agent.role_code or agent.template_code
        if role and role not in mapping:
            mapping[role] = str(agent.hermes_profile)
    return mapping


def _parse_task_id(stdout: str) -> Optional[str]:
    try:
        value = json.loads(stdout)
    except ValueError:
        return None
    if isinstance(value, dict):
        for key in ("id", "task_id"):
            raw = value.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                return item["id"].strip()
    return None


@router.post("/{feature_id}/dispatch-real")
def dispatch_real(feature_id: int, session: Session = Depends(get_session)):
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")
    project = session.get(Project, feature.project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    if not feature.reviewed_by:
        raise HTTPException(status_code=409, detail="review_required")
    plan_key, rows = _latest_plan(session, feature_id)
    if not rows:
        raise HTTPException(status_code=409, detail="feature_plan_required")
    decisions = gate_decisions(session, feature_id, plan_key)
    if "H1" not in decisions or "H2" not in decisions:
        raise HTTPException(status_code=409, detail="human_gates_pending")

    assignees = _role_profiles(session, project.id)
    missing_roles = sorted({row.role_code for row in rows if not assignees.get(row.role_code)})
    if missing_roles:
        return {
            "status": "dispatch_failed",
            "feature_id": feature_id,
            "stage": "profile_binding",
            "reason": f"角色未真实provision Hermes namespace：{missing_roles}",
            "dispatch": {"state": "not_dispatched", "reason": "role_profiles_not_provisioned"},
            "missing_roles": missing_roles,
        }

    ensured = _ensure_board(project)
    if ensured["status"] != "ok":
        return {
            "status": "dispatch_failed",
            "feature_id": feature_id,
            "stage": "board_binding",
            "reason": ensured.get("reason"),
            "dispatch": {"state": "not_dispatched", "reason": ensured["status"]},
        }
    slug = ensured["slug"]
    project.board_slug = slug
    session.add(project)

    created: list[dict[str, Any]] = []
    parent_id: Optional[str] = None
    for row in rows:
        assignee = assignees.get(row.role_code)
        body_parts = [f"role={row.role_code}", f"plan_key={row.plan_key}"]
        try:
            criteria = json.loads(row.acceptance_criteria_json)
        except ValueError:
            criteria = []
        if isinstance(criteria, list):
            body_parts.extend([f"- {item}" for item in criteria if isinstance(item, str)])
        args = [
            "kanban", "--board", slug, "create",
            f"{row.title} [{row.role_code}]",
            "--assignee", assignee,
            "--project", slug,
            "--body", "\n".join(body_parts),
            "--idempotency-key", f"{row.plan_key}-{row.role_code}",
            "--json",
        ]
        if parent_id:
            args.extend(["--parent", parent_id])
        result = _run_cli(args, timeout=30)
        if not result["ok"]:
            created.append({"role_code": row.role_code, "status": "create_failed", "reason": result.get("stderr") or result["code"]})
            break
        task_id = _parse_task_id(result["stdout"])
        if not task_id:
            created.append({"role_code": row.role_code, "status": "create_unparsed", "stdout_head": result["stdout"][:120]})
            break
        parent_id = task_id
        link = KanbanTaskLink(
            feature_id=feature_id,
            plan_key=row.plan_key,
            role_code=row.role_code,
            assignee_profile=assignee,
            hermes_task_id=task_id,
            board_slug=slug,
            title=row.title,
        )
        session.add(link)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # idempotent CLI returned existing task; link already recorded
        row.dispatch_status = "dispatched_real"
        session.add(row)
        created.append({"role_code": row.role_code, "status": "created", "task_id": task_id})

    session.commit()
    all_ok = len(created) == len(rows) and all(item["status"] == "created" for item in created)
    if all_ok:
        previous = feature.status
        feature.status = "开发中"
        session.add(feature)
        session.add(FeatureHistory(
            feature_id=feature_id,
            action="dispatched_real",
            actor=feature.reviewed_by or "leader",
            previous_status=previous,
            new_status="开发中",
        ))
        session.commit()
    return {
        "status": "dispatched_real" if all_ok else "dispatch_partial",
        "feature_id": feature_id,
        "plan_key": plan_key,
        "board_slug": slug,
        "task_ids": [item["task_id"] for item in created if item.get("task_id")],
        "created": created,
        "spawn_note": "卡已真建；worker需对应 Hermes profile+gateway存在才会spawn，否则卡在idle/ready不自动跑。",
        "dispatch": {"state": "dispatched_real" if all_ok else "not_dispatched", "reason": None if all_ok else "partial"},
        "profile_binding": {"state": "bound", "assignees": assignees},
    }


@router.get("/{feature_id}/dispatch-links")
def dispatch_links(feature_id: int):
    with Session(engine, expire_on_commit=False) as session:
        rows = session.exec(
            select(KanbanTaskLink).where(KanbanTaskLink.feature_id == feature_id)
        ).all()
    items = [
        {
            "id": row.id,
            "feature_id": row.feature_id,
            "plan_key": row.plan_key,
            "role_code": row.role_code,
            "assignee_profile": row.assignee_profile,
            "hermes_task_id": row.hermes_task_id,
            "board_slug": row.board_slug,
            "title": row.title,
            "created_at": row.created_at.isoformat(),
        }
        for row in sorted(rows, key=lambda item: (ROLE_ORDER.index(item.role_code) if item.role_code in ROLE_ORDER else 99, item.id or 0))
    ]
    return {"status": "ok", "feature_id": feature_id, "count": len(items), "items": items}
