// Thin fetch wrappers around the FastAPI backend.

import { fetchAuthed } from "./auth";
import type { PlannedRoute } from "./plannedRoute";

export type { PlannedRoute, PlannedRoutePoint, PlannedRouteWaypoint } from "./plannedRoute";

export interface Athlete {
  athlete_id: string;
  tp_athlete_id: number | null;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  workout_count: number;
  has_owner?: boolean;
  last_ride_day?: string | null;
  ftp_watts?: number | null;
  ctl?: number | null;
  atl?: number | null;
  tsb?: number | null;
  team_id?: string | null;
  can_sync?: boolean;
}

export interface CoachTeam {
  id: string;
  name: string;
  color: string;
  created_at: string;
}

export interface ZoneRow {
  key?: string;
  label?: string | null;
  minimum: number;
  maximum: number;
}
export interface ZoneGroup {
  workoutTypeId?: number;
  threshold?: number | null;
  zones?: ZoneRow[];
  maximumHeartRate?: number | null;
  restingHeartRate?: number | null;
  calculationMethod?: string | null;
  zoneCalculatorId?: number | null;
}
export interface AthleteSettings {
  athleteId?: number;
  firstName?: string | null;
  lastName?: string | null;
  fullName?: string | null;
  email?: string | null;
  gender?: string | null;
  age?: number | null;
  birthday?: string | null;
  athleteType?: string | null;
  units?: string | null;
  timeZone?: string | null;
  powerZones?: ZoneGroup[];
  heartRateZones?: ZoneGroup[];
  [key: string]: unknown;
}

export type FtpSource = FtpMethod | "manual" | "tp" | "map";
export type MapSource = "estimate" | "manual" | "ftp";
export type FtpMethod = "ftp_20min" | "ftp_60min" | "ftp_cp2" | "ftp_cp3";
export type HrSource = "window_3m" | "window_6m" | "window_1y" | "observed" | "tp" | "manual";
export type WeightSource = "manual" | "tp";
export type PowerZoneReference = "coggan" | "esie" | "lactate" | "ventilatory";
export type HrZoneReference = "esie" | "coggan" | "lactate" | "ventilatory";
export type LthrSource = "lthr_20min" | "lthr_30min" | "field_test" | "tp" | "manual";
export type LactateSource =
  "lactate_mod_dmax" | "lactate_baseline_4mmol" | "mlss_30min" | "field_proxy" | "manual";
export type VentilatorySource = "cpet_ramp" | "cpet_step" | "talk_test" | "manual";
export type ThresholdMetric =
  | "ftp"
  | "map"
  | "hr_max"
  | "weight_kg"
  | "lthr"
  | "lt1_watts"
  | "lt1_hr"
  | "lt2_watts"
  | "lt2_hr"
  | "vt1_watts"
  | "vt1_hr"
  | "vt2_watts"
  | "vt2_hr";

export interface ThresholdEvent {
  id: number;
  athlete_id: string;
  metric: ThresholdMetric;
  value: number | null;
  source: string | null;
  effective_on: string;
  created_at: string;
  updated_at: string;
}

export interface ThresholdHistoryPage {
  items: ThresholdEvent[];
  total: number;
  page: number;
  page_size: number;
}

export interface EffectiveThreshold {
  value: number | null;
  source: string | null;
  effective_on: string;
}

export interface EffectiveThresholds {
  ftp: EffectiveThreshold | null;
  map: EffectiveThreshold | null;
  hr_max: EffectiveThreshold | null;
  weight_kg: EffectiveThreshold | null;
  lthr?: EffectiveThreshold | null;
  lt1_watts?: EffectiveThreshold | null;
  lt1_hr?: EffectiveThreshold | null;
  lt2_watts?: EffectiveThreshold | null;
  lt2_hr?: EffectiveThreshold | null;
  vt1_watts?: EffectiveThreshold | null;
  vt1_hr?: EffectiveThreshold | null;
  vt2_watts?: EffectiveThreshold | null;
  vt2_hr?: EffectiveThreshold | null;
}

export interface TpConnectedBy {
  display_name: string | null;
  is_caller: boolean;
  needs_reconnect?: boolean;
}

export interface CoachLink {
  coach_user_id: string;
  name: string | null;
  email: string | null;
  accepted_at: string;
  can_manage_integrations: boolean;
  integrations_requested_at: string | null;
  is_tp_connector: boolean;
}

export interface AthleteDetail {
  athlete_id: string;
  tp_athlete_id: number | null;
  tp_connected_by: TpConnectedBy | null;
  polar_configured: boolean;
  polar_user_id: number | null;
  polar_connected_at: string | null;
  polar_last_synced_at: string | null;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  workout_count: number;
  settings: AthleteSettings | null;
  settings_synced_at: string | null;
  last_workout_synced_at: string | null;
  power_zone_reference?: PowerZoneReference;
  hr_zone_reference?: HrZoneReference;
  ftp_watts: number | null;
  map_watts: number | null;
  ftp_source: FtpSource | null;
  map_source: MapSource | null;
  hr_max_bpm: number | null;
  hr_source: HrSource | null;
  weight_kg: number | null;
  weight_source: WeightSource | null;
  lthr_bpm?: number | null;
  lthr_source?: LthrSource | null;
  lt1_watts?: number | null;
  lt1_watts_source?: LactateSource | null;
  lt1_hr_bpm?: number | null;
  lt1_hr_source?: LactateSource | null;
  lt2_watts?: number | null;
  lt2_watts_source?: LactateSource | null;
  lt2_hr_bpm?: number | null;
  lt2_hr_source?: LactateSource | null;
  vt1_watts?: number | null;
  vt1_watts_source?: VentilatorySource | null;
  vt1_hr_bpm?: number | null;
  vt1_hr_source?: VentilatorySource | null;
  vt2_watts?: number | null;
  vt2_watts_source?: VentilatorySource | null;
  vt2_hr_bpm?: number | null;
  vt2_hr_source?: VentilatorySource | null;
  thresholds_updated_at: string | null;
  can_manage_integrations: boolean;
  integrations_requested_at: string | null;
}

export interface RecoveryDay {
  date: string;
  source: string;
  sleep_start: string | null;
  sleep_end: string | null;
  sleep_duration_s: number | null;
  sleep_score: number | null;
  light_sleep_s: number | null;
  deep_sleep_s: number | null;
  rem_sleep_s: number | null;
  hypnogram: Record<string, number> | null;
  nightly_recharge_status: number | null;
  ans_charge: number | null;
  hrv_avg: number | null;
  beat_to_beat_avg: number | null;
  overnight_hr_avg: number | null;
  breathing_rate_avg: number | null;
  heart_rate_samples: Record<string, number> | null;
  hrv_samples: Record<string, number> | null;
  breathing_samples: Record<string, number> | null;
  steps: number | null;
  calories: number | null;
  active_duration_s: number | null;
  daily_activity_score: number | null;
  synced_at: string | null;
}

export interface AthleteEditPayload {
  first_name?: string | null;
  last_name?: string | null;
  email?: string | null;
  settings_patch?: Record<string, unknown>;
  ftp_watts?: number | null;
  map_watts?: number | null;
  ftp_source?: FtpSource | null;
  map_source?: MapSource | null;
  hr_max_bpm?: number | null;
  hr_source?: HrSource | null;
  weight_kg?: number | null;
  weight_source?: WeightSource | null;
  power_zone_reference?: PowerZoneReference;
  hr_zone_reference?: HrZoneReference;
  lthr_bpm?: number | null;
  lthr_source?: LthrSource | null;
  lt1_watts?: number | null;
  lt1_watts_source?: LactateSource | null;
  lt1_hr_bpm?: number | null;
  lt1_hr_source?: LactateSource | null;
  lt2_watts?: number | null;
  lt2_watts_source?: LactateSource | null;
  lt2_hr_bpm?: number | null;
  lt2_hr_source?: LactateSource | null;
  vt1_watts?: number | null;
  vt1_watts_source?: VentilatorySource | null;
  vt1_hr_bpm?: number | null;
  vt1_hr_source?: VentilatorySource | null;
  vt2_watts?: number | null;
  vt2_watts_source?: VentilatorySource | null;
  vt2_hr_bpm?: number | null;
  vt2_hr_source?: VentilatorySource | null;
  threshold_effective_on?: string;
}

export type LabTestType = "lactate_step" | "cpet";

export interface LactateStagePayload {
  power_watts: number;
  lactate_mmol_l: number;
  duration_s?: number;
  hr_bpm?: number | null;
}

export interface CpetStagePayload {
  power_watts: number;
  vo2_ml_min: number;
  vco2_ml_min?: number | null;
  hr_bpm?: number | null;
}

export interface LabTestCreatePayload {
  tested_on: string;
  test_type: LabTestType;
  protocol?: string | null;
  stages: Array<LactateStagePayload | CpetStagePayload>;
  sprint_power_watts?: number | null;
  sprint_duration_s?: number | null;
  sprint_delta_lactate_mmol_l?: number | null;
  vo2_max_ml_min?: number | null;
  notes?: string | null;
}

export interface LabTest {
  id: number;
  athlete_id: string;
  tested_on: string;
  test_type: LabTestType;
  protocol: string | null;
  stages: Array<LactateStagePayload | CpetStagePayload>;
  sprint_power_watts: number | null;
  sprint_duration_s: number | null;
  sprint_delta_lactate_mmol_l: number | null;
  vo2_max_ml_min: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type ParameterSource = "measured" | "prior_guided" | "power_fit" | "derived";

export interface ParameterEstimate {
  value: number;
  stderr: number | null;
  source: ParameterSource;
}

export interface DurabilityDecay {
  cp_decay_per_kj_kg: number;
  w_prime_decay_per_kj_kg: number;
  onset_kj_kg: number;
  cp_drop_15_kj_kg_pct: number;
  w_prime_drop_15_kj_kg_pct: number;
  work_basis: "total_kj_kg" | "above_t1_kj_kg";
  sample_levels: number;
}

export interface PowerDecompositionPoint {
  duration_s: number;
  total_watts: number;
  alactic_watts: number;
  lactic_watts: number;
  aerobic_watts: number;
  ci_low_watts: number;
  ci_high_watts: number;
}

export interface DurabilityCurvePoint {
  duration_s: number;
  power_watts: number;
}

export interface DurabilityCurveSeries {
  work_kj_kg: number;
  points: DurabilityCurvePoint[];
}

export interface CapacityProfile {
  calibration_level: 1 | 2 | 3;
  calibration_label: string;
  weight_kg: number | null;
  p_max: ParameterEstimate;
  e_alac_kj: ParameterEstimate;
  w_prime_kj: ParameterEstimate;
  vlamax_mmol_l_s: ParameterEstimate;
  cp: ParameterEstimate;
  map_watts: ParameterEstimate;
  t_map_s: number;
  vo2_max_ml_min_kg: ParameterEstimate | null;
  gross_efficiency: ParameterEstimate;
  endurance_decay_w: number;
  t_cp_max_s: number;
  lt1: ParameterEstimate;
  lt2: ParameterEstimate;
  ftp: ParameterEstimate;
  fatmax: ParameterEstimate;
  cho_g_per_h_at_lt2: number | null;
  durability: DurabilityDecay | null;
  r_squared: number;
  warnings: string[];
}

export interface PhysiologyModel {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  ride_count: number;
  weight_kg: number | null;
  available: boolean;
  profile: CapacityProfile | null;
  observed_points: FtpFitPoint[];
  decomposition: PowerDecompositionPoint[];
  durability_curves: DurabilityCurveSeries[];
  active_lab_tests: LabTest[];
  warnings: string[];
}

export interface DomainWork {
  total_kj: number;
  moderate_kj: number;
  heavy_kj: number;
  severe_kj: number;
  above_t1_kj: number;
}

export interface WPrimeBalancePoint {
  t: number;
  w_prime_bal_kj: number;
  cp_eff_w: number;
}

export interface RideWPrimeBalance {
  workout_id: number;
  athlete_id: string;
  available: boolean;
  calibration_level: 1 | 2 | 3 | null;
  domain_work: DomainWork | null;
  points: WPrimeBalancePoint[];
  matches_burned: number;
  initial_w_prime_kj: number | null;
  min_w_prime_bal_kj: number | null;
  cho_g: number | null;
  warnings: string[];
}

export interface WorkoutSummary {
  workout_id: number;
  workout_day: string | null;
  title: string | null;
  sport: string | null;
  completed: boolean | null;
  total_time_planned_h: number | null;
  total_time_actual_h: number | null;
  distance_planned_m: number | null;
  distance_actual_m: number | null;
  tss_planned: number | null;
  tss_actual: number | null;
  elevation_gain_m: number | null;
  has_file: boolean;
  template_group: TemplateGroup | null;
}

export interface Lap {
  lap_index: number;
  start_t?: number | null;
  end_t?: number | null;
  /** Detected intervals only: identical prescribed steps share this id. */
  step_group?: number | null;
  total_elapsed_time_s: number | null;
  total_distance_m: number | null;
  avg_heart_rate: number | null;
  max_heart_rate: number | null;
  avg_power: number | null;
  max_power: number | null;
  normalized_power: number | null;
  avg_cadence: number | null;
  avg_speed_mps: number | null;
  total_ascent_m: number | null;
}

export interface Ride {
  sport: string | null;
  sub_sport: string | null;
  start_time: string | null;
  total_elapsed_time_s: number | null;
  total_distance_m: number | null;
  avg_speed_mps: number | null;
  max_speed_mps: number | null;
  avg_heart_rate: number | null;
  max_heart_rate: number | null;
  avg_power: number | null;
  max_power: number | null;
  normalized_power: number | null;
  avg_cadence: number | null;
  total_ascent_m: number | null;
  total_descent_m: number | null;
  total_calories_kcal: number | null;
  training_stress_score: number | null;
  intensity_factor: number | null;
  laps: Lap[];
}

export interface TrackPoint {
  t: number | null;
  d: number | null;
  lat: number | null;
  lng: number | null;
  alt: number | null;
  speed: number | null;
  power: number | null;
  hr: number | null;
  cadence: number | null;
  temp: number | null;
}

export interface TrackLap {
  index: number;
  start_t: number | null;
  end_t: number | null;
  duration_s: number | null;
  distance_m: number | null;
}

export interface TrackBounds {
  min_lat: number;
  max_lat: number;
  min_lng: number;
  max_lng: number;
}

export interface Track {
  points: TrackPoint[];
  laps: TrackLap[];
  has_gps: boolean;
  bounds: TrackBounds | null;
  available_metrics: string[];
  layout_offset_s?: number;
  layout_match_score?: number | null;
  layout_matched?: boolean;
  layout_default_power_watts?: number | null;
  detected_laps?: Lap[];
}

export interface RidePowerCurvePoint {
  duration_s: number;
  max_power: number;
  samples_count: number;
}
export interface RidePowerCurve {
  workout_id: number;
  athlete_id: string;
  points: RidePowerCurvePoint[];
  total_work?: number | null;
}

export interface AthletePowerCurvePoint {
  duration_s: number;
  max_power: number;
  p50: number | null;
  p90: number | null;
  p95: number | null;
  p99: number | null;
  /** Day of the ride holding `max_power`. */
  best_day: string | null;
  samples_count: number;
  ride_count: number;
}
export interface PmcPoint {
  day: string;
  tss: number;
  ctl: number;
  atl: number;
  tsb: number;
}
export interface AthletePmc {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  tau_ctl: number;
  tau_atl: number;
  ride_count: number;
  forecast_start: string | null;
  forecast_days: number;
  points: PmcPoint[];
}

export interface AthletePowerCurve {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  ride_count: number;
  excluded_outliers: number;
  exclude_outliers: boolean;
  per_kg?: boolean;
  points: AthletePowerCurvePoint[];
  max_work?: number | null;
  history_max_work?: number | null;
}

export interface TemplateSegment {
  duration_s: number;
  pct_ftp: number;
}

export type TemplateGroup = "endurance" | "sprint" | "power_interval" | "cadence_force";
export type PowerBasis = "ftp" | "map" | "watts" | "free";
export type SessionEnvironment = "indoor" | "outdoor" | "unspecified";

export interface PowerTarget {
  basis: PowerBasis;
  value: number | null;
}

export interface CadenceTarget {
  target: number | null;
  min: number | null;
  max: number | null;
}

export interface HeartRateTarget {
  target: number | null;
  min: number | null;
  max: number | null;
}

export type StepEnd =
  | { kind: "time"; duration_s: number }
  | { kind: "distance"; distance_m: number; expected_duration_s?: number | null }
  | { kind: "open" };

export interface MeasurementInterval {
  start_t: number;
  end_t: number;
}

export interface BlockLayoutStep {
  type: "step";
  end: StepEnd;
  power: PowerTarget;
  power_end?: PowerTarget | null;
  cadence: CadenceTarget | null;
  hr?: HeartRateTarget | null;
  measurement_interval?: MeasurementInterval | null;
}

export interface BlockLayoutRepeat {
  type: "repeat";
  count: number;
  nodes: BlockLayoutNode[];
}

export type BlockLayoutNode = BlockLayoutStep | BlockLayoutRepeat;

export interface BlockLayout {
  nodes: BlockLayoutNode[];
  duration_behavior: "fill";
  default_power: PowerTarget | null;
}

export interface ExpandedBlockLayoutStep extends BlockLayoutStep {
  duration_s: number;
  resolved_watts: number | null;
  resolved_watts_end?: number | null;
  resolved_watts_min?: number | null;
  resolved_watts_max?: number | null;
  pct_ftp: number;
}

export interface WorkoutTemplate {
  id: string;
  template_id: string;
  name: string;
  group: TemplateGroup;
  category: string | null;
  description: string;
  environment: SessionEnvironment;
  default_duration_s: number | null;
  default_distance_m: number | null;
  block_layout: BlockLayout;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
  segments: TemplateSegment[];
  duration_h: number;
  intensity_factor: number;
  tss: number;
}

export interface WorkoutTemplateCreate {
  id: string;
  name: string;
  group: TemplateGroup;
  description?: string;
  environment?: SessionEnvironment;
  default_duration_s?: number | null;
  default_distance_m?: number | null;
  block_layout: BlockLayout;
}

export interface WorkoutTemplatePatch {
  name?: string;
  group?: TemplateGroup;
  description?: string;
  environment?: SessionEnvironment;
  default_duration_s?: number | null;
  default_distance_m?: number | null;
  block_layout?: BlockLayout;
  archived?: boolean;
}

export interface PlannedWorkout {
  id: number;
  athlete_id: string;
  planned_day: string;
  template_id: string | null;
  completed_workout_id: number | null;
  estimated_tss: number;
  estimated_duration_h: number;
  estimated_distance_m: number | null;
  estimated_if: number;
  ftp_used: number | null;
  map_used: number | null;
  notes: string | null;
  created_at: string;
  template_name: string | null;
  template_category: string | null;
  template_group: TemplateGroup | null;
  snapshot_name: string | null;
  snapshot_source_block_layout: BlockLayout | null;
  snapshot_block_layout: ExpandedBlockLayoutStep[] | null;
  snapshot_metadata: Record<string, unknown> | null;
  planned_route?: PlannedRoute | null;
}

export interface PlannedWorkoutCreate {
  planned_day: string;
  template_id?: string;
  group?: TemplateGroup;
  name?: string;
  total_duration_s?: number;
  distance_m?: number;
  block_layout?: BlockLayout;
  notes?: string | null;
  planned_route?: PlannedRoute | null;
}

export interface PlannedWorkoutPatch {
  planned_day?: string;
  template_id?: string;
  name?: string;
  total_duration_s?: number;
  distance_m?: number;
  block_layout?: BlockLayout;
  notes?: string | null;
  planned_route?: PlannedRoute | null;
}

export interface SavedRoutePoint {
  lat: number;
  lng: number;
}

export interface SavedRouteSummary {
  id: number;
  athlete_id: string;
  name: string;
  distance_m: number;
  ascent_m: number;
  descent_m: number;
  south: number;
  west: number;
  north: number;
  east: number;
  centroid_lat: number;
  centroid_lng: number;
  preview_points: SavedRoutePoint[];
  created_at: string;
  updated_at: string;
}

export interface SavedRouteDetail extends SavedRouteSummary {
  geometry: PlannedRoute;
}

export interface MatchCandidate {
  id: number;
  title: string | null;
  tss: number | null;
}

export interface MatchAmbiguity {
  day: string;
  plans: MatchCandidate[];
  workouts: MatchCandidate[];
}

export interface HrMaxWindow {
  start: string;
  end: string;
  hr_max: number | null;
  workout_count: number;
  best_workout_id: number | null;
  best_day: string | null;
}
export interface AthleteHrMax {
  athlete_id: string;
  periods: {
    "3m": HrMaxWindow;
    "6m": HrMaxWindow;
    "1y": HrMaxWindow;
  };
  observed?: HrMaxWindow | null;
}

export interface AthleteHrCurvePoint {
  duration_s: number;
  max_hr: number;
  p50: number | null;
  p90: number | null;
  p95: number | null;
  p99: number | null;
  best_day: string | null;
  samples_count: number;
  ride_count: number;
}
export interface AthleteHrCurve {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  ride_count: number;
  excluded_outliers: number;
  exclude_outliers: boolean;
  points: AthleteHrCurvePoint[];
}

export interface AthleteHrDistribution {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  ride_count: number;
  bin_width_bpm: number;
  total_seconds: number;
  seconds_per_bpm: number[];
}

export interface CpTwoParam {
  cp: number;
  w_prime_j: number;
  r_squared: number;
}
export interface CpThreeParam {
  cp: number;
  w_prime_j: number;
  k_s: number;
  r_squared: number;
}
export interface FtpFitPoint {
  duration_s: number;
  max_power: number;
}
export interface AthleteFtp {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  ride_count: number;
  fit_points: FtpFitPoint[];
  ftp_20min: number | null;
  ftp_60min: number | null;
  cp2: CpTwoParam | null;
  ftp_cp2: number | null;
  cp3: CpThreeParam | null;
  ftp_cp3: number | null;
  fit_min_s: number;
  fit_max_s: number;
  cp_to_ftp_ratio: number;
}

export interface MapFitPoint {
  duration_s: number;
  max_power: number;
}
export interface MapCandidatePoint {
  duration_s: number;
  max_power: number;
  status: "above" | "in_band" | "below";
}
export interface AthleteMap {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  ride_count: number;
  slope: number | null;
  intercept: number | null;
  r_squared: number | null;
  residual_sd: number | null;
  fit_points: MapFitPoint[];
  candidates: MapCandidatePoint[];
  map_power: number | null;
  map_duration_s: number | null;
  fit_min_s: number;
  fit_max_s: number;
  candidate_min_s: number;
  candidate_max_s: number;
}

export interface DurabilityPoint {
  duration_s: number;
  max_power: number;
  best_day: string | null;
}
export type DurabilityFtp = Omit<
  AthleteFtp,
  "athlete_id" | "start" | "end" | "period" | "ride_count"
>;
export interface DurabilityMap {
  slope: number;
  intercept: number;
  r_squared: number;
  residual_sd: number;
  fit_points: MapFitPoint[];
  candidates: MapCandidatePoint[];
  map_power: number | null;
  map_duration_s: number | null;
  fit_min_s: number;
  fit_max_s: number;
  candidate_min_s: number;
  candidate_max_s: number;
}
export interface DurabilityLevel {
  after: number;
  ride_count: number;
  points: DurabilityPoint[];
  ftp: DurabilityFtp;
  map: DurabilityMap | null;
}
export interface AthleteDurability {
  athlete_id: string;
  start: string | null;
  end: string | null;
  period: string | null;
  work_unit: "kj" | "kj_per_kg";
  per_kg: boolean;
  exclude_outliers: boolean;
  excluded_outliers: number;
  ride_count: number;
  max_work: number;
  levels: DurabilityLevel[];
}

export interface WorkoutDetail {
  workout_id: number;
  athlete_id: string;
  athlete_name: string | null;
  workout_day: string | null;
  weight_kg: number | null;
  title: string | null;
  description: string | null;
  sport: string | null;
  completed: boolean | null;
  coach_comments: string | null;
  athlete_comments: string | null;
  template_id: string | null;
  template_name: string | null;
  template_group: TemplateGroup | null;
  planned_workout_id: number | null;
  /** The layout the ride is aligned against: own override, else plan, else template. */
  block_layout: BlockLayout | null;
  block_layout_overridden: boolean;
  total_time_planned_h: number | null;
  distance_planned_m: number | null;
  tss_planned: number | null;
  if_planned: number | null;
  total_time_actual_h: number | null;
  distance_actual_m: number | null;
  tss_actual: number | null;
  if_actual: number | null;
  avg_hr: number | null;
  max_hr: number | null;
  avg_power: number | null;
  max_power: number | null;
  normalized_power: number | null;
  avg_cadence: number | null;
  elevation_gain_m: number | null;
  energy_kj: number | null;
  ride: Ride | null;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly blockers?: Record<string, number>
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function errorFromResponse(resp: Response, method: string, path: string): Promise<ApiError> {
  let msg = `${method} ${path} -> HTTP ${resp.status}`;
  let blockers: Record<string, number> | undefined;
  try {
    const j = (await resp.json()) as { detail?: unknown; blockers?: unknown };
    if (typeof j.detail === "string") msg = j.detail;
    if (j.blockers && typeof j.blockers === "object") {
      blockers = j.blockers as Record<string, number>;
    }
  } catch {
    /* ignore parse errors */
  }
  return new ApiError(msg, resp.status, blockers);
}

async function get<T>(path: string): Promise<T> {
  const resp = await fetchAuthed(path);
  if (!resp.ok) {
    throw await errorFromResponse(resp, "GET", path);
  }
  return (await resp.json()) as T;
}

async function postJson<T>(path: string): Promise<T> {
  const resp = await fetchAuthed(path, { method: "POST" });
  if (!resp.ok) {
    throw await errorFromResponse(resp, "POST", path);
  }
  return (await resp.json()) as T;
}

async function postJsonBody<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetchAuthed(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw await errorFromResponse(resp, "POST", path);
  }
  return (await resp.json()) as T;
}

async function postNoContent(path: string, body: unknown): Promise<void> {
  const resp = await fetchAuthed(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw await errorFromResponse(resp, "POST", path);
  }
}

async function deleteRequest(path: string): Promise<void> {
  const resp = await fetchAuthed(path, { method: "DELETE" });
  if (!resp.ok) {
    throw await errorFromResponse(resp, "DELETE", path);
  }
}

async function patchJsonBody<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetchAuthed(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw await errorFromResponse(resp, "PATCH", path);
  }
  return (await resp.json()) as T;
}

async function putJsonBody<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetchAuthed(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw await errorFromResponse(resp, "PUT", path);
  }
  return (await resp.json()) as T;
}

export interface CoachTpCredentials {
  connected: boolean;
  set_at: string | null;
  last_used_at: string | null;
  tp_user_id: number | null;
  tp_user_email: string | null;
  needs_reconnect?: boolean;
}

export interface CoachTpAthlete {
  tp_athlete_id: number;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  workspace_id: string | null;
  coached_by_me: boolean;
}

export type InvitationKind = "coach_invites_athlete" | "athlete_invites_coach";

export interface InvitationCreated {
  invitation_id: string;
  accept_url: string;
  raw_token: string;
  expires_at: string;
}

export interface InvitationSummary {
  id: string;
  kind: InvitationKind;
  athlete_id: string | null;
  athlete_display?: string | null;
  invitee_email: string | null;
  expires_at: string;
  accepted_at: string | null;
  declined_at: string | null;
  can_manage_integrations: boolean;
  accept_url?: string | null;
}

export interface ReceivedInvitation {
  id: string;
  kind: InvitationKind;
  inviter_name: string | null;
  inviter_email: string | null;
  athlete_display: string | null;
  is_claim: boolean;
  expires_at: string;
  can_manage_integrations: boolean;
}

export interface InvitationPeek {
  kind: InvitationKind;
  inviter_name: string | null;
  inviter_email: string | null;
  athlete_display: string | null;
  is_claim: boolean;
  invitee_email: string | null;
  expires_at: string;
  accepted_at: string | null;
  declined_at: string | null;
  can_manage_integrations: boolean;
  claim_workout_count?: number | null;
  claim_can_manage_integrations?: boolean | null;
}

export interface ApiKeySummary {
  id: number;
  name: string | null;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
}

export interface ApiKeyCreated extends ApiKeySummary {
  api_key: string;
}

export type SyncStats = Record<string, number | string>;

export type SyncProgressKind = "start" | "listed" | "item" | "done" | "error";

export interface SyncProgressEvent {
  kind: SyncProgressKind;
  message: string;
  integration?: string | null;
  integrations?: string[] | null;
  current?: number | null;
  total?: number | null;
  athletes?: number | null;
  workouts?: number | null;
  files?: number | null;
  failed?: number | null;
  ambiguities?: MatchAmbiguity[] | null;
  trainingpeaks_error?: string | null;
}

export interface SyncStatus {
  sync_id?: string | null;
  status: "idle" | "running" | "done" | "error" | "interrupted";
  message: string;
  current?: number | null;
  total?: number | null;
}

async function readSseJsonStream<T>(resp: Response, onEvent: (event: T) => void): Promise<void> {
  if (resp.body == null) {
    throw new Error("No response body");
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      for (const line of part.split("\n")) {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) continue;
        onEvent(JSON.parse(trimmed.slice(5).trim()) as T);
      }
    }
  }
  const leftover = buffer.trim();
  if (leftover.startsWith("data:")) {
    onEvent(JSON.parse(leftover.slice(5).trim()) as T);
  }
}

export const api = {
  athletes: () => get<Athlete[]>("/api/athletes"),
  athlete: (athleteId: string) => get<AthleteDetail>(`/api/athletes/${athleteId}`),
  listTeams: () => get<CoachTeam[]>("/api/teams"),
  createTeam: (body: { name: string; color?: string }) =>
    postJsonBody<CoachTeam>("/api/teams", body),
  updateTeam: (teamId: string, body: { name?: string; color?: string }) =>
    patchJsonBody<CoachTeam>(`/api/teams/${teamId}`, body),
  deleteTeam: (teamId: string) => deleteRequest(`/api/teams/${teamId}`),
  setAthleteTeam: (athleteId: string, teamId: string | null) =>
    putJsonBody<{ athlete_id: string; team_id: string | null }>(`/api/athletes/${athleteId}/team`, {
      team_id: teamId,
    }),
  editAthlete: (athleteId: string, body: AthleteEditPayload) =>
    patchJsonBody<AthleteDetail>(`/api/athletes/${athleteId}`, body),
  connectAthleteTrainingPeaks: (athleteId: string, tpAthleteId: number) =>
    postJsonBody<AthleteDetail>(`/api/athletes/${athleteId}/trainingpeaks`, {
      tp_athlete_id: tpAthleteId,
    }),
  disconnectAthleteTrainingPeaks: (athleteId: string) =>
    deleteRequest(`/api/athletes/${athleteId}/trainingpeaks`),
  effectiveThresholds: (athleteId: string, on: string) =>
    get<EffectiveThresholds>(
      `/api/athletes/${athleteId}/thresholds/effective?on=${encodeURIComponent(on)}`
    ),
  thresholdHistory: (athleteId: string, metric: ThresholdMetric, page = 1, pageSize = 10) =>
    get<ThresholdHistoryPage>(
      `/api/athletes/${athleteId}/thresholds/history?metric=${metric}&page=${page}&page_size=${pageSize}`
    ),
  deleteThresholdEvent: (athleteId: string, eventId: number) =>
    deleteRequest(`/api/athletes/${athleteId}/thresholds/${eventId}`),
  listLabTests: (athleteId: string) => get<LabTest[]>(`/api/athletes/${athleteId}/lab-tests`),
  createLabTest: (athleteId: string, body: LabTestCreatePayload) =>
    postJsonBody<LabTest>(`/api/athletes/${athleteId}/lab-tests`, body),
  deleteLabTest: (athleteId: string, testId: number) =>
    deleteRequest(`/api/athletes/${athleteId}/lab-tests/${testId}`),
  athletePhysiologyModel: (
    athleteId: string,
    opts: { start?: string; end?: string; period?: string; excludeOutliers?: boolean } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.period) params.set("period", opts.period);
    if (opts.excludeOutliers !== undefined) {
      params.set("exclude_outliers", String(opts.excludeOutliers));
    }
    const qs = params.toString();
    return get<PhysiologyModel>(`/api/athletes/${athleteId}/physiology-model${qs ? `?${qs}` : ""}`);
  },
  workoutWPrimeBalance: (workoutId: number, maxPoints = 500) =>
    get<RideWPrimeBalance>(`/api/workouts/${workoutId}/w-prime-balance?max_points=${maxPoints}`),
  syncAthlete: (athleteId: string) => postJson<SyncStats>(`/api/athletes/${athleteId}/sync`),
  syncStatus: (athleteId: string) => get<SyncStatus>(`/api/athletes/${athleteId}/sync/status`),
  syncAthleteStream: async (
    athleteId: string,
    onEvent: (event: SyncProgressEvent) => void,
    signal?: AbortSignal
  ) => {
    const path = `/api/athletes/${athleteId}/sync/stream`;
    const resp = await fetchAuthed(path, { method: "POST", signal });
    if (!resp.ok) {
      let msg = `POST ${path} -> HTTP ${resp.status}`;
      try {
        const j = (await resp.json()) as { detail?: unknown };
        if (typeof j.detail === "string") msg = j.detail;
      } catch {
        /* ignore parse errors */
      }
      throw new Error(msg);
    }
    await readSseJsonStream<SyncProgressEvent>(resp, onEvent);
  },
  polarConnect: (athleteId: string) =>
    get<{ authorization_url: string }>(`/api/athletes/${athleteId}/polar/connect`),
  polarDisconnect: (athleteId: string) => deleteRequest(`/api/athletes/${athleteId}/polar`),
  requestIntegrationAccess: (athleteId: string) =>
    postJsonBody<AthleteDetail>(`/api/athletes/${athleteId}/integrations-request`, {}),
  listCoaches: (athleteId: string) => get<CoachLink[]>(`/api/athletes/${athleteId}/coaches`),
  removeCoach: (athleteId: string, coachUserId: string) =>
    deleteRequest(`/api/athletes/${athleteId}/coaches/${coachUserId}`),
  setCoachIntegrationPermission: (athleteId: string, coachUserId: string, allowed: boolean) =>
    putJsonBody<CoachLink>(`/api/athletes/${athleteId}/coaches/${coachUserId}/integrations`, {
      allowed,
    }),
  clearIntegrationRequest: (athleteId: string, coachUserId: string) =>
    deleteRequest(`/api/athletes/${athleteId}/coaches/${coachUserId}/integrations-request`),
  recoveryDays: (athleteId: string, start?: string, end?: string) => {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const qs = params.toString();
    return get<RecoveryDay[]>(`/api/athletes/${athleteId}/recovery${qs ? `?${qs}` : ""}`);
  },
  recoveryDay: (athleteId: string, day: string) =>
    get<RecoveryDay>(`/api/athletes/${athleteId}/recovery/${day}`),
  workouts: (athleteId: string, start?: string, end?: string) => {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const qs = params.toString();
    return get<WorkoutSummary[]>(`/api/athletes/${athleteId}/workouts${qs ? `?${qs}` : ""}`);
  },
  workout: (workoutId: number) => get<WorkoutDetail>(`/api/workouts/${workoutId}`),
  patchWorkout: (
    workoutId: number,
    body: {
      title?: string | null;
      description?: string | null;
      template_id?: string | null;
      /** Null clears the override and falls back to the plan or the template. */
      block_layout?: BlockLayout | null;
    }
  ) => patchJsonBody<WorkoutDetail>(`/api/workouts/${workoutId}`, body),
  deleteWorkout: (workoutId: number) => deleteRequest(`/api/workouts/${workoutId}`),
  track: (workoutId: number, maxPoints = 2000) =>
    get<Track>(`/api/workouts/${workoutId}/track?max_points=${maxPoints}`),
  ridePowerCurve: (workoutId: number, opts: { afterKj?: number; afterKjPerKg?: number } = {}) => {
    const params = new URLSearchParams();
    if (opts.afterKj != null) params.set("after_kj", String(opts.afterKj));
    if (opts.afterKjPerKg != null) params.set("after_kj_per_kg", String(opts.afterKjPerKg));
    const qs = params.toString();
    return get<RidePowerCurve>(`/api/workouts/${workoutId}/power-curve${qs ? `?${qs}` : ""}`);
  },
  athletePmc: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
      tauCtl?: number;
      tauAtl?: number;
      forecastDays?: number;
      includePlanned?: boolean;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.tauCtl != null) params.set("tau_ctl", String(opts.tauCtl));
    if (opts.tauAtl != null) params.set("tau_atl", String(opts.tauAtl));
    if (opts.forecastDays != null) params.set("forecast_days", String(opts.forecastDays));
    if (opts.includePlanned) params.set("include_planned", "true");
    const qs = params.toString();
    return get<AthletePmc>(`/api/athletes/${athleteId}/pmc${qs ? `?${qs}` : ""}`);
  },
  workoutTemplates: (includeArchived = false) =>
    get<WorkoutTemplate[]>(
      `/api/workout-templates${includeArchived ? "?include_archived=true" : ""}`
    ),
  createWorkoutTemplate: (body: WorkoutTemplateCreate) =>
    postJsonBody<WorkoutTemplate>("/api/workout-templates", body),
  patchWorkoutTemplate: (templateId: string, body: WorkoutTemplatePatch) =>
    patchJsonBody<WorkoutTemplate>(
      `/api/workout-templates/${encodeURIComponent(templateId)}`,
      body
    ),
  deleteWorkoutTemplate: (templateId: string) =>
    deleteRequest(`/api/workout-templates/${encodeURIComponent(templateId)}`),
  plannedWorkouts: (athleteId: string, opts: { start?: string; end?: string } = {}) => {
    const params = new URLSearchParams();
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    const qs = params.toString();
    return get<PlannedWorkout[]>(
      `/api/athletes/${athleteId}/planned-workouts${qs ? `?${qs}` : ""}`
    );
  },
  plannedWorkout: (athleteId: string, plannedId: number) =>
    get<PlannedWorkout>(`/api/athletes/${athleteId}/planned-workouts/${plannedId}`),
  createPlannedWorkout: (athleteId: string, body: PlannedWorkoutCreate) =>
    postJsonBody<PlannedWorkout>(`/api/athletes/${athleteId}/planned-workouts`, body),
  patchPlannedWorkout: (athleteId: string, plannedId: number, body: PlannedWorkoutPatch) =>
    patchJsonBody<PlannedWorkout>(`/api/athletes/${athleteId}/planned-workouts/${plannedId}`, body),
  deletePlannedWorkout: (athleteId: string, plannedId: number) =>
    deleteRequest(`/api/athletes/${athleteId}/planned-workouts/${plannedId}`),
  linkPlannedWorkout: (athleteId: string, plannedId: number, workoutId: number) =>
    postJsonBody<PlannedWorkout>(`/api/athletes/${athleteId}/planned-workouts/${plannedId}/link`, {
      workout_id: workoutId,
    }),
  unlinkPlannedWorkout: (athleteId: string, plannedId: number) =>
    deleteRequest(`/api/athletes/${athleteId}/planned-workouts/${plannedId}/link`),
  savedRoutes: (athleteId: string) =>
    get<SavedRouteSummary[]>(`/api/athletes/${athleteId}/saved-routes`),
  createSavedRoute: (athleteId: string, geometry: PlannedRoute) =>
    postJsonBody<SavedRouteDetail>(`/api/athletes/${athleteId}/saved-routes`, { geometry }),
  savedRoute: (athleteId: string, routeId: number) =>
    get<SavedRouteDetail>(`/api/athletes/${athleteId}/saved-routes/${routeId}`),
  patchSavedRoute: (athleteId: string, routeId: number, geometry: PlannedRoute) =>
    patchJsonBody<SavedRouteDetail>(`/api/athletes/${athleteId}/saved-routes/${routeId}`, {
      geometry,
    }),
  duplicateSavedRoute: (athleteId: string, routeId: number, geometry: PlannedRoute) =>
    postJsonBody<SavedRouteDetail>(`/api/athletes/${athleteId}/saved-routes/${routeId}/duplicate`, {
      geometry,
    }),
  deleteSavedRoute: (athleteId: string, routeId: number) =>
    deleteRequest(`/api/athletes/${athleteId}/saved-routes/${routeId}`),
  athleteActivityYears: (athleteId: string) =>
    get<number[]>(`/api/athletes/${athleteId}/activity-years`),
  athleteHrMax: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    const qs = params.toString();
    return get<AthleteHrMax>(`/api/athletes/${athleteId}/hr-max${qs ? `?${qs}` : ""}`);
  },
  athleteHrCurve: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
      excludeOutliers?: boolean;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.excludeOutliers === false) params.set("exclude_outliers", "false");
    const qs = params.toString();
    return get<AthleteHrCurve>(`/api/athletes/${athleteId}/hr-curve${qs ? `?${qs}` : ""}`);
  },
  athleteHrDistribution: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    const qs = params.toString();
    return get<AthleteHrDistribution>(
      `/api/athletes/${athleteId}/hr-distribution${qs ? `?${qs}` : ""}`
    );
  },
  athleteMap: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
      excludeOutliers?: boolean;
      perKg?: boolean;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.excludeOutliers === false) params.set("exclude_outliers", "false");
    if (opts.perKg) params.set("per_kg", "true");
    const qs = params.toString();
    return get<AthleteMap>(`/api/athletes/${athleteId}/map${qs ? `?${qs}` : ""}`);
  },
  athleteFtp: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
      excludeOutliers?: boolean;
      perKg?: boolean;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.excludeOutliers === false) params.set("exclude_outliers", "false");
    if (opts.perKg) params.set("per_kg", "true");
    const qs = params.toString();
    return get<AthleteFtp>(`/api/athletes/${athleteId}/ftp${qs ? `?${qs}` : ""}`);
  },
  athletePowerCurve: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
      excludeOutliers?: boolean;
      perKg?: boolean;
      afterKj?: number;
      afterKjPerKg?: number;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.excludeOutliers === false) params.set("exclude_outliers", "false");
    if (opts.perKg) params.set("per_kg", "true");
    if (opts.afterKj != null) params.set("after_kj", String(opts.afterKj));
    if (opts.afterKjPerKg != null) params.set("after_kj_per_kg", String(opts.afterKjPerKg));
    const qs = params.toString();
    return get<AthletePowerCurve>(`/api/athletes/${athleteId}/power-curve${qs ? `?${qs}` : ""}`);
  },
  athleteDurability: (
    athleteId: string,
    opts: {
      period?: "3m" | "6m" | "1y" | "all";
      start?: string;
      end?: string;
      workUnit?: "kj" | "kj_per_kg";
      perKg?: boolean;
      excludeOutliers?: boolean;
    } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.period) params.set("period", opts.period);
    if (opts.start) params.set("start", opts.start);
    if (opts.end) params.set("end", opts.end);
    if (opts.workUnit) params.set("work_unit", opts.workUnit);
    if (opts.perKg) params.set("per_kg", "true");
    if (opts.excludeOutliers === false) params.set("exclude_outliers", "false");
    const qs = params.toString();
    return get<AthleteDurability>(`/api/athletes/${athleteId}/durability${qs ? `?${qs}` : ""}`);
  },
  patchRoles: (body: { is_coach?: boolean; is_athlete?: boolean }) =>
    patchJsonBody<import("./auth").UserSummary>("/api/users/me/roles", body),
  getCoachTpCredentials: () => get<CoachTpCredentials>("/api/users/me/tp-credentials"),
  setCoachTpCredentials: (cookie: string) =>
    putJsonBody<CoachTpCredentials>("/api/users/me/tp-credentials", { cookie }),
  clearCoachTpCredentials: () => deleteRequest("/api/users/me/tp-credentials"),
  getCoachTpAthletes: () => get<CoachTpAthlete[]>("/api/users/me/tp-athletes"),
  peekInvitation: (token: string) =>
    get<InvitationPeek>(`/api/invitations/peek/${encodeURIComponent(token)}`),
  acceptInvitation: (body: { raw_token: string; can_manage_integrations?: boolean }) =>
    postJsonBody<{
      user: import("./auth").UserSummary;
    }>("/api/invitations/accept", body),
  declineInvitation: (body: { raw_token: string }) =>
    postNoContent("/api/invitations/decline", body),
  acceptInvitationById: (invitationId: string, canManageIntegrations = false) =>
    postJsonBody<{
      user: import("./auth").UserSummary;
    }>(`/api/invitations/${invitationId}/accept`, {
      can_manage_integrations: canManageIntegrations,
    }),
  declineInvitationById: (invitationId: string) =>
    postNoContent(`/api/invitations/${invitationId}/decline`, {}),
  replaceInvitationLink: (invitationId: string, expiresInDays = 7) =>
    postJsonBody<InvitationCreated>(`/api/invitations/${invitationId}/link`, {
      expires_in_days: expiresInDays,
    }),
  deleteInvitation: (invitationId: string) => deleteRequest(`/api/invitations/${invitationId}`),
  listInvitations: () => get<InvitationSummary[]>("/api/invitations"),
  listReceivedInvitations: () => get<ReceivedInvitation[]>("/api/invitations/received"),
  createInvitation: (body: {
    kind: InvitationKind;
    athlete_id?: string;
    invitee_email?: string;
    expires_in_days?: number;
    can_manage_integrations?: boolean;
  }) => postJsonBody<InvitationCreated>("/api/invitations", body),
  listApiKeys: () => get<ApiKeySummary[]>("/api/users/me/api-keys"),
  createApiKey: (body: { name?: string | null; expires_at?: string | null }) =>
    postJsonBody<ApiKeyCreated>("/api/users/me/api-keys", body),
  revokeApiKey: (keyId: number) => deleteRequest(`/api/users/me/api-keys/${keyId}`),
};
