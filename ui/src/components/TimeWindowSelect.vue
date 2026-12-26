<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import {
  isIsoDay,
  TIME_WINDOW_ROLLING_PRESETS,
  timeWindowBounds,
  type TimeWindow,
  type TimeWindowPreset,
} from "../lib/timeWindow";

const { rideCount = null } = defineProps<{
  /** Ride count shown on the right of the Date heading, when known. */
  rideCount?: number | null;
}>();

const timeWindow = defineModel<TimeWindow>({ required: true });

const PRESET_LABELS: Record<Exclude<TimeWindowPreset, "custom">, string> = {
  "1m": "1 mo",
  "3m": "3 mo",
  "6m": "6 mo",
  "1y": "12 mo",
};

const options = TIME_WINDOW_ROLLING_PRESETS.map((preset) => ({
  value: preset,
  label: PRESET_LABELS[preset],
}));

const mode = ref<TimeWindowPreset>(timeWindow.value.preset);
const bounds = timeWindowBounds(timeWindow.value);
const draftStart = ref(bounds.start);
const draftEnd = ref(bounds.end);
const typing = ref(false);

const rangeValid = computed(
  () => isIsoDay(draftStart.value) && isIsoDay(draftEnd.value) && draftStart.value <= draftEnd.value
);

const rideCountLabel = computed(() => {
  if (rideCount == null) return "";
  return `${rideCount} ${rideCount === 1 ? "ride" : "rides"}`;
});

watch(timeWindow, syncFromModel);

function syncFromModel() {
  mode.value = timeWindow.value.preset;
  const next = timeWindowBounds(timeWindow.value);
  draftStart.value = next.start;
  draftEnd.value = next.end;
}

function commit(next: TimeWindow) {
  timeWindow.value = next;
  // A parent can reject a duplicate window: re-read the model once it settles.
  void nextTick(syncFromModel);
}

function onSelect(preset: Exclude<TimeWindowPreset, "custom">) {
  mode.value = preset;
  const next = timeWindowBounds({ preset });
  draftStart.value = next.start;
  draftEnd.value = next.end;
  commit({ preset });
}

function applyRange() {
  if (!rangeValid.value) return;
  mode.value = "custom";
  if (
    timeWindow.value.preset === "custom" &&
    timeWindow.value.start === draftStart.value &&
    timeWindow.value.end === draftEnd.value
  ) {
    return;
  }
  commit({ preset: "custom", start: draftStart.value, end: draftEnd.value });
}

function onDateKeydown(event: KeyboardEvent) {
  if (event.key === "Enter") {
    applyRange();
    return;
  }
  typing.value = true;
}

function onDatePointerDown() {
  // A pick from the calendar popup sends no key press.
  typing.value = false;
}

function onDateChange() {
  if (!typing.value) applyRange();
}

function onDateBlur() {
  typing.value = false;
  applyRange();
}
</script>

<template>
  <section class="date-section">
    <div class="heading-row">
      <h3 class="heading">Date</h3>
      <span v-if="rideCount != null" class="detail">{{ rideCountLabel }}</span>
    </div>
    <div class="segments" role="group" aria-label="Date preset">
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        class="segment"
        :class="{ selected: option.value === mode }"
        :aria-pressed="option.value === mode"
        @click="onSelect(option.value)"
      >
        {{ option.label }}
      </button>
    </div>
    <div class="range" :class="{ selected: mode === 'custom' }">
      <span>From</span>
      <input
        v-model="draftStart"
        type="date"
        :max="draftEnd || undefined"
        aria-label="From"
        @keydown="onDateKeydown"
        @pointerdown="onDatePointerDown"
        @change="onDateChange"
        @blur="onDateBlur"
      />
      <span>to</span>
      <input
        v-model="draftEnd"
        type="date"
        :min="draftStart || undefined"
        aria-label="To"
        @keydown="onDateKeydown"
        @pointerdown="onDatePointerDown"
        @change="onDateChange"
        @blur="onDateBlur"
      />
    </div>
  </section>
</template>

<style scoped>
.date-section {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-12);
  gap: var(--numbers-8);
}

.heading-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.heading {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

.detail {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.segments {
  display: grid;
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  grid-template-columns: repeat(4, 1fr);
}

.segment {
  min-height: var(--numbers-28);
  padding: var(--numbers-4) 0;
  border: 0;
  border-left: var(--stroke-width-md) solid var(--border-primary);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
}

.segment:first-child {
  border-left: 0;
}

.segment:hover {
  background: var(--background-hover);
}

.segment.selected {
  background: var(--background-brand-subtle);
  color: var(--content-brand-strong);
  font-weight: var(--font-weight-semibold);
}

.range {
  display: flex;
  align-items: center;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-6);
}

.range.selected {
  color: var(--content-brand-strong);
}

.range input {
  width: 0;
  min-width: 0;
  flex: 1;
  padding: var(--numbers-4) var(--numbers-6);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  font-size: var(--text-size-caption);
}

.segment:focus-visible,
.range input:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-1) * -1);
}
</style>
