<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Bar } from "vue-chartjs";
import {
  BarController,
  BarElement,
  CategoryScale,
  type ChartData,
  type ChartOptions,
  Chart as ChartJS,
  LinearScale,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { WorkoutSummary } from "../lib/api";
import { fmtDuration, fmtKm } from "../lib/format";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import ExpandableCard from "./ExpandableCard.vue";

ChartJS.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

const props = defineProps<{
  athleteId: string;
  loadWorkouts: (start?: string, end?: string) => Promise<WorkoutSummary[]>;
}>();

const { resolved } = useTheme();

type Period = "3m" | "6m" | "1y" | "all";
type Metric = "distance" | "time" | "elevation";

interface WeekBucket {
  start: Date;
  end: Date;
  distance_m: number;
  time_h: number;
  elevation_m: number;
}

const period = ref<Period>("1y");
const metric = ref<Metric>("distance");
const workouts = ref<WorkoutSummary[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);
const selectedWeekIdx = ref<number | null>(null);

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function parseIso(iso: string): Date {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return new Date(Number.NaN);
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

function toIso(d: Date): string {
  const y = d.getFullYear();
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${mo}-${day}`;
}

function weekStartMonday(d: Date): Date {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dow = copy.getDay();
  const diff = dow === 0 ? -6 : 1 - dow;
  copy.setDate(copy.getDate() + diff);
  return copy;
}

function addDays(d: Date, n: number): Date {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  copy.setDate(copy.getDate() + n);
  return copy;
}

function periodToRange(p: Period): { start?: string; end: string } {
  const end = todayIso();
  if (p === "all") return { end };
  const endD = parseIso(end);
  const startD = new Date(endD);
  if (p === "3m") startD.setMonth(startD.getMonth() - 3);
  else if (p === "6m") startD.setMonth(startD.getMonth() - 6);
  else startD.setFullYear(startD.getFullYear() - 1);
  return { start: toIso(startD), end };
}

function actualOrPlanned(w: WorkoutSummary, kind: "time" | "dist"): number {
  if (kind === "time") return w.total_time_actual_h ?? w.total_time_planned_h ?? 0;
  return w.distance_actual_m ?? w.distance_planned_m ?? 0;
}

function effectiveRange(): { start: Date; end: Date } {
  const today = parseIso(todayIso());
  if (period.value === "all") {
    let min: Date | null = null;
    let max: Date | null = null;
    for (const w of workouts.value) {
      if (!w.workout_day) continue;
      const d = parseIso(w.workout_day);
      if (Number.isNaN(d.getTime())) continue;
      if (!min || d < min) min = d;
      if (!max || d > max) max = d;
    }
    if (!min || !max) {
      const end = today;
      const start = addDays(end, -84);
      return { start: weekStartMonday(start), end };
    }
    return { start: weekStartMonday(min), end: max > today ? today : max };
  }
  const { start, end } = periodToRange(period.value);
  const startD = start ? parseIso(start) : weekStartMonday(today);
  const endD = parseIso(end);
  return { start: weekStartMonday(startD), end: endD };
}

function fmtWeekLabel(d: Date, prevYear: number | null): string {
  const year = d.getFullYear();
  const month = d.toLocaleDateString(undefined, { month: "short" });
  const day = d.getDate();
  if (prevYear != null && year !== prevYear) {
    return `${month} '${String(year).slice(-2)}`;
  }
  return `${month} ${day}`;
}

const weeks = computed<WeekBucket[]>(() => {
  const { start, end } = effectiveRange();
  const buckets = new Map<string, WeekBucket>();

  let cursor = weekStartMonday(start);
  const lastWeekStart = weekStartMonday(end);
  while (cursor <= lastWeekStart) {
    const key = toIso(cursor);
    buckets.set(key, {
      start: new Date(cursor),
      end: addDays(cursor, 6),
      distance_m: 0,
      time_h: 0,
      elevation_m: 0,
    });
    cursor = addDays(cursor, 7);
  }

  for (const w of workouts.value) {
    if (!w.workout_day) continue;
    const day = parseIso(w.workout_day);
    if (Number.isNaN(day.getTime())) continue;
    if (day < start || day > end) continue;
    const key = toIso(weekStartMonday(day));
    const bucket = buckets.get(key);
    if (!bucket) continue;
    bucket.distance_m += actualOrPlanned(w, "dist");
    bucket.time_h += actualOrPlanned(w, "time");
    bucket.elevation_m += w.elevation_gain_m ?? 0;
  }

  return [...buckets.values()].sort((a, b) => a.start.getTime() - b.start.getTime());
});

const weekLabels = computed(() => {
  let prevYear: number | null = null;
  return weeks.value.map((w) => {
    const label = fmtWeekLabel(w.start, prevYear);
    prevYear = w.start.getFullYear();
    return label;
  });
});

function metricValue(w: WeekBucket): number {
  if (metric.value === "distance") return w.distance_m / 1000;
  if (metric.value === "time") return w.time_h;
  return w.elevation_m;
}

function metricAxisLabel(): string {
  if (metric.value === "distance") return "Distance (km)";
  if (metric.value === "time") return "Time (h)";
  return "Elevation (m)";
}

function formatMetricValue(v: number): string {
  if (metric.value === "distance") return fmtKm(v * 1000);
  if (metric.value === "time") return fmtDuration(v);
  return `${Math.round(v)} m`;
}

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    brand: readThemeToken("--data-brand"),
    brandMuted: readThemeToken("--data-brand-muted"),
    brandSelected: readThemeToken("--data-brand-selected"),
    brandBorderMuted: readThemeToken("--data-brand-border-muted"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});

const chartData = computed<ChartData<"bar">>(() => {
  const sel = selectedWeekIdx.value;
  const t = chartTheme.value;
  return {
    labels: weekLabels.value,
    datasets: [
      {
        label: metricAxisLabel(),
        data: weeks.value.map((w) => metricValue(w)),
        backgroundColor: weeks.value.map((_, i) => (i === sel ? t.brand : t.brandMuted)),
        borderColor: weeks.value.map((_, i) => (i === sel ? t.brandSelected : t.brandBorderMuted)),
        borderWidth: 1,
        borderRadius: 2,
        barPercentage: 0.92,
        categoryPercentage: 1,
      },
    ],
  };
});

const options = computed<ChartOptions<"bar">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  onClick: (_event, elements) => {
    if (elements[0]) selectedWeekIdx.value = elements[0].index;
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"bar">[]) => {
          const idx = items[0]?.dataIndex ?? 0;
          const w = weeks.value[idx];
          if (!w) return "";
          const start = w.start.toLocaleDateString(undefined, {
            month: "short",
            day: "numeric",
          });
          const end = w.end.toLocaleDateString(undefined, {
            month: "short",
            day: "numeric",
            year: "numeric",
          });
          return `${start} – ${end}`;
        },
        label: (ctx: TooltipItem<"bar">) => {
          const v = ctx.parsed.y ?? 0;
          return formatMetricValue(v);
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
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontTick },
      },
    },
    y: {
      type: "linear",
      beginAtZero: true,
      title: {
        display: true,
        text: metricAxisLabel(),
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axis, font: { size: chartTheme.value.fontTick } },
    },
  },
}));

const selectedSummary = computed(() => {
  const fallbackIdx = weeks.value.length > 0 ? weeks.value.length - 1 : -1;
  const idx = selectedWeekIdx.value ?? fallbackIdx;
  const w = weeks.value[idx];
  if (!w) {
    return { range: "—", distance_m: 0, time_h: 0, elevation_m: 0 };
  }
  const startLabel = w.start.toLocaleDateString(undefined, {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  const endLabel = w.end.toLocaleDateString(undefined, {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  return {
    range: `${startLabel} - ${endLabel}`,
    distance_m: w.distance_m,
    time_h: w.time_h,
    elevation_m: w.elevation_m,
  };
});

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const { start, end } = periodToRange(period.value);
    workouts.value = await props.loadWorkouts(start, end);
    selectedWeekIdx.value = null;
  } catch (e) {
    error.value = (e as Error).message;
    workouts.value = [];
  } finally {
    loading.value = false;
  }
}

watch(
  () => weeks.value.length,
  (len) => {
    if (len > 0 && selectedWeekIdx.value == null) {
      selectedWeekIdx.value = len - 1;
    }
  },
  { immediate: true }
);

watch(period, load, { immediate: true });
watch(
  () => props.athleteId,
  () => load()
);
</script>

<template>
  <ExpandableCard
    class="training-summary"
    title="Weekly training summary"
    icon="fa-solid fa-chart-column"
  >
    <template #actions>
      <label class="pmc-period">
        <span class="pmc-period-label">Window</span>
        <select v-model="period" class="pmc-period-select">
          <option value="3m">Last 3 months</option>
          <option value="6m">Last 6 months</option>
          <option value="1y">Last year</option>
          <option value="all">All time</option>
        </select>
      </label>
    </template>
    <div v-if="loading" class="placeholder">Loading…</div>
    <div v-else-if="error" class="action-error">{{ error }}</div>
    <template v-else>
      <header class="ts-summary">
        <div class="ts-label">Activities for {{ selectedSummary.range }}</div>
        <div class="ts-totals">
          <span
            ><strong>{{ fmtKm(selectedSummary.distance_m) }}</strong></span
          >
          <span class="ts-sep" aria-hidden="true">|</span>
          <span
            ><strong>{{ fmtDuration(selectedSummary.time_h) }}</strong></span
          >
          <span class="ts-sep" aria-hidden="true">|</span>
          <span
            ><strong>{{ Math.round(selectedSummary.elevation_m) }} m</strong></span
          >
        </div>
      </header>
      <div class="chart-wrap">
        <Bar :data="chartData" :options="options" />
      </div>
      <div class="ts-metric-toggle" role="tablist" aria-label="Chart metric">
        <button
          type="button"
          role="tab"
          :class="{ active: metric === 'time' }"
          :aria-selected="metric === 'time'"
          @click="metric = 'time'"
        >
          Time
        </button>
        <button
          type="button"
          role="tab"
          :class="{ active: metric === 'distance' }"
          :aria-selected="metric === 'distance'"
          @click="metric = 'distance'"
        >
          Distance
        </button>
        <button
          type="button"
          role="tab"
          :class="{ active: metric === 'elevation' }"
          :aria-selected="metric === 'elevation'"
          @click="metric = 'elevation'"
        >
          Elev gain
        </button>
      </div>
    </template>
  </ExpandableCard>
</template>

<style scoped>
.training-summary {
  margin-bottom: var(--numbers-20);
}

.placeholder {
  padding: var(--numbers-16) 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-body);
}

.chart-wrap {
  position: relative;
  height: 280px;
}

.ts-summary {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-bottom: var(--numbers-12);
  gap: var(--numbers-4);
  text-align: center;
}

.ts-label {
  color: var(--content-primary);
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-semibold);
}

.ts-totals {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
  font-variant-numeric: tabular-nums;
  gap: var(--numbers-10);
}

.ts-totals strong {
  color: var(--content-primary);
  font-weight: var(--font-weight-bold);
}

.ts-sep {
  color: var(--border-secondary);
}

.ts-metric-toggle {
  display: flex;
  width: fit-content;
  justify-content: center;
  padding: var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-md);
  margin-top: var(--numbers-14);
  margin-right: auto;
  margin-left: auto;
  background: var(--background-secondary);
  gap: 0;
}

.ts-metric-toggle button {
  padding: var(--numbers-6) var(--numbers-14);
  border: none;
  border-radius: calc(var(--radius-md) - var(--numbers-1));
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-supporting);
  font-weight: var(--font-weight-medium);
  transition:
    background 0.15s,
    color 0.15s;
}

.ts-metric-toggle button:hover {
  color: var(--content-primary);
}

.ts-metric-toggle button.active {
  background: var(--color-brand);
  color: var(--content-on-brand);
  font-weight: var(--font-weight-semibold);
}
</style>
