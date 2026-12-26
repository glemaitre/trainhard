<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, useId, watch } from "vue";

defineOptions({ inheritAttrs: false });

const HINT_MS = 2500;

const HINT = {
  letters: "This field accepts numbers only.",
  decimal: "This field accepts whole numbers only.",
  negative: "This field does not accept negative numbers.",
} as const;

type HintKind = keyof typeof HINT;

const props = withDefaults(
  defineProps<{
    modelValue: number | null;
    min?: number;
    max?: number;
    integer?: boolean;
    digits?: number;
    required?: boolean;
    disabled?: boolean;
  }>(),
  { integer: false, required: false, disabled: false }
);

const emit = defineEmits<{
  "update:modelValue": [value: number | null];
}>();

const hintId = useId();
const inputEl = ref<HTMLInputElement | null>(null);
const focused = ref(false);
const committed = ref<number | null>(props.modelValue);
const hint = ref<string | null>(null);
const hintPos = ref({ top: "0px", left: "0px" });
const raw = ref(format(props.modelValue));

let hintTimer: ReturnType<typeof setTimeout> | null = null;

function format(value: number | null): string {
  if (value == null) return "";
  return props.digits == null ? String(value) : value.toFixed(props.digits);
}

function negativesAllowed(): boolean {
  return props.min == null || props.min < 0;
}

function inRange(value: number): boolean {
  if (props.min != null && value < props.min) return false;
  if (props.max != null && value > props.max) return false;
  return true;
}

function clamp(value: number): number {
  let next = value;
  if (props.min != null && next < props.min) next = props.min;
  if (props.max != null && next > props.max) next = props.max;
  return next;
}

function parse(text: string): "empty" | "incomplete" | "invalid" | number {
  const trimmed = text.trim();
  if (trimmed === "") return "empty";
  if (trimmed === "-" || trimmed === "." || trimmed === "-." || trimmed.endsWith(".")) {
    return "incomplete";
  }
  if (props.integer && trimmed.includes(".")) return "invalid";
  const value = Number(trimmed);
  if (!Number.isFinite(value)) return "invalid";
  if (props.integer && !Number.isInteger(value)) return "invalid";
  return value;
}

function hintKindFor(ch: string): HintKind {
  if (ch === ".") return "decimal";
  if (ch === "-") return "negative";
  return "letters";
}

function rangeHint(): string | null {
  if (props.min != null && props.max != null) {
    return `This field accepts values from ${props.min} to ${props.max}.`;
  }
  if (props.min != null) return `This field accepts values of ${props.min} or more.`;
  if (props.max != null) return `This field accepts values of ${props.max} or less.`;
  return null;
}

function sanitize(text: string): { next: string; kind: HintKind | null } {
  let next = "";
  let sawDot = false;
  let kind: HintKind | null = null;
  for (const ch of text) {
    if (ch >= "0" && ch <= "9") {
      next += ch;
      continue;
    }
    if (ch === "-" && negativesAllowed() && next === "") {
      next += ch;
      continue;
    }
    if (ch === "." && !props.integer && !sawDot) {
      sawDot = true;
      next += ch;
      continue;
    }
    if (kind == null) kind = hintKindFor(ch);
  }
  return { next, kind };
}

function layoutHint() {
  const box = inputEl.value?.getBoundingClientRect();
  if (!box) return;
  hintPos.value = { top: `${box.bottom + 6}px`, left: `${box.left}px` };
}

function showHint(message: string) {
  hint.value = message;
  void nextTick(layoutHint);
  if (hintTimer) clearTimeout(hintTimer);
  hintTimer = setTimeout(() => {
    hint.value = null;
    hintTimer = null;
  }, HINT_MS);
}

function hideHint() {
  if (hintTimer) clearTimeout(hintTimer);
  hintTimer = null;
  hint.value = null;
}

function publish(value: number | null) {
  committed.value = value;
  if (value !== props.modelValue) emit("update:modelValue", value);
}

function commit() {
  const parsed = parse(raw.value);
  if (parsed === "empty") {
    if (props.required) {
      raw.value = format(committed.value);
      return;
    }
    raw.value = "";
    publish(null);
    return;
  }
  if (parsed === "incomplete" || parsed === "invalid") {
    raw.value = format(committed.value);
    return;
  }
  const next = clamp(parsed);
  const outOfRange = next !== parsed ? rangeHint() : null;
  if (outOfRange) showHint(outOfRange);
  raw.value = format(next);
  publish(next);
}

function applySanitized(el: HTMLInputElement, incoming: string) {
  const cursor = el.selectionStart ?? incoming.length;
  const { next, kind } = sanitize(incoming);
  const droppedBefore =
    incoming.slice(0, cursor).length - sanitize(incoming.slice(0, cursor)).next.length;
  raw.value = next;
  el.value = next;
  const pos = Math.max(0, cursor - droppedBefore);
  el.setSelectionRange(pos, pos);
  if (kind) showHint(HINT[kind]);
  return { value: next, rejected: kind != null };
}

function onInput(event: Event) {
  const el = event.target as HTMLInputElement;
  const { value, rejected } = applySanitized(el, el.value);
  const parsed = parse(value);
  if (typeof parsed !== "number") return;
  // Appending digits can only grow the value, so passing the maximum is final
  // and worth flagging right away. A value under the minimum is still on its
  // way to a valid one, so it waits for the commit.
  const above = props.max != null && parsed > props.max ? rangeHint() : null;
  if (above) showHint(above);
  if (!inRange(parsed)) return;
  if (!rejected) hideHint();
  publish(parsed);
}

function onFocus() {
  focused.value = true;
}

function onBlur() {
  focused.value = false;
  hideHint();
  commit();
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Enter") {
    commit();
    return;
  }
  if (event.ctrlKey || event.metaKey || event.altKey || event.key.length !== 1) return;
  const { kind } = sanitize(event.key);
  if (kind) {
    event.preventDefault();
    showHint(HINT[kind]);
  }
}

onBeforeUnmount(hideHint);

watch(
  () => [props.modelValue, props.digits] as const,
  ([value]) => {
    committed.value = value;
    if (!focused.value) raw.value = format(value);
  }
);
</script>

<template>
  <input
    ref="inputEl"
    v-bind="$attrs"
    type="text"
    :inputmode="integer ? 'numeric' : 'decimal'"
    :value="raw"
    :required="required"
    :disabled="disabled"
    :aria-describedby="hint ? hintId : undefined"
    autocomplete="off"
    @focus="onFocus"
    @input="onInput"
    @blur="onBlur"
    @keydown="onKeydown"
  />
  <Teleport to="body">
    <p
      v-if="hint"
      :id="hintId"
      class="hint"
      role="status"
      :style="{ top: hintPos.top, left: hintPos.left }"
    >
      {{ hint }}
    </p>
  </Teleport>
</template>

<style scoped>
input {
  font-variant-numeric: tabular-nums;
}

.hint {
  position: fixed;
  z-index: 2100;
  max-width: 16rem;
  padding: var(--numbers-6) var(--numbers-8);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  box-shadow: var(--shadow-popover);
  color: var(--content-warning);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-normal);
  line-height: var(--line-height-copy);
  pointer-events: none;
}
</style>
