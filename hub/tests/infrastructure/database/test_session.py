from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from trainhard_hub.common.config import Settings
from trainhard_hub.infrastructure.database.session import init_schema
from trainhard_hub.interfaces.cli import app as cli_app
from trainhard_hub.interfaces.http import app as http_app


@pytest.fixture(autouse=True)
def _restore_log_levels() -> Iterator[None]:
    loggers = (
        logging.getLogger(),
        logging.getLogger("trainhard_hub"),
        logging.getLogger("alembic.runtime.migration"),
        logging.getLogger("httpx"),
        logging.getLogger("httpcore"),
    )
    levels = [(logger, logger.level) for logger in loggers]
    yield
    for logger, level in levels:
        logger.setLevel(level)


def _isolate_logger(
    monkeypatch: pytest.MonkeyPatch, name: str | None = None, *, level: int = logging.NOTSET
) -> None:
    logger = logging.getLogger(name)
    monkeypatch.setattr(logger, "handlers", [])
    monkeypatch.setattr(logger, "propagate", True)
    monkeypatch.setattr(logger, "disabled", False)
    logger.setLevel(level)


def test_init_schema_preserves_existing_loggers(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = engine
    loggers = (http_app.log, logging.getLogger("uvicorn.access"))
    for logger in loggers:
        monkeypatch.setattr(logger, "disabled", False)

    init_schema()

    for logger in loggers:
        assert logger.disabled is False, logger.name


def test_init_schema_preserves_cli_logging(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _ = engine
    _isolate_logger(monkeypatch, level=logging.WARNING)
    _isolate_logger(monkeypatch, "trainhard_hub")

    cli_app._configure_logging(verbose=True)
    init_schema()

    log = logging.getLogger("trainhard_hub.test_cli")
    log.info("info after migration")
    log.debug("debug after migration")

    captured = capfd.readouterr()
    assert "INFO trainhard_hub.test_cli: info after migration" in captured.err
    assert "DEBUG trainhard_hub.test_cli: debug after migration" in captured.err


def test_cli_verbose_suppresses_transport_logs(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _isolate_logger(monkeypatch, level=logging.WARNING)
    _isolate_logger(monkeypatch, "trainhard_hub")
    _isolate_logger(monkeypatch, "httpx")
    _isolate_logger(monkeypatch, "httpcore")

    cli_app._configure_logging(verbose=True)

    logging.getLogger("httpcore.test").debug("response Set-Cookie=secret")
    logging.getLogger("httpx.test").info("GET https://example.test/?token=secret")
    logging.getLogger("trainhard_hub.test_cli").debug("application debug")

    captured = capfd.readouterr()
    assert "DEBUG trainhard_hub.test_cli: application debug" in captured.err
    assert "Set-Cookie=secret" not in captured.err
    assert "token=secret" not in captured.err


def test_api_logging_survives_init_schema(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _ = engine
    _isolate_logger(monkeypatch, level=logging.WARNING)
    _isolate_logger(monkeypatch, "trainhard_hub")

    with TestClient(http_app.create_app()):
        pass

    logging.getLogger("trainhard_hub.test_api").warning("warning after migration")
    captured = capfd.readouterr()
    assert "WARNING [trainhard_hub.test_api] warning after migration" in captured.err


@pytest.mark.parametrize(
    ("verbose", "configured_level", "debug_emitted"),
    [(True, "INFO", True), (False, "DEBUG", False)],
    ids=["verbose-overrides-info", "info-overrides-local-debug"],
)
def test_serve_preserves_cli_log_level(
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    test_config: Settings,
    verbose: bool,
    configured_level: str,
    debug_emitted: bool,
) -> None:
    _isolate_logger(monkeypatch, level=logging.WARNING)
    _isolate_logger(monkeypatch, "trainhard_hub")

    cli_app._configure_logging(verbose=verbose)
    http_app._configure_logging(test_config.model_copy(update={"log_level": configured_level}))
    logging.getLogger("trainhard_hub.test_serve").debug("debug from serve")

    captured = capfd.readouterr()
    assert ("DEBUG trainhard_hub.test_serve: debug from serve" in captured.err) is debug_emitted


def test_api_logging_applies_configured_level(
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    test_config: Settings,
) -> None:
    _isolate_logger(monkeypatch, level=logging.WARNING)
    _isolate_logger(monkeypatch, "trainhard_hub")

    http_app._configure_logging(test_config.model_copy(update={"log_level": "INFO"}))
    log = logging.getLogger("trainhard_hub.test_api_level")
    log.info("info from api")
    log.debug("debug from api")

    captured = capfd.readouterr()
    assert "INFO [trainhard_hub.test_api_level] info from api" in captured.err
    assert "debug from api" not in captured.err
