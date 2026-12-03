import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure the test database before importing any application module.
ROOT = Path(tempfile.mkdtemp(prefix="complyiq-tests-"))
os.environ.update(
    PVR_DATA_DIR=str(ROOT),
    APP_ENV="test",
    DATABASE_URL="sqlite:///" + (ROOT / "tests.db").as_posix(),
    LOCAL_STORAGE_PATH=str(ROOT / "documents"),
    LLM_PROVIDER="mock",
    STORAGE_PROVIDER="local",
    DOCUMENT_PROCESSOR_PROVIDER="local",
)
from alembic.config import Config

from alembic import command
from app import db as m
from app.main import app
from app.seed import seed


@pytest.fixture(scope="session")
def repository():
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    with m.DB() as db:
        seed(db, "Synthetic-test-login")
    return ROOT


@pytest.fixture
def client(repository):
    with TestClient(app) as session:
        yield session


def signin(session, username):
    from app.auth import attempts

    attempts.clear()
    assert (
        session.post(
            "/api/v1/auth/login", json={"username": username, "password": "Synthetic-test-login"}
        ).status_code
        == 200
    )
