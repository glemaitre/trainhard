import type { WorkoutDetail } from "./api";

/** Actual ride numbers shown on the completed-activity overview. */
export interface WorkoutOverviewStats {
  distance_m: number | null;
  elapsed_s: number | null;
  elevation_m: number | null;
  tss: number | null;
  intensity: number | null;
  avg_power: number | null;
  max_power: number | null;
  np: number | null;
  avg_hr: number | null;
  max_hr: number | null;
  avg_cadence: number | null;
  calories: number | null;
  energy_kj: number | null;
}

export function workoutOverviewStats(workout: WorkoutDetail): WorkoutOverviewStats {
  const ride = workout.ride;
  return {
    distance_m: ride?.total_distance_m ?? workout.distance_actual_m,
    elapsed_s:
      ride?.total_elapsed_time_s ??
      (workout.total_time_actual_h != null ? workout.total_time_actual_h * 3600 : null),
    elevation_m: ride?.total_ascent_m ?? workout.elevation_gain_m,
    tss: workout.tss_actual,
    intensity: ride?.intensity_factor ?? workout.if_actual,
    avg_power: ride?.avg_power ?? workout.avg_power,
    max_power: ride?.max_power ?? workout.max_power,
    np: ride?.normalized_power ?? workout.normalized_power,
    avg_hr: ride?.avg_heart_rate ?? workout.avg_hr,
    max_hr: ride?.max_heart_rate ?? workout.max_hr,
    avg_cadence: ride?.avg_cadence ?? workout.avg_cadence,
    calories: ride?.total_calories_kcal ?? null,
    energy_kj: workout.energy_kj,
  };
}
