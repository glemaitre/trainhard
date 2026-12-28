<script setup lang="ts">
import type { ChartSeriesLegendItem } from "./ChartSeriesLegend.vue";

defineProps<{ items: ChartSeriesLegendItem[] }>();
</script>

<template>
  <ul class="chart-inline-legend" aria-label="Plotted series">
    <li v-for="item in items" :key="item.label" class="legend-item">
      <span
        class="legend-swatch"
        :class="item.shape ?? 'line'"
        :style="{ color: item.color }"
        aria-hidden="true"
      />
      <span>{{ item.label }}</span>
    </li>
  </ul>
</template>

<style scoped>
.chart-inline-legend {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  justify-content: center;
  padding: var(--numbers-6) 0 0;
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-4) var(--numbers-14);
  list-style: none;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-6);
  white-space: nowrap;
}

.legend-swatch {
  display: inline-block;
  flex-shrink: 0;
}

.legend-swatch.line,
.legend-swatch.dashed {
  width: var(--numbers-14);
  border-top: var(--stroke-width-lg) solid currentcolor;
}

.legend-swatch.dashed {
  border-top-style: dashed;
}

.legend-swatch.point {
  width: var(--numbers-9);
  height: var(--numbers-9);
  border-radius: 50%;
  background: currentcolor;
}

@media (width <= 800px) {
  .chart-inline-legend {
    gap: var(--numbers-2) var(--numbers-10);
  }
}
</style>
