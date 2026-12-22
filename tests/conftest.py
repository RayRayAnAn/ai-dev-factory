import os

TEST_DB_PATH = "/tmp/ai_dev_factory_v01_test.db"
os.environ["APP_DB_PATH"] = TEST_DB_PATH
os.environ["APP_PORT"] = "8010"

import pytest
from fastapi.testclient import TestClient

from app.db import engine, init_db
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    from sqlmodel import SQLModel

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
