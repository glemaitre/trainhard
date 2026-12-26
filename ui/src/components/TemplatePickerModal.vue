<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type {
  PlannedWorkoutCreate,
  PlannedWorkoutPatch,
  SavedRouteDetail,
  SavedRouteSummary,
  TemplateGroup,
  WorkoutTemplate,
  BlockLayout,
} from "../lib/api";
import type {
  PlannedRoute,
  PlannedRouteWaypoint,
  RouteElevation,
  RouteLeg,
} from "../lib/plannedRoute";
import type { CalendarDraftPrefill } from "../lib/calendarDraft";
import { fmtActivityWhen } from "../lib/format";
import {
  describeBlockLayout,
  fallbackBlockLayout,
  blockLayoutDuration,
  notesFromLayoutIfGenerated,
} from "../lib/blockLayout";
import { addDaysIso } from "../lib/timeWindow";
import DateInput from "./DateInput.vue";
import DrawerToolbar from "./DrawerToolbar.vue";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import PlannedRouteCard from "./PlannedRouteCard.vue";
import SideDrawer from "./SideDrawer.vue";
import TemplateSessionSelect from "./TemplateSessionSelect.vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    day: string | null;
    loadTemplates: () => Promise<WorkoutTemplate[]>;
    createPlanned: (body: PlannedWorkoutCreate) => Promise<void>;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    prefill?: CalendarDraftPrefill | null;
    loadSavedRoutes?: () => Promise<SavedRouteSummary[]>;
    loadSavedRoute?: (id: number) => Promise<SavedRouteDetail>;
    routeLeg?: RouteLeg;
    routeElevation?: RouteElevation;
  }>(),
  {
    perKg: false,
    weightKg: null,
    prefill: null,
    routeLeg: (start, end) => Promise.resolve([start, end]),
    routeElevation: (points: PlannedRouteWaypoint[]) => Promise.resolve(points.map(() => null)),
  }
);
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

function layoutThresholds() {
  return { ftpWatts: props.ftpWatts, mapWatts: props.mapWatts };
}

function blankDraft(): PlannedWorkoutPatch {
  const block_layout = fallbackBlockLayout();
  return {
    name: "",
    total_duration_s: 3600,
    block_layout,
    notes: describeBlockLayout(block_layout, layoutThresholds()).markdown,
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

function applyPrefill(prefill: CalendarDraftPrefill) {
  selectedId.value = null;
  sessionGroup.value = prefill.group;
  const block_layout = prefill.patch.block_layout
    ? (JSON.parse(JSON.stringify(prefill.patch.block_layout)) as BlockLayout)
    : fallbackBlockLayout();
  const providedNotes = prefill.patch.notes;
  notesAreGenerated.value = providedNotes == null;
  overrides.value = {
    ...prefill.patch,
    block_layout,
    notes: providedNotes ?? describeBlockLayout(block_layout, layoutThresholds()).markdown,
  };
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
    notes: notesFromLayoutIfGenerated(
      layoutChanged ? value.block_layout : undefined,
      notesAreGenerated.value,
      notesChanged,
      notes,
      layoutThresholds()
    ),
  };
}

function updateRoute(value: PlannedRoute | null) {
  overrides.value = {
    ...overrides.value,
    planned_route: value,
    distance_m:
      value != null ? value.distance_m : (selected.value?.default_distance_m ?? undefined),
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
    if (props.prefill) applyPrefill(props.prefill);
    else resetDraft();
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
  if (!template) return;
  notesAreGenerated.value = true;
  sessionGroup.value = template.group;
  const block_layout = JSON.parse(JSON.stringify(template.block_layout)) as BlockLayout;
  overrides.value = {
    ...overrides.value,
    name: template.name,
    total_duration_s: template.default_duration_s ?? blockLayoutDuration(template.block_layout),
    ...(overrides.value.planned_route?.distance_m
      ? { distance_m: overrides.value.planned_route.distance_m }
      : template.default_distance_m == null
        ? {}
        : { distance_m: template.default_distance_m }),
    block_layout,
    notes: describeBlockLayout(block_layout, layoutThresholds()).markdown,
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
      <DrawerToolbar
        has-previous
        has-next
        previous-label="Previous day"
        next-label="Next day"
        show-save
        save-primary
        save-icon="plus"
        save-label="Add to calendar"
        save-title="Add to calendar"
        save-test-id="add-to-calendar"
        :can-save="Boolean(overrides.name)"
        :saving="saving"
        @close="close"
        @previous="shiftDay(-1)"
        @next="shiftDay(1)"
        @save="save"
      />
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-calendar-plus" aria-hidden="true" />
        <h2>Add workout</h2>
        <DateInput
          v-model="selectedDay"
          class="when"
          :label="formattedDay"
          aria-label="Workout date"
        />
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
            :ftp-watts="ftpWatts"
            :map-watts="mapWatts"
            :per-kg="perKg"
            :weight-kg="weightKg"
            @clear="resetDraft"
          />
        </section>
        <PlannedWorkoutEditor
          :model-value="overrides"
          v-model:group="sessionGroup"
          :group-editable="selected === null"
          :ftp-watts="ftpWatts"
          :map-watts="mapWatts"
          :per-kg="perKg"
          :weight-kg="weightKg"
          :ride-type="selected?.name"
          :reveal-block-layout="
            selected !== null || (overrides.block_layout?.nodes.length ?? 0) > 0
          "
          data-testid="planned-workout-editor"
          @update:model-value="updateOverrides"
        />
        <PlannedRouteCard
          :model-value="overrides.planned_route ?? null"
          :name="overrides.name"
          :load-saved-routes="loadSavedRoutes"
          :load-saved-route="loadSavedRoute"
          :route-leg="routeLeg"
          :route-elevation="routeElevation"
          initially-editable
          @update:model-value="updateRoute"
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
  }
}
</style>
