"""Per-ride mean-max heart-rate curve computation.

Same rolling-mean + histogram idea as the power curve, with 1 bpm bins
from 0–250. Non-physiological samples (<40 or >230 bpm) are dropped
before the 1 Hz series is built; gaps are forward-filled for at most
5 seconds so a dropped strap does not invent a long fake plateau.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from trainhard.analytics._power_curve import DURATIONS_S, enforce_monotonic_decreasing

HR_MIN_BPM: float = 40.0
HR_MAX_BPM: float = 230.0
BIN_WIDTH_BPM: int = 1
BIN_MAX_BPM: int = 250
BIN_EDGES: np.ndarray = np.arange(0, BIN_MAX_BPM + BIN_WIDTH_BPM, BIN_WIDTH_BPM, dtype=np.int64)
BIN_CENTERS: np.ndarray = (BIN_EDGES[:-1] + BIN_EDGES[1:]) / 2.0
NBINS: int = len(BIN_EDGES) - 1
GAP_FILL_S: int = 5


@dataclass
class HrCurvePoint:
    duration_s: int
    max_hr: float
    samples_count: int
    histogram: list[int]


def has_hr_data(records: list[dict[str, Any]]) -> bool:
    for row in records:
        value = _hr_value(row)
        if value is not None:
            return True
    return False


def _hr_value(row: dict[str, Any]) -> float | None:
    raw = row.get("heart_rate")
    if raw is None:
        raw = row.get("hr")
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value < HR_MIN_BPM or value > HR_MAX_BPM:
        return None
    return value


def build_1hz_hr_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
) -> np.ndarray:
    """Contiguous 1 Hz heart-rate series, or empty if none is usable."""
    if not records or start_time is None:
        return np.array([], dtype=np.float64)

    rows: list[tuple[int, float]] = []
    for row in records:
        ts = row.get("timestamp")
        hr = _hr_value(row)
        if not isinstance(ts, datetime) or hr is None:
            continue
        t = int(round((ts - start_time).total_seconds()))
        if t < 0:
            continue
        rows.append((t, hr))

    if not rows:
        return np.array([], dtype=np.float64)

    frame = (
        pd.DataFrame(rows, columns=["t", "hr"])
        .drop_duplicates(subset="t", keep="last")
        .set_index("t")
        .sort_index()
    )
    t_max = int(frame.index.max())
    series = frame["hr"].reindex(pd.RangeIndex(0, t_max + 1, name="t"))
    filled = series.ffill(limit=GAP_FILL_S)
    return filled.to_numpy(dtype=np.float64)


def compute_hr_curve(
    hr_1hz: np.ndarray,
    durations: tuple[int, ...] = DURATIONS_S,
) -> list[HrCurvePoint]:
    """Max and histogram of t-second rolling-mean HR for each duration ``t``.

    Parameters
    ----------
    hr_1hz : ndarray
        Contiguous 1 Hz heart-rate series from :func:`build_1hz_hr_series`.
    durations : tuple of int, optional
        Window lengths in seconds. Defaults to :data:`DURATIONS_S`.

    Returns
    -------
    list of HrCurvePoint
        One point per duration that fits in the series.
    """
    if hr_1hz.size == 0:
        return []
    series = pd.Series(hr_1hz)
    out: list[HrCurvePoint] = []
    for t in durations:
        if hr_1hz.size < t:
            continue
        rolling = series.rolling(window=t, min_periods=t).mean().dropna()
        if rolling.empty:
            continue
        values = rolling.to_numpy(dtype=np.float64)
        hist, _ = np.histogram(values, bins=BIN_EDGES)
        out.append(
            HrCurvePoint(
                duration_s=int(t),
                max_hr=float(values.max()),
                samples_count=int(values.size),
                histogram=hist.astype(int).tolist(),
            )
        )
    out.sort(key=lambda p: p.duration_s)
    capped = enforce_monotonic_decreasing([point.max_hr for point in out])
    for point, value in zip(out, capped, strict=True):
        point.max_hr = value
    return out
