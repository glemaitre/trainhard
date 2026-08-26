<script setup lang="ts">
import { computed, ref } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { TrackPoint } from "../lib/api";
import { METRIC_SPECS, fmtChartTime, type MetricSpec } from "../lib/metrics";
import { readThemeToken } from "../lib/theme";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import ChartSeriesToggle, { type ChartSeriesToggleItem } from "./ChartSeriesToggle.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip, Filler);

const props = defineProps<{
  points: TrackPoint[];
  availableMetrics: string[];
}>();

const emit = defineEmits<{
  hover: [t: number | null];
}>();

const { resolved } = useTheme();

const selectedMetrics = ref<string[]>(METRIC_SPECS.map((spec) => spec.key));
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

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

const xs = computed(() => props.points.map((p) => p.t ?? 0));

const chartData = computed(() => {
  // Metric series are CSS tokens, so depend on the resolved theme too.
  void resolved.value;
  return {
    datasets: visibleSpecs.value.map((spec) => ({
      label: `${spec.label} (${spec.unit})`,
      data: xs.value.map((x, i) => ({ x, y: spec.accessor(props.points[i]) })),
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
      title: { display: true, text: "Time" },
      grid: { color: chartTheme.value.gridSubtle },
      ticks: {
        callback: (v: number | string) => fmtChartTime(v),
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
      title: { display: true, text: spec.label },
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
      if (elements.length === 0) return;
      const t = xs.value[elements[0].index];
      if (typeof t === "number") emit("hover", t);
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          title: (items: TooltipItem<"line">[]) => fmtChartTime(items[0].parsed.x ?? 0),
        },
      },
    },
    scales,
  };
});
</script>

<template>
  <div class="combined-chart" @mouseleave="emit('hover', null)">
    <ChartSelectorBar @height="onSelectorBarHeight">
      <ChartLegendSelect title="Measurements">
        <ChartSeriesToggle v-model="selectedMetrics" :items="seriesItems" />
      </ChartLegendSelect>
    </ChartSelectorBar>
    <div class="chart-wrap">
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
.combined-chart {
  position: relative;
  overflow: hidden;
  box-sizing: border-box;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.chart-wrap {
  position: relative;
  height: var(--chart-height, clamp(260px, 55vh, 380px));
}
</style>
