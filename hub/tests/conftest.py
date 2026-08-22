"""Shared fixtures. Integration tests talk to local Postgres on :5433."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from cryptography.fernet import Fernet

# Isolate tests from the developer's .env secrets.
os.environ["TRAINHARD_JWT_SECRET"] = "test-jwt-secret-please-do-not-use-in-prod-32"
os.environ["TRAINHARD_SECRET_KEY"] = Fernet.generate_key().decode()
os.environ["TRAINHARD_DB_URL"] = os.environ.get(
    "TRAINHARD_TEST_DB_URL",
    "postgresql+psycopg://postgres@localhost:5433/trainhard_test",
)

from trainhard.common.config import Settings  # noqa: E402
from trainhard.infrastructure.database.session import (  # noqa: E402
    init_schema,
    reset_engine,
)
from trainhard.interfaces.http.app import create_app  # noqa: E402

TEST_DB_URL = os.environ["TRAINHARD_DB_URL"]
ADMIN_URL = "postgresql+psycopg://postgres@localhost:5433/postgres"


def _ensure_test_database() -> None:
    engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    db_name = TEST_DB_URL.rsplit("/", 1)[-1]
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"),
            {"n": db_name},
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    engine.dispose()


@pytest.fixture(scope="session")
def test_config() -> Settings:
    return Settings(
        db_url=TEST_DB_URL,
        data_dir=Settings.load().data_dir,
        jwt_secret=os.environ["TRAINHARD_JWT_SECRET"],
        jwt_expire_min=30,
        jwt_algorithm="HS256",
        secret_key=os.environ["TRAINHARD_SECRET_KEY"],
    )


@pytest.fixture(scope="session")
def engine(test_config: Settings) -> Iterator[Engine]:
    try:
        _ensure_test_database()
    except Exception as exc:
        pytest.skip(f"Postgres not available: {exc}")
    os.environ["TRAINHARD_DB_URL"] = test_config.db_url
    reset_engine()
    try:
        init_schema()
    except Exception as exc:
        pytest.skip(f"Could not migrate test DB: {exc}")
    from trainhard.infrastructure.database.session import get_engine

    eng = get_engine(test_config)
    yield eng
    reset_engine()


@pytest.fixture()
def session(engine: Engine) -> Iterator:
    from trainhard.infrastructure.database.session import session_scope

    with session_scope() as sess:
        yield sess


@pytest.fixture()
def client(engine: Engine) -> Iterator[TestClient]:
    _ = engine
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def registered_user(client: TestClient) -> dict[str, str]:
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    password = "password12"
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "role": "both"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"email": email, "password": password, "token": token}


@pytest.fixture()
def fake_tp(monkeypatch: pytest.MonkeyPatch) -> type:
    from .infrastructure.fakes import FakeTPClient

    monkeypatch.setattr(
        "trainhard.interfaces.http.routers.users.TPClient", FakeTPClient
    )
    monkeypatch.setattr("trainhard.domain.ingest.sync.TPClient", FakeTPClient)
    return FakeTPClient
