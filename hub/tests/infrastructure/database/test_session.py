from __future__ import annotations

import logging

import pytest
from sqlalchemy.engine import Engine

from trainhard_hub.infrastructure.database.session import init_schema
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
