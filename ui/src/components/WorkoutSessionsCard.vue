<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import type {
  BlockLayoutNode,
  BlockLayoutStep,
  TemplateGroup,
  WorkoutTemplate,
  WorkoutTemplateCreate,
  WorkoutTemplatePatch,
} from "../lib/api";
import { fmtDuration, fmtKm } from "../lib/format";
import { nodeDurationS, timeStep } from "../lib/blockLayout";
import { TEMPLATE_GROUPS, templateGroupColor } from "../lib/templateGroups";
import {
  matchesWorkoutSessionFilter,
  type WorkoutSessionFilter,
} from "../lib/workoutSessionFilters";
import ConfirmDialog from "./ConfirmDialog.vue";
import ExpandableCard from "./ExpandableCard.vue";
import FloatingTooltip from "./FloatingTooltip.vue";
import MetricHint from "./MetricHint.vue";
import WorkoutBlockLayoutProfile from "./WorkoutBlockLayoutProfile.vue";
import WorkoutSessionEditorDrawer from "./WorkoutSessionEditorDrawer.vue";
import WorkoutSessionFilterBar from "./WorkoutSessionFilterBar.vue";

const props = defineProps<{
  isCoach: boolean;
  loadTemplates: () => Promise<WorkoutTemplate[]>;
  createTemplate: (body: WorkoutTemplateCreate) => Promise<void>;
  patchTemplate: (id: string, body: WorkoutTemplatePatch) => Promise<void>;
  archiveTemplate: (id: string) => Promise<void>;
  ftpWatts?: number | null;
  mapWatts?: number | null;
}>();

const templates = ref<WorkoutTemplate[]>([]);
const loading = ref(false);
const saving = ref(false);
const error = ref<string | null>(null);
const editorError = ref<string | null>(null);
const editorMode = ref<"new" | "edit" | "duplicate">("new");
const editingId = ref<string | null>(null);
const draft = ref<WorkoutTemplateCreate | null>(null);
const filters = ref<WorkoutSessionFilter[]>([]);
const pendingDelete = ref<WorkoutTemplate | null>(null);

const deleteMessage = computed(() =>
  pendingDelete.value ? `Are you sure you want to delete "${pendingDelete.value.name}"?` : ""
);

const sortedTemplates = computed(() => {
  const groupOrder = new Map(TEMPLATE_GROUPS.map((group, index) => [group.value, index]));
  return [...templates.value].sort(
    (left, right) =>
      (groupOrder.get(left.group) ?? 0) - (groupOrder.get(right.group) ?? 0) ||
      left.name.localeCompare(right.name)
  );
});
const filteredTemplates = computed(() =>
  sortedTemplates.value.filter((template) =>
    filters.value.every((filter) => matchesWorkoutSessionFilter(template, filter))
  )
);
const editingIndex = computed(() =>
  editingId.value == null
    ? -1
    : filteredTemplates.value.findIndex((template) => template.id === editingId.value)
);
const canPrevious = computed(() => editorMode.value === "edit" && editingIndex.value > 0);
const canNext = computed(
  () =>
    editorMode.value === "edit" &&
    editingIndex.value >= 0 &&
    editingIndex.value < filteredTemplates.value.length - 1
);

function defaultDraft(group: TemplateGroup = "endurance"): WorkoutTemplateCreate {
  return {
    id: "",
    name: "New workout session",
    group,
    description: "",
    environment: "unspecified",
    default_duration_s: 3600,
    default_distance_m: null,
    block_layout: {
      nodes: [timeStep("Steady endurance", 3600, "ftp", 0.65)],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    },
  };
}

function slug(value: string): string {
  return (
    value
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "workout-session"
  );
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

function openNew() {
  editorMode.value = "new";
  editorError.value = null;
  editingId.value = null;
  draft.value = defaultDraft();
}

function openEdit(template: WorkoutTemplate) {
  editorMode.value = "edit";
  editorError.value = null;
  editingId.value = template.id;
  draft.value = {
    id: template.id,
    name: template.name,
    group: template.group,
    description: template.description,
    environment: template.environment,
    default_duration_s: template.default_duration_s,
    default_distance_m: template.default_distance_m,
    block_layout: JSON.parse(JSON.stringify(template.block_layout)),
  };
}

function openDuplicate(template: WorkoutTemplate) {
  openEdit(template);
  editorMode.value = "duplicate";
  editingId.value = null;
  draft.value = {
    ...draft.value!,
    id: `${slug(template.name)}-copy-${Date.now()}`,
    name: `${template.name} copy`,
  };
}

function resetEditor() {
  editingId.value = null;
  draft.value = null;
  editorError.value = null;
}

function closeEditor() {
  if (!saving.value) resetEditor();
}

async function persistDraft(closeAfterSave: boolean): Promise<boolean> {
  if (!draft.value) return false;
  saving.value = true;
  editorError.value = null;
  try {
    if (editingId.value) {
      const body: WorkoutTemplatePatch = {
        name: draft.value.name,
        group: draft.value.group,
        description: draft.value.description,
        environment: draft.value.environment,
        default_duration_s: draft.value.default_duration_s,
        default_distance_m: draft.value.default_distance_m,
        block_layout: draft.value.block_layout,
      };
      await props.patchTemplate(editingId.value, body);
    } else {
      const body = { ...draft.value, id: draft.value.id || slug(draft.value.name) };
      await props.createTemplate(body);
    }
    if (closeAfterSave) resetEditor();
    await load();
    return true;
  } catch (e) {
    editorError.value = (e as Error).message;
    return false;
  } finally {
    saving.value = false;
  }
}

async function saveDraft() {
  await persistDraft(true);
}

async function saveAndNavigate(offset: -1 | 1) {
  const target = filteredTemplates.value[editingIndex.value + offset];
  if (!target || !(await persistDraft(false))) return;
  const refreshed = templates.value.find((template) => template.id === target.id);
  if (refreshed) openEdit(refreshed);
}

async function archive(template: WorkoutTemplate) {
  saving.value = true;
  error.value = null;
  try {
    await props.archiveTemplate(template.id);
    await load();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

async function confirmDelete() {
  const template = pendingDelete.value;
  pendingDelete.value = null;
  if (!template) return;
  await archive(template);
}

function powerSummary(step: BlockLayoutStep): string {
  if (step.power.basis === "free") return "free";
  const value =
    step.power.basis === "watts"
      ? `${step.power.value} W`
      : `${Math.round((step.power.value ?? 0) * 100)}% ${step.power.basis.toUpperCase()}`;
  const cadence = step.cadence?.target
    ? ` @ ${step.cadence.target} rpm`
    : step.cadence?.min || step.cadence?.max
      ? ` @ ${step.cadence.min ?? "–"}–${step.cadence.max ?? "–"} rpm`
      : "";
  return `${value}${cadence}`;
}

function nodeSummary(node: BlockLayoutNode): string {
  if (node.type === "repeat") {
    return `${node.count}× (${node.nodes.map(nodeSummary).join(", ")})`;
  }
  const durationS = nodeDurationS(node);
  const duration =
    durationS < 60
      ? `${durationS}s`
      : `${Math.floor(durationS / 60)}m${durationS % 60 ? `${durationS % 60}s` : ""}`;
  return `${duration} ${node.label} · ${powerSummary(node)}`;
}

function blockLayoutSummary(template: WorkoutTemplate): string {
  return template.block_layout.nodes.map(nodeSummary).join(" → ");
}

onMounted(load);
</script>

<template>
  <ExpandableCard title="Workout sessions" icon="fa-solid fa-layer-group" :is-expandable="false">
    <template v-if="isCoach" #actions>
      <button
        type="button"
        class="new-session"
        aria-label="New workout session"
        title="New workout session"
        @click="openNew"
      >
        <i class="fa-solid fa-plus" aria-hidden="true" />
      </button>
    </template>
    <div class="workout-sessions">
      <p v-if="loading" class="state">Loading workout sessions…</p>
      <p v-else-if="error && templates.length === 0" class="state error">{{ error }}</p>
      <template v-else>
        <p v-if="error" class="state error">{{ error }}</p>
        <WorkoutSessionFilterBar v-if="templates.length > 0" v-model="filters" />
        <p v-if="templates.length === 0" class="state">No workout sessions yet.</p>
        <p v-else-if="filteredTemplates.length === 0" class="state">
          No workout sessions match these filters.
        </p>
        <div v-else class="table-scroll">
          <table>
            <colgroup>
              <col class="session-column" />
              <col class="duration-column" />
              <col class="distance-column" />
              <col class="tss-column" />
              <col class="if-column" />
              <col class="layout-column" />
              <col v-if="isCoach" class="actions-column" />
            </colgroup>
            <thead>
              <tr>
                <th>Session</th>
                <th class="number">Duration</th>
                <th class="number">Distance</th>
                <th class="number">
                  <span>TSS</span>
                  <MetricHint metric="tss" />
                </th>
                <th class="number">
                  <span>IF</span>
                  <MetricHint metric="if" />
                </th>
                <th>Block layout</th>
                <th v-if="isCoach" class="actions">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="template in filteredTemplates" :key="template.id">
                <td
                  class="session"
                  :style="{ borderLeftColor: templateGroupColor(template.group) ?? undefined }"
                >
                  <div class="session-body">
                    <div class="session-title">
                      <strong>{{ template.name }}</strong>
                      <FloatingTooltip
                        v-if="template.description"
                        :text="template.description"
                        placement="bottom"
                        class="description-tooltip"
                      >
                        <template #default="{ tooltipId }">
                          <button
                            type="button"
                            class="info"
                            :aria-label="`${template.name} description`"
                            :aria-describedby="tooltipId"
                          >
                            <i class="fa-solid fa-circle-info" aria-hidden="true" />
                          </button>
                        </template>
                      </FloatingTooltip>
                    </div>
                    <WorkoutBlockLayoutProfile
                      class="sparkline"
                      :block-layout="template.block_layout"
                      :group="template.group"
                      :ftp-watts="ftpWatts"
                      :map-watts="mapWatts"
                      :total-duration-s="template.default_duration_s"
                    />
                  </div>
                </td>
                <td class="number">{{ fmtDuration(template.duration_h) }}</td>
                <td class="number">
                  {{
                    template.default_distance_m != null ? fmtKm(template.default_distance_m) : "—"
                  }}
                </td>
                <td class="number">{{ Math.round(template.tss) }}</td>
                <td class="number">{{ template.intensity_factor.toFixed(2) }}</td>
                <td class="block-layout">
                  <FloatingTooltip
                    :text="blockLayoutSummary(template)"
                    placement="top"
                    class="block-layout-tooltip"
                  >
                    <template #default="{ tooltipId }">
                      <span class="block-layout-text" tabindex="0" :aria-describedby="tooltipId">
                        {{ blockLayoutSummary(template) }}
                      </span>
                    </template>
                  </FloatingTooltip>
                </td>
                <td v-if="isCoach" class="actions">
                  <div class="actions-row">
                    <button
                      type="button"
                      :aria-label="`Edit ${template.name}`"
                      title="Edit"
                      @click="openEdit(template)"
                    >
                      <i class="fa-solid fa-pen" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      :aria-label="`Duplicate ${template.name}`"
                      title="Duplicate"
                      @click="openDuplicate(template)"
                    >
                      <i class="fa-solid fa-copy" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      class="danger"
                      :aria-label="`Delete ${template.name}`"
                      title="Delete"
                      :disabled="saving"
                      @click="pendingDelete = template"
                    >
                      <i class="fa-solid fa-trash" aria-hidden="true" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </div>
  </ExpandableCard>
  <WorkoutSessionEditorDrawer
    :open="draft != null"
    :mode="editorMode"
    :model-value="draft"
    :saving="saving"
    :error="editorError"
    :ftp-watts="ftpWatts"
    :map-watts="mapWatts"
    :can-previous="canPrevious"
    :can-next="canNext"
    @update:model-value="draft = $event"
    @close="closeEditor"
    @save="saveDraft"
    @previous="saveAndNavigate(-1)"
    @next="saveAndNavigate(1)"
  />
  <ConfirmDialog
    :open="pendingDelete != null"
    title="Delete workout session"
    :message="deleteMessage"
    confirm-text="Delete"
    @cancel="pendingDelete = null"
    @confirm="confirmDelete"
  />
</template>

<style scoped>
.new-session {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
}

.new-session:hover {
  background: var(--background-hover);
  color: var(--content-brand);
}

.workout-sessions {
  display: grid;
  min-width: 0;
  gap: var(--numbers-16);
}

.actions {
  text-align: right;
  white-space: nowrap;
}

.actions-row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--numbers-8);
}

.table-scroll {
  max-width: 100%;
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}

.session-column {
  width: 30%;
}

.duration-column,
.distance-column {
  width: var(--numbers-96);
}

.tss-column,
.if-column {
  width: var(--numbers-72);
}

.actions-column {
  width: var(--numbers-128);
}

th,
td {
  padding: var(--numbers-8) var(--numbers-10);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  text-align: left;
  vertical-align: middle;
}

th {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

td {
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

tbody tr:hover {
  background: var(--background-hover);
}

.session {
  padding-left: var(--numbers-9);
  border-left: 3px solid transparent;
}

.session-body {
  display: grid;
  min-width: 0;
  gap: var(--numbers-4);
  grid-template-columns: minmax(0, 1fr);
}

.sparkline {
  height: var(--numbers-18);
}

.session-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-6);
}

.session strong {
  overflow: hidden;
  min-width: 0;
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.description-tooltip {
  flex-shrink: 0;
  align-items: center;
}

.block-layout-tooltip {
  width: 100%;
  min-width: 0;
}

.info {
  display: grid;
  padding: 0;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: inherit;
  line-height: var(--line-height-none);
  place-items: center;
}

.info i {
  display: block;
  line-height: var(--line-height-none);
}

.info:hover,
.info:focus-visible {
  color: var(--color-brand);
  outline: none;
}

.number {
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

th.number span {
  margin-right: var(--numbers-4);
}

.block-layout {
  min-width: 0;
  color: var(--content-tertiary);
  cursor: help;
}

.block-layout-text {
  display: block;
  overflow: hidden;
  max-width: 100%;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.state {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.workout-sessions .actions button {
  display: inline-flex;
  width: var(--numbers-28);
  height: var(--numbers-28);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
}

.workout-sessions button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.workout-sessions .actions button.danger {
  color: var(--content-negative);
}

.workout-sessions .actions button:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-primary);
}

.workout-sessions .actions button.danger:hover:not(:disabled) {
  color: var(--content-negative);
}

.error {
  color: var(--content-negative);
}

@media (width <= 640px) {
  th,
  td {
    padding: var(--numbers-6) var(--numbers-8);
  }
}

@media (width <= 900px) {
  table {
    min-width: 56rem;
  }
}
</style>
