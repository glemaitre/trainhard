<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  open: boolean;
  running: boolean;
  integration: string;
  current: number;
  total: number;
  message?: string;
}>();

const progressLabel = computed(() => {
  if (props.total > 0) return `${props.current} / ${props.total} workouts`;
  if (props.running) return "Listing workouts…";
  return props.message ? "" : "No workouts";
});

const barWidth = computed(() => {
  if (props.total <= 0) return "0%";
  return `${Math.min(100, (props.current / props.total) * 100)}%`;
});
</script>

<template>
  <div v-if="open" class="sync-log" role="status" aria-live="polite">
    <div class="head">
      <strong>{{ integration }}</strong>
      <span v-if="progressLabel">{{ progressLabel }}</span>
    </div>
    <div v-if="total > 0" class="track" aria-hidden="true">
      <div class="fill" :style="{ width: barWidth }" />
    </div>
    <span v-if="message && !running" class="message">{{ message }}</span>
  </div>
</template>

<style scoped>
.sync-log {
  position: fixed;
  z-index: 1000;
  right: var(--numbers-20);
  bottom: var(--numbers-20);
  display: flex;
  width: 16rem;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-primary);
  box-shadow: var(--shadow-popover);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-8);
}

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-12);
}

.head strong {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
}

.message {
  color: var(--content-primary);
}

.track {
  overflow: hidden;
  height: var(--numbers-6);
  border-radius: var(--radius-sm);
  background: var(--background-hover);
}

.fill {
  height: 100%;
  background: var(--content-brand);
  transition: width 0.12s ease;
}
</style>
