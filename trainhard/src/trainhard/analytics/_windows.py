"""Summarize 1 Hz samples over prescribed time windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from trainhard.analytics._align import GAP_FILL_S

#: Minimum altitude increase in meters counted as ascent in window summaries.
ASCENT_THRESHOLD_M: float = 1.0
#: Minimum number of finite power samples required for normalized power, in seconds.
NP_MIN_SAMPLES: int = 30


@dataclass(frozen=True)
class WindowSummary:
    """Store ride statistics for one prescribed time window.

    Align finite 1 Hz channel summaries with a device lap or another requested
    window. Missing channels are represented by ``None``.

    Attributes
    ----------
    start_s : float
        Inclusive window start in seconds from the series origin.
    end_s : float
        Exclusive window end in seconds from the series origin.
    total_elapsed_time_s : float
        Clipped window duration in seconds.
    avg_power : float or None
        Mean finite power in watts, or ``None`` when no finite samples exist.
    max_power : float or None
        Maximum finite power in watts, or ``None`` when no finite samples exist.
    normalized_power : float or None
        Coggan normalized power in watts, or ``None`` when it is undefined.
    avg_heart_rate : float or None
        Mean finite heart rate in beats per minute (bpm).
    max_heart_rate : float or None
        Maximum finite heart rate in bpm.
    avg_cadence : float or None
        Mean finite cadence in revolutions per minute (rpm).
    total_distance_m : float or None
        Change in cumulative distance across finite samples in meters.
    avg_speed_mps : float or None
        Distance change divided by window duration in meters per second.
    total_ascent_m : float or None
        Sum of altitude increases of at least one meter, in meters.
    """

    start_s: float
    end_s: float
    total_elapsed_time_s: float
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_cadence: float | None
    total_distance_m: float | None
    avg_speed_mps: float | None
    total_ascent_m: float | None


def build_1hz_distance_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
) -> np.ndarray:
    """Build a contiguous 1 Hz cumulative-distance series in meters.

    Round timestamps to seconds from ``start_time``, keep the last finite
    distance for duplicate seconds, and discard records before the start.
    Forward-fill gaps for at most five seconds and leave longer gaps as NaN.

    Parameters
    ----------
    records : list[dict[str, Any]]
        Per-record dictionaries with ``timestamp`` and cumulative ``distance``
        in meters.
    start_time : datetime or None
        Zero point for the output series. ``None`` produces an empty array.

    Returns
    -------
    numpy.ndarray
        One-dimensional float array of cumulative distance in meters per second;
        unresolved gaps are NaN. Empty when no usable samples exist.

    Examples
    --------
    >>> start = datetime(2026, 1, 1)
    >>> records = [{"timestamp": start, "distance": 12.5}]
    >>> build_1hz_distance_series(records, start).tolist()
    [12.5]
    """
    return _build_1hz_numeric(records, start_time, keys=("distance",))


def build_1hz_altitude_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
) -> np.ndarray:
    """Build a contiguous 1 Hz altitude series in meters.

    Read ``enhanced_altitude`` before the ``altitude`` fallback, round timestamps
    to seconds from ``start_time``, and keep the last finite value for duplicate
    seconds. Forward-fill gaps for at most five seconds and leave longer gaps as
    NaN.

    Parameters
    ----------
    records : list[dict[str, Any]]
        Per-record dictionaries with ``timestamp`` and ``enhanced_altitude`` or
        ``altitude`` in meters.
    start_time : datetime or None
        Zero point for the output series. ``None`` produces an empty array.

    Returns
    -------
    numpy.ndarray
        One-dimensional float array of altitude in meters per second; unresolved
        gaps are NaN. Empty when no usable samples exist.

    Examples
    --------
    >>> start = datetime(2026, 1, 1)
    >>> records = [{"timestamp": start, "enhanced_altitude": 125.0}]
    >>> build_1hz_altitude_series(records, start).tolist()
    [125.0]
    """
    return _build_1hz_numeric(records, start_time, keys=("enhanced_altitude", "altitude"))


def summarize_windows(
    windows: Any,
    *,
    power: Any | None = None,
    hr: Any | None = None,
    cadence: Any | None = None,
    distance_m: Any | None = None,
    altitude_m: Any | None = None,
) -> list[WindowSummary]:
    """Summarize finite 1 Hz samples in each ``[start, end)`` window.

    Windows are clipped to the longest provided series. Empty clips are skipped.
    Missing channels stay ``None``. Normalized power follows Coggan: a 30 s
    rolling mean, then the 4th-power mean of that series. It is undefined when
    the window has fewer than 30 finite power samples. All optional channels
    treat non-finite samples as gaps, not zeros. Shorter channels are padded
    with NaN to the longest provided series.

    Parameters
    ----------
    windows : array-like of shape (n, 2)
        Inclusive start and exclusive end, in seconds from the series origin.
    power : array-like, optional
        Parallel 1 Hz power samples in watts.
    hr : array-like, optional
        Parallel 1 Hz heart-rate samples in beats per minute (bpm).
    cadence : array-like, optional
        Parallel 1 Hz cadence samples in revolutions per minute (rpm).
    distance_m : array-like, optional
        Parallel 1 Hz cumulative-distance samples in meters.
    altitude_m : array-like, optional
        Parallel 1 Hz altitude samples in meters.

    Returns
    -------
    list of WindowSummary
        Statistics for each non-empty clipped window, in input order.

    Examples
    --------
    >>> summaries = summarize_windows(
    ...     [(0, 4), (4, 8)], power=[100, 100, 200, 200, 50, 50, 50, 50]
    ... )
    >>> summaries[0].avg_power
    150.0
    """
    power_a = _optional_array(power)
    hr_a = _optional_array(hr)
    cadence_a = _optional_array(cadence)
    distance_a = _optional_array(distance_m)
    altitude_a = _optional_array(altitude_m)
    length = max(
        (arr.size for arr in (power_a, hr_a, cadence_a, distance_a, altitude_a) if arr is not None),
        default=0,
    )
    pairs = np.asarray(windows, dtype=np.float64)
    if pairs.size == 0:
        return []
    pairs = np.atleast_2d(pairs)
    out: list[WindowSummary] = []
    for start_raw, end_raw in pairs:
        start = max(0, int(start_raw))
        end = min(length, int(end_raw))
        if end <= start:
            continue
        duration = float(end - start)
        dist = _distance_span(_slice(distance_a, start, end, length))
        out.append(
            WindowSummary(
                start_s=float(start),
                end_s=float(end),
                total_elapsed_time_s=duration,
                avg_power=_nanmean(_slice(power_a, start, end, length)),
                max_power=_nanmax(_slice(power_a, start, end, length)),
                normalized_power=normalized_power(_slice(power_a, start, end, length)),
                avg_heart_rate=_nanmean(_slice(hr_a, start, end, length)),
                max_heart_rate=_nanmax(_slice(hr_a, start, end, length)),
                avg_cadence=_nanmean(_slice(cadence_a, start, end, length)),
                total_distance_m=dist,
                avg_speed_mps=(dist / duration) if dist is not None and duration > 0 else None,
                total_ascent_m=_ascent(_slice(altitude_a, start, end, length)),
            )
        )
    return out


def _build_1hz_numeric(
    records: list[dict[str, Any]],
    start_time: datetime | None,
    *,
    keys: tuple[str, ...],
) -> np.ndarray:
    if not records or start_time is None:
        return np.array([], dtype=np.float64)

    rows: list[tuple[int, float]] = []
    for row in records:
        ts = row.get("timestamp")
        value = _first_float(row, keys)
        if not isinstance(ts, datetime) or value is None:
            continue
        t = int(round((ts - start_time).total_seconds()))
        if t < 0:
            continue
        rows.append((t, value))

    if not rows:
        return np.array([], dtype=np.float64)

    frame = (
        pd.DataFrame(rows, columns=["t", "value"])
        .drop_duplicates(subset="t", keep="last")
        .set_index("t")
        .sort_index()
    )
    t_max = int(frame.index.max())
    series = frame["value"].reindex(pd.RangeIndex(0, t_max + 1, name="t"))
    return series.ffill(limit=GAP_FILL_S).to_numpy(dtype=np.float64)


def _first_float(row: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        raw = row.get(key)
        if raw is None:
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if np.isfinite(value):
            return value
    return None


def _optional_array(values: Any | None) -> np.ndarray | None:
    if values is None:
        return None
    return np.asarray(values, dtype=np.float64).reshape(-1)


def _slice(values: np.ndarray | None, start: int, end: int, length: int) -> np.ndarray | None:
    if values is None:
        return None
    padded = np.full(length, np.nan, dtype=np.float64)
    n = min(values.size, length)
    padded[:n] = values[:n]
    return padded[start:end]


def _finite(values: np.ndarray | None) -> np.ndarray:
    if values is None or values.size == 0:
        return np.array([], dtype=np.float64)
    mask = np.isfinite(values)
    return values[mask]


def _nanmean(values: np.ndarray | None) -> float | None:
    finite = _finite(values)
    if finite.size == 0:
        return None
    return float(np.mean(finite))


def _nanmax(values: np.ndarray | None) -> float | None:
    finite = _finite(values)
    if finite.size == 0:
        return None
    return float(np.max(finite))


def normalized_power(values: np.ndarray | None) -> float | None:
    """Compute Coggan normalized power from 1 Hz power samples.

    Apply a 30-second rolling mean and then the fourth-root of the mean fourth
    power of the finite rolling means. A rolling window containing a non-finite
    sample is excluded. At least 30 finite input samples are required, but gaps
    can still leave no valid rolling window.

    Parameters
    ----------
    values : numpy.ndarray or None
        Power samples in watts, one per second. A 30 s window that holds a
        non-finite sample is a gap and contributes nothing to the mean.

    Returns
    -------
    float or None
        Normalized power in watts, or ``None`` when the series holds fewer than
        30 finite samples or no complete finite 30-second window is available.

    Examples
    --------
    >>> import numpy as np
    >>> normalized_power(np.full(60, 200.0))
    200.0
    """
    if values is None:
        return None
    finite = np.isfinite(values)
    if int(finite.sum()) < NP_MIN_SAMPLES:
        return None
    rolling = pd.Series(values).rolling(NP_MIN_SAMPLES, min_periods=NP_MIN_SAMPLES).mean()
    valid = rolling.to_numpy(dtype=np.float64)
    valid = valid[np.isfinite(valid)]
    if valid.size == 0:
        return None
    return float(np.mean(valid**4) ** 0.25)


def _distance_span(values: np.ndarray | None) -> float | None:
    finite = _finite(values)
    if finite.size == 0:
        return None
    return float(finite[-1] - finite[0])


def _ascent(values: np.ndarray | None) -> float | None:
    finite = _finite(values)
    if finite.size < 2:
        return None if finite.size == 0 else 0.0
    deltas = np.diff(finite)
    climbed = deltas[deltas >= ASCENT_THRESHOLD_M]
    return float(climbed.sum()) if climbed.size else 0.0
