"""`store_activity_file` persists one workout file and everything derived from it."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideHrCurve,
    RidePowerCurve,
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
