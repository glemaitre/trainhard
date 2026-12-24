from __future__ import annotations

import pytest
from trainhard_hub.common.config import Settings, reset_settings_cache
from trainhard_hub.interfaces.cli import app as cli_app
from typer.testing import CliRunner

runner = CliRunner()
_DEVELOPMENT_DEFAULT_VARIABLES = (
    "TRAINHARD__IDP__CLIENT_ID",
    "TRAINHARD__IDP__CLIENT_SECRET",
    "TRAINHARD__IDP__BASE_URL",
    "TRAINHARD__API_URL",
    "TRAINHARD__UI_URL",
    "TRAINHARD__COOKIE__SECURE",
)


def test_production_refuses_development_defaults_before_database_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in _DEVELOPMENT_DEFAULT_VARIABLES:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("TRAINHARD__ENV", "production")
    reset_settings_cache()

    def fail_database_access() -> None:
        raise AssertionError("the command accessed the database before validating settings")

    monkeypatch.setattr(cli_app, "init_schema", fail_database_access)

    result = runner.invoke(cli_app.app, ["db", "init"])

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    lines = result.stderr.splitlines()
    assert all(line.startswith("error: ") for line in lines)
    assert [line.removeprefix("error: ").split(" ", 1)[0] for line in lines] == list(
        _DEVELOPMENT_DEFAULT_VARIABLES
    )
    assert "Traceback" not in result.stderr
    assert Settings.load().idp.client_secret.get_secret_value() not in result.output
