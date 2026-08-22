<script setup lang="ts">
import { onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import { api, type Athlete } from "../lib/api";
import { clearCrumb } from "../composables/useBreadcrumb";

const athletes = ref<Athlete[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);

onMounted(async () => {
  clearCrumb();
  try {
    athletes.value = await api.athletes();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
});

function fullName(a: Athlete): string {
  return [a.first_name, a.last_name].filter(Boolean).join(" ") || `Athlete #${a.athlete_id}`;
}
function initials(a: Athlete): string {
  const f = a.first_name?.[0] ?? "";
  const l = a.last_name?.[0] ?? "";
  return (f + l).toUpperCase() || "?";
}
</script>

<template>
  <div class="container">
    <header class="page-header">
      <h1>Your athletes</h1>
      <p class="text-muted">Pick an athlete to open their training calendar.</p>
    </header>

    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error">{{ error }}</p>
    <p v-else-if="athletes.length === 0" class="text-muted">
      No athletes yet. Connect TrainingPeaks on your coach profile and import athletes, or run
      <code>pixi run trainhard sync --cookie … --all --start … --end …</code>.
    </p>

    <div v-else class="grid">
      <RouterLink
        v-for="a in athletes"
        :key="a.athlete_id"
        :to="{ name: 'athlete', params: { athleteId: a.athlete_id } }"
        class="card athlete-card"
      >
        <div class="avatar">{{ initials(a) }}</div>
        <div class="meta">
          <div class="name">{{ fullName(a) }}</div>
          <div class="sub text-muted">{{ a.email ?? "" }}</div>
          <div class="count">{{ a.workout_count }} workouts synced</div>
        </div>
      </RouterLink>
    </div>
  </div>
</template>

<style scoped>
.page-header {
  margin-bottom: 1.5rem;
}

.page-header h1 {
  margin: 0 0 0.25rem;
  font-size: var(--text-size-page-title);
  letter-spacing: var(--tracking-tight);
}

.grid {
  display: grid;
  gap: 1rem;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
}

.athlete-card {
  display: flex;
  align-items: center;
  padding: 1.1rem 1.2rem;
  color: var(--content-primary);
  gap: 1rem;
  transition:
    transform 0.12s ease,
    box-shadow 0.12s ease,
    border-color 0.12s ease;
}

.athlete-card:hover {
  border-color: var(--border-focus);
  box-shadow: var(--shadow-medium);
  text-decoration: none;
  transform: translateY(-1px);
}

.avatar {
  display: flex;
  width: 48px;
  height: 48px;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--background-brand-gradient);
  color: var(--content-inverse);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-bold);
}

.name {
  font-weight: var(--font-weight-semibold);
}

.sub {
  font-size: var(--text-size-control);
}

.count {
  margin-top: 0.35rem;
  color: var(--color-brand);
  font-size: var(--text-size-compact);
  font-weight: var(--font-weight-medium);
}

.error {
  color: var(--content-negative);
}

code {
  padding: 0.1rem 0.35rem;
  border-radius: 4px;
  background: var(--background-tertiary);
  font-size: var(--text-size-code-relative);
}
</style>
