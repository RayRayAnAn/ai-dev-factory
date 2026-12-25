"""PostgreSQL baseline migration integration test (real DB, not fabricated).

Skips unless APP_DATABASE_URL points at PostgreSQL. Creates a throwaway
database via psycopg, runs Alembic upgrade/downgrade on it, then drops it.
"""
import os
import uuid

from alembic import command
from alembic.config import Config
from pathlib import Path

import pytest
from sqlalchemy.engine.url import make_url

ROOT = Path(__file__).resolve().parents[1]
HEAD_REVISION = "c3d1f2a4b5e6"
PG_URL_RAW = (
    os.getenv("AI_DEV_PG_TEST_URL") or os.getenv("APP_DATABASE_URL") or ""
).strip()

pytestmark = pytest.mark.skipif(
    not PG_URL_RAW.startswith("postgresql"),
    reason="APP_DATABASE_URL PostgreSQL not provided",
)

EXPECTED_TABLES = {
    "agentprofile", "auditlog", "account", "accountsession", "docapproval", "document", "docversion",
    "executionevent", "executionsession", "feature", "featurehistory",
    "featureplangatedecision", "featuretaskdraft", "githubdelivery", "jobqueue",
    "kanbantasklink", "modelprofile", "notificationsub", "project", "projectchatmessage",
    "gitoperation", "projectaccess", "projectmember", "projectupload",
    "roletemplate", "taskartifact", "vaultsecret",
}


def _pg_conn(url_obj):
    import psycopg

    plain = url_obj.set(drivername="postgresql")
    return psycopg.connect(plain.render_as_string(hide_password=False), autocommit=True)


def test_postgres_baseline_upgrade_and_downgrade(monkeypatch):
    import psycopg

    base = make_url(PG_URL_RAW)
    temp_name = f"migtest_{uuid.uuid4().hex[:12]}"
    admin_url = base.set(database=base.database)

    with _pg_conn(admin_url) as admin:
        admin.execute(f'CREATE DATABASE "{temp_name}"')

    temp_url = base.set(database=temp_name)
    monkeypatch.setenv("APP_DATABASE_URL", temp_url.render_as_string(hide_password=False))
    config = Config(str(ROOT / "alembic.ini"))

    try:
        command.upgrade(config, "head")
        with _pg_conn(temp_url) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "select tablename from pg_tables where schemaname='public'"
                ).fetchall()
            }
            revision = conn.execute(
                "select version_num from alembic_version"
            ).fetchone()[0]
        assert revision == HEAD_REVISION
        assert tables == EXPECTED_TABLES | {"alembic_version"}

        command.downgrade(config, "base")
        with _pg_conn(temp_url) as conn:
            remaining = {
                row[0]
                for row in conn.execute(
                    "select tablename from pg_tables where schemaname='public'"
                ).fetchall()
            }
        assert remaining == {"alembic_version"}
    finally:
        with _pg_conn(admin_url) as admin:
            # terminate lingering connections before drop
            admin.execute(
                "select pg_terminate_backend(pid) from pg_stat_activity "
                f"where datname = '{temp_name}' and pid <> pg_backend_pid()"
            )
            admin.execute(f'DROP DATABASE IF EXISTS "{temp_name}"')
