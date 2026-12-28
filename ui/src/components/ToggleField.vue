<script setup lang="ts">
defineProps<{
  modelValue: boolean;
  title: string;
  hint?: string;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
}>();

function onChange(event: Event) {
  emit("update:modelValue", (event.target as HTMLInputElement).checked);
}
</script>

<template>
  <label class="toggle-field">
    <input type="checkbox" :checked="modelValue" :disabled="disabled" @change="onChange" />
    <span class="toggle-text">
      <span class="toggle-title">{{ title }}</span>
      <span v-if="hint" class="toggle-hint">{{ hint }}</span>
    </span>
  </label>
</template>

<style scoped>
.toggle-field {
  display: flex;
  align-items: flex-start;
  padding: var(--numbers-12);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  gap: var(--numbers-10);

  &:has(:focus-visible) {
    border-color: var(--border-focus);
    box-shadow: var(--focus-ring);
  }

  input {
    margin-top: var(--numbers-2);
  }

  .toggle-text {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-2);
  }

  .toggle-title {
    color: var(--content-primary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
  }

  .toggle-hint {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }
}
</style>
