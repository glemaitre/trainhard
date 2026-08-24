<script setup lang="ts">
import { fmtChartTime } from "../lib/metrics";

defineProps<{
  start: number;
  end: number;
  metric: string;
}>();

const emit = defineEmits<{
  clear: [];
}>();
</script>

<template>
  <span class="range-badge">
    <span>{{ fmtChartTime(start) }}–{{ fmtChartTime(end) }}</span>
    <button type="button" :aria-label="`Clear ${metric} range`" @click="emit('clear')">
      <i class="fa-solid fa-xmark" aria-hidden="true" />
    </button>
  </span>
</template>

<style scoped>
.range-badge {
  display: inline-flex;
  min-height: 1.5rem;
  align-items: center;
  padding: 0.15rem 0.25rem 0.15rem 0.55rem;
  border: 1px solid var(--border-brand-subtle);
  border-radius: var(--radius-lg);
  background: var(--background-brand-subtle);
  color: var(--content-brand);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
  gap: 0.25rem;
  white-space: nowrap;
}

.range-badge button {
  display: grid;
  width: 1.1rem;
  height: 1.1rem;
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
