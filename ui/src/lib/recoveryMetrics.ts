/** Polar Nightly Recharge overnight recovery status (1–6). */
export const NIGHTLY_RECHARGE_DEFINITION =
  "Nightly Recharge is Polar's overnight recovery status from sleep charge and ANS charge, each compared with your last 28 days. The scale is very poor (1) through very good (6).";

/** Polar sleep score (1–100). */
export const SLEEP_SCORE_DEFINITION =
  "Sleep score (1–100) summarizes how much and how well you slept. Typical nights land around 70–85.";

/** Polar ANS charge (−10 to +10). */
export const ANS_CHARGE_DEFINITION =
  "ANS charge is how well your autonomic nervous system calmed down in the first hours of sleep versus your last 28 days. The scale is -10 to +10; around zero is usual.";

/** Overnight heart rate variability (RMSSD, ms). */
export const HRV_DEFINITION =
  "Heart rate variability (HRV) is the variation between successive beats. Higher HRV usually means more rest-and-digest activity; compare it with your own baseline (typical range 20–150 ms).";

/** Mean overnight RR interval (ms), Polar's beat-to-beat average. */
export const BEAT_TO_BEAT_DEFINITION =
  "Beat-to-beat interval is the average time in milliseconds between successive heartbeats during the first hours of sleep. Polar uses it with heart rate, HRV, and breathing to form ANS charge.";

/** Overnight heart rate used in ANS charge. */
export const OVERNIGHT_HR_DEFINITION =
  "Overnight heart rate is the average during the first hours of sleep, used with HRV and breathing to form ANS charge. Lower than usual often tracks better recovery.";

/** Overnight breathing rate used in ANS charge. */
export const BREATHING_RATE_DEFINITION =
  "Overnight breathing rate is breaths per minute during the first hours of sleep. Polar uses it with heart rate and HRV to form ANS charge.";

/** Polar's ANS charge scale; -2 to +2 is the usual band. */
export const ANS_CHARGE_RANGE = { min: -10, max: 10 } as const;

/** Polar's sleep score scale; 70 to 85 is a typical night. */
export const SLEEP_SCORE_RANGE = { min: 1, max: 100 } as const;

export type MetricBand = "low" | "mid" | "high";

/** Below the usual band, inside it, or above it. */
export function ansChargeBand(value: number | null): MetricBand {
  if (value == null || value < -2) return "low";
  return value > 2 ? "high" : "mid";
}

/** Below a typical night, typical, or better than typical. */
export function sleepScoreBand(value: number | null): MetricBand {
  if (value == null || value < 70) return "low";
  return value > 85 ? "high" : "mid";
}
