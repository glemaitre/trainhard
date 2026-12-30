<script setup lang="ts">
import { computed, ref } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  Chart as ChartJS,
  type ChartOptions,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { ThresholdEvent } from "../lib/api";
import { scalePower } from "../lib/format";
import { readThemeNumber, readThemeToken, type ThemeToken } from "../lib/theme";
import { timeWindowBounds, timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import ResizablePlot from "./ResizablePlot.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip);

export interface ThresholdHistorySeries {
  id: string;
  label: string;
  colorToken: ThemeToken;
  events: ThresholdEvent[];
}

const props = withDefaults(
  defineProps<{
    series: ThresholdHistorySeries[];
    window: TimeWindow;
    unit: "W" | "W/kg" | "bpm";
    perKg?: boolean;
    weightKg?: number | null;
    storageKey: string;
    resizeLabel: string;
    loading?: boolean;
    error?: string | null;
    emptyMessage?: string;
  }>(),
  {
    perKg: false,
    weightKg: null,
    loading: false,
    error: null,
    emptyMessage: "No threshold entries in this time of interest.",
  }
);

const emit = defineEmits<{
  "update:window": [TimeWindow];
}>();

const { resolved } = useTheme();
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

const windowModel = computed({
  get: () => props.window,
  set: (next: TimeWindow) => emit("update:window", next),
});
const bounds = computed(() => timeWindowBounds(props.window));
const chartSeries = computed(() =>
  props.series.map((series) => ({
    ...series,
    events: series.events
      .filter(
        (event) =>
          event.value != null &&
          event.effective_on >= bounds.value.start &&
          event.effective_on <= bounds.value.end
      )
      .sort((a, b) => a.effective_on.localeCompare(b.effective_on) || a.id - b.id),
  }))
);
const hasEvents = computed(() => chartSeries.value.some((series) => series.events.length > 0));
const chartTheme = computed(() => {
  void resolved.value;
  return {
    grid: readThemeToken("--data-grid"),
    gridSubtle: readThemeToken("--data-grid-subtle"),
    axis: readThemeToken("--content-secondary"),
    axisMuted: readThemeToken("--content-tertiary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});
const unitTitle = computed(() =>
  props.unit === "bpm" ? "Heart rate (bpm)" : `Power (${props.unit})`
);
const chartData = computed<ChartData<"line">>(() => {
  void resolved.value;
  return {
    datasets: chartSeries.value.map((series) => {
      const color = readThemeToken(series.colorToken);
      return {
        label: series.label,
        data: series.events.map((event) => ({
          x: dayTimestamp(event.effective_on),
          y: scalePower(event.value!, props.perKg || props.unit === "W/kg", props.weightKg),
        })),
        borderColor: color,
        backgroundColor: color,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2,
        stepped: "after",
      };
    }),
  };
});
const options = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "nearest", intersect: true },
  layout: {
    padding: {
      top: selectorBarHeight.value,
      right: 10,
      left: 4,
      bottom: 4,
    },
  },
  scales: {
    x: {
      type: "linear",
      min: dayTimestamp(bounds.value.start),
      max: dayTimestamp(bounds.value.end),
      grid: { color: chartTheme.value.gridSubtle },
      ticks: {
        callback: (value) => formatDay(value),
        color: chartTheme.value.axisMuted,
        font: { size: chartTheme.value.fontTick },
        maxTicksLimit: 6,
      },
    },
    y: {
      title: {
        display: true,
        text: unitTitle.value,
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axisMuted, font: { size: chartTheme.value.fontTick } },
      grace: "15%",
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => formatDay(items[0].parsed.x),
        label: (context) => formatValue(context.parsed.y, context.dataset.label ?? ""),
      },
    },
  },
}));

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

function dayTimestamp(day: string): number {
  return Date.parse(`${day}T00:00:00Z`);
}

function formatDay(value: number | string | null): string {
  if (value == null) return "";
  return new Date(Number(value)).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

function formatValue(value: number | null, label: string): string {
  if (value == null) return `${label}: —`;
  if (props.unit === "bpm") return `${label}: ${Math.round(value)} bpm`;
  if (props.unit === "W/kg") return `${label}: ${value.toFixed(2)} W/kg`;
  return `${label}: ${Math.round(value)} W`;
}
</script>

<template>
  <div class="threshold-history-chart">
    <ResizablePlot :storage-key="storageKey" :label="resizeLabel">
      <div class="chart framed">
        <ChartSelectorBar @height="onSelectorBarHeight">
          <ChartLegendSelect title="Time of interest" :range="timeWindowRangeLabels(window)">
            <TimeWindowSelect v-model="windowModel" />
          </ChartLegendSelect>
        </ChartSelectorBar>
        <p v-if="loading" class="state-line chart-placeholder">Loading threshold history…</p>
        <p v-else-if="error" class="state-line chart-placeholder error" role="alert">{{ error }}</p>
        <p v-else-if="!hasEvents" class="state-line chart-placeholder">{{ emptyMessage }}</p>
        <Line v-else :data="chartData" :options="options" />
      </div>
    </ResizablePlot>
  </div>
</template>

<style scoped>
.threshold-history-chart {
  min-width: 0;

  .chart {
    position: relative;
    height: var(--chart-height, calc(var(--numbers-128) * 2));
  }

  .chart.framed {
    overflow: hidden;
    box-sizing: border-box;
    padding: var(--numbers-14) var(--numbers-16);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);
  }

  .state-line {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .state-line.error {
    color: var(--content-negative);
  }

  @media (width <= 800px) {
    .chart.framed {
      padding: var(--numbers-8);
    }
  }
}
</style>
