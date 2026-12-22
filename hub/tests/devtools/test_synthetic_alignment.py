"""A generated intervals ride aligns against a real catalog layout. Needs Postgres."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from trainhard_hub.devtools.synthetic import RideProfile, generate_gpx
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.domain.workouts.templates import expand_block_layout, parse_block_layout
from trainhard_hub.infrastructure.database.models import Workout, WorkoutSessionTemplate
from trainhard_hub.infrastructure.database.session import session_scope

# Short MAP steps, so alignment runs rigid (long steps switch to elastic, which
# stretches the first window into the lead-in).
TEMPLATE_ID = "grappe-session-08"
FTP_WATTS = 250.0
MAP_WATTS = 300.0
LEAD_IN_S = 300
DEMO_WORKOUT_ID_MIN = 9_000_000_000
START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def test_generated_intervals_ride_aligns_with_catalog_layout(
    client: TestClient, registered_user: dict[str, str]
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
        template = session.get(WorkoutSessionTemplate, TEMPLATE_ID)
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
            template_id=TEMPLATE_ID,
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

    # One leading window plus one window per prescribed step.
    detected = body["detected_laps"]
    assert len(detected) == len(steps) + 1
    assert detected[0]["step_group"] is None
    assert detected[0]["start_t"] == pytest.approx(0.0, abs=1.0)

    offset = LEAD_IN_S
    for row, step in zip(detected[1:], steps, strict=True):
        assert row["start_t"] == pytest.approx(offset, abs=3.0)
        assert row["step_group"] is not None
        assert row["total_elapsed_time_s"] == pytest.approx(step.duration_s, abs=3.0)
        offset += step.duration_s
    assert len({row["step_group"] for row in detected[1:]}) == len(
        {round(step.resolved_watts, 1) for step in steps}
    )
