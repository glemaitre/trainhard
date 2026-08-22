<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import Simplebar from 'simplebar-vue'
import type { AthletePmc, PmcPoint, WorkoutSummary } from '../lib/api'
import { sportIcon, fmtDuration, fmtKm } from '../lib/format'

const props = withDefaults(
  defineProps<{
    athleteId: string
    mode?: 'month' | 'weeks'
    loadWorkouts: (start: string, end: string) => Promise<WorkoutSummary[]>
    loadPmc: (start: string, end: string) => Promise<AthletePmc>
  }>(),
  { mode: 'month' },
)

const today = new Date()

// Per-athlete cursor persisted in the current browser session.
function storageKey(athleteId: string): string {
  return `trainhard.calendar.${athleteId}`
}
interface StoredCursor {
  year: number
  month: number
}
function loadStoredCursor(athleteId: string): StoredCursor {
  try {
    const raw = sessionStorage.getItem(storageKey(athleteId))
    if (raw) {
      const parsed = JSON.parse(raw) as {
        year?: unknown
        month?: unknown
      }
      const yearOk =
        typeof parsed.year === 'number' && Number.isInteger(parsed.year)
      const monthOk =
        typeof parsed.month === 'number' &&
        parsed.month >= 0 &&
        parsed.month <= 11
      if (yearOk && monthOk) {
        return {
          year: parsed.year as number,
          month: parsed.month as number,
        }
      }
    }
  } catch {
    /* ignore disabled storage */
  }
  return { year: today.getFullYear(), month: today.getMonth() }
}

const initial = loadStoredCursor(props.athleteId)
const cursorYear = ref(initial.year)
const cursorMonth = ref(initial.month)

const workouts = ref<WorkoutSummary[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const pmcByDay = ref<Map<string, PmcPoint>>(new Map())
const pmcLoading = ref(false)
const pmcError = ref<string | null>(null)

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]
const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function pad(n: number): string {
  return String(n).padStart(2, '0')
}
function isoDate(y: number, m0: number, d: number): string {
  return `${y}-${pad(m0 + 1)}-${pad(d)}`
}
function daysInMonth(y: number, m0: number): number {
  return new Date(y, m0 + 1, 0).getDate()
}
function dowMon(d: Date): number {
  return (d.getDay() + 6) % 7
}

interface Cell {
  date: string
  day: number
  inMonth: boolean
  isToday: boolean
  workouts: WorkoutSummary[]
}

const grid = computed<Cell[]>(() => {
  const y = cursorYear.value
  const m = cursorMonth.value
  const first = new Date(y, m, 1)
  const lead = dowMon(first)
  const total = daysInMonth(y, m)
  const prevTotal = daysInMonth(y, m - 1)

  const byDate = new Map<string, WorkoutSummary[]>()
  for (const w of workouts.value) {
    if (!w.workout_day) continue
    const list = byDate.get(w.workout_day) ?? []
    list.push(w)
    byDate.set(w.workout_day, list)
  }

  const todayIso = isoDate(today.getFullYear(), today.getMonth(), today.getDate())
  const cells: Cell[] = []

  for (let i = lead - 1; i >= 0; i--) {
    const day = prevTotal - i
    const prevY = m === 0 ? y - 1 : y
    const prevM = m === 0 ? 11 : m - 1
    const iso = isoDate(prevY, prevM, day)
    cells.push({
      date: iso, day, inMonth: false, isToday: false,
      workouts: byDate.get(iso) ?? [],
    })
  }
  for (let d = 1; d <= total; d++) {
    const iso = isoDate(y, m, d)
    cells.push({
      date: iso, day: d, inMonth: true, isToday: iso === todayIso,
      workouts: byDate.get(iso) ?? [],
    })
  }
  while (cells.length % 7 !== 0 || cells.length < 42) {
    const last = cells[cells.length - 1]
    const next = new Date(last.date)
    next.setDate(next.getDate() + 1)
    const iso = isoDate(next.getFullYear(), next.getMonth(), next.getDate())
    cells.push({
      date: iso, day: next.getDate(), inMonth: false, isToday: false,
      workouts: byDate.get(iso) ?? [],
    })
    if (cells.length >= 42) break
  }
  return cells
})

// Date range covered by the visible 42-cell grid.
const gridRange = computed(() => {
  const cells = grid.value
  if (cells.length === 0) {
    return { start: '', end: '' }
  }
  return { start: cells[0].date, end: cells[cells.length - 1].date }
})

async function load() {
  loading.value = true
  error.value = null
  try {
    // Fetch the full 42-day grid range, not just the cursor month, so
    // leading / trailing weeks are populated for both Month and Weeks views.
    const { start, end } = gridRange.value
    workouts.value = await props.loadWorkouts(start, end)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function loadPmcIfNeeded() {
  if (props.mode !== 'weeks') return
  const { start, end } = gridRange.value
  if (!start || !end) return
  pmcLoading.value = true
  pmcError.value = null
  try {
    const data: AthletePmc = await props.loadPmc(start, end)
    const m = new Map<string, PmcPoint>()
    for (const p of data.points) m.set(p.day, p)
    pmcByDay.value = m
  } catch (e) {
    pmcError.value = (e as Error).message
  } finally {
    pmcLoading.value = false
  }
}

function shiftMonth(delta: number) {
  const d = new Date(cursorYear.value, cursorMonth.value + delta, 1)
  cursorYear.value = d.getFullYear()
  cursorMonth.value = d.getMonth()
}
function goToday() {
  cursorYear.value = today.getFullYear()
  cursorMonth.value = today.getMonth()
}

watch(
  [() => props.athleteId, cursorYear, cursorMonth, () => props.mode],
  ([aid, y, m]) => {
    try {
      sessionStorage.setItem(
        storageKey(aid),
        JSON.stringify({ year: y, month: m }),
      )
    } catch {
      /* ignore */
    }
    load()
    loadPmcIfNeeded()
  },
  { immediate: false },
)

watch(
  () => props.athleteId,
  (aid) => {
    const c = loadStoredCursor(aid)
    cursorYear.value = c.year
    cursorMonth.value = c.month
  },
)

onMounted(async () => {
  await load()
  await loadPmcIfNeeded()
})

// --- Weekly aggregation ---

interface WeekRow {
  weekKey: string
  startIso: string
  endIso: string
  rangeLabel: string
  workoutCount: number
  totalTimeH: number
  totalDistanceM: number
  totalElevM: number
  totalTSS: number
  ctl: number | null
  atl: number | null
  tsb: number | null
}

function fmtIsoShort(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (!m) return iso
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function actualOrPlanned(w: WorkoutSummary, kind: 'time' | 'dist' | 'tss'): number {
  if (kind === 'time') return w.total_time_actual_h ?? w.total_time_planned_h ?? 0
  if (kind === 'dist') return w.distance_actual_m ?? w.distance_planned_m ?? 0
  return w.tss_actual ?? w.tss_planned ?? 0
}

const weeks = computed<WeekRow[]>(() => {
  const out: WeekRow[] = []
  const cells = grid.value
  for (let i = 0; i + 6 < cells.length; i += 7) {
    const row = cells.slice(i, i + 7)
    const ws = row.flatMap((c) => c.workouts)
    // Pick the latest day of the week that has PMC data.
    let pmc: PmcPoint | undefined
    for (let j = row.length - 1; j >= 0; j--) {
      const p = pmcByDay.value.get(row[j].date)
      if (p) { pmc = p; break }
    }
    out.push({
      weekKey: row[0].date,
      startIso: row[0].date,
      endIso: row[6].date,
      rangeLabel: `${fmtIsoShort(row[0].date)} – ${fmtIsoShort(row[6].date)}`,
      workoutCount: ws.length,
      totalTimeH: ws.reduce((s, w) => s + actualOrPlanned(w, 'time'), 0),
      totalDistanceM: ws.reduce((s, w) => s + actualOrPlanned(w, 'dist'), 0),
      totalElevM: ws.reduce((s, w) => s + (w.elevation_gain_m ?? 0), 0),
      totalTSS: ws.reduce((s, w) => s + actualOrPlanned(w, 'tss'), 0),
      ctl: pmc?.ctl ?? null,
      atl: pmc?.atl ?? null,
      tsb: pmc?.tsb ?? null,
    })
  }
  return out
})

/** TrainingPeaks-style colour bands for TSB ("form"). */
function tsbClass(tsb: number | null): string {
  if (tsb == null) return 'tsb-na'
  if (tsb < -10) return 'tsb-fatigued'
  if (tsb < 5) return 'tsb-neutral'
  if (tsb <= 25) return 'tsb-fresh'
  return 'tsb-very-fresh'
}

function fmtSignedNumber(x: number | null): string {
  if (x == null) return '—'
  const v = x.toFixed(1)
  return x >= 0 ? `+${v}` : v
}
function fmtNum(x: number | null, digits = 1): string {
  if (x == null) return '—'
  return x.toFixed(digits)
}
function fmtInt(x: number): string {
  return Math.round(x).toLocaleString()
}

// Header label: month name for the month grid; for the weekly summary,
// the spanned date range (often crosses months, so "April 2026" would
// be misleading).
const headerTitle = computed(() => {
  if (props.mode === 'month') {
    return `${MONTH_NAMES[cursorMonth.value]} ${cursorYear.value}`
  }
  const { start, end } = gridRange.value
  if (!start || !end) return ''
  const startD = new Date(start)
  const endD = new Date(end)
  const sameYear = startD.getFullYear() === endD.getFullYear()
  const startLabel = startD.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: sameYear ? undefined : 'numeric',
  })
  const endLabel = endD.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
  return `${startLabel} – ${endLabel}`
})
</script>

<template>
  <section class="card calendar-card">
    <div class="card-header cal-header-bar">
      <h3>
        <i
          :class="[
            'card-icon',
            'fa-solid',
            props.mode === 'weeks' ? 'fa-chart-column' : 'fa-calendar-days',
          ]"
          aria-hidden="true"
        ></i>
        <span v-if="props.mode === 'weeks'" class="header-eyebrow">Weekly summary</span>
        {{ headerTitle }}
      </h3>
      <div class="header-controls">
        <div class="month-nav">
          <button
            class="btn-ghost"
            @click="shiftMonth(-1)"
            :aria-label="props.mode === 'weeks' ? 'Previous weeks' : 'Previous month'"
          >‹</button>
          <button
            class="btn-ghost"
            @click="shiftMonth(1)"
            :aria-label="props.mode === 'weeks' ? 'Next weeks' : 'Next month'"
          >›</button>
          <button class="btn-brand today-btn" @click="goToday">
            {{ props.mode === 'weeks' ? 'This week' : 'Today' }}
          </button>
        </div>
      </div>
    </div>

    <div class="card-content flush">
      <p v-if="error" class="error">{{ error }}</p>

      <!-- Month grid -->
      <template v-if="props.mode === 'month'">
        <div class="cal-head">
          <div v-for="d in WEEKDAY_LABELS" :key="d" class="cal-head-cell">{{ d }}</div>
        </div>
        <div class="cal-body" :class="{ loading }">
          <div
            v-for="cell in grid"
            :key="cell.date"
            class="cal-cell"
            :class="{ 'out-of-month': !cell.inMonth, today: cell.isToday }"
          >
            <div class="cal-day-num">{{ cell.day }}</div>
            <RouterLink
              v-for="w in cell.workouts"
              :key="w.workout_id"
              class="workout-chip"
              :class="{ completed: w.completed, planned: !w.completed }"
              :to="{ name: 'workout', params: { workoutId: w.workout_id } }"
              :title="`${w.title || w.sport || 'Workout'} — ${fmtDuration(w.total_time_actual_h ?? w.total_time_planned_h)} · ${fmtKm(w.distance_actual_m ?? w.distance_planned_m)}`"
            >
              <i :class="['chip-icon', sportIcon(w.sport)]" aria-hidden="true"></i>
              <span class="chip-stats">
                <template v-if="(w.distance_actual_m ?? w.distance_planned_m) != null">{{ fmtKm(w.distance_actual_m ?? w.distance_planned_m) }}</template>
                <span
                  v-if="
                    (w.distance_actual_m ?? w.distance_planned_m) != null &&
                    (w.total_time_actual_h ?? w.total_time_planned_h) != null
                  "
                  class="chip-sep"
                >·</span>
                <template v-if="(w.total_time_actual_h ?? w.total_time_planned_h) != null">{{ fmtDuration(w.total_time_actual_h ?? w.total_time_planned_h) }}</template>
                <template
                  v-if="
                    (w.distance_actual_m ?? w.distance_planned_m) == null &&
                    (w.total_time_actual_h ?? w.total_time_planned_h) == null
                  "
                >{{ w.title || w.sport || 'Workout' }}</template>
              </span>
              <span v-if="w.has_file" class="chip-file" title="FIT file uploaded">●</span>
            </RouterLink>
          </div>
        </div>
      </template>

      <!-- Weekly summary -->
      <template v-else>
        <p v-if="pmcError" class="error pmc-error">PMC error: {{ pmcError }}</p>
        <Simplebar class="weeks-table-wrap">
        <table class="weeks-table" :class="{ loading: loading || pmcLoading }">
          <thead>
            <tr>
              <th class="col-week">Week</th>
              <th class="num">Workouts</th>
              <th class="num">Time</th>
              <th class="num">Distance</th>
              <th class="num">Elevation</th>
              <th class="num">TSS</th>
              <th class="num pmc-col">Fitness</th>
              <th class="num pmc-col">Fatigue</th>
              <th class="num pmc-col">Form</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="w in weeks" :key="w.weekKey">
              <td class="col-week">{{ w.rangeLabel }}</td>
              <td class="num">{{ w.workoutCount > 0 ? w.workoutCount : '—' }}</td>
              <td class="num">{{ w.totalTimeH > 0 ? fmtDuration(w.totalTimeH) : '—' }}</td>
              <td class="num">{{ w.totalDistanceM > 0 ? fmtKm(w.totalDistanceM) : '—' }}</td>
              <td class="num">{{ w.totalElevM > 0 ? `${fmtInt(w.totalElevM)} m` : '—' }}</td>
              <td class="num">{{ w.totalTSS > 0 ? fmtInt(w.totalTSS) : '—' }}</td>
              <td class="num pmc-col">{{ fmtNum(w.ctl) }}</td>
              <td class="num pmc-col">{{ fmtNum(w.atl) }}</td>
              <td class="num pmc-col" :class="tsbClass(w.tsb)">
                {{ fmtSignedNumber(w.tsb) }}
              </td>
            </tr>
          </tbody>
        </table>
        </Simplebar>
      </template>
    </div>
  </section>
</template>

<style scoped>
.cal-header-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
  flex-wrap: wrap;
}
/* Small tag in front of the date range in weeks mode — disambiguates the
 * header from the month grid where the title alone identifies the view. */
.header-eyebrow {
  display: inline-block;
  margin-right: 0.55rem;
  padding: 0.1rem 0.45rem;
  border-radius: var(--radius-sm);
  background: var(--background-brand-subtle);
  color: var(--color-brand-hover);
  font-size: var(--text-size-overline-sm);
  font-weight: var(--font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
  vertical-align: middle;
}
.header-controls {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}
.month-nav {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}
.today-btn {
  margin-left: 0.4rem;
  font-size: var(--text-size-compact);
  padding: 0.3rem 0.65rem;
}

/* Month grid */
.cal-head {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  background: var(--background-tertiary);
  border-bottom: 1px solid var(--border-primary);
}
.cal-head-cell {
  padding: 0.6rem;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  color: var(--content-tertiary);
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
  text-align: center;
}
.cal-body {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  grid-auto-rows: minmax(110px, auto);
}
.cal-body.loading {
  opacity: 0.6;
}
.cal-cell {
  border-right: 1px solid var(--border-muted);
  border-bottom: 1px solid var(--border-muted);
  padding: 0.4rem 0.4rem 0.5rem;
  background: var(--background-primary);
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-height: 0;
}
.cal-cell:nth-child(7n) {
  border-right: none;
}
.cal-cell.out-of-month {
  background: var(--background-secondary);
  color: var(--content-muted);
}
.cal-cell.today .cal-day-num {
  background: var(--color-brand);
  color: var(--content-inverse);
}
.cal-day-num {
  align-self: flex-start;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  min-width: 1.5rem;
  height: 1.5rem;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 0.4rem;
}
.workout-chip {
  display: flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.15rem 0.4rem;
  border-radius: var(--radius-sm);
  font-size: var(--text-size-overline);
  background: var(--background-brand-subtle);
  color: var(--color-brand-hover);
  border: 1px solid var(--border-brand-subtle);
  overflow: hidden;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.workout-chip.planned {
  background: var(--background-tertiary);
  color: var(--content-secondary);
  border-color: var(--border-primary);
}
.workout-chip:hover {
  text-decoration: none;
  filter: brightness(0.97);
}
.chip-icon {
  flex-shrink: 0;
  font-size: var(--text-size-overline);
  width: 0.85rem;
  text-align: center;
}
.chip-stats {
  font-weight: var(--font-weight-medium);
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.chip-sep {
  margin: 0 0.25rem;
  opacity: 0.6;
}
.chip-file {
  margin-left: auto;
  font-size: var(--text-size-micro-sm);
  color: var(--color-brand);
}

/* Weeks table */
.weeks-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-body-compact);
  font-variant-numeric: tabular-nums;
}
.weeks-table.loading {
  opacity: 0.6;
}
.weeks-table thead th {
  text-align: left;
  font-size: var(--text-size-overline-sm);
  font-weight: var(--font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
  color: var(--content-tertiary);
  padding: 0.6rem 0.8rem;
  border-bottom: 1px solid var(--border-primary);
  background: var(--background-tertiary);
}
.weeks-table thead th.num {
  text-align: right;
}
.weeks-table tbody td {
  padding: 0.55rem 0.8rem;
  border-bottom: 1px solid var(--border-muted);
  color: var(--content-primary);
}
.weeks-table tbody tr:last-child td {
  border-bottom: none;
}
.weeks-table tbody tr:hover {
  background: var(--background-hover);
}
.weeks-table .num {
  text-align: right;
}
.weeks-table .col-week {
  font-weight: var(--font-weight-semibold);
  color: var(--content-secondary);
}
.weeks-table .pmc-col {
  background: var(--data-track);
}

/* TSB colouring */
.tsb-fatigued {
  color: var(--content-negative);
  font-weight: var(--font-weight-semibold);
}
.tsb-neutral {
  color: var(--content-secondary);
}
.tsb-fresh {
  color: var(--content-positive);
  font-weight: var(--font-weight-semibold);
}
.tsb-very-fresh {
  color: var(--content-warning);
  font-weight: var(--font-weight-semibold);
}
.tsb-na {
  color: var(--content-muted);
}

.error {
  color: var(--content-negative);
  padding: 0.5rem 1rem;
}
.pmc-error {
  padding: 0.5rem 0.8rem;
  font-size: var(--text-size-supporting);
}

/* Lets the 9-column weeks table scroll horizontally on phones instead of
 * crushing every column to ~30px wide. */
.weeks-table-wrap {
  max-width: 100%;
}

/* Phone tier: tighter calendar cells and icon-only workout chips. The
 * 7-column grid is intrinsic to the calendar — we can't collapse it without
 * losing the day-of-week alignment — so reduce density instead. */
@media (max-width: 640px) {
  .cal-body {
    grid-auto-rows: minmax(72px, auto);
  }
  .cal-cell {
    padding: 0.25rem 0.2rem 0.3rem;
    gap: 0.15rem;
  }
  .cal-head-cell {
    padding: 0.4rem 0.2rem;
    font-size: var(--text-size-tiny);
  }
  .cal-day-num {
    font-size: var(--text-size-overline-sm);
    height: 1.25rem;
    min-width: 1.25rem;
  }
  .workout-chip {
    padding: 0.1rem 0.25rem;
    gap: 0.2rem;
    font-size: var(--text-size-micro-lg);
  }
  /* At phone widths we can't fit "12.3 km · 1:05" inside a 50px cell —
   * keep only the sport icon and the FIT-file dot. The tooltip on the
   * chip still carries the full summary. */
  .chip-stats,
  .chip-sep {
    display: none;
  }
  .weeks-table {
    font-size: var(--text-size-compact);
  }
  .weeks-table thead th,
  .weeks-table tbody td {
    padding: 0.45rem 0.55rem;
  }
  .cal-header-bar h3 {
    font-size: var(--text-size-body);
  }
  .header-eyebrow {
    font-size: var(--text-size-micro-lg);
    padding: 0.08rem 0.35rem;
  }
}
</style>
