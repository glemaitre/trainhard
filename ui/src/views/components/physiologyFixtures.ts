import type {
  CapacityProfile,
  LabTest,
  ParameterEstimate,
  ParameterSource,
  PhysiologyModel,
  RideWPrimeBalance,
} from "../../lib/api";

function estimate(
  value: number,
  stderr: number | null,
  source: ParameterSource
): ParameterEstimate {
  return { value, stderr, source };
}

export function makePhysiologyProfile(level: 1 | 2 | 3): CapacityProfile {
  const source: ParameterSource =
    level === 1 ? "power_fit" : level === 2 ? "prior_guided" : "measured";
  return {
    calibration_level: level,
    calibration_label:
      level === 1 ? "Power-only" : level === 2 ? "Threshold-anchored" : "Lab-calibrated",
    weight_kg: 72,
    p_max: estimate(1000, 40, "power_fit"),
    e_alac_kj: estimate(6, 0.4, "derived"),
    w_prime_kj: estimate(20, 1.2, source),
    vlamax_mmol_l_s: estimate(0.5, level === 3 ? 0.04 : 0.12, source),
    cp: estimate(300, level === 3 ? 2 : 5, source),
    map_watts: estimate(360, 6, "derived"),
    t_map_s: 360,
    vo2_max_ml_min_kg: estimate(65, 1.5, level === 3 ? "measured" : "derived"),
    gross_efficiency: estimate(0.215, 0.015, level === 3 ? "measured" : "derived"),
    endurance_decay_w: 25,
    t_cp_max_s: 1800,
    lt1: estimate(240, 4, level >= 2 ? "measured" : "derived"),
    lt2: estimate(288, 4, level >= 2 ? "measured" : "derived"),
    ftp: estimate(288, 4, "derived"),
    fatmax: estimate(204, 3, "derived"),
    cho_g_per_h_at_lt2: 220,
    durability: {
      cp_decay_per_kj_kg: 0.01,
      w_prime_decay_per_kj_kg: 0.015,
      onset_kj_kg: 2,
      cp_drop_15_kj_kg_pct: 12,
      w_prime_drop_15_kj_kg_pct: 18,
      work_basis: "total_kj_kg",
      sample_levels: 7,
    },
    r_squared: 0.97,
    warnings: [],
  };
}

export const labTestFixtures: LabTest[] = [
  {
    id: 1,
    athlete_id: "fixture-athlete",
    tested_on: "2026-01-15",
    test_type: "lactate_step",
    protocol: "Six stage",
    stages: [
      { power_watts: 80, lactate_mmol_l: 1.1, duration_s: 180 },
      { power_watts: 130, lactate_mmol_l: 1.2, duration_s: 180 },
      { power_watts: 180, lactate_mmol_l: 1.5, duration_s: 180 },
      { power_watts: 230, lactate_mmol_l: 2.2, duration_s: 180 },
      { power_watts: 280, lactate_mmol_l: 3.5, duration_s: 180 },
      { power_watts: 330, lactate_mmol_l: 6, duration_s: 180 },
    ],
    sprint_power_watts: 1000,
    sprint_duration_s: 15,
    sprint_delta_lactate_mmol_l: 5.75,
    vo2_max_ml_min: null,
    notes: "Fixture lactate test",
    created_at: "2026-01-15T10:00:00Z",
    updated_at: "2026-01-15T10:00:00Z",
  },
  {
    id: 2,
    athlete_id: "fixture-athlete",
    tested_on: "2026-02-01",
    test_type: "cpet",
    protocol: "Ramp",
    stages: [
      { power_watts: 100, vo2_ml_min: 1430 },
      { power_watts: 200, vo2_ml_min: 2510 },
      { power_watts: 300, vo2_ml_min: 3590 },
    ],
    sprint_power_watts: null,
    sprint_duration_s: null,
    sprint_delta_lactate_mmol_l: null,
    vo2_max_ml_min: 4238,
    notes: "Fixture CPET",
    created_at: "2026-02-01T10:00:00Z",
    updated_at: "2026-02-01T10:00:00Z",
  },
];

export function makePhysiologyFixture(level: 1 | 2 | 3): PhysiologyModel {
  const durations = [1, 5, 30, 60, 180, 600, 1800, 3600, 14400];
  const totals = [900, 700, 500, 450, 400, 350, 300, 250, 200];
  const aerobic = [5, 20, 80, 150, 250, 300, 280, 220, 180];
  const lactic = [200, 250, 200, 150, 100, 50, 20, 10, 5];
  const durabilityDurations = [60, 300, 600, 1800, 3600];
  const durabilityPowers = [400, 350, 300, 250, 200];
  return {
    athlete_id: "fixture-athlete",
    start: null,
    end: null,
    period: "1y",
    ride_count: 12,
    weight_kg: 72,
    available: true,
    profile: makePhysiologyProfile(level),
    observed_points: [
      { duration_s: 1, max_power: 850 },
      { duration_s: 60, max_power: 450 },
      { duration_s: 300, max_power: 340 },
      { duration_s: 1200, max_power: 290 },
      { duration_s: 3600, max_power: 250 },
    ],
    decomposition: durations.map((duration_s, index) => ({
      duration_s,
      total_watts: totals[index],
      aerobic_watts: aerobic[index],
      lactic_watts: lactic[index],
      alactic_watts: totals[index] - aerobic[index] - lactic[index],
      ci_low_watts: totals[index] * 0.9,
      ci_high_watts: totals[index] * 1.1,
    })),
    durability_curves: [0, 15, 30].map((work_kj_kg, seriesIndex) => ({
      work_kj_kg,
      points: durabilityDurations.map((duration_s, index) => ({
        duration_s,
        power_watts: durabilityPowers[index] * (1 - seriesIndex * 0.15),
      })),
    })),
    active_lab_tests: level === 3 ? labTestFixtures : [],
    warnings: [],
  };
}

export const rideWPrimeFixture: RideWPrimeBalance = {
  workout_id: 7,
  athlete_id: "fixture-athlete",
  available: true,
  calibration_level: 2,
  domain_work: {
    total_kj: 600,
    moderate_kj: 120,
    heavy_kj: 360,
    severe_kj: 120,
    above_t1_kj: 480,
  },
  points: [
    { t: 0, w_prime_bal_kj: 20, cp_eff_w: 300 },
    { t: 60, w_prime_bal_kj: 15, cp_eff_w: 295 },
    { t: 180, w_prime_bal_kj: 10, cp_eff_w: 290 },
    { t: 360, w_prime_bal_kj: 12, cp_eff_w: 292 },
  ],
  matches_burned: 2,
  initial_w_prime_kj: 20,
  min_w_prime_bal_kj: 10,
  cho_g: 85.5,
  warnings: ["Gap filled with 0 W"],
};
