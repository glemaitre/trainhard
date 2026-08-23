<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import ExpandableCard from "../../components/ExpandableCard.vue";
import { api, type PlannedWorkout } from "../../lib/api";
import { fmtDuration, fmtKm, fmtNumber } from "../../lib/format";
import WorkoutView from "../WorkoutView.vue";

const props = defineProps<{ athleteId: string; plannedId: string | number }>();

const emit = defineEmits<{ loaded: [PlannedWorkout] }>();

const planned = ref<PlannedWorkout | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
let loadToken = 0;

function label(row: PlannedWorkout): string {
  return row.session_type_name ?? row.template_name ?? "Planned session";
}

async function load() {
  const token = ++loadToken;
  loading.value = true;
  error.value = null;
  try {
    const next = await api.plannedWorkout(props.athleteId, Number(props.plannedId));
    if (token !== loadToken) return;
    planned.value = next;
    emit("loaded", next);
  } catch (e) {
    if (token !== loadToken) return;
    planned.value = null;
    error.value = (e as Error).message;
  } finally {
    if (token === loadToken) loading.value = false;
  }
}

onMounted(load);
watch(() => [props.athleteId, props.plannedId], load);
</script>

<template>
  <p v-if="loading" class="state">Loading session…</p>
  <p v-else-if="error" class="state error">{{ error }}</p>
  <div v-else-if="planned" class="session-detail">
    <ExpandableCard :title="label(planned)" icon="fa-solid fa-calendar-day">
      <div class="session-heading">
        <div>
          <h1>{{ label(planned) }}</h1>
          <p>{{ planned.planned_day }}</p>
        </div>
        <span class="status" :class="{ completed: planned.completed_workout_id }">
          {{ planned.completed_workout_id ? "Completed" : "Planned" }}
        </span>
      </div>

      <div class="stats">
        <div>
          <i class="fa-solid fa-route" aria-hidden="true" />
          <strong>{{ fmtKm(planned.estimated_distance_m) }}</strong>
          <span>Estimated distance</span>
        </div>
        <div>
          <i class="fa-solid fa-clock" aria-hidden="true" />
          <strong>{{ fmtDuration(planned.estimated_duration_h) }}</strong>
          <span>Estimated duration</span>
        </div>
        <div>
          <i class="fa-solid fa-bolt" aria-hidden="true" />
          <strong>{{ fmtNumber(planned.estimated_tss) }}</strong>
          <span>Estimated TSS</span>
        </div>
        <div>
          <i class="fa-solid fa-gauge-high" aria-hidden="true" />
          <strong>{{ fmtNumber(planned.estimated_if, 2) }}</strong>
          <span>Estimated IF</span>
        </div>
      </div>

      <p v-if="planned.notes" class="notes">{{ planned.notes }}</p>
    </ExpandableCard>

    <section v-if="planned.completed_workout_id" class="completed">
      <h2>Completed activity</h2>
      <WorkoutView :workout-id="String(planned.completed_workout_id)" embedded />
    </section>
  </div>
</template>

<style scoped>
.state {
  padding: 2rem;
  color: var(--content-tertiary);
}

.state.error {
  color: var(--content-negative);
}

.session-detail {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: 1rem;
}

.session-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}

.session-heading h1,
.session-heading p,
.completed h2 {
  margin: 0;
}

.session-heading h1 {
  font-size: var(--text-size-section-title);
}

.session-heading p {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.status {
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.status.completed {
  color: var(--content-positive);
}

.stats {
  display: grid;
  margin-top: 1rem;
  gap: 0.75rem;
  grid-template-columns: repeat(auto-fit, minmax(8rem, 1fr));
}

.stats > div {
  display: grid;
  gap: 0.15rem 0.4rem;
  grid-template-columns: auto 1fr;
}

.stats i {
  color: var(--color-brand);
  grid-row: span 2;
}

.stats span {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.notes {
  margin: 1rem 0 0;
  color: var(--content-secondary);
  white-space: pre-wrap;
}

.completed {
  min-height: 36rem;
}

.completed h2 {
  margin-bottom: 0.75rem;
  font-size: var(--text-size-section-title);
}
</style>
