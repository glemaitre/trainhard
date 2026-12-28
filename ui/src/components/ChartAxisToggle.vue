<script setup lang="ts">
// X-axis section for a ChartLegendSelect dropdown, so ride curves can switch
// between elapsed time and distance without a second corner control.

export type ChartXDomain = "time" | "distance";

const props = withDefaults(
  defineProps<{
    modelValue: ChartXDomain;
    distanceDisabled?: boolean;
    showHeading?: boolean;
  }>(),
  { distanceDisabled: false, showHeading: true }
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
  <section class="section" :class="{ compact: !showHeading }">
    <h3 v-if="showHeading" class="heading">X-axis</h3>
    <div class="segmented" role="group" aria-label="X-axis">
      <button
        v-for="item in options"
        :key="item.value"
        type="button"
        class="segmented-btn"
        :class="{ active: modelValue === item.value }"
        :aria-pressed="modelValue === item.value"
        :disabled="item.value === 'distance' && distanceDisabled"
        @click="select(item.value)"
      >
        <i :class="item.icon" aria-hidden="true" />
        {{ item.label }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.section {
  display: flex;
  min-width: 14rem;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-12);
  gap: var(--numbers-8);
}

.section.compact {
  min-width: 0;
  padding: 0;
}

.heading {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

.segmented {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
}

.segmented-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--numbers-6);
}
</style>
