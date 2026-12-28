<script setup lang="ts">
import { fmtChartTime } from "../lib/metrics";

defineProps<{
  start: number;
  end: number;
  metric: string;
  label?: string;
  clearLabel?: string;
}>();

const emit = defineEmits<{
  clear: [];
}>();
</script>

<template>
  <span class="range-badge">
    <span>{{ label ?? `${fmtChartTime(start)}–${fmtChartTime(end)}` }}</span>
    <button
      type="button"
      :aria-label="clearLabel ?? `Clear ${metric} range`"
      @click="emit('clear')"
    >
      <i class="fa-solid fa-xmark" aria-hidden="true" />
    </button>
  </span>
</template>

<style scoped>
.range-badge {
  display: inline-flex;
  min-height: var(--numbers-24);
  align-items: center;
  padding: var(--numbers-2) var(--numbers-4) var(--numbers-2) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-brand-subtle);
  border-radius: var(--radius-lg);
  background: var(--background-brand-subtle);
  color: var(--content-brand);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-4);
  white-space: nowrap;
}

.range-badge button {
  display: grid;
  width: var(--numbers-18);
  height: var(--numbers-18);
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: inherit;
  cursor: pointer;
  place-items: center;
}

.range-badge button:hover,
.range-badge button:focus-visible {
  background: var(--background-brand-muted);
  outline: none;
}

.range-badge i {
  font-size: var(--text-size-tiny);
}
</style>
