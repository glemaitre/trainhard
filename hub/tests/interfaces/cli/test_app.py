from __future__ import annotations

import pytest
from trainhard_hub.interfaces.cli import app as cli_app
from typer.testing import CliRunner

from ...conftest import PRODUCTION_OVERRIDES  # noqa: TID252

runner = CliRunner()


def test_production_refuses_development_defaults_before_database_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in PRODUCTION_OVERRIDES:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("TRAINHARD__ENV", "production")

    def fail_database_access() -> None:
        raise AssertionError("the command accessed the database before validating settings")

    monkeypatch.setattr(cli_app, "init_schema", fail_database_access)

    result = runner.invoke(cli_app.app, ["db", "init"])

    assert result.exit_code == 2, result.output
    lines = result.stderr.splitlines()
    assert lines
    assert all(line.startswith("error: ") for line in lines)
    assert "Traceback" not in result.stderr
