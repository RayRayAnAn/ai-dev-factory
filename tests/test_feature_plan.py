import json

from sqlmodel import Session, select

from app.db import engine
from app.models import FeatureTaskDraft

WORKSPACE = "/Users/rayray/staging_ai_dev/ai-dev-factory-v0.1"
EXPECTED_ROLES = ["dev-ray", "product-manager", "dev-master", "test-master", "code-reviewer", "ci-runner"]


def seed_feature(client) -> int:
    project = client.post(
        "/api/projects",
        json={"name": "Plan Test Project", "slug": "plan-test-project", "workspace_root": WORKSPACE},
    )
    assert project.status_code == 201
    assert project.json()["board_slug"] == "plan-test-project"
    feature = client.post(
        "/api/features",
        json={"project_id": project.json()["id"], "title": "Feature plan fixture", "priority": "M"},
    )
    assert feature.status_code == 201
    return feature.json()["id"]


def test_plan_for_missing_feature_is_honest(client):
    response = client.post("/api/features/9999/plan", json={})
    assert response.status_code == 404


def test_no_plan_and_draft_create(client):
    feature_id = seed_feature(client)

    empty = client.get(f"/api/features/{feature_id}/plan")
    assert empty.status_code == 200
    body = empty.json()
    assert body["status"] == "no_plan"
    assert body["task_count"] == 0
    assert body["dispatch"]["state"] == "not_dispatched"
    assert [gate["code"] for gate in body["human_gates"]] == []

    created = client.post(f"/api/features/{feature_id}/plan", json={"approved_by_human": False})
    assert created.status_code == 201
    plan = created.json()
    assert plan["status"] == "plan_created"
    assert plan["plan_key"] == f"feature-{feature_id}-v1"
    assert plan["task_count"] == 6
    assert [item["role_code"] for item in plan["items"]] == EXPECTED_ROLES
    gates = {gate["code"]: gate["state"] for gate in plan["human_gates"]}
    assert gates == {"H1": "pending", "H2": "pending"}
    assert plan["dispatch"]["state"] == "not_dispatched"
    for item in plan["items"]:
        assert "task_id" not in item
        assert isinstance(item["acceptance_criteria"], list)
        assert item["dispatch_status"] == "not_dispatched"


def test_h1_approval_records_reviewer_but_still_not_dispatched(client):
    feature_id = seed_feature(client)
    created = client.post(
        f"/api/features/{feature_id}/plan",
        json={"approved_by_human": True, "reviewer_name": "ray"},
    )
    assert created.status_code == 201
    plan = created.json()
    assert plan["plan_version"] == 1
    gates = {gate["code"]: gate["state"] for gate in plan["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "pending"}
    assert plan["dispatch"]["state"] == "not_dispatched"
    assert all(item["approved_by_human"] is True for item in plan["items"])
    assert all(item["reviewer_name"] == "ray" for item in plan["items"])

    latest = client.get(f"/api/features/{feature_id}/plan")
    assert latest.status_code == 200
    body = latest.json()
    assert body["status"] == "plan_latest"
    assert body["task_count"] == 6
    gates = {gate["code"]: gate["state"] for gate in body["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "pending"}
    assert body["dispatch"]["state"] == "not_dispatched"


def test_second_plan_version_latest(client):
    feature_id = seed_feature(client)
    first = client.post(f"/api/features/{feature_id}/plan", json={})
    assert first.status_code == 201
    second = client.post(f"/api/features/{feature_id}/plan", json={"approved_by_human": True})
    assert second.status_code == 201
    latest = client.get(f"/api/features/{feature_id}/plan").json()
    assert latest["plan_version"] == 2
    assert latest["task_count"] == 6
    assert json.loads(json.dumps(latest))["dispatch"]["state"] == "not_dispatched"
    assert all(item["plan_key"].endswith("-v2") for item in latest["items"])


def test_gate_rejects_invalid_code_and_empty_reviewer(client):
    feature_id = seed_feature(client)
    client.post(f"/api/features/{feature_id}/plan", json={})

    invalid = client.post(f"/api/features/{feature_id}/plan/T7", json={"reviewer_name": "ray"})
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "plan_gate_invalid"

    empty = client.post(f"/api/features/{feature_id}/plan/H1", json={"reviewer_name": "   "})
    assert empty.status_code == 422
    assert empty.json()["code"] == "reviewer_name_required"


def test_gate_requires_existing_plan(client):
    feature_id = seed_feature(client)
    response = client.post(f"/api/features/{feature_id}/plan/H2", json={"reviewer_name": "ray"})
    assert response.status_code == 409
    assert response.json()["code"] == "plan_required"


def test_h1_and_h2_recorded_but_still_not_dispatched(client):
    feature_id = seed_feature(client)
    created = client.post(f"/api/features/{feature_id}/plan", json={})
    assert created.status_code == 201

    h1 = client.post(f"/api/features/{feature_id}/plan/H1", json={"reviewer_name": "ray"})
    assert h1.status_code == 200
    body = h1.json()
    gates = {gate["code"]: gate["state"] for gate in body["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "pending"}
    assert body["dispatch"]["state"] == "not_dispatched"

    latest = client.get(f"/api/features/{feature_id}/plan").json()
    gates = {gate["code"]: gate["state"] for gate in latest["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "pending"}
    assert all(item["gate_state"] == "h1_approved_h2_pending" for item in latest["items"])

    h2 = client.post(f"/api/features/{feature_id}/plan/H2", json={"reviewer_name": "review-master"})
    assert h2.status_code == 200
    gates = {gate["code"]: gate["state"] for gate in h2.json()["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "approved_by_human"}
    assert h2.json()["dispatch"]["state"] == "not_dispatched"

    latest = client.get(f"/api/features/{feature_id}/plan").json()
    gates = {gate["code"]: gate["state"] for gate in latest["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "approved_by_human"}
    assert all(item["gate_state"] == "h1_approved_h2_approved" for item in latest["items"])
    assert latest["dispatch"]["state"] == "not_dispatched"
    assert all("task_id" not in item for item in latest["items"])


def test_sync_gates_backfills_stale_drafts(client):
    feature_id = seed_feature(client)
    created = client.post(f"/api/features/{feature_id}/plan", json={})
    assert created.status_code == 201
    h1 = client.post(f"/api/features/{feature_id}/plan/H1", json={"reviewer_name": "ray"})
    assert h1.status_code == 200
    h2 = client.post(f"/api/features/{feature_id}/plan/H2", json={"reviewer_name": "review-master"})
    assert h2.status_code == 200

    with Session(engine) as session:
        tasks = session.exec(
            select(FeatureTaskDraft).where(FeatureTaskDraft.feature_id == feature_id)
        ).all()
        assert len(tasks) == 6
        for task in tasks:
            task.gate_state = "h1_pending_h2_pending"
            task.approved_by_human = False
            session.add(task)
        session.commit()

    synced = client.post(f"/api/features/sync-gates?feature_id={feature_id}")
    assert synced.status_code == 200
    body = synced.json()
    assert body["status"] == "synced"
    assert body["changed_drafts"] == 6

    latest = client.get(f"/api/features/{feature_id}/plan").json()
    assert all(item["gate_state"] == "h1_approved_h2_approved" for item in latest["items"])
    assert latest["dispatch"]["state"] == "not_dispatched"
