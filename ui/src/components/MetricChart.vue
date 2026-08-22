<script setup lang="ts">
import { computed } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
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
import { fmtChartTime } from "../lib/metrics";
import { readThemeToken, type ThemeToken } from "../lib/theme";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip, Filler);

const props = withDefaults(
  defineProps<{
    title: string;
    colorToken: ThemeToken;
    fillColorToken: ThemeToken;
    unit?: string;
    xs: number[];
    ys: (number | null)[];
    fill?: boolean;
    height?: number;
  }>(),
  { fill: false, height: 160, unit: "" }
);

const emit = defineEmits<{
  hover: [t: number | null];
}>();

const { resolved } = useTheme();

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    color: readThemeToken(props.colorToken),
    fill: readThemeToken(props.fillColorToken),
    grid: readThemeToken("--data-grid"),
    gridSubtle: readThemeToken("--data-grid-subtle"),
  };
});

const chartData = computed(() => ({
  datasets: [
    {
      label: props.title,
      data: props.xs.map((x, i) => ({ x, y: props.ys[i] })),
      borderColor: chartTheme.value.color,
      backgroundColor: props.fill ? chartTheme.value.fill : "transparent",
      fill: props.fill,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.25,
      spanGaps: true,
    },
  ],
}));

const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  interaction: { mode: "index" as const, intersect: false },
  onHover: (_event: unknown, elements: { index: number }[]) => {
    if (elements.length === 0) return;
    const idx = elements[0].index;
    const dp = props.xs[idx];
    if (typeof dp === "number") emit("hover", dp);
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtChartTime(items[0].parsed.x ?? 0),
        label: (ctx: TooltipItem<"line">) =>
          ctx.parsed.y == null
            ? `${props.title}: —`
            : `${props.title}: ${ctx.parsed.y.toFixed(1)} ${props.unit}`.trim(),
      },
    },
  },
  scales: {
    x: {
      type: "linear" as const,
      bounds: "data" as const,
      title: { display: false },
      grid: { color: chartTheme.value.gridSubtle },
      ticks: {
        callback: (v: number | string) => fmtChartTime(v),
        maxTicksLimit: 8,
      },
    },
    y: {
      title: { display: !!props.unit, text: props.unit },
      grid: { color: chartTheme.value.grid },
    },
  },
}));
</script>

<template>
  <div class="metric-chart" @mouseleave="emit('hover', null)">
    <div class="chart-header">
      <span class="dot" :style="{ background: `var(${colorToken})` }" />
      <span class="title">{{ title }}</span>
      <span v-if="unit" class="unit text-muted">{{ unit }}</span>
    </div>
    <div class="chart-wrap" :style="{ height: `${height}px` }">
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
.metric-chart {
  padding: 0.85rem 1rem 0.9rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.chart-header {
  display: flex;
  align-items: baseline;
  margin-bottom: 0.3rem;
  gap: 0.5rem;
}

.dot {
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  transform: translateY(-1px);
}

.title {
  font-size: var(--text-size-chart-title);
  font-weight: var(--font-weight-semibold);
}

.unit {
  font-size: var(--text-size-caption);
}

.chart-wrap {
  position: relative;
}
</style>
