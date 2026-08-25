<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type {
  PlannedWorkoutCreate,
  PlannedWorkoutPatch,
  PrescriptionNode,
  WorkoutTemplate,
  WorkoutPrescription,
} from "../lib/api";
import { fmtActivityWhen } from "../lib/format";
import { TEMPLATE_GROUPS, templateGroupColor } from "../lib/templateGroups";
import { nodeDurationS, powerTargetLabel } from "../lib/prescription";
import { addDaysIso } from "../lib/timeWindow";
import DropdownMenu from "./DropdownMenu.vue";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import SideDrawer from "./SideDrawer.vue";

const props = defineProps<{
  day: string;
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
const selectedDay = ref(props.day);
const overrides = ref<PlannedWorkoutPatch>({});

const formattedDay = computed(() => fmtActivityWhen(null, selectedDay.value));
const selected = computed(
  () => templates.value.find((template) => template.template_id === selectedId.value) ?? null
);
const grouped = computed(() =>
  TEMPLATE_GROUPS.map((group) => ({
    ...group,
    templates: templates.value
      .filter((template) => template.group === group.value)
      .sort((a, b) => a.name.localeCompare(b.name)),
  })).filter((group) => group.templates.length > 0)
);

function groupSelection(group: WorkoutTemplate["group"]): string | null {
  return selected.value?.group === group ? selected.value.name : null;
}

function prescriptionDuration(template: WorkoutTemplate): number {
  function nodeDuration(node: WorkoutTemplate["prescription"]["nodes"][number]): number {
    if (node.type === "step") return nodeDurationS(node);
    return node.count * node.nodes.reduce((total, child) => total + nodeDuration(child), 0);
  }
  return template.prescription.nodes.reduce((total, node) => total + nodeDuration(node), 0);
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

function shiftDay(days: number) {
  selectedDay.value = addDaysIso(selectedDay.value, days);
}

function namedPrescription(source: WorkoutPrescription): WorkoutPrescription {
  const prescription = JSON.parse(JSON.stringify(source)) as WorkoutPrescription;
  const nameNodes = (nodes: PrescriptionNode[]) => {
    for (const node of nodes) {
      if (node.type === "step") node.label = powerTargetLabel(node.power);
      else nameNodes(node.nodes);
    }
  };
  nameNodes(prescription.nodes);
  return prescription;
}

async function save() {
  if (!selected.value || !overrides.value.name) return;
  saving.value = true;
  saveError.value = null;
  try {
    await props.createPlanned({
      planned_day: selectedDay.value,
      template_id: selected.value.template_id,
      ...overrides.value,
    });
    emit("created");
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

onMounted(load);
watch(
  () => props.day,
  (day) => {
    selectedDay.value = day;
  }
);
watch(selected, (template) => {
  if (!template) {
    overrides.value = {};
    return;
  }
  overrides.value = {
    name: template.name,
    total_duration_s: template.default_duration_s ?? prescriptionDuration(template),
    ...(template.default_distance_m == null ? {} : { distance_m: template.default_distance_m }),
    prescription: namedPrescription(template.prescription),
    notes: null,
  };
});
</script>

<template>
  <SideDrawer
    :open="true"
    :aria-label="formattedDay"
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
          <button type="button" class="toolbar-btn" :disabled="saving" @click="close">
            Cancel
          </button>
          <button
            type="button"
            class="toolbar-btn primary"
            data-testid="add-to-calendar"
            :disabled="!selected || !overrides.name || saving"
            @click="save"
          >
            {{ saving ? "Saving…" : "Add to calendar" }}
          </button>
        </div>
      </div>
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-calendar-plus" aria-hidden="true" />
        <h2>{{ formattedDay }}</h2>
      </div>
    </template>

    <form id="add-planned-workout-form" class="template-picker" @submit.prevent="save">
      <p v-if="loading" class="state-line">Loading workout sessions…</p>
      <p v-else-if="error" class="state-line error">{{ error }}</p>
      <template v-else>
        <p v-if="templates.length === 0" class="state-line">
          No workout sessions are available yet.
        </p>
        <template v-else>
          <section class="template-section">
            <h3>Template</h3>
            <div class="picker-list">
              <DropdownMenu v-for="group in grouped" :key="group.value">
                <template #trigger="{ open, toggle, triggerAttrs }">
                  <button
                    v-bind="triggerAttrs"
                    type="button"
                    class="group-trigger"
                    :class="{ open, active: groupSelection(group.value) !== null }"
                    :style="{ borderLeftColor: templateGroupColor(group.value) ?? undefined }"
                    :aria-label="group.label"
                    @click="toggle"
                  >
                    <span>{{ groupSelection(group.value) ?? group.label }}</span>
                    <i class="fa-solid fa-chevron-down" aria-hidden="true" />
                  </button>
                </template>
                <template #default="{ close: closeMenu }">
                  <button
                    v-for="template in group.templates"
                    :key="template.template_id"
                    type="button"
                    class="template"
                    role="menuitem"
                    :class="{ active: selectedId === template.template_id }"
                    @click="
                      () => {
                        closeMenu();
                        selectedId = template.template_id;
                      }
                    "
                  >
                    <strong>{{ template.name }}</strong>
                    <span>
                      {{ Math.round((template.default_duration_s ?? 0) / 60) }} min ·
                      {{ Math.round(template.tss) }} TSS
                    </span>
                  </button>
                </template>
              </DropdownMenu>
            </div>
          </section>
          <PlannedWorkoutEditor
            v-if="selected"
            v-model="overrides"
            :group="selected.group"
            :ftp-watts="ftpWatts"
            :map-watts="mapWatts"
            data-testid="planned-workout-editor"
          />
        </template>
      </template>
      <p v-if="saveError" class="state-line error" role="alert">{{ saveError }}</p>
    </form>
  </SideDrawer>
</template>

<style scoped>
.template-picker {
  display: grid;
  gap: 1.25rem;
}

.template-section {
  display: grid;
  align-content: start;
  gap: 0.6rem;
}

.template-section h3 {
  margin: 0;
  font-size: var(--text-size-section-title);
}

.picker-list {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.group-trigger {
  display: inline-flex;
  max-width: 16rem;
  align-items: center;
  padding: 0.45rem 0.6rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  border-left-width: 3px;
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  gap: 0.45rem;
}

.group-trigger.active {
  border-color: var(--border-brand);
  background: var(--background-brand-muted);
  color: var(--content-primary);
}

.group-trigger span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-trigger i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  transition: transform 0.15s ease;
}

.group-trigger.open i {
  transform: rotate(180deg);
}

.template {
  display: grid;
  width: 100%;
  padding: 0.5rem 0.7rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  gap: 0.1rem;
  text-align: left;
  white-space: nowrap;
}

.template span,
.state-line {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.template:hover,
.template.active {
  background: var(--background-hover);
  color: var(--color-brand);
}

.state-line {
  margin: 0;
}

.error {
  color: var(--content-negative);
}

.drawer-toolbar {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  padding: 0 0.6rem;

  .toolbar-btn {
    padding: 0.4rem 0.7rem;
    border: 1px solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    cursor: pointer;
    font: inherit;
  }

  .toolbar-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .icon-button {
    display: inline-flex;
    width: 2rem;
    height: 2rem;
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

.navigation {
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
}

.separator {
  width: 1px;
  height: 1.5rem;
  margin: 0 0.25rem;
  background: var(--border-primary);
}

.actions {
  display: flex;
  gap: 0.5rem;
}

.drawer-title {
  display: flex;
  align-items: center;
  gap: 0.65rem;

  h2 {
    margin: 0;
    font-size: var(--text-size-section-title);
  }
}
</style>
