<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { UserSummary } from "../lib/auth";
import ExpandableCard from "./ExpandableCard.vue";

const props = defineProps<{
  user: UserSummary | null;
  saveRoles: (body: { is_coach: boolean; is_athlete: boolean }) => Promise<void>;
}>();

const isCoach = ref(props.user?.is_coach ?? false);
const isAthlete = ref(props.user?.is_athlete ?? false);
const saving = ref(false);
const error = ref<string | null>(null);
const successMsg = ref<string | null>(null);

function syncFromUser() {
  if (props.user) {
    isCoach.value = props.user.is_coach;
    isAthlete.value = props.user.is_athlete;
  }
}

const isDirty = computed(
  () =>
    props.user != null &&
    (isCoach.value !== props.user.is_coach || isAthlete.value !== props.user.is_athlete)
);

onMounted(syncFromUser);
watch(() => props.user, syncFromUser);

async function onSave() {
  successMsg.value = null;
  error.value = null;
  saving.value = true;
  try {
    await props.saveRoles({ is_coach: isCoach.value, is_athlete: isAthlete.value });
    successMsg.value = "Roles updated.";
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <ExpandableCard title="Roles" icon="fa-solid fa-id-badge">
    <div class="roles">
      <div class="role">
        <label><input v-model="isCoach" type="checkbox" /> Coach</label>
        <p class="role-help">View and plan workouts for linked athletes.</p>
      </div>
      <div class="role">
        <label><input v-model="isAthlete" type="checkbox" /> Athlete</label>
        <p class="role-help">Track your own rides, fitness, and plan.</p>
      </div>
    </div>
    <button type="button" class="action-btn primary" :disabled="saving || !isDirty" @click="onSave">
      {{ saving ? "Saving…" : "Save roles" }}
    </button>
    <p v-if="successMsg" class="text-muted">{{ successMsg }}</p>
    <p v-if="error" class="action-error" role="alert">{{ error }}</p>
  </ExpandableCard>
</template>

<style scoped>
.roles {
  display: flex;
  margin-bottom: var(--numbers-12);
  gap: var(--numbers-20);
}

.role {
  display: grid;
  gap: var(--numbers-4);
}

.roles label {
  display: flex;
  align-items: center;
  gap: var(--numbers-6);
}

.role-help {
  margin: 0;
  color: var(--content-tertiary);
}

.action-btn {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-6) var(--numbers-11);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-secondary);
  cursor: pointer;
}

.action-btn:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: var(--numbers-2);
}

.action-btn:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.action-btn.primary {
  border-color: var(--color-brand);
  background: var(--background-brand);
  color: var(--content-on-brand);
}

.action-btn.primary:disabled {
  border-color: var(--border-primary);
  background: var(--background-tertiary);
  color: var(--content-tertiary);
  opacity: 1;
}

.action-error {
  color: var(--content-negative);
}
</style>
