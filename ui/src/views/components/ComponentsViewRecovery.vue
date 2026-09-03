<script setup lang="ts">
import { ref } from "vue";
import ProfileRecoveryCard from "../../components/ProfileRecoveryCard.vue";
import RecoveryBattery from "../../components/RecoveryBattery.vue";
import RecoveryDayCards from "../../components/RecoveryDayCards.vue";
import type { RecoveryDay } from "../../lib/api";
import type { RecoveryBaselines } from "../../lib/recoveryBaseline";
import type { TimeWindow } from "../../lib/timeWindow";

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
  beat_to_beat_avg: 816,
  overnight_hr_avg: 52.4,
  breathing_rate_avg: 13.2,
  heart_rate_samples: {
    "23:15": 54,
    "00:15": 52,
    "01:15": 50,
    "02:15": 49,
    "03:15": 51,
    "04:15": 50,
    "05:15": 52,
    "06:15": 53,
  },
  hrv_samples: { "23:40": 42, "00:40": 48, "01:40": 51, "02:40": 49, "03:40": 52 },
  breathing_samples: { "23:40": 13.8, "00:40": 13.2, "01:40": 12.9, "02:40": 13.1 },
  steps: 8421,
  calories: 2100,
  active_duration_s: 5400,
  daily_activity_score: 80.5,
  synced_at: "2026-08-20T08:00:00Z",
};

const baselines: RecoveryBaselines = {
  sleep_score: 78.5,
  ans_charge: 0.4,
  sleep_duration_s: 26400,
  hrv_avg: 51.2,
  overnight_hr_avg: 54.1,
  breathing_rate_avg: 13.6,
};

const month: RecoveryDay[] = [-1, -2, -3, -4].map((offset) => ({
  ...sample,
  date: `2026-08-${20 + offset}`,
  sleep_score: 78 + offset,
  hrv_avg: 51 + offset,
  overnight_hr_avg: 54 - offset,
}));

const recoveryWindow = ref<TimeWindow>({ preset: "1m" });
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
    <RecoveryDayCards :day="sample" :baselines="baselines" />
    <ProfileRecoveryCard v-model:window="recoveryWindow" :days="month" />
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
