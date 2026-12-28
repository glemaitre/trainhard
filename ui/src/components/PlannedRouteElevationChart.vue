<script setup lang="ts">
import { computed, ref } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { PlannedRoutePoint } from "../lib/plannedRoute";
import { fmtChartDistance } from "../lib/metrics";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import { CHART_SELECTOR_BAR_GAP, CHART_SELECTOR_BAR_PADDING } from "./ChartSelectorBar.vue";
import PlotHintLegend from "./PlotHintLegend.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Filler);

const props = defineProps<{
  points: PlannedRoutePoint[];
}>();
const emit = defineEmits<{
  hover: [point: PlannedRoutePoint | null];
}>();

const { resolved } = useTheme();
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

const samples = computed<(PlannedRoutePoint & { elevation_m: number })[]>(() =>
  props.points.filter(
    (point): point is PlannedRoutePoint & { elevation_m: number } => point.elevation_m != null
  )
);
const chartTheme = computed(() => {
  void resolved.value;
  return {
    color: readThemeToken("--data-slate"),
    fill: readThemeToken("--data-slate-fill-soft"),
    grid: readThemeToken("--data-grid"),
    gridSubtle: readThemeToken("--data-grid-subtle"),
    axis: readThemeToken("--content-secondary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});
const chartData = computed(() => ({
  datasets: [
    {
      label: "Elevation",
      data: samples.value.map((point) => ({ x: point.distance_m, y: point.elevation_m })),
      borderColor: chartTheme.value.color,
      backgroundColor: chartTheme.value.fill,
      fill: "origin" as const,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.25,
    },
  ],
}));
const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  interaction: { mode: "index" as const, intersect: false },
  layout: { padding: { top: selectorBarHeight.value } },
  onHover: (_event: unknown, elements: { index: number }[]) => {
    const index = elements[0]?.index;
    if (index != null) emit("hover", samples.value[index] ?? null);
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtChartDistance(items[0]?.parsed.x ?? 0),
        label: (item: TooltipItem<"line">) =>
          `Elevation: ${Math.round(Number(item.parsed.y ?? 0))} m`,
      },
    },
  },
  scales: {
    x: {
      type: "linear" as const,
      bounds: "data" as const,
      title: {
        display: true,
        text: "Distance",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      ticks: {
        color: chartTheme.value.axis,
        callback: (value: string | number) => fmtChartDistance(value),
        maxTicksLimit: 8,
        font: { size: chartTheme.value.fontTick },
      },
      grid: { color: chartTheme.value.gridSubtle },
    },
    y: {
      type: "linear" as const,
      title: {
        display: true,
        text: "Elevation (m)",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      ticks: {
        color: chartTheme.value.axis,
        callback: (value: string | number) => `${Math.round(Number(value))} m`,
        font: { size: chartTheme.value.fontTick },
      },
      grid: { color: chartTheme.value.grid },
    },
  },
}));

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}
</script>

<template>
  <div class="planned-route-elevation-chart" @mouseleave="emit('hover', null)">
    <PlotHintLegend title="Elevation" @height="onSelectorBarHeight" />
    <div class="plot">
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
.planned-route-elevation-chart {
  position: relative;
  display: flex;
  overflow: hidden;
  min-width: 0;
  height: var(--chart-height, 240px);
  box-sizing: border-box;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.planned-route-elevation-chart :deep(.chart-selector-bar) {
  pointer-events: none;
}

.plot {
  position: relative;
  min-height: 0;
  flex: 1 1 auto;
}
</style>
