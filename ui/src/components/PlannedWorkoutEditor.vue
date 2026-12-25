<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import type {
  PlannedWorkoutPatch,
  PowerTarget,
  TemplateGroup,
  BlockLayout,
  Track,
  TrackPoint,
  WorkoutTemplate,
} from "../lib/api";
import type { WorkoutOverviewStats } from "../lib/workoutOverviewStats";
import { fmtDuration, fmtKm, fmtNumber } from "../lib/format";
import {
  MAX_DISTANCE_KM,
  estimateBlockLayout,
  expandBlockLayout,
  fallbackBlockLayout,
  formatPowerTarget,
  normalizeBlockLayout,
} from "../lib/blockLayout";
import { TEMPLATE_GROUPS, templateGroupColor, templateGroupLabel } from "../lib/templateGroups";
import DurationInput from "./DurationInput.vue";
import ExpandableCard from "./ExpandableCard.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import NumericInput from "./NumericInput.vue";
import BlockLayoutEditor from "./BlockLayoutEditor.vue";
import MarkdownNote from "./MarkdownNote.vue";
import MetricHint from "./MetricHint.vue";
import PowerTargetFields from "./PowerTargetFields.vue";
import RideOverviewStats from "./RideOverviewStats.vue";
import RouteMap from "./RouteMap.vue";
import TemplateSessionSelect from "./TemplateSessionSelect.vue";

const props = withDefaults(
  defineProps<{
    modelValue: PlannedWorkoutPatch;
    group: TemplateGroup;
    groupEditable?: boolean;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    tss?: number | null;
    intensityFactor?: number | null;
    revealBlockLayout?: boolean;
    startEditing?: boolean;
    readOnly?: boolean;
    /** Defaults to following `readOnly`; set it to edit the layout alone. */
    layoutEditable?: boolean;
    rideType?: string | null;
    /** Hosts with a heading of their own edit the title there instead. */
    titleInCard?: boolean;
    templates?: WorkoutTemplate[];
    templateId?: string | null;
    completedStats?: WorkoutOverviewStats | null;
    completedPerKg?: boolean;
    completedWeightKg?: number | null;
    coachComments?: string | null;
    completedTrack?: Track | null;
    trackLoading?: boolean;
    hoverPoint?: TrackPoint | null;
    layoutOverridden?: boolean;
  }>(),
  {
    groupEditable: true,
    perKg: false,
    weightKg: null,
    revealBlockLayout: false,
    startEditing: false,
    readOnly: false,
    layoutEditable: undefined,
    rideType: null,
    titleInCard: true,
    templates: () => [],
    templateId: null,
    completedStats: null,
    completedPerKg: false,
    completedWeightKg: null,
    coachComments: null,
    completedTrack: null,
    trackLoading: false,
    hoverPoint: null,
    layoutOverridden: false,
  }
);
const emit = defineEmits<{
  "update:modelValue": [value: PlannedWorkoutPatch];
  "update:group": [value: TemplateGroup];
  "update:editing": [value: boolean];
  "update:templateId": [value: string | null];
  "reset-layout": [];
}>();

const editing = ref(props.startEditing && !props.readOnly);
const summaryCard = ref<{ expand: () => void; collapse: () => void } | null>(null);

const canEditTitle = computed(() => !props.readOnly);
const canEditLayout = computed(() => props.layoutEditable ?? !props.readOnly);
const hasLayout = computed(() => props.modelValue.block_layout != null);
const hasCompletedRide = computed(() => props.completedStats != null);
const showExpandable = computed(
  () => hasLayout.value || props.completedTrack != null || props.trackLoading
);
const editingTitle = computed(() => editing.value && canEditTitle.value);
const editingLayout = computed(() => editing.value && canEditLayout.value);
const editingEstimates = computed(() => editingLayout.value && !hasCompletedRide.value);
const completedTrackDuration = computed(() =>
  Math.max(
    0,
    ...(props.completedTrack?.points
      .map((point) => point.t)
      .filter((value): value is number => value != null && Number.isFinite(value)) ?? [])
  )
);

const groupOptions = computed<MenuSelectOption[]>(() =>
  TEMPLATE_GROUPS.map((item) => ({ value: item.value, label: item.label }))
);
const groupLabel = computed(() => templateGroupLabel(props.group) ?? props.group);
const groupColor = computed(() => templateGroupColor(props.group) ?? "var(--color-brand)");
const selectedTemplate = computed(
  () => props.templates.find((template) => template.template_id === props.templateId) ?? null
);
const rideTypeTitle = computed(
  () => selectedTemplate.value?.name.trim() || props.rideType?.trim() || groupLabel.value
);
const showRideTypeGroup = computed(() => rideTypeTitle.value !== groupLabel.value);
const editingRideType = computed(() => editingTitle.value && props.templates.length > 0);

const blockLayout = computed<BlockLayout>(() =>
  normalizeBlockLayout(props.modelValue.block_layout ?? fallbackBlockLayout())
);

const estimate = computed(() => {
  if (!hasLayout.value) {
    return {
      duration_s: props.modelValue.total_duration_s ?? 0,
      intensity_factor: props.intensityFactor ?? 0,
      tss: props.tss ?? 0,
    };
  }
  try {
    return estimateBlockLayout(
      expandBlockLayout(JSON.parse(JSON.stringify(blockLayout.value)) as BlockLayout, {
        ftpWatts: props.ftpWatts,
        mapWatts: props.mapWatts,
        totalDurationS: props.modelValue.total_duration_s,
      })
    );
  } catch {
    return { duration_s: 0, intensity_factor: 0, tss: 0 };
  }
});

const summaryTitle = computed(() => props.modelValue.name?.trim() || "Untitled");
const summaryDuration = computed(() => {
  const seconds = props.modelValue.total_duration_s ?? estimate.value.duration_s;
  return seconds > 0 ? seconds / 3600 : null;
});
const defaultPowerLabel = computed(() =>
  formatPowerTarget(
    blockLayout.value.default_power ?? { basis: "map", value: 0.575 },
    props.ftpWatts,
    props.mapWatts,
    props.perKg,
    props.weightKg
  )
);

function update(patch: Partial<PlannedWorkoutPatch>) {
  emit("update:modelValue", { ...props.modelValue, ...patch });
}

function commitBlockLayout(next: BlockLayout) {
  update({ block_layout: next });
}

function patchDefaultPower(power: PowerTarget) {
  const next = cloneBlockLayout();
  next.duration_behavior = "fill";
  next.default_power = power;
  commitBlockLayout(next);
}

function cloneBlockLayout(): BlockLayout {
  return JSON.parse(JSON.stringify(blockLayout.value)) as BlockLayout;
}

watch(
  () => props.revealBlockLayout,
  async (open, wasOpen) => {
    await nextTick();
    if (open) summaryCard.value?.expand();
    else if (wasOpen) summaryCard.value?.collapse();
  },
  { immediate: true }
);

watch(editing, (value) => emit("update:editing", value), { immediate: true });

watch(
  () => [props.readOnly, props.layoutEditable] as const,
  ([readOnly, layoutEditable]) => {
    if (readOnly && !layoutEditable) editing.value = false;
  }
);

defineExpose({
  expand: () => summaryCard.value?.expand(),
  collapse: () => summaryCard.value?.collapse(),
  setEditing: (value: boolean) => {
    if (canEditTitle.value || canEditLayout.value) editing.value = value;
  },
});
</script>

<template>
  <div class="planned-workout-editor">
    <ExpandableCard
      ref="summaryCard"
      title="Overview"
      icon="fa-solid fa-circle-info"
      aria-label="Workout"
    >
      <template #actions>
        <slot name="actions" />
        <button
          v-if="canEditTitle || canEditLayout"
          type="button"
          class="summary-toggle"
          :aria-label="editing ? 'Done editing' : 'Edit'"
          :title="editing ? 'Done' : 'Edit'"
          @click="editing = !editing"
        >
          <i :class="editing ? 'fa-solid fa-floppy-disk' : 'fa-solid fa-pen'" aria-hidden="true" />
        </button>
      </template>

      <div class="overview-main">
        <div class="notes">
          <div v-if="titleInCard" class="title-section">
            <h3>Title</h3>
            <input
              v-if="editingTitle"
              class="title-input"
              required
              aria-label="Title"
              placeholder="Untitled"
              :value="modelValue.name ?? ''"
              @input="update({ name: ($event.target as HTMLInputElement).value })"
            />
            <p v-else class="title-value">{{ summaryTitle }}</p>
          </div>
          <div class="ride-type">
            <h3>Ride type</h3>
            <TemplateSessionSelect
              v-if="editingRideType"
              :templates="templates"
              :selected-id="templateId"
              :ftp-watts="ftpWatts"
              :map-watts="mapWatts"
              :per-kg="perKg"
              :weight-kg="weightKg"
              option-detail="profile"
              @update:selected-id="emit('update:templateId', $event)"
            />
            <p v-else class="type-value">
              <span class="swatch" :style="{ background: groupColor }" aria-hidden="true" />
              <span>{{ rideTypeTitle }}</span>
              <span v-if="showRideTypeGroup" class="group">{{ groupLabel }}</span>
            </p>
          </div>
          <div class="description prose">
            <h3 class="description-title">Description</h3>
            <MarkdownNote
              v-if="editingTitle || modelValue.notes"
              :model-value="modelValue.notes ?? ''"
              :editing="editingTitle"
              placeholder="What should the athlete know about this session?"
              aria-label="Description"
              @update:model-value="update({ notes: $event.trim() ? $event : null })"
            />
            <p v-else class="description-empty">No description</p>
          </div>
          <div v-if="coachComments" class="prose">
            <h3 class="description-title">Coach comments</h3>
            <MarkdownNote :model-value="coachComments" />
          </div>
        </div>

        <RideOverviewStats
          v-if="completedStats"
          :stats="completedStats"
          :per-kg="completedPerKg"
          :weight-kg="completedWeightKg"
        />
        <div v-else class="overview-stats" aria-label="Workout summary">
          <div v-if="!editingEstimates" class="summary-stats">
            <div>
              <span class="caption">
                <i class="fa-solid fa-clock" aria-hidden="true" />
                Time
              </span>
              <strong>{{ fmtDuration(summaryDuration) }}</strong>
            </div>
            <div>
              <span class="caption">
                <i class="fa-solid fa-route" aria-hidden="true" />
                Distance
              </span>
              <strong>{{ fmtKm(modelValue.distance_m) }}</strong>
            </div>
            <div>
              <span class="caption">
                <i class="fa-solid fa-bolt" aria-hidden="true" />
                TSS
                <MetricHint metric="tss" />
              </span>
              <strong>{{ fmtNumber(estimate.tss) }}</strong>
            </div>
            <div>
              <span class="caption">
                <i class="fa-solid fa-gauge-high" aria-hidden="true" />
                IF
                <MetricHint metric="if" />
              </span>
              <strong>{{ fmtNumber(estimate.intensity_factor, 2) }}</strong>
            </div>
            <div>
              <span class="caption">
                <i class="fa-solid fa-layer-group" aria-hidden="true" />
                Group
              </span>
              <strong>{{ groupLabel }}</strong>
            </div>
            <div>
              <span class="caption">
                <i class="fa-solid fa-bolt" aria-hidden="true" />
                Default power
              </span>
              <strong>{{ defaultPowerLabel }}</strong>
            </div>
          </div>

          <div v-else class="summary-fields">
            <label>
              <span class="caption">
                <i class="fa-solid fa-clock" aria-hidden="true" />
                Time
              </span>
              <DurationInput
                aria-label="Total time"
                :min="60"
                :model-value="modelValue.total_duration_s ?? null"
                @update:model-value="
                  (value) => update({ total_duration_s: value == null ? undefined : value })
                "
              />
            </label>
            <label>
              <span class="caption">
                <i class="fa-solid fa-route" aria-hidden="true" />
                Distance
              </span>
              <span class="input-unit">
                <NumericInput
                  aria-label="Distance in kilometres"
                  :min="0"
                  :max="MAX_DISTANCE_KM"
                  size="7"
                  :model-value="modelValue.distance_m != null ? modelValue.distance_m / 1000 : null"
                  @update:model-value="
                    (value) => update({ distance_m: value == null ? undefined : value * 1000 })
                  "
                />
                km
              </span>
            </label>
            <div class="metric">
              <span class="caption">
                <i class="fa-solid fa-bolt" aria-hidden="true" />
                TSS
                <MetricHint metric="tss" />
              </span>
              <strong>{{ fmtNumber(estimate.tss) }}</strong>
            </div>
            <div class="metric">
              <span class="caption">
                <i class="fa-solid fa-gauge-high" aria-hidden="true" />
                IF
                <MetricHint metric="if" />
              </span>
              <strong>{{ fmtNumber(estimate.intensity_factor, 2) }}</strong>
            </div>
            <div v-if="groupEditable" class="field">
              <span class="caption">
                <i class="fa-solid fa-layer-group" aria-hidden="true" />
                Group
              </span>
              <MenuSelect
                :model-value="group"
                :options="groupOptions"
                :aria-label="`Group: ${groupLabel}`"
                align="left"
                @update:model-value="emit('update:group', $event as TemplateGroup)"
              />
            </div>
            <div v-else class="metric">
              <span class="caption">
                <i class="fa-solid fa-layer-group" aria-hidden="true" />
                Group
              </span>
              <strong>{{ groupLabel }}</strong>
            </div>
            <div class="field">
              <span class="caption">
                <i class="fa-solid fa-bolt" aria-hidden="true" />
                Default power
              </span>
              <PowerTargetFields
                :model-value="blockLayout.default_power ?? { basis: 'map', value: 0.575 }"
                :per-kg="perKg"
                :weight-kg="weightKg"
                basis-aria-label="Default power basis"
                value-aria-label="Default power value"
                @update:model-value="patchDefaultPower"
              />
            </div>
          </div>
        </div>
      </div>

      <template v-if="showExpandable" #expandableContent>
        <div class="overview-details">
          <section v-if="hasCompletedRide" id="block-overview-map" class="overview-section">
            <h2>Map</h2>
            <div class="map-block">
              <RouteMap
                v-if="completedTrack?.has_gps"
                :points="completedTrack.points"
                :bounds="completedTrack.bounds"
                :cursor-point="hoverPoint"
              />
              <p v-else-if="trackLoading" class="map-state">Loading map…</p>
              <p v-else class="map-state">No GPS data for this activity.</p>
            </div>
          </section>
          <section v-if="hasLayout" id="block-overview-layout" class="overview-section">
            <BlockLayoutEditor
              :model-value="blockLayout"
              :group="group"
              :ftp-watts="ftpWatts"
              :map-watts="mapWatts"
              :per-kg="perKg"
              :weight-kg="weightKg"
              :editable="canEditLayout"
              :editing-metrics="editingLayout"
              :measurement-points="completedTrack?.points ?? []"
              :measurement-metrics="completedTrack?.available_metrics ?? []"
              :measurement-duration="completedTrackDuration"
              @update:model-value="commitBlockLayout"
            >
              <template #actions>
                <button
                  v-if="editingLayout && layoutOverridden"
                  type="button"
                  class="reset-layout"
                  @click="emit('reset-layout')"
                >
                  Reset to session layout
                </button>
              </template>
            </BlockLayoutEditor>
          </section>
        </div>
      </template>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.planned-workout-editor {
  min-width: 0;
}

.planned-workout-editor :deep(.title-text) {
  flex: 1;
}

.overview-main {
  display: grid;
  align-items: stretch;
  gap: var(--numbers-16) var(--numbers-20);
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}

.notes {
  display: flex;
  min-height: 100%;
  flex-direction: column;
  gap: var(--numbers-11);
}

.title-section,
.ride-type,
.prose {
  display: flex;
  min-height: 0;
  flex-direction: column;
  padding: var(--numbers-12) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
  gap: var(--numbers-8);
}

.prose {
  flex: 1 1 auto;
}

.notes h3,
.description-title {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-lg);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.title-value,
.type-value {
  display: flex;
  min-width: 0;
  align-items: center;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body-compact);
  gap: var(--numbers-8);
}

.swatch {
  display: inline-block;
  width: var(--numbers-8);
  height: var(--numbers-8);
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--content-muted);
}

.group {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.ride-type :deep(.picker-list) {
  min-width: 0;
}

.overview-stats {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--numbers-10);
}

.overview-stats > * {
  width: 100%;
}

.summary-toggle,
.icon-action {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
}

.icon-action:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.summary-toggle:hover,
.icon-action:hover:not(:disabled) {
  color: var(--color-brand);
}

.icon-action.danger:hover:not(:disabled) {
  color: var(--content-negative);
}

.summary-stats {
  display: grid;
  gap: var(--numbers-12);
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.summary-stats div {
  display: grid;
  min-width: 0;
  gap: var(--numbers-4);
}

.caption {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-6);
}

.summary-stats strong,
.summary-fields strong {
  overflow: hidden;
  min-width: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-fields {
  display: grid;
  gap: var(--numbers-12);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

/* Cells holding a control are taller than the ones holding plain text. Without
 * this the shorter cells stretch their rows, dragging their caption and value
 * out of line with the rest of the row. */
.summary-fields > * {
  align-content: start;
}

.description-empty {
  margin: 0;
  color: var(--content-muted);
}

label,
.metric,
.field {
  display: grid;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-4);
}

.summary-fields :deep(.menu-select) {
  min-width: 0;
}

/* Only a select that owns the whole cell stretches. The power target keeps its
 * value input and basis select side by side at their natural widths. */
.field > :deep(.menu-select .trigger) {
  width: 100%;
  max-width: none;
  font-size: inherit;
}

input,
select,
button,
:deep(input) {
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

input,
select,
:deep(input) {
  min-width: 0;
  padding: var(--input-padding-y) var(--input-padding-x);
}

input.title-input {
  width: 100%;
  min-width: 0;
}

input.title-input::placeholder {
  color: var(--content-muted);
  opacity: 1;
}

button {
  padding: var(--numbers-6) var(--numbers-10);
  cursor: pointer;
}

.input-unit {
  display: inline-grid;
  align-items: center;
  color: var(--content-tertiary);
  gap: var(--numbers-6);
  grid-template-columns: auto auto;
  justify-self: start;
}

.block-layout {
  display: grid;
  gap: var(--numbers-12);
}

.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.section-heading h3 {
  margin: 0;
  font-size: var(--text-size-section-title);
}

.repeat-steps {
  display: grid;
  gap: var(--numbers-10);
}

.repeat-count {
  display: flex;
  align-items: center;
  color: var(--content-tertiary);
  gap: var(--numbers-6);
}

.repeat-count :deep(input) {
  width: var(--numbers-56);
}

.overview-details {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-22);
}

.overview-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.overview-section h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.reset-layout {
  padding: var(--numbers-4) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  white-space: nowrap;
}

.reset-layout:hover {
  border-color: var(--color-brand);
  color: var(--color-brand);
}

.map-block {
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-md);
}

.map-block :deep(.route-map) {
  height: 100%;
  min-height: 360px;
  border: none;
  border-radius: 0;
}

.map-state {
  display: flex;
  height: 100%;
  min-height: 240px;
  align-items: center;
  justify-content: center;
  margin: 0;
  background: var(--background-tertiary);
  color: var(--content-tertiary);
}

.add-option {
  display: flex;
  width: 100%;
  min-height: var(--numbers-44);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-11);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-8);
  text-align: left;
  white-space: nowrap;
}

.add-option:hover {
  background: var(--background-hover);
  color: var(--color-brand);
}

@media (width <= 760px) {
  .overview-main {
    grid-template-columns: 1fr;
  }

  .summary-stats,
  .summary-fields {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
