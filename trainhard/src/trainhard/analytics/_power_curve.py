"""Per-ride power-duration curve computation + aggregation across rides.

Per ride and per duration *t* we compute the time series of rolling-mean power
over a t-second window, then bin those values into a fixed histogram. The
classic "max mean maximal power" (MMP) value is just the maximum of that
rolling series.

Storing the full histogram (not just the max) lets us aggregate cleanly across
rides: bin counts sum, and percentiles fall out of the combined CDF.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

# Durations covered (in seconds). Sprint → tempo/FTP windows + the long-tail
# and 30-second-resolution 3–7 min points used by the Pinot & Grappe (2014) MAP
# regression. Changing this set is a breaking change for stored histograms.
#: Fixed rolling-window durations in seconds, from 1 second through 4 hours.
#: Changing this tuple invalidates every stored power and heart-rate histogram.
DURATIONS_S: tuple[int, ...] = (
    1,
    5,
    10,
    20,
    30,
    60,
    120,
    180,
    210,
    240,
    270,
    300,
    330,
    360,
    390,
    420,
    600,
    1200,
    1800,
    2700,
    3600,
    5400,
    7200,
    10800,
    14400,
)

#: Work step in kilojoules for after-work power curves. This is a storage
#: contract: changing it invalidates stored ``ride_power_curve_after_work`` rows.
WORK_STEP_KJ: int = 100

# Histogram: 200 bins of 10 W, spanning 0–2000 W.
#: Power histogram bin width in watts. Changing it invalidates stored histograms.
BIN_WIDTH_W: int = 10
#: Upper power histogram edge in watts. Changing it invalidates stored histograms.
BIN_MAX_W: int = 2000
#: Power histogram edges in watts: 201 edges from 0 through 2000 in 10 W steps.
#: Changing them invalidates stored histograms.
BIN_EDGES: np.ndarray = np.arange(0, BIN_MAX_W + BIN_WIDTH_W, BIN_WIDTH_W, dtype=np.int64)
# Center of each bin, used to derive percentile values from cumulative counts.
#: The 200 power histogram bin centers in watts, from 5 through 1995 in 10 W
#: steps, used to derive percentile values from cumulative counts.
BIN_CENTERS: np.ndarray = (BIN_EDGES[:-1] + BIN_EDGES[1:]) / 2.0
#: Number of power histogram bins. Changing it invalidates stored histograms.
NBINS: int = len(BIN_EDGES) - 1


@dataclass
class PowerCurvePoint:
    """Store the power-curve statistics for one duration.

    Contain the peak rolling-mean power and the distribution of all rolling
    means for a single window length.

    Attributes
    ----------
    duration_s : int
        Rolling-window duration in seconds.
    max_power : float
        Maximum rolling-mean power in watts. It can rise with duration when
        efforts are separated by rest.
    samples_count : int
        Number of rolling-mean windows contributing to the point.
    histogram : list[int]
        Counts in the fixed power bins, with one count per bin.
    """

    duration_s: int
    max_power: float
    samples_count: int
    histogram: list[int]


def hampel_filter(values: np.ndarray, *, window: int = 7, k: float = 5.0) -> np.ndarray:
    """Replace samples that deviate far from a local median with that median.

    Apply the standard Hampel identifier to limit isolated power-meter spikes
    while preserving legitimate efforts. The threshold is ``k`` median absolute
    deviations (MAD), scaled by 1.4826 to approximate standard deviations for
    normal data. Missing input samples remain NaN.

    Parameters
    ----------
    values : numpy.ndarray
        One-dimensional power samples in watts, normally at 1 Hz.
    window : int, optional
        Symmetric centered rolling-window length in samples. Default is 7.
    k : float, optional
        Dimensionless MAD threshold. Default is 5.0.

    Returns
    -------
    numpy.ndarray
        Float array with the same shape as ``values``; identified outliers are
        replaced by their local median.

    Examples
    --------
    >>> hampel_filter(np.array([100.0, 100.0, 100.0])).tolist()
    [100.0, 100.0, 100.0]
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
    cleaned = cleaned.where(s.notna(), np.nan)
    return cleaned.to_numpy(dtype=np.float64)


def build_1hz_power_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
    *,
    despike: bool = True,
    fill_value: float | None = 0.0,
    gap_fill_s: int = 0,
) -> np.ndarray:
    """Return a contiguous 1 Hz numpy array of power values.

    Records are de-duplicated by second. Missing seconds are filled with
    ``fill_value`` (0 by default — "no signal" is "no power" for rolling-mean
    curves). Pass ``fill_value=None`` to leave gaps as NaN, optionally after
    forward-filling at most ``gap_fill_s`` seconds.

    When ``despike`` is True (default), an in-ride Hampel filter clips
    isolated sensor spikes (e.g. one or two samples reading thousands of W in
    an otherwise normal section). Set False to keep the raw series.

    Parameters
    ----------
    records : list[dict[str, Any]]
        Per-record dictionaries with ``timestamp`` and ``power`` in watts.
    start_time : datetime or None
        Zero point for the output series. ``None`` produces an empty array.
    despike : bool, optional
        Whether to apply the Hampel filter after filling gaps. Default is True.
    fill_value : float or None, optional
        Power in watts used to fill every remaining gap. Default is 0.0; ``None``
        leaves unresolved gaps as NaN.
    gap_fill_s : int, optional
        Maximum number of missing seconds to forward-fill before applying
        ``fill_value``. Default is 0, which disables forward-filling.

    Returns
    -------
    numpy.ndarray
        One-dimensional float array with one power value in watts per second.
        Empty when no usable timestamped power samples exist.

    Examples
    --------
    >>> start = datetime(2026, 1, 1)
    >>> records = [{"timestamp": start, "power": 200}]
    >>> build_1hz_power_series(records, start, despike=False).tolist()
    [200.0]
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
    series = df["p"].reindex(full_idx)
    if gap_fill_s > 0:
        series = series.ffill(limit=gap_fill_s)
    if fill_value is not None:
        series = series.fillna(fill_value)
    arr = series.to_numpy(dtype=np.float64)
    if despike:
        arr = hampel_filter(arr)
    return arr


def enforce_monotonic_decreasing(values: list[float]) -> list[float]:
    """Cap each value at the preceding value in ascending-duration order.

    Use this helper when a curve must be non-increasing, such as heart-rate peaks
    or percentile bands. An increase is not necessarily an artifact: power can
    genuinely rise between non-multiple durations when efforts are separated by
    rest. The input list is not modified.

    Parameters
    ----------
    values : list[float]
        Curve values ordered by ascending duration, such as heart rate in bpm or
        percentile power in watts.

    Returns
    -------
    list[float]
        New list in which each value is less than or equal to its predecessor.

    Examples
    --------
    >>> enforce_monotonic_decreasing([300.0, 280.0, 290.0])
    [300.0, 280.0, 280.0]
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
    """Compute max and histogram of t-second rolling-mean power for each ``t``.

    Returned points are sorted by ascending duration. Each ``max_power`` is the
    uncapped maximum rolling mean and can rise between non-multiple durations
    when efforts are separated by rest.

    Parameters
    ----------
    power_1hz : numpy.ndarray
        Contiguous 1 Hz power samples in watts, typically from
        :func:`build_1hz_power_series`.
    durations : tuple of int, optional
        Window lengths in seconds. Default is :data:`DURATIONS_S`.

    Returns
    -------
    list of PowerCurvePoint
        One point per duration that fits in the series.

    Examples
    --------
    >>> import numpy as np
    >>> from trainhard import compute_power_curve
    >>> curve = compute_power_curve(np.full(120, 250.0))
    >>> curve[0].duration_s, round(curve[0].max_power)
    (1, 250)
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
    return out


@dataclass
class AfterWorkPowerCurvePoint:
    """Store the power curve after each work step for one duration.

    Contain the mean maximal power reached by windows that start after the
    ride has completed each work step.

    Attributes
    ----------
    duration_s : int
        Rolling-window duration in seconds.
    max_power_by_step : list[float]
        Mean maximal power in watts for each work step starting at 0 kJ. Index
        ``i`` covers windows that start at or after the first second where
        cumulative work reaches ``i * step_kj`` kJ. The list stops at the first
        step where no full window fits and never increases with the step index.
    """

    duration_s: int
    max_power_by_step: list[float]


def compute_power_curve_after_work(
    power_1hz: np.ndarray,
    durations: tuple[int, ...] = DURATIONS_S,
    step_kj: int = WORK_STEP_KJ,
) -> list[AfterWorkPowerCurvePoint]:
    """Compute mean maximal power after each work step for each duration.

    A window counts for step index ``i`` when it starts at or after the first
    second where cumulative work reaches ``i * step_kj`` kJ. Because later
    windows are a subset of earlier ones, power can only drop as work grows,
    and index 0 equals :func:`compute_power_curve`'s ``max_power``. The list
    stops at the first step where no full window fits, so its length depends on
    the ride's total work and the duration.

    Parameters
    ----------
    power_1hz : numpy.ndarray
        Contiguous 1 Hz power samples in watts, typically from
        :func:`build_1hz_power_series`.
    durations : tuple of int, optional
        Window lengths in seconds. Default is :data:`DURATIONS_S`.
    step_kj : int, optional
        Work step in kilojoules. Default is :data:`WORK_STEP_KJ`.

    Returns
    -------
    list of AfterWorkPowerCurvePoint
        One point per duration that fits in the series, sorted by ascending
        duration.

    Raises
    ------
    ValueError
        When ``step_kj`` is not positive.

    Examples
    --------
    >>> import numpy as np
    >>> from trainhard import compute_power_curve_after_work
    >>> curve = compute_power_curve_after_work(np.full(600, 500.0), durations=(60,))
    >>> len(curve[0].max_power_by_step)
    3
    >>> curve[0].max_power_by_step
    [500.0, 500.0, 500.0]
    """
    if not power_1hz.size:
        return []
    if step_kj <= 0:
        raise ValueError("step_kj must be positive")
    cumsum = np.concatenate([[0.0], np.cumsum(power_1hz)])
    work_kj = cumsum / 1000.0
    out: list[AfterWorkPowerCurvePoint] = []
    for t in durations:
        if power_1hz.size < t:
            continue
        rolling = (cumsum[t:] - cumsum[:-t]) / float(t)
        suffix_max = np.maximum.accumulate(rolling[::-1])[::-1]
        max_start = power_1hz.size - t
        values: list[float] = []
        step = 0
        while True:
            start = int(np.searchsorted(work_kj, step * step_kj, side="left"))
            if start > max_start:
                break
            values.append(float(suffix_max[start]))
            step += 1
        out.append(AfterWorkPowerCurvePoint(duration_s=int(t), max_power_by_step=values))
    out.sort(key=lambda p: p.duration_s)
    return out


def has_power_data(records: list[dict[str, Any]]) -> bool:
    """Return whether any record contains a numeric power value.

    Convert each non-missing ``power`` value to float and stop at the first
    successful conversion. This check does not require a timestamp or a finite
    value.

    Parameters
    ----------
    records : list[dict[str, Any]]
        Per-record dictionaries from a parsed workout file.

    Returns
    -------
    bool
        ``True`` when at least one ``power`` value can be converted to float.

    Examples
    --------
    >>> has_power_data([{"power": "200"}, {"power": None}])
    True
    """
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


#: Minimum number of rides required to compute a duration's Tukey outlier fence.
MIN_RIDES_FOR_FENCE: int = 4


def outlier_fences(
    rows: list[tuple[int, float]],
    *,
    iqr_k: float = 1.5,
) -> dict[int, float]:
    """Compute per-duration Tukey upper fences for ride peaks.

    Calculate ``Q3 + iqr_k * IQR`` from ``(duration_s, max_power)`` rows over the
    athlete's whole history. Durations backed by fewer than
    :data:`MIN_RIDES_FOR_FENCE` rides get no fence because too little data is
    available to distinguish a sensor spike from a good day.

    Compute the fence from full history rather than a requested window. A
    window-local fence classifies the same ride differently depending on what
    else the window contains, which can let a long window report a lower peak
    than a shorter window nested inside it.

    Parameters
    ----------
    rows : list[tuple[int, float]]
        ``(duration_s, max_power)`` pairs in seconds and watts.
    iqr_k : float, optional
        Dimensionless multiplier applied to the interquartile range. Default is
        1.5.

    Returns
    -------
    dict[int, float]
        Mapping from duration in seconds to upper power fence in watts.
        Durations with too few rows are omitted.

    Examples
    --------
    >>> outlier_fences([(60, 100.0), (60, 200.0), (60, 300.0), (60, 400.0)])
    {60: 550.0}
    """
    by_dur: dict[int, list[float]] = {}
    for duration_s, max_power in rows:
        by_dur.setdefault(int(duration_s), []).append(float(max_power))

    fences: dict[int, float] = {}
    for duration_s, values in by_dur.items():
        if len(values) < MIN_RIDES_FOR_FENCE:
            continue
        q1, q3 = np.percentile(np.asarray(values, dtype=np.float64), [25.0, 75.0])
        fences[duration_s] = float(q3 + iqr_k * (q3 - q1))
    return fences


def outlier_rides(
    rows: Iterable[tuple[Any, int, float]],
    fences: dict[int, float],
) -> set[Any]:
    """Return ride keys whose peak exceeds any duration's outlier fence.

    Compare each ``(ride_key, duration_s, peak)`` row strictly against the fence
    for its duration. A ride is returned when any fenced duration flags it;
    durations without a fence never flag a ride. Remove these rides before
    aggregation so every duration retains the same ride set. Dropping rides
    independently per duration can instead make a longer duration's aggregate
    MMP exceed a shorter one, violating MMP(k*t) <= MMP(t).

    Parameters
    ----------
    rows : iterable of tuple[Any, int, float]
        ``(ride_key, duration_s, peak)`` rows. Duration is in seconds and peak
        is in the measured units, such as watts or beats per minute.
    fences : dict[int, float]
        Mapping from duration in seconds to exclusive upper fence, typically
        from :func:`outlier_fences`.

    Returns
    -------
    set[Any]
        Ride keys with at least one peak strictly above its duration's fence.

    Examples
    --------
    >>> outlier_rides(
    ...     [
    ...         ("ride-a", 60, 301.0),
    ...         ("ride-a", 120, 200.0),
    ...         ("ride-b", 60, 300.0),
    ...         ("ride-b", 180, 999.0),
    ...     ],
    ...     {60: 300.0, 120: 250.0},
    ... )
    {'ride-a'}
    """
    return {
        ride_key
        for ride_key, duration_s, peak in rows
        if duration_s in fences and peak > fences[duration_s]
    }


def aggregate_histograms(
    rows: list[tuple[int, list[int], float, int, date]],
    *,
    fences: dict[int, float] | None = None,
    n_bins: int = NBINS,
) -> tuple[dict[int, dict[str, Any]], dict[int, int]]:
    """Combine per-ride curves into per-duration aggregates.

    Sum histogram bin counts across rows, select the maximum of the ride peaks,
    and record the day of the ride that holds it. When ``fences`` comes from
    :func:`outlier_fences`, drop a ride entirely for a duration when its peak
    exceeds that duration's fence; its histogram does not contribute either.
    Pass ``None`` to keep every ride.

    Parameters
    ----------
    rows : list[tuple[int, list[int], float, int, date]]
        ``(duration_s, histogram, max_power, samples_count, day)`` tuples.
        Duration is in seconds, power is in watts, and sample and histogram
        values are counts.
    fences : dict[int, float] or None, optional
        Mapping from duration in seconds to exclusive upper power fence in
        watts. Default is None, which disables outlier exclusion.
    n_bins : int, optional
        Number of bins in each output histogram. Default is :data:`NBINS`.

    Returns
    -------
    tuple[dict[int, dict[str, Any]], dict[int, int]]
        ``(aggregate, outliers_per_duration)``. Aggregate entries contain
        ``histogram``, ``max_power``, ``best_day``, ``samples_count``, and
        ``ride_count``; the second dictionary contains excluded-row counts by
        duration in seconds.

    Warnings
    --------
    Per-duration ``fences`` can change the retained ride set between durations
    and break MMP(k*t) <= MMP(t). Use :func:`outlier_rides` to remove flagged
    rides before aggregation, then pass ``fences=None``.

    Examples
    --------
    >>> aggregate, excluded = aggregate_histograms(
    ...     [(60, [1, 2], 250.0, 60, date(2026, 1, 1))], n_bins=2
    ... )
    >>> excluded
    {60: 0}
    """
    by_dur: dict[int, list[tuple[list[int], float, int, date]]] = {}
    for duration_s, hist, max_power, samples, day in rows:
        by_dur.setdefault(duration_s, []).append((list(hist), float(max_power), int(samples), day))

    agg: dict[int, dict[str, Any]] = {}
    excluded: dict[int, int] = {}
    for duration_s, group in by_dur.items():
        fence = fences.get(duration_s) if fences is not None else None
        kept = list(group) if fence is None else [g for g in group if g[1] <= fence]
        excluded[duration_s] = len(group) - len(kept)

        if not kept:
            continue

        entry: dict[str, Any] = {
            "histogram": [0] * n_bins,
            "max_power": 0.0,
            "best_day": None,
            "samples_count": 0,
            "ride_count": 0,
        }
        for hist, max_power, samples, day in kept:
            h = entry["histogram"]
            for i in range(min(n_bins, len(hist))):
                h[i] += int(hist[i])
            if max_power > entry["max_power"]:
                entry["max_power"] = max_power
                entry["best_day"] = day
            entry["samples_count"] += samples
            entry["ride_count"] += 1
        agg[duration_s] = entry

    return agg, excluded


def percentiles_from_hist(
    hist: list[int],
    quantiles: tuple[float, ...],
    *,
    centers: np.ndarray | None = None,
    n_bins: int | None = None,
) -> list[float | None]:
    """Estimate percentiles from a binned histogram using bin centers.

    Find the first bin whose cumulative count reaches each quantile times the
    total count. Resolution is one bin. Power curves default to watt centers;
    callers can pass heart-rate or other centers for a different quantity.

    Parameters
    ----------
    hist : list[int]
        Histogram bin counts.
    quantiles : tuple[float, ...]
        Dimensionless quantiles, normally between 0 and 1 inclusive.
    centers : numpy.ndarray or None, optional
        Bin-center values in the measured units. Default is the power
        :data:`BIN_CENTERS` array in watts.
    n_bins : int or None, optional
        Number of bins used to clamp the selected index. Default is the power
        :data:`NBINS` value.

    Returns
    -------
    list[float or None]
        Estimated percentile for each quantile in the units of ``centers``.
        Every result is ``None`` when the histogram has zero total count.

    Examples
    --------
    >>> percentiles_from_hist(
    ...     [0, 5, 5], (0.5, 0.9), centers=np.array([5.0, 15.0, 25.0]), n_bins=3
    ... )
    [15.0, 25.0]
    """
    bin_centers = BIN_CENTERS if centers is None else centers
    bins = NBINS if n_bins is None else n_bins
    total = sum(hist)
    if total == 0:
        return [None] * len(quantiles)
    cum = np.cumsum(hist)
    out: list[float | None] = []
    for q in quantiles:
        target = q * total
        idx = int(np.searchsorted(cum, target, side="left"))
        if idx >= bins:
            idx = bins - 1
        out.append(float(bin_centers[idx]))
    return out


# ---- MAP estimation (Pinot & Grappe, J Sci Cycling 2014) ----------------


# Fit window: 10 min to 4 h on the log-linear PO/Logt relationship is where the
# aerobic metabolism dominates per the paper. Candidates 3-7 min cover the
# typical TMAP range — the first record PO that re-enters the ±2-SD band of
# the fit, scanning from short to long, is MAP.
#: Minimum duration in seconds for points used in the MAP regression.
MAP_FIT_MIN_S: int = 600
#: Maximum duration in seconds for points used in the MAP regression.
MAP_FIT_MAX_S: int = 14400
#: Minimum candidate duration in seconds for maximal aerobic power.
MAP_CANDIDATE_MIN_S: int = 180
#: Maximum candidate duration in seconds for maximal aerobic power.
MAP_CANDIDATE_MAX_S: int = 420


@dataclass
class MapCandidate:
    """Store one candidate point's relation to the MAP regression band.

    Classify a record-power point as above, within, or below the regression's
    plus-or-minus two-residual-standard-deviation band.

    Attributes
    ----------
    duration_s : int
        Candidate rolling-window duration in seconds.
    max_power : float
        Candidate maximum rolling-mean power in watts.
    status : str
        Band classification: ``"above"``, ``"in_band"``, or ``"below"``.
    """

    duration_s: int
    max_power: float
    # "above"   = sits over the upper 2-SD band (anaerobic-dominated)
    # "in_band" = within ±2 SD of the regression
    # "below"   = under the lower band (rare; usually missing data)
    status: str


@dataclass
class MapEstimate:
    """Store a maximal aerobic power regression and its candidate points.

    Contain the fitted log-linear power-duration relationship, the candidates
    examined for the first in-band point, and the resulting MAP estimate.

    Attributes
    ----------
    slope : float
        Regression slope in watts per natural-logarithm unit of duration in
        minutes for ``PO = slope * ln(t_min) + intercept``.
    intercept : float
        Regression intercept in watts.
    r_squared : float
        Dimensionless coefficient of determination for the fit.
    residual_sd : float
        Residual standard deviation in watts; the band is plus or minus twice
        this value around the regression line.
    fit_points : list[tuple[int, float]]
        Sorted ``(duration_s, max_power)`` pairs used in the regression, in
        seconds and watts.
    candidates : list[MapCandidate]
        Sorted candidate points and their regression-band classifications.
    map_power : float or None
        Power of the first in-band candidate in watts, or ``None`` when no
        candidate is in band.
    map_duration_s : int or None
        Duration of the first in-band candidate in seconds, or ``None``.
    fit_min_s : int
        Inclusive minimum regression duration in seconds.
    fit_max_s : int
        Inclusive maximum regression duration in seconds.
    candidate_min_s : int
        Inclusive minimum candidate duration in seconds.
    candidate_max_s : int
        Inclusive maximum candidate duration in seconds.
    """

    # Regression PO = a * ln(t_min) + b
    slope: float
    intercept: float
    r_squared: float
    # Residual standard deviation of the regression. The "confidence band"
    # in the paper is ±2 * residual_sd around the regression line.
    residual_sd: float
    fit_points: list[tuple[int, float]]
    candidates: list[MapCandidate]
    map_power: float | None
    map_duration_s: int | None
    fit_min_s: int
    fit_max_s: int
    candidate_min_s: int
    candidate_max_s: int


def compute_map(
    points: list[tuple[int, float]],
    *,
    fit_min_s: int = MAP_FIT_MIN_S,
    fit_max_s: int = MAP_FIT_MAX_S,
    candidate_min_s: int = MAP_CANDIDATE_MIN_S,
    candidate_max_s: int = MAP_CANDIDATE_MAX_S,
) -> MapEstimate | None:
    """Estimate maximal aerobic power with the Pinot and Grappe (2014) method.

    Fit ``PO = a * ln(t_min) + b`` to positive points whose durations fall inside
    ``[fit_min_s, fit_max_s]``. Walk positive candidates in
    ``[candidate_min_s, candidate_max_s]`` from short to long and select the
    first whose power lands within plus or minus two residual standard
    deviations of the regression. Its power is MAP and its duration is TMAP.

    Parameters
    ----------
    points : list[tuple[int, float]]
        ``(duration_s, max_power)`` record-power pairs in seconds and watts.
    fit_min_s : int, optional
        Inclusive minimum regression duration in seconds. Default is 600.
    fit_max_s : int, optional
        Inclusive maximum regression duration in seconds. Default is 14400.
    candidate_min_s : int, optional
        Inclusive minimum MAP-candidate duration in seconds. Default is 180.
    candidate_max_s : int, optional
        Inclusive maximum MAP-candidate duration in seconds. Default is 420.

    Returns
    -------
    MapEstimate or None
        Regression, classified candidates, and the first in-band MAP candidate.
        ``None`` when fewer than three positive fit-window points are available.

    Examples
    --------
    >>> from trainhard.analytics import compute_map
    >>> estimate = compute_map(
    ...     [(300, 350.0), (600, 300.0), (1200, 250.0), (1800, 220.0)]
    ... )
    >>> estimate.map_duration_s, estimate.map_power
    (300, 350.0)
    """
    fit_pts = sorted(
        [(d, p) for d, p in points if fit_min_s <= d <= fit_max_s and p > 0],
        key=lambda x: x[0],
    )
    if len(fit_pts) < 3:
        return None

    durations = np.array([d for d, _ in fit_pts], dtype=np.float64)
    powers = np.array([p for _, p in fit_pts], dtype=np.float64)
    log_t = np.log(durations / 60.0)

    slope, intercept = np.polyfit(log_t, powers, 1)
    predicted = slope * log_t + intercept
    residuals = powers - predicted

    ss_res = float(np.sum(residuals**2))
    ss_tot = float(np.sum((powers - powers.mean()) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    # n-2 dof for slope + intercept. Falls back to population SD if n == 2,
    # though len(fit_pts) >= 3 above already rules that out.
    dof = max(1, len(fit_pts) - 2)
    residual_sd = float(np.sqrt(ss_res / dof))

    upper_band_offset = 2.0 * residual_sd

    cand_pts = sorted(
        [(d, p) for d, p in points if candidate_min_s <= d <= candidate_max_s and p > 0],
        key=lambda x: x[0],
    )

    candidates: list[MapCandidate] = []
    map_power: float | None = None
    map_duration_s: int | None = None
    for d, p in cand_pts:
        predicted_p = slope * np.log(d / 60.0) + intercept
        upper = predicted_p + upper_band_offset
        lower = predicted_p - upper_band_offset
        if p > upper:
            status = "above"
        elif p < lower:
            status = "below"
        else:
            status = "in_band"
        candidates.append(MapCandidate(duration_s=d, max_power=p, status=status))
        if map_power is None and status == "in_band":
            map_power = p
            map_duration_s = d

    return MapEstimate(
        slope=float(slope),
        intercept=float(intercept),
        r_squared=float(r_squared),
        residual_sd=residual_sd,
        fit_points=[(int(d), float(p)) for d, p in fit_pts],
        candidates=candidates,
        map_power=map_power,
        map_duration_s=map_duration_s,
        fit_min_s=fit_min_s,
        fit_max_s=fit_max_s,
        candidate_min_s=candidate_min_s,
        candidate_max_s=candidate_max_s,
    )


# ---- FTP estimation -----------------------------------------------------


# 3–20 min fitting window for the critical-power models. The lower bound
# excludes anaerobic-dominated efforts; the upper bound stays short enough
# that record-power data is dense and reliable.
#: Minimum duration in seconds for points used to fit critical-power models.
FTP_FIT_MIN_S: int = 180
#: Maximum duration in seconds for points used to fit critical-power models.
FTP_FIT_MAX_S: int = 1200
# CP → FTP conversion factor. The literature reports CP ≈ 1.04 · FTP, so
# FTP ≈ 0.96 · CP (see Karsten et al., Sports Med 2021).
#: Dimensionless critical-power-to-FTP conversion factor, multiplying CP by 0.96.
CP_TO_FTP_RATIO: float = 0.96


@dataclass
class CpTwoParam:
    """Store a two-parameter critical-power model fit.

    Contain the linear model ``P = W' / t + CP`` and its goodness of fit.

    Attributes
    ----------
    cp : float
        Critical power asymptote in watts.
    w_prime_j : float
        Anaerobic work capacity, W prime, in joules.
    r_squared : float
        Dimensionless coefficient of determination for the linear fit.
    """

    cp: float
    w_prime_j: float
    r_squared: float


@dataclass
class CpThreeParam:
    """Store a three-parameter Morton critical-power model fit.

    Contain the hyperbolic model ``P = W' / (t - k) + CP`` and its goodness of
    fit.

    Attributes
    ----------
    cp : float
        Critical power asymptote in watts.
    w_prime_j : float
        Anaerobic work capacity, W prime, in joules.
    k_s : float
        Negative time parameter in seconds.
    r_squared : float
        Dimensionless coefficient of determination for the selected fit.
    """

    cp: float
    w_prime_j: float
    k_s: float
    r_squared: float


@dataclass
class FtpEstimate:
    """Store four functional threshold power estimates and their inputs.

    Contain the 20-minute, 60-minute, two-parameter CP, and three-parameter CP
    methods. Unavailable methods are represented by ``None``.

    Attributes
    ----------
    fit_points : list[tuple[int, float]]
        Sorted ``(duration_s, max_power)`` pairs used to fit the CP models, in
        seconds and watts.
    ftp_20min : float or None
        Twenty-minute record power multiplied by 0.95, in watts.
    ftp_60min : float or None
        Direct 60-minute record power in watts.
    cp2 : CpTwoParam or None
        Two-parameter critical-power fit, or ``None`` when it cannot be fit.
    ftp_cp2 : float or None
        Two-parameter critical power multiplied by 0.96, in watts.
    cp3 : CpThreeParam or None
        Three-parameter Morton critical-power fit, or ``None`` when it cannot
        be fit.
    ftp_cp3 : float or None
        Three-parameter critical power multiplied by 0.96, in watts.
    fit_min_s : int
        Inclusive minimum CP-fit duration in seconds.
    fit_max_s : int
        Inclusive maximum CP-fit duration in seconds.
    """

    # Input record powers used to fit the CP models (3–20 min window).
    fit_points: list[tuple[int, float]]
    # Method 1: P_20min × 0.95 (the classic Allen/Coggan field test).
    ftp_20min: float | None
    # Method 2: direct 60-min record power.
    ftp_60min: float | None
    # Method 3: 2-parameter linear CP model.
    cp2: CpTwoParam | None
    ftp_cp2: float | None
    # Method 4: 3-parameter Morton hyperbolic CP model.
    cp3: CpThreeParam | None
    ftp_cp3: float | None
    fit_min_s: int
    fit_max_s: int


def _fit_cp_two_param(durations: np.ndarray, powers: np.ndarray) -> CpTwoParam | None:
    """Linear regression P = W'·(1/t) + CP."""
    if durations.size < 2:
        return None
    inv_t = 1.0 / durations
    slope, intercept = np.polyfit(inv_t, powers, 1)
    predicted = slope * inv_t + intercept
    ss_res = float(np.sum((powers - predicted) ** 2))
    ss_tot = float(np.sum((powers - powers.mean()) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    cp = float(intercept)
    w_prime = float(slope)
    # A degenerate fit (negative CP or negative W') is meaningless — bail.
    if cp <= 0 or w_prime <= 0:
        return None
    return CpTwoParam(cp=cp, w_prime_j=w_prime, r_squared=float(r_squared))


def _fit_cp_three_param(
    durations: np.ndarray,
    powers: np.ndarray,
    *,
    k_grid_min_s: float = -300.0,
    k_grid_max_s: float = -1.0,
    k_grid_n: int = 200,
) -> CpThreeParam | None:
    """Morton 3-parameter model: P = W'/(t - k) + CP, with k < 0.

    For any fixed k, the model is linear in (W', CP) — so we grid-search k
    over a physically reasonable range and pick the k whose linear fit
    minimises the residual sum of squares. Two refinement passes around the
    best grid k get us to sub-second resolution.
    """
    if durations.size < 3:
        return None

    def fit_at_k(k: float) -> tuple[float, float, float, float]:
        """Evaluate the linear critical-power fit at one time parameter.

        Fit power against the reciprocal of ``durations - k`` by least squares.

        Parameters
        ----------
        k : float
            Negative Morton time parameter in seconds.

        Returns
        -------
        tuple[float, float, float, float]
            W prime in joules, CP in watts, residual sum of squares, and ``k``.
        """
        denom = durations - k
        x = 1.0 / denom
        slope, intercept = np.polyfit(x, powers, 1)
        predicted = slope * x + intercept
        ss_res = float(np.sum((powers - predicted) ** 2))
        return float(slope), float(intercept), float(ss_res), k

    grid = np.linspace(k_grid_min_s, k_grid_max_s, k_grid_n)
    best = min((fit_at_k(float(k)) for k in grid), key=lambda r: r[2])

    # Refine: golden-section-ish bracket around the best grid k.
    for _ in range(2):
        _, _, _, k_best = best
        width = (k_grid_max_s - k_grid_min_s) / k_grid_n
        sub_grid = np.linspace(
            max(k_grid_min_s, k_best - width),
            min(k_grid_max_s, k_best + width),
            k_grid_n,
        )
        best = min((fit_at_k(float(k)) for k in sub_grid), key=lambda r: r[2])
        k_grid_min_s, k_grid_max_s = (
            max(-300.0, k_best - width),
            min(-1.0, k_best + width),
        )

    w_prime, cp, ss_res, k = best
    if cp <= 0 or w_prime <= 0:
        return None
    ss_tot = float(np.sum((powers - powers.mean()) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return CpThreeParam(cp=cp, w_prime_j=w_prime, k_s=float(k), r_squared=float(r_squared))


def compute_ftp(
    points: list[tuple[int, float]],
    *,
    fit_min_s: int = FTP_FIT_MIN_S,
    fit_max_s: int = FTP_FIT_MAX_S,
) -> FtpEstimate:
    """Estimate functional threshold power using four methods.

    Methods:
      1. ``20-min × 0.95``   — classic Allen/Coggan field test proxy.
      2. ``60-min direct``   — the textbook definition of FTP.
      3. ``CP (2-param)``    — linear regression P = W'/t + CP on 3-20 min,
         FTP = 0.96 · CP.
      4. ``CP (3-param)``    — Morton P = W'/(t-k) + CP on 3-20 min, fitted
         by k-grid + linear LSQ. FTP = 0.96 · CP.

    Missing inputs (e.g. no 60-min record) simply yield ``None`` for that
    method; the others still run.

    Parameters
    ----------
    points : list[tuple[int, float]]
        ``(duration_s, max_power)`` record-power pairs in seconds and watts.
        Non-positive powers are ignored and later duplicate durations replace
        earlier ones.
    fit_min_s : int, optional
        Inclusive minimum duration in seconds for both CP fits. Default is 180.
    fit_max_s : int, optional
        Inclusive maximum duration in seconds for both CP fits. Default is 1200.

    Returns
    -------
    FtpEstimate
        All four FTP estimates, the available CP fits, and the CP-fit inputs.

    Examples
    --------
    >>> from trainhard.analytics import compute_ftp
    >>> estimate = compute_ftp([(180, 300.0), (1200, 215.0), (3600, 190.0)])
    >>> estimate.ftp_20min, estimate.ftp_60min, round(estimate.ftp_cp2)
    (204.25, 190.0, 192)
    """
    by_duration = {int(d): float(p) for d, p in points if p > 0}

    ftp_20min = by_duration[1200] * 0.95 if 1200 in by_duration else None
    ftp_60min = by_duration.get(3600)

    fit_pts = sorted(
        [(d, p) for d, p in by_duration.items() if fit_min_s <= d <= fit_max_s],
        key=lambda x: x[0],
    )
    durations = np.array([d for d, _ in fit_pts], dtype=np.float64)
    powers = np.array([p for _, p in fit_pts], dtype=np.float64)

    cp2 = _fit_cp_two_param(durations, powers) if len(fit_pts) >= 2 else None
    cp3 = _fit_cp_three_param(durations, powers) if len(fit_pts) >= 3 else None
    ftp_cp2 = cp2.cp * CP_TO_FTP_RATIO if cp2 else None
    ftp_cp3 = cp3.cp * CP_TO_FTP_RATIO if cp3 else None

    return FtpEstimate(
        fit_points=[(int(d), float(p)) for d, p in fit_pts],
        ftp_20min=ftp_20min,
        ftp_60min=ftp_60min,
        cp2=cp2,
        ftp_cp2=ftp_cp2,
        cp3=cp3,
        ftp_cp3=ftp_cp3,
        fit_min_s=fit_min_s,
        fit_max_s=fit_max_s,
    )
