<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { PlannedWorkout } from "../lib/api";
import ExpandableCard from "./ExpandableCard.vue";
import MetricHint from "./MetricHint.vue";

const props = defineProps<{
  athleteId: string;
  loadPlanned: (start: string, end: string) => Promise<PlannedWorkout[]>;
}>();

// Weeks of look-ahead from this Monday. 12 = roughly a quarter — long enough
// to plan a block, short enough that the table fits without scrolling.
const HORIZON_WEEKS = 12;

const planned = ref<PlannedWorkout[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);

function pad(n: number): string {
  return String(n).padStart(2, "0");
}
function iso(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function mondayOf(d: Date): Date {
  // Day-of-week 0=Sun, 1=Mon, … shift so Mon = 0.
  const dow = (d.getDay() + 6) % 7;
  const out = new Date(d);
  out.setDate(d.getDate() - dow);
  out.setHours(0, 0, 0, 0);
  return out;
}

const firstMonday = computed(() => mondayOf(new Date()));
const lastDay = computed(() => {
  const d = new Date(firstMonday.value);
  d.setDate(d.getDate() + HORIZON_WEEKS * 7 - 1);
  return d;
});

async function load() {
  loading.value = true;
  error.value = null;
  try {
    planned.value = await props.loadPlanned(iso(firstMonday.value), iso(lastDay.value));
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
onMounted(load);
watch(() => props.athleteId, load);

interface Week {
  start: string;
  end: string;
  label: string;
  items: PlannedWorkout[];
  tss: number;
  durationH: number;
}

const weeks = computed<Week[]>(() => {
  const out: Week[] = [];
  for (let i = 0; i < HORIZON_WEEKS; i++) {
    const start = new Date(firstMonday.value);
    start.setDate(start.getDate() + i * 7);
    const end = new Date(start);
    end.setDate(end.getDate() + 6);
    out.push({
      start: iso(start),
      end: iso(end),
      label: weekLabel(start, end),
      items: [],
      tss: 0,
      durationH: 0,
    });
  }
  for (const p of planned.value) {
    for (const w of out) {
      if (p.planned_day >= w.start && p.planned_day <= w.end) {
        w.items.push(p);
        w.tss += p.estimated_tss;
        w.durationH += p.estimated_duration_h;
        break;
      }
    }
  }
  return out;
});

function weekLabel(start: Date, end: Date): string {
  // "May 12 – 18" when same month, "May 26 – Jun 1" otherwise.
  const monthFmt = new Intl.DateTimeFormat(undefined, { month: "short" });
  if (start.getMonth() === end.getMonth()) {
    return `${monthFmt.format(start)} ${start.getDate()} – ${end.getDate()}`;
  }
  return `${monthFmt.format(start)} ${start.getDate()} – ${monthFmt.format(end)} ${end.getDate()}`;
}

// Bar fill scaled to the busiest week so each week shows relative load.
const maxTss = computed(() => Math.max(1, ...weeks.value.map((w) => w.tss)));

const totals = computed(() => {
  const tss = weeks.value.reduce((s, w) => s + w.tss, 0);
  const sessions = weeks.value.reduce((s, w) => s + w.items.length, 0);
  return { tss, sessions };
});
</script>

<template>
  <ExpandableCard title="Planned TSS by week" icon="fa-solid fa-list-check">
    <template #actions>
      <span class="summary-pill">
        {{ totals.sessions }} sessions · {{ Math.round(totals.tss) }} TSS over
        {{ HORIZON_WEEKS }} weeks
      </span>
    </template>
    <p v-if="loading" class="state-line text-muted">Loading plan…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>
    <table v-else class="weeks">
      <thead>
        <tr>
          <th>Week</th>
          <th class="num">Sessions</th>
          <th class="num">Duration</th>
          <th class="num">
            <span>TSS</span>
            <MetricHint metric="tss" />
          </th>
          <th class="bar-col">Load</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="w in weeks" :key="w.start">
          <td>{{ w.label }}</td>
          <td class="num">{{ w.items.length || "—" }}</td>
          <td class="num">
            <template v-if="w.durationH > 0"> {{ w.durationH.toFixed(1) }} h </template>
            <template v-else>—</template>
          </td>
          <td class="num">
            <template v-if="w.tss > 0">{{ Math.round(w.tss) }}</template>
            <template v-else>—</template>
          </td>
          <td class="bar-col">
            <div class="bar-track">
              <div class="bar-fill" :style="{ width: `${(w.tss / maxTss) * 100}%` }" />
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </ExpandableCard>
</template>

<style scoped>
.summary-pill {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-variant-numeric: tabular-nums;
}

.weeks {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-table);
}

.weeks th,
.weeks td {
  padding: var(--numbers-6) var(--numbers-9);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  text-align: left;
}

.weeks th.num,
.weeks td.num {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.weeks th.num {
  white-space: nowrap;
}

.weeks th.num span {
  margin-right: var(--numbers-4);
}

.weeks th {
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
}

.bar-col {
  width: 28%;
}

.bar-track {
  overflow: hidden;
  width: 100%;
  height: var(--numbers-6);
  border-radius: var(--numbers-1);
  background: var(--background-tertiary);
}

.bar-fill {
  height: 100%;
  background: var(--color-brand);
  transition: width 0.15s ease;
}
</style>
