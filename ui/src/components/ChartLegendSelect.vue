<script setup lang="ts">
import { computed } from "vue";
import DropdownMenu from "./DropdownMenu.vue";

export interface ChartLegendSeries {
  /** CSS colour for the stroke and dates, e.g. `var(--data-brand)`. */
  color: string;
  range: { start: string; end: string };
  /** Optional note such as an effort level chip. */
  chip?: string;
}

const {
  title,
  range,
  suffix,
  series,
  scrollable = false,
} = defineProps<{
  title: string;
  /** Formatted bounds on the title row when there is only one window. */
  range?: { start: string; end: string };
  /** Trailing note on the title row, e.g. the plotted metric. */
  suffix?: string;
  /** Extra windows listed under the title, each with its own colour. */
  series?: ChartLegendSeries[];
  scrollable?: boolean;
}>();

const stacked = computed(() => (series?.length ?? 0) > 0);
</script>

<template>
  <div class="chart-legend-select">
    <div v-if="$slots.info" class="info">
      <slot name="info" />
    </div>
    <DropdownMenu align="right" :scrollable="scrollable">
      <template #trigger="{ open, toggle, triggerAttrs }">
        <button
          v-bind="triggerAttrs"
          type="button"
          class="trigger"
          :class="{ open, stacked }"
          :aria-label="title"
          @click="toggle"
        >
          <span class="head">
            <span>{{ title }}</span>
            <template v-if="range && !stacked">
              <span>from</span>
              <span class="date">{{ range.start }}</span>
              <span>to</span>
              <span class="date">{{ range.end }}</span>
            </template>
            <span v-if="suffix">· {{ suffix }}</span>
            <i
              class="fa-solid"
              :class="open ? 'fa-chevron-up' : 'fa-chevron-down'"
              aria-hidden="true"
            />
          </span>
          <span v-for="(item, index) in series" :key="index" class="series">
            <span class="stroke" :style="{ background: item.color }" />
            <span>from</span>
            <span class="date" :style="{ color: item.color }">{{ item.range.start }}</span>
            <span>to</span>
            <span class="date" :style="{ color: item.color }">{{ item.range.end }}</span>
            <span v-if="item.chip" class="chip">{{ item.chip }}</span>
          </span>
        </button>
      </template>
      <template #default="{ close }">
        <slot :close="close" />
      </template>
    </DropdownMenu>
  </div>
</template>

<style scoped>
.chart-legend-select {
  position: relative;
  display: inline-flex;

  /* Icon and title are siblings (the info control cannot live inside the
   * trigger button). Centre them against each other on the single-line case
   * (Fitness–Fatigue). A stacked trigger is taller, so that case pins both
   * to the first line instead — see :has(.stacked) below. */
  align-items: center;
  gap: var(--numbers-6);
  pointer-events: auto;
}

.chart-legend-select:has(.stacked) {
  align-items: flex-start;
}

.trigger {
  display: inline-flex;
  flex-direction: column;
  align-items: flex-end;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-4);
  line-height: inherit;
}

.head,
.series {
  display: inline-flex;
  min-height: 1lh;
  align-items: center;
  gap: var(--numbers-4);
}

.trigger .date {
  color: var(--color-brand);
}

.trigger i {
  font-size: var(--text-size-tiny);
}

.stroke {
  display: inline-block;
  width: var(--numbers-14);
  height: var(--numbers-1);
  flex-shrink: 0;
  background: var(--content-muted);
}

.chip {
  padding: 0 var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-tiny);
  line-height: var(--line-height-snug);
  white-space: nowrap;
}

.trigger:focus-visible {
  border-radius: var(--radius-sm);
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: var(--numbers-1);
}

.info {
  display: inline-flex;

  /* Same used height as `.head`, so a stacked legend still centres the
   * glyph on the title row after the parent switches to flex-start. */
  height: 1lh;
  align-items: center;
  justify-content: center;
}
</style>
