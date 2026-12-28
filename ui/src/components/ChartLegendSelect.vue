<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import DropdownMenu from "./DropdownMenu.vue";

export interface ChartLegendSeries {
  /** CSS colour for the stroke and dates, e.g. `var(--data-brand)`. */
  color: string;
  /** Optional title such as "This ride" in place of the from–to phrase. */
  label?: string;
  range: { start: string; end: string };
  /** Optional note such as an effort level chip. */
  chip?: string;
}

const {
  title,
  range,
  suffix,
  series,
  interactive = true,
} = defineProps<{
  title: string;
  /** Render only the title when false; range, suffix, series, and slot content are omitted. */
  interactive?: boolean;
  /** Formatted bounds on the title row when there is only one window. */
  range?: { start: string; end: string };
  /** Trailing note on the title row, e.g. the plotted metric. */
  suffix?: string;
  /** Extra windows listed under the title, each with its own colour. */
  series?: ChartLegendSeries[];
}>();

const root = ref<HTMLElement | null>(null);

const stacked = computed(() => (series?.length ?? 0) > 0);

function focusHeader() {
  void nextTick(() => root.value?.querySelector<HTMLElement>(".header")?.focus());
}
</script>

<template>
  <div ref="root" class="chart-legend-select">
    <div v-if="$slots.info" class="info">
      <slot name="info" />
    </div>
    <span v-if="!interactive" class="trigger static-title">{{ title }}</span>
    <DropdownMenu v-else align="right" in-place :menu="false" @open="focusHeader">
      <template #trigger="{ open, toggle, triggerAttrs, inPanel }">
        <button
          v-bind="triggerAttrs"
          type="button"
          :class="inPanel ? 'header' : ['trigger', { open, stacked }]"
          :aria-label="inPanel ? undefined : title"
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
          <template v-if="!inPanel || !open">
            <span v-for="(item, index) in series" :key="index" class="series">
              <span class="stroke" :style="{ background: item.color }" />
              <span v-if="item.label">{{ item.label }}</span>
              <template v-if="item.label && item.range.start === item.range.end">
                <span class="date">{{ item.range.start }}</span>
              </template>
              <template v-else>
                <span>from</span>
                <span class="date">{{ item.range.start }}</span>
                <span>to</span>
                <span class="date">{{ item.range.end }}</span>
              </template>
              <span v-if="item.chip" class="chip">{{ item.chip }}</span>
            </span>
          </template>
        </button>
      </template>
      <slot />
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

.chart-legend-select :deep(.dropdown-panel) {
  width: min(25rem, calc(100vw - var(--numbers-32)));
  font-size: var(--text-size-caption);
}

.chart-legend-select :deep(.dropdown-body) {
  border-top: var(--stroke-width-md) solid var(--border-primary);
}

.trigger {
  display: inline-flex;
  min-height: var(--numbers-24);
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-4);
  line-height: inherit;
}

/* The open panel carries the title instead of showing it twice. */
.trigger.open {
  visibility: hidden;
}

.static-title {
  display: inline-block;
  overflow: hidden;
  min-height: var(--numbers-24);
  cursor: default;
  line-height: var(--numbers-24);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header {
  display: flex;
  width: 100%;
  min-height: 0;
  flex-shrink: 0;
  align-items: center;
  padding: var(--numbers-8) var(--numbers-12);
  border: 0;
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  font-weight: var(--font-weight-semibold);
  text-align: left;
}

.head,
.series {
  display: inline-flex;
  min-height: 1lh;
  align-items: center;
  gap: var(--numbers-4);
}

.header .head,
.trigger .head {
  max-width: 100%;
}

.header .head {
  width: 100%;
  flex-wrap: wrap;
}

.trigger .head {
  flex-wrap: nowrap;
}

.trigger .head > span {
  min-width: 0;
}

.trigger .head > span:first-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trigger .date,
.header .date {
  color: var(--content-brand);
}

.series .date {
  color: var(--content-secondary);
}

.trigger i,
.header i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
}

.header .head i {
  margin-left: auto;
}

.stroke {
  display: inline-block;
  width: var(--numbers-14);
  height: var(--numbers-2);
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
  outline-offset: var(--numbers-2);
}

.header:focus-visible {
  border-radius: var(--radius-sm);
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-2) * -1);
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
