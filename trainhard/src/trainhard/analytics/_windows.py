"""Summarize 1 Hz samples over prescribed time windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from trainhard.analytics._align import GAP_FILL_S

ASCENT_THRESHOLD_M: float = 1.0
NP_MIN_SAMPLES: int = 30


@dataclass(frozen=True)
class WindowSummary:
    """Per-window ride stats aligned with a device lap row."""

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
    """Contiguous 1 Hz cumulative distance (metres), or empty if none is usable."""
    return _build_1hz_numeric(records, start_time, keys=("distance",))


def build_1hz_altitude_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
) -> np.ndarray:
    """Contiguous 1 Hz altitude (metres), or empty if none is usable."""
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
    the window has fewer than 30 finite power samples.

    Parameters
    ----------
    windows : array-like of shape (n, 2)
        Inclusive start and exclusive end, in seconds from the series origin.
    power, hr, cadence, distance_m, altitude_m : array-like, optional
        Parallel 1 Hz series. Non-finite samples are gaps, not zeros.

    Returns
    -------
    list of WindowSummary

    Examples
    --------
    >>> summarize_windows([(0, 4), (4, 8)], power=[100, 100, 200, 200, 50, 50, 50, 50])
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
    """Compute normalized power (Coggan): a 30 s rolling mean, then its 4th-power mean.

    Parameters
    ----------
    values : numpy.ndarray or None
        Power samples in watts, one per second. A 30 s window that holds a
        non-finite sample is a gap and contributes nothing to the mean.

    Returns
    -------
    float or None
        Normalized power in watts, or ``None`` when the series holds fewer than
        30 finite samples.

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
