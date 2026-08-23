<script setup lang="ts">
withDefaults(
  defineProps<{
    hasPrevious?: boolean;
    hasNext?: boolean;
    copied?: boolean;
  }>(),
  { hasPrevious: false, hasNext: false, copied: false }
);

defineEmits<{
  close: [];
  expand: [];
  previous: [];
  next: [];
  copy: [];
}>();
</script>

<template>
  <div class="controls">
    <div class="left">
      <button type="button" aria-label="Close" title="Close" @click="$emit('close')">
        <i class="fa-solid fa-angles-right" aria-hidden="true" />
      </button>
      <button
        type="button"
        aria-label="Open in full page"
        title="Open in full page"
        @click="$emit('expand')"
      >
        <i class="fa-solid fa-expand" aria-hidden="true" />
      </button>
      <span class="separator" aria-hidden="true" />
      <button
        type="button"
        aria-label="Previous activity"
        title="Previous activity"
        :disabled="!hasPrevious"
        @click="$emit('previous')"
      >
        <i class="fa-solid fa-chevron-up" aria-hidden="true" />
      </button>
      <button
        type="button"
        aria-label="Next activity"
        title="Next activity"
        :disabled="!hasNext"
        @click="$emit('next')"
      >
        <i class="fa-solid fa-chevron-down" aria-hidden="true" />
      </button>
    </div>
    <div class="right">
      <span class="copy-status" aria-live="polite">{{ copied ? "Link copied" : "" }}</span>
      <button
        type="button"
        aria-label="Copy activity link"
        title="Copy activity link"
        @click="$emit('copy')"
      >
        <i class="fa-solid fa-link" aria-hidden="true" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.controls {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  padding: 0 0.6rem;
}

.left,
.right {
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
}

button {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
}

button:focus-visible {
  outline: 2px solid var(--border-focus);
}

button:disabled {
  color: var(--content-muted);
  cursor: default;
}

button:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-primary);
}

.separator {
  width: 1px;
  height: 1.5rem;
  margin: 0 0.25rem;
  background: var(--border-primary);
}

.copy-status {
  color: var(--content-positive);
  font-size: var(--text-size-caption);
}
</style>
