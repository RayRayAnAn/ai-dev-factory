"""完整闭环示例用例：在控制面登记一个「AI Dev Factory」新项目并走完
立项文档 → Feature → 六角色计划 → H1/H2人工闸门 → 评审 → dispatch登记 →
证据台账。注意：每一步都如实断言 `not_dispatched`，不伪造 Hermes task_id。

运行：
    cd /Users/rayray/staging_ai_dev/ai-dev-factory-v0.1
    PYTHONPATH=. .venv/bin/pytest -q tests/test_example_full_flow.py
"""
from __future__ import annotations

WORKSPACE = "/Users/rayray/staging_ai_dev/ai-dev-factory-v0.1"
EXPECTED_ROLES = [
    "dev-ray",
    "product-manager",
    "dev-master",
    "test-master",
    "code-reviewer",
    "ci-runner",
]


def test_ai_dev_factory_full_lifecycle_example(client):
    # ── 1. 建项目（真实 workspace_root；repo 字段可空）────────────────────
    project = client.post(
        "/api/projects",
        json={
            "name": "AI Dev Factory（示例）",
            "slug": "ai-dev-factory-example",
            "workspace_root": WORKSPACE,
            "repo_owner": "RayRayAnAn",
            "repo_name": "ai-dev-factory",
            "default_branch": "main",
        },
    )
    assert project.status_code == 201
    project_id = project.json()["id"]

    # ── 2. 立项/需求文档：先审批当前版本，才能 published ─────────────────
    doc = client.post(
        "/api/docs",
        json={
            "project_id": project_id,
            "stage": "00",
            "title": "AI Dev Factory 立项文档",
            "owner": "dev-ray",
            "content_md": "# AI Dev Factory\n目标：Agent 开发闭环控制面。",
        },
    ).json()
    assert doc["status"] == "draft" and doc["version"] == 1

    early_publish = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert early_publish.status_code == 409
    assert early_publish.json()["code"] == "doc_approval_required"

    approve = client.post(
        f"/api/docs/{doc['id']}/approve",
        json={"reviewer_name": "owner-ray", "decision": "approved"},
    )
    assert approve.status_code == 201

    publish = client.patch(f"/api/docs/{doc['id']}/status", json={"status": "published"})
    assert publish.status_code == 200
    assert publish.json()["version"] == doc["version"] + 1

    # ── 3. Feature：默认待审查，先生成六角色计划草稿（不派发）──────────────
    feature = client.post(
        "/api/features",
        json={"project_id": project_id, "title": "六角色闭环示例", "module": "factory", "priority": "M"},
    ).json()
    assert feature["status"] == "待审查"

    plan = client.post(f"/api/features/{feature['id']}/plan", json={})
    assert plan.status_code == 201
    body = plan.json()
    assert [item["role_code"] for item in body["items"]] == EXPECTED_ROLES
    assert body["task_count"] == 6
    gates = {g["code"]: g["state"] for g in body["human_gates"]}
    assert gates == {"H1": "pending", "H2": "pending"}
    assert body["dispatch"]["state"] == "not_dispatched"
    assert all("task_id" not in item for item in body["items"])

    # ── 4. H1/H2：填人工确认者记录闸门；批准后仍不派发 ──────────────────────
    h1 = client.post(f"/api/features/{feature['id']}/plan/H1", json={"reviewer_name": "owner-ray"})
    assert h1.status_code == 200
    h2 = client.post(f"/api/features/{feature['id']}/plan/H2", json={"reviewer_name": "review-master"})
    assert h2.status_code == 200
    latest = client.get(f"/api/features/{feature['id']}/plan").json()
    gates = {g["code"]: g["state"] for g in latest["human_gates"]}
    assert gates == {"H1": "approved_by_human", "H2": "approved_by_human"}
    assert latest["dispatch"]["state"] == "not_dispatched"
    assert all("task_id" not in item for item in latest["items"])

    # ── 5. 评审：待审查→待派发；dispatch 只登记请求（honest off）──────────
    review = client.post(f"/api/features/{feature['id']}/review", json={"reviewer_name": "product-manager"})
    assert review.status_code == 200
    reviewed = review.json()
    assert reviewed["feature"]["status"] == "待派发"
    assert reviewed["feature"]["reviewed_by"] == "product-manager"

    dispatch = client.post(f"/api/features/{feature['id']}/dispatch")
    assert dispatch.status_code == 200
    dispatched = dispatch.json()
    assert dispatched["dispatch"]["state"] == "not_dispatched"
    assert dispatched["status"] == "not_dispatched"

    history = client.get(f"/api/features/{feature['id']}/history").json()
    actions = {row["action"] for row in history["items"]}
    assert {"reviewed", "dispatch_requested"} <= actions

    # ── 6. 证据台账：五要素齐全才 complete；缺一项则 incomplete ────────────
    artifact = client.post(
        "/api/task-artifacts",
        json={
            "task_id": f"t_demo_feature_{feature['id']}",
            "project_id": project_id,
            "commit_sha": "demo0001",
            "diff_path": f"artifacts/feature-{feature['id']}.diff",
            "test_log": "pytest -q: example passed",
            "pipeline_url": "https://github.com/RayRayAnAn/ai-dev-factory/actions/runs/demo",
            "coverage": 87.48,
        },
    )
    assert artifact.status_code == 201
    evidence = artifact.json()
    assert evidence["evidence_status"] == "complete"
    assert evidence["missing_evidence"] == []

    partial = client.post(
        "/api/task-artifacts",
        json={"task_id": f"t_demo_partial_{feature['id']}", "project_id": project_id, "commit_sha": "demo0002"},
    ).json()
    assert partial["evidence_status"] == "incomplete"
    assert sorted(partial["missing_evidence"]) == ["coverage", "diff_path", "pipeline_url", "test_log"]

    # ── 7. 真实执行边界：控制面不写 Kanban；Hermes board 仍是主事实源 ───────
    #     下一步应到 Hermes Projects+Kanban 建 T1–T7，再让 /#/board 只读投影。
