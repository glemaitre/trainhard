<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import DateInput from "../../components/DateInput.vue";
import PlannedRouteCard from "../../components/PlannedRouteCard.vue";
import PlannedWorkoutEditor from "../../components/PlannedWorkoutEditor.vue";
import PowerUnitToggle from "../../components/PowerUnitToggle.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../../components/WorkspaceLayout.vue";
import WorkspaceStatsPane from "../../components/WorkspaceStatsPane.vue";
import {
  api,
  type AthleteDetail,
  type AthletePmc,
  type EffectiveThresholds,
  type PlannedWorkout,
  type PlannedWorkoutPatch,
  type RecoveryDay,
  type TemplateGroup,
  type BlockLayout,
  type WorkoutDetail,
  type WorkoutTemplate,
} from "../../lib/api";
import {
  blockLayoutCadenceOverlay,
  blockLayoutOverlay,
  blockLayoutDuration,
  normalizeBlockLayout,
} from "../../lib/blockLayout";
import { fmtActivityWhen, hasPositiveWeight } from "../../lib/format";
import { currentPmcPoint } from "../../lib/pmc";
import { recoveryBaselines } from "../../lib/recoveryBaseline";
import { timeWindowBounds, todayIso } from "../../lib/timeWindow";
import type { PlannedRoute } from "../../lib/plannedRoute";
import { fetchRouteElevations, fetchRouteLeg } from "../../lib/routeServices";
import { usePowerUnit } from "../../composables/usePowerUnit";
import { useTrack } from "../../lib/useTrack";
import { workoutOverviewStats } from "../../lib/workoutOverviewStats";
import WorkoutView from "../WorkoutView.vue";

const props = withDefaults(
  defineProps<{
    athleteId: string;
    plannedId: string | number;
    embedded?: boolean;
    weightKg?: number | null;
  }>(),
  { embedded: false, weightKg: null }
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
  "update:day": [string];
}>();

/** The workspace shell has a single, static tab; the cards are its entries. */
const WORKSPACE_TAB = "planned";

const router = useRouter();
const { perKg: storedPowerPerKg } = usePowerUnit();

const planned = ref<PlannedWorkout | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const draft = ref<PlannedWorkoutPatch>({});
const baseline = ref<PlannedWorkoutPatch>({});
const completedWorkout = ref<WorkoutDetail | null>(null);
const athleteDetail = ref<AthleteDetail | null>(null);
const glancePmcData = ref<AthletePmc | null>(null);
const currentThresholds = ref<EffectiveThresholds | null>(null);
const glanceRecoveryDays = ref<RecoveryDay[]>([]);
const editorEpoch = ref(0);
const completedEpoch = ref(0);
const editingTitle = ref(false);
const activeCard = ref<string | null>(null);
const templates = ref<WorkoutTemplate[]>([]);
let loadToken = 0;
let saveQueued = false;

const cards = ref<HTMLElement | null>(null);
const editor = ref<{ expand: () => void; setEditing: (value: boolean) => void } | null>(null);
const routeCard = ref<{ expand: () => void } | null>(null);
const completedView = ref<{ expandCard: (key: string) => void | Promise<void> } | null>(null);

const overlay = computed(() =>
  planned.value?.snapshot_block_layout?.length
    ? blockLayoutOverlay(planned.value.snapshot_block_layout)
    : null
);
const cadenceOverlay = computed(() =>
  planned.value?.snapshot_block_layout?.length
    ? blockLayoutCadenceOverlay(planned.value.snapshot_block_layout)
    : null
);

const dayEditable = computed(
  () => planned.value != null && planned.value.completed_workout_id == null
);
const hasSourceLayout = computed(() => planned.value?.snapshot_source_block_layout != null);
const completedWorkoutId = computed(() => planned.value?.completed_workout_id ?? null);
const tt = useTrack(completedWorkoutId);
const layoutEditable = computed(
  () => (dayEditable.value && hasSourceLayout.value) || completedWorkoutId.value != null
);
const selectedTemplate = computed(
  () => templates.value.find((template) => template.template_id === draft.value.template_id) ?? null
);
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(baseline.value));
const canSave = computed(
  () => planned.value != null && dirty.value && Boolean(draft.value.name?.trim()) && !saving.value
);
/** A completed ride draws its own overlay once it overrides the prescription. */
const overlayFromPlan = computed(() => completedWorkout.value?.block_layout_overridden !== true);
const completedStats = computed(() =>
  completedWorkout.value ? workoutOverviewStats(completedWorkout.value) : null
);
const glancePmc = computed(() => currentPmcPoint(glancePmcData.value?.points));
const glanceRecoveryBaselines = computed(() => recoveryBaselines(glanceRecoveryDays.value));
const hasCompletedRide = computed(() => Boolean(completedWorkout.value?.ride));
const hasCadence = computed(() => tt.track.value?.available_metrics.includes("cadence") ?? false);
const group = computed<TemplateGroup>(
  () =>
    (selectedTemplate.value?.group ?? planned.value?.template_group ?? "endurance") as TemplateGroup
);
const planningWeightKg = computed(() =>
  props.embedded ? props.weightKg : athleteDetail.value?.weight_kg
);
const planningPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(planningWeightKg.value)
);
const completedPowerPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(completedWorkout.value?.weight_kg)
);
const rideType = computed(
  () => selectedTemplate.value?.name ?? planned.value?.template_name ?? null
);
const headline = computed(() => {
  const row = planned.value;
  if (!row) return "";
  return draft.value.name?.trim() || label(row);
});

const workspaceItems = computed<WorkspaceNavItem[]>(() => {
  const matched = completedWorkoutId.value != null;
  const hasRide = hasCompletedRide.value;
  const items: WorkspaceNavItem[] = [
    {
      key: "overview",
      label: "Overview",
      icon: "fa-solid fa-circle-info",
      parentKey: WORKSPACE_TAB,
      disabled: planned.value == null,
    },
  ];
  const routeItem: WorkspaceNavItem = {
    key: "route",
    label: "Route",
    icon: "fa-solid fa-route",
    parentKey: WORKSPACE_TAB,
  };
  const layoutItem: WorkspaceNavItem = {
    key: "overview-layout",
    label: "Block layout",
    parentKey: "overview",
    disabled: draft.value.block_layout == null,
  };
  if (!matched) return [...items, routeItem, layoutItem];
  return [
    ...items,
    {
      key: "overview-map",
      label: "Map",
      parentKey: "overview",
      disabled: completedWorkout.value == null,
    },
    layoutItem,
    {
      key: "power",
      label: "Power",
      icon: "fa-solid fa-bolt",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
    {
      key: "power-analysis",
      label: "Laps analysis",
      parentKey: "power",
      disabled: !hasRide || !tt.track.value,
    },
    {
      key: "heart-rate",
      label: "Heart rate",
      icon: "fa-solid fa-heart-pulse",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
    {
      key: "heart-rate-analysis",
      label: "Laps analysis",
      parentKey: "heart-rate",
      disabled: !hasRide || !tt.track.value,
    },
    {
      key: "cadence",
      label: "Cadence",
      icon: "fa-solid fa-gauge-high",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide || !hasCadence.value,
    },
    {
      key: "cadence-analysis",
      label: "Laps analysis",
      parentKey: "cadence",
      disabled: !hasRide || !hasCadence.value || !tt.track.value,
    },
    {
      key: "laps",
      label: "Laps",
      icon: "fa-solid fa-flag-checkered",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
  ];
});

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
  if (key === "route") {
    routeCard.value?.expand();
    await nextTick();
    scrollTo(cards.value?.querySelector<HTMLElement>("#card-route"));
    return;
  }
  if (key === "overview" || key.startsWith("overview-")) {
    editor.value?.expand();
    await nextTick();
    const target =
      key === "overview"
        ? cards.value?.querySelector<HTMLElement>("#card-overview")
        : cards.value?.querySelector<HTMLElement>(`#block-${key}`);
    scrollTo(target);
    return;
  }
  await completedView.value?.expandCard(key);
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
  const rideLayout = completedWorkout.value?.block_layout;
  const layout = rideLayout
    ? normalizeBlockLayout(JSON.parse(JSON.stringify(rideLayout)) as BlockLayout)
    : editableBlockLayout(row);
  return {
    planned_day: row.planned_day,
    name: label(row),
    ...(row.template_id == null ? {} : { template_id: row.template_id }),
    total_duration_s: Math.round(row.estimated_duration_h * 3600),
    ...(row.estimated_distance_m == null ? {} : { distance_m: row.estimated_distance_m }),
    ...(layout ? { block_layout: layout } : {}),
    notes: row.notes,
    planned_route: row.planned_route,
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
  emit("update:editable", dayEditable.value);
  emit("update:dirty", dirty.value);
}

/** Feeds the workspace panel, which only the full-page shell renders. */
async function loadGlanceStats(token: number) {
  const month = timeWindowBounds({ preset: "1m" });
  const [athleteResult, pmcResult, thresholdResult, recoveryResult] = await Promise.allSettled([
    api.athlete(props.athleteId),
    api.athletePmc(props.athleteId, { period: "3m", forecastDays: 0 }),
    api.effectiveThresholds(props.athleteId, todayIso()),
    api.recoveryDays(props.athleteId, month.start, month.end),
  ]);
  if (token !== loadToken) return;
  athleteDetail.value = athleteResult.status === "fulfilled" ? athleteResult.value : null;
  glancePmcData.value = pmcResult.status === "fulfilled" ? pmcResult.value : null;
  currentThresholds.value = thresholdResult.status === "fulfilled" ? thresholdResult.value : null;
  glanceRecoveryDays.value = recoveryResult.status === "fulfilled" ? recoveryResult.value : [];
}

function loadSavedRoutes() {
  return api.savedRoutes(props.athleteId);
}

function loadSavedRoute(id: number) {
  return api.savedRoute(props.athleteId, id);
}

async function load() {
  const token = ++loadToken;
  loading.value = true;
  error.value = null;
  athleteDetail.value = null;
  glancePmcData.value = null;
  currentThresholds.value = null;
  glanceRecoveryDays.value = [];
  if (!props.embedded) void loadGlanceStats(token);
  try {
    const next = await api.plannedWorkout(props.athleteId, Number(props.plannedId));
    if (token !== loadToken) return;
    completedWorkout.value = next.completed_workout_id
      ? await api.workout(next.completed_workout_id).catch(() => null)
      : null;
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

/** The title is edited in the host heading, so hosts follow the card's pen
 * until the session is matched (title stays frozen after a completed ride). */
function onEditorEditing(value: boolean) {
  const wasEditing = editingTitle.value;
  editingTitle.value = value;
  if (dayEditable.value) emit("update:editing", value);
  if (wasEditing && !value) void save();
}

function setTitle(value: string) {
  draft.value = { ...draft.value, name: value };
}

async function setDay(value: string) {
  if (!dayEditable.value) return;
  draft.value = { ...draft.value, planned_day: value };
  if (!props.embedded) {
    await nextTick();
    await save();
  }
}

function beginEdit() {
  editor.value?.expand();
  editor.value?.setEditing(true);
}

async function saveRideLayout(workoutId: number) {
  completedWorkout.value = await api.patchWorkout(workoutId, {
    block_layout: draft.value.block_layout ?? null,
  });
  completedEpoch.value += 1;
}

async function resetRideLayout() {
  const workoutId = completedWorkoutId.value;
  if (workoutId == null) return;
  completedWorkout.value = await api.patchWorkout(workoutId, { block_layout: null });
  if (planned.value) applyDraft(planned.value);
  completedEpoch.value += 1;
  if (planned.value) emit("changed", planned.value);
}

function planFieldsChanged(): boolean {
  return (
    draft.value.notes !== baseline.value.notes ||
    draft.value.name !== baseline.value.name ||
    draft.value.template_id !== baseline.value.template_id ||
    draft.value.total_duration_s !== baseline.value.total_duration_s ||
    draft.value.distance_m !== baseline.value.distance_m ||
    JSON.stringify(draft.value.planned_route) !== JSON.stringify(baseline.value.planned_route)
  );
}

function layoutChanged(): boolean {
  return JSON.stringify(draft.value.block_layout) !== JSON.stringify(baseline.value.block_layout);
}

async function updateRoute(value: PlannedRoute | null) {
  draft.value = {
    ...draft.value,
    planned_route: value,
    distance_m:
      value != null ? value.distance_m : (selectedTemplate.value?.default_distance_m ?? undefined),
  };
  await nextTick();
  await save();
}

function matchedPlanPatch(): PlannedWorkoutPatch {
  const body: PlannedWorkoutPatch = {};
  if (draft.value.notes !== baseline.value.notes) body.notes = draft.value.notes;
  if (draft.value.name !== baseline.value.name) body.name = draft.value.name;
  if (
    draft.value.template_id !== baseline.value.template_id ||
    draft.value.total_duration_s !== baseline.value.total_duration_s ||
    draft.value.distance_m !== baseline.value.distance_m
  ) {
    body.template_id = draft.value.template_id;
    body.total_duration_s = draft.value.total_duration_s;
    body.distance_m = draft.value.distance_m;
    body.block_layout = draft.value.block_layout;
  }
  if (JSON.stringify(draft.value.planned_route) !== JSON.stringify(baseline.value.planned_route)) {
    body.planned_route = draft.value.planned_route ?? null;
  }
  return body;
}

async function save() {
  if (!planned.value || !draft.value.name?.trim()) return;
  if (saving.value) {
    saveQueued = true;
    return;
  }
  saving.value = true;
  saveError.value = null;
  try {
    do {
      saveQueued = false;
      const sent = clonePatch(draft.value);
      const workoutId = completedWorkoutId.value;
      if (workoutId != null) {
        if (planFieldsChanged()) {
          const updated = await api.patchPlannedWorkout(
            props.athleteId,
            Number(props.plannedId),
            matchedPlanPatch()
          );
          planned.value = updated;
        }
        if (layoutChanged()) {
          await saveRideLayout(workoutId);
        } else if (planFieldsChanged() && draft.value.template_id !== baseline.value.template_id) {
          completedEpoch.value += 1;
        }
      } else {
        const structuralChanged =
          draft.value.planned_day !== baseline.value.planned_day ||
          draft.value.template_id !== (planned.value.template_id ?? undefined) ||
          (hasSourceLayout.value &&
            JSON.stringify(draft.value.block_layout) !==
              JSON.stringify(baseline.value.block_layout)) ||
          draft.value.total_duration_s !== baseline.value.total_duration_s ||
          draft.value.distance_m !== baseline.value.distance_m;
        const routeChanged =
          JSON.stringify(draft.value.planned_route) !==
          JSON.stringify(baseline.value.planned_route);
        const body: PlannedWorkoutPatch = structuralChanged
          ? draft.value
          : routeChanged
            ? {
                planned_route: draft.value.planned_route ?? null,
                distance_m: draft.value.distance_m,
              }
            : { name: draft.value.name, notes: draft.value.notes };
        const updated = await api.patchPlannedWorkout(
          props.athleteId,
          Number(props.plannedId),
          body
        );
        planned.value = updated;
      }
      const draftMoved = JSON.stringify(draft.value) !== JSON.stringify(sent);
      if (saveQueued || draftMoved) continue;
      if (workoutId != null) {
        baseline.value = clonePatch(draft.value);
        emit("changed", planned.value);
      } else if (planned.value) {
        applyDraft(planned.value);
        emit("changed", planned.value);
      }
    } while (saveQueued);
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
    if (saveQueued) void save();
  }
}

onMounted(load);
watch(() => [props.athleteId, props.plannedId], load);
watch([canSave, saving, dayEditable, dirty], syncToolbar, { immediate: true });
watch(
  () => draft.value.name ?? "",
  (value) => emit("update:title", value),
  { immediate: true }
);
watch(
  () => draft.value.planned_day ?? planned.value?.planned_day,
  (value) => {
    // Until the session loads the host knows the day better than we do.
    if (value) emit("update:day", value);
  },
  { immediate: true }
);
defineExpose({ save, setTitle, setDay, beginEdit });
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
      <span v-else :class="{ 'heading-title': dayEditable }">{{ headline }}</span>
    </template>
    <template v-if="!embedded && planned" #detail>
      <DateInput
        :model-value="draft.planned_day ?? planned.planned_day"
        :label="fmtActivityWhen(null, draft.planned_day ?? planned.planned_day)"
        :disabled="!dayEditable"
        aria-label="Workout date"
        @update:model-value="setDay"
      />
    </template>
    <template v-if="!embedded && athleteDetail" #panel-stats="{ collapsed }">
      <WorkspaceStatsPane
        :map-watts="athleteDetail.map_watts"
        :ftp-watts="athleteDetail.ftp_watts"
        :per-kg="planningPerKg"
        :weight-kg="planningWeightKg ?? null"
        :hr-max-bpm="athleteDetail.hr_max_bpm"
        :ctl="glancePmc?.ctl ?? null"
        :atl="glancePmc?.atl ?? null"
        :tsb="glancePmc?.tsb ?? null"
        :map-set-on="currentThresholds?.map?.effective_on ?? null"
        :ftp-set-on="currentThresholds?.ftp?.effective_on ?? null"
        :hr-max-set-on="currentThresholds?.hr_max?.effective_on ?? null"
        :weight-set-on="currentThresholds?.weight_kg?.effective_on ?? null"
        :pmc-day="glancePmc?.day ?? null"
        :recovery-baselines="glanceRecoveryBaselines"
        :collapsed="collapsed"
      />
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
        :per-kg="planningPerKg"
        :weight-kg="planningWeightKg ?? null"
        :tss="planned.estimated_tss"
        :intensity-factor="planned.estimated_if"
        :layout-editable="layoutEditable"
        :ride-type="rideType"
        :title-in-card="false"
        :templates="templates"
        :template-id="draft.template_id ?? null"
        :completed-stats="completedStats"
        :completed-per-kg="completedPowerPerKg"
        :completed-weight-kg="completedWorkout?.weight_kg ?? null"
        :coach-comments="completedWorkout?.coach_comments ?? null"
        :completed-track="tt.track.value"
        :track-loading="tt.loading.value"
        :hover-point="tt.hoverPoint.value"
        :layout-overridden="completedWorkout?.block_layout_overridden === true"
        @update:editing="onEditorEditing"
        @update:template-id="applyTemplate"
        @reset-layout="resetRideLayout"
      >
        <template #actions>
          <PowerUnitToggle
            :per-kg="planningPerKg"
            :weight-kg="planningWeightKg ?? null"
            @update:per-kg="storedPowerPerKg = $event"
          />
        </template>
      </PlannedWorkoutEditor>
      <PlannedRouteCard
        v-if="dayEditable"
        id="card-route"
        ref="routeCard"
        :model-value="draft.planned_route ?? null"
        :name="draft.name"
        :load-saved-routes="loadSavedRoutes"
        :load-saved-route="loadSavedRoute"
        :route-leg="fetchRouteLeg"
        :route-elevation="fetchRouteElevations"
        @update:model-value="updateRoute"
      />
      <p v-if="saveError" class="state error" role="alert">{{ saveError }}</p>

      <WorkoutView
        v-if="planned.completed_workout_id"
        :key="completedEpoch"
        ref="completedView"
        :workout-id="String(planned.completed_workout_id)"
        embedded
        embedded-in-plan
        omit-overview
        :block-layout-overlay="overlayFromPlan ? overlay : null"
        :cadence-block-layout-overlay="overlayFromPlan ? cadenceOverlay : null"
      />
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
</style>
