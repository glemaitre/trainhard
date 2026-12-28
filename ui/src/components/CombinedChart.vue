<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type Chart as ChartType,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  type Plugin,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useChartRangeDrag } from "../composables/useChartRangeDrag";
import { useTheme } from "../composables/useTheme";
import type { TrackPoint } from "../lib/api";
import { METRIC_SPECS, fmtChartDistance, fmtChartTime, type MetricSpec } from "../lib/metrics";
import { readThemeToken } from "../lib/theme";
import { interpolateAt, prepareTrackSeries } from "../lib/track";
import ChartAxisToggle, { type ChartXDomain } from "./ChartAxisToggle.vue";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import ChartSeriesToggle, { type ChartSeriesToggleItem } from "./ChartSeriesToggle.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip, Filler);

const props = withDefaults(
  defineProps<{
    points: TrackPoint[];
    availableMetrics: string[];
    defaultSelectedMetrics?: string[];
    selectable?: boolean;
    range?: { start: number; end: number } | null;
    totalDuration?: number;
  }>(),
  {
    defaultSelectedMetrics: () => METRIC_SPECS.map((spec) => spec.key),
    selectable: false,
    range: null,
    totalDuration: 0,
  }
);

const emit = defineEmits<{
  hover: [t: number | null];
  "update:range": [value: { start: number; end: number }];
}>();

const xDomain = ref<ChartXDomain>("distance");

const { resolved } = useTheme();
const {
  dragging,
  brushRange,
  brushing,
  gestureActive,
  displayRange,
  startDrag,
  startBrush,
  cancel,
} = useChartRangeDrag({
  overlay: () => overlay.value,
  selectable: () => props.selectable,
  axisSpan: () => axisSpan.value,
  bounds: () => ({ start: 0, end: duration.value }),
  effectiveRange: () => effectiveRange.value,
  timeAtRatio: (ratio) => timeAtPlotX(ratio * axisSpan.value),
  moveCursor: (which, time) => moveCursor(which, time),
  commitRange: (range) => emit("update:range", range),
  onBrushActivate: () => emit("hover", null),
});

const selectedMetrics = ref<string[]>([...props.defaultSelectedMetrics]);
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);
const root = ref<HTMLDivElement | null>(null);
const chartLeftPx = ref(0);
const chartRightInsetPx = ref(0);
const chartTopPx = ref(0);
const chartBottomInsetPx = ref(0);
const overlay = ref<HTMLDivElement | null>(null);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    grid: readThemeToken("--data-grid"),
    gridSubtle: readThemeToken("--data-grid-subtle"),
    axis: readThemeToken("--content-secondary"),
  };
});

const availableSpecs = computed<MetricSpec[]>(() =>
  METRIC_SPECS.filter((m) => props.availableMetrics.includes(m.key))
);

const visibleSpecs = computed(() =>
  availableSpecs.value.filter((spec) => selectedMetrics.value.includes(spec.key))
);

const seriesItems = computed<ChartSeriesToggleItem[]>(() =>
  availableSpecs.value.map((spec) => ({
    value: spec.key,
    label: `${spec.label} (${spec.unit})`,
    color: `var(${spec.colorToken})`,
  }))
);

const series = computed(() => prepareTrackSeries(props.points));
const hasDistance = computed(() => series.value.hasDistance);
const plottingDistance = computed(() => xDomain.value === "distance" && hasDistance.value);
const duration = computed(() => {
  if (props.totalDuration) return props.totalDuration;
  const times = series.value.times;
  for (let i = times.length - 1; i >= 0; i--) {
    if (times[i] > 0) return times[i];
  }
  return 0;
});
const totalDistance = computed(() =>
  hasDistance.value ? (series.value.distances.at(-1) ?? 0) : 0
);
const axisSpan = computed(() => (plottingDistance.value ? totalDistance.value : duration.value));
const effectiveRange = computed(() => props.range ?? { start: 0, end: duration.value });
const brushReadoutLeft = computed(() => {
  if (!brushRange.value) return 50;
  const start = pct(brushRange.value.start);
  const end = pct(brushRange.value.end);
  return Math.max(12, Math.min(88, (start + end) / 2));
});

function plotXAtTime(t: number): number {
  if (!plottingDistance.value) return t;
  return interpolateAt(series.value.times, series.value.distances, t) ?? 0;
}

function timeAtPlotX(x: number): number {
  if (!plottingDistance.value) return x;
  return interpolateAt(series.value.distances, series.value.times, x) ?? 0;
}

function samplePlotX(index: number): number {
  return plottingDistance.value ? series.value.distances[index] : series.value.times[index];
}

function formatAxis(value: number | string): string {
  return plottingDistance.value ? fmtChartDistance(value) : fmtChartTime(value);
}

const chartData = computed(() => {
  // Metric series are CSS tokens, so depend on the resolved theme too.
  void resolved.value;
  return {
    datasets: visibleSpecs.value.map((spec) => ({
      label: `${spec.label} (${spec.unit})`,
      data: series.value.times.map((_, i) => ({
        x: samplePlotX(i),
        y: series.value[spec.key][i],
      })),
      borderColor: readThemeToken(spec.colorToken),
      backgroundColor: "transparent",
      yAxisID: `y_${spec.key}`,
      pointRadius: 0,
      borderWidth: 1.4,
      tension: 0.2,
      spanGaps: true,
    })),
  };
});

const options = computed<ChartOptions<"line">>(() => {
  const scales: Record<string, any> = {
    x: {
      type: "linear" as const,
      bounds: "data" as const,
      title: {
        display: true,
        text: plottingDistance.value ? "Distance" : "Time",
        color: chartTheme.value.axis,
      },
      grid: { color: chartTheme.value.gridSubtle },
      ticks: {
        color: chartTheme.value.axis,
        callback: (v: number | string) => formatAxis(v),
        maxTicksLimit: 10,
      },
    },
  };
  visibleSpecs.value.forEach((spec, i) => {
    scales[`y_${spec.key}`] = {
      type: "linear",
      position: i % 2 === 0 ? "left" : "right",
      display: "auto",
      grid: { display: i === 0, color: chartTheme.value.grid },
      title: { display: true, text: spec.label, color: chartTheme.value.axis },
      ticks: { color: readThemeToken(spec.colorToken) },
    };
  });
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false as const,
    interaction: { mode: "index" as const, intersect: false },
    layout: { padding: { top: selectorBarHeight.value } },
    onHover: (_event: unknown, elements: { index: number }[]) => {
      if (gestureActive.value || elements.length === 0) return;
      const t = props.points[elements[0].index]?.t;
      if (typeof t === "number") emit("hover", t);
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        enabled: !(brushing.value || dragging.value !== null),
        callbacks: {
          title: (items: TooltipItem<"line">[]) => formatAxis(items[0].parsed.x ?? 0),
        },
      },
    },
    scales,
  };
});

const captureLayout: Plugin<"line"> = {
  id: "capture-combined-chart-layout",
  afterLayout(chart: ChartType<"line">) {
    const area = chart.chartArea;
    chartLeftPx.value = area.left;
    chartRightInsetPx.value = chart.width - area.right;
    chartTopPx.value = area.top;
    chartBottomInsetPx.value = chart.height - area.bottom;
  },
};
const chartPlugins = [captureLayout];

function pct(time: number): number {
  if (axisSpan.value <= 0) return 0;
  return Math.max(0, Math.min(100, (plotXAtTime(time) / axisSpan.value) * 100));
}

function moveCursor(which: "start" | "end", time: number) {
  const current = effectiveRange.value;
  const minSpan = Math.max(1, duration.value * 0.005);
  if (which === "start") {
    emit("update:range", {
      start: Math.max(0, Math.min(time, current.end - minSpan)),
      end: current.end,
    });
  } else {
    emit("update:range", {
      start: current.start,
      end: Math.min(duration.value, Math.max(time, current.start + minSpan)),
    });
  }
}

function onCursorKey(which: "start" | "end", event: KeyboardEvent) {
  const current = effectiveRange.value[which];
  const step = Math.max(1, duration.value * 0.005);
  let next: number | null = null;
  if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = current - step;
  else if (event.key === "ArrowRight" || event.key === "ArrowUp") next = current + step;
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = duration.value;
  if (next == null) return;
  event.preventDefault();
  moveCursor(which, next);
}

watch([duration, axisSpan], () => cancel());
watch(
  hasDistance,
  (ok) => {
    if (!ok && xDomain.value === "distance") xDomain.value = "time";
  },
  { immediate: true }
);
</script>

<template>
  <div ref="root" class="combined-chart" @mouseleave="emit('hover', null)">
    <ChartSelectorBar @height="onSelectorBarHeight">
      <ChartLegendSelect title="Measurements">
        <ChartAxisToggle v-model="xDomain" :distance-disabled="!hasDistance" />
        <ChartSeriesToggle v-model="selectedMetrics" :items="seriesItems" />
      </ChartLegendSelect>
    </ChartSelectorBar>
    <div
      class="chart-wrap"
      :class="{ selectable: selectable && axisSpan > 0, brushing }"
      @pointerdown="startBrush"
      @mousedown="startBrush"
    >
      <Line :data="chartData" :options="options" :plugins="chartPlugins" />
      <div
        v-if="selectable"
        ref="overlay"
        class="x-cursors"
        :style="{
          left: `${chartLeftPx}px`,
          right: `${chartRightInsetPx}px`,
          top: `${chartTopPx}px`,
          bottom: `${chartBottomInsetPx}px`,
        }"
      >
        <div
          class="selection"
          :class="{ brushing }"
          :style="{
            left: `${pct(displayRange.start)}%`,
            width: `${pct(displayRange.end) - pct(displayRange.start)}%`,
          }"
        />
        <div v-if="brushRange" class="brush-readout" :style="{ left: `${brushReadoutLeft}%` }">
          {{ formatAxis(plotXAtTime(brushRange.start)) }} –
          {{ formatAxis(plotXAtTime(brushRange.end)) }}
        </div>
        <div
          v-for="which in ['start', 'end'] as const"
          :key="which"
          class="x-cursor"
          :class="{
            active: dragging === which || brushing,
            'at-start': displayRange[which] <= 0.5,
            'at-end': displayRange[which] >= duration - 0.5,
          }"
          :style="{ left: `${pct(displayRange[which])}%` }"
          role="slider"
          tabindex="0"
          :aria-label="`${which === 'start' ? 'Minimum' : 'Maximum'} elapsed time`"
          :aria-valuemin="0"
          :aria-valuemax="duration"
          :aria-valuenow="displayRange[which]"
          :aria-valuetext="fmtChartTime(displayRange[which])"
          @pointerdown="startDrag(which, $event)"
          @mousedown="startDrag(which, $event)"
          @keydown="onCursorKey(which, $event)"
        >
          <span class="guide" />
          <span class="handle">
            <span v-for="offset in 3" :key="offset" class="grip" />
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.combined-chart {
  position: relative;
  display: flex;
  overflow: hidden;
  height: var(--chart-height, 240px);
  box-sizing: border-box;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);

  & .chart-wrap {
    position: relative;
    min-height: 0;
    flex: 1 1 auto;
  }

  & .chart-wrap.selectable {
    cursor: crosshair;
    touch-action: pan-y;
  }

  & .chart-wrap.brushing {
    cursor: col-resize;
    user-select: none;
  }

  & .selection {
    position: absolute;
    top: 0;
    bottom: 0;
    background: var(--data-brand-fill-soft);
    pointer-events: none;
  }

  & .selection.brushing {
    border-top: var(--stroke-width-lg) solid var(--border-focus);
  }

  & .brush-readout {
    position: absolute;
    z-index: 1;
    top: var(--numbers-4);
    padding: var(--numbers-4) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-card);
    color: var(--content-primary);
    font-size: var(--text-size-caption);
    line-height: var(--line-height-snug);
    pointer-events: none;
    transform: translateX(-50%);
    white-space: nowrap;
  }
}

.x-cursors {
  position: absolute;
  pointer-events: none;
}

.x-cursor {
  position: absolute;
  top: 0;
  bottom: 0;
  width: var(--numbers-14);
  cursor: grab;
  pointer-events: auto;
  touch-action: none;
  transform: translateX(-50%);
}

.x-cursor:active {
  cursor: grabbing;
}

.guide {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  width: var(--numbers-1);
  background: var(--content-warning);
  transform: translateX(-50%);
}

.handle {
  position: absolute;
  top: 50%;
  left: 50%;
  display: flex;
  width: var(--numbers-12);
  height: var(--numbers-36);
  box-sizing: border-box;
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-md) solid var(--content-secondary);
  border-radius: var(--numbers-2);
  background: var(--background-tertiary);
  gap: var(--numbers-2);
  transform: translate(-50%, -50%);
}

.grip {
  width: var(--numbers-1);
  height: var(--numbers-6);
  background: var(--content-warning);
}

.x-cursor:hover .handle,
.x-cursor.active .handle,
.x-cursor:focus-visible .handle {
  border-width: var(--stroke-width-lg);
  border-color: var(--border-focus);
}

.x-cursor:focus-visible {
  outline: none;
}

.x-cursor.at-start .handle {
  transform: translate(0, -50%);
}

.x-cursor.at-end .handle {
  transform: translate(-100%, -50%);
}

.combined-chart .chart-wrap.brushing .x-cursor {
  pointer-events: none;
}
</style>
