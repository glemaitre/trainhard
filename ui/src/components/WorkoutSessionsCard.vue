<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type {
  TemplateGroup,
  WorkoutTemplate,
  WorkoutTemplateCreate,
  WorkoutTemplatePatch,
} from "../lib/api";
import { fmtDuration, fmtKm } from "../lib/format";
import { describeBlockLayout, fallbackBlockLayout } from "../lib/blockLayout";
import { compareCatalogTemplates, templateGroupColor } from "../lib/templateGroups";
import {
  matchesWorkoutSessionFilter,
  type WorkoutSessionFilter,
} from "../lib/workoutSessionFilters";
import ConfirmDialog from "./ConfirmDialog.vue";
import ExpandableCard from "./ExpandableCard.vue";
import FloatingTooltip from "./FloatingTooltip.vue";
import MarkdownNote from "./MarkdownNote.vue";
import MetricHint from "./MetricHint.vue";
import WorkoutBlockLayoutProfile from "./WorkoutBlockLayoutProfile.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import WorkoutSessionEditorDrawer from "./WorkoutSessionEditorDrawer.vue";
import WorkoutSessionFilterBar from "./WorkoutSessionFilterBar.vue";

const PAGE_SIZE = 10;

const props = defineProps<{
  isCoach: boolean;
  loadTemplates: () => Promise<WorkoutTemplate[]>;
  createTemplate: (body: WorkoutTemplateCreate) => Promise<void>;
  patchTemplate: (id: string, body: WorkoutTemplatePatch) => Promise<void>;
  archiveTemplate: (id: string) => Promise<void>;
  ftpWatts?: number | null;
  mapWatts?: number | null;
  perKg?: boolean;
  weightKg?: number | null;
}>();

const emit = defineEmits<{
  "update:perKg": [boolean];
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
const page = ref(1);

const deleteMessage = computed(() =>
  pendingDelete.value ? `Are you sure you want to delete "${pendingDelete.value.name}"?` : ""
);

const sortedTemplates = computed(() => [...templates.value].sort(compareCatalogTemplates));
const filteredTemplates = computed(() =>
  sortedTemplates.value.filter((template) =>
    filters.value.every((filter) => matchesWorkoutSessionFilter(template, filter))
  )
);
const pageCount = computed(() =>
  Math.max(1, Math.ceil(filteredTemplates.value.length / PAGE_SIZE))
);
const pagedTemplates = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE;
  return filteredTemplates.value.slice(start, start + PAGE_SIZE);
});
const rangeLabel = computed(() => {
  const total = filteredTemplates.value.length;
  if (total === 0) return "0 templates";
  const start = (page.value - 1) * PAGE_SIZE + 1;
  const end = Math.min(start + PAGE_SIZE - 1, total);
  return `${start}–${end} of ${total} templates`;
});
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
    name: "",
    group,
    description: "",
    environment: "unspecified",
    default_duration_s: null,
    default_distance_m: null,
    block_layout: fallbackBlockLayout(),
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

onMounted(load);

watch(filters, () => {
  page.value = 1;
});

watch(pageCount, (count) => {
  if (page.value > count) page.value = count;
});
</script>

<template>
  <ExpandableCard title="Workout templates" icon="fa-solid fa-layer-group" :is-expandable="false">
    <template #actions>
      <div class="header-actions">
        <PowerUnitToggle
          :per-kg="perKg ?? false"
          :weight-kg="weightKg"
          @update:per-kg="emit('update:perKg', $event)"
        />
        <button
          v-if="isCoach"
          type="button"
          class="btn-icon large"
          aria-label="New workout template"
          title="New workout template"
          @click="openNew"
        >
          <i class="fa-solid fa-plus" aria-hidden="true" />
        </button>
      </div>
    </template>
    <div class="workout-sessions">
      <p v-if="loading" class="state">Loading workout templates…</p>
      <p v-else-if="error && templates.length === 0" class="state error">{{ error }}</p>
      <template v-else>
        <p v-if="error" class="state error">{{ error }}</p>
        <WorkoutSessionFilterBar v-if="templates.length > 0" v-model="filters" />
        <p v-if="templates.length === 0" class="state">No workout templates yet.</p>
        <p v-else-if="filteredTemplates.length === 0" class="state">
          No workout templates match these filters.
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
                <th>Template</th>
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
              <tr v-for="template in pagedTemplates" :key="template.id">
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
                      :per-kg="perKg"
                      :weight-kg="weightKg"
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
                  <FloatingTooltip placement="top" class="block-layout-tooltip">
                    <template #default="{ tooltipId }">
                      <span class="block-layout-text" tabindex="0" :aria-describedby="tooltipId">
                        {{
                          describeBlockLayout(template.block_layout, {
                            ftpWatts,
                            mapWatts,
                            perKg,
                            weightKg,
                          }).summary
                        }}
                      </span>
                    </template>
                    <template #tooltipContent>
                      <MarkdownNote
                        :model-value="
                          describeBlockLayout(template.block_layout, {
                            ftpWatts,
                            mapWatts,
                            perKg,
                            weightKg,
                          }).markdown
                        "
                      />
                    </template>
                  </FloatingTooltip>
                </td>
                <td v-if="isCoach" class="actions">
                  <div class="actions-row">
                    <button
                      type="button"
                      class="btn-icon"
                      :aria-label="`Edit ${template.name}`"
                      title="Edit"
                      @click="openEdit(template)"
                    >
                      <i class="fa-solid fa-pen" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      class="btn-icon"
                      :aria-label="`Duplicate ${template.name}`"
                      title="Duplicate"
                      @click="openDuplicate(template)"
                    >
                      <i class="fa-solid fa-copy" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      class="btn-icon danger"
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
          <nav v-if="pageCount > 1" class="pagination" aria-label="Workout templates pages">
            <span>{{ rangeLabel }}</span>
            <div class="page-actions">
              <button
                type="button"
                aria-label="Previous page"
                :disabled="page === 1"
                @click="page -= 1"
              >
                <i class="fa-solid fa-chevron-left" aria-hidden="true" />
              </button>
              <span>Page {{ page }} of {{ pageCount }}</span>
              <button
                type="button"
                aria-label="Next page"
                :disabled="page === pageCount"
                @click="page += 1"
              >
                <i class="fa-solid fa-chevron-right" aria-hidden="true" />
              </button>
            </div>
          </nav>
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
    :per-kg="perKg"
    :weight-kg="weightKg"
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
    title="Delete workout template"
    :message="deleteMessage"
    confirm-text="Delete"
    @cancel="pendingDelete = null"
    @confirm="confirmDelete"
  />
</template>

<style scoped>
.header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--numbers-8);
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

.pagination,
.page-actions {
  display: flex;
  align-items: center;
}

.pagination {
  justify-content: space-between;
  padding-top: var(--numbers-12);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-16);
}

.page-actions {
  gap: var(--numbers-10);
}

.page-actions button {
  display: inline-flex;
  width: var(--numbers-28);
  height: var(--numbers-28);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
}

.page-actions button:disabled {
  color: var(--content-muted);
  cursor: default;
  opacity: 0.6;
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
