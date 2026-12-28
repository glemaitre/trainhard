<script setup lang="ts">
// X-axis section for a ChartLegendSelect dropdown, so ride curves can switch
// between elapsed time and distance without a second corner control.

export type ChartXDomain = "time" | "distance";

const props = withDefaults(
  defineProps<{
    modelValue: ChartXDomain;
    distanceDisabled?: boolean;
  }>(),
  { distanceDisabled: false }
);

const emit = defineEmits<{
  "update:modelValue": [value: ChartXDomain];
}>();

const options: { value: ChartXDomain; label: string; icon: string }[] = [
  { value: "time", label: "Time", icon: "fa-solid fa-clock" },
  { value: "distance", label: "Distance", icon: "fa-solid fa-route" },
];

function select(value: ChartXDomain) {
  if (value === "distance" && props.distanceDisabled) return;
  emit("update:modelValue", value);
}
</script>

<template>
  <section class="section">
    <h3 class="heading">X-axis</h3>
    <button
      v-for="item in options"
      :key="item.value"
      type="button"
      class="option"
      :class="{ hidden: modelValue !== item.value }"
      :aria-pressed="modelValue === item.value"
      :disabled="item.value === 'distance' && distanceDisabled"
      @click="select(item.value)"
    >
      <i
        class="fa-solid check"
        :class="modelValue === item.value ? 'fa-check' : 'fa-minus'"
        aria-hidden="true"
      />
      <i :class="item.icon" aria-hidden="true" />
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
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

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

.option:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.check {
  width: var(--numbers-12);
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
  text-align: center;
}

@media (pointer: coarse), (width <= 800px) {
  .option {
    min-height: var(--numbers-44);
  }
}
</style>
