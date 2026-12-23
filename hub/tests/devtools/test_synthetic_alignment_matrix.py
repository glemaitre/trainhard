"""Catalog-wide alignment regressions for warm-up and ride-ending shapes."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import numpy as np
import pytest
from sqlalchemy.orm import Session
from trainhard.io import parse_activity_from_bytes
from trainhard_hub.devtools import synthetic
from trainhard_hub.devtools.synthetic import RideProfile, generate_gpx
from trainhard_hub.domain.workouts import align
from trainhard_hub.domain.workouts.templates import expand_block_layout, parse_block_layout
from trainhard_hub.infrastructure.database.models import Workout, WorkoutSessionTemplate

FTP_WATTS = 250.0
MAP_WATTS = 300.0
GRID_S = 10
LEAD_IN_S = 300
COOLDOWN_S = 600
START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
MULTI_STEP_RIDE_TYPES = [
    "grappe-session-04",
    "grappe-session-05",
    "grappe-session-06",
    "grappe-session-07",
    "grappe-session-08",
    "grappe-session-09",
    "grappe-session-10",
    "grappe-session-11",
    "grappe-session-12",
    "grappe-session-13",
    "grappe-session-17",
    "grappe-session-18",
    "grappe-session-19",
]


@pytest.mark.parametrize("template_id", MULTI_STEP_RIDE_TYPES)
@pytest.mark.parametrize("warm_up", ["edged", "no-edge"])
@pytest.mark.parametrize("ending", ["none", "cooldown"])
def test_catalog_alignment_boundaries(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    template_id: str,
    warm_up: str,
    ending: str,
) -> None:
    template = session.get(WorkoutSessionTemplate, template_id)
    assert template is not None
    layout = parse_block_layout(template.block_layout)
    steps = expand_block_layout(layout, ftp_watts=FTP_WATTS, map_watts=MAP_WATTS)
    effort_end = LEAD_IN_S + sum(step.duration_s for step in steps)
    duration_s = effort_end + (COOLDOWN_S if ending == "cooldown" else 0)

    monkeypatch.setattr(
        align, "_thresholds_on_day", lambda session, workout: (FTP_WATTS, MAP_WATTS)
    )
    if warm_up == "no-edge":
        monkeypatch.setattr(
            synthetic,
            "_lead_in",
            lambda first_watts, ftp, seconds: np.linspace(
                0.45 * ftp, first_watts, seconds, endpoint=False
            ),
        )

    original_targets = synthetic._interval_targets

    def targets_with_easy_cooldown(profile: RideProfile) -> tuple[np.ndarray, np.ndarray]:
        power, cadence = original_targets(profile)
        expanded = expand_block_layout(
            profile.block_layout, ftp_watts=profile.ftp_watts, map_watts=profile.map_watts
        )
        prescribed_end = profile.lead_in_s + sum(step.duration_s for step in expanded)
        if prescribed_end < profile.duration_s:
            power[prescribed_end:] = 0.5 * profile.ftp_watts
        return power, cadence

    monkeypatch.setattr(synthetic, "_interval_targets", targets_with_easy_cooldown)
    content = generate_gpx(
        RideProfile(
            name="intervals",
            duration_s=duration_s,
            ftp_watts=FTP_WATTS,
            map_watts=MAP_WATTS,
            block_layout=layout,
            lead_in_s=LEAD_IN_S,
        ),
        start=START,
        seed=2026,
    )
    parsed = parse_activity_from_bytes(content)
    workout = Workout(
        workout_id=uuid4().int % 9_000_000_000,
        athlete_id=uuid4(),
        workout_day=START.date(),
        completed=True,
        template_id=template_id,
    )

    match = align.align_workout_layout(session, workout, parsed.records, parsed.start_time)
    detected = align.detected_interval_summaries(
        session, workout, parsed.records, parsed.start_time, match
    )

    assert match.matched
    grouped_indices = [index for index, row in enumerate(detected) if row.step_group is not None]
    assert grouped_indices
    first = detected[grouped_indices[0]].summary
    last_index = grouped_indices[-1]
    last = detected[last_index].summary
    assert first.start_s == pytest.approx(LEAD_IN_S, abs=GRID_S)
    assert last.end_s == pytest.approx(effort_end, abs=GRID_S)

    trailing = detected[last_index + 1 :]
    if ending == "none":
        assert not trailing
    else:
        assert len(trailing) == 1
        assert trailing[0].step_group is None
        assert trailing[0].summary.start_s == pytest.approx(effort_end, abs=GRID_S)
        assert trailing[0].summary.end_s == pytest.approx(duration_s, abs=1.0)
