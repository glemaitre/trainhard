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


def test_tp_connector_migration_downgrades_and_upgrades(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()

    def athlete_columns() -> set[str]:
        with get_engine().connect() as connection:
            return set(
                connection.scalars(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'athletes'"
                    )
                ).all()
            )

    assert "tp_connected_by_user_id" in athlete_columns()
    command.downgrade(_migration_config(), "c328231c5201")
    assert "tp_connected_by_user_id" not in athlete_columns()
    command.upgrade(_migration_config(), "head")
    assert "tp_connected_by_user_id" in athlete_columns()


def test_tp_connector_migration_backfills_and_syncs(
    temporary_database: str,
    monkeypatch: pytest.MonkeyPatch,
    fake_tp: type,
) -> None:
    from datetime import UTC, datetime

    from trainhard_hub.domain.identity.api_keys import create_api_key
    from trainhard_hub.infrastructure.crypto import encrypt
    from trainhard_hub.infrastructure.database.models import User
    from trainhard_hub.infrastructure.database.session import session_scope

    _use_database(monkeypatch, temporary_database, "test")
    command.upgrade(_migration_config(), "c328231c5201")
    settings = Settings.load()
    coach_recent = uuid.uuid4()
    coach_old = uuid.uuid4()
    coach_without_cookie = uuid.uuid4()
    workspace_id = uuid.uuid4()
    unqualified_workspace = uuid.uuid4()
    cookie = "migration-tp-cookie-value"
    encrypted = encrypt(cookie, settings.require_secret_key())

    with get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, email, first_name, last_name, is_coach, "
                "tp_cookie_encrypted, tp_cookie_set_at, tp_cookie_last_used_at) "
                "VALUES (:id, :email, :first_name, :last_name, true, :cookie, :set_at, :last_used)"
            ),
            [
                {
                    "id": coach_old,
                    "email": "old-coach@example.com",
                    "first_name": "Old",
                    "last_name": "Coach",
                    "cookie": encrypted,
                    "set_at": datetime(2026, 1, 1, tzinfo=UTC),
                    "last_used": datetime(2026, 1, 15, tzinfo=UTC),
                },
                {
                    "id": coach_recent,
                    "email": "recent-coach@example.com",
                    "first_name": "Recent",
                    "last_name": "Coach",
                    "cookie": encrypted,
                    "set_at": datetime(2026, 1, 2, tzinfo=UTC),
                    "last_used": datetime(2026, 2, 1, tzinfo=UTC),
                },
                {
                    "id": coach_without_cookie,
                    "email": "no-cookie@example.com",
                    "first_name": "No",
                    "last_name": "Cookie",
                    "cookie": None,
                    "set_at": None,
                    "last_used": None,
                },
            ],
        )
        connection.execute(
            text("INSERT INTO athletes (id, tp_athlete_id, first_name) VALUES (:id, 4242, 'Pat')"),
            {"id": workspace_id},
        )
        connection.execute(
            text(
                "INSERT INTO athletes (id, tp_athlete_id, first_name) "
                "VALUES (:id, 5555, 'Unqualified')"
            ),
            {"id": unqualified_workspace},
        )
        for coach_id in (coach_old, coach_recent, coach_without_cookie):
            connection.execute(
                text(
                    "INSERT INTO coach_athletes (coach_user_id, athlete_id) "
                    "VALUES (:coach_id, :athlete_id)"
                ),
                {"coach_id": coach_id, "athlete_id": workspace_id},
            )
        connection.execute(
            text(
                "INSERT INTO coach_athletes (coach_user_id, athlete_id) "
                "VALUES (:coach_id, :athlete_id)"
            ),
            {"coach_id": coach_without_cookie, "athlete_id": unqualified_workspace},
        )

    command.upgrade(_migration_config(), "head")
    with get_engine().connect() as connection:
        backfilled = connection.scalar(
            text("SELECT tp_connected_by_user_id FROM athletes WHERE id = :id"),
            {"id": workspace_id},
        )
        unqualified = connection.scalar(
            text("SELECT tp_connected_by_user_id FROM athletes WHERE id = :id"),
            {"id": unqualified_workspace},
        )
    assert backfilled is not None and uuid.UUID(str(backfilled)) == coach_recent
    assert unqualified is None

    with session_scope() as session:
        coach = session.get(User, coach_recent)
        assert coach is not None
        _row, token = create_api_key(session, coach, name="migration")

    with TestClient(http_app.create_app()) as api_client:
        synced = api_client.post(
            f"/api/athletes/{workspace_id}/sync",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1
    assert fake_tp.last_instance is not None
    assert fake_tp.last_instance.cookie == cookie


def test_integration_permission_migration_downgrades_and_upgrades(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()

    def columns(table: str) -> set[str]:
        with get_engine().connect() as connection:
            return set(
                connection.scalars(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = :table"
                    ),
                    {"table": table},
                ).all()
            )

    assert {"can_manage_integrations", "integrations_requested_at"} <= columns("coach_athletes")
    assert "can_manage_integrations" in columns("invitations")

    command.downgrade(_migration_config(), "70ef806a9614")
    assert "can_manage_integrations" not in columns("coach_athletes")
    assert "integrations_requested_at" not in columns("coach_athletes")
    assert "can_manage_integrations" not in columns("invitations")

    command.upgrade(_migration_config(), "head")
    assert {"can_manage_integrations", "integrations_requested_at"} <= columns("coach_athletes")
    assert "can_manage_integrations" in columns("invitations")


def test_integration_permission_migration_grants_existing_links_and_keeps_syncs(
    temporary_database: str,
    monkeypatch: pytest.MonkeyPatch,
    fake_tp: type,
) -> None:
    from datetime import UTC, datetime

    from trainhard_hub.domain.identity.api_keys import create_api_key
    from trainhard_hub.infrastructure.crypto import encrypt
    from trainhard_hub.infrastructure.database.models import User
    from trainhard_hub.infrastructure.database.session import session_scope

    _use_database(monkeypatch, temporary_database, "test")
    command.upgrade(_migration_config(), "70ef806a9614")
    settings = Settings.load()
    coach_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    cookie = "migration-tp-cookie-value"
    encrypted = encrypt(cookie, settings.require_secret_key())

    with get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, email, first_name, last_name, is_coach, "
                "tp_cookie_encrypted, tp_cookie_set_at) "
                "VALUES (:id, :email, 'Existing', 'Coach', true, :cookie, :set_at)"
            ),
            {
                "id": coach_id,
                "email": "existing-permission-coach@example.com",
                "cookie": encrypted,
                "set_at": datetime(2026, 1, 1, tzinfo=UTC),
            },
        )
        connection.execute(
            text(
                "INSERT INTO athletes "
                "(id, tp_athlete_id, first_name, tp_connected_by_user_id) "
                "VALUES (:id, 4242, 'Pat', :coach_id)"
            ),
            {"id": workspace_id, "coach_id": coach_id},
        )
        connection.execute(
            text(
                "INSERT INTO coach_athletes (coach_user_id, athlete_id) "
                "VALUES (:coach_id, :athlete_id)"
            ),
            {"coach_id": coach_id, "athlete_id": workspace_id},
        )

    command.upgrade(_migration_config(), "head")
    with get_engine().connect() as connection:
        can_manage = connection.scalar(
            text(
                "SELECT can_manage_integrations FROM coach_athletes "
                "WHERE coach_user_id = :coach_id AND athlete_id = :athlete_id"
            ),
            {"coach_id": coach_id, "athlete_id": workspace_id},
        )
    assert can_manage is True

    with session_scope() as session:
        coach = session.get(User, coach_id)
        assert coach is not None
        _row, token = create_api_key(session, coach, name="migration")

    with TestClient(http_app.create_app()) as api_client:
        synced = api_client.post(
            f"/api/athletes/{workspace_id}/sync",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1
    assert fake_tp.last_instance is not None
    assert fake_tp.last_instance.cookie == cookie


def test_tp_cookie_rejected_migration_downgrades_and_upgrades(
    temporary_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_database(monkeypatch, temporary_database, "test")
    init_schema()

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

    assert "tp_cookie_rejected_at" in user_columns()
    command.downgrade(_migration_config(), "ec010a2a35e2")
    assert "tp_cookie_rejected_at" not in user_columns()
    command.upgrade(_migration_config(), "head")
    assert "tp_cookie_rejected_at" in user_columns()
