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


def test_track_backfill_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_app, "init_schema", lambda: None)

    def fake_backfill(*, force: bool) -> dict[str, int]:
        assert force is False
        return {"considered": 3, "computed": 1, "skipped": 1, "missing": 0, "failed": 1}

    monkeypatch.setattr(cli_app, "backfill_tracks", fake_backfill)

    result = runner.invoke(cli_app.app, ["track", "backfill"])

    assert result.exit_code == 0, result.output
    assert "considered=3 computed=1 skipped=1 missing=0 failed=1" in result.output
