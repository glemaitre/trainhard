// Rolling "usual level" for the Polar recovery metrics.
//
// Polar compares every night with the past 28 days, but AccessLink only returns
// the night itself, so the means are taken here over the nights we synced.

import type { RecoveryDay } from "./api";

export type RecoveryMetric =
  | "nightly_recharge_status"
  | "sleep_score"
  | "ans_charge"
  | "sleep_duration_s"
  | "hrv_avg"
  | "beat_to_beat_avg"
  | "overnight_hr_avg"
  | "breathing_rate_avg";

export const RECOVERY_METRICS: RecoveryMetric[] = [
  "nightly_recharge_status",
  "sleep_score",
  "ans_charge",
  "sleep_duration_s",
  "hrv_avg",
  "beat_to_beat_avg",
  "overnight_hr_avg",
  "breathing_rate_avg",
];

/** Nights a metric needs before its mean stands in for a usual level. */
export const MIN_BASELINE_NIGHTS = 3;

/** Metrics that read better above the usual level; the rest read better below. */
const HIGHER_IS_BETTER = new Set<RecoveryMetric>([
  "nightly_recharge_status",
  "sleep_score",
  "ans_charge",
  "sleep_duration_s",
  "hrv_avg",
  "beat_to_beat_avg",
]);

/** Mean of each metric over a window, missing while a metric has too few nights. */
export type RecoveryBaselines = Partial<Record<RecoveryMetric, number>>;

export interface RecoveryDelta {
  direction: "up" | "down";
  tone: "good" | "bad";
}

function isNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function recoveryValue(
  day: RecoveryDay | null | undefined,
  metric: RecoveryMetric
): number | null {
  const value = day?.[metric];
  return isNumber(value) ? value : null;
}

/** Nights carrying `metric`, excluding the night being compared against them. */
export function recoveryNightCount(
  days: RecoveryDay[],
  metric: RecoveryMetric,
  excludeDate?: string | null
): number {
  return days.filter((day) => day.date !== excludeDate && recoveryValue(day, metric) != null)
    .length;
}

export function recoveryBaseline(
  days: RecoveryDay[],
  metric: RecoveryMetric,
  excludeDate?: string | null
): number | null {
  const values = days
    .filter((day) => day.date !== excludeDate)
    .map((day) => recoveryValue(day, metric))
    .filter(isNumber);
  if (values.length < MIN_BASELINE_NIGHTS) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function recoveryBaselines(
  days: RecoveryDay[],
  excludeDate?: string | null
): RecoveryBaselines {
  const baselines: RecoveryBaselines = {};
  for (const metric of RECOVERY_METRICS) {
    const mean = recoveryBaseline(days, metric, excludeDate);
    if (mean != null) baselines[metric] = mean;
  }
  return baselines;
}

/** How a night sits against its usual level, or `null` when there is nothing to say. */
export function recoveryDelta(
  value: number | null | undefined,
  baseline: number | null | undefined,
  metric: RecoveryMetric
): RecoveryDelta | null {
  if (value == null || baseline == null || value === baseline) return null;
  const above = value > baseline;
  return {
    direction: above ? "up" : "down",
    tone: above === HIGHER_IS_BETTER.has(metric) ? "good" : "bad",
  };
}

/** Most recent night, which stands in for "now" outside a recovery day page. */
export function latestRecoveryDay(days: RecoveryDay[]): RecoveryDay | null {
  return days.reduce<RecoveryDay | null>(
    (latest, day) => (latest == null || day.date > latest.date ? day : latest),
    null
  );
}
