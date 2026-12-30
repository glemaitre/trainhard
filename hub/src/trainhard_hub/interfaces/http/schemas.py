"""Pydantic HTTP schemas and small access helpers."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trainhard_hub.domain.athletes.service import _CACHE_FIELDS, ThresholdMetric
from trainhard_hub.domain.athletes.teams import DEFAULT_TEAM_COLOR
from trainhard_hub.domain.exceptions import DomainError, NotFoundError
from trainhard_hub.domain.identity.service import (
    athlete_display_name,
    require_athlete_access,
)
from trainhard_hub.domain.planning.route import PlannedRoute
from trainhard_hub.domain.workouts.templates import (
    BlockLayout,
    SessionEnvironment,
    TemplateGroup,
)
from trainhard_hub.infrastructure.database.models import Athlete, User, Workout

FtpSource = Literal["ftp_20min", "ftp_60min", "ftp_cp2", "ftp_cp3", "tp", "map", "manual"]
MapSource = Literal["estimate", "ftp", "manual"]
HrSource = Literal["window_3m", "window_6m", "window_1y", "observed", "tp", "manual"]
WeightSource = Literal["manual", "tp"]
PowerZoneReference = Literal["coggan", "esie", "lactate", "ventilatory"]
HrZoneReference = Literal["esie", "coggan", "lactate", "ventilatory"]
LthrSource = Literal["lthr_20min", "lthr_30min", "field_test", "tp", "manual"]
LactateSource = Literal[
    "lactate_mod_dmax", "lactate_baseline_4mmol", "mlss_30min", "field_proxy", "manual"
]
VentilatorySource = Literal["cpet_ramp", "cpet_step", "talk_test", "manual"]


def _athlete_display_name(ath: Athlete | None) -> str | None:
    return athlete_display_name(ath)


def _require_workout_access(session, workout_id: int, user: User) -> Workout:
    w = session.get(Workout, workout_id)
    if w is None:
        raise NotFoundError("Workout not found")
    require_athlete_access(session, w.athlete_id, user)
    return w


# --- Schemas ------------------------------------------------------------------


class AthleteOut(BaseModel):
    athlete_id: uuid.UUID
    tp_athlete_id: int | None = None
    first_name: str | None
    last_name: str | None
    email: str | None
    workout_count: int
    has_owner: bool
    last_ride_day: date | None = None
    ftp_watts: float | None = None
    ctl: float | None = None
    atl: float | None = None
    tsb: float | None = None
    team_id: uuid.UUID | None = None
    can_sync: bool = False


class CoachTeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: str
    created_at: datetime


class CoachTeamCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    color: str = DEFAULT_TEAM_COLOR


class CoachTeamPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    color: str | None = None

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> CoachTeamPatchIn:
        for field in ("name", "color"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")
        return self


class AthleteTeamIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team_id: uuid.UUID | None


class AthleteTeamOut(BaseModel):
    athlete_id: uuid.UUID
    team_id: uuid.UUID | None


class TpConnectedByOut(BaseModel):
    display_name: str | None
    is_caller: bool
    needs_reconnect: bool = False


class CoachLinkOut(BaseModel):
    coach_user_id: uuid.UUID
    name: str | None
    email: str | None
    accepted_at: datetime
    can_manage_integrations: bool
    integrations_requested_at: datetime | None
    is_tp_connector: bool


class CoachIntegrationPermissionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool


class AthleteDetailOut(BaseModel):
    athlete_id: uuid.UUID
    tp_athlete_id: int | None = None
    tp_connected_by: TpConnectedByOut | None = None
    polar_configured: bool = False
    polar_user_id: int | None = None
    polar_connected_at: datetime | None = None
    polar_last_synced_at: datetime | None = None
    first_name: str | None
    last_name: str | None
    email: str | None
    workout_count: int
    settings: dict[str, Any] | None
    settings_synced_at: datetime | None
    last_workout_synced_at: datetime | None
    power_zone_reference: PowerZoneReference = "esie"
    hr_zone_reference: HrZoneReference = "esie"
    ftp_watts: float | None = None
    map_watts: float | None = None
    ftp_source: str | None = None
    map_source: str | None = None
    hr_max_bpm: float | None = None
    hr_source: str | None = None
    weight_kg: float | None = None
    weight_source: str | None = None
    lthr_bpm: float | None = None
    lthr_source: str | None = None
    lt1_watts: float | None = None
    lt1_watts_source: str | None = None
    lt1_hr_bpm: float | None = None
    lt1_hr_source: str | None = None
    lt2_watts: float | None = None
    lt2_watts_source: str | None = None
    lt2_hr_bpm: float | None = None
    lt2_hr_source: str | None = None
    vt1_watts: float | None = None
    vt1_watts_source: str | None = None
    vt1_hr_bpm: float | None = None
    vt1_hr_source: str | None = None
    vt2_watts: float | None = None
    vt2_watts_source: str | None = None
    vt2_hr_bpm: float | None = None
    vt2_hr_source: str | None = None
    thresholds_updated_at: datetime | None = None
    can_manage_integrations: bool
    integrations_requested_at: datetime | None


class PolarConnectOut(BaseModel):
    authorization_url: str


class RecoveryDayOut(BaseModel):
    date: date
    source: str
    sleep_start: datetime | None = None
    sleep_end: datetime | None = None
    sleep_duration_s: int | None = None
    sleep_score: float | None = None
    light_sleep_s: int | None = None
    deep_sleep_s: int | None = None
    rem_sleep_s: int | None = None
    hypnogram: dict[str, Any] | None = None
    nightly_recharge_status: int | None = None
    ans_charge: float | None = None
    hrv_avg: float | None = None
    beat_to_beat_avg: float | None = None
    overnight_hr_avg: float | None = None
    breathing_rate_avg: float | None = None
    heart_rate_samples: dict[str, float] | None = None
    hrv_samples: dict[str, float] | None = None
    breathing_samples: dict[str, float] | None = None
    steps: int | None = None
    calories: int | None = None
    active_duration_s: int | None = None
    daily_activity_score: float | None = None
    synced_at: datetime | None = None


class TrainingPeaksConnectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tp_athlete_id: int = Field(gt=0)


class AthleteEditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    settings_patch: dict[str, Any] | None = None
    power_zone_reference: PowerZoneReference | None = None
    hr_zone_reference: HrZoneReference | None = None
    ftp_watts: float | None = Field(default=None, gt=0, le=3000)
    map_watts: float | None = Field(default=None, gt=0, le=3000)
    ftp_source: FtpSource | None = None
    map_source: MapSource | None = None
    hr_max_bpm: float | None = Field(default=None, ge=100, le=240)
    hr_source: HrSource | None = None
    weight_kg: float | None = Field(default=None, ge=30, le=200)
    weight_source: WeightSource | None = None
    lthr_bpm: float | None = Field(default=None, ge=40, le=240)
    lthr_source: LthrSource | None = None
    lt1_watts: float | None = Field(default=None, gt=0, le=3000)
    lt1_watts_source: LactateSource | None = None
    lt1_hr_bpm: float | None = Field(default=None, ge=40, le=240)
    lt1_hr_source: LactateSource | None = None
    lt2_watts: float | None = Field(default=None, gt=0, le=3000)
    lt2_watts_source: LactateSource | None = None
    lt2_hr_bpm: float | None = Field(default=None, ge=40, le=240)
    lt2_hr_source: LactateSource | None = None
    vt1_watts: float | None = Field(default=None, gt=0, le=3000)
    vt1_watts_source: VentilatorySource | None = None
    vt1_hr_bpm: float | None = Field(default=None, ge=40, le=240)
    vt1_hr_source: VentilatorySource | None = None
    vt2_watts: float | None = Field(default=None, gt=0, le=3000)
    vt2_watts_source: VentilatorySource | None = None
    vt2_hr_bpm: float | None = Field(default=None, ge=40, le=240)
    vt2_hr_source: VentilatorySource | None = None
    threshold_effective_on: date | None = None

    @model_validator(mode="after")
    def validate_thresholds(self) -> AthleteEditIn:
        for field in ("power_zone_reference", "hr_zone_reference"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")

        threshold_fields = {
            field
            for value_field, source_field in _CACHE_FIELDS.values()
            for field in (value_field, source_field)
        }
        if self.model_fields_set & threshold_fields and self.threshold_effective_on is None:
            raise ValueError(
                "threshold_effective_on is required when updating threshold values or sources"
            )

        # Only pairs in the same payload are ordered; sequential raises and clears stay valid.
        for lower_field, upper_field in (
            ("lt1_watts", "lt2_watts"),
            ("vt1_watts", "vt2_watts"),
            ("lt1_hr_bpm", "lt2_hr_bpm"),
            ("vt1_hr_bpm", "vt2_hr_bpm"),
        ):
            lower = getattr(self, lower_field)
            upper = getattr(self, upper_field)
            if lower is not None and upper is not None and lower >= upper:
                raise ValueError(f"{lower_field} must be less than {upper_field}")
        return self


class ThresholdEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    athlete_id: uuid.UUID
    metric: ThresholdMetric
    value: float | None
    source: str | None
    effective_on: date
    created_at: datetime
    updated_at: datetime


class ThresholdHistoryPageOut(BaseModel):
    items: list[ThresholdEventOut]
    total: int
    page: int
    page_size: int


class EffectiveThresholdOut(BaseModel):
    value: float | None
    source: str | None
    effective_on: date


class EffectiveThresholdsOut(BaseModel):
    ftp: EffectiveThresholdOut | None
    map: EffectiveThresholdOut | None
    hr_max: EffectiveThresholdOut | None
    weight_kg: EffectiveThresholdOut | None
    lthr: EffectiveThresholdOut | None
    lt1_watts: EffectiveThresholdOut | None
    lt1_hr: EffectiveThresholdOut | None
    lt2_watts: EffectiveThresholdOut | None
    lt2_hr: EffectiveThresholdOut | None
    vt1_watts: EffectiveThresholdOut | None
    vt1_hr: EffectiveThresholdOut | None
    vt2_watts: EffectiveThresholdOut | None
    vt2_hr: EffectiveThresholdOut | None


class WorkoutSummaryOut(BaseModel):
    workout_id: int
    workout_day: date | None
    title: str | None
    sport: str | None
    completed: bool | None
    total_time_planned_h: float | None
    total_time_actual_h: float | None
    distance_planned_m: float | None
    distance_actual_m: float | None
    tss_planned: float | None
    tss_actual: float | None
    elevation_gain_m: float | None
    has_file: bool
    template_group: TemplateGroup | None = None


class LapOut(BaseModel):
    lap_index: int
    start_t: float | None = None
    end_t: float | None = None
    # Detected intervals only: identical prescribed steps share this id.
    step_group: int | None = None
    total_elapsed_time_s: float | None
    total_distance_m: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_cadence: float | None
    avg_speed_mps: float | None
    total_ascent_m: float | None


class RideOut(BaseModel):
    sport: str | None
    sub_sport: str | None
    start_time: datetime | None
    total_elapsed_time_s: float | None
    total_distance_m: float | None
    avg_speed_mps: float | None
    max_speed_mps: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_cadence: float | None
    total_ascent_m: float | None
    total_descent_m: float | None
    total_calories_kcal: float | None
    training_stress_score: float | None
    intensity_factor: float | None
    laps: list[LapOut]


class WorkoutDetailOut(BaseModel):
    workout_id: int
    athlete_id: uuid.UUID
    athlete_name: str | None
    workout_day: date | None
    weight_kg: float | None
    title: str | None
    description: str | None
    sport: str | None
    completed: bool | None
    coach_comments: str | None
    athlete_comments: str | None
    template_id: str | None = None
    template_name: str | None = None
    template_group: TemplateGroup | None = None
    planned_workout_id: int | None = None
    # The layout the ride is aligned against: own override, else the linked
    # plan's snapshot, else the catalog template.
    block_layout: BlockLayout | None = None
    block_layout_overridden: bool = False

    # planned
    total_time_planned_h: float | None
    distance_planned_m: float | None
    tss_planned: float | None
    if_planned: float | None

    # actual (from TP)
    total_time_actual_h: float | None
    distance_actual_m: float | None
    tss_actual: float | None
    if_actual: float | None
    avg_hr: float | None
    max_hr: float | None
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_cadence: float | None
    elevation_gain_m: float | None
    energy_kj: float | None

    ride: RideOut | None


class WorkoutPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    description: str | None = None
    template_id: str | None = None
    # An explicit null clears the override and falls back to plan or catalog.
    block_layout: BlockLayout | None = None


class TrackPoint(BaseModel):
    t: float | None
    d: float | None
    lat: float | None
    lng: float | None
    alt: float | None
    speed: float | None
    power: float | None
    hr: float | None
    cadence: float | None
    temp: float | None


class TrackLap(BaseModel):
    index: int
    start_t: float | None
    end_t: float | None
    duration_s: float | None
    distance_m: float | None


class TrackBounds(BaseModel):
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float


class TrackOut(BaseModel):
    points: list[TrackPoint]
    laps: list[TrackLap]
    has_gps: bool
    bounds: TrackBounds | None
    available_metrics: list[str]
    layout_offset_s: int = 0
    layout_match_score: float | None = None
    layout_matched: bool = False
    layout_default_power_watts: float | None = None
    detected_laps: list[LapOut] = Field(default_factory=list)


class RidePowerCurvePoint(BaseModel):
    duration_s: int
    max_power: float
    samples_count: int


class RidePowerCurveOut(BaseModel):
    workout_id: int
    athlete_id: uuid.UUID
    points: list[RidePowerCurvePoint]
    # Present only when an effort level (after_kj / after_kj_per_kg) is requested.
    # Highest effort level reached, floored to WORK_STEP_KJ; not the ride's energy.
    total_work: float | None = None


class PowerCurvePoint(BaseModel):
    duration_s: int
    max_power: float
    p50: float | None
    p90: float | None
    p95: float | None
    p99: float | None
    # Day of the ride holding ``max_power``.
    best_day: date | None
    samples_count: int
    ride_count: int


class PowerCurveOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    excluded_outliers: int
    exclude_outliers: bool
    per_kg: bool = False
    points: list[PowerCurvePoint]
    # Present only when an effort level is requested; in that work unit.
    # Highest effort level with data, floored to WORK_STEP_KJ; not the ride's energy.
    max_work: float | None = None
    history_max_work: float | None = None


class DurabilityPoint(BaseModel):
    duration_s: int
    max_power: float
    best_day: date | None


class DurabilityFtp(BaseModel):
    fit_points: list[FtpFitPoint]
    ftp_20min: float | None
    ftp_60min: float | None
    cp2: CpTwoParamOut | None
    ftp_cp2: float | None
    cp3: CpThreeParamOut | None
    ftp_cp3: float | None
    fit_min_s: int
    fit_max_s: int
    cp_to_ftp_ratio: float


class DurabilityMap(BaseModel):
    slope: float
    intercept: float
    r_squared: float
    residual_sd: float
    fit_points: list[MapFitPoint]
    candidates: list[MapCandidatePoint]
    map_power: float | None
    map_duration_s: int | None
    fit_min_s: int
    fit_max_s: int
    candidate_min_s: int
    candidate_max_s: int


class DurabilityLevel(BaseModel):
    after: float
    ride_count: int
    points: list[DurabilityPoint]
    ftp: DurabilityFtp
    map: DurabilityMap | None


class DurabilityOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    work_unit: Literal["kj", "kj_per_kg"]
    per_kg: bool = False
    exclude_outliers: bool = True
    excluded_outliers: int
    ride_count: int
    # Highest effort level with data, floored to WORK_STEP_KJ; not the ride's energy.
    max_work: float
    levels: list[DurabilityLevel]


class MapFitPoint(BaseModel):
    duration_s: int
    max_power: float


class MapCandidatePoint(BaseModel):
    duration_s: int
    max_power: float
    status: Literal["above", "in_band", "below"]


class MapOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    per_kg: bool = False
    ride_count: int
    # Regression PO = slope * ln(t_min) + intercept (W, or W/kg per_kg).
    slope: float | None
    intercept: float | None
    r_squared: float | None
    residual_sd: float | None
    fit_points: list[MapFitPoint]
    candidates: list[MapCandidatePoint]
    map_power: float | None
    map_duration_s: int | None
    fit_min_s: int
    fit_max_s: int
    candidate_min_s: int
    candidate_max_s: int


class CpTwoParamOut(BaseModel):
    cp: float
    # J, or J/kg when the FTP response has per_kg=true.
    w_prime_j: float
    r_squared: float


class CpThreeParamOut(BaseModel):
    cp: float
    # J, or J/kg when the FTP response has per_kg=true.
    w_prime_j: float
    k_s: float
    r_squared: float


class FtpFitPoint(BaseModel):
    duration_s: int
    max_power: float


class FtpOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    per_kg: bool = False
    ride_count: int
    fit_points: list[FtpFitPoint]
    # Each method may be missing if the input doesn't support it.
    ftp_20min: float | None
    ftp_60min: float | None
    cp2: CpTwoParamOut | None
    ftp_cp2: float | None
    cp3: CpThreeParamOut | None
    ftp_cp3: float | None
    fit_min_s: int
    fit_max_s: int
    # Echoed from compute_ftp so the frontend can label the curve.
    cp_to_ftp_ratio: float


class TemplateSegmentOut(BaseModel):
    duration_s: int
    pct_ftp: float


class WorkoutTemplateOut(BaseModel):
    id: str
    template_id: str
    name: str
    group: TemplateGroup
    category: str | None = None
    description: str
    environment: SessionEnvironment = "unspecified"
    default_duration_s: int | None
    default_distance_m: float | None
    block_layout: BlockLayout
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime
    segments: list[TemplateSegmentOut]
    duration_h: float
    intensity_factor: float
    tss: float


class WorkoutTemplateCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    group: TemplateGroup
    description: str = ""
    environment: SessionEnvironment = "unspecified"
    default_duration_s: int | None = Field(default=None, gt=0)
    default_distance_m: float | None = Field(default=None, gt=0)
    block_layout: BlockLayout


class WorkoutTemplatePatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    group: TemplateGroup | None = None
    description: str | None = None
    environment: SessionEnvironment | None = None
    default_duration_s: int | None = Field(default=None, gt=0)
    default_distance_m: float | None = Field(default=None, gt=0)
    block_layout: BlockLayout | None = None
    archived: bool | None = None


class PlannedWorkoutCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    planned_day: date
    template_id: str | None = None
    group: TemplateGroup | None = None
    name: str | None = None
    total_duration_s: int | None = Field(default=None, gt=0)
    distance_m: float | None = Field(default=None, gt=0)
    block_layout: BlockLayout | None = None
    notes: str | None = None
    planned_route: PlannedRoute | None = None


class PlannedWorkoutPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    planned_day: date | None = None
    template_id: str | None = None
    name: str | None = None
    total_duration_s: int | None = Field(default=None, gt=0)
    distance_m: float | None = Field(default=None, gt=0)
    block_layout: BlockLayout | None = None
    notes: str | None = None
    planned_route: PlannedRoute | None = None


class PlannedWorkoutListOut(BaseModel):
    id: int
    athlete_id: uuid.UUID
    planned_day: date
    template_id: str | None
    completed_workout_id: int | None
    estimated_tss: float
    estimated_duration_h: float
    estimated_distance_m: float | None
    estimated_if: float
    ftp_used: float | None
    map_used: float | None = None
    notes: str | None
    created_at: datetime
    template_name: str | None
    template_category: str | None
    template_group: TemplateGroup | None = None
    snapshot_name: str | None = None
    snapshot_source_block_layout: BlockLayout | None = None
    snapshot_block_layout: list[dict[str, Any]] | None = None
    snapshot_metadata: dict[str, Any] | None = None


class PlannedWorkoutOut(PlannedWorkoutListOut):
    planned_route: PlannedRoute | None = None


class SavedRoutePointOut(BaseModel):
    lat: float
    lng: float


class SavedRouteSummaryOut(BaseModel):
    id: int
    athlete_id: uuid.UUID
    name: str
    distance_m: float
    ascent_m: float
    descent_m: float
    south: float
    west: float
    north: float
    east: float
    centroid_lat: float
    centroid_lng: float
    preview_points: list[SavedRoutePointOut]
    created_at: datetime
    updated_at: datetime


class SavedRouteDetailOut(SavedRouteSummaryOut):
    geometry: PlannedRoute


class SavedRouteCreateIn(BaseModel):
    geometry: PlannedRoute


class SavedRoutePatchIn(BaseModel):
    geometry: PlannedRoute


class SavedRouteDuplicateIn(BaseModel):
    geometry: PlannedRoute


class PlannedWorkoutLinkIn(BaseModel):
    workout_id: int


class MatchCandidateOut(BaseModel):
    id: int
    title: str | None = None
    tss: float | None = None


class MatchAmbiguityOut(BaseModel):
    day: date
    plans: list[MatchCandidateOut]
    workouts: list[MatchCandidateOut]


class HrMaxWindowOut(BaseModel):
    start: date
    end: date
    hr_max: float | None
    workout_count: int
    best_workout_id: int | None
    best_day: date | None


class HrMaxOut(BaseModel):
    athlete_id: uuid.UUID
    # Keyed by '3m' / '6m' / '1y' — matches the periods the UI shows.
    periods: dict[str, HrMaxWindowOut]
    # Filled when the request also asked for a specific period / start / end.
    observed: HrMaxWindowOut | None = None


class HrCurvePoint(BaseModel):
    duration_s: int
    max_hr: float
    p50: float | None
    p90: float | None
    p95: float | None
    p99: float | None
    best_day: date | None
    samples_count: int
    ride_count: int


class HrCurveOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    excluded_outliers: int
    exclude_outliers: bool
    points: list[HrCurvePoint]


class HrDistributionOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    bin_width_bpm: int
    total_seconds: int
    # Seconds recorded in each 1 bpm bin; index i covers [i, i+1) bpm.
    seconds_per_bpm: list[int]


class PmcPointOut(BaseModel):
    day: date
    tss: float
    ctl: float
    atl: float
    tsb: float


class SyncProgressEvent(BaseModel):
    kind: Literal["start", "listed", "item", "done", "error"]
    message: str
    integration: str | None = None
    integrations: list[str] | None = None
    current: int | None = None
    total: int | None = None
    athletes: int | None = None
    workouts: int | None = None
    files: int | None = None
    failed: int | None = None
    ambiguities: list[MatchAmbiguityOut] | None = None
    trainingpeaks_error: str | None = None


class SyncStatusOut(BaseModel):
    sync_id: uuid.UUID | None = None
    status: Literal["idle", "running", "done", "error", "interrupted"]
    message: str
    current: int | None = None
    total: int | None = None


class PmcOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    tau_ctl: int
    tau_atl: int
    ride_count: int
    # First date that is purely extrapolated (zero TSS input). None when
    # forecast_days == 0.
    forecast_start: date | None
    forecast_days: int
    points: list[PmcPointOut]


class _FromAttributes(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LactateStageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    power_watts: float = Field(gt=0, le=2500)
    lactate_mmol_l: float = Field(ge=0, le=30)
    duration_s: int = Field(default=180, ge=30, le=3600)
    hr_bpm: float | None = Field(default=None, ge=40, le=240)


class LactateStageOut(LactateStageIn):
    model_config = ConfigDict(from_attributes=True)


class CpetStageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    power_watts: float = Field(gt=0, le=2500)
    vo2_ml_min: float = Field(gt=200, le=9000)
    vco2_ml_min: float | None = Field(default=None, gt=100, le=9000)
    hr_bpm: float | None = Field(default=None, ge=40, le=240)


class CpetStageOut(CpetStageIn):
    model_config = ConfigDict(from_attributes=True)


class LabTestCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tested_on: date
    test_type: Literal["lactate_step", "cpet"]
    protocol: str | None = Field(default=None, max_length=64)
    stages: list[dict[str, Any]] = Field(default_factory=list)
    sprint_power_watts: float | None = Field(default=None, gt=0, le=3000)
    sprint_duration_s: float | None = Field(default=None, gt=3.5, le=60)
    sprint_delta_lactate_mmol_l: float | None = Field(default=None, gt=0, le=25)
    vo2_max_ml_min: float | None = Field(default=None, gt=500, le=9000)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_test(self) -> LabTestCreateIn:
        if self.test_type == "lactate_step":
            if self.vo2_max_ml_min is not None:
                raise ValueError("vo2_max_ml_min is only valid for cpet tests")
            if len(self.stages) < 3 and self.sprint_delta_lactate_mmol_l is None:
                raise ValueError("lactate_step requires at least 3 stages or a sprint delta")
            self.stages = [
                LactateStageIn.model_validate(stage).model_dump() for stage in self.stages
            ]
        else:
            if any(
                value is not None
                for value in (
                    self.sprint_power_watts,
                    self.sprint_duration_s,
                    self.sprint_delta_lactate_mmol_l,
                )
            ):
                raise ValueError("sprint fields are only valid for lactate_step tests")
            if len(self.stages) < 2 and self.vo2_max_ml_min is None:
                raise ValueError("cpet requires at least 2 stages or vo2_max_ml_min")
            self.stages = [CpetStageIn.model_validate(stage).model_dump() for stage in self.stages]
        return self


class LabTestOut(_FromAttributes):
    id: int
    athlete_id: uuid.UUID
    tested_on: date
    test_type: Literal["lactate_step", "cpet"]
    protocol: str | None
    stages: list[dict[str, Any]]
    sprint_power_watts: float | None
    sprint_duration_s: float | None
    sprint_delta_lactate_mmol_l: float | None
    vo2_max_ml_min: float | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ParameterEstimateOut(_FromAttributes):
    value: float
    stderr: float | None
    source: Literal["measured", "prior_guided", "power_fit", "derived"]


class DurabilityDecayOut(_FromAttributes):
    cp_decay_per_kj_kg: float
    w_prime_decay_per_kj_kg: float
    onset_kj_kg: float
    cp_drop_15_kj_kg_pct: float
    w_prime_drop_15_kj_kg_pct: float
    work_basis: Literal["total_kj_kg", "above_t1_kj_kg"]
    sample_levels: int


class PowerDecompositionPointOut(_FromAttributes):
    duration_s: float
    total_watts: float
    alactic_watts: float
    lactic_watts: float
    aerobic_watts: float
    ci_low_watts: float
    ci_high_watts: float


class DurabilityCurvePointOut(_FromAttributes):
    duration_s: float
    power_watts: float


class DurabilityCurveSeriesOut(_FromAttributes):
    work_kj_kg: float
    points: list[DurabilityCurvePointOut]


class CapacityProfileOut(_FromAttributes):
    calibration_level: Literal[1, 2, 3]
    calibration_label: str
    weight_kg: float | None
    p_max: ParameterEstimateOut
    e_alac_kj: ParameterEstimateOut
    w_prime_kj: ParameterEstimateOut
    vlamax_mmol_l_s: ParameterEstimateOut
    cp: ParameterEstimateOut
    map_watts: ParameterEstimateOut
    t_map_s: float
    vo2_max_ml_min_kg: ParameterEstimateOut | None
    gross_efficiency: ParameterEstimateOut
    endurance_decay_w: float
    t_cp_max_s: float
    lt1: ParameterEstimateOut
    lt2: ParameterEstimateOut
    ftp: ParameterEstimateOut
    fatmax: ParameterEstimateOut
    cho_g_per_h_at_lt2: float | None
    durability: DurabilityDecayOut | None
    r_squared: float
    warnings: list[str]


class PhysiologyModelOut(_FromAttributes):
    athlete_id: uuid.UUID
    start: date | None = None
    end: date | None = None
    period: str | None = None
    ride_count: int = 0
    weight_kg: float | None = None
    available: bool
    profile: CapacityProfileOut | None = None
    observed_points: list[FtpFitPoint] = Field(default_factory=list)
    decomposition: list[PowerDecompositionPointOut] = Field(default_factory=list)
    durability_curves: list[DurabilityCurveSeriesOut] = Field(default_factory=list)
    active_lab_tests: list[LabTestOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DomainWorkOut(_FromAttributes):
    total_kj: float
    moderate_kj: float
    heavy_kj: float
    severe_kj: float
    above_t1_kj: float


class WPrimeBalancePointOut(_FromAttributes):
    t: float
    w_prime_bal_kj: float
    cp_eff_w: float


class RideWPrimeBalanceOut(_FromAttributes):
    workout_id: int
    athlete_id: uuid.UUID
    available: bool
    calibration_level: Literal[1, 2, 3] | None = None
    domain_work: DomainWorkOut | None = None
    points: list[WPrimeBalancePointOut] = Field(default_factory=list)
    matches_burned: int = 0
    initial_w_prime_kj: float | None = None
    min_w_prime_bal_kj: float | None = None
    cho_g: float | None = None
    warnings: list[str] = Field(default_factory=list)


def _resolve_period(
    period: str | None,
    start: date | None,
    end: date | None,
) -> tuple[date | None, date | None]:
    """Apply a `period` shortcut, overriding any provided start/end."""
    if period is None:
        return start, end
    today = date.today()
    if period == "3m":
        return today - timedelta(days=90), today
    if period == "6m":
        return today - timedelta(days=180), today
    if period == "1y":
        return today - timedelta(days=365), today
    if period == "all":
        return None, None
    raise DomainError(f"Unknown period '{period}'. Use 3m / 6m / 1y / all.")
