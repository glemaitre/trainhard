<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";

type Segment = "hours" | "minutes" | "seconds";

const MAX_DURATION_S = 99 * 3600 + 59 * 60 + 59;
const SEGMENTS: Segment[] = ["hours", "minutes", "seconds"];

const props = withDefaults(
  defineProps<{
    modelValue: number | null;
    min?: number;
    max?: number;
    required?: boolean;
    disabled?: boolean;
    ariaLabel?: string;
  }>(),
  { min: 0, max: MAX_DURATION_S, required: false, disabled: false, ariaLabel: "Duration" }
);

const emit = defineEmits<{
  "update:modelValue": [value: number | null];
}>();

const inputs = ref<Partial<Record<Segment, HTMLInputElement>>>({});
const active = ref<Segment | null>(null);
const hours = ref("");
const minutes = ref("");
const seconds = ref("");

const effectiveMax = computed(() => Math.min(props.max, MAX_DURATION_S));

function segmentRef(segment: Segment, el: unknown) {
  if (el instanceof HTMLInputElement) inputs.value[segment] = el;
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function setFromSeconds(value: number | null) {
  if (value == null) {
    hours.value = "";
    minutes.value = "";
    seconds.value = "";
    return;
  }
  const bounded = Math.max(0, Math.min(MAX_DURATION_S, Math.round(value)));
  hours.value = pad(Math.floor(bounded / 3600));
  minutes.value = pad(Math.floor((bounded % 3600) / 60));
  seconds.value = pad(bounded % 60);
}

function setSegmentValue(segment: Segment, value: string) {
  if (segment === "hours") hours.value = value;
  else if (segment === "minutes") minutes.value = value;
  else seconds.value = value;
}

function parsedSeconds(): number | null {
  if (!hours.value && !minutes.value && !seconds.value) return null;
  if (!hours.value || !minutes.value || !seconds.value) return null;
  if (Number(minutes.value) > 59 || Number(seconds.value) > 59) return null;
  return Number(hours.value) * 3600 + Number(minutes.value) * 60 + Number(seconds.value);
}

function publishComplete() {
  const value = parsedSeconds();
  if (value != null && value >= props.min && value <= effectiveMax.value) {
    if (value !== props.modelValue) emit("update:modelValue", value);
  }
}

function focusSegment(segment: Segment) {
  void nextTick(() => {
    const input = inputs.value[segment];
    input?.focus();
    input?.select();
  });
}

function onFocus(segment: Segment, event: FocusEvent) {
  active.value = segment;
  (event.target as HTMLInputElement).select();
}

function onInput(segment: Segment, event: Event) {
  const input = event.target as HTMLInputElement;
  let digits = input.value.replace(/\D/g, "").slice(0, 2);
  if (digits.length === 2 && segment !== "hours") digits = pad(Math.min(59, Number(digits)));
  setSegmentValue(segment, digits);
  input.value = digits;
  publishComplete();
  if (digits.length === 2) {
    const next = SEGMENTS[SEGMENTS.indexOf(segment) + 1];
    if (next) focusSegment(next);
  }
}

function commit() {
  const allEmpty = !hours.value && !minutes.value && !seconds.value;
  if (allEmpty) {
    if (props.required) {
      setFromSeconds(props.modelValue);
      return;
    }
    if (props.modelValue !== null) emit("update:modelValue", null);
    return;
  }

  const raw =
    Number(hours.value || 0) * 3600 +
    Math.min(59, Number(minutes.value || 0)) * 60 +
    Math.min(59, Number(seconds.value || 0));
  const bounded = Math.max(props.min, Math.min(effectiveMax.value, raw));
  setFromSeconds(bounded);
  if (bounded !== props.modelValue) emit("update:modelValue", bounded);
}

function onBlur(event: FocusEvent) {
  const next = event.relatedTarget;
  if (next instanceof Node && (event.currentTarget as HTMLElement).parentElement?.contains(next))
    return;
  active.value = null;
  commit();
}

function onKeydown(segment: Segment, event: KeyboardEvent) {
  if (event.key === "Enter") {
    commit();
    return;
  }
  if (event.key === "ArrowLeft") {
    const previous = SEGMENTS[SEGMENTS.indexOf(segment) - 1];
    if (previous) {
      event.preventDefault();
      focusSegment(previous);
    }
    return;
  }
  if (event.key === "ArrowRight") {
    const next = SEGMENTS[SEGMENTS.indexOf(segment) + 1];
    if (next) {
      event.preventDefault();
      focusSegment(next);
    }
    return;
  }
  if (event.ctrlKey || event.metaKey || event.altKey || event.key.length !== 1) return;
  if (!/\d/.test(event.key)) event.preventDefault();
}

setFromSeconds(props.modelValue);

watch(
  () => props.modelValue,
  (value) => {
    if (active.value == null) setFromSeconds(value);
  }
);
</script>

<template>
  <span
    class="duration-input"
    :class="{ disabled, focused: active != null }"
    role="group"
    :aria-label="ariaLabel"
  >
    <input
      :ref="(el) => segmentRef('hours', el)"
      class="duration-segment"
      :class="{ active: active === 'hours' }"
      type="text"
      inputmode="numeric"
      maxlength="2"
      placeholder="00"
      :value="hours"
      :required="required"
      :disabled="disabled"
      :aria-label="`${ariaLabel} hours`"
      @focus="onFocus('hours', $event)"
      @input="onInput('hours', $event)"
      @blur="onBlur"
      @keydown="onKeydown('hours', $event)"
    />
    <span aria-hidden="true">:</span>
    <input
      :ref="(el) => segmentRef('minutes', el)"
      class="duration-segment"
      :class="{ active: active === 'minutes' }"
      type="text"
      inputmode="numeric"
      maxlength="2"
      placeholder="00"
      :value="minutes"
      :required="required"
      :disabled="disabled"
      :aria-label="`${ariaLabel} minutes`"
      @focus="onFocus('minutes', $event)"
      @input="onInput('minutes', $event)"
      @blur="onBlur"
      @keydown="onKeydown('minutes', $event)"
    />
    <span aria-hidden="true">:</span>
    <input
      :ref="(el) => segmentRef('seconds', el)"
      class="duration-segment"
      :class="{ active: active === 'seconds' }"
      type="text"
      inputmode="numeric"
      maxlength="2"
      placeholder="00"
      :value="seconds"
      :required="required"
      :disabled="disabled"
      :aria-label="`${ariaLabel} seconds`"
      @focus="onFocus('seconds', $event)"
      @input="onInput('seconds', $event)"
      @blur="onBlur"
      @keydown="onKeydown('seconds', $event)"
    />
  </span>
</template>

<style scoped>
.duration-input {
  display: inline-flex;
  width: fit-content;
  align-items: center;
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-tertiary);
  font: inherit;
  font-variant-numeric: tabular-nums;
}

.duration-input.focused {
  border-color: var(--color-brand);
  box-shadow: var(--focus-ring);
}

.duration-input.disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.duration-segment {
  width: 2ch !important;
  min-width: 2ch !important;
  padding: 0 !important;
  border: 0 !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  color: var(--content-primary);
  font: inherit;
  font-variant-numeric: tabular-nums;
  outline: 0 !important;
  text-align: center;
}

.duration-segment.active {
  color: var(--content-brand);
}

.duration-segment:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.duration-segment::placeholder {
  color: var(--content-muted);
  opacity: 1;
}
</style>
