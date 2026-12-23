from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest
from trainhard.analytics import series_from_segments
from trainhard_hub.domain.workouts import align
from trainhard_hub.domain.workouts.templates import (
    ExpandedBlockLayoutStep,
    PowerTarget,
    TimeEnd,
)
from trainhard_hub.infrastructure.database.models import Workout

START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)


def _step(duration_s: int, watts: float) -> ExpandedBlockLayoutStep:
    return ExpandedBlockLayoutStep(
        duration_s=duration_s,
        end=TimeEnd(duration_s=duration_s),
        power=PowerTarget(basis="watts", value=watts),
        resolved_watts=watts,
        pct_ftp=0.5,
    )


def _hour(i2: int, i3: int, i4: int) -> np.ndarray:
    return series_from_segments([i2, i3, i4], [171.0, 210.0, 240.0])


def _align(
    observed: np.ndarray,
    steps: list[ExpandedBlockLayoutStep],
    monkeypatch: pytest.MonkeyPatch,
) -> align.LayoutMatch:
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
    return align.align_workout_layout(None, workout, records, START)


def test_selection_keeps_genuinely_stretched_and_shrunk_zones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed = np.concatenate([np.full(50, 110.0), _hour(1620, 1380, 540), np.full(30, 110.0)])
    steps = [_step(1800, 171.0), _step(1200, 210.0), _step(600, 240.0)]

    match = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "elastic"
    assert match.bounds == (50, 1670, 3050, 3590)


def test_selection_keeps_accumulated_hourly_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    hours = [_hour(1980, 1200, 600) for _ in range(3)]
    observed = np.concatenate([np.full(80, 100.0), *hours, np.full(60, 100.0)])
    steps = [
        _step(duration, watts)
        for duration, watts in [(1800, 171.0), (1200, 210.0), (600, 240.0)] * 3
    ]

    match = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "elastic"
    assert match.bounds == (80, 2060, 3260, 3860, 5840, 7040, 7640, 9620, 10820, 11420)


def test_selection_prefers_rigid_for_an_exact_common_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed = np.concatenate([np.full(90, 110.0), _hour(1800, 1200, 600), np.full(40, 110.0)])
    steps = [_step(1800, 171.0), _step(1200, 210.0), _step(600, 240.0)]

    match = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "rigid"
    assert match.offset == 90
