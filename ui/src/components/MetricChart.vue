<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type Chart as ChartType,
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
import { useChartRangeDrag, type ChartRange } from "../composables/useChartRangeDrag";
import { useTheme } from "../composables/useTheme";
import { fmtPower, hasPositiveWeight, scalePower } from "../lib/format";
import { fmtChartDistance, fmtChartTime } from "../lib/metrics";
import { readThemeToken, type ThemeToken } from "../lib/theme";
import { forwardFill, interpolateAt } from "../lib/track";
import ChartAxisToggle, { type ChartXDomain } from "./ChartAxisToggle.vue";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import { CHART_SELECTOR_BAR_GAP, CHART_SELECTOR_BAR_PADDING } from "./ChartSelectorBar.vue";
import ChartSelectorBar from "./ChartSelectorBar.vue";
import ChartSeriesToggle, { type ChartSeriesToggleItem } from "./ChartSeriesToggle.vue";
import FloatingTooltip from "./FloatingTooltip.vue";

type MetricSmoothing = 1 | 5 | 30;
type MetricPoint = { x: number; y: number | null };

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip, Filler);

const props = withDefaults(
  defineProps<{
    title: string;
    /** Optional note behind an info glyph next to the legend title. */
    hint?: string;
    colorToken: ThemeToken;
    fillColorToken: ThemeToken;
    unit?: string;
    perKg?: boolean;
    weightKg?: number | null;
    xs: number[];
    /** Cumulative metres, aligned with `xs`. Overlay and range stay in seconds. */
    distanceXs?: (number | null)[];
    ys: (number | null)[];
    totalDuration: number;
    range: { start: number; end: number } | null;
    /** Hide interval cursors when the chart is informational only. */
    selectable?: boolean;
    /** Render as one row in a stacked compact curve card. */
    compact?: boolean;
    showXAxis?: boolean;
    /** Shared hover time drawn as a cursor on every compact curve. */
    hoverTime?: number | null;
    /** Shared y-axis width that aligns stacked plot areas. */
    yAxisWidth?: number;
    /** Shared plot bounds measured by the stacked parent. */
    plotArea?: { left: number; right: number } | null;
    /** Controlled viewport shared by stacked charts; local zoom is used when absent. */
    zoomRange?: ChartRange | null;
    /** Controlled brush preview shared by stacked charts; local preview is used when absent. */
    brushRange?: ChartRange | null;
    /** Show a rolling-average selector when the parent smooths `ys`. */
    smoothing?: MetricSmoothing;
    fill?: boolean;
    height?: number;
    overlayXs?: number[];
    overlayYs?: (number | null)[];
    overlayLabel?: string;
    overlayScore?: number | null;
    overlayColorToken?: ThemeToken;
  }>(),
  {
    fill: false,
    height: 160,
    selectable: true,
    compact: false,
    showXAxis: true,
    hoverTime: null,
    plotArea: null,
    unit: "",
    perKg: false,
    weightKg: null,
    overlayLabel: "Block layout",
    overlayColorToken: "--content-primary",
  }
);

const emit = defineEmits<{
  hover: [t: number | null];
  "update:range": [value: { start: number; end: number } | null];
  "update:smoothing": [value: MetricSmoothing];
  "commit:range": [value: { start: number; end: number } | null];
  "update:zoomRange": [value: ChartRange | null];
  "update:brushRange": [value: ChartRange | null];
  /** Plot-area insets in px, measured from this component's own box. */
  "plot-area": [insets: { left: number; right: number }];
  "axis-width": [width: number];
  "x-axis-ticks": [ticks: { label: string; position: number }[]];
}>();

const xDomain = defineModel<ChartXDomain>("xDomain", { default: "distance" });

const { resolved } = useTheme();
const {
  dragging,
  brushRange: localBrushRange,
  brushing: localBrushing,
  gestureActive,
  displayRange: localDisplayRange,
  startDrag,
  startBrush,
  cancel,
} = useChartRangeDrag({
  overlay: () => overlay.value,
  selectable: () => props.selectable,
  axisSpan: () => axisSpan.value,
  bounds: () => viewBounds.value,
  effectiveRange: () => effectiveRange.value,
  timeAtRatio: (ratio) => timeAtPlotX(plotXAtTime(viewBounds.value.start) + ratio * axisSpan.value),
  moveCursor: (which, time) => moveCursor(which, time),
  commitRange: (range) => emitRange(range.start, range.end),
  onBrushActivate: () => emit("hover", null),
});

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);
const root = ref<HTMLDivElement | null>(null);
const chartLeftPx = ref(0);
const chartRightInsetPx = ref(0);
const chartTopPx = ref(0);
const chartBottomInsetPx = ref(0);
const chartChromeLeftPx = ref(0);
const chartChromeRightPx = ref(0);
const overlay = ref<HTMLDivElement | null>(null);
let draggedRange: { start: number; end: number } | null | undefined;
const visibleSeries = ref(["measured", "planned"]);
const localZoomRange = ref<ChartRange | null>(null);
const zoomRange = computed(() =>
  props.zoomRange !== undefined ? props.zoomRange : localZoomRange.value
);

watch(
  dragging,
  (active, previous) => {
    if (active) {
      draggedRange = undefined;
      return;
    }
    if (!props.compact || !previous || draggedRange === undefined) return;
    const committed = draggedRange;
    draggedRange = undefined;
    emit("commit:range", committed);
  },
  { flush: "sync" }
);

const overlayLeft = computed(() =>
  props.plotArea ? props.plotArea.left - chartChromeLeftPx.value : chartLeftPx.value
);
const overlayRight = computed(() =>
  props.plotArea ? props.plotArea.right - chartChromeRightPx.value : chartRightInsetPx.value
);
const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const displayUnit = computed(() => (displayPerKg.value ? "W/kg" : props.unit));
const chartYs = computed(() =>
  props.ys.map((value) => (value == null ? value : scalePower(value, props.perKg, props.weightKg)))
);
const chartOverlayYs = computed(() =>
  props.overlayYs?.map((value) =>
    value == null ? value : scalePower(value, props.perKg, props.weightKg)
  )
);

const effectiveRange = computed(() => props.range ?? { start: 0, end: props.totalDuration });
const brushRange = computed(() =>
  props.brushRange !== undefined ? props.brushRange : localBrushRange.value
);
const brushing = computed(() =>
  props.brushRange !== undefined ? props.brushRange !== null : localBrushing.value
);
const displayRange = computed(() =>
  props.brushRange !== undefined
    ? (props.brushRange ?? effectiveRange.value)
    : localDisplayRange.value
);
const viewBounds = computed(() => zoomRange.value ?? { start: 0, end: props.totalDuration });
const canZoomIn = computed(() => {
  const range = props.range;
  if (!props.selectable || !range) return false;
  const view = viewBounds.value;
  return range.end > range.start && (range.start > view.start + 0.5 || range.end < view.end - 0.5);
});
const filledDistance = computed(() =>
  props.distanceXs?.length === props.xs.length ? forwardFill(props.distanceXs) : []
);
const hasDistance = computed(() => (props.distanceXs ?? []).some((value) => value != null));
const plottingDistance = computed(() => xDomain.value === "distance" && hasDistance.value);
const axisSpan = computed(() => {
  const { start, end } = viewBounds.value;
  return Math.max(0, plotXAtTime(end) - plotXAtTime(start));
});
const brushReadoutLeft = computed(() => {
  if (!brushRange.value) return 50;
  const start = pct(brushRange.value.start);
  const end = pct(brushRange.value.end);
  return Math.max(12, Math.min(88, (start + end) / 2));
});
const hasOverlay = computed(() => Boolean(props.overlayXs?.length && props.overlayYs?.length));
const legendItems = computed<ChartSeriesToggleItem[]>(() => [
  {
    value: "measured",
    label: `Measured ${props.title.toLowerCase()}`,
    color: `var(${props.colorToken})`,
  },
  ...(hasOverlay.value
    ? [
        {
          value: "planned",
          label: `${props.overlayLabel}${
            props.overlayScore == null ? "" : ` (r = ${props.overlayScore.toFixed(2)})`
          }`,
          color: `var(${props.overlayColorToken})`,
          shape: "dashed" as const,
        },
      ]
    : []),
]);
const hasLegendControls = computed(
  () => hasDistance.value || props.smoothing !== undefined || legendItems.value.length > 1
);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    color: readThemeToken(props.colorToken),
    fill: readThemeToken(props.fillColorToken),
    overlay: readThemeToken(props.overlayColorToken),
    grid: readThemeToken("--data-grid"),
    gridSubtle: readThemeToken("--data-grid-subtle"),
    axis: readThemeToken("--content-secondary"),
  };
});

function plotXAtTime(t: number): number {
  if (!plottingDistance.value) return t;
  return interpolateAt(props.xs, filledDistance.value, t) ?? 0;
}

function timeAtPlotX(x: number): number {
  if (!plottingDistance.value) return x;
  return interpolateAt(filledDistance.value, props.xs, x) ?? 0;
}

function samplePlotX(index: number): number {
  return plottingDistance.value ? filledDistance.value[index] : props.xs[index];
}

function formatAxis(value: number | string): string {
  return plottingDistance.value ? fmtChartDistance(value) : fmtChartTime(value);
}

/** Interpolate within the requested side of repeated step boundaries. */
function valueAt(
  t: number,
  side: "start" | "end",
  xs = props.xs,
  ys = chartYs.value
): number | null {
  for (let i = 0; i < xs.length - 1; i++) {
    const inside = side === "start" ? xs[i] <= t && t < xs[i + 1] : xs[i] < t && t <= xs[i + 1];
    if (!inside) continue;
    const from = ys[i];
    const to = ys[i + 1];
    if (from == null || to == null) return from ?? to ?? null;
    const span = xs[i + 1] - xs[i];
    if (span <= 0) return from;
    return from + ((to - from) * (t - xs[i])) / span;
  }
  const index = side === "start" ? xs.lastIndexOf(t) : xs.indexOf(t);
  return index >= 0 ? (ys[index] ?? null) : null;
}

function visiblePoints(points: MetricPoint[], xs: number[], ys: (number | null)[]): MetricPoint[] {
  if (!points.length || !xs.length || !ys.length) return [];
  if (!zoomRange.value) return points;
  const { start, end } = viewBounds.value;
  return [
    { x: plotXAtTime(start), y: valueAt(start, "start", xs, ys) },
    ...points.filter((_, i) => xs[i] > start && xs[i] < end),
    { x: plotXAtTime(end), y: valueAt(end, "end", xs, ys) },
  ];
}

function visibleTimes(xs: number[]): number[] {
  if (!xs.length) return [];
  if (!zoomRange.value) return xs;
  const { start, end } = viewBounds.value;
  return [start, ...xs.filter((t) => t > start && t < end), end];
}

const selectedArea = computed(() => {
  if (!props.range) return [];
  const { start, end } = props.range;
  const inside = props.xs
    .map((t, i) => ({ x: samplePlotX(i), y: chartYs.value[i], t }))
    .filter((point) => point.t > start && point.t < end)
    .map(({ x, y }) => ({ x, y }));
  return [
    { x: plotXAtTime(start), y: valueAt(start, "start") },
    ...inside,
    { x: plotXAtTime(end), y: valueAt(end, "end") },
  ];
});

const chartData = computed(() => ({
  datasets: [
    {
      label: `${props.title} selection`,
      data: selectedArea.value,
      borderColor: "transparent",
      backgroundColor: chartTheme.value.fill,
      fill: "origin" as const,
      pointRadius: 0,
      borderWidth: 0,
      tension: 0.25,
      hidden: legendItems.value.length > 1 && !visibleSeries.value.includes("measured"),
    },
    {
      label: props.title,
      data: visiblePoints(
        props.xs.map((_, i) => ({ x: samplePlotX(i), y: chartYs.value[i] })),
        props.xs,
        chartYs.value
      ),
      borderColor: chartTheme.value.color,
      backgroundColor: props.fill ? chartTheme.value.fill : "transparent",
      fill: props.fill,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.25,
      spanGaps: true,
      hidden: legendItems.value.length > 1 && !visibleSeries.value.includes("measured"),
    },
    ...(props.overlayXs?.length && chartOverlayYs.value?.length
      ? [
          {
            label: props.overlayLabel,
            data: visiblePoints(
              props.overlayXs.map((t, i) => ({
                x: plotXAtTime(t),
                y: chartOverlayYs.value![i],
              })),
              props.overlayXs,
              chartOverlayYs.value!
            ),
            borderColor: chartTheme.value.overlay,
            backgroundColor: "transparent",
            fill: false,
            pointRadius: 0,
            borderWidth: 1.5,
            borderDash: [6, 4],
            stepped: "before" as const,
            tension: 0,
            spanGaps: false,
            // Chart.js paints datasets from the highest order down, so the
            // targets stay legible over the measured curve.
            order: -1,
            hidden: !visibleSeries.value.includes("planned"),
          },
        ]
      : []),
  ],
}));

const chartTimes = computed(() => {
  const range = props.range;
  const selected = range
    ? [range.start, ...props.xs.filter((t) => t > range.start && t < range.end), range.end]
    : [];
  const times = [selected, visibleTimes(props.xs)];
  if (props.overlayXs?.length && chartOverlayYs.value?.length) {
    times.push(visibleTimes(props.overlayXs));
  }
  return times;
});

const options = computed(() => {
  void props.yAxisWidth;
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false as const,
    interaction: { mode: "nearest" as const, axis: "x" as const, intersect: false },
    // Keeps the plot clear of the corner legend, which overhangs the frame.
    layout: { padding: { top: props.compact ? 0 : selectorBarHeight.value } },
    onHover: (_event: unknown, elements: { datasetIndex: number; index: number }[]) => {
      if (gestureActive.value || brushing.value) return;
      const element =
        elements.find((item) => item.datasetIndex === 1) ??
        (props.compact ? undefined : elements[0]);
      if (!element) return;
      const t = chartTimes.value[element.datasetIndex]?.[element.index];
      if (typeof t === "number") emit("hover", t);
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        enabled: !props.compact && !(brushing.value || dragging.value !== null),
        callbacks: {
          title: (items: TooltipItem<"line">[]) => formatAxis(items[0].parsed.x ?? 0),
          label: (ctx: TooltipItem<"line">) => {
            const label = ctx.datasetIndex === 2 ? props.overlayLabel : props.title;
            if (ctx.parsed.y == null) return `${label}: —`;
            const value = displayPerKg.value
              ? fmtPower(ctx.parsed.y, true)
              : `${ctx.parsed.y.toFixed(1)} ${props.unit}`.trim();
            return `${label}: ${value}`;
          },
        },
        filter: (item: TooltipItem<"line">, _index: number, items: TooltipItem<"line">[]) => {
          if (item.datasetIndex === 1 || item.datasetIndex === 2) return true;
          return (
            item.datasetIndex === 0 &&
            !items.some((other) => other.datasetIndex === 1 || other.datasetIndex === 2)
          );
        },
      },
    },
    scales: {
      x: {
        type: "linear" as const,
        ...(zoomRange.value
          ? {
              min: plotXAtTime(viewBounds.value.start),
              max: plotXAtTime(viewBounds.value.end),
            }
          : {}),
        bounds: "data" as const,
        title: { display: false },
        grid: { color: chartTheme.value.gridSubtle },
        border: { display: props.showXAxis },
        ticks: {
          display: props.showXAxis,
          color: chartTheme.value.axis,
          callback: (v: number | string) => formatAxis(v),
          maxTicksLimit: 8,
        },
      },
      y: {
        afterFit: (scale: { width: number }) => {
          const naturalWidth = Math.ceil(scale.width);
          if (naturalWidth !== reportedAxisWidth) {
            reportedAxisWidth = naturalWidth;
            emit("axis-width", naturalWidth);
          }
          if (props.yAxisWidth != null && props.yAxisWidth > scale.width) {
            scale.width = props.yAxisWidth;
          }
        },
        title: {
          display: !!displayUnit.value,
          text: displayUnit.value,
          color: chartTheme.value.axis,
        },
        grid: { color: chartTheme.value.grid },
        ticks: { color: chartTheme.value.axis },
      },
    },
  };
});

let reportedPlotArea = { left: -1, right: -1 };
let reportedAxisWidth = -1;
let reportedXTicks: { label: string; position: number }[] = [];

function reportXTicks(chart: ChartType<"line">) {
  const xScale = chart.scales?.x;
  const area = chart.chartArea;
  const width = area.right - area.left;
  if (!xScale || width <= 0) return;
  const ticks = xScale.ticks
    .map((tick) => ({
      label: formatAxis(tick.value),
      position: ((xScale.getPixelForValue(tick.value) - area.left) / width) * 100,
    }))
    .filter((tick) => Number.isFinite(tick.position));
  const changed =
    ticks.length !== reportedXTicks.length ||
    ticks.some(
      (tick, index) =>
        tick.label !== reportedXTicks[index].label ||
        Math.abs(tick.position - reportedXTicks[index].position) > 0.001
    );
  if (!changed) return;
  reportedXTicks = ticks;
  emit("x-axis-ticks", ticks);
}

const captureLayout: Plugin<"line"> = {
  id: "capture-metric-chart-layout",
  afterLayout(chart: ChartType<"line">) {
    const area = chart.chartArea;
    chartLeftPx.value = area.left;
    chartRightInsetPx.value = chart.width - area.right;
    chartTopPx.value = area.top;
    chartBottomInsetPx.value = chart.height - area.bottom;
    reportXTicks(chart);
    reportPlotArea(chart);
  },
};

const chartPlugins = [captureLayout];

/** Where the plot area sits inside this component, so callers can line a
 * time-axis strip up with the chart's x-axis. */
function reportPlotArea(chart: ChartType<"line">) {
  const box = root.value?.getBoundingClientRect();
  if (!box || box.width <= 0) return;
  const canvas = chart.canvas.getBoundingClientRect();
  chartChromeLeftPx.value = canvas.left - box.left;
  chartChromeRightPx.value = box.right - canvas.right;
  const left = Math.round(canvas.left - box.left + chart.chartArea.left);
  const right = Math.round(box.right - canvas.right + (chart.width - chart.chartArea.right));
  if (left === reportedPlotArea.left && right === reportedPlotArea.right) return;
  reportedPlotArea = { left, right };
  emit("plot-area", reportedPlotArea);
}

function pct(time: number): number {
  if (axisSpan.value <= 0) return 0;
  const start = plotXAtTime(viewBounds.value.start);
  return Math.max(0, Math.min(100, ((plotXAtTime(time) - start) / axisSpan.value) * 100));
}

function setZoom(range: ChartRange | null) {
  if (props.zoomRange !== undefined) emit("update:zoomRange", range);
  else localZoomRange.value = range;
}

function zoomToRange() {
  if (!canZoomIn.value || !props.range) return;
  setZoom({ ...props.range });
}

function resetZoom() {
  if (zoomRange.value) setZoom(null);
}

function emitRange(start: number, end: number) {
  const next = start <= 0.5 && end >= props.totalDuration - 0.5 ? null : { start, end };
  emit("update:range", next);
  if (!props.compact) return;
  if (dragging.value) draggedRange = next;
  else emit("commit:range", next);
}

function moveCursor(which: "start" | "end", time: number) {
  const current = effectiveRange.value;
  const view = viewBounds.value;
  const minSpan = Math.max(1, (view.end - view.start) * 0.005);
  if (which === "start") {
    emitRange(Math.max(view.start, Math.min(time, current.end - minSpan)), current.end);
  } else {
    emitRange(current.start, Math.min(view.end, Math.max(time, current.start + minSpan)));
  }
}

function onCursorKey(which: "start" | "end", event: KeyboardEvent) {
  const current = effectiveRange.value[which];
  const view = viewBounds.value;
  const step = Math.max(1, (view.end - view.start) * 0.005);
  let next: number | null = null;
  if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = current - step;
  else if (event.key === "ArrowRight" || event.key === "ArrowUp") next = current + step;
  else if (event.key === "Home") next = view.start;
  else if (event.key === "End") next = view.end;
  if (next == null) return;
  event.preventDefault();
  moveCursor(which, next);
}

watch(
  () => props.selectable,
  (selectable) => {
    if (!selectable) resetZoom();
  }
);
watch(
  () => props.range,
  (range) => {
    const zoom = zoomRange.value;
    if (!zoom) return;
    if (!range || range.start < zoom.start || range.end > zoom.end) resetZoom();
  }
);
watch([() => props.totalDuration, () => props.xs], () => {
  cancel();
  resetZoom();
});
watch([viewBounds, axisSpan], () => cancel());
watch([xDomain, zoomRange], () => {
  reportedXTicks = [];
});
watch(
  localBrushRange,
  (range) => {
    if (props.compact) emit("update:brushRange", range);
  },
  { flush: "sync" }
);
watch(
  hasDistance,
  (ok) => {
    if (!ok && xDomain.value === "distance") xDomain.value = "time";
  },
  { immediate: true }
);
</script>

<template>
  <div
    ref="root"
    class="metric-chart"
    :class="{ compact }"
    :style="{ height: `var(--chart-height, ${height}px)` }"
    @mouseleave="emit('hover', null)"
  >
    <ChartSelectorBar v-if="!compact" @height="onSelectorBarHeight">
      <div v-if="selectable && (canZoomIn || zoomRange)" class="zoom-controls">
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
      <ChartLegendSelect :title="title" :interactive="hasLegendControls">
        <template v-if="hint" #info>
          <FloatingTooltip :text="hint" placement="bottom-end">
            <template #default="{ tooltipId }">
              <button
                type="button"
                class="legend-info-btn"
                :aria-label="`${title} help`"
                :aria-describedby="tooltipId"
              >
                <i class="fa-solid fa-circle-info" aria-hidden="true" />
              </button>
            </template>
          </FloatingTooltip>
        </template>
        <!-- Time is the only domain without distance samples, so there is
             nothing to switch between. -->
        <ChartAxisToggle v-if="hasDistance" v-model="xDomain" />
        <section v-if="smoothing !== undefined" class="legend-section">
          <h3 class="legend-heading">Smoothing</h3>
          <div class="segmented" role="group" :aria-label="`${title} smoothing`">
            <button
              v-for="seconds in [1, 5, 30] as const"
              :key="seconds"
              type="button"
              class="segmented-btn"
              :class="{ active: smoothing === seconds }"
              :aria-pressed="smoothing === seconds"
              @click="emit('update:smoothing', seconds)"
            >
              {{ seconds }}s
            </button>
          </div>
        </section>
        <ChartSeriesToggle v-model="visibleSeries" :items="legendItems" />
      </ChartLegendSelect>
    </ChartSelectorBar>
    <div
      class="plot"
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
          left: `${overlayLeft}px`,
          right: `${overlayRight}px`,
          top: `${chartTopPx}px`,
          bottom: `${chartBottomInsetPx}px`,
        }"
      >
        <span
          v-if="compact && hoverTime != null"
          class="hover-cursor"
          :style="{ left: `${pct(hoverTime)}%` }"
          aria-hidden="true"
        />
        <div
          v-if="brushRange"
          class="brush-band"
          :style="{
            left: `${pct(brushRange.start)}%`,
            width: `${pct(brushRange.end) - pct(brushRange.start)}%`,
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
            'at-start': displayRange[which] <= viewBounds.start + 0.5,
            'at-end': displayRange[which] >= viewBounds.end - 0.5,
          }"
          :style="{ left: `${pct(displayRange[which])}%` }"
          role="slider"
          tabindex="0"
          :aria-label="`${which === 'start' ? 'Minimum' : 'Maximum'} elapsed time`"
          :aria-valuemin="viewBounds.start"
          :aria-valuemax="viewBounds.end"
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
/* Same framing as the profile plots, so the corner bar has a border to sit on. */
.metric-chart {
  position: relative;
  display: flex;

  /* Clips the corner bar to the rounded border it is flush with. */
  overflow: hidden;
  box-sizing: border-box;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);

  & .zoom-controls {
    display: inline-flex;
    min-height: var(--numbers-24);
    flex-shrink: 0;
    align-items: center;
    padding-right: var(--numbers-12);
    border-right: var(--stroke-width-md) solid var(--border-primary);
    gap: var(--numbers-4);
    pointer-events: auto;
  }

  & .zoom-button {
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

  & .zoom-button:hover {
    background: var(--background-hover);
    color: var(--content-brand);
  }

  & .zoom-button:focus-visible {
    outline: var(--stroke-width-lg) solid var(--border-focus);
    outline-offset: var(--numbers-2);
  }

  & .plot {
    position: relative;
    min-height: 0;
    flex: 1 1 auto;
  }

  & .plot.selectable {
    cursor: crosshair;
    touch-action: pan-y;
  }

  & .plot.brushing {
    cursor: col-resize;
    user-select: none;
  }

  & .brush-band {
    position: absolute;
    top: 0;
    bottom: 0;
    border-top: var(--stroke-width-lg) solid var(--border-focus);
    background: var(--data-brand-fill-soft);
    pointer-events: none;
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

.metric-chart.compact {
  padding: 0 var(--numbers-8) var(--numbers-4);
  border: 0;
  border-radius: 0;
  background: transparent;
}

/* The legend is a label, so it must not swallow hover over the plot. */
.metric-chart :deep(.chart-selector-bar) {
  pointer-events: none;
}

.legend-section {
  display: flex;
  min-width: 14rem;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-12);
  gap: var(--numbers-8);
}

.legend-heading {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

.legend-section .segmented {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
}

.legend-info-btn {
  display: grid;
  padding: 0;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: inherit;
  line-height: var(--line-height-none);
  place-items: center;
}

.legend-info-btn:hover,
.legend-info-btn:focus-visible {
  color: var(--content-brand);
  outline: none;
}

.x-cursors {
  position: absolute;
  pointer-events: none;
}

.hover-cursor {
  position: absolute;
  top: 0;
  bottom: 0;
  border-left: var(--stroke-width-md) dashed var(--content-warning);
  pointer-events: none;
  transform: translateX(-50%);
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

/* Keep an edge handle inside the clipped plot while its guide stays on the bound. */
.x-cursor.at-start .handle {
  transform: translate(0, -50%);
}

.x-cursor.at-end .handle {
  transform: translate(-100%, -50%);
}

.metric-chart .plot.brushing .x-cursor {
  pointer-events: none;
}
</style>
