from __future__ import annotations

import json
import os
import re
import subprocess
import shutil
from typing import Any, Optional

from sqlmodel import Session, select

from app.models import AgentProfile, Project


HERMES_BIN = "/opt/hermes-tools/hermes-agent/bin/hermes"
ACTIVE_TASK_STATUSES = {"todo", "ready", "running", "review", "blocked", "scheduled"}


def _hermes_bin() -> str:
    return os.getenv("HERMES_CLI_PATH") or shutil.which("hermes") or HERMES_BIN


def _run(args: list[str], timeout: int = 45) -> dict[str, Any]:
    try:
        result = subprocess.run([_hermes_bin(), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "status": "timeout", "exit_code": None, "stdout": "", "stderr_class": "TimeoutExpired"}
    return {
        "ok": result.returncode == 0,
        "status": "ok" if result.returncode == 0 else "failed",
        "exit_code": result.returncode,
        "stdout": (result.stdout or "")[-4096:],
        "stderr_class": result.stderr.splitlines()[0][:300] if result.returncode != 0 and result.stderr else None,
    }


def _namespace_prefix(project: Project) -> str:
    return f"a{project.owner_account_id}p{project.id or 0}"


def _is_project_namespace(project: Project, namespace: Optional[str]) -> bool:
    if not namespace or project.owner_account_id is None:
        return False
    prefix = _namespace_prefix(project)
    clean = re.sub(r"[^a-z0-9]", "", namespace.lower())
    return clean.startswith(prefix)


def _list_tasks(slug: str) -> list[dict[str, Any]]:
    result = _run(["kanban", "--board", slug, "ls", "--json"], timeout=20)
    if not result["ok"]:
        return []
    try:
        parsed = json.loads(result["stdout"])
    except ValueError:
        return []
    if isinstance(parsed, dict):
        for key in ("tasks", "items", "data"):
            rows = parsed.get(key)
            if isinstance(rows, list):
                return [item for item in rows if isinstance(item, dict)]
    return parsed if isinstance(parsed, list) else []


def _stop_tasks_for_profiles(slug: Optional[str], namespaces: set[str], fallback_profile: Optional[str]) -> list[dict]:
    records = []
    if not slug:
        return [{"state": "skipped", "reason": "project_board_slug_none"}]
    tasks = _list_tasks(slug)
    for task in tasks:
        task_id = str(task.get("id") or "").strip()
        assignee = str(task.get("assignee") or "").strip()
        status = str(task.get("status") or "")
        if not task_id or assignee not in namespaces or status not in ACTIVE_TASK_STATUSES:
            continue
        target = fallback_profile or "none"
        args = ["kanban", "--board", slug, "reassign", task_id, target,
                "--reason", "team_member_removed"]
        if status == "running":
            args.append("--reclaim")
        result = _run(args, timeout=25)
        records.append({"task_id": task_id, "assignee": assignee, "new_profile": target,
                        "status": result["status"], "error_class": result.get("stderr_class")})
    return records


def remove_agent_hermes_state(session: Session, project_id: int, agent: AgentProfile) -> dict:
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        return {"state": "project_missing"}
    namespace = agent.hermes_profile
    if not _is_project_namespace(project, namespace):
        return {"state": "not_provisioned", "reason": "namespace 不属于本项目前缀；不伪造删除"}
    leader = session.exec(
        select(AgentProfile).where(
            AgentProfile.project_id == project_id,
            AgentProfile.leader_flag == True,  # noqa: E712
            AgentProfile.id != agent.id,
        )
    ).first()
    fallback = leader.hermes_profile if leader else None
    stop_records = _stop_tasks_for_profiles(project.board_slug, {namespace}, fallback)
    deleted = _run(["profile", "delete", namespace, "--yes"], timeout=45)
    return {
        "state": "removed" if deleted["ok"] else "delete_failed",
        "namespace": namespace,
        "profile_delete_exit_code": deleted["exit_code"],
        "error_class": deleted.get("stderr_class"),
        "task_reassignments": stop_records,
    }


def remove_project_hermes_state(session: Session, project_id: int) -> dict:
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        return {"state": "project_missing"}
    agents = session.exec(
        select(AgentProfile).where(AgentProfile.project_id == project_id)
    ).all()
    namespaces = sorted(
        {agent.hermes_profile for agent in agents if _is_project_namespace(project, agent.hermes_profile)}
    )
    leader = next((agent for agent in agents if agent.leader_flag), None)
    fallback = leader.hermes_profile if leader and _is_project_namespace(project, leader.hermes_profile) else None
    board_slug = project.board_slug if (project.board_slug or "").strip() else None
    stop_records = _stop_tasks_for_profiles(board_slug, set(namespaces), fallback)
    profile_records = []
    for namespace in namespaces:
        result = _run(["profile", "delete", namespace, "--yes"], timeout=45)
        profile_records.append({"namespace": namespace, "status": result["status"],
                                "exit_code": result["exit_code"], "error_class": result.get("stderr_class")})
    board_record = {"state": "skipped", "reason": "project_board_slug_none"}
    if board_slug:
        result = _run(["kanban", "boards", "rm", board_slug, "--delete"], timeout=30)
        board_record = {"state": "removed" if result["ok"] else "remove_failed",
                        "slug": board_slug, "exit_code": result["exit_code"],
                        "error_class": result.get("stderr_class")}
    if not namespaces and not board_slug:
        return {"state": "not_provisioned", "reason": "无本项目namespace/board；如实不伪造外部删除"}
    partial = any(item["status"] != "ok" for item in profile_records) or board_record.get("state") == "remove_failed"
    return {
        "state": "partial" if partial else "cascaded",
        "namespace_count": len(namespaces),
        "namespaces": namespaces,
        "profile_deleted_counts": {"ok": sum(1 for item in profile_records if item["status"] == "ok"),
                                   "failed": sum(1 for item in profile_records if item["status"] != "ok")},
        "profile_records": profile_records,
        "task_reassignments": stop_records,
        "board_removal": board_record,
    }
