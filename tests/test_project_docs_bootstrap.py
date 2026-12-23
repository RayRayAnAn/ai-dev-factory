from pathlib import Path


def _project(client, tmp_path: Path) -> int:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    response = client.post(
        "/api/projects",
        json={"name": "Docs Bootstrap Fixture", "slug": f"docs-boot-{tmp_path.name}", "workspace_root": str(workspace)},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_bootstrap_docs_copies_lifecycle_templates(client, tmp_path):
    project_id = _project(client, tmp_path)
    first = client.post(f"/api/projects/{project_id}/bootstrap-docs")
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "bootstrapped"
    assert body["copied_files"] == 38
    docs = tmp_path / "ws" / "docs"
    assert (docs / "00立项阶段" / "README.md").exists()
    second = client.post(f"/api/projects/{project_id}/bootstrap-docs")
    assert second.json()["status"] == "already_present"
    assert second.json()["copied_files"] == 0
    assert second.json()["skipped_existing"] == 38


def test_docs_tree_groups_and_honest_missing(client, tmp_path):
    project_id = _project(client, tmp_path)
    missing = client.get(f"/api/projects/{project_id}/docs-tree")
    assert missing.status_code == 200
    assert missing.json()["status"] == "docs_missing"
    client.post(f"/api/projects/{project_id}/bootstrap-docs")
    tree = client.get(f"/api/projects/{project_id}/docs-tree")
    assert tree.status_code == 200, tree.text
    body = tree.json()
    assert body["status"] == "ok"
    assert body["file_count"] == 38
    stages = [group["stage_dir"] for group in body["groups"]]
    assert "00立项阶段" in stages
    assert "08经验总结" in stages
