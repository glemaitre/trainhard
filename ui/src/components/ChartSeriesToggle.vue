<script setup lang="ts">
// Curve show/hide section for a ChartLegendSelect dropdown, so a plot with
// several series keeps one legend instead of a second corner control.

export interface ChartSeriesToggleItem {
  value: string;
  label: string;
  /** CSS colour, e.g. `var(--data-brand)`. */
  color: string;
  shape?: "line" | "dashed" | "bar";
}

const props = defineProps<{
  items: ChartSeriesToggleItem[];
  modelValue: string[];
}>();

const emit = defineEmits<{
  "update:modelValue": [value: string[]];
}>();

function toggle(value: string) {
  const shown = new Set(props.modelValue);
  if (shown.has(value)) shown.delete(value);
  else shown.add(value);
  emit(
    "update:modelValue",
    props.items.map((item) => item.value).filter((item) => shown.has(item))
  );
}
</script>

<template>
  <section v-if="items.length > 1" class="section">
    <h3 class="heading">Curves</h3>
    <button
      v-for="item in items"
      :key="item.value"
      type="button"
      class="option"
      :class="{ hidden: !modelValue.includes(item.value) }"
      :aria-pressed="modelValue.includes(item.value)"
      @click="toggle(item.value)"
    >
      <i
        class="fa-solid check"
        :class="modelValue.includes(item.value) ? 'fa-check' : 'fa-minus'"
        aria-hidden="true"
      />
      <span class="swatch" :class="item.shape ?? 'line'" :style="{ color: item.color }" />
      <span>{{ item.label }}</span>
    </button>
  </section>
</template>

<style scoped>
.section {
  display: flex;
  min-width: 14rem;
  flex-direction: column;
  padding-bottom: var(--numbers-6);
}

.heading {
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-6);
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

/* Indented under the heading, so the rows read as belonging to the section. */
.option {
  display: flex;
  width: 100%;
  min-height: var(--numbers-36);
  align-items: center;
  padding: var(--numbers-6) var(--numbers-16) var(--numbers-6) var(--numbers-26);
  border: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-8);
  text-align: left;
  white-space: nowrap;
}

.option:hover {
  background: var(--background-hover);
}

.option.hidden {
  color: var(--content-muted);
}

.check {
  width: var(--numbers-12);
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
  text-align: center;
}

.swatch {
  display: inline-block;
  flex-shrink: 0;
}

.option.hidden .swatch {
  opacity: 0.4;
}

.swatch.line,
.swatch.dashed {
  width: var(--numbers-18);
  border-top: var(--stroke-width-lg) solid currentcolor;
}

.swatch.dashed {
  border-top-style: dashed;
}

.swatch.bar {
  width: var(--numbers-9);
  height: var(--numbers-9);
  border-radius: var(--numbers-2);
  background: currentcolor;
}

@media (pointer: coarse), (width <= 800px) {
  .option {
    min-height: var(--numbers-44);
  }
}
</style>
