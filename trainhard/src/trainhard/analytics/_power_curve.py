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
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

# Durations covered (in seconds). Sprint → tempo/FTP windows + the long-tail
# and 30-second-resolution 3–7 min points used by the Pinot & Grappe (2014) MAP
# regression. Changing this set is a breaking change for stored histograms.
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


def hampel_filter(values: np.ndarray, *, window: int = 7, k: float = 5.0) -> np.ndarray:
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
    """Compute max and histogram of t-second rolling-mean power for each ``t``.

    Returned points are sorted by ascending duration and the ``max_power``
    series is post-processed to be non-increasing (see
    :func:`enforce_monotonic_decreasing`).

    Parameters
    ----------
    power_1hz : ndarray
        Contiguous 1 Hz power samples, typically from :func:`build_1hz_power_series`.
    durations : tuple of int, optional
        Window lengths in seconds. Defaults to :data:`DURATIONS_S`.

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


MIN_RIDES_FOR_FENCE: int = 4


def outlier_fences(
    rows: list[tuple[int, float]],
    *,
    iqr_k: float = 1.5,
) -> dict[int, float]:
    """Per-duration Tukey upper fence (``Q3 + iqr_k * IQR``) on ride peaks.

    ``rows`` is ``(duration_s, max_power)`` over the athlete's *whole* history.
    Durations backed by fewer than :data:`MIN_RIDES_FOR_FENCE` rides get no
    fence — too little data to tell a sensor spike from a good day.

    The fence has to come from the full history rather than from the rides
    inside a requested window. A window-local fence classifies the same ride
    differently depending on what else the window contains, which lets a long
    window report a *lower* peak than a shorter window nested inside it.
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


def aggregate_histograms(
    rows: list[tuple[int, list[int], float, int, date]],
    *,
    fences: dict[int, float] | None = None,
    n_bins: int = NBINS,
) -> tuple[dict[int, dict[str, Any]], dict[int, int]]:
    """Combine per-ride curves into a per-duration aggregate.

    ``rows`` is an iterable of ``(duration_s, histogram, max_power, samples,
    day)`` tuples. Bin counts sum across rows; ``max_power`` is the
    max-of-maxes and ``best_day`` the day of the ride that holds it.

    ``fences`` comes from :func:`outlier_fences`. A ride whose peak exceeds its
    duration's fence is dropped *entirely* for that duration (its histogram
    does not contribute either), which guards the peak and percentile bands
    against sensor spikes. Pass ``None`` to keep every ride.

    Returns ``(aggregate, outliers_per_duration)``.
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
    """Estimate percentiles from a binned histogram using bin centres.

    Resolution is one bin. Power curves default to watt bins; callers can
    pass HR (or other) centres when aggregating a different quantity.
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
MAP_FIT_MIN_S: int = 600
MAP_FIT_MAX_S: int = 14400
MAP_CANDIDATE_MIN_S: int = 180
MAP_CANDIDATE_MAX_S: int = 420


@dataclass
class MapCandidate:
    duration_s: int
    max_power: float
    # "above"   = sits over the upper 2-SD band (anaerobic-dominated)
    # "in_band" = within ±2 SD of the regression
    # "below"   = under the lower band (rare; usually missing data)
    status: str


@dataclass
class MapEstimate:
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
    """Estimate Maximal Aerobic Power per Pinot & Grappe (2014).

    Fits ``PO = a * ln(t_min) + b`` on points whose duration falls inside
    ``[fit_min_s, fit_max_s]``, then walks candidates in
    ``[candidate_min_s, candidate_max_s]`` from short to long. The first
    candidate whose max_power lands within ±2 * residual_sd of the regression
    is MAP (y) and TMAP (x). Returns ``None`` if fewer than 3 fit-window
    points are available.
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
FTP_FIT_MIN_S: int = 180
FTP_FIT_MAX_S: int = 1200
# CP → FTP conversion factor. The literature reports CP ≈ 1.04 · FTP, so
# FTP ≈ 0.96 · CP (see Karsten et al., Sports Med 2021).
CP_TO_FTP_RATIO: float = 0.96


@dataclass
class CpTwoParam:
    cp: float
    w_prime_j: float
    r_squared: float


@dataclass
class CpThreeParam:
    cp: float
    w_prime_j: float
    k_s: float
    r_squared: float


@dataclass
class FtpEstimate:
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
    """Estimate FTP using four methods from a power-duration record.

    Methods:
      1. ``20-min × 0.95``   — classic Allen/Coggan field test proxy.
      2. ``60-min direct``   — the textbook definition of FTP.
      3. ``CP (2-param)``    — linear regression P = W'/t + CP on 3-20 min,
         FTP = 0.96 · CP.
      4. ``CP (3-param)``    — Morton P = W'/(t-k) + CP on 3-20 min, fitted
         by k-grid + linear LSQ. FTP = 0.96 · CP.

    Missing inputs (e.g. no 60-min record) simply yield ``None`` for that
    method; the others still run.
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
