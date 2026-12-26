<script setup lang="ts">
import { computed, ref } from "vue";
import {
  effortCaption,
  effortValueText,
  formatEffortNumber,
  thinEffortLabelIndices,
} from "../lib/effort";

const props = withDefaults(
  defineProps<{
    modelValue: number;
    levels: number[];
    /** Highest reachable level; levels above it are hatched and unselectable. */
    maxValue?: number | null;
    perKg?: boolean;
    color?: string;
    disabled?: boolean;
    hint?: string;
    /** Render the Effort label and caption row; hosts may show them in a header instead. */
    showHeader?: boolean;
    /** Accessible name of the slider. */
    label?: string;
  }>(),
  {
    maxValue: null,
    perKg: false,
    color: "var(--data-brand)",
    disabled: false,
    hint: "",
    showHeader: true,
    label: "Effort",
  }
);

const emit = defineEmits<{
  "update:modelValue": [value: number];
}>();

const track = ref<HTMLElement | null>(null);
const scale = ref<HTMLElement | null>(null);
const dragging = ref(false);

const allLevels = computed(() => (props.levels.length > 0 ? props.levels : [0]));

const lastSelectableIndex = computed(() => {
  if (props.maxValue == null) return allLevels.value.length - 1;
  let index = 0;
  allLevels.value.forEach((level, i) => {
    if (level <= props.maxValue!) index = i;
  });
  return index;
});

const maxSelectable = computed(() => allLevels.value[lastSelectableIndex.value] ?? 0);
const hasHatched = computed(() => lastSelectableIndex.value < allLevels.value.length - 1);

const selectedIndex = computed(() => {
  const levels = allLevels.value;
  let best = 0;
  let bestDistance = Infinity;
  levels.forEach((level, index) => {
    const distance = Math.abs(level - props.modelValue);
    if (distance < bestDistance) {
      best = index;
      bestDistance = distance;
    }
  });
  return Math.min(best, lastSelectableIndex.value);
});

const selectedLevel = computed(() => allLevels.value[selectedIndex.value] ?? 0);

const caption = computed(() => effortCaption(selectedLevel.value, props.perKg));

const valueText = computed(() => effortValueText(selectedLevel.value, props.perKg));

const labelIndices = computed(() =>
  thinEffortLabelIndices(allLevels.value.length, selectedIndex.value)
);

function percent(index: number): number {
  if (allLevels.value.length <= 1) return 0;
  return (index / (allLevels.value.length - 1)) * 100;
}

function styleForIndex(index: number): Record<string, string> {
  return { left: `${percent(index)}%` };
}

function labelStyle(index: number): Record<string, string> {
  if (index === 0) return { left: "0" };
  if (index === allLevels.value.length - 1) return { right: "0" };
  return { left: `${percent(index)}%`, transform: "translateX(-50%)" };
}

function selectIndex(index: number) {
  if (props.disabled) return;
  const clamped = Math.min(Math.max(index, 0), lastSelectableIndex.value);
  const next = allLevels.value[clamped];
  if (next != null && next !== selectedLevel.value) emit("update:modelValue", next);
}

function selectFromClientX(clientX: number) {
  const element = scale.value;
  if (!element || props.disabled) return;
  const rect = element.getBoundingClientRect();
  if (rect.width <= 0) return;
  const fraction = Math.min(Math.max((clientX - rect.left) / rect.width, 0), 1);
  const index = Math.round(fraction * (allLevels.value.length - 1));
  selectIndex(index);
}

function onPointerDown(event: PointerEvent) {
  if (props.disabled || event.button > 0) return;
  event.preventDefault();
  dragging.value = true;
  track.value?.setPointerCapture?.(event.pointerId);
  track.value?.focus();
  selectFromClientX(event.clientX);
}

function onPointerMove(event: PointerEvent) {
  if (!dragging.value) return;
  selectFromClientX(event.clientX);
}

function endDrag(event: PointerEvent) {
  if (!dragging.value) return;
  dragging.value = false;
  if (track.value?.hasPointerCapture?.(event.pointerId)) {
    track.value.releasePointerCapture(event.pointerId);
  }
}

function onKeydown(event: KeyboardEvent) {
  if (props.disabled) return;
  let next: number | null = null;
  if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = selectedIndex.value - 1;
  else if (event.key === "ArrowRight" || event.key === "ArrowUp") next = selectedIndex.value + 1;
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = lastSelectableIndex.value;
  if (next == null) return;
  event.preventDefault();
  selectIndex(next);
}
</script>

<template>
  <div class="effort-slider" :class="{ disabled }">
    <div v-if="showHeader" class="top">
      <span class="label">Effort</span>
      <span class="caption" :style="{ color }">{{ caption }}</span>
    </div>
    <div
      ref="track"
      class="track"
      role="slider"
      :tabindex="disabled ? -1 : 0"
      :aria-label="label"
      aria-valuemin="0"
      :aria-valuemax="maxSelectable"
      :aria-valuenow="selectedLevel"
      :aria-valuetext="valueText"
      :aria-disabled="disabled ? 'true' : undefined"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="endDrag"
      @pointercancel="endDrag"
      @keydown="onKeydown"
    >
      <div ref="scale" class="scale">
        <div class="rail" />
        <div
          v-if="hasHatched"
          class="hatch"
          :style="{ left: `${percent(lastSelectableIndex)}%` }"
          aria-hidden="true"
        />
        <span
          v-for="(level, index) in allLevels"
          :key="level"
          class="tick"
          :class="{ hatched: index > lastSelectableIndex }"
          :style="styleForIndex(index)"
          aria-hidden="true"
        />
        <span
          class="thumb"
          :style="{ left: `${percent(selectedIndex)}%`, background: color }"
          aria-hidden="true"
        />
        <template v-for="(level, index) in allLevels" :key="`label-${level}`">
          <span
            v-if="labelIndices.has(index)"
            class="tick-label"
            :style="labelStyle(index)"
            aria-hidden="true"
          >
            {{ level === 0 ? "Fresh" : formatEffortNumber(level) }}
          </span>
        </template>
      </div>
    </div>
    <p v-if="disabled && hint" class="hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.effort-slider {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-4);
}

.effort-slider.disabled {
  opacity: 0.55;
}

.top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.label {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.caption {
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.track {
  padding: 0 var(--numbers-8);
  border-radius: var(--radius-sm);
  cursor: pointer;
  outline: none;
  touch-action: none;
}

.track:focus-visible {
  box-shadow: 0 0 0 2px var(--border-focus);
}

.effort-slider.disabled .track {
  cursor: not-allowed;
}

.scale {
  position: relative;
  height: var(--numbers-28);
}

.rail {
  position: absolute;
  top: var(--numbers-8);
  right: 0;
  left: 0;
  height: var(--numbers-6);
  border-radius: var(--radius-sm);
  background: var(--border-secondary);
}

.hatch {
  position: absolute;
  top: var(--numbers-8);
  right: 0;
  height: var(--numbers-6);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: repeating-linear-gradient(
    -45deg,
    var(--background-tertiary),
    var(--background-tertiary) var(--numbers-4),
    var(--border-secondary) var(--numbers-4),
    var(--border-secondary) var(--numbers-8)
  );
}

.tick {
  position: absolute;
  top: var(--numbers-6);
  width: var(--numbers-1);
  height: var(--numbers-8);
  background: var(--content-muted);
  transform: translateX(-50%);
}

.tick.hatched {
  opacity: 0.35;
}

.thumb {
  position: absolute;
  top: var(--numbers-4);
  width: var(--numbers-12);
  height: var(--numbers-12);
  box-sizing: border-box;
  border: var(--stroke-width-md) solid var(--background-card);
  border-radius: 50%;
  transform: translateX(-50%);
}

.tick-label {
  position: absolute;
  top: var(--numbers-18);
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
  line-height: var(--line-height-none);
  white-space: nowrap;
}

.hint {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-annotation);
  line-height: var(--line-height-snug);
}
</style>
