<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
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
import { useTheme } from "../composables/useTheme";
import { fmtKm } from "../lib/format";
import { fmtChartTime } from "../lib/metrics";
import { readThemeNumber, readThemeToken, type ThemeToken } from "../lib/theme";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip, Filler);

export type RangeAxis = "time" | "distance";

const props = defineProps<{
  colorToken: ThemeToken;
  fillColorToken: ThemeToken;
  times: number[];
  distancesM: (number | null)[];
  elevation: (number | null)[];
  totalDuration: number;
  axis: RangeAxis;
  range: { start: number; end: number } | null;
}>();

const emit = defineEmits<{
  "update:range": [value: { start: number; end: number } | null];
  "update:axis": [value: RangeAxis];
  hover: [t: number | null];
}>();

const { resolved } = useTheme();

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);
const chartLeftPx = ref(0);
const chartRightInsetPx = ref(0);
const overlayRef = ref<HTMLDivElement | null>(null);
type DragKind = "start" | "end";
const dragging = ref<DragKind | null>(null);
let pendingEvent: MouseEvent | null = null;
let rafId: number | null = null;

const hasDistance = computed(() => props.distancesM.some((d) => d != null && d > 0));
const totalDistanceM = computed(() => {
  for (let i = props.distancesM.length - 1; i >= 0; i--) {
    const d = props.distancesM[i];
    if (d != null) return d;
  }
  return 0;
});
const domainMax = computed(() =>
  props.axis === "distance" ? totalDistanceM.value / 1000 : props.totalDuration
);
const axisTitle = computed(() => (props.axis === "distance" ? "Distance (km)" : "Time"));

const chartTheme = computed(() => {
  void resolved.value;
  return {
    line: readThemeToken(props.colorToken),
    fill: readThemeToken(props.fillColorToken),
    grid: readThemeToken("--data-grid"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
  };
});

const chartXs = computed(() =>
  props.times.map((time, index) => domainAtTime(time, props.distancesM[index]))
);

const chartData = computed(() => ({
  datasets: [
    {
      label: "Elevation",
      data: chartXs.value.map((x, index) => ({ x, y: props.elevation[index] })),
      borderColor: chartTheme.value.line,
      backgroundColor: chartTheme.value.fill,
      fill: true,
      pointRadius: 0,
      borderWidth: 1.4,
      tension: 0.25,
      spanGaps: true,
    },
  ],
}));

const captureLayout: Plugin<"line"> = {
  id: "capture-elevation-range-layout",
  afterLayout(chart: ChartType<"line">) {
    const area = chart.chartArea;
    chartLeftPx.value = area.left;
    chartRightInsetPx.value = chart.width - area.right;
  },
};
const chartPlugins = [captureLayout];

const options = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "index", intersect: false },
  layout: { padding: { left: 0, right: 0, top: selectorBarHeight.value, bottom: 0 } },
  onHover: (_event, elements) => {
    if (elements.length === 0) return;
    const t = props.times[elements[0].index];
    if (typeof t === "number") emit("hover", t);
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => formatDomain(items[0].parsed.x ?? 0),
        label: (context: TooltipItem<"line">) =>
          context.parsed.y == null
            ? "Elevation: —"
            : `Elevation: ${(context.parsed.y as number).toFixed(0)} m`,
      },
    },
  },
  scales: {
    x: {
      type: "linear",
      bounds: "data",
      display: true,
      title: { display: true, text: axisTitle.value },
      grid: { color: chartTheme.value.grid },
      ticks: {
        font: { size: chartTheme.value.fontTick },
        maxTicksLimit: 8,
        callback: (value) => formatDomain(Number(value)),
      },
    },
    y: {
      display: true,
      title: { display: true, text: "Elevation (m)" },
      grid: { color: chartTheme.value.grid },
      ticks: {
        font: { size: chartTheme.value.fontTick },
        maxTicksLimit: 5,
        callback: (value) => `${Math.round(Number(value))}`,
      },
    },
  },
}));

const effectiveRange = computed(() => props.range ?? { start: 0, end: props.totalDuration });
const rangeLabels = computed(() => {
  const { start, end } = effectiveRange.value;
  return {
    start: formatDomain(domainAtTime(start, distanceAtTime(start))),
    end: formatDomain(domainAtTime(end, distanceAtTime(end))),
  };
});

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

function clamp(value: number, lower: number, upper: number): number {
  return Math.max(lower, Math.min(upper, value));
}

function domainAtTime(time: number, distanceM: number | null | undefined): number {
  if (props.axis === "time") return time;
  if (distanceM != null) return distanceM / 1000;
  return interpolateDomain(time);
}

function interpolateDomain(time: number): number {
  if (props.times.length === 0) return 0;
  if (time <= props.times[0]) return (props.distancesM[0] ?? 0) / 1000;
  const last = props.times.length - 1;
  if (time >= props.times[last]) return (props.distancesM[last] ?? totalDistanceM.value) / 1000;
  for (let i = 1; i < props.times.length; i++) {
    const right = props.times[i];
    if (time > right) continue;
    const left = props.times[i - 1];
    const leftD = props.distancesM[i - 1] ?? 0;
    const rightD = props.distancesM[i] ?? leftD;
    const span = right - left || 1;
    return (leftD + ((rightD - leftD) * (time - left)) / span) / 1000;
  }
  return totalDistanceM.value / 1000;
}

function timeAtDomain(domain: number): number {
  if (props.axis === "time") return domain;
  const targetM = domain * 1000;
  if (props.distancesM.length === 0) return 0;
  const first = props.distancesM[0] ?? 0;
  if (targetM <= first) return props.times[0] ?? 0;
  const last = props.distancesM.length - 1;
  const lastD = props.distancesM[last] ?? first;
  if (targetM >= lastD) return props.times[last] ?? props.totalDuration;
  for (let i = 1; i < props.distancesM.length; i++) {
    const rightD = props.distancesM[i];
    if (rightD == null || targetM > rightD) continue;
    const leftD = props.distancesM[i - 1] ?? 0;
    const span = rightD - leftD || 1;
    const leftT = props.times[i - 1] ?? 0;
    const rightT = props.times[i] ?? leftT;
    return leftT + ((rightT - leftT) * (targetM - leftD)) / span;
  }
  return props.totalDuration;
}

function formatDomain(value: number): string {
  return props.axis === "distance"
    ? fmtKm(value * 1000, 1).replace(" km", "")
    : fmtChartTime(value);
}

function pct(time: number): number {
  if (domainMax.value <= 0) return 0;
  return clamp((domainAtTime(time, distanceAtTime(time)) / domainMax.value) * 100, 0, 100);
}

function distanceAtTime(time: number): number | null {
  if (props.times.length === 0) return null;
  for (let i = 0; i < props.times.length; i++) {
    if (props.times[i] >= time) return props.distancesM[i];
  }
  return props.distancesM[props.distancesM.length - 1] ?? null;
}

function startDrag(which: DragKind, event: MouseEvent) {
  event.preventDefault();
  event.stopPropagation();
  dragging.value = which;
  window.addEventListener("mousemove", onDrag);
  window.addEventListener("mouseup", endDrag);
}

function onDrag(event: MouseEvent) {
  pendingEvent = event;
  if (rafId == null) rafId = requestAnimationFrame(processDrag);
}

function processDrag() {
  rafId = null;
  const event = pendingEvent;
  pendingEvent = null;
  if (!event || !overlayRef.value || !dragging.value) return;
  const rect = overlayRef.value.getBoundingClientRect();
  if (rect.width <= 0 || domainMax.value <= 0) return;
  const domain = (clamp(event.clientX - rect.left, 0, rect.width) / rect.width) * domainMax.value;
  const time = timeAtDomain(domain);
  const current = effectiveRange.value;
  const minSpan = Math.max(1, props.totalDuration * 0.005);
  const next =
    dragging.value === "start"
      ? { start: clamp(time, 0, current.end - minSpan), end: current.end }
      : {
          start: current.start,
          end: clamp(time, current.start + minSpan, props.totalDuration),
        };
  emit("update:range", next.start <= 0.5 && next.end >= props.totalDuration - 0.5 ? null : next);
}

function endDrag() {
  dragging.value = null;
  pendingEvent = null;
  if (rafId != null) {
    cancelAnimationFrame(rafId);
    rafId = null;
  }
  window.removeEventListener("mousemove", onDrag);
  window.removeEventListener("mouseup", endDrag);
}

function setAxis(next: RangeAxis, close: () => void) {
  emit("update:axis", next);
  close();
}

onBeforeUnmount(endDrag);
</script>

<template>
  <div class="metric-range-selector">
    <ChartSelectorBar @height="onSelectorBarHeight">
      <ChartLegendSelect title="Data selector" :range="rangeLabels">
        <template #info>
          <button type="button" class="legend-info-btn" aria-label="Selection help">
            <i class="fa-solid fa-circle-info" aria-hidden="true" />
          </button>
          <span class="legend-tooltip" role="tooltip">
            Drag the handles to analyse a portion of this activity.
          </span>
        </template>
        <template #default="{ close }">
          <div class="axis-menu">
            <button
              type="button"
              class="axis-option"
              :class="{ selected: axis === 'time' }"
              role="menuitemradio"
              :aria-checked="axis === 'time'"
              @click="setAxis('time', close)"
            >
              Elapsed time
            </button>
            <button
              v-if="hasDistance"
              type="button"
              class="axis-option"
              :class="{ selected: axis === 'distance' }"
              role="menuitemradio"
              :aria-checked="axis === 'distance'"
              @click="setAxis('distance', close)"
            >
              Distance
            </button>
          </div>
        </template>
      </ChartLegendSelect>
    </ChartSelectorBar>

    <div class="plot" @mouseleave="emit('hover', null)">
      <Line :data="chartData" :options="options" :plugins="chartPlugins" />
      <div
        ref="overlayRef"
        class="brush-overlay"
        :style="{ left: chartLeftPx + 'px', right: chartRightInsetPx + 'px' }"
        aria-hidden="true"
      >
        <div
          v-if="effectiveRange.start > 0"
          class="dim"
          :style="{ left: 0, width: pct(effectiveRange.start) + '%' }"
        />
        <div
          v-if="effectiveRange.end < totalDuration"
          class="dim"
          :style="{
            left: pct(effectiveRange.end) + '%',
            width: 100 - pct(effectiveRange.end) + '%',
          }"
        />
        <div
          class="handle"
          :class="{ active: dragging === 'start' }"
          :style="{ left: pct(effectiveRange.start) + '%' }"
          @mousedown="startDrag('start', $event)"
        >
          <div class="grip" />
        </div>
        <div
          class="handle"
          :class="{ active: dragging === 'end' }"
          :style="{ left: pct(effectiveRange.end) + '%' }"
          @mousedown="startDrag('end', $event)"
        >
          <div class="grip" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Same framing as the other plots, so the corner bar has a border to sit on. */
.metric-range-selector {
  position: relative;
  display: flex;
  overflow: hidden;
  box-sizing: border-box;
  flex-direction: column;
  padding: 0.85rem 1rem 0.9rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  user-select: none;
}

.plot {
  position: relative;
  height: 180px;
}

.brush-overlay {
  position: absolute;
  inset: 0;
  pointer-events: none;
}

.dim {
  position: absolute;
  top: 0;
  bottom: 0;
  background: var(--brush-dim);
  pointer-events: none;
}

.handle {
  position: absolute;
  top: -2px;
  bottom: -2px;
  display: flex;
  width: 12px;
  justify-content: center;
  cursor: ew-resize;
  pointer-events: auto;
  transform: translateX(-50%);
}

.grip {
  width: 2px;
  border-radius: 1px;
  background: var(--content-primary);
  box-shadow: 0 0 0 1px var(--brush-grip-ring);
}

.handle:hover .grip,
.handle.active .grip {
  background: var(--color-brand);
}

.axis-menu {
  display: flex;
  min-width: 8rem;
  flex-direction: column;
  padding: 0.25rem;
}

.axis-option {
  display: flex;
  min-height: 2.25rem;
  align-items: center;
  padding: 0.4rem 0.8rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  text-align: left;
}

.axis-option:hover,
.axis-option.selected {
  background: var(--background-hover);
  color: var(--color-brand);
}
</style>
