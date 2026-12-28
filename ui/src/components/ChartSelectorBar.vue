<script lang="ts">
/** Fallback Chart.js top padding that clears a single-line bar. */
export const CHART_SELECTOR_BAR_PADDING = 34;
/** Extra gap between the measured bar and the top of the y-axis. */
export const CHART_SELECTOR_BAR_GAP = 8;
</script>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";

// Bar notched into the top-right corner of a plot, holding ChartLegendSelect.
// The host chart must be a positioned ancestor and reserve top padding for it.

const emit = defineEmits<{
  height: [px: number];
}>();

const root = ref<HTMLElement | null>(null);
let observer: ResizeObserver | null = null;

function publish() {
  const height = root.value?.offsetHeight ?? 0;
  if (height > 0) emit("height", height);
}

onMounted(() => {
  if (!root.value) return;
  if (typeof ResizeObserver === "undefined") {
    publish();
    return;
  }
  observer = new ResizeObserver(publish);
  observer.observe(root.value);
  publish();
});

onBeforeUnmount(() => {
  observer?.disconnect();
});
</script>

<template>
  <div ref="root" class="chart-selector-bar" data-dropdown-anchor>
    <slot />
  </div>
</template>

<style scoped>
.chart-selector-bar {
  position: absolute;
  z-index: 2;
  top: 0;
  right: 0;
  display: inline-flex;
  max-width: 100%;
  align-items: flex-start;
  padding: var(--numbers-4) var(--numbers-9);
  border-radius: 0 0 0 var(--radius-md);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  border-left: var(--stroke-width-md) solid var(--border-primary);
  background: var(--background-card);
  font-size: var(--text-size-caption);
  gap: var(--numbers-12);
  line-height: var(--line-height-snug);
}
</style>
