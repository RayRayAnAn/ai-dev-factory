from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException
from sqlmodel import Session, select

from app.models import Project, engine

router = APIRouter(prefix="/api/cron", tags=["cron"])
MAX_PLAN_BYTES = 64 * 1024


def unavailable(reason: str, project_id: int) -> dict[str, Any]:
    return {
        "status": "cron_plan_unavailable",
        "reason": reason,
        "project_id": project_id,
        "runner_enabled": False,
        "count": 0,
        "jobs": [],
    }


def invalid(reason: str, project_id: int) -> dict[str, Any]:
    return {
        "status": "cron_plan_invalid",
        "reason": reason,
        "project_id": project_id,
        "runner_enabled": False,
        "count": 0,
        "jobs": [],
    }


def normalize_jobs(raw_jobs: Any, project_id: int) -> dict[str, Any]:
    if not isinstance(raw_jobs, list):
        return invalid("jobs 必须是列表", project_id)
    jobs: list[dict[str, Any]] = []
    for raw in raw_jobs:
        if not isinstance(raw, dict):
            return invalid("每个 job 必须是 object", project_id)
        name = raw.get("name")
        schedule = raw.get("schedule")
        command = raw.get("command")
        if not isinstance(name, str) or not name.strip():
            return invalid("job.name 必须是非空字符串", project_id)
        if not isinstance(schedule, str) or not schedule.strip():
            return invalid("job.schedule 必须是非空字符串", project_id)
        if not isinstance(command, str) or not command.strip():
            return invalid("job.command 必须是非空字符串", project_id)
        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            return invalid("job.enabled 必须是布尔值", project_id)
        jobs.append(
            {"name": name.strip(), "schedule": schedule.strip(), "command": command.strip(), "enabled": enabled}
        )
    return {
        "status": "ok",
        "source": ".cronjobs.yaml",
        "project_id": project_id,
        "runner_enabled": False,
        "count": len(jobs),
        "jobs": jobs,
    }


@router.get("/plan")
def cron_plan(project_id: int = 1):
    with Session(engine) as session:
        project = session.get(Project, project_id)
    if not project or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")

    root = Path(project.workspace_root).resolve()
    plan_path = (root / ".cronjobs.yaml").resolve()
    if not plan_path.is_relative_to(root):
        return invalid("cron 文件越界", project_id)
    if not plan_path.exists():
        return unavailable(".cronjobs.yaml 不存在", project_id)
    if plan_path.stat().st_size > MAX_PLAN_BYTES:
        return invalid("cron 文件超过 64KB", project_id)

    try:
        data = yaml.safe_load(plan_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return invalid(f"YAML 读取失败：{type(exc).__name__}", project_id)
    if not isinstance(data, dict):
        return invalid("YAML 根必须是 object", project_id)
    return normalize_jobs(data.get("jobs"), project_id)
