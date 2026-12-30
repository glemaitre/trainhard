from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from trainhard.analytics import (
    CpetStage,
    CpetTest,
    DurabilityDecay,
    LactateStage,
    LactateStepTest,
    ThresholdPriors,
    compute_domain_work,
    compute_w_prime_balance,
    decompose_power_curve,
    fit_capacity_model,
    predict_capacity_power,
)

DURATIONS = np.array(
    [1, 5, 10, 20, 30, 60, 120, 180, 240, 300, 360, 420, 600, 1200, 1800, 3600],
    dtype=float,
)


def _synthetic_power(
    durations: np.ndarray,
    cp: float,
    w_prime_j: float,
    p_max: float,
    endurance_decay: float,
) -> np.ndarray:
    """Build an independent three-system curve for solver checks."""
    durations = np.maximum(np.asarray(durations, dtype=float), 1e-12)
    fade = endurance_decay * np.maximum(0.0, np.log(durations / 1800.0))
    ceiling = max(1e-6, p_max - cp)
    w_eff = w_prime_j * (-np.expm1(-durations * ceiling / max(1e-6, w_prime_j)))
    return np.maximum(0.0, cp + w_eff / durations - fade)


def test_power_only_profiles_recover_synthetic_capacities() -> None:
    profiles = {
        "sprinter": (250.0, 28_000.0, 1600.0, 20.0),
        "all-rounder": (300.0, 20_000.0, 1000.0, 25.0),
        "diesel": (350.0, 11_000.0, 650.0, 30.0),
    }
    fitted = {}
    for name, (cp, w_prime, p_max, decay) in profiles.items():
        power = _synthetic_power(DURATIONS, cp, w_prime, p_max, decay)
        profile = fit_capacity_model(DURATIONS, power, weight_kg=72.0)
        fitted[name] = profile
        assert profile.calibration_level == 1
        assert profile.calibration_label == "Power-only"
        assert profile.cp.value == pytest.approx(cp, rel=0.08)
        assert profile.w_prime_kj.value * 1000 == pytest.approx(w_prime, rel=0.08)
        assert profile.p_max.value == pytest.approx(p_max, rel=0.08)
        assert profile.endurance_decay_w == pytest.approx(decay, rel=0.15)
        expected_map = _synthetic_power(np.array([360.0]), cp, w_prime, p_max, decay)[0]
        assert profile.map_watts.value == pytest.approx(expected_map, rel=0.10)
        expected_vo2 = profile.map_watts.value / 0.215 * 60 / 20_900 * 1000 / 72
        assert profile.vo2_max_ml_min_kg is not None
        assert profile.vo2_max_ml_min_kg.value == pytest.approx(expected_vo2)
        assert 0 < profile.e_alac_kj.value <= profile.w_prime_kj.value
        ceiling_10s = max(1e-6, p_max - cp)
        w_eff_10s = w_prime * (-np.expm1(-10.0 * ceiling_10s / max(1e-6, w_prime)))
        expected_alac = min(
            w_prime / 1000.0,
            min(0.6 * w_prime, w_eff_10s * math.exp(-1.0)) / 1000.0,
        )
        assert profile.e_alac_kj.value == pytest.approx(expected_alac)
        assert profile.r_squared > 0.95
        grid = np.geomspace(1.0, 14_400.0, 100)
        predicted = np.array([predict_capacity_power(profile, t) for t in grid])
        assert np.all(np.diff(predicted) <= 1e-7)
        assert predict_capacity_power(profile, 1e-3) == pytest.approx(p_max, rel=1e-3)

    assert (
        fitted["sprinter"].vlamax_mmol_l_s.value
        > fitted["all-rounder"].vlamax_mmol_l_s.value
        > fitted["diesel"].vlamax_mmol_l_s.value
    )


def test_threshold_priors_anchor_level_two_and_narrow_cp_uncertainty() -> None:
    rng = np.random.default_rng(12)
    clean = _synthetic_power(DURATIONS, 300.0, 20_000.0, 1000.0, 25.0)
    noisy = np.minimum.accumulate(clean * np.exp(rng.normal(0.0, 0.08, clean.size)))
    level1 = fit_capacity_model(DURATIONS, noisy)
    level2 = fit_capacity_model(
        DURATIONS,
        noisy,
        thresholds=ThresholdPriors(lt1_watts=240.0, lt2_watts=290.0),
    )

    assert level2.calibration_level == 2
    assert level2.calibration_label == "Threshold-anchored"
    assert level2.lt1.value == 240.0
    assert level2.lt2.value == 290.0
    assert level2.lt1.source == "measured"
    assert level2.lt2.source == "measured"
    assert level2.cp.value == pytest.approx(290.0 / 0.96, rel=0.10)
    assert level2.cp.source == "prior_guided"
    assert level2.w_prime_kj.source == "prior_guided"
    assert 1.0 < level2.cp.stderr < level1.cp.stderr
    assert level2.cp.stderr < 15.0
    assert level2.vlamax_mmol_l_s.stderr < level1.vlamax_mmol_l_s.stderr

    vt_profile = fit_capacity_model(
        DURATIONS,
        noisy,
        thresholds=ThresholdPriors(vt1_watts=235.0, vt2_watts=285.0),
    )
    assert vt_profile.calibration_level == 2
    assert vt_profile.lt1.value == 235.0
    assert vt_profile.lt2.value == 285.0

    lt1_only = fit_capacity_model(DURATIONS, noisy, thresholds=ThresholdPriors(lt1_watts=240.0))
    assert lt1_only.calibration_level == 2
    assert lt1_only.lt1.value == 240.0
    assert lt1_only.cp.source == "power_fit"
    assert lt1_only.vlamax_mmol_l_s.stderr == level1.vlamax_mmol_l_s.stderr

    submaximal = fit_capacity_model(
        DURATIONS,
        noisy * 0.80,
        thresholds=ThresholdPriors(lt1_watts=240.0, lt2_watts=290.0),
    )
    assert submaximal.calibration_level == 2
    assert submaximal.cp.stderr < fit_capacity_model(DURATIONS, noisy * 0.80).cp.stderr


def test_durability_fit_and_fatigued_prediction() -> None:
    fresh_power = _synthetic_power(DURATIONS, 300.0, 20_000.0, 1000.0, 25.0)
    after_work = {}
    for work in (0.0, 5.0, 10.0, 15.0):
        excess = max(0.0, work - 2.0)
        cp = 300.0 * np.exp(-0.02 * excess)
        w_prime = 20_000.0 * np.exp(-0.03 * excess)
        durations = DURATIONS[DURATIONS >= 120]
        after_work[work] = (
            durations,
            _synthetic_power(durations, cp, w_prime, 1000.0, 25.0),
        )

    profile = fit_capacity_model(
        DURATIONS, fresh_power, weight_kg=72.0, after_work_curves=after_work
    )
    assert profile.durability is not None
    decay = profile.durability
    assert decay.cp_decay_per_kj_kg == pytest.approx(0.02, rel=0.35)
    assert decay.w_prime_decay_per_kj_kg == pytest.approx(0.03, rel=0.35)
    assert decay.onset_kj_kg == pytest.approx(2.0, abs=2.0)
    assert decay.cp_drop_15_kj_kg_pct > 0
    assert decay.w_prime_drop_15_kj_kg_pct > 0
    assert decay.sample_levels == 4
    assert predict_capacity_power(profile, 300.0, 15.0) < predict_capacity_power(profile, 300.0)

    assert fit_capacity_model(DURATIONS, fresh_power).durability is None
    sparse = fit_capacity_model(
        DURATIONS,
        fresh_power,
        after_work_curves={0.0: after_work[0.0], 5.0: after_work[5.0]},
    )
    assert sparse.durability is None


def test_decomposition_is_additive_and_bracketed() -> None:
    power = _synthetic_power(DURATIONS, 300.0, 20_000.0, 1000.0, 25.0)
    profile = fit_capacity_model(DURATIONS, power)
    durations = [1.0, 60.0, 360.0, 1800.0, 14_400.0]
    points = decompose_power_curve(profile, durations)
    assert [point.duration_s for point in points] == durations
    for point in points:
        assert point.alactic_watts >= 0
        assert point.lactic_watts >= 0
        assert point.aerobic_watts >= 0
        assert point.alactic_watts + point.lactic_watts + point.aerobic_watts == pytest.approx(
            point.total_watts
        )
        assert point.ci_low_watts <= point.total_watts <= point.ci_high_watts
        assert point.total_watts == pytest.approx(predict_capacity_power(profile, point.duration_s))

    filtered = decompose_power_curve(profile, [300, np.nan, 60, -5, 1200])
    assert [point.duration_s for point in filtered] == [60.0, 300.0, 1200.0]


def test_domain_work_uses_threshold_boundaries() -> None:
    summary = compute_domain_work(np.array([100.0, 150.0, 200.0, 250.0, 300.0]), 150.0, 250.0)
    assert summary.total_kj == pytest.approx(1.0)
    assert summary.moderate_kj == pytest.approx(0.1)
    assert summary.heavy_kj == pytest.approx(0.6)
    assert summary.severe_kj == pytest.approx(0.3)
    assert summary.above_t1_kj == pytest.approx(0.9)
    assert summary.moderate_kj + summary.heavy_kj + summary.severe_kj == summary.total_kj

    cleaned = compute_domain_work(
        np.array([-100.0, np.nan, np.inf, 100.0, 200.0, 300.0]), 150.0, 250.0
    )
    assert cleaned.total_kj == pytest.approx(0.6)
    assert cleaned.moderate_kj + cleaned.heavy_kj + cleaned.severe_kj == cleaned.total_kj
    for lt1, lt2 in ((0.0, 250.0), (250.0, 250.0), (300.0, 250.0), (np.nan, 250.0)):
        with pytest.raises(ValueError):
            compute_domain_work(np.array([100.0]), lt1, lt2)


def test_w_prime_balance_depletes_recovers_and_tracks_fatigue() -> None:
    power = _synthetic_power(DURATIONS, 300.0, 20_000.0, 1000.0, 25.0)
    profile = fit_capacity_model(DURATIONS, power, weight_kg=70.0)
    capacity = profile.w_prime_kj.value * 1000.0
    cp = profile.cp.value
    exhaustion_s = math.ceil(capacity / 20.0)
    hard_then_rest = np.full(exhaustion_s + 60, cp + 20.0)
    hard_then_rest[exhaustion_s:] = 0.0
    balance, cp_series = compute_w_prime_balance(hard_then_rest, profile, fatigue_aware=False)

    assert balance[exhaustion_s - 1] == 0.0
    assert balance[exhaustion_s - 2] > 0.0
    tau = 546.0 * math.exp(-0.01 * cp) + 316.0
    expected_recovery = capacity * (1.0 - math.exp(-60.0 / tau))
    assert balance[-1] == pytest.approx(expected_recovery, rel=1e-9)
    assert 0.15 < balance[-1] / capacity < 0.18
    assert np.all(cp_series == cp)

    below = compute_w_prime_balance(np.full(20, 100.0), profile, fatigue_aware=False)
    assert np.all(below[0] == pytest.approx(capacity))

    durability = DurabilityDecay(0.08, 0.04, 0.0, 0.0, 0.0, "total_kj_kg", 4)
    fatigued_profile = replace(profile, durability=durability)
    negative = np.array([-100.0, np.nan, np.inf, -50.0, 0.0, 100.0])
    cleaned = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 100.0])
    negative_balance, negative_cp = compute_w_prime_balance(negative, fatigued_profile)
    cleaned_balance, cleaned_cp = compute_w_prime_balance(cleaned, fatigued_profile)
    assert np.allclose(negative_balance, cleaned_balance)
    assert np.allclose(negative_cp, cleaned_cp)

    for capacity_kj in (0.0, -1.0):
        zero_capacity = replace(profile, w_prime_kj=replace(profile.w_prime_kj, value=capacity_kj))
        zero_balance, _ = compute_w_prime_balance(np.full(10, 500.0), zero_capacity)
        assert np.all(zero_balance == 0.0)

    steady = np.full(600, cp + 20.0)
    static_balance, static_cp = compute_w_prime_balance(steady, profile, fatigue_aware=False)
    fatigue_balance, fatigue_cp = compute_w_prime_balance(steady, fatigued_profile)
    assert fatigue_cp[-1] < fatigue_cp[0]
    assert np.all(static_cp == cp)
    assert fatigue_balance[-1] <= static_balance[-1]

    above_t1_profile = replace(
        fatigued_profile,
        durability=replace(durability, work_basis="above_t1_kj_kg"),
    )
    below_then_above = np.concatenate([np.full(100, 100.0), np.full(100, 500.0)])
    _, above_t1_cp = compute_w_prime_balance(below_then_above, above_t1_profile)
    assert above_t1_cp[99] == cp
    assert above_t1_cp[-1] < above_t1_cp[99]


def test_level3_cpet_preserves_cp_without_ratio_bias() -> None:
    powers = _synthetic_power(DURATIONS, 300.0, 20_000.0, 1000.0, 25.0)
    cpet = CpetTest(
        tuple(CpetStage(power, 350.0 + 10.8 * power) for power in (100.0, 200.0, 300.0)),
        vo2_max_ml_min=350.0 + 10.8 * 360.0,
    )
    profile = fit_capacity_model(DURATIONS, powers, weight_kg=70.0, cpet_test=cpet)

    assert profile.calibration_level == 3
    assert profile.cp.value == pytest.approx(300.0, rel=0.03)
    assert profile.cp.value >= 0.98 * 300.0
    assert profile.lt2.value <= profile.cp.value < profile.map_watts.value


def test_threshold_priors_reject_invalid_values() -> None:
    invalid = [
        ThresholdPriors(lt1_watts=0.0),
        ThresholdPriors(lt2_watts=np.nan),
        ThresholdPriors(vt1_watts=np.inf),
        ThresholdPriors(vt2_watts=-1.0),
        ThresholdPriors(hr_max_bpm=0.0),
        ThresholdPriors(lt1_watts=300.0, lt2_watts=300.0),
        ThresholdPriors(vt1_watts=301.0, vt2_watts=300.0),
        ThresholdPriors(lt1_watts=300.0, vt2_watts=250.0),
        ThresholdPriors(vt1_watts=300.0, lt2_watts=250.0),
    ]
    for thresholds in invalid:
        with pytest.raises(ValueError):
            fit_capacity_model([1, 60, 300], [500.0, 400.0, 300.0], thresholds=thresholds)


def test_sparse_invalid_and_level3_inputs_are_handled() -> None:
    with pytest.raises(ValueError, match="at least 3"):
        fit_capacity_model([1, 60], [500, 300])
    with pytest.raises(ValueError, match="same length"):
        fit_capacity_model([1, 60, 300], [500, 300])
    with pytest.raises(ValueError, match="duration_s"):
        predict_capacity_power(fit_capacity_model([1, 60, 300], [500, 400, 300]), 0.0)

    flat = fit_capacity_model([1, 60, 300, 1200], [250, 250, 250, 250])
    assert any("Flat" in warning for warning in flat.warnings)
    assert np.isfinite(flat.cp.value)
    assert 0 < flat.e_alac_kj.value <= flat.w_prime_kj.value

    lactate = LactateStepTest((LactateStage(200.0, 2.0),))
    cpet = CpetTest((CpetStage(200.0, 2000.0),))
    with_phase_two_data = fit_capacity_model(
        [1, 60, 300, 1200], [800, 500, 350, 250], lactate_test=lactate, cpet_test=cpet
    )
    assert with_phase_two_data.calibration_level == 3
    assert with_phase_two_data.calibration_label == "Lab-calibrated"
    assert not any("reserved for Phase 2" in warning for warning in with_phase_two_data.warnings)
