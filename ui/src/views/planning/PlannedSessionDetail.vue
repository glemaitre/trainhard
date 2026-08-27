<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import ExpandableCard from "../../components/ExpandableCard.vue";
import MarkdownNote from "../../components/MarkdownNote.vue";
import MetricHint from "../../components/MetricHint.vue";
import WorkoutSessionEditorDrawer from "../../components/WorkoutSessionEditorDrawer.vue";
import {
  api,
  type ExpandedBlockLayoutStep,
  type PlannedWorkout,
  type PlannedWorkoutPatch,
  type TemplateGroup,
  type Track,
  type WorkoutDetail,
  type WorkoutTemplateCreate,
  type BlockLayout,
} from "../../lib/api";
import {
  blockLayoutCompliance,
  blockLayoutOverlay,
  fallbackBlockLayout,
  formatPowerTarget,
  normalizeBlockLayout,
} from "../../lib/blockLayout";
import { fmtDuration, fmtKm, fmtNumber } from "../../lib/format";
import { templateGroupLabel } from "../../lib/templateGroups";
import WorkoutView from "../WorkoutView.vue";

const props = defineProps<{ athleteId: string; plannedId: string | number }>();
const emit = defineEmits<{ loaded: [PlannedWorkout]; changed: [PlannedWorkout] }>();

const planned = ref<PlannedWorkout | null>(null);
const completedWorkout = ref<WorkoutDetail | null>(null);
const track = ref<Track | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const editing = ref(false);
const saving = ref(false);
const saveError = ref<string | null>(null);
const draft = ref<PlannedWorkoutPatch>({});
let loadToken = 0;

function label(row: PlannedWorkout): string {
  return row.snapshot_name ?? row.session_type_name ?? row.template_name ?? "Planned session";
}

function nativeTarget(step: ExpandedBlockLayoutStep): string {
  return formatPowerTarget(step.power, planned.value?.ftp_used, planned.value?.map_used);
}

function cadence(step: ExpandedBlockLayoutStep): string | null {
  if (!step.cadence) return null;
  if (step.cadence.target != null) return `${fmtNumber(step.cadence.target)} rpm`;
  if (step.cadence.min != null || step.cadence.max != null) {
    return `${fmtNumber(step.cadence.min)}–${fmtNumber(step.cadence.max)} rpm`;
  }
  return null;
}

function editableBlockLayout(row: PlannedWorkout): BlockLayout {
  if (row.snapshot_source_block_layout) {
    return normalizeBlockLayout(JSON.parse(JSON.stringify(row.snapshot_source_block_layout)));
  }
  return {
    nodes: (row.snapshot_block_layout ?? []).map((step) => ({
      type: "step" as const,
      label: step.label,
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

const overlay = computed(() =>
  planned.value?.snapshot_block_layout?.length
    ? blockLayoutOverlay(planned.value.snapshot_block_layout)
    : null
);

const compliance = computed(() => {
  const steps = planned.value?.snapshot_block_layout;
  if (!steps?.length || !track.value) return null;
  return blockLayoutCompliance(steps, track.value.points);
});

const environment = computed(() => {
  const value = planned.value?.snapshot_metadata?.environment;
  return typeof value === "string" ? value : null;
});

const editorDraft = computed<WorkoutTemplateCreate | null>(() => {
  if (!editing.value || !planned.value) return null;
  return {
    id: "",
    name: draft.value.name ?? "",
    group: (planned.value.template_group ?? "endurance") as TemplateGroup,
    description: draft.value.notes ?? "",
    environment: "unspecified",
    default_duration_s: draft.value.total_duration_s ?? null,
    default_distance_m: draft.value.distance_m ?? null,
    block_layout: draft.value.block_layout ?? fallbackBlockLayout(),
  };
});

function startEditing() {
  if (!planned.value || planned.value.completed_workout_id != null) return;
  const row = planned.value;
  draft.value = {
    name: label(row),
    total_duration_s: Math.round(row.estimated_duration_h * 3600),
    ...(row.estimated_distance_m == null ? {} : { distance_m: row.estimated_distance_m }),
    block_layout: editableBlockLayout(row),
    notes: row.notes,
  };
  saveError.value = null;
  editing.value = true;
}

function updateEditorDraft(value: WorkoutTemplateCreate) {
  draft.value = {
    ...draft.value,
    name: value.name,
    total_duration_s: value.default_duration_s ?? undefined,
    distance_m: value.default_distance_m ?? undefined,
    block_layout: value.block_layout,
    notes: value.description?.trim() ? value.description : null,
  };
}

function closeEditor() {
  if (!saving.value) editing.value = false;
}

async function load() {
  const token = ++loadToken;
  loading.value = true;
  error.value = null;
  completedWorkout.value = null;
  track.value = null;
  try {
    const next = await api.plannedWorkout(props.athleteId, Number(props.plannedId));
    if (token !== loadToken) return;
    planned.value = next;
    emit("loaded", next);
    if (next.completed_workout_id != null) {
      const workout = await api.workout(next.completed_workout_id);
      let rideTrack: Track | null = null;
      try {
        rideTrack = await api.track(next.completed_workout_id);
      } catch {
        rideTrack = null;
      }
      if (token !== loadToken) return;
      completedWorkout.value = workout;
      track.value = rideTrack;
    }
  } catch (e) {
    if (token !== loadToken) return;
    planned.value = null;
    error.value = (e as Error).message;
  } finally {
    if (token === loadToken) loading.value = false;
  }
}

async function save() {
  if (!planned.value) return;
  saving.value = true;
  saveError.value = null;
  try {
    const updated = await api.patchPlannedWorkout(
      props.athleteId,
      Number(props.plannedId),
      draft.value
    );
    planned.value = updated;
    editing.value = false;
    emit("changed", updated);
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

onMounted(load);
watch(() => [props.athleteId, props.plannedId], load);
</script>

<template>
  <p v-if="loading" class="state">Loading workout session…</p>
  <p v-else-if="error" class="state error">{{ error }}</p>
  <div v-else-if="planned" class="session-detail">
    <ExpandableCard :title="label(planned)" icon="fa-solid fa-calendar-day">
      <div class="session-heading">
        <div>
          <h1>{{ label(planned) }}</h1>
          <p>{{ planned.planned_day }}</p>
        </div>
        <div class="actions">
          <span class="status" :class="{ completed: planned.completed_workout_id }">
            {{ planned.completed_workout_id ? "Completed" : "Planned" }}
          </span>
          <button
            v-if="planned.completed_workout_id == null"
            type="button"
            class="edit"
            @click="startEditing"
          >
            Edit
          </button>
        </div>
      </div>

      <dl class="metadata">
        <div v-if="templateGroupLabel(planned.template_group)">
          <dt>Group</dt>
          <dd>{{ templateGroupLabel(planned.template_group) }}</dd>
        </div>
        <div v-if="environment">
          <dt>Setting</dt>
          <dd>{{ environment }}</dd>
        </div>
        <div v-if="planned.ftp_used != null">
          <dt>Threshold FTP</dt>
          <dd>{{ fmtNumber(planned.ftp_used) }} W</dd>
        </div>
        <div v-if="planned.map_used != null">
          <dt>Threshold MAP</dt>
          <dd>{{ fmtNumber(planned.map_used) }} W</dd>
        </div>
      </dl>

      <div v-if="completedWorkout" class="scorecard">
        <div>
          <strong>{{ fmtDuration(planned.estimated_duration_h) }}</strong>
          <span>→ {{ fmtDuration(completedWorkout.total_time_actual_h) }}</span>
          <em>Duration</em>
        </div>
        <div>
          <strong>{{ fmtKm(planned.estimated_distance_m) }}</strong>
          <span>→ {{ fmtKm(completedWorkout.distance_actual_m) }}</span>
          <em>Distance</em>
        </div>
        <div>
          <strong>{{ fmtNumber(planned.estimated_tss) }}</strong>
          <span>→ {{ fmtNumber(completedWorkout.tss_actual) }}</span>
          <em>TSS <MetricHint metric="tss" /></em>
        </div>
        <div>
          <strong>{{ fmtNumber(planned.estimated_if, 2) }}</strong>
          <span>→ {{ fmtNumber(completedWorkout.if_actual, 2) }}</span>
          <em>IF <MetricHint metric="if" /></em>
        </div>
        <div v-if="compliance != null">
          <strong>{{ Math.round(compliance * 100) }}%</strong>
          <em>In band</em>
        </div>
      </div>

      <div class="stats">
        <div>
          <i class="fa-solid fa-route" aria-hidden="true" />
          <strong>{{ fmtKm(planned.estimated_distance_m) }}</strong>
          <span>Estimated distance</span>
        </div>
        <div>
          <i class="fa-solid fa-clock" aria-hidden="true" />
          <strong>{{ fmtDuration(planned.estimated_duration_h) }}</strong>
          <span>Estimated duration</span>
        </div>
        <div>
          <i class="fa-solid fa-bolt" aria-hidden="true" />
          <strong>{{ fmtNumber(planned.estimated_tss) }}</strong>
          <span>Estimated TSS <MetricHint metric="tss" /></span>
        </div>
        <div>
          <i class="fa-solid fa-gauge-high" aria-hidden="true" />
          <strong>{{ fmtNumber(planned.estimated_if, 2) }}</strong>
          <span>Estimated IF <MetricHint metric="if" /></span>
        </div>
      </div>

      <section v-if="planned.snapshot_block_layout?.length" class="block-layout">
        <h2>Block layout</h2>
        <ol>
          <li v-for="(step, index) in planned.snapshot_block_layout" :key="index">
            <strong>{{ step.label }}</strong>
            <span>{{ fmtDuration(step.duration_s / 3600) }}</span>
            <span>{{ nativeTarget(step) }}</span>
            <span v-if="step.resolved_watts != null">{{ fmtNumber(step.resolved_watts) }} W</span>
            <span v-if="cadence(step)">{{ cadence(step) }}</span>
          </li>
        </ol>
      </section>

      <MarkdownNote v-if="planned.notes" class="notes" :model-value="planned.notes" />
    </ExpandableCard>

    <section v-if="planned.completed_workout_id" class="completed">
      <h2>Completed activity</h2>
      <WorkoutView
        :workout-id="String(planned.completed_workout_id)"
        embedded
        hide-description
        :block-layout-overlay="overlay"
      />
    </section>

    <WorkoutSessionEditorDrawer
      :open="editing"
      mode="edit"
      layout-mode="planned"
      :model-value="editorDraft"
      :ftp-watts="planned.ftp_used"
      :map-watts="planned.map_used"
      :saving="saving"
      :error="saveError"
      @update:model-value="updateEditorDraft"
      @close="closeEditor"
      @save="save"
    />
  </div>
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

.session-heading,
.actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-10);
}

.session-heading h1,
.session-heading p,
.completed h2,
.block-layout h2 {
  margin: 0;
}

.session-heading h1,
.completed h2,
.block-layout h2 {
  font-size: var(--text-size-section-title);
}

.session-heading p,
.metadata dt,
.stats span,
.block-layout span {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.status {
  padding: var(--numbers-4) var(--numbers-8);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.status.completed {
  color: var(--content-positive);
}

.edit {
  padding: var(--numbers-6) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-primary);
}

.metadata,
.stats,
.scorecard {
  display: grid;
  margin-top: var(--numbers-16);
  gap: var(--numbers-12);
  grid-template-columns: repeat(auto-fit, minmax(var(--numbers-128), 1fr));
}

.metadata div,
.stats > div,
.scorecard > div {
  display: grid;
  gap: var(--numbers-1);
}

.metadata dt,
.metadata dd {
  margin: 0;
}

.stats > div {
  grid-template-columns: auto 1fr;
}

.stats i {
  color: var(--color-brand);
  grid-row: span 2;
}

.stats span,
.scorecard em {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-4);
}

.block-layout {
  margin-top: var(--numbers-20);
}

.block-layout ol {
  display: grid;
  padding-left: var(--numbers-24);
  gap: var(--numbers-8);
}

.block-layout li {
  display: flex;
  flex-wrap: wrap;
  gap: var(--numbers-6) var(--numbers-11);
}

.notes {
  margin: var(--numbers-16) 0 0;
}

.completed {
  min-height: 36rem;
}

.completed h2 {
  margin-bottom: var(--numbers-12);
}
</style>
