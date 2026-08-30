<script setup lang="ts">
withDefaults(
  defineProps<{
    hasPrevious?: boolean;
    hasNext?: boolean;
    copied?: boolean;
    showSave?: boolean;
    canSave?: boolean;
    saving?: boolean;
  }>(),
  {
    hasPrevious: false,
    hasNext: false,
    copied: false,
    showSave: false,
    canSave: false,
    saving: false,
  }
);

defineEmits<{
  close: [];
  expand: [];
  previous: [];
  next: [];
  copy: [];
  save: [];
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
        v-if="showSave"
        type="button"
        :disabled="!canSave || saving"
        :aria-label="saving ? 'Saving…' : 'Save'"
        :title="saving ? 'Saving…' : 'Save'"
        @click="$emit('save')"
      >
        <i
          :class="saving ? 'fa-solid fa-spinner fa-spin' : 'fa-solid fa-check'"
          aria-hidden="true"
        />
      </button>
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
  padding: 0 var(--numbers-10);
}

.left,
.right {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-4);
}

button {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
}

button:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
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
  width: var(--numbers-1);
  height: var(--numbers-24);
  margin: 0 var(--numbers-4);
  background: var(--border-primary);
}

.copy-status {
  color: var(--content-positive);
  font-size: var(--text-size-caption);
}
</style>
