<script setup lang="ts">
import { computed } from "vue";
import type {
  PlannedWorkoutPatch,
  SessionEnvironment,
  TemplateGroup,
  WorkoutTemplateCreate,
} from "../lib/api";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import SideDrawer from "./SideDrawer.vue";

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
    canPrevious?: boolean;
    canNext?: boolean;
  }>(),
  {
    layoutMode: "template",
    saving: false,
    error: null,
    ftpWatts: null,
    mapWatts: null,
    canPrevious: false,
    canNext: false,
  }
);

const emit = defineEmits<{
  "update:modelValue": [value: WorkoutTemplateCreate];
  close: [];
  save: [];
  previous: [];
  next: [];
}>();

const editorValue = computed<PlannedWorkoutPatch>(() => ({
  name: props.modelValue?.name ?? "",
  total_duration_s: props.modelValue?.default_duration_s ?? undefined,
  distance_m: props.modelValue?.default_distance_m ?? undefined,
  block_layout: props.modelValue?.block_layout,
  notes: props.modelValue?.description ?? null,
}));
const drawerTitle = computed(() =>
  props.mode === "edit"
    ? "Edit workout session"
    : props.mode === "duplicate"
      ? "Duplicate workout session"
      : "New workout session"
);

function close() {
  if (!props.saving) emit("close");
}

function updateEditor(value: PlannedWorkoutPatch) {
  const current = props.modelValue;
  if (!current) return;
  emit("update:modelValue", {
    ...current,
    name: value.name ?? "",
    description: value.notes ?? "",
    default_duration_s: value.total_duration_s ?? null,
    default_distance_m: value.distance_m ?? null,
    block_layout: value.block_layout ?? current.block_layout,
  });
}

function updateGroup(group: TemplateGroup) {
  if (props.modelValue) emit("update:modelValue", { ...props.modelValue, group });
}

function updateEnvironment(environment: SessionEnvironment) {
  if (props.modelValue) emit("update:modelValue", { ...props.modelValue, environment });
}
</script>

<template>
  <SideDrawer
    :open="open"
    :aria-label="drawerTitle"
    width="92dvw"
    max-width="56rem"
    @close="close"
  >
    <template #toolbar>
      <div class="drawer-toolbar">
        <div class="navigation">
          <button type="button" class="icon-button" aria-label="Close" title="Close" @click="close">
            <i class="fa-solid fa-angles-right" aria-hidden="true" />
          </button>
          <template v-if="mode === 'edit'">
            <span class="separator" aria-hidden="true" />
            <button
              type="button"
              class="icon-button"
              aria-label="Previous workout session"
              title="Previous workout session"
              :disabled="saving || !canPrevious"
              @click="emit('previous')"
            >
              <i class="fa-solid fa-chevron-up" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="icon-button"
              aria-label="Next workout session"
              title="Next workout session"
              :disabled="saving || !canNext"
              @click="emit('next')"
            >
              <i class="fa-solid fa-chevron-down" aria-hidden="true" />
            </button>
          </template>
        </div>
        <div class="actions">
          <button
            type="submit"
            form="workout-session-editor-form"
            class="toolbar-btn primary"
            :disabled="saving || !modelValue?.name.trim()"
            :aria-label="saving ? 'Saving…' : 'Save workout session'"
            :title="saving ? 'Saving…' : 'Save workout session'"
          >
            <i
              :class="saving ? 'fa-solid fa-spinner fa-spin' : 'fa-solid fa-check'"
              aria-hidden="true"
            />
          </button>
        </div>
      </div>
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-layer-group" aria-hidden="true" />
        <h2>{{ drawerTitle }}</h2>
        <span v-if="modelValue" class="session-name">{{ modelValue.name }}</span>
      </div>
    </template>

    <form
      v-if="modelValue"
      id="workout-session-editor-form"
      class="editor-form"
      @submit.prevent="emit('save')"
    >
      <PlannedWorkoutEditor
        :model-value="editorValue"
        :group="modelValue.group"
        :group-editable="layoutMode === 'template'"
        :ftp-watts="ftpWatts"
        :map-watts="mapWatts"
        :reveal-block-layout="true"
        :environment="layoutMode === 'template' ? (modelValue.environment ?? 'unspecified') : undefined"
        @update:model-value="updateEditor"
        @update:group="updateGroup"
        @update:environment="updateEnvironment"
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

  .icon-button {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    align-items: center;
    justify-content: center;
    padding: 0;
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-secondary);
  }

  .icon-button:focus-visible {
    outline: var(--stroke-width-lg) solid var(--border-focus);
  }

  .icon-button:disabled {
    cursor: not-allowed;
    opacity: 0.45;
  }

  .icon-button:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--content-primary);
  }

  .toolbar-btn {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    align-items: center;
    justify-content: center;
    padding: 0;
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-base);
  }

  .toolbar-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .toolbar-btn:hover:not(:disabled) {
    border-color: var(--color-brand);
    background: var(--background-tertiary);
    color: var(--color-brand);
  }

  .toolbar-btn.primary {
    border-color: var(--color-brand);
    background: var(--background-brand-subtle);
    color: var(--color-brand);
  }
}

.navigation {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-4);
}

.separator {
  width: var(--numbers-1);
  height: var(--numbers-24);
  margin: 0 var(--numbers-4);
  background: var(--border-primary);
}

.actions {
  display: flex;
  gap: var(--numbers-8);
}

.drawer-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-10);

  h2 {
    overflow: hidden;
    margin: 0;
    font-size: var(--text-size-section-title);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .session-name {
    overflow: hidden;
    min-width: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    text-overflow: ellipsis;
    white-space: nowrap;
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
