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
  <section class="section">
    <h3 class="heading">Curves</h3>
    <button
      v-for="item in items"
      :key="item.value"
      type="button"
      class="option"
      :class="{ hidden: !modelValue.includes(item.value) }"
      role="menuitemcheckbox"
      :aria-checked="modelValue.includes(item.value)"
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
.option {
  display: flex;
  width: 100%;
  min-height: 2.25rem;
  align-items: center;
  padding: 0.4rem 1rem 0.4rem 1.6rem;
  border: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: 0.5rem;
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
  width: 0.75rem;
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
  width: 18px;
  border-top: 2px solid currentcolor;
}

.swatch.dashed {
  border-top-style: dashed;
}

.swatch.bar {
  width: 9px;
  height: 9px;
  border-radius: 2px;
  background: currentcolor;
}
</style>
