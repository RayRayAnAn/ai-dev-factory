from pathlib import Path

import yaml


def test_cron_plan_unavailable(client, project):
    root = Path(project["workspace_root"])
    root.mkdir(parents=True, exist_ok=True)
    plan = root / ".cronjobs.yaml"
    if plan.exists():
        plan.unlink()
    response = client.get(f"/api/cron/plan?project_id={project['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cron_plan_unavailable"
    assert body["count"] == 0
    assert body["runner_enabled"] is False


def test_cron_plan_ok(client, project):
    root = Path(project["workspace_root"])
    root.mkdir(parents=True, exist_ok=True)
    data = {
        "version": 1,
        "jobs": [
            {"name": "daily-verify", "schedule": "0 9 * * *", "command": "make verify-all"},
            {"name": "weekly-docs", "schedule": "0 18 * * 5", "command": "make build-docs", "enabled": False},
        ],
    }
    (root / ".cronjobs.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    response = client.get(f"/api/cron/plan?project_id={project['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["count"] == 2
    assert body["jobs"][0]["name"] == "daily-verify"
    assert body["jobs"][1]["enabled"] is False


def test_cron_plan_invalid_schema(client, project):
    root = Path(project["workspace_root"])
    root.mkdir(parents=True, exist_ok=True)
    (root / ".cronjobs.yaml").write_text("version: 1\njobs: not-a-list\n", encoding="utf-8")
    response = client.get(f"/api/cron/plan?project_id={project['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cron_plan_invalid"
    assert body["count"] == 0
