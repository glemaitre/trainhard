<script setup lang="ts">
import { computed } from "vue";
import type { TrackBounds, TrackPoint } from "../lib/api";
import type { ThemeToken } from "../lib/theme";
import MetricRangeSelector, { type RangeAxis } from "./MetricRangeSelector.vue";
import RouteMap from "./RouteMap.vue";

const props = defineProps<{
  sectionId?: string;
  points: TrackPoint[];
  bounds: TrackBounds | null;
  hasGps: boolean;
  loading: boolean;
  totalDuration: number;
  elevation: (number | null)[];
  metricUnit: string;
  metricValues: (number | null)[];
  colorToken: ThemeToken;
  fillColorToken: ThemeToken;
  range: { start: number; end: number } | null;
  axis: RangeAxis;
  cursorPoint?: TrackPoint | null;
}>();

const emit = defineEmits<{
  "update:range": [value: { start: number; end: number } | null];
  "update:axis": [value: RangeAxis];
  hover: [t: number | null];
}>();

const times = computed(() => props.points.map((point) => point.t ?? 0));
const distancesM = computed(() => props.points.map((point) => point.d));
const selectedValues = computed(() =>
  props.metricValues.filter((value, index) => {
    if (value == null) return false;
    const range = props.range;
    const time = props.points[index]?.t;
    return !range || (time != null && time >= range.start && time <= range.end);
  })
);
const stats = computed(() => {
  const values = selectedValues.value as number[];
  if (values.length === 0) return { avg: null, min: null, max: null };
  return {
    avg: values.reduce((sum, value) => sum + value, 0) / values.length,
    min: Math.min(...values),
    max: Math.max(...values),
  };
});

function format(value: number | null): string {
  return value == null ? "—" : `${value.toFixed(1)} ${props.metricUnit}`;
}
</script>

<template>
  <section :id="sectionId" class="range-section">
    <h2>Range selection</h2>
    <div class="workout-metric-details">
      <div class="analysis">
        <MetricRangeSelector
          v-if="totalDuration > 0 && elevation.some((value) => value != null)"
          :color-token="colorToken"
          :fill-color-token="fillColorToken"
          :times="times"
          :distances-m="distancesM"
          :elevation="elevation"
          :total-duration="totalDuration"
          :axis="axis"
          :range="range"
          @update:axis="emit('update:axis', $event)"
          @update:range="emit('update:range', $event)"
          @hover="emit('hover', $event)"
        />
        <p v-else class="empty">No elevation data for this activity.</p>

        <table class="selection-stats">
          <thead>
            <tr>
              <th>Average</th>
              <th>Minimum</th>
              <th>Maximum</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{{ format(stats.avg) }}</td>
              <td>{{ format(stats.min) }}</td>
              <td>{{ format(stats.max) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="map-block">
        <RouteMap
          v-if="hasGps"
          :points="points"
          :bounds="bounds"
          :cursor-point="cursorPoint"
          :selected-range="range"
        />
        <p v-else-if="loading" class="map-state">Loading map…</p>
        <p v-else class="map-state">No GPS data for this activity.</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.range-section {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  scroll-margin-top: 1rem;
}

.range-section h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.workout-metric-details {
  display: grid;
  align-items: stretch;
  gap: 1rem;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.analysis {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1rem;
}

.map-block {
  overflow: hidden;
  min-height: 300px;
  border: 1px solid var(--border-muted);
  border-radius: var(--radius-md);
}

.map-block :deep(.route-map) {
  height: 100%;
  min-height: 300px;
  border: none;
  border-radius: 0;
}

.map-state,
.empty {
  display: flex;
  height: 100%;
  min-height: 180px;
  align-items: center;
  justify-content: center;
  margin: 0;
  background: var(--background-tertiary);
  color: var(--content-tertiary);
}

.selection-stats {
  overflow: hidden;
  width: 100%;
  box-sizing: border-box;
  padding: 0.85rem 1rem 0.9rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  border-collapse: separate;
  border-spacing: 0;
  font-variant-numeric: tabular-nums;
}

.selection-stats th,
.selection-stats td {
  width: 33.333%;
  padding: 0.35rem 0.5rem;
  border: none;
  color: var(--content-primary);
  text-align: center;
}

.selection-stats th {
  color: var(--content-tertiary);
  font-size: var(--text-size-micro);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

@media (width <= 860px) {
  .workout-metric-details {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
