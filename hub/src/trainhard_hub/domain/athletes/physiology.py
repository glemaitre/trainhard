"""Persistent lab tests and unified physiology use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard.analytics import (
    CapacityProfile,
    CpetStage,
    CpetTest,
    DomainWorkSummary,
    LactateStage,
    LactateStepTest,
    PowerDecompositionPoint,
    ThresholdPriors,
    compute_domain_work,
    compute_w_prime_balance,
    decompose_power_curve,
    fit_capacity_model,
    predict_capacity_power,
)

from trainhard_hub.domain.athletes.service import threshold_event_effective_on
from trainhard_hub.domain.exceptions import NotFoundError
from trainhard_hub.infrastructure.database.models import Athlete, AthleteLabTest

MAX_TRACK_DURATION_S = 48 * 3600


@dataclass(frozen=True)
class DurabilityPointData:
    duration_s: float
    power_watts: float


@dataclass(frozen=True)
class DurabilityCurveData:
    work_kj_kg: float
    points: list[DurabilityPointData]


@dataclass(frozen=True)
class CapacityModelData:
    profile: CapacityProfile
    observed_points: list[tuple[int, float]]
    decomposition: list[PowerDecompositionPoint]
    durability_curves: list[DurabilityCurveData]


@dataclass(frozen=True)
class WPrimePointData:
    t: float
    w_prime_bal_kj: float
    cp_eff_w: float


@dataclass(frozen=True)
class RideWPrimeData:
    domain_work: DomainWorkSummary
    points: list[WPrimePointData]
    matches_burned: int
    initial_w_prime_kj: float
    min_w_prime_bal_kj: float
    cho_g: float | None
    calibration_level: int


def create_lab_test(
    session: Session,
    athlete_id: uuid.UUID,
    *,
    tested_on: date,
    test_type: str,
    protocol: str | None = None,
    stages: list[dict[str, Any]] | None = None,
    sprint_power_watts: float | None = None,
    sprint_duration_s: float | None = None,
    sprint_delta_lactate_mmol_l: float | None = None,
    vo2_max_ml_min: float | None = None,
    notes: str | None = None,
) -> AthleteLabTest:
    """Create and flush one athlete lab test."""
    if session.get(Athlete, athlete_id) is None:
        raise NotFoundError("Athlete not found")
    row = AthleteLabTest(
        athlete_id=athlete_id,
        tested_on=tested_on,
        test_type=test_type,
        protocol=protocol,
        stages=stages or [],
        sprint_power_watts=sprint_power_watts,
        sprint_duration_s=sprint_duration_s,
        sprint_delta_lactate_mmol_l=sprint_delta_lactate_mmol_l,
        vo2_max_ml_min=vo2_max_ml_min,
        notes=notes,
    )
    session.add(row)
    session.flush()
    return row


def list_lab_tests(session: Session, athlete_id: uuid.UUID) -> list[AthleteLabTest]:
    """List an athlete's lab tests, newest test date and id first."""
    return list(
        session.scalars(
            select(AthleteLabTest)
            .where(AthleteLabTest.athlete_id == athlete_id)
            .order_by(AthleteLabTest.tested_on.desc(), AthleteLabTest.id.desc())
        ).all()
    )


def delete_lab_test(session: Session, athlete_id: uuid.UUID, test_id: int) -> None:
    """Delete a lab test only when it belongs to the athlete."""
    row = session.scalar(
        select(AthleteLabTest).where(
            AthleteLabTest.id == test_id,
            AthleteLabTest.athlete_id == athlete_id,
        )
    )
    if row is None:
        raise NotFoundError("Lab test not found")
    session.delete(row)
    session.flush()


def latest_lab_test_on(
    session: Session,
    athlete_id: uuid.UUID,
    test_type: str,
    on: date | None,
) -> AthleteLabTest | None:
    """Return the latest test of one type on or before ``on``."""
    statement = select(AthleteLabTest).where(
        AthleteLabTest.athlete_id == athlete_id,
        AthleteLabTest.test_type == test_type,
    )
    if on is not None:
        statement = statement.where(AthleteLabTest.tested_on <= on)
    return session.scalar(
        statement.order_by(AthleteLabTest.tested_on.desc(), AthleteLabTest.id.desc()).limit(1)
    )


def to_lactate_step_test(row: AthleteLabTest) -> LactateStepTest:
    """Convert a stored lactate test to the standalone library input."""
    return LactateStepTest(
        stages=tuple(
            LactateStage(
                power_watts=float(stage["power_watts"]),
                lactate_mmol_l=float(stage["lactate_mmol_l"]),
                duration_s=int(stage.get("duration_s", 180)),
                hr_bpm=(float(stage["hr_bpm"]) if stage.get("hr_bpm") is not None else None),
            )
            for stage in row.stages
        ),
        sprint_power_watts=row.sprint_power_watts,
        sprint_duration_s=(row.sprint_duration_s if row.sprint_duration_s is not None else 15.0),
        sprint_delta_lactate_mmol_l=row.sprint_delta_lactate_mmol_l,
    )


def to_cpet_test(row: AthleteLabTest) -> CpetTest:
    """Convert a stored CPET test to the standalone library input."""
    return CpetTest(
        stages=tuple(
            CpetStage(
                power_watts=float(stage["power_watts"]),
                vo2_ml_min=float(stage["vo2_ml_min"]),
                vco2_ml_min=(
                    float(stage["vco2_ml_min"]) if stage.get("vco2_ml_min") is not None else None
                ),
                hr_bpm=(float(stage["hr_bpm"]) if stage.get("hr_bpm") is not None else None),
            )
            for stage in row.stages
        ),
        vo2_max_ml_min=row.vo2_max_ml_min,
    )


def threshold_priors_on(
    session: Session,
    athlete_id: uuid.UUID,
    on: date | None,
) -> tuple[ThresholdPriors | None, list[str]]:
    """Resolve and sanitize date-effective thresholds without failing a ride."""
    effective_on = on or date.today()
    warnings: list[str] = []

    def value(metric: str) -> float | None:
        event = threshold_event_effective_on(
            session,
            athlete_id,
            metric,  # type: ignore[arg-type]
            effective_on,
            fallback_to_earliest=False,
        )
        if event is None or event.value is None:
            return None
        numeric = float(event.value)
        if not np.isfinite(numeric) or numeric <= 0:
            warnings.append("Ignored non-positive or non-finite historical thresholds.")
            return None
        return numeric

    priors = ThresholdPriors(
        lt1_watts=value("lt1_watts"),
        lt2_watts=value("lt2_watts"),
        vt1_watts=value("vt1_watts"),
        vt2_watts=value("vt2_watts"),
        hr_max_bpm=value("hr_max"),
    )
    t1 = priors.lt1_watts if priors.lt1_watts is not None else priors.vt1_watts
    t2 = priors.lt2_watts if priors.lt2_watts is not None else priors.vt2_watts
    if (
        priors.lt1_watts is not None
        and priors.lt2_watts is not None
        and priors.lt1_watts >= priors.lt2_watts
    ):
        warnings.append("Ignored inconsistent historical thresholds where T1 >= T2.")
        priors = replace(priors, lt1_watts=None, lt2_watts=None)
    if (
        priors.vt1_watts is not None
        and priors.vt2_watts is not None
        and priors.vt1_watts >= priors.vt2_watts
    ):
        if "Ignored inconsistent historical thresholds where T1 >= T2." not in warnings:
            warnings.append("Ignored inconsistent historical thresholds where T1 >= T2.")
        priors = replace(priors, vt1_watts=None, vt2_watts=None)
    t1 = priors.lt1_watts if priors.lt1_watts is not None else priors.vt1_watts
    t2 = priors.lt2_watts if priors.lt2_watts is not None else priors.vt2_watts
    if t1 is not None and t2 is not None and t1 >= t2:
        if "Ignored inconsistent historical thresholds where T1 >= T2." not in warnings:
            warnings.append("Ignored inconsistent historical thresholds where T1 >= T2.")
        return None, warnings
    if all(
        value is None
        for value in (
            priors.lt1_watts,
            priors.lt2_watts,
            priors.vt1_watts,
            priors.vt2_watts,
        )
    ):
        return None, warnings
    return priors, warnings


def resolve_threshold_priors(
    session: Session,
    athlete_id: uuid.UUID,
    on: date | None,
) -> ThresholdPriors | None:
    """Return sanitized priors for callers that do not consume warnings."""
    priors, _warnings = threshold_priors_on(session, athlete_id, on)
    return priors


def resolve_weight_kg(session: Session, athlete_id: uuid.UUID, on: date | None) -> float | None:
    """Resolve the latest body weight on or before ``on``."""
    event = threshold_event_effective_on(
        session,
        athlete_id,
        "weight_kg",
        on or date.today(),
        fallback_to_earliest=False,
    )
    return float(event.value) if event is not None and event.value is not None else None


def build_capacity_profile(
    durations_s: list[float] | tuple[float, ...] | np.ndarray,
    max_power_w: list[float] | tuple[float, ...] | np.ndarray,
    *,
    weight_kg: float | None = None,
    after_work_curves: dict[float, tuple[list[float], list[float]]] | None = None,
    thresholds: ThresholdPriors | None = None,
    lactate_test: LactateStepTest | None = None,
    cpet_test: CpetTest | None = None,
) -> CapacityModelData:
    """Fit the unified profile and build its decomposition and durability curves."""
    durations = np.asarray(durations_s, dtype=np.float64).reshape(-1)
    powers = np.asarray(max_power_w, dtype=np.float64).reshape(-1)
    valid = np.isfinite(durations) & np.isfinite(powers) & (durations > 0) & (powers > 0)
    observed = sorted(
        (int(duration), float(power))
        for duration, power in zip(durations[valid], powers[valid], strict=True)
    )
    profile = fit_capacity_model(
        durations,
        powers,
        weight_kg=weight_kg,
        after_work_curves=(
            after_work_curves
            if after_work_curves is not None and weight_kg is not None and weight_kg > 0
            else None
        ),
        thresholds=thresholds,
        lactate_test=lactate_test,
        cpet_test=cpet_test,
    )
    curve_durations = np.geomspace(1.0, 14400.0, 35)
    decomposition = decompose_power_curve(profile, curve_durations)
    durability_curves: list[DurabilityCurveData] = []
    if profile.durability is not None:
        for work in (0.0, 15.0, 30.0):
            durability_curves.append(
                DurabilityCurveData(
                    work_kj_kg=work,
                    points=[
                        DurabilityPointData(
                            duration_s=float(duration),
                            power_watts=predict_capacity_power(profile, float(duration), work),
                        )
                        for duration in curve_durations
                    ],
                )
            )
    return CapacityModelData(
        profile=profile,
        observed_points=observed,
        decomposition=decomposition,
        durability_curves=durability_curves,
    )


def power_from_track(track: dict[str, Any]) -> np.ndarray:
    """Resample cached track points without inventing work during long gaps."""
    samples: list[tuple[float, float]] = []
    for point in track.get("points", []):
        try:
            t = float(point.get("t"))
            power = float(point.get("power"))
        except (TypeError, ValueError):
            continue
        if np.isfinite(t) and np.isfinite(power) and t >= 0:
            samples.append((t, max(0.0, power)))
    if not samples:
        return np.array([], dtype=np.float64)
    by_time = {t: power for t, power in samples}
    unique_times = np.asarray(sorted(by_time), dtype=np.float64)
    powers = np.asarray([by_time[t] for t in unique_times], dtype=np.float64)
    max_t = int(np.floor(unique_times[-1]))
    if max_t <= 0 or max_t > MAX_TRACK_DURATION_S:
        return np.array([], dtype=np.float64)

    positive_dt = np.diff(unique_times)
    positive_dt = positive_dt[positive_dt > 0]
    median_dt = float(np.median(positive_dt)) if positive_dt.size else 1.0
    gap_threshold = max(15.0, min(60.0, 3.0 * median_dt))
    grid = np.arange(max_t + 1, dtype=np.float64)
    resampled = np.interp(grid, unique_times, powers, left=0.0, right=0.0)
    for left, right in zip(unique_times[:-1], unique_times[1:], strict=True):
        if right - left > gap_threshold:
            start = int(np.ceil(left))
            stop = int(np.floor(right))
            if stop >= start:
                resampled[start : stop + 1] = 0.0
    for t, power in by_time.items():
        index = min(max_t, int(np.floor(t + 0.5)))
        resampled[index] = power
    return np.maximum(0.0, resampled)


def _count_matches_burned(balance_j: np.ndarray, initial_w_prime_j: float) -> int:
    """Count distinct hard excursions separated by a 90% recovery."""
    if initial_w_prime_j <= 0 or balance_j.size == 0:
        return 0
    burn_level = 0.80 * initial_w_prime_j
    recovery_level = 0.90 * initial_w_prime_j
    matches = 0
    in_excursion = False
    for value in balance_j:
        if not in_excursion and value <= burn_level:
            matches += 1
            in_excursion = True
        elif in_excursion and value >= recovery_level:
            in_excursion = False
    return matches


def compute_ride_w_prime_summary(
    power_1hz: np.ndarray,
    profile: CapacityProfile,
    *,
    max_points: int = 500,
) -> RideWPrimeData:
    """Compute domain work, W′ balance, matches, CHO, and light chart points."""
    if max_points <= 0:
        raise ValueError("max_points must be positive")
    power = np.asarray(power_1hz, dtype=np.float64).reshape(-1)
    power = np.maximum(0.0, np.nan_to_num(power, nan=0.0, posinf=0.0, neginf=0.0))
    domain_work = compute_domain_work(power, profile.lt1.value, profile.lt2.value)
    balance_j, cp_eff_w = compute_w_prime_balance(power, profile, fatigue_aware=True)
    initial_w_prime_j = max(0.0, profile.w_prime_kj.value * 1000.0)
    initial_w_prime_kj = initial_w_prime_j / 1000.0
    min_w_prime_bal_kj = float(np.min(balance_j) / 1000.0) if balance_j.size else initial_w_prime_kj
    cho_g = None
    if profile.cho_g_per_h_at_lt2 is not None and power.size and profile.lt2.value > 0:
        mean_intensity = float(np.mean(power)) / profile.lt2.value
        cho_g = float(profile.cho_g_per_h_at_lt2 * (power.size / 3600.0) * mean_intensity)

    if power.size:
        count = min(max_points, power.size)
        indices = np.unique(np.linspace(0, power.size - 1, num=count, dtype=int))
        points = [
            WPrimePointData(
                t=float(index),
                w_prime_bal_kj=float(balance_j[index] / 1000.0),
                cp_eff_w=float(cp_eff_w[index]),
            )
            for index in indices
        ]
    else:
        points = []
    return RideWPrimeData(
        domain_work=domain_work,
        points=points,
        matches_burned=_count_matches_burned(balance_j, initial_w_prime_j),
        initial_w_prime_kj=initial_w_prime_kj,
        min_w_prime_bal_kj=min_w_prime_bal_kj,
        cho_g=cho_g,
        calibration_level=profile.calibration_level,
    )
