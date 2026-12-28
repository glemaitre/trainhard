<script setup lang="ts">
import ChartSelectorBar from "./ChartSelectorBar.vue";
import FloatingTooltip from "./FloatingTooltip.vue";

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
      <FloatingTooltip v-if="hint" :text="hint" placement="bottom-end" class="legend-info">
        <template #default="{ tooltipId }">
          <button
            type="button"
            class="legend-info-btn"
            :aria-label="`${title} help`"
            :aria-describedby="tooltipId"
          >
            <i class="fa-solid fa-circle-info" aria-hidden="true" />
          </button>
        </template>
      </FloatingTooltip>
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
  color: var(--content-brand);
  font-weight: var(--font-weight-semibold);
}

.legend-info {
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
  color: var(--content-brand);
  outline: none;
}
</style>
