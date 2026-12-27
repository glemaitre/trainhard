from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from click.testing import Result
from sqlalchemy import select
from sqlalchemy.engine import Engine
from trainhard_hub.common.config import Settings
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import Athlete, User
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.trainingpeaks.client import TPAPIError, TPAuthError
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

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
    expected = f"error: {message}"
    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    assert result.stderr.splitlines() == [expected]
    assert result.output.splitlines() == [expected]


def _mock_http(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], httpx.Response],
) -> None:
    real_client = httpx.AsyncClient

    def make_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", make_client)


def _link_polar_workspace(
    make_user: Callable[..., dict[str, str]], test_config: Settings
) -> uuid.UUID:
    user = make_user(email=f"polar-{uuid.uuid4().hex}@example.com")
    workspace_id = uuid.UUID(user["owned_athlete_id"])
    with session_scope() as session:
        athlete = session.get(Athlete, workspace_id)
        assert athlete is not None
        athlete.polar_access_token_encrypted = encrypt("token", test_config.require_secret_key())
        session.add(athlete)
    return workspace_id


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ConnectError("connection refused"), "connection refused"),
        (httpx.ReadTimeout(""), "ReadTimeout"),
        (
            TPAuthError("Cookie rejected. Paste a fresh Production_tpAuth value."),
            "Cookie rejected. Paste a fresh Production_tpAuth value.",
        ),
        (TPAPIError("TrainingPeaks unavailable"), "TrainingPeaks unavailable"),
        (TPAPIError("first line\nsecond line"), "first line second line"),
    ],
    ids=["connect", "timeout", "auth", "api", "multiline"],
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


def test_sync_reports_domain_runtime_error(engine: Engine, fake_tp: type) -> None:
    _ = engine
    _ = fake_tp

    result = runner.invoke(app, _sync_args("931034"))

    _assert_one_line_error(
        result, "No athletes matched. Use `trainhard athletes list` to see options."
    )


def test_sync_reports_polar_transport_error_without_traceback(
    engine: Engine,
    make_user: Callable[..., dict[str, str]],
    fake_polar: type,
    monkeypatch: pytest.MonkeyPatch,
    test_config: Settings,
) -> None:
    _ = engine
    _ = fake_polar
    workspace_id = _link_polar_workspace(make_user, test_config)

    async def fail_list_sleep(self: object) -> list[dict[str, object]]:
        raise httpx.ConnectError("Polar unavailable")

    monkeypatch.setattr(fake_polar, "list_sleep", fail_list_sleep)

    result = runner.invoke(app, _sync_args(str(workspace_id), with_cookie=False))

    _assert_one_line_error(result, "Polar unavailable")


def test_athletes_list_reports_transport_error_without_traceback(
    fake_tp: type, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail_list_athletes(self: object) -> list[dict[str, object]]:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.TPClient", fake_tp)
    monkeypatch.setattr(fake_tp, "list_athletes", fail_list_athletes)

    result = runner.invoke(app, ["athletes", "list", "--cookie", "test-cookie"])

    _assert_one_line_error(result, "connection refused")


@pytest.mark.parametrize("fail_token", [True, False], ids=["token", "api"])
def test_non_json_trainingpeaks_response_is_one_line_error(
    monkeypatch: pytest.MonkeyPatch, fail_token: bool
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/v3/token" and not fail_token:
            return httpx.Response(200, json={"token": {"access_token": "test", "expires_in": 3600}})
        return httpx.Response(200, text="<html>captive portal</html>")

    _mock_http(monkeypatch, handle)

    result = runner.invoke(app, ["athletes", "list", "--cookie", "test-cookie"])

    _assert_one_line_error(result, "HTTP 200 response was not JSON")


def test_non_utf8_trainingpeaks_response_is_one_line_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content="Accès refusé".encode("latin-1"))

    _mock_http(monkeypatch, handle)

    result = runner.invoke(app, ["athletes", "list", "--cookie", "test-cookie"])

    _assert_one_line_error(result, "HTTP 200 response was not JSON")


def test_non_json_polar_response_is_one_line_error(
    engine: Engine,
    make_user: Callable[..., dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    test_config: Settings,
) -> None:
    _ = engine
    workspace_id = _link_polar_workspace(make_user, test_config)

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>captive portal</html>")

    _mock_http(monkeypatch, handle)

    result = runner.invoke(app, _sync_args(str(workspace_id), with_cookie=False))

    _assert_one_line_error(result, "HTTP 200 response was not JSON")


def test_multiline_upstream_body_is_excluded_from_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="first line\nsecond line")

    _mock_http(monkeypatch, handle)

    result = runner.invoke(app, ["athletes", "list", "--cookie", "test-cookie"])

    _assert_one_line_error(result, "Token exchange failed: HTTP 502")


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


def test_sync_verbose_controls_traceback(
    engine: Engine, fake_tp: type, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = engine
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
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.init_schema", lambda: None)

    async def fail_list_athletes(self: object) -> list[dict[str, object]]:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(fake_tp, "list_athletes", fail_list_athletes)

    plain = runner.invoke(app, _sync_args("931032"))
    _assert_one_line_error(plain, "connection refused")

    root.handlers.clear()
    verbose = runner.invoke(app, ["-v", *_sync_args("931032")])

    assert verbose.exit_code == 2, verbose.output
    assert verbose.stdout == ""
    assert "DEBUG trainhard_hub.interfaces.cli.app: CLI command failed" in verbose.stderr
    assert "Traceback (most recent call last)" in verbose.stderr
    assert "httpx.ConnectError: connection refused" in verbose.stderr
    assert verbose.stderr.splitlines()[-1] == "error: connection refused"


def test_sync_marks_stored_cookie_rejected_only_when_it_was_used(
    engine: Engine,
    client,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ = engine
    user = make_user(role="athlete")
    email = user["email"]
    headers = {"Authorization": f"Bearer {user['token']}"}
    saved = client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "stored-cookie-value"},
    )
    assert saved.status_code == 200, saved.text

    async def fail_list_athletes(self: object) -> list[dict[str, object]]:
        raise TPAuthError("Cookie rejected. Paste a fresh Production_tpAuth value.")

    monkeypatch.setattr(fake_tp, "list_athletes", fail_list_athletes)

    with_cookie = runner.invoke(
        app,
        [
            "sync",
            "--athlete",
            "931031",
            "--start",
            "2026-08-01",
            "--end",
            "2026-08-02",
            "--email",
            email,
            "--cookie",
            "one-shot-cookie",
        ],
    )
    assert with_cookie.exit_code == 2
    with session_scope() as session:
        row = session.scalar(select(User).where(User.email == email))
        assert row is not None
        assert row.tp_cookie_rejected_at is None

    stored = runner.invoke(
        app,
        [
            "sync",
            "--athlete",
            "931031",
            "--start",
            "2026-08-01",
            "--end",
            "2026-08-02",
            "--email",
            email,
        ],
    )
    assert stored.exit_code == 2
    assert client.get("/api/users/me/tp-credentials", headers=headers).json()["needs_reconnect"]
