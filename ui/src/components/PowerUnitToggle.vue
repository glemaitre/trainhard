<script setup lang="ts">
import { computed, useId } from "vue";
import { hasPositiveWeight } from "../lib/format";

const props = withDefaults(
  defineProps<{
    perKg: boolean;
    weightKg?: number | null;
  }>(),
  { weightKg: null }
);

const emit = defineEmits<{
  "update:perKg": [boolean];
}>();

const hintId = useId();
const hasWeight = computed(() => hasPositiveWeight(props.weightKg));
const activePerKg = computed(() => props.perKg && hasWeight.value);
</script>

<template>
  <div class="power-unit">
    <div
      class="segmented"
      role="group"
      aria-label="Power unit"
      :aria-describedby="hasWeight ? undefined : hintId"
    >
      <button
        type="button"
        class="segmented-btn"
        :class="{ active: !activePerKg }"
        :aria-pressed="!activePerKg"
        @click="emit('update:perKg', false)"
      >
        W
      </button>
      <button
        type="button"
        class="segmented-btn"
        :class="{ active: activePerKg }"
        :aria-pressed="activePerKg"
        :disabled="!hasWeight"
        @click="emit('update:perKg', true)"
      >
        W/kg
      </button>
    </div>
    <span v-if="!hasWeight" :id="hintId" class="hint">
      Set your weight in the profile to use W/kg
    </span>
  </div>
</template>

<style scoped>
.power-unit {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-6);
}

.segmented {
  display: inline-flex;
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.segmented-btn {
  padding: var(--numbers-6) var(--numbers-10);
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
  transition:
    background 0.12s ease,
    color 0.12s ease;
}

.segmented-btn:focus-visible {
  position: relative;
  z-index: 1;
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-1) * -1);
}

.segmented-btn:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.segmented-btn:hover:not(:disabled) {
  background: var(--background-hover);
}

.segmented-btn.active,
.segmented-btn.active:hover:not(:disabled) {
  background: var(--color-brand);
  color: var(--content-inverse);
}

.hint {
  max-width: calc(var(--numbers-128) * 2);
  color: var(--content-tertiary);
  font-size: var(--text-size-annotation);
  line-height: var(--line-height-snug);
}
</style>
