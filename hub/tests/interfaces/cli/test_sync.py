from __future__ import annotations

import logging
import uuid
from collections.abc import Callable

import httpx
import pytest
from click.testing import Result
from sqlalchemy.engine import Engine
from typer.testing import CliRunner
from trainhard_hub.common.config import Settings
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import Athlete
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.trainingpeaks.client import TPAPIError, TPAuthError
from trainhard_hub.interfaces.cli.app import app

runner = CliRunner()


def _sync_args(athlete: str, *, with_cookie: bool = True) -> list[str]:
    args = [
        "sync",
        "--athlete",
        athlete,
        "--start",
        "2026-08-01",
        "--end",
        "2026-08-02",
    ]
    if with_cookie:
        args.extend(["--cookie", "test-cookie"])
    return args


def _assert_one_line_error(result: Result, message: str) -> None:
    assert result.exit_code == 2, result.output
    assert result.output.splitlines() == [f"error: {message}"]
    assert "Traceback" not in result.output


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ConnectError("connection refused"), "connection refused"),
        (
            TPAuthError("Cookie rejected. Paste a fresh Production_tpAuth value."),
            "Cookie rejected. Paste a fresh Production_tpAuth value.",
        ),
        (TPAPIError("TrainingPeaks unavailable"), "TrainingPeaks unavailable"),
    ],
)
def test_sync_reports_trainingpeaks_errors_without_traceback(
    engine: Engine,
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    message: str,
) -> None:
    _ = engine

    async def fail_list_athletes(self: object) -> list[dict[str, object]]:
        raise error

    monkeypatch.setattr(fake_tp, "list_athletes", fail_list_athletes)

    result = runner.invoke(app, _sync_args("931031"))

    _assert_one_line_error(result, message)


def test_sync_reports_polar_transport_error_without_traceback(
    engine: Engine,
    make_user: Callable[..., dict[str, str]],
    fake_polar: type,
    monkeypatch: pytest.MonkeyPatch,
    test_config: Settings,
) -> None:
    _ = engine
    _ = fake_polar
    user = make_user(email=f"polar-{uuid.uuid4().hex}@example.com")
    workspace_id = uuid.UUID(user["owned_athlete_id"])
    with session_scope() as session:
        athlete = session.get(Athlete, workspace_id)
        assert athlete is not None
        athlete.polar_access_token_encrypted = encrypt(
            "token", test_config.require_secret_key()
        )
        session.add(athlete)

    async def fail_list_sleep(self: object) -> list[dict[str, object]]:
        raise httpx.ConnectError("Polar unavailable")

    monkeypatch.setattr(fake_polar, "list_sleep", fail_list_sleep)

    result = runner.invoke(app, _sync_args(str(workspace_id), with_cookie=False))

    _assert_one_line_error(result, "Polar unavailable")


def test_athletes_list_reports_transport_error_without_traceback(
    engine: Engine, fake_tp: type, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = engine

    async def fail_list_athletes(self: object) -> list[dict[str, object]]:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.TPClient", fake_tp)
    monkeypatch.setattr(fake_tp, "list_athletes", fail_list_athletes)

    result = runner.invoke(app, ["athletes", "list", "--cookie", "test-cookie"])

    _assert_one_line_error(result, "connection refused")


def test_sync_verbose_logs_traceback(
    engine: Engine,
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = engine

    async def fail_list_athletes(self: object) -> list[dict[str, object]]:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(fake_tp, "list_athletes", fail_list_athletes)

    with caplog.at_level(logging.DEBUG, logger="trainhard_hub.interfaces.cli.app"):
        result = runner.invoke(app, ["-v", *_sync_args("931032")])

    assert result.exit_code == 2, result.output
    assert "Traceback (most recent call last)" in caplog.text
    assert "httpx.ConnectError: connection refused" in caplog.text


@pytest.mark.parametrize(
    ("start", "end"),
    [("not-a-date", "2026-08-02"), ("2026-08-01", "not-a-date")],
)
def test_sync_rejects_malformed_dates(start: str, end: str) -> None:
    result = runner.invoke(
        app,
        [
            "sync",
            "--cookie",
            "test-cookie",
            "--athlete",
            "931033",
            "--start",
            start,
            "--end",
            end,
        ],
    )

    assert result.exit_code == 2, result.output
    assert "Invalid value" in result.output
    assert "Traceback" not in result.output
