"""Duration-constrained alignment of long piecewise-constant blocks.

A left-to-right Viterbi (hidden semi-Markov) places a known sequence of power
targets inside a 1 Hz recording. Each block may stretch or shrink inside a
slack band so fuzzy zone transitions do not accumulate like a rigid clock cut.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from trainhard.analytics._align import MIN_ALIGN_SCORE, _as_1d

#: Dimensionless weight for the squared normalized duration-deviation penalty.
DURATION_LAMBDA: float = 0.35
#: Dimensionless weight for boundary-edge scores in the Viterbi objective.
EDGE_LAMBDA: float = 4.0
#: Minimum boundary-edge scoring window in seconds; the grid size can increase it.
EDGE_S: int = 30
# Edge scores measure how much better a boundary explains its two sides, so a
# deep dropout beside a spike scores arbitrarily high even when neither side is
# near the target. Saturating keeps the term monotone near a boundary without
# letting 30 s of data outweigh the whole body fit.
#: Dimensionless saturation scale that limits each boundary-edge contribution.
EDGE_SATURATION: float = 12.0
#: Default Viterbi time-grid spacing in seconds.
GRID_S: int = 10
#: Maximum allowed duration half-width for each block in seconds.
MAX_SLACK_S: int = 480
#: Minimum allowed duration half-width for each block in seconds.
MIN_SLACK_S: int = 120
#: Dimensionless fraction of median absolute target power used for emission scale.
SIGMA_FRAC: float = 0.08
#: Default fraction of prescribed duration used as the slack half-width.
SLACK_FRAC: float = 0.25
#: Default centered rolling-mean window applied to observed power in seconds.
SMOOTH_S: int = 60
_NEG: float = -1e30
_VAR_EPS: float = 1e-12
_MIN_TERMINAL_SAMPLES: int = 2


@dataclass(frozen=True)
class ElasticAlignment:
    """Store the duration-warped placement of prescribed segments.

    Contain the offset, correlation, acceptance decision, and segment boundaries
    produced by :func:`align_elastic_segments`. The unextended fields preserve
    the candidate before the optional terminal decision.

    Attributes
    ----------
    offset : int
        Seconds from the observed-series origin to the first boundary. Zero when
        no acceptable match is found.
    score : float
        Pearson correlation between the warped target and smoothed observed
        power, dimensionless, or NaN when no placement can be scored.
    matched : bool
        Whether a finite score meets the requested minimum score.
    bounds : numpy.ndarray
        Integer segment-boundary times in seconds from the observed-series
        origin, with one more edge than segments. The final bound can equal the
        observed-series length. Empty when unmatched.
    unextended_bounds : numpy.ndarray or None
        Copy of ``bounds`` before the optional terminal extension, in seconds.
        ``None`` when unmatched.
    unextended_score : float or None
        Dimensionless Pearson correlation before the optional terminal
        extension. ``None`` when unmatched.
    """

    offset: int
    score: float
    matched: bool
    bounds: np.ndarray
    unextended_bounds: np.ndarray | None = None
    unextended_score: float | None = None


def align_elastic_segments(
    observed: Any,
    durations: Any,
    targets: Any,
    *,
    slack: float = SLACK_FRAC,
    min_slack_s: int = MIN_SLACK_S,
    max_slack_s: int = MAX_SLACK_S,
    smooth_s: int = SMOOTH_S,
    grid_s: int = GRID_S,
    sigma: float | None = None,
    min_score: float = MIN_ALIGN_SCORE,
) -> ElasticAlignment:
    """Place ``targets`` in order with per-block duration slack.

    Use a left-to-right Viterbi search to stretch or shrink each block within
    its allowed duration band. Score candidate placements by Gaussian emissions,
    duration penalties, and boundary-edge evidence, then report the Pearson
    correlation of the best warped target.

    After a matched Viterbi fit, the final bound alone can move to the exact
    recording end, capped by the last segment's existing slack band. Raw samples
    in the last segment and the trailing tail need at least two finite values
    each. Their emission-scaled relative mean-shift likelihood ratio must not
    exceed the log of their combined sample count; otherwise the free final leave
    edge is retained. On autocorrelated noise this conservative test often does
    not fire, leaving the bound exactly where it was before. A same-mean tail
    within the remaining slack and a 30–120 s near-target cool-down may still be
    absorbed, so an extension can make a bound worse by at most that slack. If
    the extended Pearson is below ``min_score``, the original matched fit is
    retained. Internal bounds always remain on the Viterbi grid.

    Parameters
    ----------
    observed : array-like
        1 Hz ride power (watts). Non-finite samples are ignored in a window.
    durations : array-like of int
        Prescribed length of each block in seconds.
    targets : array-like of float
        Prescribed watt level of each block. Non-finite targets are don't-care.
    slack : float, optional
        Dimensionless fraction of each prescribed duration used as the half-width
        of the allowed length band before the absolute clamps. Default is 0.25.
    min_slack_s : int, optional
        Minimum duration half-width in seconds. Default is 120.
    max_slack_s : int, optional
        Maximum duration half-width in seconds. Default is 480.
    smooth_s : int, optional
        Centered rolling-mean window applied to ``observed`` before scoring, in
        seconds. Default is 60.
    grid_s : int, optional
        Viterbi time-grid spacing in seconds. Non-positive values return an
        unmatched result. Default is 10.
    sigma : float, optional
        Gaussian emission scale in watts. By default, use the greater of 20 W
        and 8% of the median absolute finite target.
    min_score : float, optional
        Minimum dimensionless Pearson correlation between the warped target and
        smoothed power. Below this, ``matched`` is False. Default is 0.4.

    Returns
    -------
    ElasticAlignment
        Offset, score, acceptance decision, segment boundaries, and the candidate
        before terminal extension. ``bounds`` contains seconds from the start of
        ``observed`` and is empty when unmatched; the final bound can equal
        ``observed.size``. The unextended fields are ``None`` when unmatched.

    See Also
    --------
    :ref:`interval_detection_guide` : Read the interval-detection guide.

    Examples
    --------
    >>> observed = np.concatenate([
    ...     np.full(20, 100.0),
    ...     np.full(36, 180.0),
    ...     np.full(24, 220.0),
    ...     np.full(10, 100.0),
    ... ])
    >>> fit = align_elastic_segments(
    ...     observed, [30, 30], [180.0, 220.0],
    ...     min_slack_s=6, max_slack_s=12, smooth_s=1, grid_s=1, slack=0.25,
    ... )
    >>> bool(fit.matched), int(fit.offset), int(fit.bounds[-1])
    (True, 20, 80)
    """
    unmatched = ElasticAlignment(
        offset=0, score=float("nan"), matched=False, bounds=np.array([], dtype=np.int64)
    )
    observed_arr = _as_1d(observed)
    duration_arr = np.asarray(durations, dtype=np.int64).reshape(-1)
    target_arr = np.asarray(targets, dtype=np.float64).reshape(-1)
    if duration_arr.size != target_arr.size or duration_arr.size == 0:
        return unmatched
    if observed_arr.size == 0 or grid_s <= 0:
        return unmatched

    n_obs = int(observed_arr.size)
    n_bins = n_obs // grid_s
    if n_bins <= 0:
        return unmatched

    smoothed = _smooth(observed_arr, smooth_s)
    pref_n, pref_x, pref_xx = _prefixes(smoothed)
    edge_n, edge_x, edge_xx = _prefixes(observed_arr)
    sigma_w = float(sigma) if sigma is not None else _default_sigma(target_arr)
    sigma2 = max(sigma_w * sigma_w, _VAR_EPS)

    bands: list[tuple[int, int, int, int]] = []
    for duration in duration_arr:
        d = int(duration)
        half = min(max_slack_s, max(min_slack_s, int(round(slack * d))))
        lo_s = max(grid_s, d - half)
        hi_s = d + half
        lo_b = max(1, lo_s // grid_s)
        hi_b = max(lo_b, hi_s // grid_s)
        bands.append((d, half, lo_b, hi_b))

    min_total = sum(lo_b for _, _, lo_b, _ in bands)
    if min_total > n_bins:
        return unmatched

    n_steps = int(duration_arr.size)
    prev = np.zeros(n_bins + 1, dtype=np.float64)
    back = np.full((n_steps, n_bins + 1), -1, dtype=np.int32)
    mu_prev = float("nan")
    edge_s = max(grid_s, EDGE_S)

    for step, (prescribed, half, lo_b, hi_b) in enumerate(bands):
        mu = float(target_arr[step])
        new = np.full(n_bins + 1, _NEG, dtype=np.float64)
        step_back = back[step]
        for d_bins in range(lo_b, hi_b + 1):
            n_cand = n_bins + 1 - d_bins
            if n_cand <= 0:
                continue
            starts = np.arange(n_cand, dtype=np.int64)
            ends = starts + d_bins
            start_s = starts * grid_s
            emit = _window_scores(
                start_s,
                ends * grid_s,
                mu,
                pref_n,
                pref_x,
                pref_xx,
                sigma2,
                n_obs,
            )
            length_s = d_bins * grid_s
            pen = -DURATION_LAMBDA * ((length_s - prescribed) / max(half, 1)) ** 2
            edge = _start_edge_scores(
                start_s, mu_prev, mu, edge_n, edge_x, edge_xx, sigma2, n_obs, edge_s
            )
            cand = prev[starts] + emit + pen + EDGE_LAMBDA * edge
            better = cand > new[ends]
            if not np.any(better):
                continue
            new[ends[better]] = cand[better]
            step_back[ends[better]] = starts[better]
        prev = new
        mu_prev = mu

    end_times = np.arange(n_bins + 1, dtype=np.int64) * grid_s
    prev = prev + EDGE_LAMBDA * _leave_edge_scores(
        end_times, float(target_arr[-1]), edge_n, edge_x, edge_xx, sigma2, n_obs, edge_s
    )
    finite = np.isfinite(prev) & (prev > _NEG / 2)
    if not finite.any():
        return unmatched

    end_bin = int(np.argmax(np.where(finite, prev, _NEG)))
    edges = np.empty(n_steps + 1, dtype=np.int64)
    edges[-1] = end_bin
    cursor = end_bin
    for step in range(n_steps - 1, -1, -1):
        start_bin = int(back[step, cursor])
        if start_bin < 0:
            return unmatched
        edges[step] = start_bin
        cursor = start_bin
    bounds = edges * grid_s
    offset = int(bounds[0])
    last = int(bounds[-1])
    if last <= offset:
        return unmatched

    template = _warped_template(bounds, target_arr)
    score = _pearson(smoothed[offset:last], template)
    matched = bool(np.isfinite(score) and score >= min_score)
    if not matched:
        return ElasticAlignment(
            offset=0,
            score=score,
            matched=False,
            bounds=np.array([], dtype=np.int64),
        )

    unextended_bounds = bounds.copy()
    unextended_score = score
    prescribed, half, _, _ = bands[-1]
    terminal_end = _post_fit_terminal_end(observed_arr, bounds, sigma2, prescribed + half)
    if terminal_end != last:
        extended_bounds = bounds.copy()
        extended_bounds[-1] = terminal_end
        template = _warped_template(extended_bounds, target_arr)
        extended_score = _pearson(smoothed[offset:terminal_end], template)
        if np.isfinite(extended_score) and extended_score >= min_score:
            bounds = extended_bounds
            score = extended_score
    return ElasticAlignment(
        offset=offset,
        score=score,
        matched=True,
        bounds=bounds,
        unextended_bounds=unextended_bounds,
        unextended_score=unextended_score,
    )


def _post_fit_terminal_end(
    observed: np.ndarray, bounds: np.ndarray, sigma2: float, hi_s: int
) -> int:
    """Extend only within the last band when the raw tail continues the segment.

    One finite sample on either side cannot distinguish a sustained level
    change from noise, so two are required for the relative mean-shift test.
    """
    last = int(bounds[-1])
    if last >= observed.size or observed.size - int(bounds[-2]) > hi_s:
        return last
    left = observed[int(bounds[-2]) : last]
    right = observed[last:]
    left = left[np.isfinite(left)]
    right = right[np.isfinite(right)]
    n_left = int(left.size)
    n_right = int(right.size)
    if n_left < _MIN_TERMINAL_SAMPLES or n_right < _MIN_TERMINAL_SAMPLES:
        return last
    total = n_left + n_right
    effective_n = n_left * n_right / total
    mean_shift = float(np.mean(right) - np.mean(left))
    likelihood_ratio = effective_n * mean_shift**2 / sigma2
    if likelihood_ratio <= math.log(total):
        return int(observed.size)
    return last


def _default_sigma(targets: np.ndarray) -> float:
    usable = targets[np.isfinite(targets)]
    if usable.size == 0:
        return 20.0
    return max(20.0, SIGMA_FRAC * float(np.median(np.abs(usable))))


def _smooth(values: np.ndarray, window_s: int) -> np.ndarray:
    if window_s <= 1:
        return np.asarray(values, dtype=np.float64)
    return (
        pd.Series(values, dtype=np.float64)
        .rolling(int(window_s), min_periods=1, center=True)
        .mean()
        .to_numpy(dtype=np.float64)
    )


def _prefixes(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ok = np.isfinite(values)
    x = np.where(ok, values, 0.0)
    pref_n = np.empty(values.size + 1, dtype=np.float64)
    pref_x = np.empty(values.size + 1, dtype=np.float64)
    pref_xx = np.empty(values.size + 1, dtype=np.float64)
    pref_n[0] = 0.0
    pref_x[0] = 0.0
    pref_xx[0] = 0.0
    np.cumsum(ok.astype(np.float64), out=pref_n[1:])
    np.cumsum(x, out=pref_x[1:])
    np.cumsum(x * x, out=pref_xx[1:])
    return pref_n, pref_x, pref_xx


def _window_scores(
    starts: np.ndarray,
    ends: np.ndarray,
    mu: float,
    pref_n: np.ndarray,
    pref_x: np.ndarray,
    pref_xx: np.ndarray,
    sigma2: float,
    n_obs: int,
) -> np.ndarray:
    starts_c = np.clip(starts, 0, n_obs)
    ends_c = np.clip(ends, 0, n_obs)
    count = pref_n[ends_c] - pref_n[starts_c]
    length = np.maximum(ends_c - starts_c, 1).astype(np.float64)
    if not np.isfinite(mu):
        return np.zeros(starts.shape, dtype=np.float64)
    sx = pref_x[ends_c] - pref_x[starts_c]
    sxx = pref_xx[ends_c] - pref_xx[starts_c]
    sse = sxx - 2.0 * mu * sx + count * (mu * mu)
    mse = np.divide(sse, np.maximum(count, 1.0), dtype=np.float64)
    sparse = count < 0.5 * length
    scores = -mse / sigma2
    scores[sparse] = _NEG / 4
    return scores


def _mse_windows(
    starts: np.ndarray,
    ends: np.ndarray,
    mu: float,
    pref_n: np.ndarray,
    pref_x: np.ndarray,
    pref_xx: np.ndarray,
    n_obs: int,
) -> np.ndarray:
    starts_c = np.clip(starts, 0, n_obs)
    ends_c = np.clip(ends, 0, n_obs)
    count = pref_n[ends_c] - pref_n[starts_c]
    empty = count < 1.0
    sx = pref_x[ends_c] - pref_x[starts_c]
    sxx = pref_xx[ends_c] - pref_xx[starts_c]
    sse = sxx - 2.0 * mu * sx + count * (mu * mu)
    mse = np.divide(sse, np.maximum(count, 1.0), dtype=np.float64)
    mse[empty] = np.nan
    return mse


def _saturate(values: np.ndarray) -> np.ndarray:
    return EDGE_SATURATION * np.tanh(values / EDGE_SATURATION)


def _start_edge_scores(
    starts: np.ndarray,
    mu_prev: float,
    mu: float,
    pref_n: np.ndarray,
    pref_x: np.ndarray,
    pref_xx: np.ndarray,
    sigma2: float,
    n_obs: int,
    edge_s: int,
) -> np.ndarray:
    if not np.isfinite(mu):
        return np.zeros(starts.shape, dtype=np.float64)
    left = _mse_windows(starts - edge_s, starts, mu, pref_n, pref_x, pref_xx, n_obs)
    right = _mse_windows(starts, starts + edge_s, mu, pref_n, pref_x, pref_xx, n_obs)
    enter = (left - right) / sigma2
    enter[~np.isfinite(enter)] = 0.0
    if not np.isfinite(mu_prev):
        return _saturate(enter)
    leave = (
        _mse_windows(starts, starts + edge_s, mu_prev, pref_n, pref_x, pref_xx, n_obs)
        - _mse_windows(starts - edge_s, starts, mu_prev, pref_n, pref_x, pref_xx, n_obs)
    ) / sigma2
    leave[~np.isfinite(leave)] = 0.0
    return _saturate(enter) + _saturate(leave)


def _leave_edge_scores(
    ends: np.ndarray,
    mu: float,
    pref_n: np.ndarray,
    pref_x: np.ndarray,
    pref_xx: np.ndarray,
    sigma2: float,
    n_obs: int,
    edge_s: int,
) -> np.ndarray:
    if not np.isfinite(mu):
        return np.zeros(ends.shape, dtype=np.float64)
    left = _mse_windows(ends - edge_s, ends, mu, pref_n, pref_x, pref_xx, n_obs)
    right = _mse_windows(ends, ends + edge_s, mu, pref_n, pref_x, pref_xx, n_obs)
    leave = (right - left) / sigma2
    leave[~np.isfinite(leave)] = 0.0
    return _saturate(leave)


def _warped_template(bounds: np.ndarray, targets: np.ndarray) -> np.ndarray:
    parts: list[np.ndarray] = []
    for start, end, mu in zip(bounds[:-1], bounds[1:], targets, strict=True):
        n = int(end) - int(start)
        if n <= 0:
            continue
        fill = float(mu) if np.isfinite(mu) else np.nan
        parts.append(np.full(n, fill, dtype=np.float64))
    if not parts:
        return np.array([], dtype=np.float64)
    return np.concatenate(parts)


def _pearson(observed: np.ndarray, template: np.ndarray) -> float:
    n = min(observed.size, template.size)
    if n < 2:
        return float("nan")
    x = observed[:n]
    y = template[:n]
    ok = np.isfinite(x) & np.isfinite(y)
    if int(ok.sum()) < 2:
        return float("nan")
    x = x[ok]
    y = y[ok]
    x = x - x.mean()
    y = y - y.mean()
    denom = float(np.sqrt(np.dot(x, x) * np.dot(y, y)))
    if denom <= _VAR_EPS:
        return float("nan")
    return float(np.clip(np.dot(x, y) / denom, -1.0, 1.0))
