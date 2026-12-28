<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import type { AthletePmc, PlannedWorkout, WorkoutSummary } from "../lib/api";
import { workoutTss } from "../lib/activity";
import { fmtDuration, fmtKm } from "../lib/format";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSeriesToggle from "./ChartSeriesToggle.vue";
import PmcChart, { PMC_SERIES, PMC_SERIES_ALL } from "./PmcChart.vue";
import MetricHint from "./MetricHint.vue";
import { addDaysIso, formatIsoDay, isIsoDay, todayIso } from "../lib/timeWindow";

type View = "chart" | "table";

interface DateRange {
  start: string;
  end: string;
}

const TABLE_PAGE_SIZE = 10;
const STORAGE_KEY = "trainhard.forecast-range";
/** How far ahead the default end looks for the last planned session. */
const PROBE_DAYS = 365;
/** Forecast tail the default range keeps even with nothing planned ahead. */
const MIN_FORECAST_DAYS = 7;

const props = defineProps<{
  loadWorkouts: (start: string, end: string) => Promise<WorkoutSummary[]>;
  loadPlanned: (start: string, end: string) => Promise<PlannedWorkout[]>;
  loadPmc: (start: string, end: string) => Promise<AthletePmc>;
}>();

interface WeekRow {
  key: string;
  start: Date;
  end: Date;
  sessions: number;
  timeH: number;
  distanceM: number;
  tss: number;
  plannedTss: number;
  completedTss: number;
  future: boolean;
  ctl: number | null;
  atl: number | null;
  tsb: number | null;
}

const view = ref<View>("chart");
const visibleSeries = ref<string[]>([...PMC_SERIES_ALL]);
const range = ref<DateRange | null>(null);
const customRange = ref(false);
const draftStart = ref("");
const draftEnd = ref("");
const typing = ref(false);
const loading = ref(false);
const error = ref<string | null>(null);
const workouts = ref<WorkoutSummary[]>([]);
const planned = ref<PlannedWorkout[]>([]);
const pmc = ref<AthletePmc | null>(null);
const tablePage = ref(1);
let loadId = 0;

function parseIso(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}
function toIso(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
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
function monthsAgoIso(months: number): string {
  const date = new Date();
  date.setMonth(date.getMonth() - months);
  return toIso(date);
}

function readStoredRange(): DateRange | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<DateRange>;
    const { start, end } = parsed;
    if (typeof start !== "string" || typeof end !== "string" || start > end) return null;
    return { start, end };
  } catch {
    /* storage may be disabled, or hold something stale */
    return null;
  }
}

function writeStoredRange(value: DateRange) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
  } catch {
    /* ignore */
  }
}

const today = new Date();
today.setHours(0, 0, 0, 0);

function dayContribution(iso: string): {
  sessions: number;
  timeH: number;
  distanceM: number;
  tss: number;
  plannedTss: number;
  completedTss: number;
} {
  const day = parseIso(iso);
  const isFuture = day > today;
  const plans = planned.value.filter((p) => p.planned_day === iso);
  const rides = workouts.value.filter((w) => w.workout_day === iso);
  const linkedIds = new Set(
    plans.map((p) => p.completed_workout_id).filter((id): id is number => id != null)
  );
  let sessions = 0;
  let timeH = 0;
  let distanceM = 0;
  let tss = 0;
  let plannedTss = 0;
  let completedTss = 0;
  for (const p of plans) {
    plannedTss += p.estimated_tss;
    const ride = rides.find((w) => w.workout_id === p.completed_workout_id);
    if (!isFuture && ride) {
      sessions += 1;
      timeH += ride.total_time_actual_h ?? ride.total_time_planned_h ?? p.estimated_duration_h;
      distanceM += ride.distance_actual_m ?? ride.distance_planned_m ?? p.estimated_distance_m ?? 0;
      const actual = workoutTss(ride) ?? 0;
      tss += actual;
      completedTss += actual;
    } else {
      sessions += 1;
      timeH += p.estimated_duration_h;
      distanceM += p.estimated_distance_m ?? 0;
      tss += p.estimated_tss;
    }
  }
  if (!isFuture) {
    for (const ride of rides) {
      if (linkedIds.has(ride.workout_id)) continue;
      sessions += 1;
      timeH += ride.total_time_actual_h ?? ride.total_time_planned_h ?? 0;
      distanceM += ride.distance_actual_m ?? ride.distance_planned_m ?? 0;
      const actual = workoutTss(ride) ?? 0;
      tss += actual;
      completedTss += actual;
    }
  }
  return { sessions, timeH, distanceM, tss, plannedTss, completedTss };
}

const weeks = computed<WeekRow[]>(() => {
  if (!range.value) return [];
  const rangeStart = parseIso(range.value.start);
  const rangeEnd = parseIso(range.value.end);
  const firstWeek = weekStartMonday(rangeStart);
  const lastWeek = weekStartMonday(rangeEnd);
  const points = pmc.value?.points ?? [];
  const rows: WeekRow[] = [];
  for (let cursor = firstWeek; cursor <= lastWeek; cursor = addDays(cursor, 7)) {
    const start = new Date(cursor);
    const end = addDays(start, 6);
    let sessions = 0;
    let timeH = 0;
    let distanceM = 0;
    let tss = 0;
    let plannedTss = 0;
    let completedTss = 0;
    for (let d = new Date(start); d <= end; d = addDays(d, 1)) {
      const part = dayContribution(toIso(d));
      sessions += part.sessions;
      timeH += part.timeH;
      distanceM += part.distanceM;
      tss += part.tss;
      plannedTss += part.plannedTss;
      completedTss += part.completedTss;
    }
    const point = points.find((p) => p.day === toIso(end)) ?? null;
    rows.push({
      key: toIso(start),
      start,
      end,
      sessions,
      timeH,
      distanceM,
      tss,
      plannedTss,
      completedTss,
      future: end > today,
      ctl: point?.ctl ?? null,
      atl: point?.atl ?? null,
      tsb: point?.tsb ?? null,
    });
  }
  return rows;
});

const tableWeeks = computed(() => [...weeks.value].reverse());
const tablePageCount = computed(() =>
  Math.max(1, Math.ceil(tableWeeks.value.length / TABLE_PAGE_SIZE))
);
const pagedWeeks = computed(() => {
  const start = (tablePage.value - 1) * TABLE_PAGE_SIZE;
  return tableWeeks.value.slice(start, start + TABLE_PAGE_SIZE);
});
const tableRangeLabel = computed(() => {
  if (tableWeeks.value.length === 0) return "0 weeks";
  const start = (tablePage.value - 1) * TABLE_PAGE_SIZE + 1;
  const end = Math.min(start + TABLE_PAGE_SIZE - 1, tableWeeks.value.length);
  return `${start}–${end} of ${tableWeeks.value.length} weeks`;
});

function shortDate(date: Date): string {
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
function weekRange(row: WeekRow): string {
  return `${shortDate(row.start)} – ${shortDate(row.end)}`;
}
function fmtNum(value: number | null): string {
  return value == null ? "—" : value.toFixed(1);
}

const rangeLabels = computed(() => ({
  start: range.value ? formatIsoDay(range.value.start) : "—",
  end: range.value ? formatIsoDay(range.value.end) : "—",
}));

const draftValid = computed(
  () => isIsoDay(draftStart.value) && isIsoDay(draftEnd.value) && draftStart.value <= draftEnd.value
);

function applyDraft() {
  if (!draftValid.value) return;
  if (range.value?.start === draftStart.value && range.value?.end === draftEnd.value) return;
  range.value = { start: draftStart.value, end: draftEnd.value };
  customRange.value = true;
  writeStoredRange(range.value);
  void load();
}

function onDateKeydown(event: KeyboardEvent) {
  if (event.key === "Enter") {
    applyDraft();
    return;
  }
  typing.value = true;
}

function onDatePointerDown() {
  // A pick from the calendar popup sends no key press.
  typing.value = false;
}

function onDateChange() {
  if (!typing.value) applyDraft();
}

function onDateBlur() {
  typing.value = false;
  applyDraft();
}

async function load() {
  const current = ++loadId;
  loading.value = true;
  error.value = null;
  try {
    let active = customRange.value ? range.value : null;
    let plannedRows: PlannedWorkout[];
    if (active) {
      plannedRows = await props.loadPlanned(active.start, active.end);
    } else {
      // The default end is the last session on the calendar, so the window is
      // only known once the planned rows are in. Re-deriving it on every load
      // is what makes a session added past the end show up.
      const start = monthsAgoIso(3);
      plannedRows = await props.loadPlanned(start, addDaysIso(todayIso(), PROBE_DAYS));
      const end = plannedRows.reduce(
        (last, row) => (row.planned_day > last ? row.planned_day : last),
        addDaysIso(todayIso(), MIN_FORECAST_DAYS)
      );
      active = { start, end };
    }
    const [nextWorkouts, nextPmc] = await Promise.all([
      props.loadWorkouts(active.start, active.end),
      props.loadPmc(active.start, active.end),
    ]);
    if (current !== loadId) return;
    range.value = active;
    // Typed fields own the drafts until the athlete clears or stores a range.
    if (!customRange.value) {
      draftStart.value = active.start;
      draftEnd.value = active.end;
    }
    planned.value = plannedRows;
    workouts.value = nextWorkouts;
    pmc.value = nextPmc;
    tablePage.value = 1;
  } catch (e) {
    if (current !== loadId) return;
    error.value = (e as Error).message;
  } finally {
    if (current === loadId) loading.value = false;
  }
}

onMounted(() => {
  const stored = readStoredRange();
  if (stored) {
    range.value = stored;
    draftStart.value = stored.start;
    draftEnd.value = stored.end;
    customRange.value = true;
  }
  void load();
});

defineExpose({ reload: load });
</script>

<template>
  <section class="weekly" aria-labelledby="forecast-weekly-title">
    <div class="section-heading">
      <h2 id="forecast-weekly-title">Fatigue-Fitness</h2>
      <div class="heading-controls">
        <div
          class="segmented"
          role="tablist"
          aria-label="Fatigue-Fitness view"
          @keydown="onSegmentedKeydown"
        >
          <button
            id="forecast-view-chart"
            type="button"
            class="segmented-btn"
            role="tab"
            :tabindex="view === 'chart' ? 0 : -1"
            :class="{ active: view === 'chart' }"
            :aria-selected="view === 'chart'"
            aria-controls="forecast-panel-chart"
            @click="view = 'chart'"
          >
            Chart
          </button>
          <button
            id="forecast-view-table"
            type="button"
            class="segmented-btn"
            role="tab"
            :tabindex="view === 'table' ? 0 : -1"
            :class="{ active: view === 'table' }"
            :aria-selected="view === 'table'"
            aria-controls="forecast-panel-table"
            @click="view = 'table'"
          >
            Table
          </button>
        </div>
        <div v-if="view === 'table'" class="legend-frame" data-dropdown-anchor>
          <ChartLegendSelect title="Fatigue-Fitness" :range="rangeLabels">
            <section class="range-section">
              <h3 class="heading">Date</h3>
              <div class="range-menu">
                <span>From</span>
                <input
                  v-model="draftStart"
                  type="date"
                  :max="draftEnd || undefined"
                  aria-label="From"
                  @keydown="onDateKeydown"
                  @pointerdown="onDatePointerDown"
                  @change="onDateChange"
                  @blur="onDateBlur"
                />
                <span>to</span>
                <input
                  v-model="draftEnd"
                  type="date"
                  :min="draftStart || undefined"
                  aria-label="To"
                  @keydown="onDateKeydown"
                  @pointerdown="onDatePointerDown"
                  @change="onDateChange"
                  @blur="onDateBlur"
                />
              </div>
            </section>
          </ChartLegendSelect>
        </div>
      </div>
    </div>

    <div
      v-if="view === 'chart'"
      id="forecast-panel-chart"
      role="tabpanel"
      aria-labelledby="forecast-view-chart"
    >
      <PmcChart
        :points="pmc?.points ?? []"
        :forecast-start="pmc?.forecast_start"
        :series="visibleSeries"
      >
        <template #selectors>
          <ChartLegendSelect title="Fatigue-Fitness" :range="rangeLabels">
            <section class="range-section">
              <h3 class="heading">Date</h3>
              <div class="range-menu">
                <span>From</span>
                <input
                  v-model="draftStart"
                  type="date"
                  :max="draftEnd || undefined"
                  aria-label="From"
                  @keydown="onDateKeydown"
                  @pointerdown="onDatePointerDown"
                  @change="onDateChange"
                  @blur="onDateBlur"
                />
                <span>to</span>
                <input
                  v-model="draftEnd"
                  type="date"
                  :min="draftStart || undefined"
                  aria-label="To"
                  @keydown="onDateKeydown"
                  @pointerdown="onDatePointerDown"
                  @change="onDateChange"
                  @blur="onDateBlur"
                />
              </div>
            </section>
            <ChartSeriesToggle v-model="visibleSeries" :items="PMC_SERIES" />
          </ChartLegendSelect>
        </template>
        <template v-if="loading || error || !pmc || pmc.points.length === 0" #placeholder>
          <p v-if="loading" class="state chart-placeholder">Loading forecast…</p>
          <p v-else-if="error" class="state chart-placeholder error">{{ error }}</p>
          <p v-else class="state chart-placeholder">
            No TSS data yet for this athlete. Sync some workouts first.
          </p>
        </template>
      </PmcChart>
    </div>

    <p v-else-if="loading" class="state">Loading forecast…</p>
    <p v-else-if="error" class="state error">{{ error }}</p>

    <div
      v-else
      id="forecast-panel-table"
      class="table-wrap"
      role="tabpanel"
      aria-labelledby="forecast-view-table"
    >
      <table>
        <thead>
          <tr>
            <th>Week</th>
            <th class="num">Sessions</th>
            <th class="num">Expected time</th>
            <th class="num">Expected distance</th>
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
          <tr v-for="row in pagedWeeks" :key="row.key">
            <td class="week">{{ weekRange(row) }}</td>
            <td class="num">{{ row.sessions || "—" }}</td>
            <td class="num">{{ row.timeH > 0 ? fmtDuration(row.timeH) : "—" }}</td>
            <td class="num">{{ row.distanceM > 0 ? fmtKm(row.distanceM) : "—" }}</td>
            <td class="num">
              <template v-if="!row.future && row.plannedTss > 0">
                {{ row.completedTss > 0 ? Math.round(row.completedTss) : 0 }} /
                {{ Math.round(row.plannedTss) }}
              </template>
              <template v-else>{{ row.tss > 0 ? Math.round(row.tss) : "—" }}</template>
            </td>
            <td class="num pmc">{{ fmtNum(row.ctl) }}</td>
            <td class="num pmc">{{ fmtNum(row.atl) }}</td>
            <td class="num pmc">{{ fmtNum(row.tsb) }}</td>
          </tr>
        </tbody>
      </table>
      <nav v-if="tablePageCount > 1" class="pagination" aria-label="Fatigue-Fitness weeks pages">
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
.weekly {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-16);
}

.section-heading,
.heading-controls,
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

.heading-controls {
  flex-wrap: wrap;
  gap: var(--numbers-10);
}

.legend-frame {
  display: inline-flex;
  padding: var(--numbers-4) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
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

.range-section {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-12);
  gap: var(--numbers-8);
}

.range-section .heading {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

.range-menu {
  display: flex;
  align-items: center;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-6);
}

.range-menu input {
  width: 0;
  min-width: 0;
  flex: 1;
  padding: var(--numbers-4) var(--numbers-6);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  font-size: var(--text-size-caption);
}

/* Frame matching PmcChart and PowerCurveCompare on the other cards. */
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

@media (width <= 768px) {
  .section-heading {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
