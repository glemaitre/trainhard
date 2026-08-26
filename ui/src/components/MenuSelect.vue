<script setup lang="ts">
import { computed } from "vue";
import DropdownMenu from "./DropdownMenu.vue";

export interface MenuSelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

const props = withDefaults(
  defineProps<{
    modelValue: string;
    options: MenuSelectOption[];
    label?: string;
    ariaLabel?: string;
    placeholder?: string;
    align?: "left" | "right";
  }>(),
  { align: "right" }
);

const emit = defineEmits<{
  "update:modelValue": [string];
}>();

const selectedLabel = computed(
  () =>
    props.options.find((option) => option.value === props.modelValue)?.label ??
    props.placeholder ??
    props.modelValue
);
</script>

<template>
  <label class="menu-select">
    <span v-if="label" class="caption">{{ label }}</span>
    <DropdownMenu :align="align">
      <template #trigger="{ open, toggle, triggerAttrs }">
        <button
          v-bind="triggerAttrs"
          type="button"
          class="trigger"
          :class="{ open }"
          :aria-label="ariaLabel ?? (label ? `${label}: ${selectedLabel}` : selectedLabel)"
          @click="toggle"
        >
          <span>{{ selectedLabel }}</span>
          <i class="fa-solid fa-chevron-down" aria-hidden="true" />
        </button>
      </template>
      <template #default="{ close }">
        <button
          v-for="option in options"
          :key="option.value"
          type="button"
          class="option"
          :class="{ selected: option.value === modelValue }"
          :disabled="option.disabled"
          role="menuitem"
          @click="
            () => {
              close();
              if (!option.disabled) emit('update:modelValue', option.value);
            }
          "
        >
          {{ option.label }}
        </button>
      </template>
    </DropdownMenu>
  </label>
</template>

<style scoped>
.menu-select {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-8);
}

.caption {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.trigger {
  display: inline-flex;
  max-width: 16rem;
  align-items: center;
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  gap: var(--numbers-6);
}

.trigger:hover,
.trigger.open {
  color: var(--color-brand);
}

.trigger span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trigger i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  transition: transform 0.15s ease;
}

.trigger.open i {
  transform: rotate(180deg);
}

.option {
  display: flex;
  width: 100%;
  min-height: var(--numbers-44);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-11);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  text-align: left;
  white-space: nowrap;
}

.option:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.option:hover:not(:disabled),
.option.selected {
  background: var(--background-hover);
  color: var(--color-brand);
}

.option.selected {
  font-weight: var(--font-weight-semibold);
}
</style>
