<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { fmtNumber, fmtPowerWithWeight, fmtSecondsAsHMS, hasPositiveWeight } from "../lib/format";
import { fmtChartTime, type MetricSpec } from "../lib/metrics";
import { metricWindowStats, type MetricWindowStats } from "../lib/metricWindowStats";
import type { ThemeToken } from "../lib/theme";
import { rollingMean } from "../lib/track";
import ChartAxisToggle, { type ChartXDomain } from "./ChartAxisToggle.vue";
import ExpandableCard from "./ExpandableCard.vue";
import LapAnalysisBar, { type LapAnalysisSegment, type LapSource } from "./LapAnalysisBar.vue";
import MetricChart from "./MetricChart.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import RangeSelectionBadge from "./RangeSelectionBadge.vue";

export type CompactCurve = {
  key: MetricSpec["key"];
  title: string;
  unit: string;
  icon: string;
  colorToken: ThemeToken;
  fillColorToken: ThemeToken;
  ys: (number | null)[];
};

type SmoothedCurve = CompactCurve & { displayedYs: (number | null)[] };
type CompactCurveRow = SmoothedCurve & { stats: MetricWindowStats };
type AxisTick = { label: string; position: number };
type TrackRange = { start: number; end: number } | null;
type MetricSmoothing = 1 | 5 | 30;
type PlotArea = { left: number; right: number };

const props = withDefaults(
  defineProps<{
    workoutId: string | number;
    curves: CompactCurve[];
    hiddenCurves: MetricSpec["key"][];
    xs: number[];
    distanceXs?: (number | null)[];
    totalDuration: number;
    deviceLaps: LapAnalysisSegment[];
    detectedLaps: LapAnalysisSegment[];
    fullNormalizedPower?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    initiallyExpanded?: boolean;
  }>(),
  {
    distanceXs: undefined,
    fullNormalizedPower: null,
    perKg: false,
    weightKg: null,
    initiallyExpanded: false,
  }
);

const emit = defineEmits<{
  hover: [t: number | null];
  expanded: [open: boolean];
  "update:range": [range: TrackRange];
  "commit:range": [range: TrackRange];
  "update:perKg": [perKg: boolean];
}>();

const smoothing = ref<MetricSmoothing>(1);
const xDomain = ref<ChartXDomain>("distance");
const range = ref<TrackRange>(null);
const zoomRange = ref<TrackRange>(null);
const brushRange = ref<TrackRange>(null);
const lapSource = ref<LapSource>("detected");
const lapIndex = ref<number | null>(null);
const hoverT = ref<number | null>(null);
const axisWidths = ref<Partial<Record<MetricSpec["key"], number>>>({});
const plotAreas = ref<Partial<Record<MetricSpec["key"], PlotArea>>>({});
const xAxisTicks = ref<Partial<Record<MetricSpec["key"], AxisTick[]>>>({});
const card = ref<InstanceType<typeof ExpandableCard> | null>(null);

const visibleCurves = computed(() =>
  props.curves.filter((curve) => !props.hiddenCurves.includes(curve.key))
);
const hasDistance = computed(() => (props.distanceXs ?? []).some((value) => value != null));
const hasPowerCurve = computed(() => props.curves.some((curve) => curve.key === "power"));
const activeLapSource = computed<LapSource>(() => {
  if (lapSource.value === "device" && props.deviceLaps.length) return "device";
  if (props.detectedLaps.length) return "detected";
  if (props.deviceLaps.length) return "device";
  return lapSource.value;
});
const laps = computed(() =>
  activeLapSource.value === "detected" ? props.detectedLaps : props.deviceLaps
);
const selectedLap = computed(() =>
  lapIndex.value == null ? null : (laps.value[lapIndex.value] ?? null)
);
const selectedRange = computed<TrackRange>(() => {
  if (selectedLap.value) {
    return { start: selectedLap.value.start, end: selectedLap.value.end };
  }
  return range.value;
});
const viewBounds = computed(() => zoomRange.value ?? { start: 0, end: props.totalDuration });
const canZoomIn = computed(() => {
  const range = selectedRange.value;
  if (!range) return false;
  const view = viewBounds.value;
  return range.end > range.start && (range.start > view.start + 0.5 || range.end < view.end - 0.5);
});
const smoothedSeries = computed<SmoothedCurve[]>(() =>
  visibleCurves.value.map((curve) => ({
    ...curve,
    displayedYs:
      smoothing.value === 1 ? curve.ys : rollingMean(props.xs, curve.ys, smoothing.value),
  }))
);
const rowStats = computed(
  () =>
    new Map(
      visibleCurves.value.map(
        (curve) => [curve.key, metricWindowStats(props.xs, curve.ys, selectedRange.value)] as const
      )
    )
);
const rows = computed<CompactCurveRow[]>(() =>
  smoothedSeries.value.map((curve) => ({
    ...curve,
    stats: rowStats.value.get(curve.key)!,
  }))
);
const sharedAxisTicks = computed(() => {
  for (const curve of visibleCurves.value) {
    const ticks = xAxisTicks.value[curve.key];
    if (ticks?.length) return ticks;
  }
  return [];
});
const yAxisWidth = computed(() => {
  const widths = visibleCurves.value
    .map((curve) => axisWidths.value[curve.key] ?? 0)
    .filter((width) => width > 0);
  return widths.length ? Math.max(...widths) : undefined;
});
const plotArea = computed<PlotArea | null>(() => {
  const areas = visibleCurves.value
    .map((curve) => plotAreas.value[curve.key])
    .filter((area): area is PlotArea => area != null);
  if (!areas.length) return null;
  return {
    left: Math.max(...areas.map((area) => area.left)),
    right: Math.max(...areas.map((area) => area.right)),
  };
});
const statsCaption = computed(() => {
  const duration = selectedRange.value
    ? selectedRange.value.end - selectedRange.value.start
    : props.totalDuration;
  let name = "Full ride";
  if (selectedLap.value) name = `Lap ${lapIndex.value! + 1}`;
  else if (selectedRange.value) {
    name = `${fmtChartTime(selectedRange.value.start)} – ${fmtChartTime(selectedRange.value.end)}`;
  }
  return `${name} · ${fmtSecondsAsHMS(duration)}`;
});
const sharedAxisStyle = computed(() => ({
  marginLeft: `${plotArea.value?.left ?? 0}px`,
  marginRight: `${plotArea.value?.right ?? 0}px`,
}));
const selectionLabel = computed(() =>
  selectedLap.value ? `Lap ${lapIndex.value! + 1}` : undefined
);
const clearLabel = computed(() =>
  selectedLap.value ? "Clear lap selection" : "Clear Ride curves range"
);

function tickTransform(position: number): string {
  if (position >= 99) return "translateX(-100%)";
  if (position <= 1) return "translateX(0)";
  return "translateX(-50%)";
}

function formatValue(curve: CompactCurve, value: number | null, digits = 0): string {
  if (value == null) return "—";
  if (curve.key === "power" && props.perKg && hasPositiveWeight(props.weightKg)) {
    return fmtPowerWithWeight(value, props.weightKg, props.perKg);
  }
  return `${fmtNumber(value, digits)} ${curve.unit}`.trim();
}

function sampleAt(ys: (number | null)[], t: number): number | null {
  if (!props.xs.length) return null;
  let lo = 0;
  let hi = props.xs.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (props.xs[mid] < t) lo = mid + 1;
    else hi = mid;
  }
  if (lo > 0 && Math.abs(props.xs[lo - 1] - t) < Math.abs(props.xs[lo] - t)) return ys[lo - 1];
  return ys[lo];
}

function headerValue(row: CompactCurveRow): string {
  if (hoverT.value == null) return `Avg ${formatValue(row, row.stats.mean)}`;
  return formatValue(row, sampleAt(row.displayedYs, hoverT.value));
}

function normalizedPower(row: CompactCurveRow): number | null {
  if (row.key !== "power") return null;
  if (selectedLap.value) return selectedLap.value.normalizedPower ?? null;
  if (range.value) return null;
  return props.fullNormalizedPower ?? null;
}

function onHover(t: number | null) {
  hoverT.value = t;
  emit("hover", t);
}

function zoomToRange() {
  if (!canZoomIn.value || !selectedRange.value) return;
  zoomRange.value = { ...selectedRange.value };
}

function resetZoom() {
  zoomRange.value = null;
}

function resetZoomIfOutside() {
  const zoom = zoomRange.value;
  const selected = selectedRange.value;
  if (zoom && (!selected || selected.start < zoom.start || selected.end > zoom.end)) {
    zoomRange.value = null;
  }
}

function onBrushRange(next: TrackRange) {
  brushRange.value = next;
}

function matchingLapIndex(next: TrackRange): number | null {
  if (!next) return null;
  const index = laps.value.findIndex(
    (lap) => Math.abs(lap.start - next.start) < 0.5 && Math.abs(lap.end - next.end) < 0.5
  );
  return index >= 0 ? index : null;
}

function onRange(next: TrackRange) {
  range.value = next;
  lapIndex.value = matchingLapIndex(next);
  resetZoomIfOutside();
}

function onRangeCommit(next: TrackRange) {
  emit("commit:range", next);
}

function onLapIndex(next: number | null) {
  if (next == null) {
    clearSelection();
    return;
  }
  lapIndex.value = next;
  range.value = null;
  brushRange.value = null;
  resetZoomIfOutside();
  emit("commit:range", selectedRange.value);
}

function clearSelection() {
  range.value = null;
  lapIndex.value = null;
  zoomRange.value = null;
  brushRange.value = null;
  emit("commit:range", selectedRange.value);
}

function onLapSource(next: LapSource) {
  lapSource.value = next;
  clearSelection();
}

function onAxisWidth(key: MetricSpec["key"], width: number) {
  if (axisWidths.value[key] === width) return;
  axisWidths.value = { ...axisWidths.value, [key]: width };
}

function onAxisTicks(key: MetricSpec["key"], ticks: AxisTick[]) {
  const current = xAxisTicks.value[key];
  if (
    current?.length === ticks.length &&
    current.every(
      (tick, index) => tick.label === ticks[index].label && tick.position === ticks[index].position
    )
  ) {
    return;
  }
  xAxisTicks.value = { ...xAxisTicks.value, [key]: ticks };
}

function onPlotArea(key: MetricSpec["key"], area: PlotArea) {
  const current = plotAreas.value[key];
  if (current?.left === area.left && current.right === area.right) return;
  plotAreas.value = { ...plotAreas.value, [key]: area };
}

watch(selectedRange, (next) => emit("update:range", next), { flush: "sync" });
watch(xDomain, () => {
  xAxisTicks.value = {};
});
watch(zoomRange, () => {
  xAxisTicks.value = {};
});
watch(
  () => props.hiddenCurves,
  () => {
    brushRange.value = null;
  }
);
watch(
  hasDistance,
  (ok) => {
    if (!ok && xDomain.value === "distance") xDomain.value = "time";
  },
  { immediate: true }
);
watch(
  () => props.workoutId,
  () => {
    smoothing.value = 1;
    xDomain.value = hasDistance.value ? "distance" : "time";
    clearSelection();
    lapSource.value = "detected";
    hoverT.value = null;
    axisWidths.value = {};
    plotAreas.value = {};
    xAxisTicks.value = {};
    emit("hover", null);
  }
);

defineExpose({
  expand: () => card.value?.expand(),
  collapse: () => card.value?.collapse(),
});
</script>

<template>
  <ExpandableCard
    id="card-curves"
    ref="card"
    class="compact-curves"
    title="Ride curves"
    icon="fa-solid fa-chart-line"
    data-block-key="curves"
    :hide-toggle-button="curves.length === 0"
    :initially-expanded="initiallyExpanded && curves.length > 0"
    @expanded="emit('expanded', $event)"
  >
    <template v-if="selectedRange" #title-extra>
      <RangeSelectionBadge
        metric="Ride curves"
        :start="selectedRange.start"
        :end="selectedRange.end"
        :label="selectionLabel"
        :clear-label="clearLabel"
        @clear="clearSelection"
      />
    </template>
    <template #actions>
      <div class="curve-actions">
        <div v-if="canZoomIn || zoomRange" class="zoom-controls">
          <button
            v-if="canZoomIn"
            type="button"
            class="zoom-button"
            aria-label="Zoom interval"
            title="Zoom interval"
            @click="zoomToRange"
          >
            <i class="fa-solid fa-magnifying-glass-plus" aria-hidden="true" />
          </button>
          <button
            v-if="zoomRange"
            type="button"
            class="zoom-button"
            aria-label="Reset zoom"
            title="Reset zoom"
            @click="resetZoom"
          >
            <i class="fa-solid fa-magnifying-glass-minus" aria-hidden="true" />
          </button>
        </div>
        <ChartAxisToggle
          v-model="xDomain"
          :show-heading="false"
          :distance-disabled="!hasDistance"
        />
        <div class="segmented" role="group" aria-label="Ride curves smoothing">
          <button
            v-for="seconds in [1, 5, 30] as const"
            :key="seconds"
            type="button"
            class="segmented-btn"
            :class="{ active: smoothing === seconds }"
            :aria-pressed="smoothing === seconds"
            @click="smoothing = seconds"
          >
            {{ seconds }}s
          </button>
        </div>
        <PowerUnitToggle
          v-if="hasPowerCurve"
          :per-kg="perKg"
          :weight-kg="weightKg"
          @update:per-kg="emit('update:perKg', $event)"
        />
      </div>
    </template>

    <div class="curves">
      <section v-for="row in rows" :key="row.key" class="curve" :data-curve="row.key">
        <header class="curve-header">
          <span class="curve-title">
            <i :class="row.icon" :style="{ color: `var(${row.colorToken})` }" aria-hidden="true" />
            {{ row.title }}
          </span>
          <span class="curve-value">{{ headerValue(row) }}</span>
        </header>
        <MetricChart
          compact
          :title="row.title"
          :color-token="row.colorToken"
          :fill-color-token="row.fillColorToken"
          :unit="row.unit"
          :per-kg="row.key === 'power' ? perKg : false"
          :weight-kg="weightKg"
          :xs="xs"
          :distance-xs="distanceXs"
          :ys="row.displayedYs"
          :total-duration="totalDuration"
          :range="selectedRange"
          :zoom-range="zoomRange"
          :brush-range="brushRange"
          :hover-time="hoverT"
          :y-axis-width="yAxisWidth"
          :plot-area="plotArea"
          :show-x-axis="false"
          :fill="row.key === 'alt'"
          :height="150"
          v-model:x-domain="xDomain"
          @hover="onHover"
          @update:range="onRange"
          @update:zoom-range="zoomRange = $event"
          @update:brush-range="onBrushRange"
          @commit:range="onRangeCommit"
          @axis-width="onAxisWidth(row.key, $event)"
          @x-axis-ticks="onAxisTicks(row.key, $event)"
          @plot-area="onPlotArea(row.key, $event)"
        />
      </section>
      <div v-if="rows.length" class="shared-axis" :style="sharedAxisStyle">
        <span
          v-for="tick in sharedAxisTicks"
          :key="`${tick.label}-${tick.position}`"
          :style="{ left: `${tick.position}%`, transform: tickTransform(tick.position) }"
        >
          {{ tick.label }}
        </span>
      </div>
      <p v-if="curves.length === 0" class="empty">No curve data for this activity.</p>
      <p v-else-if="!rows.length" class="empty">
        All curves are hidden. Turn one on in the left menu.
      </p>
    </div>

    <template #expandableContent>
      <section id="block-curves-analysis" class="analysis" data-block-key="curves-analysis">
        <template v-if="curves.length > 0">
          <LapAnalysisBar
            :source="lapSource"
            :selected-index="lapIndex"
            :range="range"
            :device-laps="deviceLaps"
            :detected-laps="detectedLaps"
            :total-duration="totalDuration"
            :xs="xs"
            :distance-xs="distanceXs"
            :x-domain="xDomain"
            :ys="rows[0]?.ys ?? []"
            :unit="rows[0]?.unit ?? ''"
            metric="Ride curves"
            :show-stats="false"
            :axis-inset="plotArea"
            @update:source="onLapSource"
            @update:selected-index="onLapIndex"
          />
          <div v-if="rows.length" class="summary-scroll">
            <table class="summary">
              <caption>
                {{
                  statsCaption
                }}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Curve</th>
                  <th scope="col">Min</th>
                  <th scope="col">Max</th>
                  <th scope="col">Mean</th>
                  <th scope="col">Median</th>
                  <th scope="col">Std</th>
                  <th scope="col">NP</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in rows" :key="row.key" :data-summary-curve="row.key">
                  <th scope="row">
                    <i
                      :class="row.icon"
                      :style="{ color: `var(${row.colorToken})` }"
                      aria-hidden="true"
                    />
                    {{ row.title }}
                  </th>
                  <td>{{ formatValue(row, row.stats.min) }}</td>
                  <td>{{ formatValue(row, row.stats.max) }}</td>
                  <td>{{ formatValue(row, row.stats.mean) }}</td>
                  <td>{{ formatValue(row, row.stats.median) }}</td>
                  <td>{{ formatValue(row, row.stats.std, 1) }}</td>
                  <td>{{ formatValue(row, normalizedPower(row)) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>
    </template>
  </ExpandableCard>
</template>

<style scoped>
.compact-curves {
  .curve-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--numbers-8);
  }

  .zoom-controls {
    display: inline-flex;
    min-height: var(--numbers-24);
    flex-shrink: 0;
    align-items: center;
    padding-right: var(--numbers-12);
    border-right: var(--stroke-width-md) solid var(--border-primary);
    gap: var(--numbers-4);
  }

  .zoom-button {
    display: grid;
    width: var(--numbers-24);
    height: var(--numbers-24);
    padding: 0;
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-tertiary);
    line-height: var(--line-height-none);
    place-items: center;
  }

  .zoom-button:hover {
    background: var(--background-hover);
    color: var(--content-brand);
  }

  .zoom-button:focus-visible {
    outline: var(--stroke-width-lg) solid var(--border-focus);
    outline-offset: var(--numbers-2);
  }

  .curves,
  .analysis {
    display: flex;
    min-width: 0;
    flex-direction: column;
  }

  .curve {
    min-width: 0;
    padding: var(--numbers-8) 0;
  }

  .curve + .curve {
    border-top: var(--stroke-width-md) solid var(--border-primary);
  }

  .shared-axis {
    position: relative;
    height: var(--numbers-20);
    margin-top: var(--numbers-4);
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    font-variant-numeric: tabular-nums;
  }

  .shared-axis span {
    position: absolute;
    white-space: nowrap;
  }

  .curve-header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--numbers-8) var(--numbers-4);
    gap: var(--numbers-8);
  }

  .curve-title {
    display: inline-flex;
    align-items: center;
    font-weight: var(--font-weight-semibold);
    gap: var(--numbers-6);
  }

  .curve-value {
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    font-variant-numeric: tabular-nums;
  }

  .analysis {
    gap: var(--numbers-16);
    scroll-margin-top: var(--numbers-16);
  }

  .summary-scroll {
    overflow-x: auto;
  }

  .summary {
    width: 100%;
    border-collapse: collapse;
    font-size: var(--text-size-caption);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .summary caption {
    padding-bottom: var(--numbers-6);
    color: var(--content-tertiary);
    font-weight: var(--font-weight-medium);
    text-align: left;
  }

  .summary th,
  .summary td {
    padding: var(--numbers-6) var(--numbers-8);
    border-bottom: var(--stroke-width-md) solid var(--border-muted);
    text-align: right;
  }

  .summary thead th {
    color: var(--content-tertiary);
    font-size: var(--text-size-table-heading);
    letter-spacing: var(--tracking-badge);
    text-transform: uppercase;
  }

  .summary tbody th {
    font-weight: var(--font-weight-medium);
  }

  .summary tbody th i {
    display: inline-block;
    width: var(--numbers-16);
  }

  .summary th:first-child {
    text-align: left;
  }

  .empty {
    padding: var(--numbers-32) var(--numbers-16);
    margin: 0;
    color: var(--content-tertiary);
    text-align: center;
  }
}
</style>
