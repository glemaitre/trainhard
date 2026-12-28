<script setup lang="ts">
import { ref } from "vue";
import CompactRideCurves, { type CompactCurve } from "../../components/CompactRideCurves.vue";
import { METRIC_SPECS, type MetricSpec } from "../../lib/metrics";

const perKg = ref(false);
const xs = [0, 30, 60, 90, 120];
const values: Record<MetricSpec["key"], number[]> = {
  alt: [100, 140, 120, 180, 150],
  power: [180, 240, 200, 260, 190],
  hr: [120, 135, 142, 150, 145],
  cadence: [82, 86, 84, 88, 85],
};
const specs = (["alt", "power", "hr", "cadence"] as const).map((key) =>
  METRIC_SPECS.find((spec) => spec.key === key)!
);
const curves: CompactCurve[] = specs.map((spec) => ({
  key: spec.key,
  title: spec.label,
  unit: spec.unit,
  icon: spec.icon,
  colorToken: spec.colorToken,
  fillColorToken: spec.fillToken,
  ys: values[spec.key],
}));
const deviceLaps = [
  { start: 0, end: 60, group: 0, normalizedPower: 205 },
  { start: 60, end: 120, group: 1, normalizedPower: 230 },
];
const detectedLaps = [
  { start: 0, end: 30, group: 0, normalizedPower: 180 },
  { start: 30, end: 90, group: 1, normalizedPower: 280 },
  { start: 90, end: 120, group: 2, normalizedPower: 160 },
];
</script>

<template>
  <section class="playground">
    <h2>Compact ride curves</h2>
    <p>Fixture data only. Axis, smoothing, range, laps, and power units are shared.</p>
    <CompactRideCurves
      workout-id="playground"
      :curves="curves"
      :hidden-curves="[]"
      :xs="xs"
      :distance-xs="[0, 5000, 10000, 15000, 20000]"
      :total-duration="120"
      :device-laps="deviceLaps"
      :detected-laps="detectedLaps"
      :full-normalized-power="220"
      :per-kg="perKg"
      :weight-kg="70"
      initially-expanded
      @update:per-kg="perKg = $event"
    />
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-16);
}

h2,
p {
  margin: 0;
}

p {
  color: var(--content-secondary);
}
</style>
