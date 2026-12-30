from __future__ import annotations

import numpy as np
import pytest
from scipy.optimize import brentq

from trainhard.analytics import (
    MADER_KS1,
    MADER_KS2,
    MADER_OX_PER_VO2,
    CpetStage,
    CpetTest,
    LactateStage,
    LactateStepTest,
    ParameterEstimate,
    ThresholdPriors,
    calibrate_metabolic_model,
    fit_capacity_model,
    mader_lactate_rates,
)

DURATIONS = np.array(
    [1, 5, 10, 20, 30, 60, 120, 180, 240, 300, 360, 420, 600, 1200, 1800, 3600],
    dtype=float,
)


def _power_curve(cp: float = 300.0, w_prime: float = 20_000.0, p_max: float = 1000.0):
    fade = 25.0 * np.maximum(0.0, np.log(DURATIONS / 1800.0))
    ceiling = max(1e-6, p_max - cp)
    w_eff = w_prime * (-np.expm1(-DURATIONS * ceiling / max(1e-6, w_prime)))
    return np.maximum(0.0, cp + w_eff / DURATIONS - fade)


def _lactate_test(
    vlamax: float,
    *,
    submax_scale: float = 1.8,
    distribution_scale: float = 0.15,
    sprint: bool = True,
    noise: float = 0.0,
) -> LactateStepTest:
    weight = 70.0
    base = 350.0
    slope = 10.8
    map_watts = 360.0
    vo2_max = (base + slope * map_watts) / weight
    powers = np.array([80.0, 130.0, 180.0, 230.0, 280.0, 330.0])
    durations = np.full(powers.shape, 180.0)
    formation, oxidation = mader_lactate_rates((base + slope * powers) / weight, vo2_max, vlamax)
    submax_ratio = np.minimum(1.0, formation / np.maximum(oxidation, 1e-6)) ** 2
    cum_excess = np.cumsum(np.maximum(0.0, formation - oxidation) * durations)
    lactate_values = 1.1 + submax_scale * submax_ratio + distribution_scale * cum_excess
    if noise:
        lactate_values = lactate_values + np.random.default_rng(42).normal(
            0.0, noise, lactate_values.shape
        )
    stages = tuple(
        LactateStage(float(power), float(lactate), 180)
        for power, lactate in zip(powers, lactate_values, strict=True)
    )
    return LactateStepTest(
        stages,
        sprint_duration_s=15.0,
        sprint_delta_lactate_mmol_l=vlamax * (15.0 - 3.5) if sprint else None,
    )


def _cpet_test() -> CpetTest:
    return CpetTest(
        tuple(CpetStage(power, 350.0 + 10.8 * power) for power in (100.0, 200.0, 300.0)),
        vo2_max_ml_min=350.0 + 10.8 * 360.0,
    )


def test_mader_crossover_and_coaching_ordering() -> None:
    crossovers = []
    coaching = []
    for vlamax in (0.30, 0.50, 0.80):
        root = brentq(
            lambda vo2, vlamax=vlamax: float(
                mader_lactate_rates(vo2, 65.0, vlamax)[0]
                - mader_lactate_rates(vo2, 65.0, vlamax)[1]
            ),
            1.0,
            64.99,
        )
        crossovers.append(root / 65.0)
        profile = calibrate_metabolic_model(
            weight_kg=70.0, map_watts=360.0, cp_watts=300.0, vlamax_prior=vlamax
        )
        vo2_max_absolute = profile.vo2_max_ml_min_kg.value * 70.0
        coaching.append(
            tuple(
                (profile.vo2_base_ml_min + profile.vo2_slope_ml_min_per_w * value)
                / vo2_max_absolute
                for value in (
                    profile.mlss_watts.value,
                    profile.lt1_watts.value,
                    profile.fatmax_watts.value,
                )
            )
        )

    assert crossovers[0] > crossovers[1] > crossovers[2]
    assert crossovers == pytest.approx([0.85, 0.785, 0.71], abs=0.025)
    for index in range(3):
        assert coaching[0][index] > coaching[1][index] > coaching[2][index]


def test_cpet_recovers_vo2_kinetics_and_efficiency() -> None:
    stages = tuple(CpetStage(power, 400.0 + 12.0 * power) for power in (100, 200, 300, 400))
    profile = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        vlamax_prior=0.5,
        cpet_test=CpetTest(stages, vo2_max_ml_min=5000.0),
    )

    assert profile.vo2_base_ml_min == pytest.approx(400.0)
    assert profile.vo2_slope_ml_min_per_w == pytest.approx(12.0)
    assert profile.vo2_max_ml_min_kg.value == pytest.approx(5000.0 / 70.0)
    median_power = float(np.median([100, 200, 300, 400]))
    expected_ge = median_power * 60.0 / (20.9 * (400.0 + 12.0 * median_power))
    assert profile.gross_efficiency.value == pytest.approx(expected_ge)
    assert profile.gross_efficiency.source == "measured"
    assert profile.gross_efficiency.stderr < 0.015


def test_lactate_step_and_sprint_recover_vlamax_and_coaching_outputs() -> None:
    true_vlamax = 0.55
    profile = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        lactate_test=_lactate_test(true_vlamax),
    )

    assert profile.vlamax_mmol_l_s.value == pytest.approx(true_vlamax, abs=0.03)
    assert profile.vlamax_mmol_l_s.source == "measured"
    assert profile.lactate_curve_r_squared > 0.95
    assert profile.lt1_watts.value < profile.mlss_watts.value
    assert profile.fatmax_watts.value < profile.lt1_watts.value
    assert 0.2 <= profile.fatmax_g_per_min <= 1.2
    assert profile.cho_g_per_h_at_mlss > 160.0
    assert profile.cho_g_per_h_at_mlss == pytest.approx(
        profile.mlss_watts.value / profile.gross_efficiency.value * 3.6 * 0.85 / 17.0
    )

    sprint_only = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        lactate_test=LactateStepTest(
            (), sprint_duration_s=15.0, sprint_delta_lactate_mmol_l=true_vlamax * 11.5
        ),
    )
    assert sprint_only.vlamax_mmol_l_s.value == pytest.approx(true_vlamax)
    assert sprint_only.vlamax_mmol_l_s.stderr == 0.06

    no_sprint = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        lactate_test=_lactate_test(0.55, sprint=False),
    )
    assert no_sprint.vlamax_mmol_l_s.value > 0.15
    assert no_sprint.vlamax_mmol_l_s.value == pytest.approx(0.55, abs=0.08)
    assert no_sprint.lactate_curve_r_squared > 0.95
    assert no_sprint.lt1_watts.value < no_sprint.mlss_watts.value <= 300.0 < 360.0

    alternate_scale = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        lactate_test=_lactate_test(0.55, submax_scale=2.4, distribution_scale=0.3),
    )
    assert alternate_scale.vlamax_mmol_l_s.value == pytest.approx(0.55, abs=0.05)
    assert alternate_scale.lactate_curve_r_squared > 0.95


def test_level3_integration_narrows_uncertainty_and_removes_deferred_warnings() -> None:
    powers = _power_curve()
    level1 = fit_capacity_model(DURATIONS, powers, weight_kg=70.0)
    level3 = fit_capacity_model(
        DURATIONS,
        powers,
        weight_kg=70.0,
        lactate_test=_lactate_test(0.55),
        cpet_test=_cpet_test(),
    )

    assert level3.calibration_level == 3
    assert level3.calibration_label == "Lab-calibrated"
    assert level3.vo2_max_ml_min_kg is not None
    assert level3.vo2_max_ml_min_kg.source == "measured"
    assert level3.vlamax_mmol_l_s.value == pytest.approx(0.55, abs=0.03)
    assert level3.lt2.value == level3.ftp.value
    assert level3.lt1.value < level3.lt2.value <= level3.cp.value < level3.map_watts.value
    assert level3.cp.stderr < level1.cp.stderr
    assert level3.lt2.stderr < level1.cp.stderr
    assert level3.vlamax_mmol_l_s.stderr < level1.vlamax_mmol_l_s.stderr
    assert not any("reserved for Phase 2" in warning for warning in level3.warnings)


def test_metabolic_validation_and_weight_fallback() -> None:
    with pytest.raises(ValueError):
        calibrate_metabolic_model(
            weight_kg=70.0,
            map_watts=360.0,
            cp_watts=300.0,
            cpet_test=CpetTest((CpetStage(-100.0, 2000.0),)),
        )
    with pytest.raises(ValueError):
        calibrate_metabolic_model(
            weight_kg=70.0,
            map_watts=360.0,
            cp_watts=300.0,
            lactate_test=LactateStepTest((LactateStage(100.0, -1.0),)),
        )
    with pytest.raises(ValueError):
        calibrate_metabolic_model(
            weight_kg=70.0,
            map_watts=360.0,
            cp_watts=300.0,
            lactate_test=LactateStepTest((LactateStage(100.0, 1.0, 0),)),
        )
    with pytest.raises(ValueError):
        fit_capacity_model(
            DURATIONS,
            _power_curve(),
            thresholds=ThresholdPriors(lt1_watts=300.0, vt2_watts=250.0),
        )

    fallback = calibrate_metabolic_model(
        weight_kg=None, map_watts=360.0, cp_watts=300.0, vlamax_prior=0.5
    )
    assert "Body weight missing; metabolic calibration assumed 70 kg." in fallback.warnings
    assert fallback.vo2_max_ml_min_kg.value == pytest.approx((350.0 + 10.8 * 360.0) / 70.0)


def test_cho_oxidation_is_not_capped_and_scales_with_mlss() -> None:
    stages = tuple(CpetStage(power, 400.0 + 12.0 * power) for power in (100, 200, 300, 400))
    profile = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        vlamax_prior=0.5,
        cpet_test=CpetTest(stages, vo2_max_ml_min=5000.0),
    )

    assert profile.mlss_watts.value == pytest.approx(300.0, abs=5.0)
    expected = profile.mlss_watts.value / profile.gross_efficiency.value * 3.6 * 0.85 / 17.0
    assert profile.cho_g_per_h_at_mlss == pytest.approx(expected)
    assert profile.cho_g_per_h_at_mlss > 160.0


def test_propagated_mlss_uncertainty_distinguishes_clean_and_prior_fits() -> None:
    clean = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        lactate_test=_lactate_test(0.55),
        cpet_test=_cpet_test(),
    )
    prior_only = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        vlamax_prior=ParameterEstimate(0.5, 0.18, "derived"),
    )
    noisy = calibrate_metabolic_model(
        weight_kg=70.0,
        map_watts=360.0,
        cp_watts=300.0,
        lactate_test=_lactate_test(0.55, noise=0.5),
        cpet_test=_cpet_test(),
    )

    assert prior_only.mlss_watts.stderr > clean.mlss_watts.stderr
    assert noisy.mlss_watts.stderr > clean.mlss_watts.stderr
    assert clean.mlss_watts.stderr >= 1.0
    assert clean.mlss_watts.stderr != 2.0
    assert np.isfinite(prior_only.mlss_watts.stderr)


def test_mader_constants() -> None:
    assert MADER_KS1 == 0.0635
    assert MADER_KS2 == 1.331
    assert pytest.approx((0.02049 / 0.45) / 60.0) == MADER_OX_PER_VO2
