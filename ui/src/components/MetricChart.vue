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
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import { fmtChartTime } from "../lib/metrics";
import { readThemeToken, type ThemeToken } from "../lib/theme";
import { CHART_SELECTOR_BAR_GAP, CHART_SELECTOR_BAR_PADDING } from "./ChartSelectorBar.vue";
import PlotHintLegend from "./PlotHintLegend.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip, Filler);

const props = withDefaults(
  defineProps<{
    title: string;
    /** Optional note behind an info glyph next to the legend title. */
    hint?: string;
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

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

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
  // Keeps the plot clear of the corner legend, which overhangs the frame.
  layout: { padding: { top: selectorBarHeight.value } },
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
  <div class="metric-chart" :style="{ height: `${height}px` }" @mouseleave="emit('hover', null)">
    <PlotHintLegend :title="title" :hint="hint" @height="onSelectorBarHeight" />
    <div class="plot">
      <Line :data="chartData" :options="options" />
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
  padding: 0.85rem 1rem 0.9rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

/* The legend is a label, so it must not swallow hover over the plot. */
.metric-chart :deep(.chart-selector-bar) {
  pointer-events: none;
}

.plot {
  position: relative;
  min-height: 0;
  flex: 1 1 auto;
}
</style>
