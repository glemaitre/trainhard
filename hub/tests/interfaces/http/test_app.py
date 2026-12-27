from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from starlette.types import Message, Receive, Scope, Send
from trainhard_hub.common.config import (
    DevelopmentDefaultsError,
    Settings,
    reset_settings_cache,
)
from trainhard_hub.infrastructure.database.migrations.unfinished import EmptyUpgradeError
from trainhard_hub.infrastructure.database.session import (
    SchemaRevisionError,
    get_engine,
    init_schema,
    reset_engine,
)
from trainhard_hub.interfaces.http import app as http_app

from ...conftest import PRODUCTION_OVERRIDES  # noqa: TID252

_REPO_ROOT = Path(__file__).resolve().parents[4]


def _migration_config() -> Config:
    return Config(str(_REPO_ROOT / "alembic.ini"), attributes={"configure_logger": False})


def _head_revision() -> str:
    head = ScriptDirectory.from_config(_migration_config()).get_current_head()
    assert head is not None
    return head


def _current_revision() -> str | None:
    with get_engine().connect() as connection:
        return connection.scalar(text("SELECT version_num FROM alembic_version"))


def _use_database(monkeypatch: pytest.MonkeyPatch, name: str, env: str) -> Settings:
    monkeypatch.setenv("TRAINHARD__DB__NAME", name)
    monkeypatch.setenv("TRAINHARD__ENV", env)
    if env not in {"local", "test"}:
        for key, value in PRODUCTION_OVERRIDES.items():
            monkeypatch.setenv(key, value)
    reset_settings_cache()
    reset_engine()
    return Settings.load()


def _revision_message(current: str | None, head: str) -> str:
    return (
        f"database is at revision {current or '<none>'} but the code expects {head}; "
        'run "trainhard db init" to migrate the database'
    )


@pytest.fixture()
def temporary_database(test_config: Settings, engine: Engine) -> Iterator[str]:
    _ = engine
    name = f"revision_check_{uuid.uuid4().hex}"
    admin = create_engine(
        make_url(test_config.db_url).set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield name
    finally:
        reset_engine()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def test_production_refuses_development_defaults_before_database_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in PRODUCTION_OVERRIDES:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("TRAINHARD__ENV", "production")

    def fail_database_access() -> None:
        raise AssertionError("startup accessed the database before validating settings")

    monkeypatch.setattr(http_app, "check_schema_revision", fail_database_access)
    monkeypatch.setattr(http_app, "get_engine", fail_database_access)
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "lifespan.startup"}

    async def send(message: Message) -> None:
        sent.append(message)

    with pytest.raises(DevelopmentDefaultsError) as caught:
        asyncio.run(http_app.create_app()({"type": "lifespan", "state": {}}, receive, send))

    assert sent == [{"type": "lifespan.startup.failed", "message": str(caught.value)}]


def test_production_starts_at_head(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()
    _use_database(monkeypatch, temporary_database, "production")

    with TestClient(http_app.create_app()) as client:
        assert client.get("/openapi.json").status_code == 200


def test_production_refuses_one_revision_behind_without_migrating(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()
    command.downgrade(_migration_config(), "-1")
    behind = _current_revision()
    assert behind is not None
    _use_database(monkeypatch, temporary_database, "production")

    with pytest.raises(SchemaRevisionError) as caught, TestClient(http_app.create_app()):
        pass

    assert str(caught.value) == _revision_message(behind, _head_revision())
    assert _current_revision() == behind


@pytest.mark.parametrize("env", ["production", "staging"])
def test_strict_env_refuses_empty_database_without_creating_tables(
    env: str, temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, env)
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "lifespan.startup"}

    async def send(message: Message) -> None:
        sent.append(message)

    with pytest.raises(SchemaRevisionError):
        asyncio.run(http_app.create_app()({"type": "lifespan", "state": {}}, receive, send))

    assert sent == [
        {
            "type": "lifespan.startup.failed",
            "message": _revision_message(None, _head_revision()),
        }
    ]
    with get_engine().connect() as connection:
        tables = connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).all()
    assert tables == []


def test_local_startup_still_migrates_one_revision_behind(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()
    command.downgrade(_migration_config(), "-1")
    assert _current_revision() != _head_revision()
    _use_database(monkeypatch, temporary_database, "local")

    with TestClient(http_app.create_app()):
        pass

    assert _current_revision() == _head_revision()


@pytest.mark.parametrize("env", ["local", "test"])
def test_development_startup_keeps_empty_upgrade_warning(
    env: str,
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = engine
    monkeypatch.setenv("TRAINHARD__ENV", env)
    reset_settings_cache()

    def fail_upgrade() -> None:
        raise EmptyUpgradeError(["stub"])

    def fail_revision_check() -> None:
        raise AssertionError("development startup must not check the revision")

    monkeypatch.setattr(http_app, "init_schema", fail_upgrade)
    monkeypatch.setattr(http_app, "check_schema_revision", fail_revision_check)
    with (
        caplog.at_level(logging.WARNING, logger=http_app.log.name),
        TestClient(http_app.create_app()) as client,
    ):
        assert client.get("/openapi.json").status_code == 200

    assert "Unfinished migration(s) stub" in caplog.text
    assert "The API is starting without applying it." in caplog.text


def test_lifespan_unexpected_failure_keeps_original_message() -> None:
    async def run() -> list[Message]:
        messages: list[Message] = []

        async def downstream(_scope: Scope, _receive: Receive, send: Send) -> None:
            try:
                raise ValueError("unexpected")
            except ValueError:
                await send({"type": "lifespan.startup.failed", "message": "Traceback: original"})
                raise

        async def receive() -> Message:
            return {"type": "lifespan.startup"}

        async def send(message: Message) -> None:
            messages.append(message)

        middleware = http_app._StartupErrorMiddleware(downstream)
        with pytest.raises(ValueError, match="unexpected"):
            await middleware({"type": "lifespan"}, receive, send)
        return messages

    assert asyncio.run(run()) == [
        {"type": "lifespan.startup.failed", "message": "Traceback: original"}
    ]


def test_users_profile_migration_downgrades_and_upgrades(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()
    profile_columns = {"first_name", "last_name", "email_verified"}

    def user_columns() -> set[str]:
        with get_engine().connect() as connection:
            return set(
                connection.scalars(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'users'"
                    )
                ).all()
            )

    assert profile_columns <= user_columns()

    command.downgrade(_migration_config(), "66d23314dc47")
    assert profile_columns.isdisjoint(user_columns())

    command.upgrade(_migration_config(), "head")
    assert profile_columns <= user_columns()


def test_invitations_consent_migration_downgrades_and_upgrades(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime, timedelta

    from trainhard_hub.infrastructure.database.models import Athlete, Invitation, User
    from trainhard_hub.infrastructure.database.session import session_scope

    _use_database(monkeypatch, temporary_database, "test")
    init_schema()

    def columns(table: str) -> dict[str, str]:
        with get_engine().connect() as connection:
            rows = connection.execute(
                text(
                    "SELECT column_name, is_nullable FROM information_schema.columns "
                    "WHERE table_name = :table"
                ),
                {"table": table},
            ).all()
            return {name: nullable for name, nullable in rows}

    assert columns("invitations")["declined_at"] == "YES"
    assert columns("invitations")["athlete_id"] == "YES"
    assert "invitation_token_hash" not in columns("auth_oauth_states")

    inviter_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    request_id = uuid.uuid4()
    claim_id = uuid.uuid4()
    expires_at = datetime.now(UTC) + timedelta(days=1)
    with session_scope() as session:
        session.add(User(id=inviter_id, email=f"migration-{inviter_id.hex[:8]}@example.com"))
        session.flush()
        session.add(Athlete(id=workspace_id))
        session.flush()
        session.add(
            Invitation(
                id=request_id,
                token_hash=uuid.uuid4().hex,
                kind="coach_invites_athlete",
                inviter_user_id=inviter_id,
                athlete_id=None,
                expires_at=expires_at,
            )
        )
        session.add(
            Invitation(
                id=claim_id,
                token_hash=uuid.uuid4().hex,
                kind="coach_invites_athlete",
                inviter_user_id=inviter_id,
                athlete_id=workspace_id,
                expires_at=expires_at,
            )
        )

    command.downgrade(_migration_config(), "4a0f508fb7e3")
    assert "declined_at" not in columns("invitations")
    assert columns("invitations")["athlete_id"] == "NO"
    assert "invitation_token_hash" in columns("auth_oauth_states")
    with get_engine().connect() as connection:
        remaining = {
            str(row) for row in connection.scalars(text("SELECT id FROM invitations")).all()
        }
    assert str(request_id) not in remaining
    assert str(claim_id) in remaining

    command.upgrade(_migration_config(), "head")
    assert columns("invitations")["declined_at"] == "YES"
    assert columns("invitations")["athlete_id"] == "YES"
    assert "invitation_token_hash" not in columns("auth_oauth_states")
