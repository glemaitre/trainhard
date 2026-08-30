<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import PlannedWorkoutEditor from "../../components/PlannedWorkoutEditor.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../../components/WorkspaceLayout.vue";
import {
  api,
  type PlannedWorkout,
  type PlannedWorkoutPatch,
  type TemplateGroup,
  type BlockLayout,
  type WorkoutTemplate,
} from "../../lib/api";
import {
  blockLayoutOverlay,
  blockLayoutDuration,
  normalizeBlockLayout,
} from "../../lib/blockLayout";
import { fmtActivityWhen } from "../../lib/format";
import WorkoutView from "../WorkoutView.vue";

const props = withDefaults(
  defineProps<{ athleteId: string; plannedId: string | number; embedded?: boolean }>(),
  { embedded: false }
);
const emit = defineEmits<{
  loaded: [PlannedWorkout];
  changed: [PlannedWorkout];
  "update:canSave": [boolean];
  "update:saving": [boolean];
  "update:editable": [boolean];
  "update:editing": [boolean];
  "update:dirty": [boolean];
  "update:title": [string];
}>();

/** The workspace shell has a single, static tab; the cards are its entries. */
const WORKSPACE_TAB = "planned";

const router = useRouter();

const planned = ref<PlannedWorkout | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const draft = ref<PlannedWorkoutPatch>({});
const baseline = ref<PlannedWorkoutPatch>({});
const editorEpoch = ref(0);
const editingTitle = ref(false);
const activeCard = ref<string | null>(null);
const templates = ref<WorkoutTemplate[]>([]);
let loadToken = 0;

const cards = ref<HTMLElement | null>(null);
const editor = ref<{ expand: () => void; setEditing: (value: boolean) => void } | null>(null);

const overlay = computed(() =>
  planned.value?.snapshot_block_layout?.length
    ? blockLayoutOverlay(planned.value.snapshot_block_layout)
    : null
);

const editable = computed(
  () => planned.value != null && planned.value.completed_workout_id == null
);
const hasSourceLayout = computed(() => planned.value?.snapshot_source_block_layout != null);
const layoutEditable = computed(() => editable.value && hasSourceLayout.value);
const selectedTemplate = computed(
  () => templates.value.find((template) => template.template_id === draft.value.template_id) ?? null
);
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(baseline.value));
const canSave = computed(
  () => editable.value && dirty.value && Boolean(draft.value.name?.trim()) && !saving.value
);
const group = computed<TemplateGroup>(
  () =>
    (selectedTemplate.value?.group ?? planned.value?.template_group ?? "endurance") as TemplateGroup
);
const rideType = computed(
  () => selectedTemplate.value?.name ?? planned.value?.template_name ?? null
);
const headline = computed(() => {
  const row = planned.value;
  if (!row) return "";
  return draft.value.name?.trim() || label(row);
});

const workspaceItems = computed<WorkspaceNavItem[]>(() => [
  {
    key: "overview",
    label: "Overview",
    icon: "fa-solid fa-circle-info",
    parentKey: WORKSPACE_TAB,
    disabled: planned.value == null,
  },
  {
    key: "overview-layout",
    label: "Block layout",
    parentKey: "overview",
    disabled: draft.value.block_layout == null,
  },
]);

/** The drawer owns its own chrome, so the cards are rendered bare; on our own
 * route the workspace shell wraps them. */
const shellProps = computed<Record<string, unknown>>(() =>
  props.embedded
    ? {}
    : {
        activeTab: WORKSPACE_TAB,
        activeAnchor: activeCard.value,
        items: workspaceItems.value,
        back: { label: "Back" },
        heading: headline.value,
        headingIcon: "fa-solid fa-calendar-day",
        detail: fmtActivityWhen(null, planned.value?.planned_day),
        onSelect: onCardSelect,
        onBack: goBack,
      }
);

function label(row: PlannedWorkout): string {
  return row.snapshot_name ?? row.template_name ?? "Planned session";
}

function goBack() {
  if (dirty.value && !window.confirm("Discard unsaved changes?")) return;
  void router.push(`/athletes/${props.athleteId}?section=planning#forecasting`);
}

async function onCardSelect(key: string) {
  if (key === WORKSPACE_TAB) return;
  activeCard.value = key;
  // The block layout still lives in the Overview card's expandable pane.
  if (key === "overview-layout") {
    editor.value?.expand();
    await nextTick();
    scrollTo(cards.value?.querySelector<HTMLElement>(".block-layout"));
    return;
  }
  scrollTo(cards.value?.querySelector<HTMLElement>(`#card-${key}`));
}

function scrollTo(target: HTMLElement | null | undefined) {
  target?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function editableBlockLayout(row: PlannedWorkout): BlockLayout | undefined {
  if (row.snapshot_source_block_layout) {
    return normalizeBlockLayout(JSON.parse(JSON.stringify(row.snapshot_source_block_layout)));
  }
  if (!row.snapshot_block_layout?.length) return undefined;
  return {
    nodes: row.snapshot_block_layout.map((step) => ({
      type: "step" as const,
      end: { kind: "time" as const, duration_s: step.duration_s },
      power: step.power,
      power_end: step.power_end ?? null,
      cadence: step.cadence,
      hr: step.hr ?? null,
    })),
    duration_behavior: "fill",
    default_power: { basis: "map", value: 0.575 },
  };
}

function draftFrom(row: PlannedWorkout): PlannedWorkoutPatch {
  const layout = editableBlockLayout(row);
  return {
    name: label(row),
    ...(row.template_id == null ? {} : { template_id: row.template_id }),
    total_duration_s: Math.round(row.estimated_duration_h * 3600),
    ...(row.estimated_distance_m == null ? {} : { distance_m: row.estimated_distance_m }),
    ...(layout ? { block_layout: layout } : {}),
    notes: row.notes,
  };
}

function clonePatch(value: PlannedWorkoutPatch): PlannedWorkoutPatch {
  return JSON.parse(JSON.stringify(value)) as PlannedWorkoutPatch;
}

function applyDraft(row: PlannedWorkout) {
  const nextDraft = draftFrom(row);
  draft.value = nextDraft;
  baseline.value = clonePatch(nextDraft);
  editorEpoch.value += 1;
  saveError.value = null;
}

function syncToolbar() {
  emit("update:canSave", canSave.value);
  emit("update:saving", saving.value);
  emit("update:editable", editable.value);
  emit("update:dirty", dirty.value);
}

async function load() {
  const token = ++loadToken;
  loading.value = true;
  error.value = null;
  try {
    const next = await api.plannedWorkout(props.athleteId, Number(props.plannedId));
    if (token !== loadToken) return;
    planned.value = next;
    applyDraft(next);
    emit("loaded", next);
    try {
      templates.value = await api.workoutTemplates();
    } catch {
      templates.value = [];
    }
  } catch (e) {
    if (token !== loadToken) return;
    planned.value = null;
    error.value = (e as Error).message;
  } finally {
    if (token === loadToken) loading.value = false;
  }
}

function applyTemplate(templateId: string | null) {
  const template = templates.value.find((item) => item.template_id === templateId) ?? null;
  if (!template) {
    draft.value = { ...draft.value, template_id: templateId ?? undefined };
    return;
  }
  const block_layout = JSON.parse(JSON.stringify(template.block_layout)) as BlockLayout;
  draft.value = {
    ...draft.value,
    template_id: template.template_id,
    total_duration_s: template.default_duration_s ?? blockLayoutDuration(template.block_layout),
    ...(template.default_distance_m == null
      ? { distance_m: undefined }
      : { distance_m: template.default_distance_m }),
    block_layout,
  };
  editor.value?.expand();
}

/** The title is edited in the host heading, so hosts follow the card's pen. */
function onEditorEditing(value: boolean) {
  const wasEditing = editingTitle.value;
  editingTitle.value = value;
  emit("update:editing", value);
  if (wasEditing && !value) void save();
}

function setTitle(value: string) {
  draft.value = { ...draft.value, name: value };
}

function beginEdit() {
  editor.value?.expand();
  editor.value?.setEditing(true);
}

async function save() {
  if (!planned.value || !canSave.value) return;
  saving.value = true;
  saveError.value = null;
  try {
    const structuralChanged =
      draft.value.template_id !== (planned.value.template_id ?? undefined) ||
      (hasSourceLayout.value &&
        JSON.stringify(draft.value.block_layout) !== JSON.stringify(baseline.value.block_layout)) ||
      draft.value.total_duration_s !== baseline.value.total_duration_s ||
      draft.value.distance_m !== baseline.value.distance_m;
    const body: PlannedWorkoutPatch = structuralChanged
      ? draft.value
      : { name: draft.value.name, notes: draft.value.notes };
    const updated = await api.patchPlannedWorkout(props.athleteId, Number(props.plannedId), body);
    planned.value = updated;
    applyDraft(updated);
    emit("changed", updated);
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

onMounted(load);
watch(() => [props.athleteId, props.plannedId], load);
watch([canSave, saving, editable, dirty], syncToolbar, { immediate: true });
watch(
  () => draft.value.name ?? "",
  (value) => emit("update:title", value),
  { immediate: true }
);
defineExpose({ save, setTitle, beginEdit });
</script>

<template>
  <component :is="embedded ? 'div' : WorkspaceLayout" v-bind="shellProps">
    <template v-if="!embedded" #heading>
      <input
        v-if="editingTitle"
        class="title-input"
        aria-label="Title"
        placeholder="Untitled"
        :value="draft.name ?? ''"
        @input="setTitle(($event.target as HTMLInputElement).value)"
      />
      <span v-else :class="{ 'heading-title': editable }">{{ headline }}</span>
    </template>

    <p v-if="loading" class="state">Loading workout…</p>
    <p v-else-if="error" class="state error">{{ error }}</p>
    <div v-else-if="planned" ref="cards" class="session-detail" :class="{ page: !embedded }">
      <PlannedWorkoutEditor
        :key="editorEpoch"
        id="card-overview"
        ref="editor"
        v-model="draft"
        :group="group"
        :group-editable="false"
        :ftp-watts="planned.ftp_used"
        :map-watts="planned.map_used"
        :tss="planned.estimated_tss"
        :intensity-factor="planned.estimated_if"
        :read-only="!editable"
        :layout-editable="layoutEditable"
        :ride-type="rideType"
        :title-in-card="false"
        :templates="templates"
        :template-id="draft.template_id ?? null"
        @update:editing="onEditorEditing"
        @update:template-id="applyTemplate"
      />
      <p v-if="saveError" class="state error" role="alert">{{ saveError }}</p>

      <section v-if="planned.completed_workout_id" class="completed">
        <h2>Completed activity</h2>
        <WorkoutView
          :workout-id="String(planned.completed_workout_id)"
          embedded
          embedded-in-plan
          :block-layout-overlay="overlay"
        />
      </section>
    </div>
  </component>
</template>

<style scoped>
.state {
  padding: var(--numbers-32);
  color: var(--content-tertiary);
}

.error {
  color: var(--content-negative);
}

.session-detail {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: var(--numbers-16);
}

/* Own route: the workspace shell owns the horizontal padding and the scroll.
 * Embedded, the drawer already pads and scrolls. */
.session-detail.page {
  padding: var(--numbers-20) 0;
}

.heading-title {
  text-decoration: underline;
  text-decoration-color: var(--color-brand);
  text-decoration-thickness: var(--stroke-width-lg);
  text-underline-offset: var(--numbers-4);
}

.completed h2 {
  margin: 0 0 var(--numbers-12);
  font-size: var(--text-size-section-title);
}

.completed {
  min-height: 36rem;
}
</style>
