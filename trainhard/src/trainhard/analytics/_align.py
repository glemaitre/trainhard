"""Rigid time-shift alignment of a planned series onto an observed ride.

Normalized cross-correlation (Pearson *r* at every lag) finds where a
piecewise target — typically rasterized workout blocks — sits inside a longer
1 Hz recording. A second channel (cadence) can break ties when both sides
have structure.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

GAP_FILL_S: int = 5
CADENCE_MAX_RPM: float = 250.0
MIN_ALIGN_SCORE: float = 0.4
_VAR_EPS: float = 1e-12
_STD_EPS: float = 1e-9


@dataclass(frozen=True)
class SeriesAlignment:
    """Best rigid lag of a template inside an observed series."""

    offset: int
    score: float
    matched: bool


def series_from_segments(
    durations: Any,
    values: Any,
    values_end: Any | None = None,
) -> np.ndarray:
    """Rasterize piecewise-constant (or linear-ramp) segments to 1 Hz.

    Parameters
    ----------
    durations : array-like of int
        Length of each segment in seconds.
    values : array-like of float
        Level at the start of each segment. Non-finite values become NaN
        samples (don't-care in :func:`align_series`).
    values_end : array-like of float, optional
        If given, segment *i* linearly ramps from ``values[i]`` to
        ``values_end[i]``. A non-finite end keeps the segment constant.

    Returns
    -------
    ndarray
        Concatenated 1 Hz series.

    Examples
    --------
    >>> series_from_segments([2, 2], [100.0, 200.0])
    array([100., 100., 200., 200.])
    """
    duration_arr = np.asarray(durations, dtype=np.int64).reshape(-1)
    start_arr = np.asarray(values, dtype=np.float64).reshape(-1)
    if duration_arr.size != start_arr.size:
        raise ValueError("durations and values must have the same length")
    if values_end is None:
        end_arr = np.full_like(start_arr, np.nan)
    else:
        end_arr = np.asarray(values_end, dtype=np.float64).reshape(-1)
        if end_arr.size != start_arr.size:
            raise ValueError("values_end must match values")

    parts: list[np.ndarray] = []
    for duration, start, end in zip(duration_arr, start_arr, end_arr, strict=True):
        n = int(duration)
        if n <= 0:
            continue
        if not np.isfinite(start):
            parts.append(np.full(n, np.nan, dtype=np.float64))
            continue
        if np.isfinite(end):
            parts.append(np.linspace(start, end, n, dtype=np.float64))
        else:
            parts.append(np.full(n, start, dtype=np.float64))
    if not parts:
        return np.array([], dtype=np.float64)
    return np.concatenate(parts)


def build_1hz_cadence_series(
    records: list[dict[str, Any]],
    start_time: datetime | None,
) -> np.ndarray:
    """Contiguous 1 Hz cadence series, or empty if none is usable.

    Missing samples stay NaN after a short forward-fill so coasting at 0 rpm
    is distinct from a dropped sensor.
    """
    if not records or start_time is None:
        return np.array([], dtype=np.float64)

    rows: list[tuple[int, float]] = []
    for row in records:
        ts = row.get("timestamp")
        cadence = _cadence_value(row)
        if not isinstance(ts, datetime) or cadence is None:
            continue
        t = int(round((ts - start_time).total_seconds()))
        if t < 0:
            continue
        rows.append((t, cadence))

    if not rows:
        return np.array([], dtype=np.float64)

    frame = (
        pd.DataFrame(rows, columns=["t", "cadence"])
        .drop_duplicates(subset="t", keep="last")
        .set_index("t")
        .sort_index()
    )
    t_max = int(frame.index.max())
    series = frame["cadence"].reindex(pd.RangeIndex(0, t_max + 1, name="t"))
    filled = series.ffill(limit=GAP_FILL_S)
    return filled.to_numpy(dtype=np.float64)


def align_series(
    observed: Any,
    template: Any,
    *,
    mask: Any | None = None,
    observed_aux: Any | None = None,
    template_aux: Any | None = None,
    min_score: float = MIN_ALIGN_SCORE,
) -> SeriesAlignment:
    """Find the lag that maximizes Pearson correlation of ``template`` in ``observed``.

    Non-finite template samples (and ``mask==False``) are don't-care.
    Non-finite observed samples are omitted per lag (pairwise complete).
    When ``template_aux`` / ``observed_aux`` are given and the auxiliary
    template has variance, the score at each lag is the mean of the two
    channel correlations.

    Parameters
    ----------
    observed : array-like
        Longer 1 Hz series (typically ride power).
    template : array-like
        Shorter 1 Hz target to place inside ``observed``.
    mask : array-like of bool, optional
        Extra don't-care flags aligned with ``template``.
    observed_aux, template_aux : array-like, optional
        Second channel (typically cadence), same lengths as the power series.
    min_score : float, optional
        Minimum *r* to accept a match. Below this, ``matched`` is False and
        ``offset`` is 0.

    Returns
    -------
    SeriesAlignment
        ``offset`` is seconds from the start of ``observed``. ``score`` is the
        best *r* even when ``matched`` is False.

    Examples
    --------
    >>> template = series_from_segments([3, 3], [200.0, 100.0])
    >>> observed = np.concatenate([np.zeros(4), template, np.zeros(2)])
    >>> align_series(observed, template)
    SeriesAlignment(offset=4, score=1.0, matched=True)
    """
    observed_arr = _as_1d(observed)
    template_arr = _as_1d(template)
    template_mask = _template_mask(template_arr, mask)
    channels: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    if _has_structure(template_arr, template_mask):
        channels.append((observed_arr, template_arr, template_mask))

    if observed_aux is not None and template_aux is not None:
        obs_aux = _as_1d(observed_aux)
        tmpl_aux = _as_1d(template_aux)
        if tmpl_aux.size != template_arr.size:
            raise ValueError("template_aux must match template length")
        aux_mask = _template_mask(tmpl_aux, mask)
        if _has_structure(tmpl_aux, aux_mask):
            channels.append((_pad_to(obs_aux, observed_arr.size), tmpl_aux, aux_mask))

    if not channels:
        return SeriesAlignment(offset=0, score=float("nan"), matched=False)

    scores: np.ndarray | None = None
    weights: np.ndarray | None = None
    n_lags = observed_arr.size - template_arr.size + 1
    if n_lags <= 0:
        return SeriesAlignment(offset=0, score=float("nan"), matched=False)

    for obs, tmpl, tmpl_mask in channels:
        obs = _pad_to(obs, observed_arr.size)
        r = _pearson_lags(obs, tmpl, tmpl_mask)
        if r.size != n_lags:
            return SeriesAlignment(offset=0, score=float("nan"), matched=False)
        valid = np.isfinite(r).astype(np.float64)
        filled = np.where(np.isfinite(r), r, 0.0)
        if scores is None or weights is None:
            scores = filled
            weights = valid
        else:
            scores = scores + filled
            weights = weights + valid

    assert scores is not None and weights is not None
    combined = np.divide(
        scores,
        weights,
        out=np.full(n_lags, np.nan, dtype=np.float64),
        where=weights > 0,
    )
    if not np.isfinite(combined).any():
        return SeriesAlignment(offset=0, score=float("nan"), matched=False)

    offset = int(np.nanargmax(combined))
    score = float(combined[offset])
    matched = bool(np.isfinite(score) and score >= min_score)
    if not matched:
        return SeriesAlignment(offset=0, score=score, matched=False)
    return SeriesAlignment(offset=offset, score=score, matched=True)


def _cadence_value(row: dict[str, Any]) -> float | None:
    raw = row.get("cadence")
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value < 0.0 or value > CADENCE_MAX_RPM:
        return None
    return value


def _as_1d(values: Any) -> np.ndarray:
    return np.asarray(values, dtype=np.float64).reshape(-1)


def _pad_to(values: np.ndarray, length: int) -> np.ndarray:
    if values.size == length:
        return values
    if values.size > length:
        return values[:length]
    out = np.full(length, np.nan, dtype=np.float64)
    out[: values.size] = values
    return out


def _template_mask(template: np.ndarray, mask: Any | None) -> np.ndarray:
    valid = np.isfinite(template)
    if mask is None:
        return valid
    extra = np.asarray(mask, dtype=bool).reshape(-1)
    if extra.size != template.size:
        raise ValueError("mask must match template length")
    return valid & extra


def _has_structure(values: np.ndarray, mask: np.ndarray) -> bool:
    usable = values[mask]
    if usable.size < 2:
        return False
    return float(np.std(usable, ddof=0)) > _STD_EPS


def _pearson_lags(observed: np.ndarray, template: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Pearson *r* of ``template`` vs each window of ``observed``."""
    n_obs = observed.size
    n_tmpl = template.size
    n_lags = n_obs - n_tmpl + 1
    if n_lags <= 0 or not np.any(mask):
        return np.array([], dtype=np.float64)

    obs_ok = np.isfinite(observed)
    obs_z = np.where(obs_ok, observed, 0.0)
    tmpl_w = np.where(mask, template, 0.0)
    mask_f = mask.astype(np.float64)
    obs_ok_f = obs_ok.astype(np.float64)

    count = np.correlate(obs_ok_f, mask_f, mode="valid")
    sum_t = np.correlate(obs_ok_f, tmpl_w, mode="valid")
    sum_x = np.correlate(obs_z, mask_f, mode="valid")
    sum_tt = np.correlate(obs_ok_f, tmpl_w * tmpl_w, mode="valid")
    sum_xx = np.correlate(obs_z * obs_z, mask_f, mode="valid")
    sum_tx = np.correlate(obs_z, tmpl_w, mode="valid")

    min_count = max(2.0, 0.5 * float(np.count_nonzero(mask)))
    mean_t = np.divide(sum_t, count, out=np.zeros_like(sum_t), where=count > 0)
    mean_x = np.divide(sum_x, count, out=np.zeros_like(sum_x), where=count > 0)
    var_t = sum_tt - count * mean_t * mean_t
    var_x = sum_xx - count * mean_x * mean_x
    num = sum_tx - count * mean_t * mean_x
    denom = np.sqrt(np.maximum(var_t, 0.0) * np.maximum(var_x, 0.0))
    r = np.full(n_lags, np.nan, dtype=np.float64)
    ok = (count >= min_count) & (denom > _VAR_EPS)
    r[ok] = num[ok] / denom[ok]
    return np.clip(r, -1.0, 1.0)
