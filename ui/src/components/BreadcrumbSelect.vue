<script setup lang="ts">
import type { BreadcrumbSelect } from "../composables/useBreadcrumb";
import DropdownMenu from "./DropdownMenu.vue";

defineProps<{
  select: BreadcrumbSelect;
  label: string;
}>();
</script>

<template>
  <DropdownMenu :max-visible-items="5">
    <template #trigger="{ open, toggle, triggerAttrs }">
      <button
        v-bind="triggerAttrs"
        type="button"
        class="breadcrumb-trigger"
        :class="{ open }"
        :aria-label="`${label}: ${select.label}`"
        :title="select.label"
        @click="toggle"
      >
        <span>{{ select.label }}</span>
        <i class="fa-solid fa-chevron-down" aria-hidden="true" />
      </button>
    </template>

    <template #default="{ close }">
      <button
        v-for="option in select.options"
        :key="option.key"
        type="button"
        class="breadcrumb-option"
        :class="{ selected: option.key === select.activeKey }"
        :disabled="option.disabled"
        role="menuitem"
        @click="
          () => {
            close();
            select.select(option.key);
          }
        "
      >
        <i v-if="option.icon" :class="option.icon" aria-hidden="true" />
        <span>{{ option.label }}</span>
      </button>
    </template>
  </DropdownMenu>
</template>

<style scoped>
.breadcrumb-trigger {
  display: inline-flex;
  min-width: 0;
  max-width: 100%;
  align-items: center;
  padding: var(--numbers-6) var(--numbers-8);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-6);
  white-space: nowrap;
}

.breadcrumb-trigger:hover,
.breadcrumb-trigger.open {
  background: var(--background-hover);
  color: var(--content-brand);
}

.breadcrumb-trigger span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.breadcrumb-trigger i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  transition: transform 0.15s ease;
}

.breadcrumb-option {
  display: flex;
  width: 100%;
  max-width: calc(100vw - var(--numbers-48));
  min-height: var(--numbers-44);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-11);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-9);
  text-align: left;
  white-space: nowrap;
}

.breadcrumb-option i {
  width: var(--numbers-16);
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  text-align: center;
}

.breadcrumb-trigger.open i {
  transform: rotate(180deg);
}

.breadcrumb-option:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.breadcrumb-option:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-brand);
}

.breadcrumb-option.selected {
  color: var(--content-brand);
  font-weight: var(--font-weight-semibold);
}
</style>
