from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine, make_url
from trainhard_hub.common.config import Settings, reset_settings_cache
from trainhard_hub.devtools.synthetic import RideProfile, generate_gpx
from trainhard_hub.domain.ingest import backfills
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Backfill,
    RideHrCurve,
    RidePowerCurve,
    RidePowerCurveAfterWork,
    Workout,
)
from trainhard_hub.infrastructure.database.session import (
    get_engine,
    init_schema,
    reset_engine,
    session_scope,
)
from trainhard_hub.interfaces.cli import app as cli_app
from typer.testing import CliRunner

_REPO_ROOT = Path(__file__).resolve().parents[4]
runner = CliRunner()


def _migration_config() -> Config:
    return Config(str(_REPO_ROOT / "alembic.ini"), attributes={"configure_logger": False})


def _current_revision() -> str | None:
    with get_engine().connect() as connection:
        return connection.scalar(text("SELECT version_num FROM alembic_version"))


def _completed_backfills() -> list[Backfill]:
    with session_scope() as session:
        return list(session.scalars(select(Backfill).order_by(Backfill.name)))


def _seed_ride_without_curves() -> int:
    content = generate_gpx(
        RideProfile(name="endurance", duration_s=60, ftp_watts=200),
        start=datetime(2026, 3, 12, 7, 0, tzinfo=UTC),
        seed=117,
    )
    with session_scope() as session:
        athlete = Athlete(id=uuid.uuid4(), first_name="Demo")
        session.add(athlete)
        session.flush()
        workout = Workout(
            workout_id=uuid.uuid4().int % 10**9,
            athlete_id=athlete.id,
            workout_day=date(2026, 3, 12),
        )
        session.add(workout)
        session.flush()
        ride = store_activity_file(
            session,
            workout,
            file_id="gpx-1",
            file_name="ride.gpx",
            content=content,
            content_type="application/gpx+xml",
        )
        assert ride is not None
        ride.power_curve.clear()
        ride.power_curve_after_work.clear()
        ride.hr_curve.clear()
        session.flush()
        return ride.id


@pytest.fixture()
def post_deploy_db(
    test_config: Settings, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    _ = engine
    name = f"post_deploy_{uuid.uuid4().hex}"
    admin = create_engine(
        make_url(test_config.db_url).set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    monkeypatch.setenv("TRAINHARD__DB__NAME", name)
    monkeypatch.setenv("TRAINHARD__ENV", "test")
    reset_settings_cache()
    reset_engine()
    try:
        init_schema()
        yield
    finally:
        reset_engine()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()
        reset_settings_cache()


def test_post_deploy_runs_registered_backfills_once(post_deploy_db: None) -> None:
    ride_id = _seed_ride_without_curves()

    first = runner.invoke(cli_app.app, ["db", "post-deploy"])

    assert first.exit_code == 0, first.output
    assert "completed=power-curve,hr-curve,power-curve-after-work" in first.output
    with session_scope() as session:
        power_curve_id = session.scalar(
            select(RidePowerCurve.id).where(RidePowerCurve.ride_id == ride_id).limit(1)
        )
        hr_curve_id = session.scalar(
            select(RideHrCurve.id).where(RideHrCurve.ride_id == ride_id).limit(1)
        )
        after_work_id = session.scalar(
            select(RidePowerCurveAfterWork.id)
            .where(RidePowerCurveAfterWork.ride_id == ride_id)
            .limit(1)
        )
    assert power_curve_id is not None
    assert hr_curve_id is not None
    assert after_work_id is not None
    rows = _completed_backfills()
    assert {row.name for row in rows} == {"power-curve", "hr-curve", "power-curve-after-work"}
    assert all(row.completed_at is not None for row in rows)
    completed_at = {row.name: row.completed_at for row in rows}

    second = runner.invoke(cli_app.app, ["db", "post-deploy"])

    assert second.exit_code == 0, second.output
    assert "completed=none" in second.output
    assert {row.name: row.completed_at for row in _completed_backfills()} == completed_at


def test_post_deploy_stops_at_failure_and_retries_only_pending(
    post_deploy_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    fail_second = True

    def first() -> dict[str, int]:
        calls.append("first")
        return {}

    def second() -> dict[str, int]:
        calls.append("second")
        if fail_second:
            raise ValueError("boom")
        return {}

    def third() -> dict[str, int]:
        calls.append("third")
        return {}

    monkeypatch.setattr(
        backfills,
        "BACKFILLS",
        (("first", first), ("second", second), ("third", third)),
    )

    failed = runner.invoke(cli_app.app, ["db", "post-deploy"])

    assert failed.exit_code == 2
    assert "error: backfill 'second' failed: boom" in failed.stderr
    assert "Traceback" not in failed.stderr
    assert calls == ["first", "second"]
    assert [row.name for row in _completed_backfills()] == ["first"]

    fail_second = False
    retried = runner.invoke(cli_app.app, ["db", "post-deploy"])

    assert retried.exit_code == 0, retried.output
    assert "completed=second,third" in retried.output
    assert calls == ["first", "second", "second", "third"]
    assert {row.name for row in _completed_backfills()} == {"first", "second", "third"}


def test_post_deploy_sanitizes_database_errors(
    post_deploy_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def concurrent_winner() -> dict[str, int]:
        with session_scope() as session:
            session.add(Backfill(name="power-curve"))
        return {}

    monkeypatch.setattr(backfills, "BACKFILLS", (("power-curve", concurrent_winner),))

    result = runner.invoke(cli_app.app, ["db", "post-deploy"])

    assert result.exit_code == 2
    assert "error: Postgres: duplicate key value" in result.stderr
    assert len(result.stderr.splitlines()) == 1
    assert "[SQL" not in result.stderr
    assert "[parameters" not in result.stderr
    assert "INSERT INTO" not in result.stderr


def test_post_deploy_refuses_schema_behind_head_without_migrating(
    post_deploy_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    command.downgrade(_migration_config(), "-1")
    behind = _current_revision()

    def fail_run() -> list[str]:
        raise AssertionError("backfills ran before the schema revision check passed")

    monkeypatch.setattr(cli_app, "run_pending_backfills", fail_run)
    result = runner.invoke(cli_app.app, ["db", "post-deploy"])

    assert result.exit_code == 2
    assert "database is at revision" in result.stderr
    assert 'run "trainhard db init" to migrate the database' in result.stderr
    assert "Traceback" not in result.stderr
    assert _current_revision() == behind
