import os

TEST_DB_PATH = "/tmp/ai_dev_factory_v01_test.db"
os.environ["APP_DB_PATH"] = TEST_DB_PATH
os.environ["APP_PORT"] = "8010"

# Tests must always run on the isolated SQLite fixture DB, never a live
# PostgreSQL database even if APP_DATABASE_URL is exported in the shell.
_pg_url_for_integration_test = os.environ.pop("APP_DATABASE_URL", None)
if _pg_url_for_integration_test:
    os.environ["AI_DEV_PG_TEST_URL"] = _pg_url_for_integration_test

# Auth/model/terminal runtime env must not leak into the isolated test suite.
for _key in ("APP_AUTH_MODE", "APP_API_TOKEN", "APP_AUTH_ROLE", "MODEL_API_KEY", "TERMINAL_ENABLED", "APP_VAULT_KEY"):
    os.environ.pop(_key, None)

import pytest
from fastapi.testclient import TestClient

from app.db import engine, init_db
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    from sqlmodel import SQLModel

    # Account-owned test projects must never write docs into the real user home.
    os.environ["PROJECT_DOCS_BASE_ROOT"] = "/tmp/ai-dev-factory-test-docs"
    SQLModel.metadata.drop_all(engine)
    init_db()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def project(client):
    response = client.post(
        "/api/projects",
        json={
            "name": "AI Dev Factory",
            "slug": f"ai-dev-factory-test-{os.getpid()}",
            "workspace_root": "/tmp/ai-dev-factory-test",
        },
    )
    assert response.status_code == 201
    return response.json()
