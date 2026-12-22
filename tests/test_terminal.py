from __future__ import annotations

import subprocess


def test_terminal_config_default_disabled(client, monkeypatch):
    monkeypatch.delenv("TERMINAL_ENABLED", raising=False)
    body = client.get("/api/workspace/terminal/config").json()
    assert body["enabled"] is False
    assert body["allowlist"] == ["pwd", "ls", "git_status", "git_log", "git_diff"]
    assert body["reason_if_disabled"]


def test_terminal_config_enabled_flag(client, monkeypatch):
    monkeypatch.setenv("TERMINAL_ENABLED", "true")
    body = client.get("/api/workspace/terminal/config").json()
    assert body["enabled"] is True
    assert body["reason_if_disabled"] is None


def test_terminal_allowlist_rejects_shell(client, monkeypatch):
    from app.routers.terminal import execute_read_only

    result = execute_read_only(__import__("pathlib").Path("/tmp"), "rm -rf /")
    assert result["status"] == "denied"


def test_terminal_ls_hides_env_and_secrets(client, tmp_path):
    from app.routers.terminal import execute_read_only

    (tmp_path / "README.md").write_text("demo", encoding="utf-8")
    (tmp_path / ".env").write_text("TOKEN=[REDACTED]", encoding="utf-8")
    (tmp_path / "secrets").mkdir()
    result = execute_read_only(tmp_path, "ls", "")
    assert result["status"] == "ok"
    names = result["output"].splitlines()
    assert "README.md" in names
    assert ".env" not in names
    assert "secrets/" not in names


def test_terminal_git_read_only_on_repo(client, tmp_path):
    from app.routers.terminal import execute_read_only

    subprocess.run(["git", "init"], cwd=tmp_path, check=True)
    (tmp_path / "README.md").write_text("demo", encoding="utf-8")
    status = execute_read_only(tmp_path, "git_status")
    assert status["status"] == "ok"
    assert "##" in status["output"]
