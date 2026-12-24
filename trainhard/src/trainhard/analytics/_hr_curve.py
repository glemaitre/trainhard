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

#: Minimum accepted heart-rate sample in beats per minute (bpm).
HR_MIN_BPM: float = 40.0
#: Maximum accepted heart-rate sample in beats per minute (bpm).
HR_MAX_BPM: float = 230.0
#: Heart-rate histogram bin width in bpm. Changing it invalidates stored histograms.
BIN_WIDTH_BPM: int = 1
#: Upper heart-rate histogram edge in bpm. Changing it invalidates stored histograms.
BIN_MAX_BPM: int = 250
#: Heart-rate histogram edges in bpm: 251 edges from 0 through 250 in 1 bpm steps.
#: Changing them invalidates stored histograms.
BIN_EDGES: np.ndarray = np.arange(0, BIN_MAX_BPM + BIN_WIDTH_BPM, BIN_WIDTH_BPM, dtype=np.int64)
#: The 250 heart-rate histogram bin centers in bpm, from 0.5 through 249.5 in
#: 1 bpm steps.
BIN_CENTERS: np.ndarray = (BIN_EDGES[:-1] + BIN_EDGES[1:]) / 2.0
#: Number of heart-rate histogram bins. Changing it invalidates stored histograms.
NBINS: int = len(BIN_EDGES) - 1
#: Maximum number of missing seconds forward-filled in a 1 Hz heart-rate series.
GAP_FILL_S: int = 5


@dataclass
class HrCurvePoint:
    """Store the heart-rate curve statistics for one duration.

    Contain the peak rolling-mean heart rate and the distribution of all
    rolling means for a single window length.

    Attributes
    ----------
    duration_s : int
        Rolling-window duration in seconds.
    max_hr : float
        Maximum rolling-mean heart rate in beats per minute (bpm), capped to
        preserve monotonicity across ascending durations.
    samples_count : int
        Number of finite rolling-mean windows contributing to the point.
    histogram : list[int]
        Counts in the fixed heart-rate bins, with one count per bin.
    """

    duration_s: int
    max_hr: float
    samples_count: int
    histogram: list[int]


def has_hr_data(records: list[dict[str, Any]]) -> bool:
    """Return whether any record contains a usable heart-rate sample.

    Read ``heart_rate`` and then the ``hr`` fallback. Accept numeric values
    from 40 through 230 bpm inclusive and ignore missing or invalid values.

    Parameters
    ----------
    records : list[dict[str, Any]]
        Per-record dictionaries from a parsed workout file.

    Returns
    -------
    bool
        ``True`` when at least one record has an accepted heart-rate value.

    Examples
    --------
    >>> has_hr_data([{"heart_rate": 140}, {"heart_rate": None}])
    True
    """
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
    """Build a contiguous 1 Hz heart-rate series in beats per minute.

    Round record timestamps to seconds from ``start_time``, discard records
    before the start, and keep the last sample for duplicate seconds. Forward-
    fill missing samples for at most five seconds and leave longer gaps as
    NaN. Return an empty array when no timestamped, physiologically valid
    samples are available.

    Parameters
    ----------
    records : list[dict[str, Any]]
        Per-record dictionaries with ``timestamp`` and ``heart_rate`` or ``hr``.
    start_time : datetime or None
        Zero point for the output series. ``None`` produces an empty array.

    Returns
    -------
    numpy.ndarray
        One-dimensional float array with one heart-rate value in bpm per second;
        unresolved gaps are NaN.

    Examples
    --------
    >>> start = datetime(2026, 1, 1)
    >>> build_1hz_hr_series([{"timestamp": start, "heart_rate": 120}], start).tolist()
    [120.0]
    """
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
    """Compute rolling-mean heart-rate maxima and histograms.

    Calculate every complete ``t``-second rolling mean, discard windows containing
    NaN, and bin the remaining values into the fixed heart-rate histogram. Sort
    points by ascending duration and cap each maximum at the preceding shorter-
    duration maximum.

    Parameters
    ----------
    hr_1hz : numpy.ndarray
        Contiguous 1 Hz heart-rate series in bpm from
        :func:`build_1hz_hr_series`.
    durations : tuple of int, optional
        Window lengths in seconds. Default is :data:`DURATIONS_S`.

    Returns
    -------
    list of HrCurvePoint
        One point per duration with at least one finite rolling-mean window.

    Examples
    --------
    >>> points = compute_hr_curve(np.full(60, 120.0), durations=(1, 60))
    >>> [(point.duration_s, point.max_hr) for point in points]
    [(1, 120.0), (60, 120.0)]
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
