<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { api, type WorkoutSummary } from '../lib/api'
import { sportIcon, fmtDuration, fmtKm } from '../lib/format'

const props = defineProps<{ athleteId: number }>()

const today = new Date()

// Restore the last viewed month for this athlete from the current browser
// session, so navigating away and coming back lands on the same view.
function storageKey(athleteId: number): string {
  return `trainhard.calendar.${athleteId}`
}
function loadStoredCursor(athleteId: number): { year: number; month: number } {
  try {
    const raw = sessionStorage.getItem(storageKey(athleteId))
    if (raw) {
      const parsed = JSON.parse(raw) as { year?: unknown; month?: unknown }
      if (
        typeof parsed.year === 'number' &&
        Number.isInteger(parsed.year) &&
        typeof parsed.month === 'number' &&
        parsed.month >= 0 &&
        parsed.month <= 11
      ) {
        return { year: parsed.year, month: parsed.month }
      }
    }
  } catch {
    /* ignore SSR / disabled storage */
  }
  return { year: today.getFullYear(), month: today.getMonth() }
}

const initial = loadStoredCursor(props.athleteId)
const cursorYear = ref(initial.year)
const cursorMonth = ref(initial.month) // 0-11
const workouts = ref<WorkoutSummary[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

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

async function load() {
  loading.value = true
  error.value = null
  try {
    const y = cursorYear.value
    const m = cursorMonth.value
    const first = isoDate(y, m, 1)
    const last = isoDate(y, m, daysInMonth(y, m))
    workouts.value = await api.workouts(props.athleteId, first, last)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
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

// Reload the month's workouts whenever the cursor changes; persist position.
watch(
  [() => props.athleteId, cursorYear, cursorMonth],
  ([aid, y, m]) => {
    try {
      sessionStorage.setItem(
        storageKey(aid as number),
        JSON.stringify({ year: y, month: m }),
      )
    } catch {
      /* ignore */
    }
    load()
  },
  { immediate: false },
)

// Switching to a new athlete: pick up that athlete's stored cursor (or today).
watch(
  () => props.athleteId,
  (aid) => {
    const c = loadStoredCursor(aid)
    cursorYear.value = c.year
    cursorMonth.value = c.month
  },
)

onMounted(load)
</script>

<template>
  <section class="card calendar-card">
    <div class="card-header cal-header-bar">
      <h3>
        <i class="fa-solid fa-calendar-days card-icon" aria-hidden="true"></i>
        {{ MONTH_NAMES[cursorMonth] }} {{ cursorYear }}
      </h3>
      <div class="month-nav">
        <button class="btn-ghost" @click="shiftMonth(-1)" aria-label="Previous month">‹</button>
        <button class="btn-ghost" @click="shiftMonth(1)" aria-label="Next month">›</button>
        <button class="btn-brand today-btn" @click="goToday">Today</button>
      </div>
    </div>
    <div class="card-content flush">
      <p v-if="error" class="error">{{ error }}</p>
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
.month-nav {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}
.today-btn {
  margin-left: 0.4rem;
  font-size: 0.8rem;
  padding: 0.3rem 0.65rem;
}
.cal-head {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  background: var(--bg-tertiary);
  border-bottom: 1px solid var(--border-primary);
}
.cal-head-cell {
  padding: 0.6rem;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
  text-align: center;
}
.cal-body {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  /* Rows grow with whichever cell on that week has the most chips, so
     content is never clipped and the cells share a clean baseline height. */
  grid-auto-rows: minmax(110px, auto);
}
.cal-body.loading {
  opacity: 0.6;
}
.cal-cell {
  border-right: 1px solid var(--border-muted);
  border-bottom: 1px solid var(--border-muted);
  padding: 0.4rem 0.4rem 0.5rem;
  background: var(--bg-primary);
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-height: 0;
}
.cal-cell:nth-child(7n) {
  border-right: none;
}
.cal-cell.out-of-month {
  background: var(--bg-secondary);
  color: var(--text-muted);
}
.cal-cell.today .cal-day-num {
  background: var(--brand-primary);
  color: #fff;
}
.cal-day-num {
  align-self: flex-start;
  font-size: 0.78rem;
  font-weight: 600;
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
  font-size: 0.72rem;
  background: var(--brand-50);
  color: var(--brand-primary-hover);
  border: 1px solid var(--brand-100);
  overflow: hidden;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.workout-chip.planned {
  background: var(--bg-tertiary);
  color: var(--text-secondary);
  border-color: var(--border-primary);
}
.workout-chip:hover {
  text-decoration: none;
  filter: brightness(0.97);
}
.chip-icon {
  flex-shrink: 0;
  font-size: 0.72rem;
  width: 0.85rem;
  text-align: center;
}
.chip-stats {
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.chip-sep {
  margin: 0 0.25rem;
  opacity: 0.6;
}
.chip-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chip-file {
  margin-left: auto;
  font-size: 0.55rem;
  color: var(--brand-primary);
}
.error {
  color: #b91c1c;
  padding: 0.5rem 1rem;
}
</style>
