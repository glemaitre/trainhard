"""Per-ride power-duration curve computation + aggregation across rides.

Per ride and per duration *t* we compute the time series of rolling-mean power
over a t-second window, then bin those values into a fixed histogram. The
classic "max mean maximal power" (MMP) value is just the maximum of that
rolling series.

Storing the full histogram (not just the max) lets us aggregate cleanly across
rides: bin counts sum, and percentiles fall out of the combined CDF.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

# Durations covered (in seconds). Roughly: sprint → tempo / FTP windows.
DURATIONS_S: tuple[int, ...] = (
    1, 5, 10, 20, 30,
    60, 120, 180, 300, 600,
    1200, 1800, 3600, 5400, 7200,
)

# Histogram: 200 bins of 10 W, spanning 0–2000 W.
BIN_WIDTH_W: int = 10
BIN_MAX_W: int = 2000
BIN_EDGES: np.ndarray = np.arange(0, BIN_MAX_W + BIN_WIDTH_W, BIN_WIDTH_W, dtype=np.int64)
# Centre of each bin, used to derive percentile values from cumulative counts.
BIN_CENTERS: np.ndarray = (BIN_EDGES[:-1] + BIN_EDGES[1:]) / 2.0
NBINS: int = len(BIN_EDGES) - 1  # == 200


@dataclass
class PowerCurvePoint:
    duration_s: int
    max_power: float
    samples_count: int
    histogram: list[int]


def hampel_filter(
    values: np.ndarray, *, window: int = 7, k: float = 5.0
) -> np.ndarray:
    """Replace samples that deviate far from a local median with that median.

    Standard Hampel identifier — robust to isolated power-meter spikes while
    preserving legitimate efforts. ``window`` is the symmetric rolling window;
    ``k`` is the threshold in MAD units (≈σ for normal data). With k=5 a
    legitimate sprint stays intact; only obvious 1–3 s spikes get clipped.
    """
    if values.size == 0:
        return values
    s = pd.Series(values)
    rolling_median = s.rolling(window, center=True, min_periods=1).median()
    diff = (s - rolling_median).abs()
    # 1.4826 scales MAD to be a consistent estimator of σ for normal data.
    rolling_mad = diff.rolling(window, center=True, min_periods=1).median()
    threshold = k * 1.4826 * rolling_mad
    cleaned = s.where(diff <= threshold, rolling_median)
    return cleaned.to_numpy(dtype=np.float64)


def build_1hz_power_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
    *,
    despike: bool = True,
) -> np.ndarray:
    """Return a contiguous 1 Hz numpy array of power values.

    Records are de-duplicated by second, gaps are forward-filled (then 0 for
    leading gaps). NaN values become 0 — "no signal" is treated as "no power
    output" for the rolling-mean calculation.

    When ``despike`` is True (default), an in-ride Hampel filter clips
    isolated sensor spikes (e.g. one or two samples reading thousands of W in
    an otherwise normal section). Set False to keep the raw series.
    """
    if not records or start_time is None:
        return np.array([], dtype=np.float64)

    rows: list[tuple[int, float]] = []
    for r in records:
        ts = r.get("timestamp")
        p = r.get("power")
        if not isinstance(ts, datetime) or p is None:
            continue
        try:
            pf = float(p)
        except (TypeError, ValueError):
            continue
        t = int(round((ts - start_time).total_seconds()))
        if t < 0:
            continue
        rows.append((t, pf))

    if not rows:
        return np.array([], dtype=np.float64)

    df = (
        pd.DataFrame(rows, columns=["t", "p"])
        .drop_duplicates(subset="t", keep="last")
        .set_index("t")
        .sort_index()
    )
    t_max = int(df.index.max())
    full_idx = pd.RangeIndex(0, t_max + 1, name="t")
    arr = df["p"].reindex(full_idx).fillna(0.0).to_numpy(dtype=np.float64)
    if despike:
        arr = hampel_filter(arr)
    return arr


def enforce_monotonic_decreasing(values: list[float]) -> list[float]:
    """Given values aligned with ASCENDING duration, ensure each is <= the
    previous one.

    A power-duration curve is mathematically non-increasing in `t`: the max
    mean power over `t+1` seconds cannot exceed the max over `t` seconds (the
    shorter window is contained in the longer one). Any violation in the
    measured curve is a data artefact — usually a residual sensor spike — and
    is clipped to the previous (shorter-duration) value.
    """
    if not values:
        return list(values)
    out = list(values)
    for i in range(1, len(out)):
        if out[i] > out[i - 1]:
            out[i] = out[i - 1]
    return out


def compute_power_curve(
    power_1hz: np.ndarray,
    durations: tuple[int, ...] = DURATIONS_S,
) -> list[PowerCurvePoint]:
    """Compute max + histogram of t-second rolling-mean power for each t.

    Returned points are sorted by ascending duration and the ``max_power``
    series is post-processed to be non-increasing (see
    :func:`enforce_monotonic_decreasing`).
    """
    if power_1hz.size == 0:
        return []
    cumsum = np.concatenate([[0.0], np.cumsum(power_1hz)])
    out: list[PowerCurvePoint] = []
    for t in durations:
        if power_1hz.size < t:
            continue
        rolling = (cumsum[t:] - cumsum[:-t]) / float(t)
        if rolling.size == 0:
            continue
        hist, _ = np.histogram(rolling, bins=BIN_EDGES)
        out.append(
            PowerCurvePoint(
                duration_s=int(t),
                max_power=float(rolling.max()),
                samples_count=int(rolling.size),
                histogram=hist.astype(int).tolist(),
            )
        )
    out.sort(key=lambda p: p.duration_s)
    capped = enforce_monotonic_decreasing([p.max_power for p in out])
    for i, p in enumerate(out):
        p.max_power = capped[i]
    return out


def has_power_data(records: list[dict[str, Any]]) -> bool:
    """Return True if at least one record has a numeric power value."""
    for r in records:
        p = r.get("power")
        if p is None:
            continue
        try:
            float(p)
            return True
        except (TypeError, ValueError):
            continue
    return False


# ---- Aggregation ----------------------------------------------------------


def _iqr_outlier_mask(values: list[float], k: float = 1.5) -> list[bool]:
    """Tukey upper-fence outlier detection.

    Returns ``True`` for entries that exceed ``Q3 + k * IQR``. Needs at least
    4 values to fire; below that everything is kept.
    """
    if len(values) < 4:
        return [False] * len(values)
    arr = np.asarray(values, dtype=np.float64)
    q1, q3 = np.percentile(arr, [25.0, 75.0])
    upper = q3 + k * (q3 - q1)
    return [bool(v > upper) for v in values]


def aggregate_histograms(
    rows: list[tuple[int, list[int], float, int]],
    *,
    exclude_outliers: bool = True,
    iqr_k: float = 1.5,
) -> tuple[dict[int, dict[str, Any]], dict[int, int]]:
    """Combine per-ride curves into a per-duration aggregate.

    ``rows`` is an iterable of ``(duration_s, histogram, max_power, samples)``
    tuples. Bin counts sum across rows; ``max_power`` is the max-of-maxes.

    When ``exclude_outliers`` is True, each duration's bucket is Tukey-filtered
    on ``max_power``: rides whose value exceeds ``Q3 + iqr_k * IQR`` are
    dropped *entirely* for that duration (their histogram does not contribute
    either). This guards the peak and percentile bands against sensor spikes.

    Returns ``(aggregate, outliers_per_duration)``.
    """
    by_dur: dict[int, list[tuple[list[int], float, int]]] = {}
    for duration_s, hist, max_power, samples in rows:
        by_dur.setdefault(duration_s, []).append(
            (list(hist), float(max_power), int(samples))
        )

    agg: dict[int, dict[str, Any]] = {}
    excluded: dict[int, int] = {}
    for duration_s, group in by_dur.items():
        if exclude_outliers and len(group) >= 4:
            mask = _iqr_outlier_mask([m for _, m, _ in group], k=iqr_k)
            kept = [g for g, is_out in zip(group, mask) if not is_out]
            excluded[duration_s] = sum(mask)
        else:
            kept = list(group)
            excluded[duration_s] = 0

        if not kept:
            continue

        entry: dict[str, Any] = {
            "histogram": [0] * NBINS,
            "max_power": 0.0,
            "samples_count": 0,
            "ride_count": 0,
        }
        for hist, max_power, samples in kept:
            h = entry["histogram"]
            for i in range(min(NBINS, len(hist))):
                h[i] += int(hist[i])
            if max_power > entry["max_power"]:
                entry["max_power"] = max_power
            entry["samples_count"] += samples
            entry["ride_count"] += 1
        agg[duration_s] = entry

    return agg, excluded


def percentiles_from_hist(
    hist: list[int], quantiles: tuple[float, ...]
) -> list[float | None]:
    """Estimate percentiles from a binned histogram using bin centres.

    Resolution is one bin (= ``BIN_WIDTH_W`` watts).
    """
    total = sum(hist)
    if total == 0:
        return [None] * len(quantiles)
    cum = np.cumsum(hist)
    out: list[float | None] = []
    for q in quantiles:
        target = q * total
        idx = int(np.searchsorted(cum, target, side="left"))
        if idx >= NBINS:
            idx = NBINS - 1
        out.append(float(BIN_CENTERS[idx]))
    return out
