<script setup lang="ts">
import { ref } from "vue";
import PowerDurability from "../../components/PowerDurability.vue";
import type {
  AthleteDurability,
  DurabilityFtp,
  DurabilityLevel,
  DurabilityMap,
} from "../../lib/api";
import type { TimeWindow } from "../../lib/timeWindow";

const window = ref<TimeWindow>({ preset: "3m" });

function ftp(overrides: Partial<DurabilityFtp> = {}): DurabilityFtp {
  return {
    fit_points: [],
    ftp_20min: null,
    ftp_60min: null,
    cp2: null,
    ftp_cp2: null,
    cp3: null,
    ftp_cp3: null,
    fit_min_s: 180,
    fit_max_s: 1200,
    cp_to_ftp_ratio: 0.95,
    ...overrides,
  };
}

function map(map_power: number | null): DurabilityMap | null {
  if (map_power == null) return null;
  return {
    slope: -18,
    intercept: 390,
    r_squared: 0.97,
    residual_sd: 5,
    fit_points: [],
    candidates: [],
    map_power,
    map_duration_s: 300,
    fit_min_s: 600,
    fit_max_s: 14400,
    candidate_min_s: 180,
    candidate_max_s: 420,
  };
}

function level(
  after: number,
  ride_count: number,
  powers: Record<number, number>,
  ftpFields: Partial<DurabilityFtp>,
  mapPower: number | null
): DurabilityLevel {
  return {
    after,
    ride_count,
    points: Object.entries(powers).map(([duration_s, max_power]) => ({
      duration_s: Number(duration_s),
      max_power,
      best_day: "2026-06-01",
    })),
    ftp: ftp(ftpFields),
    map: map(mapPower),
  };
}

const data: AthleteDurability = {
  athlete_id: "playground",
  start: "2026-03-04",
  end: "2026-06-03",
  period: "3m",
  work_unit: "kj",
  per_kg: false,
  exclude_outliers: true,
  excluded_outliers: 0,
  ride_count: 12,
  max_work: 1500,
  levels: [
    level(
      0,
      12,
      { 60: 420, 300: 340, 1200: 280, 3600: 250 },
      {
        ftp_20min: 266,
        ftp_60min: 250,
        ftp_cp2: 264,
        ftp_cp3: 261,
      },
      310
    ),
    level(
      500,
      9,
      { 60: 405, 300: 322, 1200: 265 },
      {
        ftp_20min: 252,
        ftp_cp2: 249,
        ftp_cp3: 247,
      },
      295
    ),
    level(
      1000,
      6,
      { 60: 360, 300: 290 },
      {
        ftp_20min: 231,
        ftp_60min: 228,
        ftp_cp2: 230,
      },
      null
    ),
    level(1500, 2, { 60: 310 }, { ftp_20min: 214 }, null),
  ],
};
</script>

<template>
  <section class="playground">
    <h2>Durability</h2>
    <PowerDurability v-model:window="window" :data="data" :per-kg="false" />
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

h2 {
  margin: 0;
}
</style>
