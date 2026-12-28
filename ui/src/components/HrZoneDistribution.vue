<script setup lang="ts">
import { computed } from "vue";
import { Bar } from "vue-chartjs";
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  LinearScale,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import { HR_ZONE_ROWS } from "../lib/zones";

ChartJS.register(CategoryScale, LinearScale, BarElement, Tooltip);

const props = defineProps<{
  // Seconds recorded in each 1 bpm bin; index i covers [i, i+1) bpm.
  secondsPerBpm: number[];
  hrMax: number | null;
  loading?: boolean;
  error?: string | null;
}>();

const { resolved } = useTheme();

// Heart rate cannot track I6/I7, so the top significant zone absorbs
// everything above its lower bound.
const zones = computed(() => HR_ZONE_ROWS.filter((zone) => zone.significant));

const chartTheme = computed(() => {
  void resolved.value;
  return {
    color: readThemeToken("--color-brand"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});

const secondsPerZone = computed(() => {
  const hrMax = props.hrMax;
  const totals = zones.value.map(() => 0);
  if (hrMax == null || hrMax <= 0) return totals;
  props.secondsPerBpm.forEach((seconds, bin) => {
    if (seconds <= 0) return;
    // Bin i covers [i, i+1) bpm, so its centre is the representative rate.
    const fraction = (bin + 0.5) / hrMax;
    const index = zones.value.findIndex((zone) => zone.upper != null && fraction < zone.upper);
    totals[index === -1 ? totals.length - 1 : index] += seconds;
  });
  return totals;
});

const totalSeconds = computed(() => secondsPerZone.value.reduce((sum, s) => sum + s, 0));

const hasData = computed(() => totalSeconds.value > 0);

const labels = computed(() =>
  zones.value.map((zone) => {
    const hrMax = props.hrMax;
    if (hrMax == null || hrMax <= 0) return zone.key;
    const upper = zone.upper == null ? null : Math.round(zone.upper * hrMax);
    const lower = zone.lower == null ? null : Math.round(zone.lower * hrMax);
    if (lower == null && upper != null) return `${zone.key} · <${upper}`;
    if (upper == null && lower != null) return `${zone.key} · >${lower}`;
    return `${zone.key} · ${lower}–${upper}`;
  })
);

const proportions = computed(() =>
  secondsPerZone.value.map((s) => (totalSeconds.value > 0 ? s / totalSeconds.value : 0))
);

// Chart.js draws the first category at the top of a horizontal bar chart.
// Reverse so I1 sits at the bottom and I5 at the top.
const chartZones = computed(() => [...zones.value].reverse());
const chartLabels = computed(() => [...labels.value].reverse());
const chartProportions = computed(() => [...proportions.value].reverse());
const chartSeconds = computed(() => [...secondsPerZone.value].reverse());

function fmtDuration(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.round((seconds % 3600) / 60);
  if (hours === 0) return `${minutes} min`;
  return `${hours} h ${String(minutes).padStart(2, "0")}`;
}

const chartData = computed(() => ({
  labels: chartLabels.value,
  datasets: [
    {
      label: "Time in zone",
      data: chartProportions.value,
      backgroundColor: chartTheme.value.color,
      borderWidth: 0,
      borderRadius: { topRight: 4, bottomRight: 4 },
    },
  ],
}));

const options = computed(() => ({
  indexAxis: "y" as const,
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"bar">[]) => {
          const index = items[0]?.dataIndex;
          if (index == null) return "";
          return `${chartLabels.value[index]} bpm · ${chartZones.value[index].label}`;
        },
        label: (ctx: TooltipItem<"bar">) => {
          const seconds = chartSeconds.value[ctx.dataIndex] ?? 0;
          const pct = ((ctx.parsed.x ?? 0) * 100).toFixed(1);
          return `${fmtDuration(seconds)} (${pct}%)`;
        },
      },
    },
  },
  scales: {
    x: {
      type: "linear" as const,
      min: 0,
      title: {
        display: true,
        text: "Share of recorded time",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      ticks: {
        color: chartTheme.value.axis,
        callback: (v: string | number) => `${Math.round(Number(v) * 100)}%`,
        maxTicksLimit: 6,
      },
      grid: { color: chartTheme.value.grid },
    },
    y: {
      type: "category" as const,
      offset: true,
      title: {
        display: true,
        text: "Heart rate (bpm)",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      ticks: {
        color: chartTheme.value.axis,
        autoSkip: false,
        font: { size: chartTheme.value.fontTick },
      },
      grid: { display: false },
    },
  },
}));
</script>

<template>
  <div class="hr-zone-distribution">
    <div class="dist-header">
      <span class="title">Time in heart-rate zone</span>
      <span v-if="hasData" class="total">{{ fmtDuration(totalSeconds) }} recorded</span>
    </div>
    <p v-if="loading" class="state-line">Loading heart-rate distribution…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>
    <p v-else-if="hrMax == null" class="state-line">
      Set an HRmax to split the recorded time into Grappe ESIE zones.
    </p>
    <div v-else-if="hasData" class="chart-wrap">
      <Bar :data="chartData" :options="options" />
    </div>
    <p v-else class="state-line">No heart-rate data in this window.</p>
  </div>
</template>

<style scoped>
.hr-zone-distribution {
  display: flex;
  min-width: 0;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  gap: var(--numbers-6);
}

.dist-header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.title {
  font-size: var(--text-size-chart-title);
  font-weight: var(--font-weight-semibold);
}

.total {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.chart-wrap {
  position: relative;
  height: 210px;
}

.state-line {
  padding: var(--numbers-32) 0;
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  text-align: center;
}

.state-line.error {
  color: var(--content-negative);
}
</style>
