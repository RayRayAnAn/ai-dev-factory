import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config


ROOT = Path(__file__).resolve().parents[1]
HEAD_REVISION = "c3d1f2a4b5e6"


def test_baseline_upgrade_and_downgrade(tmp_path, monkeypatch):
    db_path = tmp_path / "migration.db"
    monkeypatch.setenv("APP_DB_PATH", str(db_path))
    monkeypatch.delenv("APP_DATABASE_URL", raising=False)
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")

    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        }
        revision = conn.execute("select version_num from alembic_version").fetchone()[0]

    assert revision == HEAD_REVISION
    expected = {
        "agentprofile",
        "auditlog",
        "account",
        "accountsession",
        "docapproval",
        "document",
        "docversion",
        "executionevent",
        "executionsession",
        "feature",
        "featurehistory",
        "featureplangatedecision",
        "featuretaskdraft",
        "githubdelivery",
        "jobqueue",
        "kanbantasklink",
        "modelprofile",
        "notificationsub",
        "project",
        "projectchatmessage",
        "gitoperation",
        "projectaccess",
        "projectmember",
        "projectupload",
        "roletemplate",
        "taskartifact",
        "vaultsecret",
    }
    assert tables == expected | {"alembic_version"}

    command.downgrade(config, "base")
    with sqlite3.connect(db_path) as conn:
        remaining = {
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        }
    assert remaining == {"alembic_version"}
