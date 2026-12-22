from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from trainhard_hub.infrastructure.database.session import init_schema
from trainhard_hub.interfaces.cli import app as cli_app
from trainhard_hub.interfaces.http import app as http_app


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
    root = logging.getLogger()
    app_logger = logging.getLogger("trainhard_hub")
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(root, "level", logging.WARNING)
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(app_logger, "level", logging.NOTSET)
    monkeypatch.setattr(app_logger, "propagate", True)
    monkeypatch.setattr(app_logger, "disabled", False)
    migration_log = logging.getLogger("alembic.runtime.migration")
    monkeypatch.setattr(migration_log, "handlers", [])
    monkeypatch.setattr(migration_log, "level", logging.NOTSET)
    monkeypatch.setattr(migration_log, "propagate", True)

    cli_app._configure_logging(verbose=True)
    init_schema()

    log = logging.getLogger("trainhard_hub.test_cli")
    log.info("info after migration")
    log.debug("debug after migration")

    captured = capfd.readouterr()
    assert "INFO trainhard_hub.test_cli: info after migration" in captured.err
    assert "DEBUG trainhard_hub.test_cli: debug after migration" in captured.err


def test_api_logging_survives_init_schema(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _ = engine
    root = logging.getLogger()
    app_logger = logging.getLogger("trainhard_hub")
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(root, "level", logging.WARNING)
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(app_logger, "level", logging.NOTSET)
    monkeypatch.setattr(app_logger, "propagate", True)
    monkeypatch.setattr(app_logger, "disabled", False)
    monkeypatch.setattr(logging.getLogger("sqlalchemy"), "level", logging.NOTSET)

    real_init_schema = http_app.init_schema
    handlers_before_migration: list[logging.Handler] = []

    def capture_handlers_before_migration() -> None:
        handlers_before_migration.extend(root.handlers)
        real_init_schema()

    monkeypatch.setattr(http_app, "init_schema", capture_handlers_before_migration)
    with TestClient(http_app.create_app()):
        pass

    assert len(handlers_before_migration) == 1
    assert root.handlers == handlers_before_migration

    logging.getLogger("trainhard_hub.test_api").warning("warning after migration")
    captured = capfd.readouterr()
    assert "WARNING [trainhard_hub.test_api] warning after migration" in captured.err
