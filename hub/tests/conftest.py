"""Shared fixtures. Integration tests talk to Postgres on :5435."""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

PRODUCTION_OVERRIDES = {
    "TRAINHARD__IDP__CLIENT_ID": "trainhard-production",
    "TRAINHARD__IDP__CLIENT_SECRET": "production-secret",
    "TRAINHARD__IDP__BASE_URL": "https://idp.example.com/realms/trainhard",
    "TRAINHARD__API_URL": "https://api.example.com",
    "TRAINHARD__UI_URL": "https://ui.example.com",
    "TRAINHARD__COOKIE__SECURE": "true",
}

os.environ["TRAINHARD__ENV"] = "test"
os.environ["TRAINHARD_CONFIG_FILE"] = str(Path(__file__).parent / "_missing_config.toml")
os.environ["TRAINHARD__DB__HOST"] = "localhost"
os.environ["TRAINHARD__DB__PORT"] = "5435"
os.environ["TRAINHARD__DB__USER"] = "postgres"
os.environ["TRAINHARD__DB__PASSWORD"] = os.environ.get("TRAINHARD__DB__PASSWORD", "postgres")
os.environ["TRAINHARD__DB__NAME"] = os.environ.get("TRAINHARD__DB__NAME", "trainhard_test")
os.environ["TRAINHARD__ENCRYPTION__KEY"] = Fernet.generate_key().decode()
os.environ["TRAINHARD__IDP__BASE_URL"] = "http://localhost:9090/realms/trainhard"
os.environ["TRAINHARD__API_URL"] = "http://localhost:8000"
os.environ["TRAINHARD__UI_URL"] = "http://localhost:5173"
os.environ["TRAINHARD__POLAR__CLIENT_ID"] = "test-polar-client"
os.environ["TRAINHARD__POLAR__CLIENT_SECRET"] = "test-polar-secret"
os.environ["TRAINHARD__STORAGE__ENDPOINT_URL"] = "http://localhost:9000"
os.environ["TRAINHARD__STORAGE__REGION"] = "us-east-1"
os.environ["TRAINHARD__STORAGE__BUCKET"] = "trainhard-activity-files-test"
os.environ["TRAINHARD__STORAGE__ACCESS_KEY"] = "trainhard"
os.environ["TRAINHARD__STORAGE__SECRET_KEY"] = "trainhard-dev"

from trainhard_hub.common.config import Settings, reset_settings_cache  # noqa: E402
from trainhard_hub.domain.identity.api_keys import create_api_key  # noqa: E402
from trainhard_hub.domain.identity.service import create_user_with_roles, user_summary  # noqa: E402
from trainhard_hub.infrastructure.database.session import (  # noqa: E402
    init_schema,
    reset_engine,
    session_scope,
)
from trainhard_hub.interfaces.http.app import create_app  # noqa: E402

reset_settings_cache()
TEST_SETTINGS = Settings.load()
TEST_DB_URL = TEST_SETTINGS.db_url
ADMIN_URL = (
    f"postgresql+psycopg://{TEST_SETTINGS.db.user}:{TEST_SETTINGS.db.password.get_secret_value()}"
    f"@{TEST_SETTINGS.db.host}:{TEST_SETTINGS.db.port}/postgres"
)


def _ensure_test_database() -> None:
    engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    db_name = TEST_SETTINGS.db.name
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"),
            {"n": db_name},
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    engine.dispose()


@pytest.fixture(autouse=True)
def _reset_settings() -> Iterator[None]:
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.fixture(scope="session")
def test_config() -> Settings:
    return TEST_SETTINGS


@pytest.fixture(scope="session")
def engine(test_config: Settings) -> Iterator[Engine]:
    try:
        _ensure_test_database()
    except Exception as exc:
        pytest.skip(f"Postgres not available: {exc}")
    reset_engine()
    try:
        init_schema()
    except Exception as exc:
        pytest.skip(f"Could not migrate test DB: {exc}")
    from trainhard_hub.infrastructure.database.session import get_engine

    eng = get_engine(test_config)
    yield eng
    reset_engine()


@pytest.fixture(scope="session")
def s3_bucket(test_config: Settings) -> str:
    import boto3
    from botocore.config import Config

    storage = test_config.storage
    client = boto3.client(
        "s3",
        endpoint_url=storage.endpoint_url,
        region_name=storage.region,
        aws_access_key_id=storage.access_key.get_secret_value(),
        aws_secret_access_key=storage.secret_key.get_secret_value(),
        config=Config(s3={"addressing_style": "path"}),
    )
    try:
        client.list_buckets()
    except Exception as exc:
        pytest.skip(f"S3 endpoint not available: {exc}")
    # A reachable endpoint with a missing bucket is a broken test setup, not a skip.
    client.head_bucket(Bucket=storage.bucket)
    return storage.bucket


@pytest.fixture()
def session(engine: Engine) -> Iterator:
    _ = engine
    with session_scope() as sess:
        yield sess


@pytest.fixture()
def client(engine: Engine) -> Iterator[TestClient]:
    _ = engine
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def make_user(engine: Engine) -> Callable[..., dict[str, str]]:
    _ = engine

    def _make(
        *,
        role: str = "both",
        email: str | None = None,
        provision_workspace: bool = True,
    ) -> dict[str, str]:
        chosen = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
        with session_scope() as sess:
            user = create_user_with_roles(
                sess,
                email=chosen,
                role=role,  # type: ignore[arg-type]
                provision_workspace=provision_workspace,
            )
            summary = user_summary(sess, user)
            _row, cleartext = create_api_key(sess, user, name="test")
            return {
                "email": user.email,
                "token": cleartext,
                "id": str(user.id),
                "owned_athlete_id": str(summary.owned_athlete_id)
                if summary.owned_athlete_id
                else "",
            }

    return _make


@pytest.fixture()
def registered_user(make_user: Callable[..., dict[str, str]]) -> dict[str, str]:
    return make_user(role="both")


@pytest.fixture()
def fake_tp(monkeypatch: pytest.MonkeyPatch) -> type:
    from .infrastructure.fakes import TP_WORKOUT, FakeTPClient

    FakeTPClient.workouts = [dict(TP_WORKOUT)]
    FakeTPClient.details = {}
    FakeTPClient.files = {}
    FakeTPClient.last_instance = None
    monkeypatch.setattr("trainhard_hub.interfaces.http.routers.users.TPClient", FakeTPClient)
    monkeypatch.setattr("trainhard_hub.domain.ingest.sync.TPClient", FakeTPClient)
    return FakeTPClient


@pytest.fixture()
def fake_polar(monkeypatch: pytest.MonkeyPatch) -> type:
    from .infrastructure.fakes import FakePolarClient

    FakePolarClient.last_code = None
    FakePolarClient.registered = []
    FakePolarClient.deregistered = []
    monkeypatch.setattr("trainhard_hub.interfaces.http.routers.polar.PolarClient", FakePolarClient)
    monkeypatch.setattr("trainhard_hub.domain.ingest.polar_sync.PolarClient", FakePolarClient)
    return FakePolarClient
