from pathlib import Path


def _make_project(client, tmp_path: Path) -> int:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    response = client.post(
        "/api/projects",
        json={
            "name": "Workspace Write Fixture",
            "slug": f"ws-write-{tmp_path.name}",
            "workspace_root": str(workspace),
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_file_save_creates_and_reads(client, tmp_path):
    project_id = _make_project(client, tmp_path)
    save = client.post(
        f"/api/workspace/file-save?project_id={project_id}",
        json={"path": "docs/hello.md", "content": "# hello\n"},
    )
    assert save.status_code == 200, save.text
    body = save.json()
    assert body["status"] == "saved"
    assert body["size"] == len("# hello\n")
    read = client.get(f"/api/workspace/file?project_id={project_id}&path=docs/hello.md")
    assert read.status_code == 200
    assert read.json()["content"] == "# hello\n"


def test_file_save_rejects_traversal_and_sensitive(client, tmp_path):
    project_id = _make_project(client, tmp_path)
    traversal = client.post(
        f"/api/workspace/file-save?project_id={project_id}",
        json={"path": "../outside.md", "content": "x"},
    )
    assert traversal.status_code == 403
    sensitive = client.post(
        f"/api/workspace/file-save?project_id={project_id}",
        json={"path": ".env", "content": "SECRET=x"},
    )
    assert sensitive.status_code == 403


def test_file_rename_copy_delete(client, tmp_path):
    project_id = _make_project(client, tmp_path)
    (tmp_path / "ws" / "a.md").write_text("alpha", encoding="utf-8")
    rename = client.post(
        f"/api/workspace/file-rename?project_id={project_id}",
        json={"path": "a.md", "new_path": "b.md"},
    )
    assert rename.status_code == 200, rename.text
    assert (tmp_path / "ws" / "b.md").exists()
    copy = client.post(
        f"/api/workspace/file-copy?project_id={project_id}",
        json={"path": "b.md", "new_path": "c.md"},
    )
    assert copy.status_code == 200, copy.text
    delete = client.post(
        f"/api/workspace/file-delete?project_id={project_id}",
        json={"path": "c.md"},
    )
    assert delete.status_code == 200, delete.text
    assert not (tmp_path / "ws" / "c.md").exists()
