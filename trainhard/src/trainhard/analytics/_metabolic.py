"""Mader (2003) steady-state metabolic calibration for lab tests."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq, least_squares, minimize_scalar

from trainhard.analytics._physiology import CpetTest, LactateStepTest, ParameterEstimate

#: Oxidative phosphorylation ADP affinity in mmol²/L² (Hill coefficient two).
MADER_KS1 = 0.0635
#: Glycolytic PFK ADP affinity in mmol³/L³ (Hill coefficient three).
MADER_KS2 = 1.331
#: Lactate combustion per mL/(min*kg) of VO2 in mmol/(L*s).
MADER_OX_PER_VO2 = (0.02049 / 0.45) / 60.0
#: Energy equivalent of one litre of oxygen in kJ/L.
O2_ENERGY_KJ_PER_L = 20.9
#: Energy released by one gram of carbohydrate in kJ/g.
CHO_ENERGY_KJ_PER_G = 17.0
#: Energy released by one gram of fat in kJ/g.
FAT_ENERGY_KJ_PER_G = 39.0
#: Phosphagen delay before the glycolytic lactate surge in seconds.
SPRINT_ALACTIC_DELAY_S = 3.5


def mader_lactate_rates(
    vo2_ml_min_kg: float | np.ndarray,
    vo2_max_ml_min_kg: float | np.ndarray,
    vlamax_mmol_l_s: float | np.ndarray,
) -> tuple[float | np.ndarray, float | np.ndarray]:
    """Compute Mader steady-state lactate formation and oxidation rates.

    Evaluate the ADP-dependent glycolytic rate and the oxidative pyruvate /
    lactate combustion rate at a submaximal oxygen uptake. Inputs are relative
    to body mass and must be non-negative; ``vo2_ml_min_kg`` should be below
    ``vo2_max_ml_min_kg`` for the steady-state approximation.

    Parameters
    ----------
    vo2_ml_min_kg : float or numpy.ndarray
        Oxygen uptake in mL/(min*kg).
    vo2_max_ml_min_kg : float or numpy.ndarray
        Maximal oxygen uptake in mL/(min*kg); must be positive.
    vlamax_mmol_l_s : float or numpy.ndarray
        Maximal glycolytic rate in mmol/(L*s); must be non-negative.

    Returns
    -------
    tuple[float or numpy.ndarray, float or numpy.ndarray]
        Lactate formation ``v_la_ss`` and oxidation ``v_la_ox``, both in
        mmol/(L*s). Scalar inputs produce floats; array inputs produce arrays.

    Raises
    ------
    ValueError
        If an input is negative or maximal oxygen uptake is not positive.

    Examples
    --------
    >>> from trainhard.analytics import mader_lactate_rates
    >>> formation, oxidation = mader_lactate_rates(50.0, 65.0, 0.5)
    >>> formation > 0 and oxidation > 0
    True
    """
    vo2 = np.asarray(vo2_ml_min_kg, dtype=np.float64)
    vo2_max = np.asarray(vo2_max_ml_min_kg, dtype=np.float64)
    vlamax = np.asarray(vlamax_mmol_l_s, dtype=np.float64)
    if np.any(~np.isfinite(vo2)) or np.any(~np.isfinite(vo2_max)) or np.any(~np.isfinite(vlamax)):
        raise ValueError("Mader rate inputs must be finite")
    if np.any(vo2 < 0) or np.any(vo2_max <= 0) or np.any(vlamax < 0):
        raise ValueError("VO2 and VLamax must be non-negative and VO2max positive")
    adp = np.sqrt(MADER_KS1 * vo2 / np.maximum(1e-6, vo2_max - vo2))
    v_la_ss = vlamax / (1.0 + MADER_KS2 / np.maximum(1e-12, adp**3))
    v_la_ox = MADER_OX_PER_VO2 * vo2
    if v_la_ss.ndim == 0 and v_la_ox.ndim == 0:
        return float(v_la_ss), float(v_la_ox)
    return v_la_ss, v_la_ox


@dataclass(frozen=True)
class MetabolicProfile:
    """Store lab-calibrated Mader metabolic and coaching parameters.

    The profile combines measured laboratory kinetics with derived coaching thresholds and
    uncertainty estimates.

    Attributes
    ----------
    vo2_max_ml_min_kg : ParameterEstimate
        Maximal oxygen uptake in mL/(min*kg).
    vlamax_mmol_l_s : ParameterEstimate
        Maximal glycolytic rate in mmol/(L*s).
    gross_efficiency : ParameterEstimate
        Gross cycling efficiency as a dimensionless fraction.
    vo2_base_ml_min : float
        Intercept of the linear VO2-power relation in mL/min.
    vo2_slope_ml_min_per_w : float
        Slope of the linear VO2-power relation in mL/(min*W).
    lt1_watts : ParameterEstimate
        First lactate threshold power in watts.
    mlss_watts : ParameterEstimate
        Maximal lactate steady-state power in watts.
    fatmax_watts : ParameterEstimate
        Power at maximal fat-supported oxidative flux in watts.
    fatmax_g_per_min : float
        Fat oxidation at FatMax in g/min.
    cho_g_per_h_at_mlss : float
        Carbohydrate oxidation at MLSS in g/h.
    lactate_curve_r_squared : float or None
        Dimensionless lactate-curve coefficient of determination, or None when
        no step-test curve was fitted.
    warnings : tuple[str, ...]
        Calibration warnings (text).
    """

    vo2_max_ml_min_kg: ParameterEstimate
    vlamax_mmol_l_s: ParameterEstimate
    gross_efficiency: ParameterEstimate
    vo2_base_ml_min: float
    vo2_slope_ml_min_per_w: float
    lt1_watts: ParameterEstimate
    mlss_watts: ParameterEstimate
    fatmax_watts: ParameterEstimate
    fatmax_g_per_min: float
    cho_g_per_h_at_mlss: float
    lactate_curve_r_squared: float | None
    warnings: tuple[str, ...]


def _root_scan(function, lower: float, upper: float) -> float:
    """Find a root with brentq, scanning for a bracket when necessary."""
    if not np.isfinite(lower) or not np.isfinite(upper) or upper <= lower:
        return float("nan")
    try:
        return float(brentq(function, lower, upper))
    except ValueError:
        pass
    grid = np.linspace(lower, upper, 256)
    values = np.asarray([function(point) for point in grid], dtype=np.float64)
    for index in range(grid.size - 1):
        left, right = values[index], values[index + 1]
        if not np.isfinite(left) or not np.isfinite(right):
            continue
        if left == 0:
            return float(grid[index])
        if left * right < 0:
            return float(brentq(function, float(grid[index]), float(grid[index + 1])))
    if values[-1] == 0:
        return float(grid[-1])
    return float("nan")


def _jacobian_stderr(result: object, index: int = 0, *, floor: float = 0.01) -> float:
    """Return a finite one-sigma error from a least-squares Jacobian."""
    jacobian = np.asarray(getattr(result, "jac", np.empty((0, 0))), dtype=np.float64)
    residuals = np.asarray(getattr(result, "fun", np.empty(0)), dtype=np.float64)
    if jacobian.ndim != 2 or jacobian.shape[0] == 0 or jacobian.shape[1] <= index:
        return floor
    dof = max(1, residuals.size - jacobian.shape[1])
    variance = float(np.sum(residuals**2) / dof)
    covariance = np.linalg.pinv(jacobian.T @ jacobian, rcond=1e-12) * variance
    error = float(np.sqrt(max(0.0, covariance[index, index])))
    return float(np.clip(error if np.isfinite(error) else floor, floor, 0.20))


def _finite_stderr(value: float) -> float:
    """Return a finite, non-negative standard error with a 1 W floor."""
    return float(max(1.0, value)) if np.isfinite(value) and value >= 0 else 1.0


def _prior_value(prior: float | ParameterEstimate | None) -> tuple[float | None, float | None]:
    """Extract a numeric prior and its optional standard error."""
    if prior is None:
        return None, None
    if isinstance(prior, ParameterEstimate):
        return float(prior.value), prior.stderr
    return float(prior), None


def calibrate_metabolic_model(
    *,
    weight_kg: float | None,
    map_watts: float,
    cp_watts: float,
    vlamax_prior: float | ParameterEstimate | None = None,
    lactate_test: LactateStepTest | None = None,
    cpet_test: CpetTest | None = None,
) -> MetabolicProfile:
    """Calibrate a Mader metabolic profile from CPET and lactate measurements.

    Fit linear VO2-power kinetics, estimate VLamax from a lactate step test
    and optional sprint, then solve the Mader steady-state roots for MLSS,
    LT1, and FatMax. If body mass is unavailable, 70 kg is assumed and reported
    in ``warnings``. The function accepts either test independently; missing
    measurements use the documented population or power-curve priors. The
    step-test fit jointly estimates VLamax, baseline lactate, submaximal scale,
    and distribution scale with physical bounds and z-scaled residuals.

    Parameters
    ----------
    weight_kg : float or None
        Body mass in kilograms. Non-positive or missing values use 70 kg.
    map_watts : float
        Maximal aerobic power from the power-curve fit in watts.
    cp_watts : float
        Critical power from the power-curve fit in watts.
    vlamax_prior : float, ParameterEstimate, or None, optional
        Prior maximal glycolytic rate in mmol/(L*s). Default is None.
    lactate_test : LactateStepTest or None, optional
        Lactate stages and optional sprint delta. Default is None.
    cpet_test : CpetTest or None, optional
        Cardiopulmonary stages and optional absolute VO2max in mL/min.
        Default is None.

    Returns
    -------
    MetabolicProfile
        Calibrated metabolic parameters, coaching thresholds, and warnings.

    Raises
    ------
    ValueError
        If power, VO2, lactate, duration, or other required inputs are invalid.

    Examples
    --------
    >>> from trainhard.analytics import calibrate_metabolic_model
    >>> profile = calibrate_metabolic_model(
    ...     weight_kg=70.0, map_watts=360.0, cp_watts=300.0, vlamax_prior=0.5
    ... )
    >>> profile.mlss_watts.value > 0
    True
    """
    warnings: list[str] = []
    if weight_kg is None or not np.isfinite(weight_kg) or weight_kg <= 0:
        weight = 70.0
        warnings.append("Body weight missing; metabolic calibration assumed 70 kg.")
    else:
        weight = float(weight_kg)
    if not np.isfinite(map_watts) or map_watts <= 0 or not np.isfinite(cp_watts) or cp_watts <= 0:
        raise ValueError("map_watts and cp_watts must be finite and positive")

    cpet_stages = tuple(cpet_test.stages) if cpet_test is not None else ()
    for stage in cpet_stages:
        if (
            not np.isfinite(stage.power_watts)
            or not np.isfinite(stage.vo2_ml_min)
            or stage.power_watts <= 0
            or stage.vo2_ml_min <= 0
        ):
            raise ValueError("CPET stage power and VO2 must be finite and positive")
    lactate_stages = tuple(lactate_test.stages) if lactate_test is not None else ()
    for stage in lactate_stages:
        if (
            not np.isfinite(stage.power_watts)
            or not np.isfinite(stage.lactate_mmol_l)
            or not np.isfinite(stage.duration_s)
            or stage.power_watts <= 0
            or stage.lactate_mmol_l < 0
            or stage.duration_s <= 0
        ):
            raise ValueError("Invalid lactate stage power, lactate, or duration")

    # Step A: fit absolute VO2 (mL/min) against power (W).
    vo2_max_source = "prior_guided"
    if len(cpet_stages) >= 2:
        powers = np.asarray([stage.power_watts for stage in cpet_stages], dtype=np.float64)
        vo2_values = np.asarray([stage.vo2_ml_min for stage in cpet_stages], dtype=np.float64)

        def vo2_residuals(parameters: np.ndarray) -> np.ndarray:
            return parameters[0] + parameters[1] * powers - vo2_values

        vo2_fit = least_squares(
            vo2_residuals,
            np.array([350.0, 10.8]),
            bounds=([150.0, 8.5], [700.0, 13.5]),
            x_scale="jac",
        )
        vo2_base, vo2_slope = map(float, vo2_fit.x)
        vo2_residual_sd = float(np.sqrt(np.sum(vo2_fit.fun**2) / max(1, len(cpet_stages) - 2)))
        median_power = float(np.median(powers))
        median_vo2 = vo2_base + vo2_slope * median_power
        ge_value = float(
            np.clip(
                median_power * 60.0 / (O2_ENERGY_KJ_PER_L * max(median_vo2, 1e-6)),
                0.16,
                0.27,
            )
        )
        ge_stderr = float(np.clip(ge_value * vo2_residual_sd / max(median_vo2, 1.0), 0.002, 0.015))
        gross_efficiency = ParameterEstimate(ge_value, ge_stderr, "measured")
        if cpet_test is not None and cpet_test.vo2_max_ml_min is not None:
            vo2_max_absolute = float(cpet_test.vo2_max_ml_min)
        else:
            vo2_max_absolute = float(np.max(vo2_values))
        vo2_max_source = "measured"
        vo2_max_stderr = max(0.5, vo2_residual_sd / weight)
    else:
        vo2_base = 350.0
        vo2_slope = 10.8
        gross_efficiency = ParameterEstimate(0.215, 0.015, "derived")
        if cpet_test is not None and cpet_test.vo2_max_ml_min is not None:
            vo2_max_absolute = float(cpet_test.vo2_max_ml_min)
            vo2_max_source = "measured"
            vo2_max_stderr = 1.5
        else:
            vo2_max_absolute = vo2_base + vo2_slope * map_watts
            vo2_max_stderr = max(1.5, 0.05 * vo2_max_absolute / weight)
        if cpet_test is not None:
            warnings.append("Fewer than two CPET stages; population VO2 kinetics assumed.")
    if not np.isfinite(vo2_max_absolute) or vo2_max_absolute <= 0:
        raise ValueError("VO2max must be finite and positive")
    vo2_max_relative = vo2_max_absolute / weight
    vo2_max_estimate = ParameterEstimate(
        float(vo2_max_relative), float(vo2_max_stderr), vo2_max_source
    )

    def _rates_at_power(
        power: float, vlamax: float, vo2_max_override: float | None = None
    ) -> tuple[float, float]:
        vo2_absolute = vo2_base + vo2_slope * power
        vo2_max = vo2_max_relative if vo2_max_override is None else vo2_max_override
        formation, oxidation = mader_lactate_rates(vo2_absolute / weight, vo2_max, vlamax)
        return float(formation), float(oxidation)

    p_at_vo2max = max(1.0, (vo2_max_absolute - vo2_base) / vo2_slope)

    def _mlss_for(vlamax: float, vo2_max_override: float | None = None) -> float:
        upper = max(1.001, p_at_vo2max * 0.99)

        def _difference(power: float) -> float:
            formation, oxidation = _rates_at_power(power, vlamax, vo2_max_override)
            return formation - oxidation

        return _root_scan(_difference, 1.0, upper)

    # Step B: estimate VLamax from sprint and/or the sorted step-test stages.
    sprint_vlamax = None
    if lactate_test is not None:
        delta = lactate_test.sprint_delta_lactate_mmol_l
        duration = lactate_test.sprint_duration_s
        if delta is not None and (not np.isfinite(delta) or delta < 0):
            raise ValueError("sprint_delta_lactate_mmol_l must be finite and non-negative")
        if not np.isfinite(duration) or duration < 0:
            raise ValueError("sprint_duration_s must be finite and non-negative")
        if delta is not None and delta > 0 and duration > SPRINT_ALACTIC_DELAY_S:
            sprint_vlamax = float(np.clip(delta / (duration - SPRINT_ALACTIC_DELAY_S), 0.15, 1.30))

    prior_value, prior_stderr = _prior_value(vlamax_prior)
    lactate_r_squared: float | None = None
    if len(lactate_stages) >= 3:
        ordered_stages = sorted(lactate_stages, key=lambda stage: stage.power_watts)
        stage_powers = np.asarray([stage.power_watts for stage in ordered_stages], dtype=np.float64)
        stage_durations = np.asarray(
            [stage.duration_s for stage in ordered_stages], dtype=np.float64
        )
        observed = np.asarray([stage.lactate_mmol_l for stage in ordered_stages], dtype=np.float64)
        initial_vlamax = sprint_vlamax if sprint_vlamax is not None else prior_value
        if initial_vlamax is None:
            initial_vlamax = 0.5
        sigma_la = 0.35

        def predict_lactate(parameters: np.ndarray) -> np.ndarray:
            vlamax, la_base, submax_scale, dist_scale = parameters
            rates = [_rates_at_power(float(power), float(vlamax)) for power in stage_powers]
            formation = np.asarray([rate[0] for rate in rates], dtype=np.float64)
            oxidation = np.asarray([rate[1] for rate in rates], dtype=np.float64)
            submax_ratio = np.minimum(1.0, formation / np.maximum(oxidation, 1e-6)) ** 2
            cum_excess = np.cumsum(np.maximum(0.0, formation - oxidation) * stage_durations)
            return la_base + submax_scale * submax_ratio + dist_scale * cum_excess

        def lactate_residuals(parameters: np.ndarray) -> np.ndarray:
            residuals = (predict_lactate(parameters) - observed) / sigma_la
            if sprint_vlamax is not None:
                # Both stage and sprint residuals are now dimensionless z-scores.
                residuals = np.concatenate(
                    [residuals, np.array([(parameters[0] - sprint_vlamax) / 0.06])]
                )
            return residuals

        initial_parameters = np.array(
            [
                np.clip(initial_vlamax, 0.15, 1.30),
                np.clip(observed[0], 0.4, 2.5),
                1.8,
                0.45,
            ]
        )
        lower_bounds = np.array([0.15, 0.4, 0.5, 0.15])
        upper_bounds = np.array([1.30, 2.5, 3.5, 1.5])
        starts = [
            initial_parameters,
            np.array([0.30, initial_parameters[1], 1.5, 0.15]),
            np.array([0.50, initial_parameters[1], 2.5, 0.15]),
            np.array([0.80, initial_parameters[1], 1.5, 0.30]),
            np.array([0.50, initial_parameters[1], 3.0, 1.0]),
            np.array([1.00, initial_parameters[1], 2.0, 0.60]),
        ]
        lactate_fit = None
        best_cost = np.inf
        for start in starts:
            start = np.clip(start, lower_bounds + 1e-9, upper_bounds - 1e-9)
            candidate = least_squares(
                lactate_residuals,
                start,
                bounds=(lower_bounds, upper_bounds),
                x_scale="jac",
                max_nfev=5000,
            )
            cost = float(np.sum(candidate.fun**2))
            if cost < best_cost:
                lactate_fit = candidate
                best_cost = cost
        if lactate_fit is None:
            raise ValueError("The lactate step-test fit could not be computed")
        vlamax_value = float(lactate_fit.x[0])
        vlamax_stderr = _jacobian_stderr(lactate_fit, floor=0.01)
        vlamax_source = "measured"
        fitted_lactate = predict_lactate(lactate_fit.x)
        ss_res = float(np.sum((fitted_lactate - observed) ** 2))
        ss_tot = float(np.sum((observed - np.mean(observed)) ** 2))
        lactate_r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else None
    elif sprint_vlamax is not None:
        vlamax_value = sprint_vlamax
        vlamax_stderr = 0.06
        vlamax_source = "measured"
    elif prior_value is not None:
        vlamax_value = float(np.clip(prior_value, 0.15, 1.30))
        vlamax_stderr = float(prior_stderr if prior_stderr is not None else 0.07)
        vlamax_source = "prior_guided"
    else:
        target_mlss = cp_watts * 0.96
        vlamax_value = float(
            np.clip(
                _root_scan(lambda value: _mlss_for(value) - target_mlss, 0.15, 1.30),
                0.15,
                1.30,
            )
        )
        if not np.isfinite(vlamax_value):
            vlamax_value = 0.5
            warnings.append("Could not solve VLamax from CP; used 0.50 mmol/(L*s).")
        vlamax_stderr = 0.07
        vlamax_source = "prior_guided"
    vlamax_estimate = ParameterEstimate(vlamax_value, vlamax_stderr, vlamax_source)

    # Step C: solve coaching roots and propagate laboratory uncertainty.
    mlss_value = _mlss_for(vlamax_value)
    if not np.isfinite(mlss_value):
        mlss_value = float(np.clip(cp_watts * 0.96, 1.0, p_at_vo2max * 0.99))
        warnings.append("MLSS root was outside the aerobic domain; used the CP anchor.")
    delta_vlamax = max(1e-4, abs(vlamax_value) * 1e-3)
    delta_vo2max = max(1e-3, abs(vo2_max_relative) * 1e-3)

    def _mlss_for_uncertainty(vlamax: float, vo2_max: float) -> float:
        value = _mlss_for(vlamax, vo2_max)
        return value if np.isfinite(value) else mlss_value

    vlamax_sensitivity = (
        _mlss_for_uncertainty(vlamax_value + delta_vlamax, vo2_max_relative)
        - _mlss_for_uncertainty(vlamax_value - delta_vlamax, vo2_max_relative)
    ) / (2.0 * delta_vlamax)
    vo2max_sensitivity = (
        _mlss_for_uncertainty(vlamax_value, vo2_max_relative + delta_vo2max)
        - _mlss_for_uncertainty(vlamax_value, vo2_max_relative - delta_vo2max)
    ) / (2.0 * delta_vo2max)
    mlss_variance = (vlamax_sensitivity * vlamax_stderr) ** 2
    mlss_variance += (vo2max_sensitivity * vo2_max_stderr) ** 2
    mlss_stderr = _finite_stderr(float(np.sqrt(mlss_variance)))

    def _lt1_difference(power: float) -> float:
        formation, oxidation = _rates_at_power(power, vlamax_value)
        return formation / max(oxidation, 1e-12) - 0.25

    lt1_value = _root_scan(_lt1_difference, 1.0, mlss_value)
    if not np.isfinite(lt1_value):
        lt1_value = 0.75 * mlss_value
        warnings.append("LT1 root was outside the MLSS domain; used 75% of MLSS.")
    lt1_value = float(np.clip(lt1_value, 1.0, mlss_value))
    lt1_stderr = _finite_stderr(mlss_stderr * lt1_value / max(mlss_value, 1.0))

    lower_fatmax = 0.15 * p_at_vo2max

    def _fat_flux(power: float) -> float:
        formation, oxidation = _rates_at_power(power, vlamax_value)
        return max(0.0, oxidation - formation)

    if lower_fatmax < mlss_value:
        fatmax_result = minimize_scalar(
            lambda power: -_fat_flux(power),
            bounds=(lower_fatmax, mlss_value),
            method="bounded",
        )
        fatmax_value = float(fatmax_result.x)
    else:
        fatmax_value = lower_fatmax
    # FatMax is reported below LT1, as in the unified coaching profile.
    fatmax_value = float(min(fatmax_value, 0.85 * lt1_value))
    fatmax_stderr = _finite_stderr(mlss_stderr * fatmax_value / max(mlss_value, 1.0))
    formation_at_fatmax, oxidation_at_fatmax = _rates_at_power(fatmax_value, vlamax_value)
    fat_fraction = float(
        np.clip(1.0 - formation_at_fatmax / max(oxidation_at_fatmax, 1e-12), 0.0, 1.0)
    )
    fatmax_g_per_min = float(
        np.clip(
            fatmax_value
            / gross_efficiency.value
            * 60.0
            / 1000.0
            * fat_fraction
            / FAT_ENERGY_KJ_PER_G,
            0.2,
            1.2,
        )
    )
    cho_g_per_h = float(mlss_value / gross_efficiency.value * 3.6 * 0.85 / CHO_ENERGY_KJ_PER_G)
    output_source = "measured" if lactate_test is not None else "prior_guided"
    return MetabolicProfile(
        vo2_max_ml_min_kg=vo2_max_estimate,
        vlamax_mmol_l_s=vlamax_estimate,
        gross_efficiency=gross_efficiency,
        vo2_base_ml_min=float(vo2_base),
        vo2_slope_ml_min_per_w=float(vo2_slope),
        lt1_watts=ParameterEstimate(lt1_value, lt1_stderr, output_source),
        mlss_watts=ParameterEstimate(mlss_value, mlss_stderr, output_source),
        fatmax_watts=ParameterEstimate(fatmax_value, fatmax_stderr, output_source),
        fatmax_g_per_min=fatmax_g_per_min,
        cho_g_per_h_at_mlss=cho_g_per_h,
        lactate_curve_r_squared=lactate_r_squared,
        warnings=tuple(warnings),
    )
