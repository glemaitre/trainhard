<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import type { PlannedWorkout } from '../lib/api'
import TemplatePickerModal from './TemplatePickerModal.vue'

const props = defineProps<{
  athleteId: string
  loadPlanned: (start: string, end: string) => Promise<PlannedWorkout[]>
  deletePlanned: (id: number) => Promise<void>
  loadTemplates: () => Promise<import('../lib/api').WorkoutTemplate[]>
  createPlanned: (body: {
    planned_day: string
    template_id: string
    notes?: string
  }) => Promise<void>
}>()

const today = new Date()
const cursorYear = ref(today.getFullYear())
const cursorMonth = ref(today.getMonth()) // 0-indexed

const planned = ref<PlannedWorkout[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const pickerDay = ref<string | null>(null)

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]
const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function pad(n: number): string {
  return String(n).padStart(2, '0')
}
function iso(y: number, m0: number, d: number): string {
  return `${y}-${pad(m0 + 1)}-${pad(d)}`
}
function dowMon(d: Date): number {
  // 0 = Monday, 6 = Sunday — calendars start on Monday by convention.
  return (d.getDay() + 6) % 7
}
function daysInMonth(y: number, m0: number): number {
  return new Date(y, m0 + 1, 0).getDate()
}

const monthLabel = computed(
  () => `${MONTH_NAMES[cursorMonth.value]} ${cursorYear.value}`,
)
const isoToday = computed(() => {
  const t = new Date()
  return iso(t.getFullYear(), t.getMonth(), t.getDate())
})

const rangeStart = computed(() => iso(cursorYear.value, cursorMonth.value, 1))
const rangeEnd = computed(() =>
  iso(
    cursorYear.value,
    cursorMonth.value,
    daysInMonth(cursorYear.value, cursorMonth.value),
  ),
)

async function load() {
  loading.value = true
  error.value = null
  try {
    planned.value = await props.loadPlanned(rangeStart.value, rangeEnd.value)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}
onMounted(load)
watch([() => props.athleteId, cursorYear, cursorMonth], load)

interface Cell {
  iso: string
  day: number
  inMonth: boolean
  isToday: boolean
  isPast: boolean
}
// 6-week grid (42 cells) including leading days from the previous month and
// trailing days from the next; the calendar is always rectangular.
const cells = computed<Cell[]>(() => {
  const y = cursorYear.value
  const m = cursorMonth.value
  const first = new Date(y, m, 1)
  const lead = dowMon(first)
  const out: Cell[] = []
  const todayIso = isoToday.value
  for (let i = 0; i < 42; i++) {
    const d = new Date(y, m, 1 - lead + i)
    const isoStr = iso(d.getFullYear(), d.getMonth(), d.getDate())
    out.push({
      iso: isoStr,
      day: d.getDate(),
      inMonth: d.getMonth() === m,
      isToday: isoStr === todayIso,
      isPast: isoStr < todayIso,
    })
  }
  return out
})

const plannedByDay = computed(() => {
  const m = new Map<string, PlannedWorkout[]>()
  for (const p of planned.value) {
    if (!m.has(p.planned_day)) m.set(p.planned_day, [])
    m.get(p.planned_day)!.push(p)
  }
  return m
})

function dayChips(isoStr: string): PlannedWorkout[] {
  return plannedByDay.value.get(isoStr) ?? []
}
function dayTss(isoStr: string): number {
  return dayChips(isoStr).reduce((s, p) => s + p.estimated_tss, 0)
}

function shiftMonth(delta: number) {
  let y = cursorYear.value
  let m = cursorMonth.value + delta
  while (m < 0) {
    m += 12
    y -= 1
  }
  while (m > 11) {
    m -= 12
    y += 1
  }
  cursorYear.value = y
  cursorMonth.value = m
}
function goToday() {
  const t = new Date()
  cursorYear.value = t.getFullYear()
  cursorMonth.value = t.getMonth()
}

function onCellClick(c: Cell) {
  if (!c.inMonth) return
  pickerDay.value = c.iso
}
async function onCreated() {
  pickerDay.value = null
  await load()
}
async function onDelete(p: PlannedWorkout) {
  if (!confirm(`Remove "${p.template_name ?? p.template_id}"?`)) return
  try {
    await props.deletePlanned(p.id)
    await load()
  } catch (e) {
    error.value = (e as Error).message
  }
}

function chipColor(category: string | null): string {
  switch (category) {
    case 'Recovery':
      return 'var(--data-slate)'
    case 'Endurance':
      return 'var(--data-endurance)'
    case 'Tempo':
      return 'var(--data-sky)'
    case 'Threshold':
      return 'var(--data-purple)'
    case 'VO2max':
      // No `--data-*` token matches this value yet.
      return 'var(--data-vo2max)'
    case 'Anaerobic':
      return 'var(--data-negative)'
    case 'Sprint':
      // No `--data-*` token matches this value yet.
      return 'var(--data-sprint)'
    default:
      return 'var(--data-slate-dark)'
  }
}
</script>

<template>
  <div class="plan-cal">
    <header class="cal-head">
      <div class="cal-nav">
        <button type="button" class="nav-btn" @click="shiftMonth(-1)">
          ‹
        </button>
        <h3 class="cal-title">{{ monthLabel }}</h3>
        <button type="button" class="nav-btn" @click="shiftMonth(1)">
          ›
        </button>
        <button type="button" class="today-btn" @click="goToday">Today</button>
      </div>
      <p class="hint">
        Click any day in the current month to plan a workout from a template.
      </p>
    </header>

    <p v-if="loading" class="state-line text-muted">Loading plan…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>

    <div class="grid">
      <div v-for="w in WEEKDAY_LABELS" :key="w" class="grid-head">{{ w }}</div>
      <div
        v-for="c in cells"
        :key="c.iso"
        class="cell"
        :class="{
          'not-in-month': !c.inMonth,
          today: c.isToday,
          past: c.isPast,
        }"
        @click="onCellClick(c)"
      >
        <div class="cell-head">
          <span class="cell-day">{{ c.day }}</span>
          <span v-if="dayChips(c.iso).length" class="cell-tss">
            {{ Math.round(dayTss(c.iso)) }} TSS
          </span>
        </div>
        <div class="chips">
          <div
            v-for="p in dayChips(c.iso)"
            :key="p.id"
            class="chip"
            :style="{ borderLeftColor: chipColor(p.template_category) }"
            :title="`${p.template_name ?? p.template_id} · ${Math.round(p.estimated_duration_h * 60)} min · ${Math.round(p.estimated_tss)} TSS`"
            @click.stop
          >
            <span class="chip-name">
              {{ p.template_name ?? p.template_id }}
            </span>
            <button
              type="button"
              class="chip-del"
              aria-label="Remove planned workout"
              @click.stop="onDelete(p)"
            >
              ×
            </button>
          </div>
        </div>
      </div>
    </div>

    <TemplatePickerModal
      v-if="pickerDay"
      :day="pickerDay"
      :load-templates="loadTemplates"
      :create-planned="createPlanned"
      @cancel="pickerDay = null"
      @created="onCreated"
    />
  </div>
</template>

<style scoped>
.plan-cal {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.cal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.cal-nav {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
}
.cal-title {
  margin: 0;
  font-size: var(--text-size-base);
  font-weight: var(--font-weight-semibold);
  min-width: 9rem;
  text-align: center;
}
.nav-btn,
.today-btn {
  font: inherit;
  font-size: var(--text-size-body);
  padding: 0.25rem 0.65rem;
  border: 1px solid var(--border-secondary);
  background: var(--background-primary);
  color: var(--content-primary);
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.today-btn {
  margin-left: 0.4rem;
  font-size: var(--text-size-caption);
}
.nav-btn:hover,
.today-btn:hover {
  border-color: var(--color-brand);
  color: var(--color-brand);
}
.hint {
  margin: 0;
  font-size: var(--text-size-caption);
  color: var(--content-tertiary);
}
.grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 1px;
  background: var(--border-primary);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  overflow: hidden;
}
.grid-head {
  background: var(--background-tertiary);
  padding: 0.35rem 0.5rem;
  font-size: var(--text-size-overline);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
  color: var(--content-tertiary);
  text-align: left;
}
.cell {
  background: var(--background-primary);
  min-height: 92px;
  padding: 0.35rem 0.45rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  cursor: pointer;
}
.cell:hover {
  background: var(--background-tertiary);
}
.cell.not-in-month {
  background: var(--background-tertiary);
  color: var(--content-tertiary);
  cursor: default;
}
.cell.not-in-month:hover {
  background: var(--background-tertiary);
}
.cell.today {
  outline: 2px solid var(--color-brand);
  outline-offset: -2px;
}
.cell.past {
  opacity: 0.7;
}
.cell-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}
.cell-day {
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-semibold);
}
.cell-tss {
  font-size: var(--text-size-overline-sm);
  color: var(--content-secondary);
  font-variant-numeric: tabular-nums;
}
.chips {
  display: flex;
  flex-direction: column;
  gap: 0.18rem;
}
.chip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.25rem;
  background: var(--background-tertiary);
  border-left: 3px solid var(--color-brand);
  border-radius: 3px;
  padding: 0.15rem 0.3rem;
  font-size: var(--text-size-table-heading);
  line-height: var(--line-height-chip);
}
.chip-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.chip-del {
  background: transparent;
  border: none;
  color: var(--content-tertiary);
  font-size: var(--text-size-card-title);
  line-height: var(--line-height-none);
  padding: 0 0.15rem;
  cursor: pointer;
  flex-shrink: 0;
}
.chip-del:hover {
  color: var(--content-negative);
}
.state-line {
  margin: 0;
}
.state-line.error {
  color: var(--content-negative);
}
.text-muted {
  color: var(--content-tertiary);
}
</style>
