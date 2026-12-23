from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest
from trainhard.analytics import series_from_segments
from trainhard_hub.domain.workouts import align
from trainhard_hub.domain.workouts.templates import (
    CadenceTarget,
    ExpandedBlockLayoutStep,
    PowerTarget,
    TimeEnd,
)
from trainhard_hub.infrastructure.database.models import Workout

START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)


def _step(duration_s: int, watts: float, cadence: int | None = None) -> ExpandedBlockLayoutStep:
    return ExpandedBlockLayoutStep(
        duration_s=duration_s,
        end=TimeEnd(duration_s=duration_s),
        power=PowerTarget(basis="watts", value=watts),
        resolved_watts=watts,
        pct_ftp=0.5,
        cadence=None if cadence is None else CadenceTarget(target=cadence),
    )


def _hour(i2: int, i3: int, i4: int) -> np.ndarray:
    return series_from_segments([i2, i3, i4], [171.0, 210.0, 240.0])


def _align(
    observed: np.ndarray,
    steps: list[ExpandedBlockLayoutStep],
    monkeypatch: pytest.MonkeyPatch,
    *,
    cadence: np.ndarray | None = None,
) -> align.LayoutMatch:
    monkeypatch.setattr(align, "expanded_steps_for_workout", lambda session, workout: steps)
    monkeypatch.setattr(align, "structured_steps_for_workout", lambda session, workout: steps)
    monkeypatch.setattr(
        align, "source_layout_for_workout", lambda session, workout: (None, 250.0, 300.0)
    )
    records = []
    for index, power in enumerate(observed):
        row = {"timestamp": START + timedelta(seconds=index), "power": float(power)}
        if cadence is not None and np.isfinite(cadence[index]):
            row["cadence"] = float(cadence[index])
        records.append(row)
    workout = Workout(
        workout_id=uuid4().int % 9_000_000_000,
        athlete_id=uuid4(),
        workout_day=START.date(),
        completed=True,
    )
    return align.align_workout_layout(None, workout, records, START)


def _ar1(size: int, sd: float, phi: float, rng: np.random.Generator) -> np.ndarray:
    innovations = rng.normal(0.0, sd * np.sqrt(1.0 - phi**2), size)
    values = np.empty(size)
    values[0] = rng.normal(0.0, sd)
    for index in range(1, size):
        values[index] = phi * values[index - 1] + innovations[index]
    return values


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


def test_selection_prefers_rigid_for_noisy_exact_near_tie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = [(1800, 171.0), (1200, 210.0), (600, 240.0)]
    steps = [_step(duration, watts) for duration, watts in spec]
    observed = np.concatenate(
        [np.full(90, 105.0)]
        + [np.full(duration, watts) for duration, watts in spec]
        + [np.full(40, 105.0)]
    )
    observed = np.clip(
        observed + _ar1(observed.size, 15.0, 0.9, np.random.default_rng(52)), 0.0, None
    )

    match = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "rigid"
    assert match.offset == 90


@pytest.mark.parametrize(("effort_cadence", "recovery_cadence"), [(45, 100), (110, 90)])
def test_selection_uses_prescribed_cadence(
    monkeypatch: pytest.MonkeyPatch, effort_cadence: int, recovery_cadence: int
) -> None:
    spec = (
        [(1200, 172.5, 90)]
        + [(300, 210.0, effort_cadence), (300, 172.5, recovery_cadence)] * 6
        + [(900, 172.5, 90)]
    )
    steps = [_step(duration, watts, cadence) for duration, watts, cadence in spec]
    power = np.concatenate(
        [np.full(300, 120.0)]
        + [np.full(duration, 190.0 if watts == 210.0 else watts) for duration, watts, _ in spec]
        + [np.full(300, 120.0)]
    )
    cadence = np.concatenate(
        [np.full(300, 85.0)]
        + [np.full(duration, target) for duration, _, target in spec]
        + [np.full(300, 85.0)]
    )
    rng = np.random.default_rng(1015)
    observed = np.clip(power + _ar1(power.size, 20.0, 0.95, rng), 0.0, None)
    observed_cadence = cadence + rng.normal(0.0, 3.0, cadence.size)

    match = _align(observed, steps, monkeypatch, cadence=observed_cadence)

    assert match.matched
    assert match.mode == "rigid"
    assert match.offset == 300


@pytest.mark.parametrize(
    ("spec", "scale", "cooldown_watts"),
    [
        ([(1800, 171.0), (1200, 210.0), (600, 240.0)] * 3, 1.10, 215.0),
        (
            [(1200, 172.5)] + [(300, 210.0), (300, 172.5)] * 6 + [(900, 172.5)],
            1.08,
            150.0,
        ),
    ],
)
def test_drifted_cooldown_keeps_elastic_bounds(
    monkeypatch: pytest.MonkeyPatch,
    spec: list[tuple[int, float]],
    scale: float,
    cooldown_watts: float,
) -> None:
    durations = [round(duration * scale) for duration, _ in spec]
    steps = [_step(duration, watts) for duration, watts in spec]
    observed = np.concatenate(
        [np.full(300, 110.0)]
        + [np.full(duration, watts) for duration, (_, watts) in zip(durations, spec, strict=True)]
        + [np.full(600, cooldown_watts)]
    )
    observed = np.clip(
        observed + np.random.default_rng(0).normal(0.0, 12.5, observed.size), 0.0, None
    )
    truth = np.cumsum([300, *durations])

    match = _align(observed, steps, monkeypatch)

    assert match.matched
    assert match.mode == "elastic"
    assert match.bounds is not None
    assert np.max(np.abs(np.asarray(match.bounds) - truth)) <= 10


def test_constant_cadence_does_not_bias_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    spec = [(1800, 171.0), (1200, 210.0), (600, 240.0)] * 2
    durations = [round(duration * 1.10) for duration, _ in spec]
    steps = [_step(duration, watts, 90) for duration, watts in spec]
    base = np.concatenate(
        [np.full(300, 110.0)]
        + [np.full(duration, watts) for duration, (_, watts) in zip(durations, spec, strict=True)]
        + [np.full(600, 120.0)]
    )
    rng = np.random.default_rng(0)
    observed = np.clip(base + rng.normal(0.0, 12.5, base.size), 0.0, None)
    observed_cadence = 84.0 + 0.04 * (base - 180.0) + _ar1(base.size, 4.0, 0.95, rng)
    truth = np.cumsum([300, *durations])

    match = _align(observed, steps, monkeypatch, cadence=observed_cadence)

    assert match.matched
    assert match.mode == "elastic"
    assert match.bounds is not None
    assert np.max(np.abs(np.asarray(match.bounds) - truth)) <= 10
