<script setup lang="ts">
import { computed } from "vue";
import type { RecoveryDay } from "../lib/api";
import { fmtNumber, fmtSecondsAsHMS } from "../lib/format";
import { recoveryBaseline, recoveryNightCount, type RecoveryMetric } from "../lib/recoveryBaseline";
import { timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import MetricHint from "./MetricHint.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

const props = defineProps<{
  days: RecoveryDay[];
  window: TimeWindow;
  loading?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  "update:window": [TimeWindow];
}>();

const METRICS: {
  metric: RecoveryMetric;
  label: string;
  unit: string;
  digits: number;
  hint?:
    | "nightlyrecharge"
    | "sleepscore"
    | "anscharge"
    | "hrv"
    | "beattobeat"
    | "overnighthr"
    | "breathing";
}[] = [
  {
    metric: "nightly_recharge_status",
    label: "Nightly Recharge",
    unit: "of 6",
    digits: 1,
    hint: "nightlyrecharge",
  },
  { metric: "sleep_score", label: "Sleep score", unit: "", digits: 0, hint: "sleepscore" },
  { metric: "ans_charge", label: "ANS charge", unit: "", digits: 1, hint: "anscharge" },
  { metric: "sleep_duration_s", label: "Sleep", unit: "", digits: 0 },
  { metric: "hrv_avg", label: "HRV", unit: "ms", digits: 0, hint: "hrv" },
  { metric: "beat_to_beat_avg", label: "Beat-to-beat", unit: "ms", digits: 0, hint: "beattobeat" },
  {
    metric: "overnight_hr_avg",
    label: "Overnight HR",
    unit: "bpm",
    digits: 0,
    hint: "overnighthr",
  },
  { metric: "breathing_rate_avg", label: "Breathing", unit: "/min", digits: 1, hint: "breathing" },
];

const windowModel = computed({
  get: () => props.window,
  set: (next: TimeWindow) => emit("update:window", next),
});

const rows = computed(() =>
  METRICS.map((spec) => {
    const average = recoveryBaseline(props.days, spec.metric);
    const display =
      average == null
        ? "—"
        : spec.metric === "sleep_duration_s"
          ? fmtSecondsAsHMS(average)
          : [fmtNumber(average, spec.digits), spec.unit].filter(Boolean).join(" ");
    return {
      ...spec,
      average: display,
      nights: recoveryNightCount(props.days, spec.metric),
    };
  })
);

const hasNights = computed(() => props.days.length > 0);
</script>

<template>
  <ExpandableCard title="Recovery" icon="fa-solid fa-moon">
    <template #actions>
      <ChartLegendSelect title="Averages" :range="timeWindowRangeLabels(window)">
        <template #default="{ close }">
          <TimeWindowSelect v-model="windowModel" @done="close" />
        </template>
      </ChartLegendSelect>
    </template>
    <p v-if="loading" class="state-line">Loading recovery nights…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>
    <p v-else-if="!hasNights" class="state-line">
      No recovery nights synced for this time of interest.
    </p>
    <table v-else class="averages">
      <thead>
        <tr>
          <th scope="col">Metric</th>
          <th scope="col">Average</th>
          <th scope="col">Nights</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.metric">
          <th scope="row">
            {{ row.label }}
            <MetricHint v-if="row.hint" :metric="row.hint" />
          </th>
          <td :class="{ muted: row.average === '—' }">{{ row.average }}</td>
          <td class="nights">{{ row.nights }}</td>
        </tr>
      </tbody>
    </table>
  </ExpandableCard>
</template>

<style scoped>
.state-line {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.state-line.error {
  color: var(--content-negative);
}

.averages {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-supporting);
  font-variant-numeric: tabular-nums;
}

.averages th,
.averages td {
  padding: var(--numbers-6) 0;
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  text-align: right;
}

.averages thead th {
  color: var(--content-tertiary);
  font-size: var(--text-size-micro-md);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.averages tbody th {
  display: flex;
  align-items: center;
  color: var(--content-secondary);
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-6);
  text-align: left;
}

.averages thead th:first-child {
  text-align: left;
}

.averages td {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
}

.averages td.muted,
.averages td.nights {
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.averages tbody tr:last-child th,
.averages tbody tr:last-child td {
  border-bottom: 0;
}
</style>
