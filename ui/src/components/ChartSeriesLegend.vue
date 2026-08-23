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
  padding-bottom: 0.35rem;
}

.heading {
  padding: 0.6rem 0.8rem 0.4rem;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

/* Indented under the heading, so the rows read as belonging to the section. */
.row {
  display: flex;
  min-height: 2rem;
  align-items: center;
  padding: 0.3rem 1rem 0.3rem 1.6rem;
  color: var(--content-secondary);
  gap: 0.5rem;
  white-space: nowrap;
}

.swatch {
  display: inline-block;
  flex-shrink: 0;
}

.swatch.line,
.swatch.dashed {
  width: 18px;
  border-top: 2px solid currentcolor;
}

.swatch.dashed {
  border-top-style: dashed;
}

.swatch.point {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: currentcolor;
}
</style>
