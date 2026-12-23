"""A generated intervals ride aligns against a real catalog layout. Needs Postgres."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from trainhard.analytics import build_1hz_hr_series
from trainhard.io import parse_activity_from_bytes
from trainhard_hub.devtools.synthetic import RideProfile, generate_gpx
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.domain.workouts.templates import expand_block_layout, parse_block_layout
from trainhard_hub.infrastructure.database.models import Workout, WorkoutSessionTemplate
from trainhard_hub.infrastructure.database.session import session_scope

FTP_WATTS = 250.0
MAP_WATTS = 300.0
LEAD_IN_S = 300
DEMO_WORKOUT_ID_MIN = 9_000_000_000
START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


@pytest.mark.parametrize(
    "template_id",
    ["grappe-session-07", "grappe-session-08", "grappe-session-12"],
)
def test_generated_intervals_ride_aligns_with_catalog_layout(
    client: TestClient, registered_user: dict[str, str], template_id: str
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    thresholds = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": FTP_WATTS,
            "ftp_source": "manual",
            "map_watts": MAP_WATTS,
            "map_source": "manual",
            "threshold_effective_on": date.today().isoformat(),
        },
    )
    assert thresholds.status_code == 200, thresholds.text

    with session_scope() as session:
        template = session.get(WorkoutSessionTemplate, template_id)
        assert template is not None
        layout = parse_block_layout(template.block_layout)

    steps = expand_block_layout(layout, ftp_watts=FTP_WATTS, map_watts=MAP_WATTS)
    content = generate_gpx(
        RideProfile(
            name="intervals",
            duration_s=LEAD_IN_S + sum(step.duration_s for step in steps),
            ftp_watts=FTP_WATTS,
            map_watts=MAP_WATTS,
            block_layout=layout,
            lead_in_s=LEAD_IN_S,
        ),
        start=START,
        seed=2026,
    )

    workout_id = DEMO_WORKOUT_ID_MIN + uuid4().int % 1_000_000_000
    with session_scope() as session:
        workout = Workout(
            workout_id=workout_id,
            athlete_id=UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
            template_id=template_id,
        )
        session.add(workout)
        session.flush()
        ride = store_activity_file(
            session,
            workout,
            file_id="synthetic-1",
            file_name="synthetic.gpx",
            content=content,
            content_type="application/gpx+xml",
        )
    assert ride is not None

    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    body = track.json()
    assert body["layout_matched"] is True
    assert body["layout_match_score"] > 0.9
    assert body["layout_offset_s"] == pytest.approx(LEAD_IN_S, abs=3)

    # A match score alone does not prove placement: check each prescribed step
    # window starts where the step does. Leading and trailing windows carry no
    # step group and are ignored.
    detected = body["detected_laps"]
    assert detected[0]["step_group"] is None
    assert detected[0]["start_t"] == pytest.approx(0.0, abs=1.0)

    step_laps = [row for row in detected if row["step_group"] is not None]
    assert len(step_laps) == len(steps)
    offset = LEAD_IN_S
    for row, step in zip(step_laps, steps, strict=True):
        assert row["start_t"] == pytest.approx(offset, abs=3.0)
        offset += step.duration_s


@pytest.mark.usefixtures("engine")
def test_hardest_catalog_ride_respects_athlete_hr_max() -> None:
    with session_scope() as session:
        template = session.get(WorkoutSessionTemplate, "grappe-session-10")
        assert template is not None
        layout = parse_block_layout(template.block_layout)

    ftp_watts = 305.0
    map_watts = 380.0
    hr_max_bpm = 180.0
    steps = expand_block_layout(layout, ftp_watts=ftp_watts, map_watts=map_watts)
    parsed = parse_activity_from_bytes(
        generate_gpx(
            RideProfile(
                name="intervals",
                duration_s=LEAD_IN_S + sum(step.duration_s for step in steps),
                ftp_watts=ftp_watts,
                map_watts=map_watts,
                hr_max_bpm=hr_max_bpm,
                block_layout=layout,
                lead_in_s=LEAD_IN_S,
            ),
            start=START,
            seed=2026,
        )
    )
    heart_rate = build_1hz_hr_series(parsed.records, parsed.start_time)

    assert hr_max_bpm - 15.0 <= heart_rate.max() <= hr_max_bpm
    assert (heart_rate >= hr_max_bpm - 1).sum() < 10
