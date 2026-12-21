<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  TIME_WINDOW_PRESET_LABELS,
  TIME_WINDOW_ROLLING_PRESETS,
  timeWindowBounds,
  type TimeWindow,
  type TimeWindowPreset,
} from "../lib/timeWindow";

const { hideHeading = false } = defineProps<{
  /** Drop the section heading when nested under a parent Windows row. */
  hideHeading?: boolean;
}>();

const timeWindow = defineModel<TimeWindow>({ required: true });

const emit = defineEmits<{
  done: [];
}>();

const options = TIME_WINDOW_ROLLING_PRESETS.map((preset) => ({
  value: preset,
  label: TIME_WINDOW_PRESET_LABELS[preset],
}));

const mode = ref<TimeWindowPreset>(timeWindow.value.preset);
const bounds = timeWindowBounds(timeWindow.value);
const draftStart = ref(bounds.start);
const draftEnd = ref(bounds.end);

watch(timeWindow, (value) => {
  mode.value = value.preset;
  const next = timeWindowBounds(value);
  draftStart.value = next.start;
  draftEnd.value = next.end;
});

const rangeValid = computed(
  () => draftStart.value !== "" && draftEnd.value !== "" && draftStart.value <= draftEnd.value
);

function onSelect(preset: Exclude<TimeWindowPreset, "custom">) {
  mode.value = preset;
  timeWindow.value = { preset };
  const next = timeWindowBounds({ preset });
  draftStart.value = next.start;
  draftEnd.value = next.end;
  emit("done");
}

function applyRange() {
  if (!rangeValid.value) return;
  mode.value = "custom";
  timeWindow.value = { preset: "custom", start: draftStart.value, end: draftEnd.value };
  emit("done");
}
</script>

<template>
  <section class="section" :class="{ nested: hideHeading }">
    <h3 v-if="!hideHeading" class="heading">Time of interest</h3>
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      class="option"
      :class="{ selected: option.value === mode }"
      role="menuitemradio"
      :aria-checked="option.value === mode"
      @click="onSelect(option.value)"
    >
      {{ option.label }}
    </button>
    <div class="range" :class="{ selected: mode === 'custom' }">
      <span>From</span>
      <input v-model="draftStart" type="date" :max="draftEnd" aria-label="From" />
      <span>to</span>
      <input v-model="draftEnd" type="date" :min="draftStart" aria-label="To" />
      <button type="button" class="apply" :disabled="!rangeValid" @click="applyRange">Apply</button>
    </div>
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
  text-align: left;
  white-space: nowrap;
}

.option.selected {
  color: var(--color-brand);
}

.option:hover {
  background: var(--background-hover);
}

.range {
  display: flex;
  align-items: center;
  padding: var(--numbers-6) var(--numbers-16) var(--numbers-6) var(--numbers-26);
  color: var(--content-secondary);
  gap: var(--numbers-6);
}

.range.selected {
  color: var(--color-brand);
}

.range input {
  padding: var(--numbers-4) var(--numbers-6);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  font-size: var(--text-size-caption);
}

.apply {
  padding: var(--numbers-4) var(--numbers-10);
  border: 0;
  border-radius: var(--radius-sm);
  margin-left: var(--numbers-1);
  background: var(--background-brand);
  color: var(--content-inverse);
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
}

.apply:disabled {
  background: var(--background-hover);
  color: var(--content-muted);
  cursor: not-allowed;
}

.section.nested .option,
.section.nested .range {
  padding-left: var(--numbers-6);
}
</style>
