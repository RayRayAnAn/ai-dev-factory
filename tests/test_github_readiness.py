from pathlib import Path

import app.routers.github as github_router


def test_repo_readiness_local_skeleton(client):
    response = client.get("/api/github/repo-readiness")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "repo_ready_not_pushed"
    assert body["workflow_exists"] is True
    assert sorted(body["jobs"]) == ["backend-tests", "docs-build", "frontend-build", "secret-scan"]
    assert body["ruleset_exists"] is True
    assert sorted(body["required_status_checks"]) == [
        "backend-tests",
        "docs-build",
        "frontend-build",
        "secret-scan",
    ]
    assert body["required_checks_match"] is True
    assert body["remote_configured"] is False
    assert body["remote_names"] == []
    assert body["head_commit"]
    assert body["actions_green"] is False


def test_repo_readiness_missing_skeleton(client, monkeypatch, tmp_path):
    monkeypatch.setattr(github_router, "REPO_ROOT", Path(tmp_path))
    response = client.get("/api/github/repo-readiness")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "repo_skeleton_missing"
    assert body["workflow_exists"] is False
    assert body["ruleset_exists"] is False
    assert body["actions_green"] is False


def test_repo_readiness_invalid_or_mismatch(client, monkeypatch, tmp_path):
    root = Path(tmp_path)
    github_dir = root / ".github"
    (github_dir / "workflows").mkdir(parents=True)
    (github_dir / "rulesets").mkdir(parents=True)
    (github_dir / "workflows" / "ci.yml").write_text(
        "name: CI\njobs:\n  backend-tests:\n    runs-on: ubuntu-latest\n",
        encoding="utf-8",
    )
    ruleset = {
        "name": "main-protection",
        "target": "branch",
        "enforcement": "active",
        "rules": [
            {
                "type": "required_status_checks",
                "parameters": {"required_status_checks": [{"context": "secret-scan"}]},
            }
        ],
    }
    (github_dir / "rulesets" / "main-protection.json").write_text(__import__("json").dumps(ruleset), encoding="utf-8")
    monkeypatch.setattr(github_router, "REPO_ROOT", root)

    response = client.get("/api/github/repo-readiness")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "repo_skeleton_invalid"
    assert body["required_checks_match"] is False
    assert body["actions_green"] is False

    (github_dir / "workflows" / "ci.yml").write_text("jobs: [invalid", encoding="utf-8")
    invalid = client.get("/api/github/repo-readiness").json()
    assert invalid["status"] == "repo_skeleton_invalid"
    assert invalid["actions_green"] is False
