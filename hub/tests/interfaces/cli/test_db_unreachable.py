"""Postgres unreachable: one-line `error:` on stderr, exit 2, no traceback."""

from __future__ import annotations

import logging
import os
import socket
import subprocess
import sys
from collections.abc import Iterator

import pytest
from trainhard_hub.common.config import reset_settings_cache
from trainhard_hub.infrastructure.database.session import reset_engine
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

runner = CliRunner()

PASSWORD = "s3cret-db-password"


def _closed_port() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return str(sock.getsockname()[1])


@pytest.fixture()
def unreachable_db(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Point the database at a closed local port and rebuild engine + settings."""
    port = _closed_port()
    monkeypatch.setenv("TRAINHARD__DB__HOST", "127.0.0.1")
    monkeypatch.setenv("TRAINHARD__DB__PORT", port)
    monkeypatch.setenv("TRAINHARD__DB__PASSWORD", PASSWORD)
    reset_settings_cache()
    reset_engine()
    yield port
    reset_settings_cache()
    reset_engine()


def _expected(port: str) -> str:
    return f"error: cannot reach Postgres at 127.0.0.1:{port}; is `pixi run up` running?"


def _one_error_line(stderr: str, expected: str) -> None:
    assert [line for line in stderr.splitlines() if line.startswith("error:")] == [expected]
    assert "Traceback" not in stderr
    assert PASSWORD not in stderr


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
    _one_error_line(result.stderr, _expected(unreachable_db))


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
    _one_error_line(result.stderr, _expected(unreachable_db))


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
    _one_error_line(plain.stderr, _expected(unreachable_db))

    root.handlers.clear()
    verbose = runner.invoke(app, ["-v", "users", "list"])

    assert verbose.exit_code == 2, verbose.output
    assert "DEBUG trainhard_hub.interfaces.cli.app: CLI command failed" in verbose.stderr
    assert "Traceback (most recent call last)" in verbose.stderr
    assert "sqlalchemy.exc.OperationalError" in verbose.stderr
    assert verbose.stderr.splitlines()[-1] == _expected(unreachable_db)
