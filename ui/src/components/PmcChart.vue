<script lang="ts">
import type { ChartSeriesToggleItem } from "./ChartSeriesToggle.vue";

/** Curves this chart can draw, for a legend section owned by the parent. */
export const PMC_SERIES: ChartSeriesToggleItem[] = [
  { value: "TSS", label: "TSS", color: "var(--data-bar-muted)", shape: "bar" },
  { value: "Fitness (CTL)", label: "Fitness (CTL)", color: "var(--data-brand)" },
  { value: "Fatigue (ATL)", label: "Fatigue (ATL)", color: "var(--data-negative)" },
  { value: "Form (TSB)", label: "Form (TSB)", color: "var(--data-positive)", shape: "dashed" },
];

export const PMC_SERIES_ALL = PMC_SERIES.map((item) => item.value);
</script>

<script setup lang="ts">
import { computed, ref, useSlots } from "vue";
import { Chart } from "vue-chartjs";
import {
  BarController,
  BarElement,
  CategoryScale,
  type ChartData,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  type ScriptableLineSegmentContext,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { PmcPoint } from "../lib/api";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";

ChartJS.register(
  BarController,
  BarElement,
  CategoryScale,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Filler,
  Tooltip
);

const props = withDefaults(
  defineProps<{
    points: PmcPoint[];
    // First ISO day that is forecast (zero-TSS extrapolation). Points with
    // `day >= forecastStart` are rendered dashed on the CTL/ATL/TSB lines to
    // visually distinguish "what we have" from "what the model projects".
    forecastStart?: string | null;
    /** Curves to draw, picked in the parent's legend. */
    series?: string[];
  }>(),
  { series: () => PMC_SERIES_ALL }
);

const slots = useSlots();
const hasSelectorBar = computed(() => Boolean(slots.selectors));

const { resolved } = useTheme();

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    brand: readThemeToken("--data-brand"),
    brandFill: readThemeToken("--data-brand-fill"),
    negative: readThemeToken("--data-negative"),
    positive: readThemeToken("--data-positive"),
    barMuted: readThemeToken("--data-bar-muted"),
    grid: readThemeToken("--data-grid"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
    weightSemibold: readThemeNumber("--font-weight-semibold"),
  };
});

function fmtDay(iso: string): string {
  // "2026-04-15" → "Apr 15"
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return iso;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

const labels = computed(() => props.points.map((p) => p.day));

// Round-to-1 for tooltip; numbers in CTL/ATL/TSB are 30-150 range usually.
function r1(x: number): number {
  return Math.round(x * 10) / 10;
}

// Index of the first forecast point (inclusive). Used by the segment dash
// callback below: a segment is forecast iff its end-point index >= this.
const forecastIndex = computed(() => {
  const fs = props.forecastStart;
  if (!fs) return -1;
  const idx = props.points.findIndex((p) => p.day >= fs);
  return idx;
});

function forecastDash(ctx: ScriptableLineSegmentContext): number[] | undefined {
  const fi = forecastIndex.value;
  if (fi < 0) return undefined;
  return ctx.p1DataIndex >= fi ? [5, 4] : undefined;
}

const chartData = computed<ChartData<"bar" | "line">>(() => {
  const datasets: ChartData<"bar" | "line">["datasets"] = [
    {
      type: "bar" as const,
      label: "TSS",
      data: props.points.map((p) => p.tss),
      backgroundColor: chartTheme.value.barMuted,
      borderColor: "transparent",
      yAxisID: "tss",
      order: 10,
      borderRadius: 2,
      barPercentage: 0.95,
      categoryPercentage: 1.0,
    },
    {
      type: "line" as const,
      label: "Fitness (CTL)",
      data: props.points.map((p) => r1(p.ctl)),
      borderColor: chartTheme.value.brand,
      backgroundColor: chartTheme.value.brandFill,
      fill: true,
      pointRadius: 0,
      borderWidth: 2,
      tension: 0.2,
      yAxisID: "load",
      order: 1,
      segment: { borderDash: forecastDash },
    },
    {
      type: "line" as const,
      label: "Fatigue (ATL)",
      data: props.points.map((p) => r1(p.atl)),
      borderColor: chartTheme.value.negative,
      backgroundColor: "transparent",
      fill: false,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.2,
      yAxisID: "load",
      order: 2,
      segment: { borderDash: forecastDash },
    },
    {
      type: "line" as const,
      label: "Form (TSB)",
      data: props.points.map((p) => r1(p.tsb)),
      borderColor: chartTheme.value.positive,
      backgroundColor: "transparent",
      // TSB is dashed everywhere — but forecast segments switch to a tighter
      // dash via the segment callback so they still read as "projected".
      borderDash: [5, 4],
      fill: false,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.2,
      // Own axis — TSB swings negative, so sharing the CTL/ATL axis would
      // compress the fitness/fatigue detail. Rendered on the right alongside
      // the TSS bars (TSB inner, TSS outer).
      yAxisID: "tsb",
      order: 3,
      segment: {
        borderDash: (ctx) =>
          forecastIndex.value >= 0 && ctx.p1DataIndex >= forecastIndex.value ? [2, 3] : [5, 4],
      },
    },
  ];
  return {
    labels: labels.value,
    datasets: datasets.filter(
      (dataset) => typeof dataset.label === "string" && props.series.includes(dataset.label)
    ),
  };
});

const options = computed<ChartOptions<"bar" | "line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "index", intersect: false },
  // Keeps the plot clear of the corner selector bar, which overhangs the frame.
  layout: { padding: { top: hasSelectorBar.value ? selectorBarHeight.value : 0 } },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"bar" | "line">[]) => {
          const i = items[0]?.dataIndex;
          const iso = labels.value[i ?? 0];
          return iso ? fmtDay(iso) : "";
        },
        label: (ctx: TooltipItem<"bar" | "line">) => {
          const v = ctx.parsed.y;
          if (ctx.dataset.label === "TSS") {
            return `TSS: ${Math.round(v ?? 0)}`;
          }
          return `${ctx.dataset.label}: ${(v ?? 0).toFixed(1)}`;
        },
      },
    },
  },
  scales: {
    x: {
      type: "category",
      grid: { display: false },
      ticks: {
        autoSkip: true,
        maxTicksLimit: 12,
        font: { size: chartTheme.value.fontTick },
        callback: function (_v, idx) {
          const iso = labels.value[idx];
          return iso ? fmtDay(iso) : "";
        },
      },
    },
    load: {
      // 'auto' hides this axis when both CTL and ATL are toggled off in the
      // legend, so the chart doesn't render an empty left axis.
      display: "auto",
      type: "linear",
      position: "left",
      title: { display: true, text: "CTL / ATL", font: { size: chartTheme.value.fontAxis } },
      grid: { color: chartTheme.value.grid },
      ticks: { font: { size: chartTheme.value.fontTick } },
    },
    tsb: {
      display: "auto",
      type: "linear",
      position: "right",
      title: {
        display: true,
        text: "TSB",
        font: { size: chartTheme.value.fontAxis, weight: chartTheme.value.weightSemibold },
        color: chartTheme.value.positive,
      },
      grid: { display: false },
      ticks: { font: { size: chartTheme.value.fontTick }, color: chartTheme.value.positive },
    },
    tss: {
      display: "auto",
      type: "linear",
      position: "right",
      min: 0,
      title: { display: true, text: "TSS", font: { size: chartTheme.value.fontAxis } },
      grid: { display: false },
      ticks: { font: { size: chartTheme.value.fontTick } },
    },
  },
}));
</script>

<template>
  <div class="pmc-chart framed">
    <ChartSelectorBar v-if="hasSelectorBar" @height="onSelectorBarHeight">
      <slot name="selectors" />
    </ChartSelectorBar>
    <slot v-if="$slots.placeholder" name="placeholder" />
    <Chart v-else type="bar" :data="chartData" :options="options" />
  </div>
</template>

<style scoped>
.pmc-chart {
  position: relative;
  height: var(--chart-height, clamp(280px, 55vh, 420px));
}

/* Frame matching PowerCurveCompare, so the corner bar has a border to sit on. */
.pmc-chart.framed {
  overflow: hidden;
  box-sizing: border-box;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}
</style>
