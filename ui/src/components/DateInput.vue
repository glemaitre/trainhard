<script setup lang="ts">
import { ref } from "vue";

withDefaults(
  defineProps<{
    /** Date rendered in our own format; the native field only picks a value. */
    label: string;
    disabled?: boolean;
    ariaLabel?: string;
  }>(),
  {
    disabled: false,
    ariaLabel: "Date",
  }
);

const model = defineModel<string>({ required: true });
const field = ref<HTMLInputElement | null>(null);

function openPicker() {
  const input = field.value;
  if (!input) return;
  input.value = model.value;
  if (input.showPicker) input.showPicker();
  else input.focus();
}

function commit(event: Event) {
  const value = (event.target as HTMLInputElement).value;
  if (value) model.value = value;
}
</script>

<template>
  <span v-if="disabled" class="date-input readonly">{{ label }}</span>
  <span v-else class="date-input">
    <button
      type="button"
      class="date-trigger"
      :aria-label="`${ariaLabel}, ${label}`"
      @click="openPicker"
    >
      {{ label }}
    </button>
    <input ref="field" class="date-field" type="date" tabindex="-1" @change="commit" />
  </span>
</template>

<style scoped>
.date-input {
  position: relative;
  display: inline-flex;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.date-trigger {
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font: inherit;
  white-space: nowrap;
}

.date-trigger:hover,
.date-trigger:focus-visible {
  color: var(--content-brand);
  text-decoration: underline;
  text-decoration-thickness: var(--stroke-width-lg);
  text-underline-offset: var(--numbers-4);
}

/* Kept in the layout so the browser anchors the calendar to the label. */
.date-field {
  position: absolute;
  width: 100%;
  height: 100%;
  border: 0;
  inset: 0;
  opacity: 0;
  pointer-events: none;
}
</style>
