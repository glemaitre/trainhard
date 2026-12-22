"""`store_activity_file` persists one workout file and everything derived from it."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    RideHrCurve,
    RidePowerCurve,
    Workout,
    WorkoutFile,
)
from trainhard_hub.infrastructure.storage import get_fit_storage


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
    athlete = Athlete(id=uuid4(), first_name="Demo")
    session.add(athlete)
    session.flush()
    workout_id = uuid4().int % 10**9
    workout = Workout(workout_id=workout_id, athlete_id=athlete.id, workout_day=date(2026, 3, 12))
    session.add(workout)
    session.flush()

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
            WorkoutFile.workout_id == workout_id, WorkoutFile.file_id == "gpx-1"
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
