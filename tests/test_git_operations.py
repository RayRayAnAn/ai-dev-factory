def test_git_operation_records_no_git_and_lists(client, project):
    pid = project["id"]
    response = client.post(
        f"/api/workspace/git-operation?project_id={pid}",
        json={"action": "fetch", "branch": project.get("default_branch") or "main"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] in {"no_git", "failed"}, body
    assert isinstance(body.get("record_id"), int)

    history = client.get(f"/api/workspace/git-operations?project_id={pid}&limit=20")
    assert history.status_code == 200, history.text
    payload = history.json()
    assert payload["count"] >= 1
    row = next(item for item in payload["items"] if item["id"] == body["record_id"])
    assert row["action"] == "fetch"
    assert row["result_status"] == body["status"]
