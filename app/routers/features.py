from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlmodel import Session, select

from app.accounts import can_access_project, visible_project_ids
from app.db import get_session, utcnow
from app.audit import record_audit
from app.models import (
    FEATURE_STATUSES,
    AgentProfile,
    Feature,
    FeatureCreate,
    FeatureHistory,
    FeaturePlanGateApprove,
    FeaturePlanGateDecision,
    FeaturePlanRequest,
    FeatureReviewRequest,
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


def human_gates(h1_approved: bool, h2_approved: bool = False) -> list[dict[str, str]]:
    return [
        {
            "code": "H1",
            "label": "架构/spec 人工确认",
            "state": "approved_by_human" if h1_approved else "pending",
        },
        {
            "code": "H2",
            "label": "任务拆解人工确认",
            "state": "approved_by_human" if h2_approved else "pending",
        },
    ]


def gate_decisions(session: Session, feature_id: int, plan_key: str) -> dict[str, FeaturePlanGateDecision]:
    rows = session.exec(
        select(FeaturePlanGateDecision).where(
            FeaturePlanGateDecision.feature_id == feature_id,
            FeaturePlanGateDecision.plan_key == plan_key,
        )
    ).all()
    return {row.gate_code: row for row in rows}

def sync_draft_gate_states(
    session: Session, feature_id: Optional[int] = None
) -> tuple[int, dict[str, int]]:
    """Derive gate_state from existing human decisions; never creates approvals."""
    query = select(FeatureTaskDraft)
    if feature_id is not None:
        query = query.where(FeatureTaskDraft.feature_id == feature_id)
    tasks = session.exec(query.order_by(FeatureTaskDraft.id)).all()
    changed = 0
    by_feature: dict[str, int] = {}
    for task in tasks:
        decisions = gate_decisions(session, task.feature_id, task.plan_key)
        h1_approved = "H1" in decisions or bool(task.approved_by_human)
        h2_approved = "H2" in decisions
        gate_state = (
            "h1_approved_h2_approved"
            if h1_approved and h2_approved
            else "h1_approved_h2_pending"
            if h1_approved
            else "h1_pending_h2_pending"
        )
        if task.gate_state != gate_state:
            task.gate_state = gate_state
            session.add(task)
            changed += 1
        if h1_approved and not task.approved_by_human:
            task.approved_by_human = True
            session.add(task)
        if "H1" in decisions:
            task.reviewer_name = decisions["H1"].reviewer_name
            session.add(task)
        key = str(task.feature_id)
        by_feature[key] = by_feature.get(key, 0) + (1 if task.gate_state == gate_state else 0)
    return changed, by_feature


@router.post("/sync-gates")
def sync_feature_gate_states(
    feature_id: Optional[int] = Query(default=None),
    session: Session = Depends(get_session),
):
    """Backfill stale FeatureTaskDraft.gate_state from real H1/H2 decisions only."""
    if feature_id is not None:
        feature = session.get(Feature, feature_id)
        if feature is None:
            raise HTTPException(status_code=404, detail="Feature不存在")
    changed, by_feature = sync_draft_gate_states(session, feature_id)
    session.commit()
    record_audit(
        "feature_gate_sync",
        actor="system:gate_backfill",
        role="admin",
        target_type="feature" if feature_id is not None else "system",
        target_id=feature_id,
        detail={"changed_drafts": changed, "by_feature": by_feature},
    )
    return {"status": "synced", "changed_drafts": changed, "by_feature": by_feature}


def dispatch_state() -> dict[str, str]:
    return {
        "state": "not_dispatched",
        "reason": "Hermes Kanban write adapter unlinked/read-only；不伪造 task_id 或卡片。",
    }


@router.get("")
def list_features(project_id: int | None = None, request: Request = ..., session: Session = Depends(get_session)):
    visible_ids = visible_project_ids(request, session)
    if project_id is not None and int(project_id) not in visible_ids:
        raise HTTPException(status_code=404, detail="项目不存在或不属于当前账号")
    statement = select(Feature).where(Feature.project_id.in_(visible_ids)).order_by(Feature.id)
    return session.exec(statement).all()


@router.post("", status_code=201)
def create_feature(payload: FeatureCreate, request: Request = ..., session: Session = Depends(get_session)):
    project = session.get(Project, payload.project_id)
    if not can_access_project(request, project):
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
    previous = feature.status
    feature.status = payload.status
    from app.db import utcnow

    feature.updated_at = utcnow()
    session.add(feature)
    history = FeatureHistory(
        feature_id=feature_id,
        action="status_change",
        actor=(feature.reviewed_by or "anonymous"),
        previous_status=previous,
        new_status=payload.status,
    )
    session.add(history)
    session.commit()
    record_audit(
        "feature_status_change",
        actor=(feature.reviewed_by or "anonymous"),
        target_type="feature",
        target_id=feature_id,
        detail={"previous": previous, "new": payload.status},
    )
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
    plan_key = latest_tasks[0].plan_key if latest_tasks else ""
    decisions = gate_decisions(session, feature_id, plan_key)
    h1_approved = any(task.approved_by_human for task in latest_tasks) or ("H1" in decisions)
    h2_approved = "H2" in decisions
    return {
        "status": "plan_latest",
        "feature_id": feature_id,
        "plan_key": plan_key,
        "plan_version": latest_version,
        "task_count": len(latest_tasks),
        "human_gates": human_gates(h1_approved, h2_approved),
        "dispatch": dispatch_state(),
        "items": [serialize_plan_task(task) for task in latest_tasks],
    }

@router.post("/{feature_id}/plan/{gate_code}")
def approve_feature_plan_gate(
    feature_id: int,
    gate_code: str,
    payload: FeaturePlanGateApprove,
    session: Session = Depends(get_session),
):
    if gate_code not in {"H1", "H2"}:
        return JSONResponse(
            status_code=422,
            content={"code": "plan_gate_invalid", "detail": "人工闸门只接受 H1/H2；不接受自动/T7 旁路。"},
        )
    reviewer_name = payload.reviewer_name.strip()
    if not reviewer_name:
        return JSONResponse(
            status_code=422,
            content={"code": "reviewer_name_required", "detail": "必须记录实名人工确认者；拒绝匿名自动批准。"},
        )
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")

    tasks = session.exec(
        select(FeatureTaskDraft)
        .where(FeatureTaskDraft.feature_id == feature_id)
        .order_by(FeatureTaskDraft.id)
    ).all()
    if not tasks:
        return JSONResponse(
            status_code=409,
            content={"code": "plan_required", "detail": "先生成六角色任务计划；没有计划就没有可确认闸门。"},
        )
    from app.rbac import approval_allowed

    if not approval_allowed(session, feature.project_id, reviewer_name):
        return JSONResponse(
            status_code=403,
            content={"code": "role_forbidden",
                     "detail": f"成员 {reviewer_name} 在项目 {feature.project_id} 无 approver/admin 角色。"},
        )

    latest_version = max(task.plan_version for task in tasks)
    latest_tasks = [task for task in tasks if task.plan_version == latest_version]
    plan_key = latest_tasks[0].plan_key if latest_tasks else ""
    decision_key = f"{plan_key}:{gate_code}"
    existing_decision = session.exec(
        select(FeaturePlanGateDecision).where(FeaturePlanGateDecision.decision_key == decision_key)
    ).first()

    created = False
    if existing_decision is None:
        decision = FeaturePlanGateDecision(
            feature_id=feature_id,
            plan_key=plan_key,
            gate_code=gate_code,
            decision_key=decision_key,
            reviewer_name=reviewer_name,
        )
        session.add(decision)
        created = True
    else:
        existing_decision.reviewer_name = reviewer_name
        existing_decision.approved_at = utcnow()
        session.add(existing_decision)

    if gate_code == "H1":
        for task in latest_tasks:
            task.approved_by_human = True
            task.reviewer_name = reviewer_name
            session.add(task)

    session.commit()
    record_audit(
        f"plan_gate_{gate_code}",
        actor=reviewer_name,
        role="approver",
        target_type="feature",
        target_id=feature_id,
        detail={
            "plan_key": plan_key,
            "gate_code": gate_code,
            "created": created,
        },
    )
    decisions = gate_decisions(session, feature_id, plan_key)
    h1_approved = any(task.approved_by_human for task in latest_tasks) or ("H1" in decisions)
    h2_approved = "H2" in decisions
    gate_state = (
        "h1_approved_h2_approved"
        if h1_approved and h2_approved
        else "h1_approved_h2_pending"
        if h1_approved
        else "h1_pending_h2_pending"
    )
    for task in latest_tasks:
        task.gate_state = gate_state
        session.add(task)
    session.commit()
    return {
        "status": "gate_recorded",
        "feature_id": feature_id,
        "plan_key": plan_key,
        "gate_code": gate_code,
        "reviewer_name": reviewer_name,
        "created": created,
        "human_gates": human_gates(h1_approved, h2_approved),
        "dispatch": dispatch_state(),
    }


@router.post("/{feature_id}/review")
def review_feature(
    feature_id: int,
    payload: FeatureReviewRequest,
    session: Session = Depends(get_session),
):
    reviewer_name = payload.reviewer_name.strip()
    if not reviewer_name:
        raise HTTPException(status_code=422, detail="reviewer_name_required")
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")
    from app.rbac import approval_allowed

    if not approval_allowed(session, feature.project_id, reviewer_name):
        raise HTTPException(status_code=403, detail="role_forbidden")
    previous = feature.status
    reviewed_at = utcnow()
    feature.reviewed_by = reviewer_name
    feature.review_at = reviewed_at
    if previous == "待审查":
        feature.status = "待派发"
    session.add(feature)
    history = FeatureHistory(
        feature_id=feature_id,
        action="reviewed",
        actor=reviewer_name,
        previous_status=previous,
        new_status=feature.status,
    )
    session.add(history)
    session.commit()
    record_audit(
        "feature_review",
        actor=reviewer_name,
        role="approver",
        target_type="feature",
        target_id=feature_id,
        detail={"previous": previous, "new": feature.status},
    )
    session.refresh(feature)
    return {"status": "reviewed", "feature_id": feature_id, "feature": feature}


@router.post("/{feature_id}/dispatch")
def request_dispatch(feature_id: int, session: Session = Depends(get_session)):
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")
    if not feature.reviewed_by:
        raise HTTPException(status_code=409, detail="review_required")
    history = FeatureHistory(
        feature_id=feature_id,
        action="dispatch_requested",
        actor=feature.reviewed_by,
        previous_status=feature.status,
        new_status=feature.status,
    )
    session.add(history)
    session.commit()
    return {
        "status": "not_dispatched",
        "feature_id": feature_id,
        "reviewed_by": feature.reviewed_by,
        "reason": "Hermes Kanban dispatch adapter 未接入；不伪造 task_id/worker/gateway。",
        "dispatch": dispatch_state(),
    }


def serialize_history(item: FeatureHistory) -> dict[str, Any]:
    return {
        "id": item.id,
        "feature_id": item.feature_id,
        "action": item.action,
        "actor": item.actor,
        "previous_status": item.previous_status,
        "new_status": item.new_status,
        "created_at": item.created_at.isoformat(),
    }


@router.get("/{feature_id}/history")
def feature_history(feature_id: int, session: Session = Depends(get_session)):
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")
    rows = session.exec(
        select(FeatureHistory).where(FeatureHistory.feature_id == feature_id).order_by(FeatureHistory.id)
    ).all()
    return {"status": "ok", "feature_id": feature_id, "count": len(rows),
            "items": [serialize_history(row) for row in rows]}