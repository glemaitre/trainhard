<script setup lang="ts">
import { ref } from "vue";
import type { CoachTpAthlete } from "../lib/api";

defineProps<{
  athletes: CoachTpAthlete[];
  saving?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  choose: [tpAthleteId: number];
  back: [];
}>();

const selected = ref<number | null>(null);

function athleteName(entry: CoachTpAthlete): string {
  const parts = [entry.first_name, entry.last_name].filter(Boolean);
  return parts.length ? parts.join(" ") : `Athlete #${entry.tp_athlete_id}`;
}

function choose() {
  if (selected.value !== null) emit("choose", selected.value);
}
</script>

<template>
  <section class="welcome-tp-choice-step">
    <h1>Which of these is you?</h1>
    <ul class="roster">
      <li v-for="entry in athletes" :key="entry.tp_athlete_id" class="roster-row">
        <label class="roster-option">
          <input v-model="selected" type="radio" name="tp-athlete" :value="entry.tp_athlete_id" />
          <span class="roster-text">
            <span class="roster-name">{{ athleteName(entry) }}</span>
            <span v-if="entry.email" class="roster-email">{{ entry.email }}</span>
          </span>
        </label>
      </li>
    </ul>
    <p v-if="error" class="form-error">{{ error }}</p>
    <div class="actions">
      <button type="button" class="secondary-btn" @click="emit('back')">Back</button>
      <button
        type="button"
        class="primary-btn"
        :disabled="selected === null || saving"
        @click="choose"
      >
        {{ saving ? "Connecting…" : "Connect" }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.welcome-tp-choice-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .roster {
    display: flex;
    flex-direction: column;
    padding: 0;
    margin: 0;
    gap: var(--numbers-8);
    list-style: none;
  }

  .roster-option {
    display: flex;
    align-items: center;
    padding: var(--numbers-12) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    cursor: pointer;
    gap: var(--numbers-10);
  }

  .roster-option:hover {
    border-color: var(--color-brand);
  }

  .roster-text {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-2);
  }

  .roster-name {
    font-weight: var(--font-weight-semibold);
  }

  .roster-email {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .form-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--numbers-12);
  }

  .primary-btn {
    padding: var(--numbers-8) var(--numbers-14);
    border: none;
    border-radius: var(--radius-sm);
    background: var(--background-brand);
    color: var(--content-inverse);
    cursor: pointer;
    font: inherit;
    font-weight: var(--font-weight-medium);
  }

  .primary-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .secondary-btn {
    padding: var(--numbers-8) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-weight: var(--font-weight-medium);
  }
}
</style>
