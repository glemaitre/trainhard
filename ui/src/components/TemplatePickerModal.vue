<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type {
  PlannedWorkoutCreate,
  PlannedWorkoutPatch,
  TemplateGroup,
  WorkoutTemplate,
  BlockLayout,
} from "../lib/api";
import { fmtActivityWhen } from "../lib/format";
import { describeBlockLayout, fallbackBlockLayout, nodeDurationS } from "../lib/blockLayout";
import { addDaysIso } from "../lib/timeWindow";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import SideDrawer from "./SideDrawer.vue";
import TemplateSessionSelect from "./TemplateSessionSelect.vue";

const props = defineProps<{
  open: boolean;
  day: string | null;
  loadTemplates: () => Promise<WorkoutTemplate[]>;
  createPlanned: (body: PlannedWorkoutCreate) => Promise<void>;
  ftpWatts?: number | null;
  mapWatts?: number | null;
}>();
const emit = defineEmits<{ cancel: []; created: [] }>();

const templates = ref<WorkoutTemplate[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const selectedId = ref<string | null>(null);
const selectedDay = ref(props.day ?? "");
const sessionGroup = ref<TemplateGroup>("endurance");
const notesAreGenerated = ref(true);

function blankDraft(): PlannedWorkoutPatch {
  const block_layout = fallbackBlockLayout();
  return {
    name: "",
    total_duration_s: 3600,
    block_layout,
    notes: describeBlockLayout(block_layout).markdown,
  };
}

const overrides = ref<PlannedWorkoutPatch>(blankDraft());

const formattedDay = computed(() => fmtActivityWhen(null, selectedDay.value));
const selected = computed(
  () => templates.value.find((template) => template.template_id === selectedId.value) ?? null
);

const clearDisabled = computed(
  () => selectedId.value == null && (overrides.value.block_layout?.nodes.length ?? 0) === 0
);

function blockLayoutDuration(template: WorkoutTemplate): number {
  function nodeDuration(node: WorkoutTemplate["block_layout"]["nodes"][number]): number {
    if (node.type === "step") return nodeDurationS(node);
    return node.count * node.nodes.reduce((total, child) => total + nodeDuration(child), 0);
  }
  return template.block_layout.nodes.reduce((total, node) => total + nodeDuration(node), 0);
}

async function load() {
  loading.value = true;
  error.value = null;
  try {
    templates.value = await props.loadTemplates();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

function close() {
  if (!saving.value) emit("cancel");
}

function resetDraft() {
  selectedId.value = null;
  sessionGroup.value = "endurance";
  notesAreGenerated.value = true;
  overrides.value = blankDraft();
  saveError.value = null;
}

function shiftDay(days: number) {
  selectedDay.value = addDaysIso(selectedDay.value, days);
}

function updateOverrides(value: PlannedWorkoutPatch) {
  const current = overrides.value;
  const notes = value.notes ?? null;
  const notesChanged = notes !== (current.notes ?? null);
  const layoutChanged = value.block_layout !== current.block_layout;
  if (notesChanged) notesAreGenerated.value = false;
  overrides.value = {
    ...value,
    notes:
      layoutChanged && notesAreGenerated.value && !notesChanged && value.block_layout
        ? describeBlockLayout(value.block_layout).markdown
        : notes,
  };
}

async function save() {
  if (!overrides.value.name) return;
  saving.value = true;
  saveError.value = null;
  try {
    await props.createPlanned({
      planned_day: selectedDay.value,
      ...(selected.value
        ? { template_id: selected.value.template_id }
        : { group: sessionGroup.value }),
      ...overrides.value,
    });
    emit("created");
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    resetDraft();
    void load();
  },
  { immediate: true }
);
watch(
  () => props.day,
  (day) => {
    if (day) selectedDay.value = day;
  }
);
watch(selected, (template) => {
  if (!template) {
    notesAreGenerated.value = true;
    overrides.value = blankDraft();
    return;
  }
  notesAreGenerated.value = true;
  sessionGroup.value = template.group;
  const block_layout = JSON.parse(JSON.stringify(template.block_layout)) as BlockLayout;
  overrides.value = {
    name: template.name,
    total_duration_s: template.default_duration_s ?? blockLayoutDuration(template),
    ...(template.default_distance_m == null ? {} : { distance_m: template.default_distance_m }),
    block_layout,
    notes: describeBlockLayout(block_layout).markdown,
  };
});
</script>

<template>
  <SideDrawer
    :open="open"
    :aria-label="`Add workout, ${formattedDay}`"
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
          <span class="separator" aria-hidden="true" />
          <button
            type="button"
            class="icon-button"
            aria-label="Previous day"
            title="Previous day"
            @click="shiftDay(-1)"
          >
            <i class="fa-solid fa-chevron-up" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="icon-button"
            aria-label="Next day"
            title="Next day"
            @click="shiftDay(1)"
          >
            <i class="fa-solid fa-chevron-down" aria-hidden="true" />
          </button>
        </div>
        <div class="actions">
          <button
            type="button"
            class="toolbar-btn primary"
            data-testid="add-to-calendar"
            :disabled="!overrides.name || saving"
            :aria-label="saving ? 'Saving…' : 'Add to calendar'"
            :title="saving ? 'Saving…' : 'Add to calendar'"
            @click="save"
          >
            <i
              :class="saving ? 'fa-solid fa-spinner fa-spin' : 'fa-solid fa-plus'"
              aria-hidden="true"
            />
          </button>
        </div>
      </div>
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-calendar-plus" aria-hidden="true" />
        <h2>Add workout</h2>
        <span class="when">{{ formattedDay }}</span>
      </div>
    </template>

    <form id="add-planned-workout-form" class="template-picker" @submit.prevent="save">
      <p v-if="loading" class="state-line">Loading workout templates…</p>
      <p v-else-if="error" class="state-line error">{{ error }}</p>
      <template v-else>
        <p v-if="templates.length === 0" class="state-line">
          No workout templates are available yet.
        </p>
        <section class="template-section">
          <p v-if="templates.length > 0" class="hint">
            Choose a template to prefill this workout, or skip and build one from scratch.
          </p>
          <TemplateSessionSelect
            v-model:selected-id="selectedId"
            :templates="templates"
            :clear-disabled="clearDisabled"
            @clear="resetDraft"
          />
        </section>
        <PlannedWorkoutEditor
          :model-value="overrides"
          v-model:group="sessionGroup"
          :group-editable="selected === null"
          :ftp-watts="ftpWatts"
          :map-watts="mapWatts"
          :ride-type="selected?.name"
          :reveal-block-layout="selected !== null"
          data-testid="planned-workout-editor"
          @update:model-value="updateOverrides"
        />
      </template>
      <p v-if="saveError" class="state-line error" role="alert">{{ saveError }}</p>
    </form>
  </SideDrawer>
</template>

<style scoped>
.template-picker {
  display: grid;
  gap: var(--numbers-20);
}

.template-section {
  display: grid;
  align-content: start;
  gap: var(--numbers-8);
}

.hint {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.state-line {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.error {
  color: var(--content-negative);
}

.drawer-toolbar {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--numbers-10);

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
    transition:
      color 0.12s ease,
      border-color 0.12s ease,
      background 0.12s ease;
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

  .icon-button:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--content-primary);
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

  .when {
    flex-shrink: 0;
    margin-left: auto;
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }
}
</style>
