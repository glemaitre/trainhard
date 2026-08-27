<script setup lang="ts">
import type { WorkoutTemplateCreate } from "../lib/api";
import SideDrawer from "./SideDrawer.vue";
import WorkoutBlockLayoutEditor from "./WorkoutBlockLayoutEditor.vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    mode: "new" | "edit" | "duplicate";
    layoutMode?: "template" | "planned";
    modelValue: WorkoutTemplateCreate | null;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    saving?: boolean;
    error?: string | null;
  }>(),
  { layoutMode: "template", saving: false, error: null, ftpWatts: null, mapWatts: null }
);

const emit = defineEmits<{
  "update:modelValue": [value: WorkoutTemplateCreate];
  close: [];
  save: [];
}>();

function close() {
  if (!props.saving) emit("close");
}
</script>

<template>
  <SideDrawer
    :open="open"
    :aria-label="`${mode === 'edit' ? 'Edit' : 'New'} workout session`"
    width="92dvw"
    max-width="72dvw"
    @close="close"
  >
    <template #toolbar>
      <div class="drawer-toolbar">
        <button type="button" class="icon-button" aria-label="Close" title="Close" @click="close">
          <i class="fa-solid fa-angles-right" aria-hidden="true" />
        </button>
        <div class="actions">
          <button type="button" :disabled="saving" @click="close">Cancel</button>
          <button
            type="submit"
            form="workout-session-editor-form"
            class="primary"
            :disabled="saving || !modelValue?.name.trim()"
          >
            {{ saving ? "Saving…" : "Save" }}
          </button>
        </div>
      </div>
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-layer-group" aria-hidden="true" />
        <div>
          <h2>
            {{
              mode === "edit"
                ? "Edit workout session"
                : mode === "duplicate"
                  ? "Duplicate workout session"
                  : "New workout session"
            }}
          </h2>
          <p v-if="modelValue">{{ modelValue.name }}</p>
        </div>
      </div>
    </template>

    <form
      v-if="modelValue"
      id="workout-session-editor-form"
      class="editor-form"
      @submit.prevent="emit('save')"
    >
      <WorkoutBlockLayoutEditor
        :model-value="modelValue"
        :mode="layoutMode"
        :ftp-watts="ftpWatts"
        :map-watts="mapWatts"
        @update:model-value="emit('update:modelValue', $event)"
      />
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </form>
  </SideDrawer>
</template>

<style scoped>
.drawer-toolbar {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--numbers-10);

  button {
    padding: var(--numbers-6) var(--numbers-11);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    cursor: pointer;
    font: inherit;
  }

  button:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .icon-button {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    align-items: center;
    justify-content: center;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--content-secondary);
  }

  .primary {
    border-color: var(--background-brand);
    background: var(--background-brand);
    color: var(--content-inverse);
  }
}

.actions {
  display: flex;
  gap: var(--numbers-8);
}

.drawer-title {
  display: flex;
  align-items: center;
  gap: var(--numbers-10);

  h2,
  p {
    margin: 0;
  }

  h2 {
    font-size: var(--text-size-section-title);
  }

  p {
    margin-top: var(--numbers-1);
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }
}

.editor-form {
  display: grid;
  gap: var(--numbers-16);
}

.error {
  margin: 0;
  color: var(--content-negative);
}
</style>
