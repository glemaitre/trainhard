<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import type {
  PlannedWorkoutPatch,
  BlockLayoutNode,
  BlockLayoutStep,
  PowerTarget,
  TemplateGroup,
  BlockLayout,
  WorkoutTemplate,
} from "../lib/api";
import { fmtDuration, fmtKm, fmtNumber } from "../lib/format";
import {
  MAX_DISTANCE_KM,
  blockLayoutShade,
  estimateBlockLayout,
  expandBlockLayout,
  fallbackBlockLayout,
  flattenBlockLayout,
  formatPowerTarget,
  normalizeBlockLayout,
  powerTargetLabel,
  stepDurationS,
  stepPctFtp,
  timeStep,
} from "../lib/blockLayout";
import { TEMPLATE_GROUPS, templateGroupColor, templateGroupLabel } from "../lib/templateGroups";
import ConfirmDialog from "./ConfirmDialog.vue";
import DropdownMenu from "./DropdownMenu.vue";
import DurationInput from "./DurationInput.vue";
import ExpandableCard from "./ExpandableCard.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import NumericInput from "./NumericInput.vue";
import BlockLayoutStepCard from "./BlockLayoutStepCard.vue";
import MarkdownNote from "./MarkdownNote.vue";
import MetricHint from "./MetricHint.vue";
import PowerTargetFields from "./PowerTargetFields.vue";
import TemplateSessionSelect from "./TemplateSessionSelect.vue";

const props = withDefaults(
  defineProps<{
    modelValue: PlannedWorkoutPatch;
    group: TemplateGroup;
    groupEditable?: boolean;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    tss?: number | null;
    intensityFactor?: number | null;
    revealBlockLayout?: boolean;
    startEditing?: boolean;
    readOnly?: boolean;
    layoutEditable?: boolean;
    rideType?: string | null;
    /** Hosts with a heading of their own edit the title there instead. */
    titleInCard?: boolean;
    templates?: WorkoutTemplate[];
    templateId?: string | null;
  }>(),
  {
    groupEditable: true,
    revealBlockLayout: false,
    startEditing: false,
    readOnly: false,
    layoutEditable: true,
    rideType: null,
    titleInCard: true,
    templates: () => [],
    templateId: null,
  }
);
const emit = defineEmits<{
  "update:modelValue": [value: PlannedWorkoutPatch];
  "update:group": [value: TemplateGroup];
  "update:editing": [value: boolean];
  "update:templateId": [value: string | null];
}>();

const editing = ref(props.startEditing && !props.readOnly);
const editingRepeat = ref<number | null>(null);
const pendingRepeatRemove = ref<number | null>(null);
const summaryCard = ref<{ expand: () => void; collapse: () => void } | null>(null);

const canEditTitle = computed(() => !props.readOnly);
const canEditLayout = computed(() => !props.readOnly && props.layoutEditable);
const editingTitle = computed(() => editing.value && canEditTitle.value);
const editingMetrics = computed(() => editing.value && canEditLayout.value);
const hasLayout = computed(() => props.modelValue.block_layout != null);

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
    props.mapWatts
  )
);

/**
 * Vertical profile of one top-level block, the horizontal session sparkline
 * turned on its side: repeats are unrolled the same way, so a 4× block shows its
 * pattern four times. Segment height tracks duration, shade tracks intensity.
 */
function powerSegments(node: BlockLayoutNode) {
  return flattenBlockLayout([node]).map((step) => {
    const pct = stepPctFtp(step, props.ftpWatts, props.mapWatts);
    const grow = Math.max(1, stepDurationS(step));
    const title = powerTargetLabel(step.power);
    if (pct == null) return { title, class: { free: true }, style: { flexGrow: grow } };
    return {
      title,
      class: { free: false },
      style: {
        flexGrow: grow,
        background: groupColor.value,
        opacity: blockLayoutShade(pct),
      },
    };
  });
}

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

function patchStep(nodeIndex: number, childIndex: number | null, patch: Partial<BlockLayoutStep>) {
  const next = cloneBlockLayout();
  const node = next.nodes[nodeIndex];
  if (!node) return;
  if (childIndex == null && node.type === "step") {
    next.nodes[nodeIndex] = { ...node, ...patch };
  } else if (childIndex != null && node.type === "repeat") {
    const child = node.nodes[childIndex];
    if (child?.type === "step") node.nodes[childIndex] = { ...child, ...patch };
  }
  commitBlockLayout(next);
}

function updateRepeatCount(nodeIndex: number, count: number) {
  const next = cloneBlockLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "repeat") return;
  node.count = Math.max(1, count);
  commitBlockLayout(next);
}

function removeNode(nodeIndex: number) {
  const next = cloneBlockLayout();
  next.nodes.splice(nodeIndex, 1);
  editingRepeat.value = null;
  commitBlockLayout(next);
}

function confirmRemoveRepeat() {
  const index = pendingRepeatRemove.value;
  pendingRepeatRemove.value = null;
  if (index == null) return;
  removeNode(index);
}

function addStep() {
  const next = cloneBlockLayout();
  next.nodes.push(timeStep(300, "ftp", 0.65));
  commitBlockLayout(next);
}

function addRepeat() {
  const next = cloneBlockLayout();
  next.nodes.push({
    type: "repeat",
    count: 4,
    nodes: [timeStep(300, "ftp", 0.98), timeStep(180, "ftp", 0.65)],
  });
  commitBlockLayout(next);
}

function convertToRepeat(nodeIndex: number) {
  const next = cloneBlockLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "step") return;
  next.nodes[nodeIndex] = {
    type: "repeat",
    count: 4,
    nodes: [node, timeStep(180, "ftp", 0.65)],
  };
  commitBlockLayout(next);
}

function convertToStep(nodeIndex: number) {
  const next = cloneBlockLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "repeat") return;
  const first = node.nodes[0];
  if (first?.type !== "step") return;
  next.nodes[nodeIndex] = first;
  editingRepeat.value = null;
  commitBlockLayout(next);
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
    if (readOnly) editing.value = false;
    if (readOnly || !layoutEditable) editingRepeat.value = null;
  }
);

defineExpose({
  expand: () => summaryCard.value?.expand(),
  collapse: () => summaryCard.value?.collapse(),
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
          v-if="canEditTitle"
          type="button"
          class="summary-toggle"
          :aria-label="editing ? 'Done editing' : 'Edit'"
          :title="editing ? 'Done' : 'Edit'"
          @click="editing = !editing"
        >
          <i :class="editing ? 'fa-solid fa-check' : 'fa-solid fa-pen'" aria-hidden="true" />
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
        </div>

        <div class="overview-stats" aria-label="Workout summary">
          <div v-if="!editingMetrics" class="summary-stats">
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
                basis-aria-label="Default power basis"
                value-aria-label="Default power value"
                @update:model-value="patchDefaultPower"
              />
            </div>
          </div>
        </div>
      </div>

      <template v-if="hasLayout" #expandableContent>
        <section class="block-layout">
          <div class="section-heading">
            <h3>Block layout</h3>
            <DropdownMenu v-if="canEditLayout" align="right" :scrollable="false">
              <template #trigger="{ open, toggle, triggerAttrs }">
                <button
                  v-bind="triggerAttrs"
                  type="button"
                  class="icon-action"
                  :class="{ open }"
                  aria-label="Add block"
                  title="Add block"
                  @click="toggle"
                >
                  <i class="fa-solid fa-plus" aria-hidden="true" />
                </button>
              </template>
              <template #default="{ close }">
                <button
                  type="button"
                  class="add-option"
                  role="menuitem"
                  @click="
                    () => {
                      close();
                      addStep();
                    }
                  "
                >
                  <i class="fa-solid fa-bolt" aria-hidden="true" />
                  Single block
                </button>
                <button
                  type="button"
                  class="add-option"
                  role="menuitem"
                  @click="
                    () => {
                      close();
                      addRepeat();
                    }
                  "
                >
                  <i class="fa-solid fa-repeat" aria-hidden="true" />
                  Repeated block
                </button>
              </template>
            </DropdownMenu>
          </div>

          <div class="timeline">
            <template v-for="(node, nodeIndex) in blockLayout.nodes" :key="nodeIndex">
              <span class="power-profile" aria-hidden="true">
                <span
                  v-for="(segment, segmentIndex) in powerSegments(node)"
                  :key="segmentIndex"
                  class="power-bar"
                  :class="segment.class"
                  :style="segment.style"
                  :title="segment.title"
                />
              </span>

              <ExpandableCard
                v-if="node.type === 'repeat'"
                class="repeat-card"
                title="Repeated block"
                icon="fa-solid fa-repeat"
                :is-expandable="false"
                aria-label="Repeated block"
              >
                <template #actions>
                  <label v-if="editingMetrics || editingRepeat === nodeIndex" class="repeat-count">
                    <NumericInput
                      aria-label="Repeat count"
                      integer
                      :min="1"
                      :model-value="node.count"
                      @update:model-value="
                        (value) => value != null && updateRepeatCount(nodeIndex, value)
                      "
                    />
                    times
                  </label>
                  <span v-else class="repeat-count">{{ node.count }} times</span>
                  <button
                    v-if="canEditLayout && editingRepeat === nodeIndex && !editingMetrics"
                    type="button"
                    class="icon-action"
                    aria-label="Done editing repeated block"
                    title="Done"
                    @click="editingRepeat = null"
                  >
                    <i class="fa-solid fa-check" aria-hidden="true" />
                  </button>
                  <button
                    v-else-if="canEditLayout && !editingMetrics"
                    type="button"
                    class="icon-action"
                    aria-label="Edit repeated block"
                    title="Edit"
                    @click="editingRepeat = nodeIndex"
                  >
                    <i class="fa-solid fa-pen" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canEditLayout"
                    type="button"
                    class="icon-action"
                    aria-label="Convert repeated block to single block"
                    title="Convert to single block"
                    @click="convertToStep(nodeIndex)"
                  >
                    <i class="fa-solid fa-repeat" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canEditLayout"
                    type="button"
                    class="icon-action danger"
                    aria-label="Remove repeated block"
                    title="Remove"
                    @click="
                      () => {
                        pendingRepeatRemove = nodeIndex;
                      }
                    "
                  >
                    <i class="fa-solid fa-trash" aria-hidden="true" />
                  </button>
                </template>

                <div class="repeat-steps">
                  <template v-for="(step, childIndex) in node.nodes" :key="childIndex">
                    <BlockLayoutStepCard
                      v-if="step.type === 'step'"
                      :step="step"
                      :ftp-watts="ftpWatts"
                      :map-watts="mapWatts"
                      :editing="editingMetrics || editingRepeat === nodeIndex || null"
                      hide-actions
                      @patch="patchStep(nodeIndex, childIndex, $event)"
                    />
                  </template>
                </div>
              </ExpandableCard>

              <BlockLayoutStepCard
                v-else
                :step="node"
                :ftp-watts="ftpWatts"
                :map-watts="mapWatts"
                :editing="canEditLayout && editingMetrics ? true : null"
                :hide-actions="!canEditLayout"
                :convertible="canEditLayout"
                @patch="patchStep(nodeIndex, null, $event)"
                @remove="removeNode(nodeIndex)"
                @convert="convertToRepeat(nodeIndex)"
              />
            </template>
          </div>
        </section>
      </template>
    </ExpandableCard>
    <ConfirmDialog
      :open="pendingRepeatRemove != null"
      title="Remove repeated block"
      message="Are you sure you want to remove this repeated block?"
      confirm-text="Remove"
      @cancel="pendingRepeatRemove = null"
      @confirm="confirmRemoveRepeat"
    />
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

/* The profile cell shares a grid row with its card, so the browser stretches it
 * to exactly the card's height without measuring anything. Rows sit flush so the
 * column reads as one unbroken bar, and the cards carry the spacing themselves,
 * half of it each side of a row boundary. */
.timeline {
  display: grid;
  column-gap: var(--numbers-10);
  grid-template-columns: var(--numbers-10) 1fr;
}

.timeline > :not(.power-profile) {
  margin-block: calc(var(--numbers-10) / 2);
}

.repeat-steps {
  display: grid;
  gap: var(--numbers-10);
}

.power-profile {
  display: flex;
  overflow: hidden;
  flex-direction: column;
}

.power-profile:first-child {
  border-top-left-radius: var(--radius-sm);
  border-top-right-radius: var(--radius-sm);
}

.power-profile:nth-last-child(2) {
  border-bottom-left-radius: var(--radius-sm);
  border-bottom-right-radius: var(--radius-sm);
}

.power-bar {
  min-height: var(--numbers-1);
  flex-basis: 0;
}

.power-bar.free {
  background: repeating-linear-gradient(
    -45deg,
    var(--background-tertiary),
    var(--background-tertiary) var(--numbers-4),
    var(--border-secondary) var(--numbers-4),
    var(--border-secondary) var(--numbers-8)
  );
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
