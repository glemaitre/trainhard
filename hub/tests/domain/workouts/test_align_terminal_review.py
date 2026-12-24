from __future__ import annotations

import math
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
CH = [(1800, 171.0), (1200, 210.0), (600, 240.0)]
S11 = [(1200, 172.5)] + [(300, 210.0), (300, 172.5)] * 6 + [(900, 172.5)]


def _step(duration: int, watts: float) -> ExpandedBlockLayoutStep:
    return ExpandedBlockLayoutStep(
        duration_s=duration,
        end=TimeEnd(duration_s=duration),
        power=PowerTarget(basis="watts", value=watts),
        resolved_watts=watts,
        pct_ftp=0.5,
    )


def _ar1(size: int, rho: float, sd: float, rng: np.random.Generator) -> np.ndarray:
    innovations = rng.normal(0.0, sd * math.sqrt(1.0 - rho**2), size)
    values = np.empty(size)
    values[0] = rng.normal(0.0, sd)
    for index in range(1, size):
        values[index] = rho * values[index - 1] + innovations[index]
    return values


def _build(
    spec: list[tuple[int, float]],
    scale: float,
    tail: tuple[tuple[int, float], ...],
    noise: tuple,
    seed: int,
    fade: tuple[float, int] | None = None,
) -> tuple[np.ndarray, int]:
    durations = [round(duration * scale) for duration, _ in spec]
    effort = np.concatenate(
        [np.full(300, 110.0)]
        + [np.full(duration, watts) for duration, (_, watts) in zip(durations, spec, strict=True)]
    )
    truth = effort.size
    if fade is not None:
        fraction, seconds = fade
        effort[-seconds:] *= np.linspace(1.0, 1.0 - fraction, seconds)
    observed = np.concatenate([effort] + [np.full(duration, watts) for duration, watts in tail])
    rng = np.random.default_rng(seed)
    kind, sd, *rest = noise
    observed = observed + (
        rng.normal(0.0, sd, observed.size)
        if kind == "iid"
        else _ar1(observed.size, rest[0], sd, rng)
    )
    return np.clip(observed, 0.0, None), truth


def _align(observed: np.ndarray, spec: list[tuple[int, float]], monkeypatch):
    steps = [_step(duration, watts) for duration, watts in spec]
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
    (
        "spec",
        "scale",
        "tail",
        "noise",
        "seed",
        "fade",
        "mode",
        "offset",
        "bounds",
        "error",
        "trailing",
    ),
    [
        pytest.param(
            CH * 3,
            1.10,
            ((600, 215.0),),
            ("ar", 20, 0.9),
            4,
            None,
            "elastic",
            110,
            [110, 2280, 3740, 4260, 6240, 7560, 8220, 10200, 11230, 11800],
            -380,
            [(11800.0, 12780.0)],
            id="chx3-cooldown-cap",
        ),
        pytest.param(
            CH,
            1.10,
            ((1800, 235.0),),
            ("ar", 20, 0.9),
            2,
            None,
            "elastic",
            300,
            [300, 2290, 3600, 4100],
            -160,
            [(4100.0, 6060.0)],
            id="long-tail-cap",
        ),
        pytest.param(
            CH,
            1.10,
            ((600, 240.0),),
            ("iid", 12.5),
            0,
            None,
            "elastic",
            300,
            [300, 2280, 3600, 4220],
            -40,
            [(4220.0, 4860.0)],
            id="same-mean-tail-cap",
        ),
        pytest.param(
            S11,
            1.08,
            ((300, 172.5),),
            ("iid", 12.5),
            0,
            None,
            "elastic",
            300,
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
                5430,
                6220,
            ],
            -236,
            [(6220.0, 6756.0)],
            id="s11-same-mean-tail-cap",
        ),
        pytest.param(
            CH,
            1.10,
            (),
            ("ar", 20, 0.9),
            5,
            (0.05, 120),
            "elastic",
            300,
            [300, 2390, 3600, 4260],
            0,
            [],
            id="select-before-terminal-extension",
        ),
    ],
)
def test_review_terminal_shapes(
    monkeypatch: pytest.MonkeyPatch,
    spec: list[tuple[int, float]],
    scale: float,
    tail: tuple[tuple[int, float], ...],
    noise: tuple,
    seed: int,
    fade: tuple[float, int] | None,
    mode: str,
    offset: int,
    bounds: list[int],
    error: int,
    trailing: list[tuple[float, float]],
) -> None:
    observed, truth = _build(spec, scale, tail, noise, seed, fade)

    match, detected = _align(observed, spec, monkeypatch)

    assert match.matched
    assert match.mode == mode
    assert match.offset == offset
    assert match.bounds == tuple(bounds)
    grouped_indices = [index for index, row in enumerate(detected) if row.step_group is not None]
    last_index = grouped_indices[-1]
    assert detected[last_index].summary.end_s == truth + error
    actual_trailing = [
        (row.summary.start_s, row.summary.end_s)
        for row in detected[last_index + 1 :]
        if row.step_group is None
    ]
    assert actual_trailing == trailing
