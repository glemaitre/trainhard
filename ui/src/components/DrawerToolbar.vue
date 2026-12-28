<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    hasPrevious?: boolean;
    hasNext?: boolean;
    showNav?: boolean;
    showExpand?: boolean;
    showCopy?: boolean;
    copied?: boolean;
    showSave?: boolean;
    canSave?: boolean;
    saving?: boolean;
    savePrimary?: boolean;
    saveForm?: string;
    saveIcon?: "floppy-disk" | "plus";
    saveLabel?: string;
    saveTitle?: string;
    saveTestId?: string;
    previousLabel?: string;
    nextLabel?: string;
  }>(),
  {
    hasPrevious: false,
    hasNext: false,
    showNav: true,
    showExpand: false,
    showCopy: false,
    copied: false,
    showSave: false,
    canSave: false,
    saving: false,
    savePrimary: false,
    saveIcon: "floppy-disk",
    saveLabel: "Save",
    saveTitle: "Save",
    previousLabel: "Previous",
    nextLabel: "Next",
  }
);

const emit = defineEmits<{
  close: [];
  expand: [];
  previous: [];
  next: [];
  copy: [];
  save: [];
}>();

function onSaveClick() {
  if (!props.saveForm) emit("save");
}
</script>

<template>
  <div class="controls">
    <div class="left">
      <button type="button" aria-label="Close" title="Close" @click="$emit('close')">
        <i class="fa-solid fa-angles-right" aria-hidden="true" />
      </button>
      <button
        v-if="showExpand"
        type="button"
        aria-label="Open in full page"
        title="Open in full page"
        @click="$emit('expand')"
      >
        <i class="fa-solid fa-expand" aria-hidden="true" />
      </button>
      <template v-if="showNav">
        <span class="separator" aria-hidden="true" />
        <button
          type="button"
          :aria-label="previousLabel"
          :title="previousLabel"
          :disabled="!hasPrevious"
          @click="$emit('previous')"
        >
          <i class="fa-solid fa-chevron-up" aria-hidden="true" />
        </button>
        <button
          type="button"
          :aria-label="nextLabel"
          :title="nextLabel"
          :disabled="!hasNext"
          @click="$emit('next')"
        >
          <i class="fa-solid fa-chevron-down" aria-hidden="true" />
        </button>
      </template>
    </div>
    <div class="right">
      <span v-if="showCopy" class="copy-status" aria-live="polite">{{
        copied ? "Link copied" : ""
      }}</span>
      <button
        v-if="showSave"
        :type="saveForm ? 'submit' : 'button'"
        :form="saveForm"
        :class="{ primary: savePrimary }"
        :data-testid="saveTestId"
        :disabled="!canSave || saving"
        :aria-label="saving ? 'Saving…' : saveLabel"
        :title="saving ? 'Saving…' : saveTitle"
        @click="onSaveClick"
      >
        <i
          :class="
            saving
              ? 'fa-solid fa-spinner fa-spin'
              : saveIcon === 'plus'
                ? 'fa-solid fa-plus'
                : 'fa-solid fa-floppy-disk'
          "
          aria-hidden="true"
        />
      </button>
      <button
        v-if="showCopy"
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

button.primary {
  border: var(--stroke-width-md) solid var(--color-brand);
  background: var(--background-brand-subtle);
  color: var(--content-brand);
}

button.primary:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

button.primary:hover:not(:disabled) {
  border-color: var(--color-brand);
  background: var(--background-tertiary);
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
