<script setup lang="ts">
import { computed } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import { fmtNumber, fmtPowerWithWeight, fmtSecondsAsHMS } from "../lib/format";
import { fmtChartDistance, fmtChartTime } from "../lib/metrics";
import { metricWindowStats } from "../lib/metricWindowStats";
import { forwardFill, interpolateAt } from "../lib/track";
import type { ChartXDomain } from "./ChartAxisToggle.vue";

export type LapSource = "device" | "detected";
export type LapAnalysisSegment = {
  start: number;
  end: number;
  /** Segments sharing an id share a colour; `null` is drawn as unprescribed. */
  group: number | null;
  normalizedPower?: number | null;
};

/** Distinct colours a step group can take before they wrap around. */
const TONE_COUNT = 6;

const props = withDefaults(
  defineProps<{
    source: LapSource;
    selectedIndex: number | null;
    /** Window held by the chart's x-axis cursors, which may not be a lap. */
    range?: { start: number; end: number } | null;
    deviceLaps: LapAnalysisSegment[];
    detectedLaps: LapAnalysisSegment[];
    totalDuration: number;
    xs: number[];
    /** Cumulative metres aligned with `xs`, used when `xDomain` is distance. */
    distanceXs?: (number | null)[];
    xDomain?: ChartXDomain;
    ys: (number | null)[];
    unit: string;
    metric: string;
    digits?: number;
    showNormalizedPower?: boolean;
    /** Compact cards render one combined table below this reusable lap bar. */
    showStats?: boolean;
    fullNormalizedPower?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    /** Plot-area insets of the chart above, so the track lines up with its x-axis. */
    axisInset?: { left: number; right: number } | null;
  }>(),
  {
    digits: 0,
    range: null,
    showNormalizedPower: false,
    showStats: true,
    fullNormalizedPower: null,
    perKg: false,
    weightKg: null,
    axisInset: null,
    xDomain: "distance",
  }
);

const emit = defineEmits<{
  "update:source": [value: LapSource];
  "update:selectedIndex": [value: number | null];
}>();

const hasDevice = computed(() => props.deviceLaps.length > 0);
const hasDetected = computed(() => props.detectedLaps.length > 0);
const activeSource = computed<LapSource>(() => {
  if (props.source === "device" && hasDevice.value) return "device";
  if (hasDetected.value) return "detected";
  if (hasDevice.value) return "device";
  return props.source;
});
const laps = computed(() =>
  activeSource.value === "detected" ? props.detectedLaps : props.deviceLaps
);
const selectedLap = computed(() =>
  props.selectedIndex == null ? null : (laps.value[props.selectedIndex] ?? null)
);
const selectedRange = computed(() => {
  const lap = selectedLap.value;
  if (lap) return { start: lap.start, end: lap.end };
  return props.range;
});
const stats = computed(() => metricWindowStats(props.xs, props.ys, selectedRange.value));
const alignment = computed(() => ({
  paddingLeft: `${props.axisInset?.left ?? 0}px`,
  paddingRight: `${props.axisInset?.right ?? 0}px`,
}));
const normalizedPower = computed(() => {
  if (!props.showNormalizedPower) return null;
  const lap = selectedLap.value;
  if (lap) return lap.normalizedPower ?? null;
  // A window drawn with the cursors has no precomputed NP, and it cannot be
  // read off the plain average.
  return selectedRange.value ? null : (props.fullNormalizedPower ?? null);
});
const statColumns = computed(() => {
  const withUnit = (value: number | null, digits = props.digits) => {
    if (value == null) return "—";
    if (props.metric === "Power" && props.perKg) {
      return fmtPowerWithWeight(value, props.weightKg, true);
    }
    return `${fmtNumber(value, digits)} ${props.unit}`.trim();
  };
  const columns = [
    { label: "Min", value: withUnit(stats.value.min) },
    { label: "Max", value: withUnit(stats.value.max) },
    { label: "Mean", value: withUnit(stats.value.mean) },
    { label: "Median", value: withUnit(stats.value.median) },
    { label: "Std", value: withUnit(stats.value.std, 1) },
    { label: "Duration", value: fmtSecondsAsHMS(stats.value.durationS) },
  ];
  if (props.showNormalizedPower) {
    columns.push({
      label: "NP",
      value: fmtPowerWithWeight(normalizedPower.value, props.weightKg, props.perKg),
    });
  }
  return columns;
});

const statsCaption = computed(() => {
  if (props.selectedIndex != null) return `Lap ${props.selectedIndex + 1}`;
  const range = selectedRange.value;
  if (!range) return "Full ride";
  return `${fmtChartTime(range.start)} – ${fmtChartTime(range.end)}`;
});
const filledDistance = computed(() =>
  props.distanceXs?.length === props.xs.length ? forwardFill(props.distanceXs) : []
);
const plottingDistance = computed(
  () => props.xDomain === "distance" && (props.distanceXs ?? []).some((value) => value != null)
);
const axisSpan = computed(() =>
  plottingDistance.value ? (filledDistance.value.at(-1) ?? 0) : props.totalDuration
);
const axisStartLabel = computed(() =>
  plottingDistance.value ? fmtChartDistance(0) : fmtChartTime(0)
);
const axisEndLabel = computed(() =>
  plottingDistance.value ? fmtChartDistance(axisSpan.value) : fmtChartTime(props.totalDuration)
);

function plotXAtTime(t: number): number {
  if (!plottingDistance.value) return t;
  return interpolateAt(props.xs, filledDistance.value, t) ?? 0;
}

function widthPct(lap: LapAnalysisSegment): number {
  if (axisSpan.value <= 0) return 0;
  return Math.max(0, ((plotXAtTime(lap.end) - plotXAtTime(lap.start)) / axisSpan.value) * 100);
}

function leftPct(lap: LapAnalysisSegment): number {
  if (axisSpan.value <= 0) return 0;
  return Math.max(0, (plotXAtTime(lap.start) / axisSpan.value) * 100);
}

function toneClass(lap: LapAnalysisSegment): string {
  if (lap.group == null) return "tone-none";
  return `tone-${((lap.group % TONE_COUNT) + TONE_COUNT) % TONE_COUNT}`;
}

function selectLap(index: number) {
  emit("update:selectedIndex", props.selectedIndex === index ? null : index);
}

function setSource(next: LapSource) {
  if (next === props.source) return;
  emit("update:source", next);
}
</script>

<template>
  <div class="lap-analysis">
    <div class="heading">
      <h2>Laps analysis</h2>
      <div
        class="segmented"
        role="tablist"
        @keydown="onSegmentedKeydown"
        :aria-label="`${metric} lap source`"
      >
        <button
          type="button"
          class="segmented-btn"
          :class="{ active: activeSource === 'detected' }"
          role="tab"
          :tabindex="activeSource === 'detected' ? 0 : -1"
          :aria-selected="activeSource === 'detected'"
          :disabled="!hasDetected"
          @click="setSource('detected')"
        >
          Automatic
        </button>
        <button
          type="button"
          class="segmented-btn"
          :class="{ active: activeSource === 'device' }"
          role="tab"
          :tabindex="activeSource === 'device' ? 0 : -1"
          :aria-selected="activeSource === 'device'"
          :disabled="!hasDevice"
          @click="setSource('device')"
        >
          Manual
        </button>
      </div>
    </div>

    <div class="intervals">
      <template v-if="laps.length">
        <!-- Every row carries the chart's insets, so the ticks and the lap
             track stay under the x-axis of the chart above. -->
        <div class="selector" role="group" :aria-label="`${metric} laps`" :style="alignment">
          <div class="track">
            <button
              v-for="(lap, index) in laps"
              :key="index"
              type="button"
              class="seg"
              :class="[toneClass(lap), { selected: selectedIndex === index }]"
              :style="{ left: `${leftPct(lap)}%`, width: `${widthPct(lap)}%` }"
              :aria-pressed="selectedIndex === index"
              :aria-label="`Lap ${index + 1}`"
              @click="selectLap(index)"
            />
          </div>
          <p class="axis">
            <span>{{ axisStartLabel }}</span>
            <span class="axis-name">{{ plottingDistance ? "Distance" : "Time" }}</span>
            <span>{{ axisEndLabel }}</span>
          </p>
        </div>
      </template>
      <p v-else class="no-laps">No laps for this activity.</p>
    </div>

    <div v-if="showStats" class="stats-scroll">
      <table class="stats">
        <caption>
          {{
            statsCaption
          }}
        </caption>
        <thead>
          <tr>
            <th v-for="column in statColumns" :key="column.label" scope="col">
              {{ column.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td v-for="column in statColumns" :key="column.label">{{ column.value }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.lap-analysis {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

.heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-8) var(--numbers-12);
}

.heading h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.intervals {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-8);
}

.selector {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: var(--numbers-6);
}

.track {
  position: relative;
  overflow: hidden;
  min-width: 0;
  height: var(--numbers-24);
  border-radius: var(--radius-sm);
  background: var(--data-track);
}

.seg {
  position: absolute;
  top: 0;
  height: 100%;
  padding: 0;
  border: var(--stroke-width-lg) solid transparent;
  cursor: pointer;
  opacity: 0.7;
}

.seg:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-2) * -1);
}

.seg.tone-0 {
  background: var(--data-brand);
}

.seg.tone-1 {
  background: var(--data-sky);
}

.seg.tone-2 {
  background: var(--data-violet);
}

.seg.tone-3 {
  background: var(--data-endurance);
}

.seg.tone-4 {
  background: var(--data-vo2max);
}

.seg.tone-5 {
  background: var(--data-purple);
}

/* Ride time outside the prescribed steps, e.g. before the match starts. */
.seg.tone-none {
  background: var(--data-slate);
}

.seg:hover,
.seg.selected {
  opacity: 1;
}

.seg.selected {
  z-index: 1;
  border-color: var(--content-primary);
}

.axis {
  display: flex;
  justify-content: space-between;
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-variant-numeric: tabular-nums;
}

.axis-name {
  font-variant-numeric: normal;
  font-weight: var(--font-weight-medium);
}

.no-laps {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.stats-scroll {
  overflow-x: auto;
}

.stats {
  width: 100%;
  border-collapse: collapse;
  table-layout: auto;
  white-space: nowrap;
}

.stats caption {
  padding-bottom: var(--numbers-6);
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
  text-align: left;
}

.stats th,
.stats td {
  overflow: hidden;
  padding: var(--numbers-4) var(--numbers-8) var(--numbers-4) 0;
  font-size: var(--text-size-caption);
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stats th {
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.stats td {
  color: var(--content-primary);
  font-variant-numeric: tabular-nums;
}
</style>
