<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { PlannedWorkoutPatch, TemplateGroup, WorkoutTemplateCreate } from "../lib/api";
import { describeBlockLayout, notesFromLayoutIfGenerated } from "../lib/blockLayout";
import DrawerToolbar from "./DrawerToolbar.vue";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import SideDrawer from "./SideDrawer.vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    mode: "new" | "edit" | "duplicate";
    modelValue: WorkoutTemplateCreate | null;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    saving?: boolean;
    error?: string | null;
    canPrevious?: boolean;
    canNext?: boolean;
  }>(),
  {
    saving: false,
    error: null,
    ftpWatts: null,
    mapWatts: null,
    perKg: false,
    weightKg: null,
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

const descriptionIsGenerated = ref(false);

const editorValue = computed<PlannedWorkoutPatch>(() => ({
  name: props.modelValue?.name ?? "",
  total_duration_s: props.modelValue?.default_duration_s ?? undefined,
  distance_m: props.modelValue?.default_distance_m ?? undefined,
  block_layout: props.modelValue?.block_layout,
  notes: props.modelValue?.description ?? null,
}));
const drawerTitle = computed(() =>
  props.mode === "edit"
    ? "Edit workout template"
    : props.mode === "duplicate"
      ? "Duplicate workout template"
      : "New workout template"
);

function close() {
  if (!props.saving) emit("close");
}

function updateEditor(value: PlannedWorkoutPatch) {
  const current = props.modelValue;
  if (!current) return;
  const description = value.notes ?? "";
  const descriptionChanged = description !== (current.description ?? "");
  const layoutChanged = value.block_layout !== current.block_layout;
  if (descriptionChanged) descriptionIsGenerated.value = false;
  emit("update:modelValue", {
    ...current,
    name: value.name ?? "",
    description:
      notesFromLayoutIfGenerated(
        layoutChanged ? value.block_layout : undefined,
        descriptionIsGenerated.value,
        descriptionChanged,
        description,
        { ftpWatts: props.ftpWatts, mapWatts: props.mapWatts }
      ) ?? "",
    default_duration_s: value.total_duration_s ?? null,
    default_distance_m: value.distance_m ?? null,
    block_layout: value.block_layout ?? current.block_layout,
  });
}

function updateGroup(group: TemplateGroup) {
  if (props.modelValue) emit("update:modelValue", { ...props.modelValue, group });
}

watch(
  () => [props.open, props.mode, props.modelValue?.id] as const,
  () => {
    const value = props.modelValue;
    if (!props.open || !value) {
      descriptionIsGenerated.value = false;
      return;
    }
    const generated = describeBlockLayout(value.block_layout, {
      ftpWatts: props.ftpWatts,
      mapWatts: props.mapWatts,
    }).markdown;
    descriptionIsGenerated.value =
      value.description === generated || (props.mode === "new" && !value.description);
  },
  { immediate: true }
);
</script>

<template>
  <SideDrawer :open="open" :aria-label="drawerTitle" width="92dvw" max-width="56rem" @close="close">
    <template #toolbar>
      <DrawerToolbar
        :show-nav="mode === 'edit'"
        :has-previous="canPrevious && !saving"
        :has-next="canNext && !saving"
        previous-label="Previous workout template"
        next-label="Next workout template"
        show-save
        save-primary
        save-form="workout-session-editor-form"
        save-label="Save workout template"
        save-title="Save workout template"
        :can-save="Boolean(modelValue?.name.trim())"
        :saving="saving"
        @close="close"
        @previous="emit('previous')"
        @next="emit('next')"
      />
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
        :group-editable="true"
        :ftp-watts="ftpWatts"
        :map-watts="mapWatts"
        :per-kg="perKg"
        :weight-kg="weightKg"
        :reveal-block-layout="true"
        :start-editing="mode === 'new'"
        @update:model-value="updateEditor"
        @update:group="updateGroup"
      />
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </form>
  </SideDrawer>
</template>

<style scoped>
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
