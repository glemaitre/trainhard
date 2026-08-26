<script setup lang="ts">
// Colour key listed inside a ChartLegendSelect dropdown, for plots whose series
// are fixed rather than user-picked windows.

export interface ChartSeriesLegendItem {
  label: string;
  /** CSS colour, e.g. `var(--data-sky)`. */
  color: string;
  shape?: "line" | "dashed" | "point";
}

defineProps<{ items: ChartSeriesLegendItem[] }>();
</script>

<template>
  <section class="chart-series-legend">
    <h3 class="heading">Series</h3>
    <span v-for="item in items" :key="item.label" class="row">
      <span class="swatch" :class="item.shape ?? 'line'" :style="{ color: item.color }" />
      <span>{{ item.label }}</span>
    </span>
  </section>
</template>

<style scoped>
.chart-series-legend {
  display: flex;
  min-width: 14rem;
  flex-direction: column;
  padding-bottom: var(--numbers-6);
}

.heading {
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-6);
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

/* Indented under the heading, so the rows read as belonging to the section. */
.row {
  display: flex;
  min-height: var(--numbers-32);
  align-items: center;
  padding: var(--numbers-4) var(--numbers-16) var(--numbers-4) var(--numbers-26);
  color: var(--content-secondary);
  gap: var(--numbers-8);
  white-space: nowrap;
}

.swatch {
  display: inline-block;
  flex-shrink: 0;
}

.swatch.line,
.swatch.dashed {
  width: var(--numbers-18);
  border-top: var(--stroke-width-lg) solid currentcolor;
}

.swatch.dashed {
  border-top-style: dashed;
}

.swatch.point {
  width: var(--numbers-9);
  height: var(--numbers-9);
  border-radius: 50%;
  background: currentcolor;
}
</style>
