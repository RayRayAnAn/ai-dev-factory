import json
from types import SimpleNamespace

from app.routers import kanban_dispatch as kd


def _prepare_approved_feature(client, project):
    pid = project["id"]
    feature = client.post("/api/features", json={"project_id": pid, "title": "Kanban dispatch fixture"})
    assert feature.status_code == 201
    fid = feature.json()["id"]
    review = client.post(f"/api/features/{fid}/review", json={"reviewer_name": "owner-ray"})
    assert review.status_code == 200, review.text
    plan = client.post(f"/api/features/{fid}/plan", json={"approved_by_human": True, "reviewer_name": "owner-ray"})
    assert plan.status_code == 201, plan.text
    for gate in ("H1", "H2"):
        approved = client.post(f"/api/features/{fid}/plan/{gate}", json={"reviewer_name": "owner-ray"})
        assert approved.status_code == 200, approved.text
    return fid


def test_dispatch_real_rejects_pending_human_gates(client, project):
    pid = project["id"]
    feature = client.post("/api/features", json={"project_id": pid, "title": "Gate pending"})
    fid = feature.json()["id"]
    client.post(f"/api/features/{fid}/review", json={"reviewer_name": "owner-ray"})
    client.post(f"/api/features/{fid}/plan", json={})
    response = client.post(f"/api/features/{fid}/dispatch-real")
    assert response.status_code == 409
    assert response.json()["detail"] == "human_gates_pending"
    links = client.get(f"/api/features/{fid}/dispatch-links")
    assert links.json()["count"] == 0


def test_dispatch_real_creates_six_linked_tasks(client, project, monkeypatch):
    fid = _prepare_approved_feature(client, project)
    counter = {"n": 0}

    def fake_run(args, capture_output=None, text=True, timeout=None):
        tail = args[1:]
        if "boards" in tail and "list" in tail:
            return SimpleNamespace(returncode=0, stdout="[]", stderr="")
        if tail[:1] == ["project"] and "list" in tail:
            return SimpleNamespace(returncode=0, stdout="No projects yet.", stderr="")
        if "create" in tail:
            counter["n"] += 1
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({"id": f"t{fid}-{counter['n']}"}),
                stderr="",
            )
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(
        kd,
        "_role_profiles",
        lambda session, project_id: {
            "dev-ray": f"a{project['owner_account_id']}p{project['id']}fixturereq1",
            "product-manager": f"a{project['owner_account_id']}p{project['id']}fixturepm1",
            "dev-master": f"a{project['owner_account_id']}p{project['id']}fixturedev1",
            "test-master": f"a{project['owner_account_id']}p{project['id']}fixturetest1",
            "code-reviewer": f"a{project['owner_account_id']}p{project['id']}fixturereview1",
            "ci-runner": f"a{project['owner_account_id']}p{project['id']}fixtureci1",
        },
    )
    monkeypatch.setattr(kd.subprocess, "run", fake_run)
    dispatched = client.post(f"/api/features/{fid}/dispatch-real")
    assert dispatched.status_code == 200, dispatched.text
    body = dispatched.json()
    assert body["status"] == "dispatched_real"
    assert len(body["task_ids"]) == 6
    assert body["dispatch"]["state"] == "dispatched_real"
    links = client.get(f"/api/features/{fid}/dispatch-links")
    assert links.status_code == 200
    assert links.json()["count"] == 6
    assert all(item.get("assignee_profile") for item in links.json()["items"])
    feature_list = client.get("/api/features")
    current = next(item for item in feature_list.json() if item["id"] == fid)
    assert current["status"] == "开发中"


def test_dispatch_real_profile_binding_fails_without_namespaces(client, project):
    fid = _prepare_approved_feature(client, project)
    dispatched = client.post(f"/api/features/{fid}/dispatch-real")
    assert dispatched.status_code == 200, dispatched.text
    body = dispatched.json()
    assert body["status"] == "dispatch_failed"
    assert body["stage"] == "profile_binding"
    assert len(body["missing_roles"]) == 6
    assert body["dispatch"]["state"] == "not_dispatched"
    links = client.get(f"/api/features/{fid}/dispatch-links")
    assert links.json()["count"] == 0

