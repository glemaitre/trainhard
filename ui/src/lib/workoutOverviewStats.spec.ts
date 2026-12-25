import { describe, expect, it } from "vitest";
import type { WorkoutDetail } from "./api";
import { workoutOverviewStats } from "./workoutOverviewStats";

function workout(overrides: Partial<WorkoutDetail> = {}): WorkoutDetail {
  return {
    workout_id: 1,
    athlete_id: "a1",
    athlete_name: null,
    workout_day: "2026-03-12",
    weight_kg: null,
    title: null,
    description: null,
    sport: "cycling",
    completed: true,
    coach_comments: null,
    athlete_comments: null,
    template_id: null,
    template_name: null,
    template_group: null,
    planned_workout_id: null,
    block_layout: null,
    block_layout_overridden: false,
    total_time_planned_h: null,
    distance_planned_m: null,
    tss_planned: null,
    if_planned: null,
    total_time_actual_h: 1,
    distance_actual_m: 20000,
    tss_actual: 70,
    if_actual: 0.75,
    avg_hr: 130,
    max_hr: 160,
    avg_power: 180,
    max_power: 350,
    normalized_power: 190,
    avg_cadence: 80,
    elevation_gain_m: 200,
    energy_kj: 600,
    ride: null,
    ...overrides,
  };
}

describe("workoutOverviewStats", () => {
  it("falls back to workout actuals when there is no parsed ride", () => {
    expect(workoutOverviewStats(workout())).toMatchObject({
      distance_m: 20000,
      elapsed_s: 3600,
      elevation_m: 200,
      tss: 70,
      intensity: 0.75,
      avg_power: 180,
      calories: null,
      energy_kj: 600,
    });
  });

  it("prefers parsed ride session stats when present", () => {
    expect(
      workoutOverviewStats(
        workout({
          ride: {
            sport: "cycling",
            sub_sport: null,
            start_time: null,
            total_elapsed_time_s: 1800,
            total_distance_m: 15000,
            avg_speed_mps: null,
            max_speed_mps: null,
            avg_heart_rate: 140,
            max_heart_rate: 170,
            avg_power: 200,
            max_power: 400,
            normalized_power: 210,
            avg_cadence: 85,
            total_ascent_m: 300,
            total_descent_m: 300,
            total_calories_kcal: 700,
            training_stress_score: 80,
            intensity_factor: 0.8,
            laps: [],
          },
        })
      )
    ).toMatchObject({
      distance_m: 15000,
      elapsed_s: 1800,
      elevation_m: 300,
      intensity: 0.8,
      avg_power: 200,
      calories: 700,
    });
  });
});
