from __future__ import annotations

import subprocess
from pathlib import Path


def _git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_remote_branches_from_real_local_bare_repo(client, tmp_path):
    reg = client.post("/api/accounts/register",
                      json={"username": "branch-owner", "password": "branch-pass-1", "nickname": "Branch Owner"})
    assert reg.status_code == 201, reg.text
    source = tmp_path / "source"
    source.mkdir()
    _git(source, "init", "--initial-branch=main")
    _git(source, "-c", "user.name=Test User", "-c", "user.email=test@example.com",
         "commit", "--allow-empty", "-m", "initial")
    _git(source, "branch", "dev-review")
    remote = tmp_path / "remote.git"
    _git(tmp_path, "clone", "--bare", str(source), str(remote))

    response = client.get("/api/git/branches",
                          params={"remote_url": f"file://{remote}"})
    assert response.status_code == 200, response.text
    body = response.json()
    names = {item["name"] for item in body["items"]}
    assert {"main", "dev-review"} <= names
    assert body["status"] == "ok" and body["count"] >= 2


def test_remote_branches_auth_and_sanitize(client):
    anonymous = client.get("/api/git/branches", params={"remote_url": "file:///tmp/x.git"})
    assert anonymous.status_code == 401

    reg = client.post("/api/accounts/register",
                      json={"username": "branch-owner-two", "password": "branch-pass-2", "nickname": "Branch Owner Two"})
    assert reg.status_code == 201, reg.text
    embedded_password = client.get("/api/git/branches",
                                    params={"remote_url": "https://user:secret@example.com/repo.git"})
    assert embedded_password.status_code == 422
