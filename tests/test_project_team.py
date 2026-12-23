def test_project_team_leader_and_single_leader(client, project):
    pid = project["id"]
    commander = client.post(
        f"/api/projects/{pid}/agents",
        json={"code": "leader-commander", "template_code": "commander", "role_code": "commander", "leader_flag": True},
    )
    assert commander.status_code == 201, commander.text
    item = commander.json()["item"]
    assert item["leader_flag"] is True
    assert commander.json()["spawn_supported"] is False

    dev = client.post(
        f"/api/projects/{pid}/agents",
        json={"code": "team-dev-master", "template_code": "dev-master", "role_code": "dev-master"},
    )
    assert dev.status_code == 201, dev.text

    second_leader = client.post(
        f"/api/projects/{pid}/agents",
        json={"code": "team-leader-two", "template_code": "commander", "role_code": "commander", "leader_flag": True},
    )
    assert second_leader.status_code == 409

    unknown_role = client.post(
        f"/api/projects/{pid}/agents",
        json={"code": "team-unknown", "role_code": "java-god"},
    )
    assert unknown_role.status_code == 422

    team = client.get(f"/api/projects/{pid}/team")
    assert team.status_code == 200, team.text
    body = team.json()
    assert body["member_count"] == 2
    assert body["leader_code"] == "leader-commander"
    assert body["spawn_supported"] is False

    agents = client.get(f"/api/projects/{pid}/agents")
    assert agents.status_code == 200
    assert agents.json()["count"] == 2


def test_team_patch_rejects_second_leader(client, project):
    pid = project["id"]
    client.post(f"/api/projects/{pid}/agents", json={"code": "leader-a", "role_code": "commander", "leader_flag": True})
    other = client.post(f"/api/projects/{pid}/agents", json={"code": "role-b", "role_code": "dev-ray"})
    agent_id = other.json()["item"]["id"]
    patch = client.patch(
        f"/api/projects/{pid}/agents/{agent_id}",
        json={"leader_flag": True},
    )
    assert patch.status_code == 409
