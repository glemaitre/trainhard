<script setup lang="ts">
import RecoveryBattery from "../../components/RecoveryBattery.vue";
import RecoveryDayCards from "../../components/RecoveryDayCards.vue";
import type { RecoveryDay } from "../../lib/api";

const sample: RecoveryDay = {
  date: "2026-08-20",
  source: "polar",
  sleep_start: "2026-08-19T23:10:00+02:00",
  sleep_end: "2026-08-20T07:10:00+02:00",
  sleep_duration_s: 28800,
  sleep_score: 82.4,
  light_sleep_s: 12000,
  deep_sleep_s: 8000,
  rem_sleep_s: 7000,
  hypnogram: { "23:10": 2, "00:10": 3, "02:00": 4, "05:00": 2 },
  nightly_recharge_status: 3,
  ans_charge: 1.7,
  hrv_avg: 48.3,
  overnight_hr_avg: 52.4,
  breathing_rate_avg: 13.2,
  steps: 8421,
  calories: 2100,
  active_duration_s: 5400,
  daily_activity_score: 80.5,
  synced_at: "2026-08-20T08:00:00Z",
};
</script>

<template>
  <section class="playground">
    <h2>Recovery</h2>
    <p class="note">
      Nightly Recharge batteries (0–6) sit on the calendar date row; cards show the day detail.
    </p>
    <div class="batteries">
      <RecoveryBattery v-for="n in 7" :key="n" :status="n - 1" />
    </div>
    <RecoveryDayCards :day="sample" />
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

.note {
  margin: 0;
  color: var(--content-tertiary);
}

.batteries {
  display: flex;
  align-items: center;
  gap: var(--numbers-12);
}
</style>
