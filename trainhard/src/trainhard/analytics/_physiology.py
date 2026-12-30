"""Unified power-duration capacity and durability estimates.

The level 1--3 models in this module use a three-component power curve:
aerobic power, anaerobic power, and a rapid alactic fraction of the anaerobic
power. Level 3 adds Mader laboratory calibration; all levels remain field
estimates rather than a replacement for clinical interpretation.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from scipy.optimize import least_squares

from trainhard.analytics._power_curve import CP_TO_FTP_RATIO, DURATIONS_S


@dataclass(frozen=True)
class ParameterEstimate:
    """Store one estimated physiological parameter and its uncertainty.

    Keeping uncertainty and provenance beside the value preserves how each model input was obtained.

    Attributes
    ----------
    value : float
        Estimated parameter value in its native unit (for example W, kJ, or
        mmol/(L*s), as documented by the containing profile).
    stderr : float or None
        One-sigma standard error in the same native unit as ``value``. ``None``
        means that no uncertainty was estimated.
    source : {"measured", "prior_guided", "power_fit", "derived"}
        Provenance of the estimate.
    """

    value: float
    stderr: float | None
    source: Literal["measured", "prior_guided", "power_fit", "derived"]


@dataclass(frozen=True)
class ThresholdPriors:
    """Store optional laboratory or field threshold anchors.

    These optional anchors regularize the power-only fit without requiring a complete
    laboratory profile.

    Attributes
    ----------
    lt1_watts : float or None
        First lactate threshold power in watts. Default is None.
    lt2_watts : float or None
        Second lactate threshold power in watts. Default is None.
    vt1_watts : float or None
        First ventilatory threshold power in watts. Default is None.
    vt2_watts : float or None
        Second ventilatory threshold power in watts. Default is None.
    hr_max_bpm : float or None
        Maximum heart rate in beats per minute. Default is None.
    """

    lt1_watts: float | None = None
    lt2_watts: float | None = None
    vt1_watts: float | None = None
    vt2_watts: float | None = None
    hr_max_bpm: float | None = None


@dataclass(frozen=True)
class LactateStage:
    """Store one stage of a lactate step test.

    Each stage pairs mechanical power with the lactate response used to calibrate glycolytic
    metabolism.

    Attributes
    ----------
    power_watts : float
        Stage power in watts.
    lactate_mmol_l : float
        Blood lactate concentration in mmol/L.
    duration_s : int
        Stage duration in seconds. Default is 180.
    hr_bpm : float or None
        Stage heart rate in beats per minute. Default is None.
    """

    power_watts: float
    lactate_mmol_l: float
    duration_s: int = 180
    hr_bpm: float | None = None


@dataclass(frozen=True)
class LactateStepTest:
    """Store a lactate step test and an optional sprint measurement.

    The optional sprint measurement provides an independent glycolytic-rate estimate alongside
    the staged curve.

    Attributes
    ----------
    stages : tuple[LactateStage, ...]
        Ordered lactate stages.
    sprint_power_watts : float or None
        Sprint power in watts. Default is None.
    sprint_duration_s : float
        Sprint duration in seconds. Default is 15.0.
    sprint_delta_lactate_mmol_l : float or None
        Lactate change during the sprint in mmol/L. Default is None.
    """

    stages: tuple[LactateStage, ...]
    sprint_power_watts: float | None = None
    sprint_duration_s: float = 15.0
    sprint_delta_lactate_mmol_l: float | None = None


@dataclass(frozen=True)
class CpetStage:
    """Store one stage of a cardiopulmonary exercise test.

    Each stage links mechanical power to oxygen uptake and optional ventilatory and heart-rate
    responses.

    Attributes
    ----------
    power_watts : float
        Stage power in watts.
    vo2_ml_min : float
        Oxygen uptake in mL/min.
    vco2_ml_min : float or None
        Carbon dioxide production in mL/min. Default is None.
    hr_bpm : float or None
        Stage heart rate in beats per minute. Default is None.
    """

    power_watts: float
    vo2_ml_min: float
    vco2_ml_min: float | None = None
    hr_bpm: float | None = None


@dataclass(frozen=True)
class CpetTest:
    """Store a cardiopulmonary exercise test.

    The optional maximal oxygen uptake anchors the staged VO2-power relation when available.

    Attributes
    ----------
    stages : tuple[CpetStage, ...]
        Ordered cardiopulmonary stages.
    vo2_max_ml_min : float or None
        Measured maximal oxygen uptake in mL/min. Default is None.
    """

    stages: tuple[CpetStage, ...]
    vo2_max_ml_min: float | None = None


@dataclass(frozen=True)
class DurabilityDecay:
    """Store exponential capacity decay with accumulated work.

    The coefficients reduce critical power and W prime exponentially after normalized work passes
    the onset.

    Attributes
    ----------
    cp_decay_per_kj_kg : float
        Exponential critical-power decay rate, lambda CP, in (kJ/kg)^-1.
    w_prime_decay_per_kj_kg : float
        Exponential W prime decay rate, lambda W prime, in (kJ/kg)^-1.
    onset_kj_kg : float
        Work at which decay starts, E0, in kJ/kg.
    cp_drop_15_kj_kg_pct : float
        Critical-power percentage drop after 15 kJ/kg.
    w_prime_drop_15_kj_kg_pct : float
        W prime percentage drop after 15 kJ/kg.
    work_basis : {"total_kj_kg", "above_t1_kj_kg"}
        Work coordinate used for the decay rates.
    sample_levels : int
        Number of after-work curve levels used in the fit (count).
    """

    cp_decay_per_kj_kg: float
    w_prime_decay_per_kj_kg: float
    onset_kj_kg: float
    cp_drop_15_kj_kg_pct: float
    w_prime_drop_15_kj_kg_pct: float
    work_basis: Literal["total_kj_kg", "above_t1_kj_kg"]
    sample_levels: int


@dataclass(frozen=True)
class PowerDecompositionPoint:
    """Store the three-system decomposition at one duration.

    The raw components and confidence bounds support stacked plots while preserving total modeled
    power.

    Attributes
    ----------
    duration_s : float
        Effort duration in seconds.
    total_watts : float
        Total modeled power in watts.
    alactic_watts : float
        Alactic phosphocreatine contribution in watts.
    lactic_watts : float
        Lactic glycolytic contribution in watts.
    aerobic_watts : float
        Aerobic contribution in watts.
    ci_low_watts : float
        Lower 95 percent confidence bound in watts.
    ci_high_watts : float
        Upper 95 percent confidence bound in watts.
    """

    duration_s: float
    total_watts: float
    alactic_watts: float
    lactic_watts: float
    aerobic_watts: float
    ci_low_watts: float
    ci_high_watts: float


@dataclass(frozen=True)
class DomainWorkSummary:
    """Store work performed in each power domain.

    The T1 and T2 boundaries partition total ride work and its above-T1 subset.

    Attributes
    ----------
    total_kj : float
        Total work in kJ.
    moderate_kj : float
        Work below LT1 in kJ.
    heavy_kj : float
        Work from LT1 through LT2 in kJ.
    severe_kj : float
        Work above LT2 in kJ.
    above_t1_kj : float
        Heavy plus severe work in kJ.
    """

    total_kj: float
    moderate_kj: float
    heavy_kj: float
    severe_kj: float
    above_t1_kj: float


@dataclass(frozen=True)
class CapacityProfile:
    """Store a unified physiological capacity profile.

    Power-curve, threshold, and laboratory evidence share one calibration level and explicit
    parameter provenance.

    Attributes
    ----------
    calibration_level : {1, 2, 3}
        Dimensionless calibration level: power-only, threshold-anchored, or
        lab-calibrated.
    calibration_label : str
        Human-readable calibration label (text).
    weight_kg : float or None
        Body mass in kilograms, or None when unavailable at Levels 1--2.
        Level 3 records the warned 70 kg assumption when mass is missing.
    p_max : ParameterEstimate
        Peak neuromuscular and alactic ceiling in watts.
    e_alac_kj : ParameterEstimate
        Alactic work during a maximal 10 s phosphocreatine-depleting effort in kJ.
    w_prime_kj : ParameterEstimate
        Severe-domain work capacity above critical power in kJ.
    vlamax_mmol_l_s : ParameterEstimate
        Maximal glycolytic rate estimate in mmol/(L*s).
    cp : ParameterEstimate
        Aerobic heavy-to-severe ceiling, critical power, in watts.
    map_watts : ParameterEstimate
        Maximal aerobic power at ``t_map_s`` in watts.
    t_map_s : float
        Duration at maximal aerobic power in seconds.
    vo2_max_ml_min_kg : ParameterEstimate or None
        Maximal oxygen uptake in mL/(min*kg). Levels 1--2 return None without
        body mass; Level 3 can use its warned 70 kg assumption.
    gross_efficiency : ParameterEstimate
        Gross cycling efficiency as a dimensionless fraction.
    endurance_decay_w : float
        Aerobic fade in watts per natural-log duration unit beyond ``t_cp_max_s``.
    t_cp_max_s : float
        Duration where prolonged aerobic fade starts in seconds. The fit uses
        the default of 1800.0.
    lt1 : ParameterEstimate
        Moderate-to-heavy transition in watts.
    lt2 : ParameterEstimate
        Heavy-to-severe transition or MLSS in watts.
    ftp : ParameterEstimate
        Functional threshold power compatible with TSS and IF in watts.
    fatmax : ParameterEstimate
        Estimated peak fat-oxidation power in watts.
    cho_g_per_h_at_lt2 : float or None
        Estimated carbohydrate oxidation at LT2 in g/h.
    durability : DurabilityDecay or None
        Fitted durability decay, or None when insufficient after-work data exist.
    r_squared : float
        Dimensionless coefficient of determination for the power-curve fit.
    warnings : tuple[str, ...]
        Data-quality and calibration warnings (text).
    """

    calibration_level: Literal[1, 2, 3]
    calibration_label: str
    weight_kg: float | None
    p_max: ParameterEstimate
    e_alac_kj: ParameterEstimate
    w_prime_kj: ParameterEstimate
    vlamax_mmol_l_s: ParameterEstimate
    cp: ParameterEstimate
    map_watts: ParameterEstimate
    t_map_s: float
    vo2_max_ml_min_kg: ParameterEstimate | None
    gross_efficiency: ParameterEstimate
    endurance_decay_w: float
    t_cp_max_s: float
    lt1: ParameterEstimate
    lt2: ParameterEstimate
    ftp: ParameterEstimate
    fatmax: ParameterEstimate
    cho_g_per_h_at_lt2: float | None
    durability: DurabilityDecay | None
    r_squared: float
    warnings: tuple[str, ...]


_TAU_AERO_S = 25.0
_TAU_ALAC_S = 10.0
_T_CP_MAX_S = 1800.0
_GROSS_EFFICIENCY = 0.215
_O2_KJ_PER_L = 20.9


def _clean_curve(
    durations_s: Sequence[float] | np.ndarray,
    max_power_w: Sequence[float] | np.ndarray,
    *,
    minimum_s: float = 0.0,
    maximum_s: float = np.inf,
) -> tuple[np.ndarray, np.ndarray]:
    """Return sorted, finite, positive curve arrays."""
    durations = np.asarray(durations_s, dtype=np.float64).reshape(-1)
    powers = np.asarray(max_power_w, dtype=np.float64).reshape(-1)
    if durations.size != powers.size:
        raise ValueError("durations_s and max_power_w must have the same length")
    valid = (
        np.isfinite(durations)
        & np.isfinite(powers)
        & (durations > 0.0)
        & (durations >= minimum_s)
        & (durations <= maximum_s)
        & (powers > 0)
    )
    durations = durations[valid]
    powers = powers[valid]
    if durations.size == 0:
        return durations, powers
    order = np.argsort(durations, kind="stable")
    durations = durations[order]
    powers = powers[order]
    # A duration has one envelope value; retain its best observed effort.
    unique_durations, inverse = np.unique(durations, return_inverse=True)
    if unique_durations.size != durations.size:
        best = np.full(unique_durations.size, -np.inf)
        np.maximum.at(best, inverse, powers)
        durations = unique_durations
        powers = best
    return durations, powers


def _model_components(
    cp: float,
    w_prime_j: float,
    p_max: float,
    endurance_decay_w: float,
    durations_s: np.ndarray | float,
    *,
    t_cp_max_s: float = _T_CP_MAX_S,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Evaluate the monotonic omni-domain total and its three components."""
    t = np.maximum(np.asarray(durations_s, dtype=np.float64), 1e-12)
    cp = max(0.0, float(cp))
    w_prime_j = max(0.0, float(w_prime_j))
    p_max = max(0.0, float(p_max))
    endurance_decay_w = max(0.0, float(endurance_decay_w))
    fade = endurance_decay_w * np.maximum(0.0, np.log(t / t_cp_max_s))
    ceiling = max(1e-6, p_max - cp)
    w_eff = w_prime_j * (-np.expm1(-t * ceiling / max(1e-6, w_prime_j)))
    total = np.maximum(0.0, cp + w_eff / t - fade)

    aerobic_raw = np.maximum(0.0, cp - fade) * (-np.expm1(-t / _TAU_AERO_S))
    aerobic = np.minimum(total, aerobic_raw)
    anaerobic_total = np.maximum(0.0, total - aerobic)
    alactic = anaerobic_total * np.exp(-t / _TAU_ALAC_S)
    lactic = anaerobic_total - alactic
    return aerobic, alactic, lactic, total


def _effective_capacity(
    profile: CapacityProfile, work_kj_kg: float
) -> tuple[float, float, float, float]:
    """Return CP, W prime, P max, and aerobic fade at a work level."""
    cp = profile.cp.value
    w_prime_j = profile.w_prime_kj.value * 1000.0
    p_max = profile.p_max.value
    decay = profile.durability
    if decay is not None:
        excess_work = max(0.0, float(work_kj_kg) - decay.onset_kj_kg)
        cp_factor = np.exp(-decay.cp_decay_per_kj_kg * excess_work)
        w_prime_factor = np.exp(-decay.w_prime_decay_per_kj_kg * excess_work)
        cp *= cp_factor
        p_max = cp + max(0.0, profile.p_max.value - profile.cp.value) * w_prime_factor
        w_prime_j *= w_prime_factor
    return cp, w_prime_j, p_max, profile.endurance_decay_w


def _power_at_profile(
    profile: CapacityProfile, duration_s: float, work_kj_kg: float = 0.0
) -> tuple[float, float, float, float]:
    """Return aerobic, alactic, lactic, and total power for one point."""
    cp, w_prime_j, p_max, endurance_decay_w = _effective_capacity(profile, work_kj_kg)
    components = _model_components(
        cp,
        w_prime_j,
        p_max,
        endurance_decay_w,
        float(duration_s),
        t_cp_max_s=profile.t_cp_max_s,
    )
    return tuple(float(value) for value in components)


def predict_capacity_power(
    profile: CapacityProfile, duration_s: float, work_kj_kg: float = 0.0
) -> float:
    """Predict unified capacity power at a duration and accumulated work.

    The prediction includes duration-dependent anaerobic capacity, alactic ceiling, and
    accumulated-work durability.

    Parameters
    ----------
    profile : CapacityProfile
        Fitted capacity profile.
    duration_s : float
        Effort duration in seconds; must be finite and positive.
    work_kj_kg : float, optional
        Accumulated work in kJ/kg. Default is 0.0.

    Returns
    -------
    float
        Predicted total power in watts.

    Raises
    ------
    ValueError
        If ``duration_s`` is not finite and positive.

    Examples
    --------
    >>> from trainhard.analytics import fit_capacity_model, predict_capacity_power
    >>> profile = fit_capacity_model([1, 60, 300, 1200], [800, 500, 350, 250])
    >>> predict_capacity_power(profile, 300) > 0
    True
    """
    if not np.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("duration_s must be finite and positive")
    return _power_at_profile(profile, float(duration_s), max(0.0, work_kj_kg))[3]


def decompose_power_curve(
    profile: CapacityProfile,
    durations_s: Sequence[float] | None = None,
    work_kj_kg: float = 0.0,
) -> list[PowerDecompositionPoint]:
    """Decompose predicted power into aerobic, lactic, and alactic components.

    Each point retains the additive components, total power, and a confidence interval for plotting
    and analysis.

    Parameters
    ----------
    profile : CapacityProfile
        Fitted capacity profile.
    durations_s : sequence of float or None, optional
        Durations in seconds. Default is the standard one-second-to-four-hour
        :data:`trainhard.analytics.DURATIONS_S` ladder.
    work_kj_kg : float, optional
        Accumulated work in kJ/kg. Default is 0.0.

    Returns
    -------
    list[PowerDecompositionPoint]
        One decomposition point per valid duration, sorted by duration.

    Examples
    --------
    >>> from trainhard.analytics import decompose_power_curve, fit_capacity_model
    >>> profile = fit_capacity_model([1, 60, 300, 1200], [800, 500, 350, 250])
    >>> point = decompose_power_curve(profile, [60])[0]
    >>> point.alactic_watts + point.lactic_watts + point.aerobic_watts == point.total_watts
    True
    """
    durations = np.asarray(
        DURATIONS_S if durations_s is None else durations_s, dtype=np.float64
    ).reshape(-1)
    valid = durations[np.isfinite(durations) & (durations > 0)]
    points: list[PowerDecompositionPoint] = []
    for duration in np.sort(valid):
        duration = float(duration)
        aerobic, alactic, lactic, total = _power_at_profile(profile, duration, max(0.0, work_kj_kg))
        cp_error = profile.cp.stderr or max(0.05 * profile.cp.value, 1.0)
        wp_error = (profile.w_prime_kj.stderr or 0.20 * profile.w_prime_kj.value) * 1000.0
        p_max_error = profile.p_max.stderr or max(0.10 * profile.p_max.value, 1.0)
        cp_scale = max(profile.cp.value, 1.0)
        wp_scale = max(profile.w_prime_kj.value * 1000.0, 1.0)
        p_max_scale = max(profile.p_max.value, 1.0)
        variance = (cp_error * aerobic / cp_scale) ** 2
        variance += (wp_error * (alactic + lactic) / wp_scale) ** 2
        variance += (p_max_error * alactic / p_max_scale) ** 2
        # Keep a small floor for derived parameters and unreported covariance.
        sigma = np.sqrt(variance + (0.03 * total) ** 2)
        points.append(
            PowerDecompositionPoint(
                duration_s=duration,
                total_watts=total,
                alactic_watts=alactic,
                lactic_watts=lactic,
                aerobic_watts=aerobic,
                ci_low_watts=max(0.0, total - 1.96 * sigma),
                ci_high_watts=total + 1.96 * sigma,
            )
        )
    return points


def compute_domain_work(
    power_1hz: np.ndarray, lt1_watts: float, lt2_watts: float
) -> DomainWorkSummary:
    """Sum one-hertz power samples into moderate, heavy, and severe work.

    Each one-second sample contributes its watt-seconds to exactly one threshold-defined domain.

    Parameters
    ----------
    power_1hz : numpy.ndarray
        One-dimensional power samples in watts, one sample per second.
    lt1_watts : float
        Moderate-to-heavy threshold in watts.
    lt2_watts : float
        Heavy-to-severe threshold in watts.

    Returns
    -------
    DomainWorkSummary
        Work in kJ for each domain and for all domains above LT1. Negative and
        non-finite power samples are treated as zero.

    Raises
    ------
    ValueError
        If the thresholds are non-finite, non-positive, or not strictly ordered.

    Examples
    --------
    >>> import numpy as np
    >>> from trainhard.analytics import compute_domain_work
    >>> summary = compute_domain_work(np.array([100.0, 200.0, 300.0]), 150.0, 250.0)
    >>> round(summary.total_kj, 1), summary.moderate_kj, summary.heavy_kj, summary.severe_kj
    (0.6, 0.1, 0.2, 0.3)
    """
    if (
        not np.isfinite(lt1_watts)
        or not np.isfinite(lt2_watts)
        or lt1_watts <= 0
        or lt2_watts <= 0
        or lt1_watts >= lt2_watts
    ):
        raise ValueError("thresholds must be finite, positive, and satisfy lt1_watts < lt2_watts")
    power = np.asarray(power_1hz, dtype=np.float64).reshape(-1)
    power = np.maximum(0.0, np.nan_to_num(power, nan=0.0, posinf=0.0, neginf=0.0))
    moderate = power < lt1_watts
    severe = power > lt2_watts
    heavy = ~moderate & ~severe
    moderate_kj = float(power[moderate].sum() / 1000.0)
    heavy_kj = float(power[heavy].sum() / 1000.0)
    severe_kj = float(power[severe].sum() / 1000.0)
    total_kj = moderate_kj + heavy_kj + severe_kj
    return DomainWorkSummary(
        total_kj=total_kj,
        moderate_kj=moderate_kj,
        heavy_kj=heavy_kj,
        severe_kj=severe_kj,
        above_t1_kj=heavy_kj + severe_kj,
    )


def compute_w_prime_balance(
    power_1hz: np.ndarray,
    profile: CapacityProfile,
    *,
    fatigue_aware: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute Skiba W prime balance and effective critical power.

    Supra-CP samples deplete W prime linearly without recovery decay. Samples
    at or below CP recover exponentially using ``d_cp = CP - P`` and
    ``tau = 546 * exp(-0.01 * min(d_cp, 700)) + 316`` seconds. Each sample
    represents one second. When fatigue-aware decay is available, cumulative
    work reduces both critical power and the available W prime capacity.

    Parameters
    ----------
    power_1hz : numpy.ndarray
        One-dimensional power samples in watts, one sample per second.
    profile : CapacityProfile
        Fitted capacity profile containing CP and W prime.
    fatigue_aware : bool, optional
        Whether to apply fitted durability decay. Default is True.

    Returns
    -------
    tuple[numpy.ndarray, numpy.ndarray]
        Remaining W prime balance in joules and effective CP in watts, both
        with one value per input sample.

    Examples
    --------
    >>> import numpy as np
    >>> from trainhard.analytics import compute_w_prime_balance, fit_capacity_model
    >>> profile = fit_capacity_model([1, 60, 300, 1200], [800, 500, 350, 250])
    >>> balance, cp = compute_w_prime_balance(np.full(10, 100.0), profile)
    >>> balance.shape, cp.shape
    ((10,), (10,))
    """
    power = np.asarray(power_1hz, dtype=np.float64).reshape(-1)
    if power.size == 0:
        empty = np.array([], dtype=np.float64)
        return empty, empty.copy()
    power = np.maximum(0.0, np.nan_to_num(power, nan=0.0, posinf=0.0, neginf=0.0))
    cp_series = np.full(power.size, profile.cp.value, dtype=np.float64)
    capacity_series = np.full(power.size, profile.w_prime_kj.value * 1000.0, dtype=np.float64)
    decay = profile.durability
    if (
        fatigue_aware
        and decay is not None
        and profile.weight_kg is not None
        and profile.weight_kg > 0
    ):
        if decay.work_basis == "above_t1_kj_kg":
            work_power = np.where(power >= profile.lt1.value, power, 0.0)
        else:
            work_power = power
        cumulative_work = np.cumsum(work_power) / 1000.0 / profile.weight_kg
        excess_work = np.maximum(0.0, cumulative_work - decay.onset_kj_kg)
        cp_series *= np.exp(-decay.cp_decay_per_kj_kg * excess_work)
        capacity_series *= np.exp(-decay.w_prime_decay_per_kj_kg * excess_work)
    capacity_series = np.maximum(0.0, capacity_series)

    used = 0.0
    balance = np.empty(power.size, dtype=np.float64)
    for index in range(power.size):
        cap = float(capacity_series[index])
        p = float(power[index])
        cp = float(cp_series[index])
        if cap <= 0.0:
            used = 0.0
            balance[index] = 0.0
            continue
        if p > cp:
            used = min(cap, used + (p - cp))
        else:
            d_cp = cp - p
            tau = 546.0 * math.exp(-0.01 * min(d_cp, 700.0)) + 316.0
            used = min(cap, used * math.exp(-1.0 / tau))
        balance[index] = max(0.0, cap - used)
    return balance, cp_series


def _initial_parameters(
    durations: np.ndarray, powers: np.ndarray
) -> tuple[float, float, float, float]:
    """Estimate starting CP, W prime, P max, and aerobic fade from data."""
    short_power = float(powers[0])
    long_power = float(powers[-1])
    middle = (durations >= 120) & (durations <= 1800)
    cp0 = float(np.percentile(powers, 25))
    wp0 = max(1000.0, float(np.median(powers * durations)) * 0.1)
    if np.count_nonzero(middle) >= 2:
        slope, intercept = np.polyfit(1.0 / durations[middle], powers[middle], 1)
        if np.isfinite(intercept) and intercept > 0:
            cp0 = float(intercept)
        if np.isfinite(slope) and slope > 0:
            wp0 = float(slope)
    cp0 = float(np.clip(cp0, max(1.0, 0.1 * long_power), max(2.0, 1.5 * powers.max())))
    if not np.isfinite(wp0) or wp0 <= 0:
        wp0 = max(1000.0, float(np.median(np.maximum(0.0, powers - cp0) * durations)))
    wp0 = float(np.clip(wp0, 100.0, max(1000.0, 10.0 * powers.max() * durations.max())))
    p_max0 = max(short_power * 1.05, cp0 + 0.05 * powers.max(), powers.max() * 1.02)
    long = durations > _T_CP_MAX_S
    a0 = 0.0
    if np.count_nonzero(long) >= 2:
        slope, _ = np.polyfit(np.log(durations[long] / _T_CP_MAX_S), powers[long], 1)
        if np.isfinite(slope):
            a0 = max(0.0, -float(slope))
    a0 = float(np.clip(a0, 0.0, max(1.0, 0.5 * cp0)))
    return cp0, wp0, p_max0, a0


def _standard_errors(
    result: object,
    values: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    *,
    n_curve: int,
    cp_target: float | None = None,
    curve_scale: float = 1.0,
    prior_rel_sd: float = 0.03,
) -> np.ndarray:
    """Calculate curve and optional prior precision in parameter units."""
    jacobian = np.asarray(getattr(result, "jac", np.empty((0, 4))), dtype=np.float64)
    residuals = np.asarray(getattr(result, "fun", np.empty(0)), dtype=np.float64)
    fallback = np.maximum(np.abs(values) * 0.20, 1e-6)
    if (
        jacobian.ndim != 2
        or jacobian.shape[1] != 4
        or jacobian.shape[0] < n_curve
        or residuals.size < n_curve
        or n_curve <= 0
    ):
        return fallback
    curve_jacobian = jacobian[:n_curve] * curve_scale
    curve_residuals = residuals[:n_curve] * curve_scale
    dof = max(1, n_curve - values.size)
    # The floor represents a 2% power-meter/field-test noise floor.
    s2_curve = max(float(np.sum(curve_residuals**2) / dof), 0.02**2)
    precision = (curve_jacobian.T @ curve_jacobian) / max(s2_curve, 1e-6)
    if cp_target is not None:
        prior_jacobian = np.zeros((1, values.size), dtype=np.float64)
        prior_jacobian[0, 0] = 1.0 / cp_target
        precision = precision + (prior_jacobian.T @ prior_jacobian) / (prior_rel_sd**2)
    covariance = np.linalg.pinv(precision, rcond=1e-12)
    errors = np.sqrt(np.maximum(0.0, np.diag(covariance)))
    errors = np.where(np.isfinite(errors), errors, fallback)
    errors = np.where(errors > 0, errors, np.maximum(np.abs(values) * 1e-6, 1e-6))
    near_bound = np.isclose(values, lower, rtol=1e-4, atol=1e-8) | np.isclose(
        values, upper, rtol=1e-4, atol=1e-8
    )
    errors = np.where(near_bound, np.maximum(errors, fallback), errors)
    return np.minimum(errors, np.maximum(np.abs(values) * 5.0, fallback * 10.0))


def _fit_after_work_level(
    durations: np.ndarray, powers: np.ndarray, profile: CapacityProfile
) -> tuple[float, float] | None:
    """Fit one after-work level with either critical-power representation."""
    design = np.column_stack([np.ones(durations.size), 1.0 / durations])
    coefficients, _, _, _ = np.linalg.lstsq(design, powers, rcond=None)
    candidates: list[tuple[float, float, float]] = []
    if np.all(coefficients > 0):
        predicted = design @ coefficients
        cost = float(np.sum(((predicted - powers) / powers) ** 2))
        candidates.append((cost, float(coefficients[0]), float(coefficients[1])))

    initial = np.maximum(coefficients, [1e-3, 1.0])
    lower = np.array([1e-6, 1e-6])
    upper = np.array(
        [
            max(100.0, 3.0 * float(powers.max()), 3.0 * profile.cp.value),
            max(
                1000.0,
                10.0 * float(powers.max()) * float(durations.max()),
                10.0 * profile.w_prime_kj.value * 1000.0,
            ),
        ]
    )
    initial = np.minimum(np.maximum(initial, lower + 1e-9), upper - 1e-9)

    def _residuals(parameters: np.ndarray) -> np.ndarray:
        predicted = _model_components(
            parameters[0],
            parameters[1],
            profile.p_max.value,
            profile.endurance_decay_w,
            durations,
            t_cp_max_s=profile.t_cp_max_s,
        )[3]
        return (predicted - powers) / powers

    try:
        fit = least_squares(
            _residuals,
            initial,
            bounds=(lower, upper),
            method="trf",
            x_scale="jac",
            max_nfev=1000,
        )
    except (ValueError, FloatingPointError):
        fit = None
    if fit is not None and np.all(fit.x > 0):
        candidates.append((float(np.sum(fit.fun**2)), float(fit.x[0]), float(fit.x[1])))
    if not candidates:
        return None
    _, cp_value, w_prime_value = min(candidates, key=lambda candidate: candidate[0])
    return cp_value, w_prime_value


def _fit_durability(
    profile: CapacityProfile,
    after_work_curves: Mapping[float, tuple[Sequence[float], Sequence[float]]],
    work_basis: Literal["total_kj_kg", "above_t1_kj_kg"],
) -> DurabilityDecay | None:
    """Fit CP and W prime decay from after-work curves."""
    levels: list[tuple[float, float, float]] = []
    for work, curve in after_work_curves.items():
        try:
            work_value = float(work)
            durations_raw, powers_raw = curve
            durations, powers = _clean_curve(
                durations_raw, powers_raw, minimum_s=120.0, maximum_s=3600.0
            )
        except (TypeError, ValueError):
            continue
        if not np.isfinite(work_value) or work_value < 0 or durations.size < 3:
            continue
        level_fit = _fit_after_work_level(durations, powers, profile)
        if level_fit is None:
            continue
        cp_value, w_prime_value = level_fit
        levels.append((work_value, cp_value, w_prime_value))
    if len(levels) < 3 or len({level[0] for level in levels}) < 2:
        return None
    levels.sort(key=lambda level: level[0])
    work = np.asarray([level[0] for level in levels], dtype=np.float64)
    cp_values = np.asarray([level[1] for level in levels], dtype=np.float64)
    wp_values = np.asarray([level[2] for level in levels], dtype=np.float64)
    if work[-1] <= 0:
        return None
    if np.allclose(cp_values, cp_values[0]) and np.allclose(wp_values, wp_values[0]):
        return DurabilityDecay(0.0, 0.0, 0.0, 0.0, 0.0, work_basis, len(levels))
    # A measured zero-work level supplies the baseline when present; this
    # prevents a noisy fresh fit from being mistaken for durability decay.
    cp0 = max(cp_values[0] if work[0] == 0 else profile.cp.value, 1e-9)
    wp0 = max(
        wp_values[0] if work[0] == 0 else profile.w_prime_kj.value * 1000.0,
        1e-9,
    )
    log_cp_ratio = np.log(np.maximum(cp_values, 1e-12) / cp0)
    log_wp_ratio = np.log(np.maximum(wp_values, 1e-12) / wp0)

    def _residuals(parameters: np.ndarray) -> np.ndarray:
        lambda_cp, lambda_wp, onset = parameters
        effective_work = np.maximum(0.0, work - onset)
        return np.concatenate(
            [log_cp_ratio + lambda_cp * effective_work, log_wp_ratio + lambda_wp * effective_work]
        )

    initial = np.array([0.01, 0.01, 0.0])
    upper_onset = float(work[-1])
    try:
        fit = least_squares(
            _residuals,
            initial,
            bounds=([0.0, 0.0, 0.0], [10.0, 10.0, upper_onset]),
            x_scale="jac",
            max_nfev=2000,
        )
    except (ValueError, FloatingPointError):
        return None
    if not np.all(np.isfinite(fit.x)):
        return None
    lambda_cp, lambda_wp, onset = map(float, fit.x)
    cp_drop = 100.0 * (1.0 - np.exp(-lambda_cp * max(0.0, 15.0 - onset)))
    wp_drop = 100.0 * (1.0 - np.exp(-lambda_wp * max(0.0, 15.0 - onset)))
    return DurabilityDecay(
        cp_decay_per_kj_kg=lambda_cp,
        w_prime_decay_per_kj_kg=lambda_wp,
        onset_kj_kg=onset,
        cp_drop_15_kj_kg_pct=float(cp_drop),
        w_prime_drop_15_kj_kg_pct=float(wp_drop),
        work_basis=work_basis,
        sample_levels=len(levels),
    )


def _map_power(
    cp: float, w_prime_j: float, p_max: float, endurance_decay_w: float
) -> tuple[float, float]:
    """Return the MAP duration and power for fitted Omni-Domain parameters."""

    def _components_at(duration: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        return _model_components(cp, w_prime_j, p_max, endurance_decay_w, duration)

    t_map = 360.0
    for candidate in np.linspace(240.0, 420.0, 181):
        aerobic, _, _, total = _components_at(float(candidate))
        if total > 0 and aerobic / total >= 0.85:
            t_map = float(candidate)
            break
    return t_map, float(_components_at(t_map)[3])


def _vlamax_value(
    cp: float,
    w_prime_j: float,
    p_max: float,
    t1_prior: float | None,
    t2_prior: float | None,
) -> tuple[float, bool]:
    """Return the power-curve VLamax proxy and whether both anchors exist."""
    cp_scale = max(cp, 1e-6)
    work_ratio = w_prime_j / (cp_scale * 60.0)
    sprint_ratio = max(0.0, p_max - cp) / cp_scale
    proxy = work_ratio * (1.0 + sprint_ratio)
    both_thresholds = t1_prior is not None and t2_prior is not None
    if both_thresholds:
        proxy *= float(np.clip(0.80 / (t1_prior / t2_prior), 0.85, 1.15))
    return float(np.clip(0.20 + 0.05 * proxy, 0.20, 1.10)), both_thresholds


def fit_capacity_model(
    durations_s: Sequence[float] | np.ndarray,
    max_power_w: Sequence[float] | np.ndarray,
    *,
    weight_kg: float | None = None,
    after_work_curves: Mapping[float, tuple[Sequence[float], Sequence[float]]] | None = None,
    thresholds: ThresholdPriors | None = None,
    work_basis: Literal["total_kj_kg", "above_t1_kj_kg"] = "total_kj_kg",
    lactate_test: LactateStepTest | None = None,
    cpet_test: CpetTest | None = None,
) -> CapacityProfile:
    """Fit a level 1, 2, or 3 unified physiological capacity model.

    The four fitted parameters are critical power (CP), W prime, peak power,
    and prolonged aerobic fade. Relative residuals give short and long efforts
    comparable influence. An initial fit estimates relative curve RMS with a
    2 percent floor. Threshold priors add a Gaussian LT2/VT2 anchor and select
    level 2; the refit z-scales curve residuals and uses a 3 percent prior
    scale. Lactate or CPET measurements invoke Mader calibration, select level
    3, and refit CP with MLSS / CP_TO_FTP_RATIO as a 2.5 percent prior anchor.

    Parameters
    ----------
    durations_s : sequence of float or numpy.ndarray
        Effort durations in seconds.
    max_power_w : sequence of float or numpy.ndarray
        Maximum mean power for each duration in watts.
    weight_kg : float or None, optional
        Body mass in kilograms used for relative VO2 max and durability. Default
        is None.
    after_work_curves : mapping of float to tuple or None, optional
        Mapping from accumulated work in kJ/kg to ``(durations_s, max_power_w)``.
        Default is None.
    thresholds : ThresholdPriors or None, optional
        Optional LT1/LT2 or VT1/VT2 anchors in watts. Default is None.
    work_basis : {"total_kj_kg", "above_t1_kj_kg"}, optional
        Work coordinate for durability. Default is "total_kj_kg".
    lactate_test : LactateStepTest or None, optional
        Lactate stages and optional sprint measurements for Level 3. Default is None.
    cpet_test : CpetTest or None, optional
        CPET stages and optional VO2max for Level 3. Default is None.

    Returns
    -------
    CapacityProfile
        Fitted capacity, derived coaching parameters, uncertainty, and warnings.

    Raises
    ------
    ValueError
        If fewer than three valid positive points remain, input lengths differ,
        ``work_basis`` is unknown, or a threshold prior is invalid.

    Examples
    --------
    >>> from trainhard.analytics import fit_capacity_model
    >>> profile = fit_capacity_model([1, 60, 300, 1200], [800, 500, 350, 250])
    >>> profile.calibration_level, profile.calibration_label
    (1, 'Power-only')
    >>> profile.cp.value > 0
    True
    """
    if work_basis not in {"total_kj_kg", "above_t1_kj_kg"}:
        raise ValueError("work_basis must be 'total_kj_kg' or 'above_t1_kj_kg'")
    durations, powers = _clean_curve(durations_s, max_power_w)
    if durations.size < 3:
        raise ValueError("at least 3 valid positive power-curve points are required")

    warnings: list[str] = []
    if not np.any(durations <= 15):
        warnings.append("No short effort <= 15 s; Pmax and alactic energy are weakly constrained.")
    if not np.any((durations >= 180) & (durations <= 600)):
        warnings.append("No severe effort in 180-600 s; W prime is weakly constrained.")
    if not np.any(durations >= 1200):
        warnings.append("No threshold or endurance effort >= 1200 s; CP is weakly constrained.")
    if float(np.ptp(powers)) <= max(1e-6, 0.01 * float(np.mean(powers))):
        warnings.append("Flat power curve; capacity parameters are poorly identifiable.")
    t1_prior = None
    t2_prior = None
    if thresholds is not None:
        for name in ("lt1_watts", "lt2_watts", "vt1_watts", "vt2_watts", "hr_max_bpm"):
            value = getattr(thresholds, name)
            if value is not None and (not np.isfinite(value) or value <= 0):
                raise ValueError(f"{name} must be finite and positive when provided")
        if (
            thresholds.lt1_watts is not None
            and thresholds.lt2_watts is not None
            and thresholds.lt1_watts >= thresholds.lt2_watts
        ):
            raise ValueError("lt1_watts must be smaller than lt2_watts")
        if (
            thresholds.vt1_watts is not None
            and thresholds.vt2_watts is not None
            and thresholds.vt1_watts >= thresholds.vt2_watts
        ):
            raise ValueError("vt1_watts must be smaller than vt2_watts")
        t1_candidate = (
            thresholds.lt1_watts if thresholds.lt1_watts is not None else thresholds.vt1_watts
        )
        t2_candidate = (
            thresholds.lt2_watts if thresholds.lt2_watts is not None else thresholds.vt2_watts
        )
        if t1_candidate is not None and np.isfinite(t1_candidate) and t1_candidate > 0:
            t1_prior = float(t1_candidate)
        if t2_candidate is not None and np.isfinite(t2_candidate) and t2_candidate > 0:
            t2_prior = float(t2_candidate)
    if t1_prior is not None and t2_prior is not None and t1_prior >= t2_prior:
        raise ValueError("Resolved T1 prior must be smaller than T2 prior")
    level = 2 if t1_prior is not None or t2_prior is not None else 1
    label = "Threshold-anchored" if level == 2 else "Power-only"
    fitted_source = "prior_guided" if t2_prior is not None else "power_fit"
    cp_target = t2_prior / CP_TO_FTP_RATIO if t2_prior is not None else None

    cp0, wp0, p_max0, a0 = _initial_parameters(durations, powers)
    max_power = float(powers.max())
    max_duration = float(durations.max())
    cp_upper = max(100.0, 2.0 * max_power, 3.0 * cp0)
    if t2_prior is not None:
        cp_upper = max(cp_upper, 1.5 * t2_prior / CP_TO_FTP_RATIO)
    lower = np.array([max(1e-6, 0.02 * float(powers.min())), 1e-6, 1e-6, 0.0])
    upper = np.array(
        [
            cp_upper,
            max(1000.0, 5.0 * max_power * min(max_duration, 600.0), 5.0 * wp0),
            max(100.0, 4.0 * max_power, 2.0 * cp_upper, 2.0 * p_max0),
            max(100.0, 2.0 * max_power, 5.0 * a0),
        ]
    )

    sigma_curve = 1.0
    prior_scale = 1.0

    def _residuals(parameters: np.ndarray) -> np.ndarray:
        cp, w_prime_j, p_max, endurance_decay = parameters
        predicted = _model_components(cp, w_prime_j, p_max, endurance_decay, durations)[3]
        relative = ((predicted - powers) / powers) / sigma_curve
        # Pmax must remain above CP for the anaerobic ceiling to be meaningful.
        ceiling_penalty = min(0.0, p_max - cp) / max(1.0, cp) / sigma_curve
        pieces = [relative, np.array([ceiling_penalty])]
        if cp_target is not None:
            pieces.append(np.array([(cp - cp_target) / cp_target / prior_scale]))
        return np.concatenate(pieces)

    base = np.array([cp0, wp0, p_max0, a0], dtype=np.float64)
    starts = [
        base,
        np.array([cp0 * 0.8, wp0 * 1.5, p_max0 * 1.1, a0]),
        np.array([cp0 * 1.2, wp0 * 0.5, p_max0 * 0.9, max(a0, 0.05 * cp0)]),
    ]

    def _run_fit() -> object | None:
        best_result = None
        best_cost = np.inf
        for start in starts:
            start = np.minimum(np.maximum(start, lower + 1e-9), upper - 1e-9)
            try:
                result = least_squares(
                    _residuals,
                    start,
                    bounds=(lower, upper),
                    method="trf",
                    x_scale="jac",
                    max_nfev=1500,
                    ftol=1e-10,
                    xtol=1e-10,
                    gtol=1e-10,
                )
            except (ValueError, FloatingPointError):
                continue
            cost = float(np.sum(result.fun**2))
            if cost < best_cost:
                best_result = result
                best_cost = cost
        return best_result

    best_result = _run_fit()
    if best_result is None:
        raise ValueError("the capacity model could not be fitted")
    if cp_target is not None:
        raw_curve_residuals = np.asarray(best_result.fun[: durations.size], dtype=np.float64)
        sigma_curve = max(0.02, float(np.sqrt(np.mean(raw_curve_residuals**2))))
        prior_scale = 0.03
        refined_result = _run_fit()
        if refined_result is not None:
            best_result = refined_result
        else:
            sigma_curve = 1.0
            prior_scale = 1.0

    metabolic = None
    metabolic_prior_active = False
    if lactate_test is not None or cpet_test is not None:
        from trainhard.analytics._metabolic import calibrate_metabolic_model

        initial_values = np.asarray(best_result.x, dtype=np.float64)
        initial_cp, initial_wp, initial_pmax, initial_decay = map(float, initial_values)
        _, initial_map = _map_power(initial_cp, initial_wp, initial_pmax, initial_decay)
        initial_vlamax, _ = _vlamax_value(initial_cp, initial_wp, initial_pmax, t1_prior, t2_prior)
        metabolic = calibrate_metabolic_model(
            weight_kg=weight_kg,
            map_watts=initial_map,
            cp_watts=initial_cp,
            vlamax_prior=initial_vlamax,
            lactate_test=lactate_test,
            cpet_test=cpet_test,
        )
        previous_cp_target = cp_target
        previous_prior_scale = prior_scale
        cp_target = metabolic.mlss_watts.value / CP_TO_FTP_RATIO
        prior_scale = 0.025
        raw_curve_residuals = np.asarray(best_result.fun[: durations.size]) * sigma_curve
        sigma_curve = max(0.02, float(np.sqrt(np.mean(raw_curve_residuals**2))))
        upper[0] = max(upper[0], 1.5 * cp_target)
        upper[2] = max(upper[2], 2.0 * upper[0])
        refined_result = _run_fit()
        if refined_result is not None:
            best_result = refined_result
            metabolic_prior_active = True
        else:
            cp_target = previous_cp_target
            prior_scale = previous_prior_scale
            warnings.append("Level 3 CP refit failed; retained the initial power fit.")
        level = 3
        label = "Lab-calibrated"
        fitted_source = "prior_guided"

    values = np.asarray(best_result.x, dtype=np.float64)
    errors = _standard_errors(
        best_result,
        values,
        lower,
        upper,
        n_curve=durations.size,
        cp_target=cp_target,
        curve_scale=sigma_curve,
        prior_rel_sd=0.025 if metabolic_prior_active else 0.03,
    )
    if durations.size <= values.size:
        # Four parameters cannot be identified from three or four points;
        # do not report the interpolating fit's zero residual as certainty.
        errors = np.maximum(errors, np.maximum(np.abs(values) * 0.20, 1e-6))
    cp_value, wp_value, p_max_value, endurance_decay = map(float, values)
    cp_error, wp_error, p_max_error = map(float, errors[:3])
    predicted = _model_components(cp_value, wp_value, p_max_value, endurance_decay, durations)[3]
    ss_res = float(np.sum((predicted - powers) ** 2))
    ss_tot = float(np.sum((powers - powers.mean()) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0

    gross_efficiency = ParameterEstimate(_GROSS_EFFICIENCY, 0.015, "derived")
    cp_estimate = ParameterEstimate(cp_value, cp_error, fitted_source)
    wp_estimate = ParameterEstimate(wp_value / 1000.0, wp_error / 1000.0, fitted_source)
    p_max_estimate = ParameterEstimate(p_max_value, p_max_error, "power_fit")

    t_map, map_value = _map_power(cp_value, wp_value, p_max_value, endurance_decay)
    map_error = max(0.03 * map_value, cp_error * 0.5, wp_error / max(t_map, 1.0))
    map_estimate = ParameterEstimate(map_value, float(map_error), "derived")

    ceiling_10s = max(1e-6, p_max_value - cp_value)
    w_eff_10s = wp_value * (-np.expm1(-10.0 * ceiling_10s / max(1e-6, wp_value)))
    alactic_work_j = min(0.6 * wp_value, w_eff_10s * math.exp(-1.0))
    alactic_energy = min(wp_value / 1000.0, alactic_work_j / 1000.0)
    e_alac_estimate = ParameterEstimate(float(alactic_energy), None, "derived")

    vlamax_value, both_thresholds = _vlamax_value(
        cp_value, wp_value, p_max_value, t1_prior, t2_prior
    )
    vlamax_error = 0.08 if both_thresholds else 0.18
    vlamax_estimate = ParameterEstimate(
        vlamax_value, vlamax_error, "prior_guided" if t2_prior is not None else "derived"
    )

    if t2_prior is not None:
        lt2_estimate = ParameterEstimate(t2_prior, None, "measured")
    else:
        lt2_estimate = ParameterEstimate(0.96 * cp_value, cp_error * 0.96, "derived")
    if t1_prior is not None:
        lt1_estimate = ParameterEstimate(t1_prior, None, "measured")
    else:
        lt1_ratio = 0.82 - 0.08 * np.clip((vlamax_value - 0.20) / 0.90, 0.0, 1.0)
        lt1_value = float(lt2_estimate.value * lt1_ratio)
        lt1_error = None if lt2_estimate.stderr is None else float(lt2_estimate.stderr * lt1_ratio)
        lt1_estimate = ParameterEstimate(lt1_value, lt1_error, "derived")
    ftp_estimate = ParameterEstimate(lt2_estimate.value, lt2_estimate.stderr, "derived")
    fatmax_estimate = ParameterEstimate(
        0.85 * lt1_estimate.value,
        None if lt1_estimate.stderr is None else 0.85 * lt1_estimate.stderr,
        "derived",
    )
    cho_g_per_h = float(lt2_estimate.value / _GROSS_EFFICIENCY * 3.6 * 0.80 / 17.0)

    weight = None
    if weight_kg is not None and np.isfinite(weight_kg) and weight_kg > 0:
        weight = float(weight_kg)
    vo2_max = None
    if weight is not None:
        vo2_value = map_value / _GROSS_EFFICIENCY * 60.0 / (_O2_KJ_PER_L * 1000.0)
        vo2_value *= 1000.0 / weight
        vo2_error = vo2_value * np.sqrt(
            (map_error / max(map_value, 1e-9)) ** 2 + (0.015 / _GROSS_EFFICIENCY) ** 2
        )
        vo2_max = ParameterEstimate(float(vo2_value), float(vo2_error), "derived")

    profile = CapacityProfile(
        calibration_level=level,
        calibration_label=label,
        weight_kg=weight,
        p_max=p_max_estimate,
        e_alac_kj=e_alac_estimate,
        w_prime_kj=wp_estimate,
        vlamax_mmol_l_s=vlamax_estimate,
        cp=cp_estimate,
        map_watts=map_estimate,
        t_map_s=t_map,
        vo2_max_ml_min_kg=vo2_max,
        gross_efficiency=gross_efficiency,
        endurance_decay_w=endurance_decay,
        t_cp_max_s=_T_CP_MAX_S,
        lt1=lt1_estimate,
        lt2=lt2_estimate,
        ftp=ftp_estimate,
        fatmax=fatmax_estimate,
        cho_g_per_h_at_lt2=cho_g_per_h,
        durability=None,
        r_squared=float(r_squared),
        warnings=tuple(warnings),
    )
    if metabolic is not None:
        profile = replace(
            profile,
            calibration_level=3,
            calibration_label="Lab-calibrated",
            weight_kg=weight if weight is not None else 70.0,
            vo2_max_ml_min_kg=metabolic.vo2_max_ml_min_kg,
            vlamax_mmol_l_s=metabolic.vlamax_mmol_l_s,
            gross_efficiency=metabolic.gross_efficiency,
            lt1=metabolic.lt1_watts,
            lt2=metabolic.mlss_watts,
            ftp=ParameterEstimate(
                metabolic.mlss_watts.value,
                metabolic.mlss_watts.stderr,
                "derived",
            ),
            fatmax=metabolic.fatmax_watts,
            cho_g_per_h_at_lt2=metabolic.cho_g_per_h_at_mlss,
            warnings=tuple(warnings + list(metabolic.warnings)),
        )
    if after_work_curves:
        durability = _fit_durability(profile, after_work_curves, work_basis)
        if durability is not None:
            profile = replace(profile, durability=durability)
    return profile
