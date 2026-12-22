from __future__ import annotations


WORKSPACE = "/tmp"


def test_artifact_complete_and_incomplete(client):
    complete = client.post(
        "/api/task-artifacts",
        json={
            "task_id": "t_artifact_complete",
            "project_id": 1,
            "commit_sha": "deadbeefcafe",
            "diff_path": "artifacts/t1.diff",
            "test_log": "pytest 12 passed",
            "pipeline_url": "https://github.com/RayRayAnAn/ai-dev-factory/actions/runs/51114849316",
            "coverage": 85.14,
        },
    )
    assert complete.status_code == 201
    body = complete.json()
    assert body["evidence_status"] == "complete"
    assert body["missing_evidence"] == []
    assert body["commit_sha"] == "deadbeefcafe"

    incomplete = client.post(
        "/api/task-artifacts",
        json={"task_id": "t_artifact_partial", "commit_sha": "abc123"},
    )
    assert incomplete.status_code == 201
    partial = incomplete.json()
    assert partial["evidence_status"] == "incomplete"
    assert sorted(partial["missing_evidence"]) == ["coverage", "diff_path", "pipeline_url", "test_log"]

    blank = client.post("/api/task-artifacts", json={"task_id": "   "})
    assert blank.status_code == 422

    listed = client.get("/api/task-artifacts?task_id=t_artifact_complete").json()
    assert listed["count"] == 1
    assert listed["items"][0]["evidence_status"] == "complete"


def test_feature_review_history_and_dispatch(client):
    project = client.post(
        "/api/projects",
        json={"name": "Ledger Project", "slug": "ledger-project", "workspace_root": WORKSPACE},
    ).json()
    feature = client.post(
        "/api/features",
        json={"project_id": project["id"], "title": "Ledger feature", "priority": "M"},
    ).json()
    assert feature["status"] == "待审查"
    assert feature["reviewed_by"] is None

    blank = client.post(f"/api/features/{feature['id']}/review", json={"reviewer_name": ""})
    assert blank.status_code == 422

    reviewed = client.post(
        f"/api/features/{feature['id']}/review", json={"reviewer_name": "pm-ray"}
    )
    assert reviewed.status_code == 200
    body = reviewed.json()
    assert body["status"] == "reviewed"
    assert body["feature"]["status"] == "待派发"
    assert body["feature"]["reviewed_by"] == "pm-ray"

    dispatch = client.post(f"/api/features/{feature['id']}/dispatch")
    assert dispatch.status_code == 200
    dispatched = dispatch.json()
    assert dispatched["status"] == "not_dispatched"
    assert dispatched["dispatch"]["state"] == "not_dispatched"
    assert dispatched["reviewed_by"] == "pm-ray"

    history = client.get(f"/api/features/{feature['id']}/history").json()
    actions = [row["action"] for row in history["items"]]
    assert "reviewed" in actions
    assert "dispatch_requested" in actions


def test_dispatch_requires_review(client):
    project = client.post(
        "/api/projects",
        json={"name": "Dispatch Guard", "slug": "dispatch-guard", "workspace_root": WORKSPACE},
    ).json()
    feature = client.post(
        "/api/features",
        json={"project_id": project["id"], "title": "No review yet", "priority": "M"},
    ).json()
    blocked = client.post(f"/api/features/{feature['id']}/dispatch")
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "review_required"


def test_document_publish_requires_approval_and_version_snapshot(client):
    project = client.post(
        "/api/projects",
        json={"name": "Doc Gate", "slug": "doc-gate", "workspace_root": WORKSPACE},
    ).json()
    doc = client.post(
        "/api/docs",
        json={"project_id": project["id"], "stage": "06", "title": "评审门禁文档",
              "content_md": "# v1"},
    ).json()

    early = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert early.status_code == 409
    assert early.json()["code"] == "doc_approval_required"

    rejected = client.post(
        f"/api/docs/{doc['id']}/approve",
        json={"reviewer_name": "review-master", "decision": "rejected"},
    )
    assert rejected.status_code == 201
    still_blocked = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert still_blocked.status_code == 409

    approved = client.post(
        f"/api/docs/{doc['id']}/approve",
        json={"reviewer_name": "ray", "decision": "approved"},
    )
    assert approved.status_code == 201
    published = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert published.status_code == 200
    assert published.json()["version"] == doc["version"] + 1

    versions = client.get(f"/api/docs/{doc['id']}/versions").json()
    assert versions["count"] == 1
    snapshot = versions["items"][0]
    assert snapshot["version"] == published.json()["version"]
    assert snapshot["status"] == "published"
    assert snapshot["approver"] == "ray"

    approvals = client.get(f"/api/docs/{doc['id']}/approvals").json()
    assert approvals["count"] == 2
    decisions = [row["decision"] for row in approvals["items"]]
    assert sorted(decisions) == ["approved", "rejected"]

    bad = client.post(f"/api/docs/{doc['id']}/approve", json={"reviewer_name": "x", "decision": "maybe"})
    assert bad.status_code == 400
