from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    FEATURE_STATUSES,
    Feature,
    FeatureCreate,
    FeaturePlanRequest,
    FeatureStatusUpdate,
    FeatureTaskDraft,
    Project,
)

router = APIRouter(prefix="/api/features", tags=["features"])

# Deterministic six-role plan matching the agreed pipeline; no Hermes task_id / Kanban write.
PLAN_TASKS = (
    {
        "role_code": "dev-ray",
        "title": "复核架构/spec 与 ADR",
        "acceptance_criteria": ["产出/更新 docs-spec 与 ADR", "H1人工确认后才冻结架构"],
        "depends_on": [],
    },
    {
        "role_code": "product-manager",
        "title": "拆解 Feature 为可验收子任务",
        "acceptance_criteria": ["输出任务清单与依赖顺序", "H2人工确认后才派发"],
        "depends_on": ["dev-ray"],
    },
    {
        "role_code": "dev-master",
        "title": "实现 Feature 并自编译连通",
        "acceptance_criteria": ["真实构建/运行通过", "不伪报覆盖率"],
        "depends_on": ["product-manager"],
    },
    {
        "role_code": "test-master",
        "title": "单元与验收案例验证",
        "acceptance_criteria": ["关键路径 pytest/用例通过", "失败 fix 卡回 dev-master"],
        "depends_on": ["dev-master"],
    },
    {
        "role_code": "code-reviewer",
        "title": "规范审查 + 覆盖率门禁",
        "acceptance_criteria": ["ruff/eslint/typecheck 通过", "coverage≥80，失败回 dev-master"],
        "depends_on": ["test-master"],
    },
    {
        "role_code": "ci-runner",
        "title": "GitHub hosted CI 门禁",
        "acceptance_criteria": ["PR checks/ruleset绿证", "不在本机跑 runner"],
        "depends_on": ["code-reviewer"],
    },
)


def serialize_plan_task(task: FeatureTaskDraft) -> dict[str, Any]:
    def parse_json(raw: str | None) -> list[Any]:
        if not raw:
            return []
        try:
            value = json.loads(raw)
        except ValueError:
            return []
        return value if isinstance(value, list) else []

    return {
        "id": task.id,
        "feature_id": task.feature_id,
        "plan_key": task.plan_key,
        "plan_version": task.plan_version,
        "role_code": task.role_code,
        "title": task.title,
        "acceptance_criteria": parse_json(task.acceptance_criteria_json),
        "dependencies": parse_json(task.dependencies_json),
        "gate_state": task.gate_state,
        "dispatch_status": task.dispatch_status,
        "approved_by_human": task.approved_by_human,
        "reviewer_name": task.reviewer_name,
        # intentionally no Hermes task_id: planning is not dispatch
    }


def human_gates(approved_by_human: bool) -> list[dict[str, str]]:
    return [
        {
            "code": "H1",
            "label": "架构/spec 人工确认",
            "state": "approved_by_human" if approved_by_human else "pending",
        },
        {"code": "H2", "label": "任务拆解人工确认", "state": "pending"},
    ]


def dispatch_state() -> dict[str, str]:
    return {
        "state": "not_dispatched",
        "reason": "Hermes Kanban write adapter unlinked/read-only；不伪造 task_id 或卡片。",
    }


@router.get("")
def list_features(project_id: int | None = None, session: Session = Depends(get_session)):
    statement = select(Feature).order_by(Feature.id)
    if project_id is not None:
        statement = statement.where(Feature.project_id == project_id)
    return session.exec(statement).all()


@router.post("", status_code=201)
def create_feature(payload: FeatureCreate, session: Session = Depends(get_session)):
    project = session.get(Project, payload.project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    feature = Feature(
        project_id=payload.project_id,
        title=payload.title.strip(),
        module=(payload.module or None),
        priority=payload.priority,
    )
    session.add(feature)
    session.commit()
    session.refresh(feature)
    return feature


@router.patch("/{feature_id}/status")
def update_feature_status(feature_id: int, payload: FeatureStatusUpdate, session: Session = Depends(get_session)):
    if payload.status not in FEATURE_STATUSES:
        raise HTTPException(status_code=400, detail="状态必须是 待审查/待派发/开发中")
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")
    feature.status = payload.status
    from app.db import utcnow

    feature.updated_at = utcnow()
    session.add(feature)
    session.commit()
    session.refresh(feature)
    return feature


@router.post("/{feature_id}/plan", status_code=201)
def create_feature_plan(
    feature_id: int,
    payload: FeaturePlanRequest,
    session: Session = Depends(get_session),
):
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")

    existing = session.exec(
        select(FeatureTaskDraft).where(FeatureTaskDraft.feature_id == feature_id)
    ).all()
    plan_version = max((task.plan_version for task in existing), default=0) + 1
    plan_key = f"feature-{feature_id}-v{plan_version}"
    gate_state = "h1_approved_h2_pending" if payload.approved_by_human else "h1_pending_h2_pending"

    records: list[FeatureTaskDraft] = []
    for spec in PLAN_TASKS:
        record = FeatureTaskDraft(
            feature_id=feature_id,
            plan_key=plan_key,
            plan_version=plan_version,
            role_code=spec["role_code"],
            title=spec["title"],
            acceptance_criteria_json=json.dumps(spec["acceptance_criteria"], ensure_ascii=False),
            dependencies_json=json.dumps(spec["depends_on"], ensure_ascii=False),
            gate_state=gate_state,
            dispatch_status="not_dispatched",
            approved_by_human=payload.approved_by_human,
            reviewer_name=(payload.reviewer_name or None),
        )
        session.add(record)
        records.append(record)

    session.commit()
    items = [serialize_plan_task(task) for task in records]
    return {
        "status": "plan_created",
        "feature_id": feature_id,
        "plan_key": plan_key,
        "plan_version": plan_version,
        "task_count": len(items),
        "human_gates": human_gates(payload.approved_by_human),
        "dispatch": dispatch_state(),
        "items": items,
    }


@router.get("/{feature_id}/plan")
def get_feature_plan(feature_id: int, session: Session = Depends(get_session)):
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")

    existing = session.exec(
        select(FeatureTaskDraft)
        .where(FeatureTaskDraft.feature_id == feature_id)
        .order_by(FeatureTaskDraft.id)
    ).all()
    if not existing:
        return {
            "status": "no_plan",
            "feature_id": feature_id,
            "task_count": 0,
            "human_gates": [],
            "dispatch": dispatch_state(),
            "items": [],
        }

    latest_version = max(task.plan_version for task in existing)
    latest_tasks = [task for task in existing if task.plan_version == latest_version]
    approved_by_human = any(task.approved_by_human for task in latest_tasks)
    plan_key = latest_tasks[0].plan_key if latest_tasks else ""
    return {
        "status": "plan_latest",
        "feature_id": feature_id,
        "plan_key": plan_key,
        "plan_version": latest_version,
        "task_count": len(latest_tasks),
        "human_gates": human_gates(approved_by_human),
        "dispatch": dispatch_state(),
        "items": [serialize_plan_task(task) for task in latest_tasks],
    }
