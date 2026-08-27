<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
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
  type TooltipModel,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { AthletePmc, PmcPoint, WorkoutSummary } from "../lib/api";
import { workoutTss } from "../lib/activity";
import { fmtDuration, fmtKm } from "../lib/format";
import { timeWindowBounds, timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import MetricHint from "./MetricHint.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

ChartJS.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

type View = "chart" | "table";
type Metric = "time" | "distance" | "elevation";
const TABLE_PAGE_SIZE = 10;
/** Space between the hovered bar and the tooltip box. */
const TOOLTIP_GAP = 8;

interface TooltipStat {
  icon: string;
  label: string;
  value: string;
}

interface WeekRow {
  key: string;
  start: Date;
  end: Date;
  workoutCount: number;
  timeH: number;
  distanceM: number;
  elevationM: number;
  tss: number;
  ctl: number | null;
  atl: number | null;
  tsb: number | null;
}

const props = defineProps<{
  loadWorkouts: (start: string, end: string) => Promise<WorkoutSummary[]>;
  loadPmc: (start: string, end: string) => Promise<AthletePmc>;
}>();

const { resolved } = useTheme();

const view = ref<View>("chart");
const metric = ref<Metric>("distance");
const metricOptions: { value: Metric; label: string; icon: string }[] = [
  { value: "time", label: "Time", icon: "fa-solid fa-clock" },
  { value: "distance", label: "Distance", icon: "fa-solid fa-route" },
  { value: "elevation", label: "Elev gain", icon: "fa-solid fa-mountain" },
];
const window = ref<TimeWindow>({ preset: "3m" });
const workouts = ref<WorkoutSummary[]>([]);
const pmcPoints = ref<PmcPoint[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);
const tablePage = ref(1);
const chartTooltip = ref<{ title: string; stats: TooltipStat[] } | null>(null);
const tooltipPos = ref({ left: 0, top: 0 });
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);
const tooltipEl = ref<HTMLElement | null>(null);
let loadId = 0;

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

function parseIso(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function toIso(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function addDays(date: Date, days: number): Date {
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
}

function weekStartMonday(date: Date): Date {
  const copy = new Date(date);
  const day = copy.getDay();
  copy.setDate(copy.getDate() + (day === 0 ? -6 : 1 - day));
  return copy;
}

function actualOrPlanned(workout: WorkoutSummary, kind: "time" | "distance" | "tss"): number {
  if (kind === "time") {
    return workout.total_time_actual_h ?? workout.total_time_planned_h ?? 0;
  }
  if (kind === "distance") {
    return workout.distance_actual_m ?? workout.distance_planned_m ?? 0;
  }
  return workoutTss(workout) ?? 0;
}

const weeks = computed<WeekRow[]>(() => {
  const bounds = timeWindowBounds(window.value);
  const rangeStart = parseIso(bounds.start);
  const rangeEnd = parseIso(bounds.end);
  const firstWeek = weekStartMonday(rangeStart);
  const lastWeek = weekStartMonday(rangeEnd);
  const byKey = new Map<string, WeekRow>();

  for (let cursor = firstWeek; cursor <= lastWeek; cursor = addDays(cursor, 7)) {
    const start = new Date(cursor);
    const key = toIso(start);
    byKey.set(key, {
      key,
      start,
      end: addDays(start, 6),
      workoutCount: 0,
      timeH: 0,
      distanceM: 0,
      elevationM: 0,
      tss: 0,
      ctl: null,
      atl: null,
      tsb: null,
    });
  }

  for (const workout of workouts.value) {
    if (!workout.workout_day) continue;
    const day = parseIso(workout.workout_day);
    if (day < rangeStart || day > rangeEnd) continue;
    const row = byKey.get(toIso(weekStartMonday(day)));
    if (!row) continue;
    row.workoutCount += 1;
    row.timeH += actualOrPlanned(workout, "time");
    row.distanceM += actualOrPlanned(workout, "distance");
    row.elevationM += workout.elevation_gain_m ?? 0;
    row.tss += actualOrPlanned(workout, "tss");
  }

  for (const point of pmcPoints.value) {
    const day = parseIso(point.day);
    if (day < rangeStart || day > rangeEnd) continue;
    const row = byKey.get(toIso(weekStartMonday(day)));
    if (!row) continue;
    row.ctl = point.ctl;
    row.atl = point.atl;
    row.tsb = point.tsb;
  }

  return [...byKey.values()];
});

const chartTheme = computed(() => {
  void resolved.value;
  return {
    brandMuted: readThemeToken("--data-brand-muted"),
    brandBorderMuted: readThemeToken("--data-brand-border-muted"),
    slate: readThemeToken("--data-slate"),
    grid: readThemeToken("--data-grid"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});

function metricValue(row: WeekRow): number {
  if (metric.value === "time") return row.timeH;
  if (metric.value === "distance") return row.distanceM / 1000;
  return row.elevationM;
}

const metricLabel = computed(() => {
  if (metric.value === "time") return "Time (h)";
  if (metric.value === "distance") return "Distance (km)";
  return "Elevation (m)";
});

function shortDate(date: Date): string {
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function longDate(date: Date): string {
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function weekRange(row: WeekRow): string {
  return `${shortDate(row.start)} – ${longDate(row.end)}`;
}

function weekTooltipStats(row: WeekRow): TooltipStat[] {
  return [
    { icon: "fa-solid fa-person-biking", label: "Workouts", value: String(row.workoutCount) },
    { icon: "fa-solid fa-clock", label: "Time", value: fmtDuration(row.timeH) },
    { icon: "fa-solid fa-route", label: "Distance", value: fmtKm(row.distanceM) },
    { icon: "fa-solid fa-mountain", label: "Elevation", value: `${fmtInt(row.elevationM)} m` },
    { icon: "fa-solid fa-bolt", label: "TSS", value: fmtInt(row.tss) },
    { icon: "fa-solid fa-heart-pulse", label: "Fitness", value: fmtDecimal(row.ctl) },
    { icon: "fa-solid fa-battery-half", label: "Fatigue", value: fmtDecimal(row.atl) },
    { icon: "fa-solid fa-gauge-high", label: "Form", value: fmtSigned(row.tsb) },
  ];
}

/**
 * Keeps the box within the canvas, which the frame clips: it sits above the
 * bar when there is room, below it otherwise, and never past a side.
 */
async function renderWeekTooltip(context: { chart: ChartJS; tooltip: TooltipModel<"bar"> }) {
  const { chart, tooltip } = context;
  const index = tooltip.dataPoints?.[0]?.dataIndex ?? -1;
  const row = weeks.value[index];
  if (tooltip.opacity === 0 || !row) {
    chartTooltip.value = null;
    return;
  }
  chartTooltip.value = { title: weekRange(row), stats: weekTooltipStats(row) };
  // Measured on the freshly rendered box, still before the browser paints.
  await nextTick();
  const box = tooltipEl.value;
  if (!box) return;
  const above = tooltip.caretY - box.offsetHeight - TOOLTIP_GAP;
  tooltipPos.value = {
    left: clamp(tooltip.caretX - box.offsetWidth / 2, 0, chart.width - box.offsetWidth),
    top:
      above >= 0 ? above : clamp(tooltip.caretY + TOOLTIP_GAP, 0, chart.height - box.offsetHeight),
  };
}

const chartData = computed<ChartData<"bar">>(() => ({
  labels: weeks.value.map((row) => shortDate(row.start)),
  datasets: [
    {
      label: metricLabel.value,
      data: weeks.value.map(metricValue),
      backgroundColor: chartTheme.value.brandMuted,
      borderColor: chartTheme.value.brandBorderMuted,
      borderWidth: 1,
      borderRadius: 2,
      barPercentage: 0.92,
      categoryPercentage: 1,
    },
  ],
}));

const chartOptions = computed<ChartOptions<"bar">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  layout: { padding: { top: selectorBarHeight.value, right: 10, left: 4, bottom: 4 } },
  plugins: {
    legend: { display: false },
    tooltip: {
      enabled: false,
      external: renderWeekTooltip,
    },
  },
  scales: {
    x: {
      type: "category",
      grid: { display: false },
      ticks: {
        autoSkip: true,
        maxTicksLimit: 12,
        color: chartTheme.value.slate,
        font: { size: chartTheme.value.fontTick },
      },
    },
    y: {
      type: "linear",
      beginAtZero: true,
      title: {
        display: true,
        text: metricLabel.value,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.slate,
        font: { size: chartTheme.value.fontTick },
      },
    },
  },
}));

const tableWeeks = computed(() => [...weeks.value].reverse());
const tablePageCount = computed(() =>
  Math.max(1, Math.ceil(tableWeeks.value.length / TABLE_PAGE_SIZE))
);
const paginatedWeeks = computed(() => {
  const start = (tablePage.value - 1) * TABLE_PAGE_SIZE;
  return tableWeeks.value.slice(start, start + TABLE_PAGE_SIZE);
});
const tableRangeLabel = computed(() => {
  if (tableWeeks.value.length === 0) return "0 weeks";
  const start = (tablePage.value - 1) * TABLE_PAGE_SIZE + 1;
  const end = Math.min(start + TABLE_PAGE_SIZE - 1, tableWeeks.value.length);
  return `${start}–${end} of ${tableWeeks.value.length} weeks`;
});

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), Math.max(min, max));
}

function fmtInt(value: number): string {
  return Math.round(value).toLocaleString();
}

function fmtDecimal(value: number | null): string {
  return value == null ? "—" : value.toFixed(1);
}

function fmtSigned(value: number | null): string {
  if (value == null) return "—";
  const formatted = value.toFixed(1);
  return value >= 0 ? `+${formatted}` : formatted;
}

function tsbClass(value: number | null): string {
  if (value == null) return "tsb-na";
  if (value < -10) return "tsb-fatigued";
  if (value < 5) return "tsb-neutral";
  if (value <= 25) return "tsb-fresh";
  return "tsb-very-fresh";
}

async function load() {
  const currentLoad = ++loadId;
  const bounds = timeWindowBounds(window.value);
  loading.value = true;
  error.value = null;
  try {
    const [nextWorkouts, pmc] = await Promise.all([
      props.loadWorkouts(bounds.start, bounds.end),
      props.loadPmc(bounds.start, bounds.end),
    ]);
    if (currentLoad !== loadId) return;
    workouts.value = nextWorkouts;
    pmcPoints.value = pmc.points;
    tablePage.value = 1;
  } catch (cause) {
    if (currentLoad !== loadId) return;
    workouts.value = [];
    pmcPoints.value = [];
    error.value = (cause as Error).message;
  } finally {
    if (currentLoad === loadId) loading.value = false;
  }
}

watch(window, load, { deep: true, immediate: true });
</script>

<template>
  <section class="weekly-summary" aria-labelledby="fitness-weekly-title">
    <div class="section-heading">
      <h2 id="fitness-weekly-title">Weekly summary</h2>
      <div class="heading-controls">
        <div class="segmented" role="tablist" aria-label="Weekly summary view">
          <button
            id="weekly-view-chart"
            type="button"
            role="tab"
            :class="{ active: view === 'chart' }"
            :aria-selected="view === 'chart'"
            aria-controls="weekly-panel-chart"
            @click="view = 'chart'"
          >
            Chart
          </button>
          <button
            id="weekly-view-table"
            type="button"
            role="tab"
            :class="{ active: view === 'table' }"
            :aria-selected="view === 'table'"
            aria-controls="weekly-panel-table"
            @click="view = 'table'"
          >
            Table
          </button>
        </div>
        <div class="legend-frame" data-dropdown-anchor>
          <ChartLegendSelect title="Time of interest" :range="timeWindowRangeLabels(window)">
            <template #default="{ close }">
              <TimeWindowSelect v-model="window" @done="close" />
            </template>
          </ChartLegendSelect>
        </div>
      </div>
    </div>

    <p v-if="loading" class="state">Loading weekly summary…</p>
    <p v-else-if="error" class="state error">{{ error }}</p>

    <div
      v-else-if="view === 'chart'"
      id="weekly-panel-chart"
      role="tabpanel"
      aria-labelledby="weekly-view-chart"
    >
      <div class="chart-frame">
        <ChartSelectorBar @height="onSelectorBarHeight">
          <ChartLegendSelect :title="metricLabel">
            <template #default="{ close }">
              <div class="metric-menu">
                <button
                  v-for="option in metricOptions"
                  :key="option.value"
                  type="button"
                  class="metric-option"
                  :class="{ selected: metric === option.value }"
                  role="menuitemradio"
                  :aria-checked="metric === option.value"
                  @click="
                    () => {
                      metric = option.value;
                      close();
                    }
                  "
                >
                  <i :class="option.icon" aria-hidden="true" />
                  <span>{{ option.label }}</span>
                </button>
              </div>
            </template>
          </ChartLegendSelect>
        </ChartSelectorBar>
        <div class="plot-area">
          <Bar :data="chartData" :options="chartOptions" />
          <div
            v-if="chartTooltip"
            ref="tooltipEl"
            class="chart-tooltip"
            :style="{ left: `${tooltipPos.left}px`, top: `${tooltipPos.top}px` }"
          >
            <p class="title">{{ chartTooltip.title }}</p>
            <ul>
              <li v-for="stat in chartTooltip.stats" :key="stat.label">
                <i :class="stat.icon" aria-hidden="true" />
                <span>{{ stat.label }}</span>
                <span class="value">{{ stat.value }}</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>

    <div
      v-else
      id="weekly-panel-table"
      class="table-wrap"
      role="tabpanel"
      aria-labelledby="weekly-view-table"
    >
      <table>
        <thead>
          <tr>
            <th>Week</th>
            <th class="num">Workouts</th>
            <th class="num">Time</th>
            <th class="num">Distance</th>
            <th class="num">Elevation</th>
            <th class="num">
              <span>TSS</span>
              <MetricHint metric="tss" />
            </th>
            <th class="num pmc">
              <span>Fitness</span>
              <MetricHint metric="fitness" />
            </th>
            <th class="num pmc">
              <span>Fatigue</span>
              <MetricHint metric="fatigue" />
            </th>
            <th class="num pmc">
              <span>Form</span>
              <MetricHint metric="form" />
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in paginatedWeeks" :key="row.key">
            <td class="week">{{ weekRange(row) }}</td>
            <td class="num">{{ row.workoutCount || "—" }}</td>
            <td class="num">{{ row.timeH > 0 ? fmtDuration(row.timeH) : "—" }}</td>
            <td class="num">{{ row.distanceM > 0 ? fmtKm(row.distanceM) : "—" }}</td>
            <td class="num">{{ row.elevationM > 0 ? `${fmtInt(row.elevationM)} m` : "—" }}</td>
            <td class="num">{{ row.tss > 0 ? fmtInt(row.tss) : "—" }}</td>
            <td class="num pmc">{{ fmtDecimal(row.ctl) }}</td>
            <td class="num pmc">{{ fmtDecimal(row.atl) }}</td>
            <td class="num pmc" :class="tsbClass(row.tsb)">{{ fmtSigned(row.tsb) }}</td>
          </tr>
        </tbody>
      </table>
      <nav v-if="tablePageCount > 1" class="pagination" aria-label="Weekly summary pages">
        <span>{{ tableRangeLabel }}</span>
        <div class="page-actions">
          <button
            type="button"
            aria-label="Previous page"
            :disabled="tablePage === 1"
            @click="tablePage -= 1"
          >
            <i class="fa-solid fa-chevron-left" aria-hidden="true" />
          </button>
          <span>Page {{ tablePage }} of {{ tablePageCount }}</span>
          <button
            type="button"
            aria-label="Next page"
            :disabled="tablePage === tablePageCount"
            @click="tablePage += 1"
          >
            <i class="fa-solid fa-chevron-right" aria-hidden="true" />
          </button>
        </div>
      </nav>
    </div>
  </section>
</template>

<style scoped>
.weekly-summary {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-16);
}

.section-heading,
.heading-controls,
.segmented,
.pagination,
.page-actions {
  display: flex;
  align-items: center;
}

.section-heading {
  flex-wrap: wrap;
  justify-content: space-between;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-10) var(--numbers-16);
  line-height: var(--line-height-snug);
}

.section-heading h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.legend-frame {
  display: inline-flex;
  padding: var(--numbers-4) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.heading-controls {
  flex-wrap: wrap;
  gap: var(--numbers-10);
}

.segmented {
  width: fit-content;
  padding: var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
}

.segmented button {
  padding: var(--numbers-6) var(--numbers-12);
  border: none;
  border-radius: calc(var(--radius-md) - var(--numbers-1));
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-supporting);
}

.segmented button.active {
  background: var(--color-brand);
  color: var(--content-inverse);
  font-weight: var(--font-weight-semibold);
}

.state {
  padding: var(--numbers-16) 0;
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-body);
}

.state.error {
  color: var(--content-negative);
}

/* Frame matching PmcChart and PowerCurveCompare, so the corner bar has a
 * border to sit on. */
.chart-frame {
  position: relative;

  /* Clips the corner bar to the rounded border it is flush with. */
  overflow: hidden;
  height: var(--chart-height, clamp(280px, 55vh, 420px));
  box-sizing: border-box;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

/* Shares the canvas box, so the overlay can use Chart.js pixel coordinates. */
.plot-area {
  position: relative;
  height: 100%;
}

.chart-tooltip {
  position: absolute;
  z-index: 2;
  min-width: 11.5rem;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  box-shadow: var(--shadow-popover);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  line-height: var(--line-height-snug);
  pointer-events: none;
  white-space: nowrap;
}

.chart-tooltip .title {
  margin: 0 0 var(--numbers-6);
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
}

.chart-tooltip ul {
  display: flex;
  flex-direction: column;
  padding: 0;
  margin: 0;
  gap: var(--numbers-4);
  list-style: none;
}

.chart-tooltip li {
  display: grid;
  align-items: center;
  gap: var(--numbers-6);
  grid-template-columns: var(--numbers-14) minmax(0, 1fr) auto;
}

.chart-tooltip i {
  font-size: var(--text-size-tiny);
  text-align: center;
}

.chart-tooltip .value {
  font-variant-numeric: tabular-nums;
}

.metric-menu {
  display: flex;
  min-width: 10rem;
  flex-direction: column;
}

.metric-option {
  display: flex;
  min-height: var(--numbers-36);
  align-items: center;
  padding: var(--numbers-6) var(--numbers-12);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-9);
  text-align: left;
  white-space: nowrap;
}

.metric-option i {
  width: var(--numbers-16);
  flex-shrink: 0;
  font-size: var(--text-size-caption);
  text-align: center;
}

.metric-option:hover,
.metric-option.selected {
  background: var(--background-hover);
  color: var(--color-brand);
}

.table-wrap {
  max-width: 100%;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  overflow-x: auto;
}

table {
  width: 100%;
  min-width: 52rem;
  border-collapse: collapse;
  font-size: var(--text-size-body-compact);
  font-variant-numeric: tabular-nums;
}

th,
td {
  padding: var(--numbers-9) var(--numbers-12);
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
}

th {
  background: var(--background-tertiary);
  color: var(--content-tertiary);
  font-size: var(--text-size-micro-sm);
  font-weight: var(--font-weight-semibold);
  text-align: left;
  text-transform: uppercase;
}

tbody tr:last-child td {
  border-bottom: none;
}

tbody tr:hover {
  background: var(--background-hover);
}

.num {
  text-align: right;
}

th.num {
  white-space: nowrap;
}

th.num span {
  margin-right: var(--numbers-4);
}

.week {
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.pmc {
  background: var(--data-track);
}

.pagination {
  min-width: 52rem;
  justify-content: space-between;
  padding: var(--numbers-9) var(--numbers-12);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-16);
}

.page-actions {
  gap: var(--numbers-10);
}

.page-actions button {
  display: inline-flex;
  width: var(--numbers-28);
  height: var(--numbers-28);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
}

.page-actions button:disabled {
  color: var(--content-muted);
  cursor: default;
  opacity: 0.6;
}

.tsb-fatigued {
  color: var(--data-negative);
}

.tsb-fresh,
.tsb-very-fresh {
  color: var(--data-positive);
}

.tsb-na,
.tsb-neutral {
  color: var(--content-secondary);
}

@media (width <= 768px) {
  .section-heading {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
