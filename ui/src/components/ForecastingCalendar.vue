<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import type {
  PlannedWorkout,
  PlannedWorkoutCreate,
  RecoveryDay,
  SavedRouteDetail,
  SavedRouteSummary,
  WorkoutSummary,
  WorkoutTemplate,
} from "../lib/api";
import { workoutTss, type ActivityDescriptor } from "../lib/activity";
import { plannedToDraft, workoutToDraft, type CalendarDraftPrefill } from "../lib/calendarDraft";
import type { RouteElevation, RouteLeg } from "../lib/plannedRoute";
import CalendarEntry from "./CalendarEntry.vue";
import RecoveryBattery from "./RecoveryBattery.vue";
import ConfirmDialog from "./ConfirmDialog.vue";
import ResizablePlot from "./ResizablePlot.vue";
import TemplatePickerModal from "./TemplatePickerModal.vue";

const props = defineProps<{
  athleteId: string;
  loadPlanned: (start: string, end: string) => Promise<PlannedWorkout[]>;
  loadWorkouts: (start: string, end: string) => Promise<WorkoutSummary[]>;
  loadRecovery?: (start: string, end: string) => Promise<RecoveryDay[]>;
  loadTemplates: () => Promise<WorkoutTemplate[]>;
  loadPlannedDetail?: (id: number) => Promise<PlannedWorkout>;
  deletePlanned: (id: number) => Promise<void>;
  deleteWorkout: (id: number) => Promise<void>;
  unlinkPlanned: (id: number) => Promise<void>;
  createPlanned: (body: PlannedWorkoutCreate) => Promise<void>;
  loadSavedRoutes?: () => Promise<SavedRouteSummary[]>;
  loadSavedRoute?: (id: number) => Promise<SavedRouteDetail>;
  routeLeg?: RouteLeg;
  routeElevation?: RouteElevation;
  ftpWatts?: number | null;
  mapWatts?: number | null;
  perKg?: boolean;
  weightKg?: number | null;
}>();

const emit = defineEmits<{
  openActivity: [activity: ActivityDescriptor, activities: ActivityDescriptor[]];
  /** A session was added or removed, so anything derived from the plan is stale. */
  changed: [];
}>();

/** Row geometry, applied to the grid inline so the scroll maths stay exact. */
const WEEK_HEAD_HEIGHT = 26;
const GRID_GAP = 1;
const MOBILE_QUERY = "(width <= 800px)";
const MOBILE_ADD_SLOT_HEIGHT = 24; // --numbers-24, touch target on the stacked agenda
/** Day chrome, in pixels, mirroring the cell tokens below. */
const CELL_PADDING_Y = 6; // --numbers-6, top and bottom
const CELL_GAP = 4; // --numbers-4, between head, entry list and add slot
const DAY_HEAD_HEIGHT = 21; // --text-size-control line box
const CHIP_GAP = 2; // --numbers-2, between entries
const ADD_SLOT_HEIGHT = 22; // --numbers-22
/** One CalendarEntry; remeasured from the DOM once entries are on screen. */
const ENTRY_HEIGHT = 40;
/** Beyond this many sessions a day scrolls instead of growing its week. */
const MAX_VISIBLE_ENTRIES = 3;
const SEED_WEEKS_BACK = 4;
const SEED_WEEKS_AHEAD = 8;
const GROW_WEEKS = 8;
/** How close to an end the top week gets before more weeks are pulled in. */
const EDGE_ROWS = 2;

const planned = ref<PlannedWorkout[]>([]);
const workouts = ref<WorkoutSummary[]>([]);
const recoveryDays = ref<RecoveryDay[]>([]);
const weekStarts = ref<string[]>([]);
const anchorIndex = ref(0);
const initialLoading = ref(true);
const error = ref<string | null>(null);
const pickerDay = ref<string | null>(null);
const pickerPrefill = ref<CalendarDraftPrefill | null>(null);
const pendingDelete = ref<PendingDelete | null>(null);
const entryHeight = ref(ENTRY_HEIGHT);
const isNarrow = ref(
  typeof window !== "undefined" && window.matchMedia?.(MOBILE_QUERY).matches === true
);
const scroller = ref<HTMLElement | null>(null);
let narrowMql: MediaQueryList | null = null;
let growing = false;
let scrollFrame = 0;

const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];
const MONTH_SHORT = MONTH_NAMES.map((name) => name.slice(0, 3));
const WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

type PendingDelete =
  | { kind: "planned"; plannedId: number; label: string }
  | { kind: "actual"; workoutId: number; label: string }
  | { kind: "matched"; plannedId: number; workoutId: number; label: string };

function pad(n: number): string {
  return String(n).padStart(2, "0");
}
function iso(y: number, m0: number, d: number): string {
  return `${y}-${pad(m0 + 1)}-${pad(d)}`;
}
function isoOf(date: Date): string {
  return iso(date.getFullYear(), date.getMonth(), date.getDate());
}
function parseIso(value: string): Date {
  const [y, m, d] = value.split("-").map(Number);
  return new Date(y, m - 1, d);
}
function addDaysIso(value: string, days: number): string {
  const date = parseIso(value);
  date.setDate(date.getDate() + days);
  return isoOf(date);
}
function mondayOf(date: Date): string {
  const copy = new Date(date);
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7));
  return isoOf(copy);
}

const isoToday = computed(() => isoOf(new Date()));

/** Sessions shown on a day; a plan and the ride that matched it count once. */
function dayEntryCount(day: string): number {
  return (plannedByDay.value.get(day)?.length ?? 0) + unmatchedWorkouts(day).length;
}

/** On mobile the agenda starts at the anchor week, so the header matches the list. */
const renderedWeeks = computed(() =>
  isNarrow.value ? weekStarts.value.slice(anchorIndex.value) : weekStarts.value
);

/** Stacked mobile days grow with every entry instead of scrolling in-cell. */
const dayHeights = computed<number[]>(() => {
  const out: number[] = [];
  for (const week of renderedWeeks.value) {
    for (let i = 0; i < 7; i++) {
      const count = dayEntryCount(addDaysIso(week, i));
      const entries = count * entryHeight.value + Math.max(count - 1, 0) * CHIP_GAP;
      out.push(
        2 * CELL_PADDING_Y + DAY_HEAD_HEIGHT + 2 * CELL_GAP + MOBILE_ADD_SLOT_HEIGHT + entries
      );
    }
  }
  return out;
});

/** Every week is as tall as its busiest day, up to the in-cell scroll cap. */
const rowHeights = computed<number[]>(() => {
  if (isNarrow.value) {
    return renderedWeeks.value.map((_, weekIndex) => {
      let total = 0;
      for (let i = 0; i < 7; i++) total += dayHeights.value[weekIndex * 7 + i] ?? 0;
      return total + 7 * GRID_GAP;
    });
  }
  return renderedWeeks.value.map((week) => {
    let busiest = 0;
    for (let i = 0; i < 7; i++) {
      busiest = Math.max(busiest, dayEntryCount(addDaysIso(week, i)));
    }
    const shown = Math.min(busiest, MAX_VISIBLE_ENTRIES);
    const entries = shown * entryHeight.value + Math.max(shown - 1, 0) * CHIP_GAP;
    const addSlot = ADD_SLOT_HEIGHT;
    return 2 * CELL_PADDING_Y + DAY_HEAD_HEIGHT + 2 * CELL_GAP + addSlot + entries;
  });
});

/** Scroll offset of each week, since the rows no longer share a stride. */
const rowOffsets = computed<number[]>(() => {
  const out: number[] = [];
  const narrow = isNarrow.value;
  let acc = narrow ? 0 : GRID_GAP;
  for (const height of rowHeights.value) {
    out.push(acc);
    acc += height + (narrow ? 0 : GRID_GAP);
  }
  return out;
});

const gridStyle = computed(() => {
  const rows = isNarrow.value
    ? dayHeights.value.map((height) => `${height}px`)
    : [`${WEEK_HEAD_HEIGHT}px`, ...rowHeights.value.map((height) => `${height}px`)];
  return {
    gap: `${GRID_GAP}px`,
    gridTemplateRows: rows.join(" "),
  };
});

// Both layouts title the majority month of the same visible window, so stepping
// a week gives the same heading on a phone and a desktop.
const monthLabel = computed(() => {
  const weeks = weekStarts.value;
  if (!weeks.length) return "";
  const index = Math.min(Math.max(anchorIndex.value, 0), weeks.length - 1);
  const span = isNarrow.value ? 4 : Math.max(1, visibleRows());
  const counts = new Map<string, { year: number; month: number; days: number }>();
  for (let offset = 0; offset < span; offset++) {
    const week = weeks[index + offset];
    if (!week) break;
    for (let day = 0; day < 7; day++) {
      const date = parseIso(addDaysIso(week, day));
      const key = `${date.getFullYear()}-${date.getMonth()}`;
      const bucket = counts.get(key) ?? {
        year: date.getFullYear(),
        month: date.getMonth(),
        days: 0,
      };
      bucket.days++;
      counts.set(key, bucket);
    }
  }
  let best: { year: number; month: number; days: number } | null = null;
  for (const bucket of counts.values()) {
    if (!best || bucket.days > best.days) best = bucket;
  }
  return best ? `${MONTH_NAMES[best.month]} ${best.year}` : "";
});

interface Cell {
  iso: string;
  label: string;
  weekday: string;
  isToday: boolean;
  isPast: boolean;
}
const cells = computed<Cell[]>(() => {
  const todayIso = isoToday.value;
  const out: Cell[] = [];
  for (const week of renderedWeeks.value) {
    for (let i = 0; i < 7; i++) {
      const date = parseIso(addDaysIso(week, i));
      const day = date.getDate();
      out.push({
        iso: isoOf(date),
        // Only the 1st carries a month, since a rolling list has no month header.
        label: day === 1 ? `${MONTH_SHORT[date.getMonth()]} 1` : String(day),
        weekday: WEEKDAY_LABELS[i],
        isToday: isoOf(date) === todayIso,
        isPast: isoOf(date) < todayIso,
      });
    }
  }
  return out;
});

function mergeRows<T>(current: T[], incoming: T[], key: (row: T) => number): T[] {
  const byId = new Map(current.map((row) => [key(row), row]));
  for (const row of incoming) byId.set(key(row), row);
  return [...byId.values()];
}

async function loadSpan(start: string, end: string, replace = false) {
  error.value = null;
  try {
    const [nextPlanned, nextWorkouts, nextRecovery] = await Promise.all([
      props.loadPlanned(start, end),
      props.loadWorkouts(start, end),
      props.loadRecovery ? props.loadRecovery(start, end) : Promise.resolve([]),
    ]);
    planned.value = replace ? nextPlanned : mergeRows(planned.value, nextPlanned, (row) => row.id);
    workouts.value = replace
      ? nextWorkouts
      : mergeRows(workouts.value, nextWorkouts, (row) => row.workout_id);
    recoveryDays.value = replace ? nextRecovery : mergeRecovery(recoveryDays.value, nextRecovery);
  } catch (e) {
    error.value = (e as Error).message;
  }
  await nextTick();
  measureEntryHeight();
}

function mergeRecovery(current: RecoveryDay[], incoming: RecoveryDay[]): RecoveryDay[] {
  const byDay = new Map(current.map((row) => [row.date, row]));
  for (const row of incoming) byDay.set(row.date, row);
  return [...byDay.values()];
}

/** Fonts and wrapping decide the real entry height, so trust the painted DOM. */
function measureEntryHeight() {
  const entries = scroller.value?.querySelectorAll(".entry");
  if (!entries?.length) return;
  let max = 0;
  for (const el of entries) {
    max = Math.max(max, el.getBoundingClientRect().height);
  }
  if (max > 0) entryHeight.value = Math.ceil(max);
}

function spanBounds(): { start: string; end: string } {
  const first = weekStarts.value[0];
  const last = weekStarts.value[weekStarts.value.length - 1];
  return { start: first, end: addDaysIso(last, 6) };
}

/**
 * Scroll offset of a week. The weekday row is pinned over the top of the
 * viewport, so a week stops one header short of its own top edge — otherwise
 * the row covers the day numbers.
 */
function weekOffset(index: number): number {
  return rowOffsets.value[index] ?? GRID_GAP;
}

function scrollToIndex(index: number, instant = false) {
  anchorIndex.value = index;
  const el = scroller.value;
  if (!el) return;
  // The first positioning would otherwise animate up from the very first week.
  if (instant) el.style.scrollBehavior = "auto";
  el.scrollTop = weekOffset(index);
  if (instant) el.style.scrollBehavior = "";
}

async function growEarlier() {
  const first = weekStarts.value[0];
  const added = Array.from({ length: GROW_WEEKS }, (_, i) =>
    addDaysIso(first, -7 * (GROW_WEEKS - i))
  );
  weekStarts.value = [...added, ...weekStarts.value];
  anchorIndex.value += GROW_WEEKS;
  // The new rows sit above the viewport, so keep the same week under the header.
  await nextTick();
  scrollToIndex(anchorIndex.value, true);
  await loadSpan(added[0], addDaysIso(first, -1));
  // Their sessions only land now, and that is what settles their heights.
  scrollToIndex(anchorIndex.value, true);
}

async function growLater() {
  const last = weekStarts.value[weekStarts.value.length - 1];
  const added = Array.from({ length: GROW_WEEKS }, (_, i) => addDaysIso(last, 7 * (i + 1)));
  weekStarts.value = [...weekStarts.value, ...added];
  await loadSpan(added[0], addDaysIso(added[added.length - 1], 6));
}

function visibleRows(): number {
  const height = scroller.value?.clientHeight ?? 0;
  let filled = 0;
  let rows = 0;
  for (let i = anchorIndex.value; i < rowHeights.value.length && filled < height; i++) {
    filled += rowHeights.value[i] + GRID_GAP;
    rows++;
  }
  return Math.max(1, rows);
}

async function ensureBuffer() {
  if (growing) return;
  growing = true;
  try {
    if (anchorIndex.value < EDGE_ROWS) {
      await growEarlier();
    } else if (anchorIndex.value + visibleRows() + EDGE_ROWS > weekStarts.value.length) {
      await growLater();
    }
  } finally {
    growing = false;
  }
}

/** The week whose top edge sits closest to the top of the viewport. */
function nearestWeek(top: number): number {
  const offsets = rowOffsets.value;
  let best = 0;
  for (let i = 1; i < offsets.length; i++) {
    if (Math.abs(offsets[i] - top) > Math.abs(offsets[best] - top)) break;
    best = i;
  }
  return best;
}

function onScroll() {
  if (scrollFrame) return;
  scrollFrame = requestAnimationFrame(() => {
    scrollFrame = 0;
    const index = nearestWeek(scroller.value?.scrollTop ?? 0);
    anchorIndex.value = Math.min(Math.max(index, 0), weekStarts.value.length - 1);
    void ensureBuffer();
  });
}

async function shiftWeek(delta: number) {
  let target = anchorIndex.value + delta;
  while (target < 0) {
    await growEarlier();
    target += GROW_WEEKS;
  }
  while (target > weekStarts.value.length - 1) {
    await growLater();
  }
  scrollToIndex(target);
}

async function goToday() {
  const week = mondayOf(new Date());
  let index = weekStarts.value.indexOf(week);
  while (index < 0) {
    if (week < weekStarts.value[0]) await growEarlier();
    else await growLater();
    index = weekStarts.value.indexOf(week);
  }
  anchorIndex.value = index;
  if (isNarrow.value) {
    await nextTick();
    scroller.value?.querySelector(".cell.today")?.scrollIntoView({ block: "center" });
    return;
  }
  scrollToIndex(index);
}

async function seed() {
  const thisWeek = mondayOf(new Date());
  weekStarts.value = Array.from({ length: SEED_WEEKS_BACK + SEED_WEEKS_AHEAD + 1 }, (_, i) =>
    addDaysIso(thisWeek, 7 * (i - SEED_WEEKS_BACK))
  );
  const { start, end } = spanBounds();
  await loadSpan(start, end, true);
  initialLoading.value = false;
  await nextTick();
  scrollToIndex(SEED_WEEKS_BACK, true);
}

function onNarrowChange(event: MediaQueryListEvent) {
  isNarrow.value = event.matches;
  void nextTick(() => scrollToIndex(anchorIndex.value, true));
}

onMounted(() => {
  narrowMql = window.matchMedia?.(MOBILE_QUERY) ?? null;
  narrowMql?.addEventListener("change", onNarrowChange);
  void seed();
});
watch(
  () => props.athleteId,
  () => {
    initialLoading.value = true;
    void seed();
  }
);

const plannedByDay = computed(() => {
  const m = new Map<string, PlannedWorkout[]>();
  for (const p of planned.value) {
    if (!m.has(p.planned_day)) m.set(p.planned_day, []);
    m.get(p.planned_day)!.push(p);
  }
  return m;
});
const workoutsByDay = computed(() => {
  const m = new Map<string, WorkoutSummary[]>();
  for (const w of workouts.value) {
    if (!w.workout_day) continue;
    if (!m.has(w.workout_day)) m.set(w.workout_day, []);
    m.get(w.workout_day)!.push(w);
  }
  return m;
});

const activityDescriptors = computed<ActivityDescriptor[]>(() => {
  const linkedWorkoutIds = new Set(
    planned.value.map((row) => row.completed_workout_id).filter((id): id is number => id != null)
  );
  const descriptors: ActivityDescriptor[] = planned.value.map((row) => ({
    key: `planned-${row.id}`,
    kind: "planned",
    athleteId: props.athleteId,
    plannedId: row.id,
    workoutId: row.completed_workout_id,
    day: row.planned_day,
    title: planLabel(row),
    group: row.template_group,
  }));
  for (const row of workouts.value) {
    if (!row.workout_day || linkedWorkoutIds.has(row.workout_id)) continue;
    descriptors.push({
      key: `workout-${row.workout_id}`,
      kind: "workout",
      athleteId: props.athleteId,
      workoutId: row.workout_id,
      day: row.workout_day,
      title: row.title || row.sport || "Workout",
      group: row.template_group,
    });
  }
  return descriptors.sort((a, b) => a.day.localeCompare(b.day) || a.key.localeCompare(b.key));
});

function planLabel(p: PlannedWorkout): string {
  return p.snapshot_name ?? p.template_name ?? "Planned";
}

const deleteMessage = computed(() => {
  const pending = pendingDelete.value;
  if (!pending) return "";
  if (pending.kind === "matched") {
    return `Unlink "${pending.label}" from the completed ride? The ride stays on the calendar.`;
  }
  return `Are you sure you want to remove "${pending.label}"?`;
});
const workoutsById = computed(() => {
  const map = new Map<number, WorkoutSummary>();
  for (const w of workouts.value) map.set(w.workout_id, w);
  return map;
});

const recoveryByDay = computed(() => {
  const map = new Map<string, RecoveryDay>();
  for (const row of recoveryDays.value) map.set(row.date, row);
  return map;
});

function workoutById(id: number | null): WorkoutSummary | undefined {
  if (id == null) return undefined;
  return workoutsById.value.get(id);
}
function rideDistance(w: WorkoutSummary | undefined): number | null {
  return w?.distance_actual_m ?? w?.distance_planned_m ?? null;
}
function rideDuration(w: WorkoutSummary | undefined): number | null {
  return w?.total_time_actual_h ?? w?.total_time_planned_h ?? null;
}
function rideTss(w: WorkoutSummary | undefined): number | null {
  return w ? workoutTss(w) : null;
}
function matchedMetrics(p: PlannedWorkout) {
  const ride = workoutById(p.completed_workout_id);
  return {
    distanceM: rideDistance(ride) ?? p.estimated_distance_m,
    durationH: rideDuration(ride) ?? p.estimated_duration_h,
    tss: rideTss(ride) ?? p.estimated_tss,
  };
}

function unmatchedWorkouts(day: string): WorkoutSummary[] {
  const linked = new Set(
    (plannedByDay.value.get(day) ?? [])
      .map((p) => p.completed_workout_id)
      .filter((id): id is number => id != null)
  );
  return (workoutsByDay.value.get(day) ?? []).filter((w) => !linked.has(w.workout_id));
}
function unmatchedPlans(day: string): PlannedWorkout[] {
  return (plannedByDay.value.get(day) ?? []).filter((p) => p.completed_workout_id == null);
}
function matchedPlans(day: string): PlannedWorkout[] {
  return (plannedByDay.value.get(day) ?? []).filter((p) => p.completed_workout_id != null);
}

function recoveryForDay(day: string): RecoveryDay | undefined {
  return recoveryByDay.value.get(day);
}

onBeforeUnmount(() => {
  narrowMql?.removeEventListener("change", onNarrowChange);
  if (scrollFrame) {
    cancelAnimationFrame(scrollFrame);
    scrollFrame = 0;
  }
});

function recoveryActivity(row: RecoveryDay): ActivityDescriptor {
  return {
    key: `recovery-${row.date}`,
    kind: "recovery",
    athleteId: props.athleteId,
    date: row.date,
    day: row.date,
    title: "Recovery",
  };
}

function openRecovery(row: RecoveryDay) {
  const activities = recoveryDays.value
    .slice()
    .sort((a, b) => a.date.localeCompare(b.date))
    .map(recoveryActivity);
  emit("openActivity", recoveryActivity(row), activities);
}

function plannedActivity(row: PlannedWorkout): ActivityDescriptor {
  return activityDescriptors.value.find((item) => item.key === `planned-${row.id}`)!;
}
function workoutActivity(row: WorkoutSummary): ActivityDescriptor {
  return activityDescriptors.value.find((item) => item.key === `workout-${row.workout_id}`)!;
}
function openActivity(activity: ActivityDescriptor) {
  emit("openActivity", activity, activityDescriptors.value);
}

function openPicker(day: string) {
  pickerPrefill.value = null;
  pickerDay.value = day;
}

function onCellClick(c: Cell) {
  openPicker(c.iso);
}

function addPlannedForToday() {
  openPicker(isoToday.value);
}

function closePicker() {
  pickerDay.value = null;
  pickerPrefill.value = null;
}

async function requestDuplicatePlanned(p: PlannedWorkout) {
  const full = props.loadPlannedDetail ? await props.loadPlannedDetail(p.id) : p;
  pickerPrefill.value = plannedToDraft(full);
  pickerDay.value = p.planned_day;
}

function requestDuplicateActual(w: WorkoutSummary) {
  if (!w.workout_day) return;
  pickerPrefill.value = workoutToDraft(w);
  pickerDay.value = w.workout_day;
}
async function reloadSpan() {
  const { start, end } = spanBounds();
  await loadSpan(start, end, true);
  // A week that gained or lost a session changed height, so re-pin the anchor.
  scrollToIndex(anchorIndex.value, true);
}
async function onCreated() {
  closePicker();
  await reloadSpan();
  emit("changed");
}

function requestRemovePlanned(p: PlannedWorkout) {
  pendingDelete.value = { kind: "planned", plannedId: p.id, label: planLabel(p) };
}
function requestRemoveActual(w: WorkoutSummary) {
  pendingDelete.value = { kind: "actual", workoutId: w.workout_id, label: w.title || "Workout" };
}
function requestRemoveMatched(p: PlannedWorkout) {
  if (p.completed_workout_id == null) return;
  pendingDelete.value = {
    kind: "matched",
    plannedId: p.id,
    workoutId: p.completed_workout_id,
    label: planLabel(p),
  };
}

async function confirmDelete() {
  const pending = pendingDelete.value;
  pendingDelete.value = null;
  if (!pending) return;
  try {
    if (pending.kind === "planned") {
      await props.deletePlanned(pending.plannedId);
    } else if (pending.kind === "actual") {
      await props.deleteWorkout(pending.workoutId);
    } else {
      await props.unlinkPlanned(pending.plannedId);
    }
    await reloadSpan();
    emit("changed");
  } catch (e) {
    error.value = (e as Error).message;
  }
}

defineExpose({ reload: reloadSpan });
</script>

<template>
  <div class="forecast-cal">
    <header class="cal-head">
      <div class="cal-nav">
        <button type="button" class="nav-btn" aria-label="Previous week" @click="shiftWeek(-1)">
          ‹
        </button>
        <h2 class="cal-title">{{ monthLabel }}</h2>
        <button type="button" class="nav-btn" aria-label="Next week" @click="shiftWeek(1)">
          ›
        </button>
        <button type="button" class="today-btn" @click="goToday">Today</button>
      </div>
      <button type="button" class="add-planned-btn" @click="addPlannedForToday">
        <i class="fa-solid fa-plus" aria-hidden="true" />
        <span>Add planned workout</span>
      </button>
    </header>
    <p v-if="initialLoading" class="state-line">Loading calendar…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>
    <ResizablePlot storage-key="planning-calendar" label="Resize calendar height">
      <div ref="scroller" class="grid-scroll" @scroll="onScroll">
        <div class="grid" :style="gridStyle">
          <div v-for="w in WEEKDAY_LABELS" :key="w" class="grid-head">{{ w }}</div>
          <div
            v-for="c in cells"
            :key="c.iso"
            class="cell"
            :class="{ today: c.isToday, past: c.isPast }"
          >
            <div class="cell-head">
              <span class="cell-day"
                ><span class="cell-weekday">{{ c.weekday }}&#32;</span>{{ c.label }}</span
              >
              <RecoveryBattery
                v-if="recoveryForDay(c.iso)"
                :status="recoveryForDay(c.iso)!.nightly_recharge_status ?? 0"
                clickable
                show-score
                @open="openRecovery(recoveryForDay(c.iso)!)"
              />
            </div>
            <div class="chips">
              <CalendarEntry
                v-for="p in matchedPlans(c.iso)"
                :key="`m-${p.id}`"
                kind="matched"
                :label="planLabel(p)"
                :distance-m="matchedMetrics(p).distanceM"
                :duration-h="matchedMetrics(p).durationH"
                :tss="matchedMetrics(p).tss"
                :group="p.template_group"
                @open="openActivity(plannedActivity(p))"
                @duplicate="requestDuplicatePlanned(p)"
                @remove="requestRemoveMatched(p)"
              />
              <CalendarEntry
                v-for="p in unmatchedPlans(c.iso)"
                :key="`p-${p.id}`"
                kind="planned"
                :label="planLabel(p)"
                :distance-m="p.estimated_distance_m"
                :duration-h="p.estimated_duration_h"
                :tss="p.estimated_tss"
                :group="p.template_group"
                @open="openActivity(plannedActivity(p))"
                @duplicate="requestDuplicatePlanned(p)"
                @remove="requestRemovePlanned(p)"
              />
              <CalendarEntry
                v-for="w in unmatchedWorkouts(c.iso)"
                :key="`w-${w.workout_id}`"
                kind="actual"
                :label="w.title || 'Workout'"
                :distance-m="rideDistance(w)"
                :duration-h="rideDuration(w)"
                :tss="rideTss(w)"
                :group="w.template_group"
                @open="openActivity(workoutActivity(w))"
                @duplicate="requestDuplicateActual(w)"
                @remove="requestRemoveActual(w)"
              />
            </div>
            <button
              type="button"
              class="add-slot"
              :aria-label="`Add workout on ${c.iso}`"
              title="Add workout"
              @click.stop="onCellClick(c)"
            >
              <i class="fa-solid fa-plus" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </ResizablePlot>
    <TemplatePickerModal
      :open="pickerDay != null"
      :day="pickerDay"
      :prefill="pickerPrefill"
      :load-templates="loadTemplates"
      :create-planned="createPlanned"
      :load-saved-routes="loadSavedRoutes"
      :load-saved-route="loadSavedRoute"
      :route-leg="routeLeg"
      :route-elevation="routeElevation"
      :ftp-watts="ftpWatts"
      :map-watts="mapWatts"
      :per-kg="perKg"
      :weight-kg="weightKg"
      @cancel="closePicker"
      @created="onCreated"
    />
    <ConfirmDialog
      :open="pendingDelete != null"
      title="Remove workout"
      :message="deleteMessage"
      confirm-text="Remove"
      @cancel="pendingDelete = null"
      @confirm="confirmDelete"
    />
  </div>
</template>

<style scoped>
.forecast-cal {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.cal-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.cal-nav {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-6);
}

.cal-title {
  min-width: 9rem;
  margin: 0;
  font-size: var(--text-size-base);
  font-weight: var(--font-weight-semibold);
  text-align: center;
}

.nav-btn,
.today-btn {
  padding: var(--numbers-4) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
}

.add-planned-btn {
  display: inline-flex;
  align-items: center;
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--background-brand);
  border-radius: var(--radius-md);
  background: var(--background-brand);
  color: var(--content-on-brand);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-6);
}

.add-planned-btn:hover {
  border-color: var(--background-brand-hover);
  background: var(--background-brand-hover);
}

/* The handle sets the viewport; fixed-height weeks scroll inside it. */
.grid-scroll {
  overflow: auto;
  height: var(--chart-height, clamp(420px, 60vh, 640px));
  box-sizing: border-box;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--border-primary);
  overscroll-behavior: contain;
  scroll-behavior: smooth;
}

/* Row height, header height and gap come from the script so the scroll maths
 * and the layout cannot drift apart. */
.grid {
  display: grid;
  min-width: 44rem;
  grid-template-columns: repeat(7, minmax(0, 1fr));
}

.grid-head {
  position: sticky;
  z-index: 1;
  top: 0;
  display: flex;
  align-items: center;
  padding: 0 var(--numbers-8);
  background: var(--background-tertiary);
  color: var(--content-tertiary);
  font-size: var(--text-size-overline);
  text-transform: uppercase;
}

.cell-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-4);
}

.cell-weekday {
  display: none;
}

/* An empty slot that only shows up when the day is hovered or focused, so the
 * grid stays quiet until there is somewhere to drop a session. */
.add-slot {
  display: flex;
  min-height: var(--numbers-22);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) dashed var(--border-secondary);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font-size: var(--text-size-caption);
  opacity: 0;
}

.add-slot:hover,
.add-slot:focus-visible {
  border-color: var(--border-brand);
  color: var(--content-primary);
  opacity: 1;
}

.add-slot:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.cell:hover .add-slot,
.cell:focus-within .add-slot {
  opacity: 1;
}

@media (hover: none) {
  .add-slot {
    opacity: 1;
  }
}

.cell {
  display: flex;
  min-height: 0;
  flex-direction: column;
  padding: var(--numbers-6) var(--numbers-8);
  background: var(--background-primary);
  gap: var(--numbers-4);
}

.cell.past {
  background: var(--background-secondary);
}

.cell.today {
  outline: var(--stroke-width-lg) solid var(--color-brand);
  outline-offset: calc(var(--numbers-2) * -1);
}

/* A busy day scrolls inside its cell rather than stretching the whole grid;
 * the add slot sits outside this box so it stays reachable while scrolling. */
.chips {
  display: flex;
  overflow: hidden auto;
  min-height: 0;
  flex: 1 1 auto;
  flex-direction: column;
  gap: var(--numbers-2);
}

/* Native scrollbars, tinted to match the SimpleBar ones elsewhere. */
.grid-scroll,
.chips {
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
  scrollbar-width: thin;
}

.grid-scroll::-webkit-scrollbar,
.chips::-webkit-scrollbar {
  width: var(--numbers-11);
}

.grid-scroll::-webkit-scrollbar-track,
.chips::-webkit-scrollbar-track {
  background: var(--scrollbar-track);
}

.grid-scroll::-webkit-scrollbar-thumb,
.chips::-webkit-scrollbar-thumb {
  border: var(--stroke-width-lg) solid transparent;
  border-radius: var(--radius-lg);
  background: var(--scrollbar-thumb);
  background-clip: content-box;
}

.grid-scroll::-webkit-scrollbar-thumb:hover,
.chips::-webkit-scrollbar-thumb:hover {
  background-color: var(--scrollbar-thumb-hover);
}

.state-line {
  margin: 0;
}

.error {
  color: var(--content-negative);
}

@media (width <= 800px) {
  .cal-head {
    position: sticky;
    z-index: 5;
    top: 0;
    flex-wrap: wrap;
    padding: var(--numbers-4) 0;
    background: var(--background-primary);
  }

  .cal-nav {
    min-width: 0;
    flex-wrap: wrap;
  }

  .cal-title {
    min-width: 0;
    flex: 1 1 auto;
  }

  .grid-scroll {
    overflow: visible;
    height: auto;
  }

  .forecast-cal :deep(.resize-handle) {
    display: none;
  }

  .grid {
    min-width: 0;
    grid-template-columns: 1fr;
  }

  .grid-head {
    display: none;
  }

  .cell-weekday {
    display: inline;
    margin-right: var(--numbers-4);
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-medium);
  }

  .chips {
    overflow: visible;
    flex: 0 0 auto;
  }

  .add-slot {
    min-height: var(--numbers-24);
  }
}
</style>
