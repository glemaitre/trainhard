<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import type {
  PrescriptionNode,
  PrescriptionStep,
  TemplateGroup,
  WorkoutTemplate,
  WorkoutTemplateCreate,
  WorkoutTemplatePatch,
} from "../lib/api";
import { fmtDuration, fmtKm } from "../lib/format";
import { nodeDurationS, timeStep } from "../lib/prescription";
import { TEMPLATE_GROUPS, templateGroupColor, templateGroupLabel } from "../lib/templateGroups";
import ExpandableCard from "./ExpandableCard.vue";
import WorkoutPrescriptionProfile from "./WorkoutPrescriptionProfile.vue";
import WorkoutSessionEditorDrawer from "./WorkoutSessionEditorDrawer.vue";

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

const sortedTemplates = computed(() => {
  const groupOrder = new Map(TEMPLATE_GROUPS.map((group, index) => [group.value, index]));
  return [...templates.value].sort(
    (left, right) =>
      (groupOrder.get(left.group) ?? 0) - (groupOrder.get(right.group) ?? 0) ||
      left.name.localeCompare(right.name)
  );
});

function defaultDraft(group: TemplateGroup = "endurance"): WorkoutTemplateCreate {
  return {
    id: "",
    name: "New workout session",
    group,
    description: "",
    environment: "unspecified",
    default_duration_s: 3600,
    default_distance_m: null,
    prescription: {
      nodes: [timeStep("Steady endurance", 3600, "ftp", 0.65)],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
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
    prescription: JSON.parse(JSON.stringify(template.prescription)),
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

async function saveDraft() {
  if (!draft.value) return;
  saving.value = true;
  editorError.value = null;
  try {
    if (editingId.value) {
      const body: WorkoutTemplatePatch = {
        name: draft.value.name,
        group: draft.value.group,
        description: draft.value.description,
        default_duration_s: draft.value.default_duration_s,
        default_distance_m: draft.value.default_distance_m,
        prescription: draft.value.prescription,
      };
      await props.patchTemplate(editingId.value, body);
    } else {
      const body = { ...draft.value, id: draft.value.id || slug(draft.value.name) };
      await props.createTemplate(body);
    }
    resetEditor();
    await load();
  } catch (e) {
    editorError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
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

function powerSummary(step: PrescriptionStep): string {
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

function nodeSummary(node: PrescriptionNode): string {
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

function prescriptionSummary(template: WorkoutTemplate): string {
  return template.prescription.nodes.map(nodeSummary).join(" → ");
}

onMounted(load);
</script>

<template>
  <ExpandableCard title="Workout sessions" icon="fa-solid fa-layer-group" :is-expandable="false">
    <template v-if="isCoach" #actions>
      <button type="button" class="new-session" @click="openNew">New</button>
    </template>
    <div class="workout-sessions">
      <p v-if="loading" class="state">Loading workout sessions…</p>
      <p v-else-if="error && templates.length === 0" class="state error">{{ error }}</p>
      <template v-else>
        <p v-if="error" class="state error">{{ error }}</p>
        <p v-if="templates.length === 0" class="state">No workout sessions yet.</p>
        <div v-else class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Session</th>
                <th>Group</th>
                <th class="number">Duration</th>
                <th class="number">Distance</th>
                <th class="number">TSS</th>
                <th class="number">IF</th>
                <th>Prescription</th>
                <th v-if="isCoach"><span class="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="template in sortedTemplates" :key="template.id">
                <td
                  class="session"
                  :style="{ borderLeftColor: templateGroupColor(template.group) ?? undefined }"
                >
                  <strong>{{ template.name }}</strong>
                  <WorkoutPrescriptionProfile
                    class="sparkline"
                    :prescription="template.prescription"
                    :group="template.group"
                    :ftp-watts="ftpWatts"
                    :map-watts="mapWatts"
                    :total-duration-s="template.default_duration_s"
                  />
                  <small v-if="template.description" :title="template.description">
                    {{ template.description }}
                  </small>
                </td>
                <td>
                  <span class="group-label">
                    <i
                      :style="{ backgroundColor: templateGroupColor(template.group) ?? undefined }"
                      aria-hidden="true"
                    />
                    {{ templateGroupLabel(template.group) }}
                  </span>
                </td>
                <td class="number">{{ fmtDuration(template.duration_h) }}</td>
                <td class="number">
                  {{
                    template.default_distance_m != null ? fmtKm(template.default_distance_m) : "—"
                  }}
                </td>
                <td class="number">{{ Math.round(template.tss) }}</td>
                <td class="number">{{ template.intensity_factor.toFixed(2) }}</td>
                <td class="prescription" :title="prescriptionSummary(template)">
                  {{ prescriptionSummary(template) }}
                </td>
                <td v-if="isCoach" class="actions">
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
                    :aria-label="`Archive ${template.name}`"
                    title="Archive"
                    :disabled="saving"
                    @click="archive(template)"
                  >
                    <i class="fa-solid fa-box-archive" aria-hidden="true" />
                  </button>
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
    @update:model-value="draft = $event"
    @close="closeEditor"
    @save="saveDraft"
  />
</template>

<style scoped>
.new-session {
  padding: 0.35rem 0.65rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
}

.workout-sessions {
  display: grid;
  gap: 1rem;
}

.actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.5rem;
  white-space: nowrap;
}

.table-scroll {
  overflow-x: auto;
}

table {
  width: 100%;
  min-width: 68rem;
  border-collapse: collapse;
}

th,
td {
  padding: 0.5rem 0.6rem;
  border-bottom: 1px solid var(--border-primary);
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
  display: grid;
  width: 18rem;
  max-width: 18rem;
  padding-left: 0.55rem;
  border-left: 3px solid transparent;
  gap: 0.25rem;
}

.sparkline {
  height: 1.1rem;
}

.session strong,
.session small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session strong {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
}

.session small {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.group-label {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  white-space: nowrap;
}

.group-label i {
  width: 0.55rem;
  height: 0.55rem;
  flex-shrink: 0;
  border-radius: 50%;
}

.number {
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

.prescription {
  overflow: hidden;
  width: 24rem;
  max-width: 24rem;
  color: var(--content-tertiary);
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
  width: 1.8rem;
  height: 1.8rem;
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

.workout-sessions .actions button:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-primary);
}

.error {
  color: var(--content-negative);
}

@media (width <= 640px) {
  th,
  td {
    padding: 0.4rem 0.45rem;
  }
}
</style>
