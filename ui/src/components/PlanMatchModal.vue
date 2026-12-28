<script setup lang="ts">
import { ref } from "vue";
import type { MatchAmbiguity } from "../lib/api";

const props = defineProps<{
  ambiguities: MatchAmbiguity[];
  linkPlan: (plannedId: number, workoutId: number) => Promise<void>;
}>();
const emit = defineEmits<{ close: [] }>();

const choice = ref<Record<string, { planId: number | null; workoutId: number | null }>>({});
const saving = ref(false);
const error = ref<string | null>(null);

for (const row of props.ambiguities) {
  choice.value[row.day] = { planId: null, workoutId: null };
}

function pick(day: string, side: "planId" | "workoutId", id: number) {
  choice.value[day] = { ...choice.value[day], [side]: id };
}

async function save() {
  saving.value = true;
  error.value = null;
  try {
    for (const row of props.ambiguities) {
      const picked = choice.value[row.day];
      if (picked.planId != null && picked.workoutId != null) {
        await props.linkPlan(picked.planId, picked.workoutId);
      }
    }
    emit("close");
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="modal-backdrop" @click.self="emit('close')">
    <div class="modal" role="dialog" aria-modal="true" aria-labelledby="match-title">
      <header class="head">
        <h3 id="match-title">Match rides to planned sessions</h3>
        <button type="button" class="close" aria-label="Close" @click="emit('close')">×</button>
      </header>
      <p class="lead">Some days have more than one plan or ride. Pair them, or leave unmatched.</p>
      <div v-for="row in ambiguities" :key="row.day" class="day">
        <h4>{{ row.day }}</h4>
        <div class="cols">
          <div>
            <p class="label">Planned</p>
            <button
              v-for="plan in row.plans"
              :key="plan.id"
              type="button"
              class="chip"
              :class="{ active: choice[row.day]?.planId === plan.id }"
              @click="pick(row.day, 'planId', plan.id)"
            >
              {{ plan.title || `Plan ${plan.id}` }}
              <span v-if="plan.tss != null"> · {{ Math.round(plan.tss) }} TSS</span>
            </button>
          </div>
          <div>
            <p class="label">Rides</p>
            <button
              v-for="workout in row.workouts"
              :key="workout.id"
              type="button"
              class="chip"
              :class="{ active: choice[row.day]?.workoutId === workout.id }"
              @click="pick(row.day, 'workoutId', workout.id)"
            >
              {{ workout.title || `Ride ${workout.id}` }}
              <span v-if="workout.tss != null"> · {{ Math.round(workout.tss) }} TSS</span>
            </button>
          </div>
        </div>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <footer class="foot">
        <button type="button" class="btn" @click="emit('close')">Leave unmatched</button>
        <button type="button" class="btn primary" :disabled="saving" @click="save">
          {{ saving ? "Saving…" : "Save matches" }}
        </button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  z-index: 120;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--numbers-24);
  background: var(--background-overlay);
  inset: 0;
}

.modal {
  overflow: auto;
  width: min(640px, 100%);
  max-height: 90vh;
  padding: var(--numbers-16) var(--numbers-18);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-primary);
}

.head,
.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.head h3,
.day h4 {
  margin: 0;
}

.lead {
  color: var(--content-secondary);
}

.cols {
  display: grid;
  gap: var(--numbers-16);
  grid-template-columns: 1fr 1fr;
}

.chip {
  display: block;
  width: 100%;
  padding: var(--numbers-6) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  margin-bottom: var(--numbers-6);
  background: var(--background-tertiary);
  color: inherit;
  cursor: pointer;
  font: inherit;
  text-align: left;
}

.chip.active {
  border-color: var(--color-brand);
}

.label {
  margin: 0 0 var(--numbers-6);
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.btn {
  padding: var(--numbers-8) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: inherit;
  cursor: pointer;
  font: inherit;
}

.primary {
  border-color: transparent;
  background: var(--color-brand);
  color: var(--content-on-brand);
}

.close {
  border: none;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font-size: var(--text-size-display-sm);
}

.error {
  color: var(--content-negative);
}

.day {
  margin: var(--numbers-14) 0;
}
</style>
