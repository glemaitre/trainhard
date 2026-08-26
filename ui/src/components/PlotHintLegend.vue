<script setup lang="ts">
import ChartSelectorBar from "./ChartSelectorBar.vue";

const { title, hint } = defineProps<{
  title: string;
  hint?: string;
  thresholdLabel?: string;
  thresholdValue?: string;
  thresholdDate?: string;
}>();

const emit = defineEmits<{
  height: [px: number];
}>();
</script>

<template>
  <ChartSelectorBar @height="emit('height', $event)">
    <span class="legend">
      <span v-if="hint" class="legend-info">
        <button type="button" class="legend-info-btn" :aria-label="`${title} help`">
          <i class="fa-solid fa-circle-info" aria-hidden="true" />
        </button>
        <span class="legend-tooltip" role="tooltip">{{ hint }}</span>
      </span>
      <!-- Non-breaking spaces: Vue's whitespace condensing drops the plain ones
       between these inline spans. -->
      <span v-if="thresholdLabel && thresholdValue && thresholdDate" class="legend-title">
        <span>{{ title }} · {{ thresholdLabel }} of&nbsp;</span>
        <span class="legend-emphasis">{{ thresholdValue }}</span>
        <span>&nbsp;·&nbsp;</span>
        <span class="legend-emphasis">{{ thresholdDate }}</span>
      </span>
      <span v-else class="legend-title">{{ title }}</span>
    </span>
  </ChartSelectorBar>
</template>

<style scoped>
/* Same spacing and centring as ChartLegendSelect, which owns the corner bar
 * on the profile plots. */
.legend {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-6);
}

.legend-title {
  display: inline-flex;
  min-height: 1lh;
  align-items: center;
  color: var(--content-tertiary);
}

.legend-emphasis {
  color: var(--color-brand);
  font-weight: var(--font-weight-semibold);
}

.legend-info {
  position: relative;
  display: inline-flex;
  height: 1lh;
  align-items: center;
  justify-content: center;
  pointer-events: auto;
}

.legend-info-btn {
  display: grid;
  padding: 0;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: inherit;
  line-height: var(--line-height-none);
  place-items: center;
}

.legend-info-btn i {
  display: block;
  line-height: var(--line-height-none);
}

.legend-info-btn:hover,
.legend-info-btn:focus-visible {
  color: var(--color-brand);
  outline: none;
}

.legend-tooltip {
  position: absolute;
  z-index: 5;
  top: calc(100% + var(--numbers-6));
  right: 0;
  min-width: 12rem;
  max-width: 18rem;
  padding: var(--numbers-9) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  box-shadow: var(--shadow-popover);
  color: var(--content-secondary);
  font-size: var(--text-size-annotation);
  line-height: var(--line-height-copy);
  opacity: 0;
  pointer-events: none;
  transition:
    opacity 0.12s ease,
    visibility 0.12s ease;
  visibility: hidden;
  white-space: normal;
}

.legend-info:hover .legend-tooltip,
.legend-info:focus-within .legend-tooltip {
  opacity: 1;
  visibility: visible;
}
</style>
