"""A Postgres `OperationalError` is one `error:` line on stderr with exit 2."""

from __future__ import annotations

import logging
import os
import socket
import subprocess
import sys
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from trainhard_hub.common.config import Settings, reset_settings_cache
from trainhard_hub.infrastructure.database.session import reset_engine
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

runner = CliRunner()

PASSWORD = "s3cret-db-password"
HINT = "; is `pixi run up` running?"


def _closed_port() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return str(sock.getsockname()[1])


@pytest.fixture()
def db_env() -> Iterator[None]:
    """Reset the settings and engine caches around a test that redirects the database."""
    reset_settings_cache()
    reset_engine()
    yield
    reset_settings_cache()
    reset_engine()


@pytest.fixture()
def unreachable_db(monkeypatch: pytest.MonkeyPatch, db_env: None) -> str:
    port = _closed_port()
    monkeypatch.setenv("TRAINHARD__DB__HOST", "127.0.0.1")
    monkeypatch.setenv("TRAINHARD__DB__PORT", port)
    monkeypatch.setenv("TRAINHARD__DB__PASSWORD", PASSWORD)
    return port


def _admin_url(settings: Settings) -> str:
    password = settings.db.password.get_secret_value()
    auth = f"{settings.db.user}:{password}@" if password else f"{settings.db.user}@"
    return f"postgresql+psycopg://{auth}{settings.db.host}:{settings.db.port}/postgres"


@pytest.fixture()
def scratch_role(engine: Engine, test_config: Settings) -> Iterator[tuple[str, str]]:
    """A throwaway login role with lock_timeout and read access, dropped at teardown."""
    _ = engine
    role = f"pr56_{uuid.uuid4().hex[:10]}"
    password = uuid.uuid4().hex
    admin = create_engine(_admin_url(test_config), isolation_level="AUTOCOMMIT")
    target = create_engine(test_config.db_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"CREATE ROLE \"{role}\" LOGIN PASSWORD '{password}'"))
        conn.execute(text(f"ALTER ROLE \"{role}\" SET lock_timeout = '250ms'"))
    with target.connect() as conn:
        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{role}"'))
        conn.execute(text(f'GRANT SELECT ON TABLE users TO "{role}"'))
    try:
        yield role, password
    finally:
        with target.connect() as conn:
            conn.execute(text(f'DROP OWNED BY "{role}"'))
        with admin.connect() as conn:
            conn.execute(text(f'DROP ROLE "{role}"'))
        target.dispose()
        admin.dispose()


def _one_error_line(stderr: str) -> str:
    """The single, final `error:` line, with no traceback, SQL text or bound parameters."""
    lines = stderr.splitlines()
    matches = [line for line in lines if line.startswith("error:")]
    assert len(matches) == 1, stderr
    line = matches[0]
    assert lines[-1] == line, stderr
    assert "Traceback" not in stderr
    assert "[SQL:" not in stderr
    assert "[parameters:" not in stderr
    assert "(psycopg" not in stderr
    return line


def _assert_no_leak(stderr: str, *secrets: str) -> None:
    for secret in (PASSWORD, *secrets):
        assert secret not in stderr


@pytest.mark.parametrize(
    "args",
    [
        ["users", "list"],  # init_schema() first
        ["athletes", "list", "--email", "nobody@example.com"],  # session_scope() only
    ],
    ids=["init-schema", "session-scope"],
)
def test_unreachable_postgres_is_one_line_error(unreachable_db: str, args: list[str]) -> None:
    result = runner.invoke(app, args)

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    line = _one_error_line(result.stderr)
    assert line.startswith("error: Postgres: ")
    assert "Connection refused" in line
    assert line.endswith(HINT)
    _assert_no_leak(result.stderr)


def test_real_entry_point_is_one_line_error(unreachable_db: str) -> None:
    env = {
        **os.environ,
        "TRAINHARD__DB__HOST": "127.0.0.1",
        "TRAINHARD__DB__PORT": unreachable_db,
        "TRAINHARD__DB__PASSWORD": PASSWORD,
    }
    result = subprocess.run(
        [sys.executable, "-m", "trainhard_hub", "users", "list"],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )

    assert result.returncode == 2, result.stdout
    assert result.stdout == ""
    line = _one_error_line(result.stderr)
    assert line.startswith("error: Postgres: ")
    assert "Connection refused" in line
    assert line.endswith(HINT)
    _assert_no_leak(result.stderr)


def test_unreachable_postgres_verbose_shows_traceback(
    unreachable_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(root, "level", logging.WARNING)
    monkeypatch.setattr(root, "disabled", False)
    for name in ("trainhard_hub", "trainhard_hub.interfaces.cli.app"):
        logger = logging.getLogger(name)
        monkeypatch.setattr(logger, "handlers", [])
        monkeypatch.setattr(logger, "propagate", True)
        monkeypatch.setattr(logger, "disabled", False)
        monkeypatch.setattr(logger, "level", logging.NOTSET)

    plain = runner.invoke(app, ["users", "list"])
    assert _one_error_line(plain.stderr).endswith(HINT)

    root.handlers.clear()
    verbose = runner.invoke(app, ["-v", "users", "list"])

    assert verbose.exit_code == 2, verbose.output
    assert "DEBUG trainhard_hub.interfaces.cli.app: CLI command failed" in verbose.stderr
    assert "Traceback (most recent call last)" in verbose.stderr
    assert "sqlalchemy.exc.OperationalError" in verbose.stderr
    last = verbose.stderr.splitlines()[-1]
    assert last.startswith("error: Postgres: ")
    assert last.endswith(HINT)


def test_wrong_password_is_one_line_without_hint(
    scratch_role: tuple[str, str], monkeypatch: pytest.MonkeyPatch, db_env: None
) -> None:
    role, _ = scratch_role
    wrong_password = "wrongpass-SECRET"
    monkeypatch.setenv("TRAINHARD__DB__USER", role)
    monkeypatch.setenv("TRAINHARD__DB__PASSWORD", wrong_password)

    result = runner.invoke(app, ["users", "list"])

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    line = _one_error_line(result.stderr)
    assert line.startswith("error: Postgres: ")
    assert "password authentication failed" in line
    assert "pixi run up" not in line
    _assert_no_leak(result.stderr, wrong_password)


def test_mid_command_operational_error_is_one_line_without_hint(
    scratch_role: tuple[str, str],
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
    db_env: None,
) -> None:
    _ = db_env
    role, password = scratch_role
    monkeypatch.setenv("TRAINHARD__DB__USER", role)
    monkeypatch.setenv("TRAINHARD__DB__PASSWORD", password)

    holder_engine = create_engine(test_config.db_url)
    holder = holder_engine.connect()
    try:
        # Bound the holder from its own side, so a broken lock_timeout cannot hang the test.
        holder.execute(text("SET idle_in_transaction_session_timeout = '5s'"))
        # The blocked SELECT conflicts with ACCESS EXCLUSIVE and trips the role's lock_timeout.
        holder.execute(text("LOCK TABLE users IN ACCESS EXCLUSIVE MODE"))
        result = runner.invoke(app, ["athletes", "list", "--email", "nobody@example.com"])
    finally:
        holder.rollback()
        holder.close()
        holder_engine.dispose()

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    line = _one_error_line(result.stderr)
    assert line.startswith("error: Postgres: ")
    assert "lock timeout" in line
    assert "pixi run up" not in line
    _assert_no_leak(result.stderr)
