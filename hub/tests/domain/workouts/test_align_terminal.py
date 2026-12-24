from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest
from trainhard_hub.domain.workouts import align
from trainhard_hub.domain.workouts.templates import (
    ExpandedBlockLayoutStep,
    PowerTarget,
    TimeEnd,
)
from trainhard_hub.infrastructure.database.models import Workout

START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
GRID_S = 10
CH = [(1800, 171.0), (1200, 210.0), (600, 240.0)]
S11 = [(1200, 172.5)] + [(300, 210.0), (300, 172.5)] * 6 + [(900, 172.5)]


def _step(duration_s: int, watts: float) -> ExpandedBlockLayoutStep:
    return ExpandedBlockLayoutStep(
        duration_s=duration_s,
        end=TimeEnd(duration_s=duration_s),
        power=PowerTarget(basis="watts", value=watts),
        resolved_watts=watts,
        pct_ftp=0.5,
    )


def _align(
    observed: np.ndarray,
    steps: list[ExpandedBlockLayoutStep],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[align.LayoutMatch, list[align.DetectedInterval]]:
    monkeypatch.setattr(align, "expanded_steps_for_workout", lambda session, workout: steps)
    monkeypatch.setattr(align, "structured_steps_for_workout", lambda session, workout: steps)
    monkeypatch.setattr(
        align, "source_layout_for_workout", lambda session, workout: (None, 250.0, 300.0)
    )
    records = [
        {"timestamp": START + timedelta(seconds=index), "power": float(power)}
        for index, power in enumerate(observed)
    ]
    workout = Workout(
        workout_id=uuid4().int % 9_000_000_000,
        athlete_id=uuid4(),
        workout_day=START.date(),
        completed=True,
    )
    match = align.align_workout_layout(None, workout, records, START)
    detected = align.detected_interval_summaries(None, workout, records, START, match)
    return match, detected


@pytest.mark.parametrize(
    ("spec", "scale", "tail_s", "tail_watts", "seed", "expected_bounds", "truth_end"),
    [
        pytest.param(
            S11,
            1.08,
            0,
            None,
            1,
            [
                300,
                1600,
                1920,
                2240,
                2570,
                2890,
                3220,
                3540,
                3860,
                4190,
                4510,
                4840,
                5160,
                5430,
                6456,
            ],
            6456,
            id="s11-no-tail",
        ),
        pytest.param(
            CH,
            1.10,
            0,
            None,
            2,
            [300, 2280, 3600, 4260],
            4260,
            id="critical-hour-no-tail",
        ),
        pytest.param(
            S11,
            1.08,
            600,
            150.0,
            0,
            [
                300,
                1600,
                1920,
                2240,
                2570,
                2890,
                3220,
                3540,
                3870,
                4190,
                4510,
                4840,
                5160,
                5480,
                6460,
            ],
            6456,
            id="s11-cooldown",
        ),
        pytest.param(
            CH,
            1.10,
            600,
            215.0,
            0,
            [300, 2280, 3600, 4260],
            4260,
            id="critical-hour-cooldown",
        ),
        pytest.param(
            CH * 3,
            1.10,
            600,
            215.0,
            0,
            [300, 2280, 3600, 4260, 6240, 7560, 8220, 10200, 11520, 12180],
            12180,
            id="critical-hour-x3-cooldown",
        ),
    ],
)
def test_post_fit_terminal_bound_and_detected_laps(
    monkeypatch: pytest.MonkeyPatch,
    spec: list[tuple[int, float]],
    scale: float,
    tail_s: int,
    tail_watts: float | None,
    seed: int,
    expected_bounds: list[int],
    truth_end: int,
) -> None:
    durations = [round(duration * scale) for duration, _ in spec]
    steps = [_step(duration, watts) for duration, watts in spec]
    observed = np.concatenate(
        [np.full(300, 110.0)]
        + [np.full(duration, watts) for duration, (_, watts) in zip(durations, spec, strict=True)]
        + ([np.full(tail_s, tail_watts)] if tail_s else [])
    )
    observed = np.clip(
        observed + np.random.default_rng(seed).normal(0.0, 12.5, observed.size),
        0.0,
        None,
    )

    match, detected = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "elastic"
    assert match.offset == 300
    assert match.bounds == tuple(expected_bounds)
    assert abs(match.bounds[-1] - truth_end) <= GRID_S
    assert all(bound % GRID_S == 0 for bound in match.bounds[:-1])

    grouped_indices = [index for index, row in enumerate(detected) if row.step_group is not None]
    assert grouped_indices
    first = detected[grouped_indices[0]].summary
    last_index = grouped_indices[-1]
    last = detected[last_index].summary
    assert first.start_s == 300
    assert last.end_s == expected_bounds[-1]
    trailing = [row for row in detected[last_index + 1 :] if row.step_group is None]
    if tail_s == 0:
        assert match.bounds[-1] == observed.size
        assert trailing == []
    else:
        assert match.bounds[-1] < observed.size
        assert len(trailing) == 1
        assert trailing[0].summary.start_s == expected_bounds[-1]
        assert trailing[0].summary.end_s == observed.size


def test_ragged_no_tail_has_no_trailing_detected_lap(monkeypatch: pytest.MonkeyPatch) -> None:
    durations = [round(duration * 1.08) for duration, _ in S11]
    steps = [_step(duration, watts) for duration, watts in S11]
    observed = np.concatenate(
        [np.full(300, 110.0)]
        + [np.full(duration, watts) for duration, (_, watts) in zip(durations, S11, strict=True)]
    )
    observed = np.clip(
        observed + np.random.default_rng(1).normal(0.0, 12.5, observed.size),
        0.0,
        None,
    )

    match, detected = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "elastic"
    assert observed.size % GRID_S != 0
    grouped_indices = [index for index, row in enumerate(detected) if row.step_group is not None]
    last_index = grouped_indices[-1]
    trailing = [row for row in detected[last_index + 1 :] if row.step_group is None]
    assert trailing == []
    assert match.bounds[-1] == observed.size
