"""`store_activity_file` persists one workout file and everything derived from it."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from trainhard.io import parse_activity_from_bytes, track_from_parsed
from trainhard_hub.domain.ingest import sync as ingest_sync
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideHrCurve,
    RidePowerCurve,
    RidePowerCurveAfterWork,
    Workout,
    WorkoutFile,
)
from trainhard_hub.infrastructure.storage import get_fit_storage


def _workout(session: Session) -> Workout:
    athlete = Athlete(id=uuid4(), first_name="Demo")
    session.add(athlete)
    session.flush()
    workout = Workout(
        workout_id=uuid4().int % 10**9, athlete_id=athlete.id, workout_day=date(2026, 3, 12)
    )
    session.add(workout)
    session.flush()
    return workout


def _gpx_1hz(samples: list[tuple[float, float]]) -> bytes:
    start = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
    points: list[str] = []
    for index, (watts, hr) in enumerate(samples):
        stamp = (start + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        points.append(
            "<trkpt lat='45.0' lon='5.0'>"
            f"<ele>100</ele><time>{stamp}</time><power>{watts}</power><hr>{hr}</hr>"
            "</trkpt>"
        )
    body = "".join(points)
    return (
        f"<?xml version='1.0'?><gpx version='1.1'><trk><trkseg>{body}</trkseg></trk></gpx>"
    ).encode()


def test_store_activity_file_persists_ride_curves_and_bytes(session: Session) -> None:
    workout = _workout(session)

    samples = [(100.0 + index % 40, 120.0 + index % 30) for index in range(60)]
    content = _gpx_1hz(samples)
    ride = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=content,
        content_type="application/gpx+xml",
    )
    assert ride is not None

    stored = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout.workout_id, WorkoutFile.file_id == "gpx-1"
        )
    )
    assert stored is not None
    assert stored.file_name == "ride.gpx"
    assert stored.size_bytes == len(content)
    assert get_fit_storage().get(stored) == content

    power_rows = session.scalars(
        select(RidePowerCurve).where(RidePowerCurve.ride_id == ride.id)
    ).all()
    hr_rows = session.scalars(select(RideHrCurve).where(RideHrCurve.ride_id == ride.id)).all()
    assert power_rows
    assert hr_rows

    expected = track_from_parsed(parse_activity_from_bytes(content))
    assert ride.track is not None
    assert ride.track["points"] == expected.points
    assert ride.track["laps"] == expected.laps
    assert ride.track["has_gps"] == expected.has_gps
    assert ride.track["bounds"] == expected.bounds
    candidates = ("alt", "speed", "power", "hr", "cadence", "temp")
    assert ride.track["available_metrics"] == [
        metric
        for metric in candidates
        if any(point.get(metric) is not None for point in expected.points)
    ]

    # The ride metrics land on the workout, as sync does today.
    assert workout.max_hr == max(hr for _, hr in samples)
    assert workout.avg_hr is not None


def test_store_activity_file_keeps_file_when_parse_fails(session: Session) -> None:
    workout = _workout(session)
    content = b"not an activity file"

    ride = store_activity_file(
        session, workout, file_id="gpx-1", file_name="broken.gpx", content=content
    )
    assert ride is None

    stored = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout.workout_id, WorkoutFile.file_id == "gpx-1"
        )
    )
    assert stored is not None
    assert get_fit_storage().get(stored) == content


def test_store_activity_file_replaces_row_and_ride(session: Session) -> None:
    workout = _workout(session)
    content = _gpx_1hz([(100.0 + index % 40, 120.0 + index % 30) for index in range(60)])
    first = store_activity_file(
        session, workout, file_id="gpx-1", file_name="ride.gpx", content=content
    )
    assert first is not None
    power_rows = len(first.power_curve)
    hr_rows = len(first.hr_curve)
    assert power_rows and hr_rows

    second = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride-2.gpx",
        content=content,
        content_type="application/gpx+xml",
    )
    assert second is not None

    files = session.scalars(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout.workout_id, WorkoutFile.file_id == "gpx-1"
        )
    ).all()
    assert len(files) == 1
    assert files[0].file_name == "ride-2.gpx"

    rides = session.scalars(select(Ride).where(Ride.workout_id == workout.workout_id)).all()
    assert len(rides) == 1
    assert len(second.power_curve) == power_rows
    assert len(second.hr_curve) == hr_rows


def test_store_activity_file_rolls_back_derivation_error(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    workout = _workout(session)
    workout_id = workout.workout_id
    content = _gpx_1hz([(100.0 + index % 40, 120.0 + index % 30) for index in range(60)])

    def fail_derivation(*args: object, **kwargs: object) -> None:
        raise RuntimeError("derivation failed")

    monkeypatch.setattr(
        "trainhard_hub.domain.ingest.sync.persist_detected_intervals", fail_derivation
    )
    with caplog.at_level(logging.ERROR, logger="trainhard_hub.domain.ingest.sync"):
        ride = store_activity_file(
            session, workout, file_id="gpx-1", file_name="ride.gpx", content=content
        )

    assert ride is None
    message = f"Failed to derive ride from device file ride.gpx for workout {workout_id}"
    assert message in caplog.text
    assert "Failed to parse device file" not in caplog.text
    stored = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout_id, WorkoutFile.file_id == "gpx-1"
        )
    )
    assert stored is not None
    assert get_fit_storage().get(stored) == content
    assert session.scalars(select(Ride).where(Ride.workout_file_id == stored.id)).all() == []
    assert (
        session.scalars(select(RidePowerCurve).where(RidePowerCurve.workout_id == workout_id)).all()
        == []
    )
    assert (
        session.scalars(select(RideHrCurve).where(RideHrCurve.workout_id == workout_id)).all() == []
    )
    assert session.scalar(select(Workout).where(Workout.workout_id == workout_id)) is not None


def test_store_activity_file_removes_stale_ride_when_rederivation_fails(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workout = _workout(session)
    workout_id = workout.workout_id
    first = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=_gpx_1hz([(100.0 + index % 40, 120.0 + index % 30) for index in range(60)]),
    )
    assert first is not None
    original_max_hr = workout.max_hr
    original_avg_hr = workout.avg_hr
    assert original_max_hr is not None
    assert original_avg_hr is not None
    copy_metrics = ingest_sync._copy_ride_metrics_to_workout

    def fail_after_metric_copy(session: Session, workout_id: int, ride: Ride) -> None:
        copy_metrics(session, workout_id, ride)
        raise RuntimeError("derivation failed")

    monkeypatch.setattr(
        "trainhard_hub.domain.ingest.sync._copy_ride_metrics_to_workout",
        fail_after_metric_copy,
    )
    content = _gpx_1hz([(150.0 + index % 40, 170.0 + index % 20) for index in range(60)])
    ride = store_activity_file(
        session, workout, file_id="gpx-1", file_name="ride.gpx", content=content
    )

    assert ride is None
    stored = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout_id, WorkoutFile.file_id == "gpx-1"
        )
    )
    assert stored is not None
    assert get_fit_storage().get(stored) == content
    assert session.scalars(select(Ride).where(Ride.workout_file_id == stored.id)).all() == []
    assert (
        session.scalars(select(RidePowerCurve).where(RidePowerCurve.workout_id == workout_id)).all()
        == []
    )
    assert (
        session.scalars(select(RideHrCurve).where(RideHrCurve.workout_id == workout_id)).all() == []
    )
    assert workout.max_hr == original_max_hr
    assert workout.avg_hr == original_avg_hr
    assert session.scalar(select(Workout).where(Workout.workout_id == workout_id)) is not None


def test_store_activity_file_propagates_database_error_with_usable_session(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    workout = _workout(session)
    workout_id = workout.workout_id
    content = _gpx_1hz([(100.0 + index % 40, 120.0 + index % 30) for index in range(60)])

    def fail_with_integrity_error(*args: object, **kwargs: object) -> None:
        session.execute(
            text("INSERT INTO workout_files (workout_id, file_id) VALUES (:workout_id, :file_id)"),
            {"workout_id": workout_id, "file_id": "gpx-1"},
        )

    monkeypatch.setattr(
        "trainhard_hub.domain.ingest.sync.persist_detected_intervals",
        fail_with_integrity_error,
    )
    with (
        caplog.at_level(logging.ERROR, logger="trainhard_hub.domain.ingest.sync"),
        pytest.raises(IntegrityError),
    ):
        store_activity_file(
            session, workout, file_id="gpx-1", file_name="ride.gpx", content=content
        )

    assert "Failed to parse device file" not in caplog.text
    assert "Failed to derive ride from device file" not in caplog.text
    stored = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout_id, WorkoutFile.file_id == "gpx-1"
        )
    )
    assert stored is not None
    assert get_fit_storage().get(stored) == content
    assert session.scalar(select(Workout).where(Workout.workout_id == workout_id)) is not None


def test_store_activity_file_re_derives_ride_for_different_samples(session: Session) -> None:
    workout = _workout(session)
    first_samples = [(100.0 + index % 40, 120.0 + index % 30) for index in range(60)]
    first = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=_gpx_1hz(first_samples),
    )
    assert first is not None
    first_max_hr = first.max_heart_rate

    second_samples = [(150.0 + index % 40, 170.0 + index % 20) for index in range(60)]
    second = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=_gpx_1hz(second_samples),
    )

    assert second is not None
    assert second.max_heart_rate == max(hr for _, hr in second_samples)
    assert second.max_heart_rate != first_max_hr
    assert second.track is not None
    assert first.track is not None
    assert second.track["points"] != first.track["points"]
    expected = track_from_parsed(parse_activity_from_bytes(_gpx_1hz(second_samples)))
    assert second.track["points"] == expected.points
    rides = session.scalars(select(Ride).where(Ride.workout_id == workout.workout_id)).all()
    assert len(rides) == 1


def test_store_activity_file_removes_stale_ride_when_replacement_does_not_parse(
    session: Session,
) -> None:
    workout = _workout(session)
    first = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=_gpx_1hz([(100.0 + index % 40, 120.0 + index % 30) for index in range(60)]),
    )
    assert first is not None
    content = b"not an activity file"

    second = store_activity_file(
        session, workout, file_id="gpx-1", file_name="broken.gpx", content=content
    )

    assert second is None
    assert session.scalars(select(Ride).where(Ride.workout_id == workout.workout_id)).all() == []
    stored = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout.workout_id, WorkoutFile.file_id == "gpx-1"
        )
    )
    assert stored is not None
    assert get_fit_storage().get(stored) == content


def test_backfill_tracks_fills_every_ride_and_can_run_twice(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.domain.ingest.sync import backfill_tracks

    workouts = [_workout(session), _workout(session)]
    rides = [
        store_activity_file(
            session,
            workout,
            file_id="gpx-1",
            file_name="ride.gpx",
            content=_gpx_1hz([(100.0 + index, 120.0) for index in range(60)]),
        )
        for workout in workouts
    ]
    assert all(ride is not None for ride in rides)
    for ride in rides:
        assert ride is not None
        ride.track = None
    session.commit()

    workout_ids = [workout.workout_id for workout in workouts]
    first = backfill_tracks(workout_ids=workout_ids)
    assert first == {
        "considered": 2,
        "computed": 2,
        "skipped": 0,
        "missing": 0,
        "failed": 0,
    }

    session.expire_all()
    stored = session.scalars(select(Ride).where(Ride.workout_id.in_(workout_ids))).all()
    assert len(stored) == 2
    assert all(ride.track is not None for ride in stored)

    def fail_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("an idempotent backfill must not read workout files")

    monkeypatch.setattr(
        "trainhard_hub.infrastructure.storage.ConfiguredFitFileStorage.get", fail_read
    )
    second = backfill_tracks(workout_ids=workout_ids)
    assert second == {
        "considered": 2,
        "computed": 0,
        "skipped": 2,
        "missing": 0,
        "failed": 0,
    }

    for workout in workouts:
        session.delete(workout)
    session.commit()


def test_backfill_tracks_counts_parse_failures(session: Session) -> None:
    from trainhard_hub.domain.ingest.sync import backfill_tracks

    workout = _workout(session)
    ride = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=_gpx_1hz([(100.0, 120.0)]),
    )
    assert ride is not None
    workout_file = session.scalar(
        select(WorkoutFile).where(WorkoutFile.workout_id == workout.workout_id)
    )
    assert workout_file is not None
    ride.track = None
    workout_file.content = b"not an activity file"
    session.commit()

    stats = backfill_tracks(workout_ids=[workout.workout_id])

    assert stats == {"considered": 1, "computed": 0, "skipped": 0, "missing": 0, "failed": 1}
    session.delete(workout)
    session.commit()


def test_store_activity_file_writes_after_work_curve_rows(session: Session) -> None:
    workout = _workout(session)
    content = _gpx_1hz([(220.0, 140.0) for _ in range(14400)])

    ride = store_activity_file(
        session, workout, file_id="gpx-1", file_name="four-hours.gpx", content=content
    )
    assert ride is not None
    after_work = session.scalars(
        select(RidePowerCurveAfterWork).where(RidePowerCurveAfterWork.ride_id == ride.id)
    ).all()
    assert len(after_work) == 25
    assert {row.duration_s for row in after_work} >= {1, 60, 14400}

    content = _gpx_1hz([(180.0, 140.0) for _ in range(14400)])
    replaced = store_activity_file(
        session, workout, file_id="gpx-1", file_name="four-hours.gpx", content=content
    )
    assert replaced is not None
    session.expire_all()
    rows = session.scalars(
        select(RidePowerCurveAfterWork).where(
            RidePowerCurveAfterWork.workout_id == workout.workout_id
        )
    ).all()
    assert len(rows) == 25
    assert all(row.ride_id == replaced.id for row in rows)


def test_backfill_power_curves_after_work_fills_only_missing(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.domain.ingest.sync import backfill_power_curves_after_work

    content = _gpx_1hz([(200.0, 140.0) for _ in range(600)])
    workouts = [_workout(session) for _ in range(2)]
    rides = [
        store_activity_file(
            session, workout, file_id="gpx-1", file_name="ride.gpx", content=content
        )
        for workout in workouts
    ]
    assert all(ride is not None for ride in rides)
    first, second = rides
    assert first is not None and second is not None
    first.power_curve_after_work.clear()
    session.commit()

    workout_ids = [workout.workout_id for workout in workouts]
    stats = backfill_power_curves_after_work(workout_ids=workout_ids)
    assert stats == {"considered": 2, "computed": 1, "skipped": 1, "missing": 0}

    session.expire_all()
    for ride in rides:
        rows = session.scalars(
            select(RidePowerCurveAfterWork).where(RidePowerCurveAfterWork.ride_id == ride.id)
        ).all()
        assert rows

    def fail_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("an idempotent backfill must not read workout files")

    monkeypatch.setattr(
        "trainhard_hub.infrastructure.storage.ConfiguredFitFileStorage.get", fail_read
    )
    second_run = backfill_power_curves_after_work(workout_ids=workout_ids)
    assert second_run == {"considered": 2, "computed": 0, "skipped": 2, "missing": 0}

    for workout in workouts:
        session.delete(workout)
    session.commit()


def test_backfill_power_curves_after_work_counts_missing_files(session: Session) -> None:
    from trainhard_hub.domain.ingest.sync import backfill_power_curves_after_work

    workout = _workout(session)
    ride = store_activity_file(
        session,
        workout,
        file_id="gpx-1",
        file_name="ride.gpx",
        content=_gpx_1hz([(200.0, 140.0) for _ in range(600)]),
    )
    assert ride is not None
    ride.power_curve_after_work.clear()
    stored = session.scalar(select(WorkoutFile).where(WorkoutFile.workout_id == workout.workout_id))
    assert stored is not None
    stored.content = None
    session.commit()

    stats = backfill_power_curves_after_work(workout_ids=[workout.workout_id])

    assert stats == {"considered": 1, "computed": 0, "skipped": 0, "missing": 1}
    session.delete(workout)
    session.commit()
