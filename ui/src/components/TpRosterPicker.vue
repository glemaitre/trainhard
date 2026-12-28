<script setup lang="ts">
import { computed } from "vue";
import type { CoachTpAthlete } from "../lib/api";
import { tpAthleteName } from "../lib/format";

const props = withDefaults(
  defineProps<{
    athletes: CoachTpAthlete[];
    modelValue: number | null;
    label?: string;
    name?: string;
  }>(),
  { label: "TrainingPeaks athlete", name: "tp-athlete" }
);

const emit = defineEmits<{
  "update:modelValue": [value: number];
}>();

const selected = computed({
  get: () => props.modelValue,
  set: (value: number) => emit("update:modelValue", value),
});
</script>

<template>
  <div class="tp-roster-picker" role="radiogroup" :aria-label="label">
    <label v-for="entry in athletes" :key="entry.tp_athlete_id" class="roster-option">
      <input v-model="selected" type="radio" :name="name" :value="entry.tp_athlete_id" />
      <span class="roster-name">{{ tpAthleteName(entry) }}</span>
      <span v-if="entry.email" class="roster-email">{{ entry.email }}</span>
    </label>
  </div>
</template>

<style scoped>
.tp-roster-picker {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-8);

  .roster-option {
    display: grid;
    align-items: center;
    padding: var(--numbers-8) var(--numbers-10);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    cursor: pointer;
    gap: var(--numbers-2) var(--numbers-10);
    grid-template-columns: auto 1fr;
  }

  .roster-option:has(:focus-visible) {
    border-color: var(--border-focus);
    box-shadow: var(--focus-ring);
  }

  .roster-option:hover {
    border-color: var(--color-brand);
  }

  .roster-option input {
    margin: 0;
    grid-row: span 2;
  }

  .roster-name {
    font-weight: var(--font-weight-semibold);
  }

  .roster-email {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }
}
</style>
