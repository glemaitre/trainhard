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
  type Plugin,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { AthletePmc, PmcPoint, WorkoutSummary } from "../lib/api";
import { fmtDuration, fmtKm } from "../lib/format";
import { timeWindowBounds, timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

ChartJS.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

type View = "chart" | "table";
type Metric = "time" | "distance" | "elevation";
const TABLE_PAGE_SIZE = 10;
/** Height of the three-stat block, so a short bar can carry it above instead. */
const BAR_STATS_HEIGHT = 58;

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
const selectedWeekIdx = ref<number | null>(null);
const tablePage = ref(1);
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);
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
  return workout.tss_actual ?? workout.tss_planned ?? 0;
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
    brand: readThemeToken("--data-brand"),
    brandMuted: readThemeToken("--data-brand-muted"),
    brandSelected: readThemeToken("--data-brand-selected"),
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

/** Same figures as a table row, so hovering a bar tells the whole week. */
function weekTooltipLines(row: WeekRow): string[] {
  return [
    `Workouts: ${row.workoutCount}`,
    `Time: ${fmtDuration(row.timeH)}`,
    `Distance: ${fmtKm(row.distanceM)}`,
    `Elevation: ${fmtInt(row.elevationM)} m`,
    `TSS: ${fmtInt(row.tss)}`,
    `Fitness: ${fmtDecimal(row.ctl)}`,
    `Fatigue: ${fmtDecimal(row.atl)}`,
    `Form: ${fmtSigned(row.tsb)}`,
  ];
}

const chartData = computed<ChartData<"bar">>(() => ({
  labels: weeks.value.map((row) => shortDate(row.start)),
  datasets: [
    {
      label: metricLabel.value,
      data: weeks.value.map(metricValue),
      backgroundColor: weeks.value.map((_, index) =>
        index === selectedWeekIdx.value ? chartTheme.value.brand : chartTheme.value.brandMuted
      ),
      borderColor: weeks.value.map((_, index) =>
        index === selectedWeekIdx.value
          ? chartTheme.value.brandSelected
          : chartTheme.value.brandBorderMuted
      ),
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
  onClick: (_event, elements) => {
    if (elements[0]) selectedWeekIdx.value = elements[0].index;
  },
  // Keeps the plot clear of the corner selector bar, which overhangs the frame.
  layout: { padding: { top: selectorBarHeight.value, right: 10, left: 4, bottom: 4 } },
  plugins: {
    legend: { display: false },
    tooltip: {
      displayColors: false,
      callbacks: {
        title: (items: TooltipItem<"bar">[]) => {
          const row = weeks.value[items[0]?.dataIndex ?? -1];
          return row ? weekRange(row) : "";
        },
        label: (item: TooltipItem<"bar">) => {
          const row = weeks.value[item.dataIndex];
          return row ? weekTooltipLines(row) : "";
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

const selectedSummary = computed(() => {
  const index = selectedWeekIdx.value ?? weeks.value.length - 1;
  return weeks.value[index] ?? null;
});

const selectedRange = computed(() => {
  const row = selectedSummary.value;
  if (!row) return timeWindowRangeLabels(window.value);
  return { start: longDate(row.start), end: longDate(row.end) };
});

// The stats ride on the selected bar, so the overlay follows its drawn box.
const selectedBar = ref<{ x: number; top: number; height: number } | null>(null);

const trackSelectedBar: Plugin<"bar"> = {
  id: "track-selected-bar",
  afterDatasetsDraw(chart) {
    const index = selectedWeekIdx.value ?? weeks.value.length - 1;
    const element = chart.getDatasetMeta(0).data[index];
    if (!element) {
      selectedBar.value = null;
      return;
    }
    const { x, y, base } = element.getProps(["x", "y", "base"], true) as {
      x: number;
      y: number;
      base: number;
    };
    const next = { x, top: y, height: Math.max(0, base - y) };
    const current = selectedBar.value;
    if (current?.x === next.x && current.top === next.top && current.height === next.height) return;
    selectedBar.value = next;
  },
};

const chartPlugins = [trackSelectedBar];

const barStatsInside = computed(() => (selectedBar.value?.height ?? 0) >= BAR_STATS_HEIGHT + 12);

const barStatsStyle = computed(() => {
  const bar = selectedBar.value;
  if (!bar) return undefined;
  const top = barStatsInside.value ? bar.top + 6 : Math.max(0, bar.top - BAR_STATS_HEIGHT - 4);
  return { left: `${bar.x}px`, top: `${top}px` };
});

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
    selectedWeekIdx.value = weeks.value.length > 0 ? weeks.value.length - 1 : null;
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
          <ChartLegendSelect title="Training" :range="selectedRange" :suffix="metricLabel">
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
          <Bar :data="chartData" :options="chartOptions" :plugins="chartPlugins" />
          <div
            v-if="selectedSummary && barStatsStyle"
            class="bar-stats"
            :class="{ inside: barStatsInside }"
            :style="barStatsStyle"
          >
            <span>
              <i class="fa-solid fa-clock" aria-hidden="true" />
              {{ fmtDuration(selectedSummary.timeH) }}
            </span>
            <span>
              <i class="fa-solid fa-route" aria-hidden="true" />
              {{ fmtKm(selectedSummary.distanceM) }}
            </span>
            <span>
              <i class="fa-solid fa-mountain" aria-hidden="true" />
              {{ fmtInt(selectedSummary.elevationM) }} m
            </span>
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
            <th class="num">TSS</th>
            <th class="num pmc">Fitness</th>
            <th class="num pmc">Fatigue</th>
            <th class="num pmc">Form</th>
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
  gap: 1rem;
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
  gap: 0.65rem 1rem;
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
  padding: 0.3rem 0.55rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.heading-controls {
  flex-wrap: wrap;
  gap: 0.65rem;
}

.segmented {
  width: fit-content;
  padding: 0.2rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
}

.segmented button {
  padding: 0.35rem 0.8rem;
  border: none;
  border-radius: calc(var(--radius-md) - 2px);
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
  padding: 1rem 0;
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
  padding: 0.85rem 1rem 0.9rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

/* Shares the canvas box, so the overlay can use Chart.js pixel coordinates. */
.plot-area {
  position: relative;
  height: 100%;
}

.bar-stats {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-variant-numeric: tabular-nums;
  gap: 0.15rem;
  line-height: var(--line-height-snug);
  pointer-events: none;
  transform: translateX(-50%);
  white-space: nowrap;
}

.bar-stats.inside {
  color: var(--content-inverse);
}

.bar-stats span {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
}

.bar-stats i {
  font-size: var(--text-size-tiny);
}

.metric-menu {
  display: flex;
  min-width: 10rem;
  flex-direction: column;
}

.metric-option {
  display: flex;
  min-height: 2.25rem;
  align-items: center;
  padding: 0.4rem 0.8rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: 0.55rem;
  text-align: left;
  white-space: nowrap;
}

.metric-option i {
  width: 1rem;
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
  border: 1px solid var(--border-primary);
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
  padding: 0.55rem 0.8rem;
  border-bottom: 1px solid var(--border-muted);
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
  padding: 0.55rem 0.8rem;
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: 1rem;
}

.page-actions {
  gap: 0.65rem;
}

.page-actions button {
  display: inline-flex;
  width: 1.75rem;
  height: 1.75rem;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 1px solid var(--border-secondary);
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
