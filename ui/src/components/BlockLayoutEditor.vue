<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useSlots, watch } from "vue";
import type { BlockLayout, BlockLayoutStep, TemplateGroup, TrackPoint } from "../lib/api";
import { movedLayoutIndex, moveLayoutNode, timeStep } from "../lib/blockLayout";
import { metricWindowStats } from "../lib/metricWindowStats";
import BlockLayoutStepCard from "./BlockLayoutStepCard.vue";
import BlockLayoutTimeline from "./BlockLayoutTimeline.vue";
import ConfirmDialog from "./ConfirmDialog.vue";
import DropdownMenu from "./DropdownMenu.vue";
import ExpandableCard from "./ExpandableCard.vue";
import NumericInput from "./NumericInput.vue";

const props = withDefaults(
  defineProps<{
    modelValue: BlockLayout;
    group?: TemplateGroup | null;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    /** Blocks can be added, removed, converted and their repeats retimed. */
    editable?: boolean;
    /** Every block exposes its duration, power and cadence fields at once. */
    editingMetrics?: boolean;
    /** Null lets a host that already has a heading of its own drop this one. */
    title?: string | null;
    measurementPoints?: TrackPoint[];
    measurementMetrics?: string[];
    measurementDuration?: number;
  }>(),
  {
    group: null,
    ftpWatts: null,
    mapWatts: null,
    perKg: false,
    weightKg: null,
    editable: false,
    editingMetrics: false,
    title: "Block layout",
    measurementPoints: () => [],
    measurementMetrics: () => [],
    measurementDuration: 0,
  }
);
const emit = defineEmits<{ "update:modelValue": [value: BlockLayout] }>();

const slots = useSlots();
const editingRepeat = ref<number | null>(null);
const editingNewIndex = ref<number | null>(null);
const pendingRepeatRemove = ref<number | null>(null);
const listRoot = ref<HTMLElement | null>(null);

type DragList = { kind: "root" } | { kind: "repeat"; nodeIndex: number };
const drag = ref<{
  list: DragList;
  from: number;
  insertAt: number;
  target: HTMLElement;
} | null>(null);

const editingAll = computed(() => props.editable && props.editingMetrics);
const showHeading = computed(() => props.title != null || Boolean(slots.actions));
/** A completed ride offers its measurements whenever blocks can be added, so
 * the option is there outside the pen just like the other kinds of block. */
const canAddFromMeasurement = computed(
  () =>
    props.editable &&
    props.measurementMetrics.includes("power") &&
    props.measurementPoints.some((point) => point.t != null && point.power != null)
);

function isNewNode(nodeIndex: number) {
  return editingNewIndex.value === nodeIndex;
}

function beginEditingNew(index: number) {
  if (editingAll.value) {
    editingNewIndex.value = null;
    return;
  }
  editingNewIndex.value = index;
}

function finishEditingNew() {
  editingNewIndex.value = null;
  editingRepeat.value = null;
}

function cloneLayout(): BlockLayout {
  return JSON.parse(JSON.stringify(props.modelValue)) as BlockLayout;
}

function commit(next: BlockLayout) {
  emit("update:modelValue", next);
}

function patchStep(nodeIndex: number, childIndex: number | null, patch: Partial<BlockLayoutStep>) {
  const next = cloneLayout();
  const node = next.nodes[nodeIndex];
  if (!node) return;
  if (childIndex == null && node.type === "step") {
    next.nodes[nodeIndex] = { ...node, ...patch };
  } else if (childIndex != null && node.type === "repeat") {
    const child = node.nodes[childIndex];
    if (child?.type === "step") node.nodes[childIndex] = { ...child, ...patch };
  }
  commit(next);
}

function updateRepeatCount(nodeIndex: number, count: number) {
  const next = cloneLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "repeat") return;
  node.count = Math.max(1, count);
  commit(next);
}

function removeNode(nodeIndex: number) {
  const next = cloneLayout();
  next.nodes.splice(nodeIndex, 1);
  if (editingRepeat.value === nodeIndex) editingRepeat.value = null;
  else if (editingRepeat.value != null && editingRepeat.value > nodeIndex) editingRepeat.value -= 1;
  if (editingNewIndex.value === nodeIndex) editingNewIndex.value = null;
  else if (editingNewIndex.value != null && editingNewIndex.value > nodeIndex) {
    editingNewIndex.value -= 1;
  }
  commit(next);
}

function confirmRemoveRepeat() {
  const index = pendingRepeatRemove.value;
  pendingRepeatRemove.value = null;
  if (index == null) return;
  removeNode(index);
}

function addStep() {
  const next = cloneLayout();
  next.nodes.push(timeStep(300, "ftp", 0.65));
  const index = next.nodes.length - 1;
  beginEditingNew(index);
  editingRepeat.value = null;
  commit(next);
}

function addRepeat() {
  const next = cloneLayout();
  next.nodes.push({
    type: "repeat",
    count: 4,
    nodes: [timeStep(300, "ftp", 0.98), timeStep(180, "ftp", 0.65)],
  });
  const index = next.nodes.length - 1;
  beginEditingNew(index);
  if (!editingAll.value) editingRepeat.value = index;
  commit(next);
}

function addFromMeasurement() {
  const xs = props.measurementPoints
    .map((point) => point.t)
    .filter((value): value is number => value != null && Number.isFinite(value));
  if (!xs.length) return;
  const start = Math.max(0, Math.min(...xs));
  const end = props.measurementDuration || Math.max(...xs);
  if (end <= start) return;
  const ys = props.measurementPoints.map((point) => point.power);
  const pointXs = props.measurementPoints.map((point) => point.t ?? 0);
  const mean = metricWindowStats(pointXs, ys, { start, end }).mean;
  if (mean == null) return;
  const next = cloneLayout();
  next.nodes.push(
    timeStep(Math.round(end - start), "watts", Math.round(mean), {
      measurement_interval: { start_t: start, end_t: end },
    })
  );
  beginEditingNew(next.nodes.length - 1);
  editingRepeat.value = null;
  commit(next);
}

function convertToRepeat(nodeIndex: number) {
  const next = cloneLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "step") return;
  next.nodes[nodeIndex] = {
    type: "repeat",
    count: 4,
    nodes: [node, timeStep(180, "ftp", 0.65)],
  };
  if (isNewNode(nodeIndex) && !editingAll.value) editingRepeat.value = nodeIndex;
  commit(next);
}

function convertToStep(nodeIndex: number) {
  const next = cloneLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "repeat") return;
  const first = node.nodes[0];
  if (first?.type !== "step") return;
  next.nodes[nodeIndex] = first;
  if (editingRepeat.value === nodeIndex) editingRepeat.value = null;
  commit(next);
}

function listKey(list: DragList): string {
  return list.kind === "root" ? "root" : `repeat-${list.nodeIndex}`;
}

function listElements(list: DragList): HTMLElement[] {
  const root = listRoot.value;
  if (!root) return [];
  return [...root.querySelectorAll<HTMLElement>(`[data-reorder-list="${listKey(list)}"]`)].sort(
    (a, b) => Number(a.dataset.reorderIndex) - Number(b.dataset.reorderIndex)
  );
}

function insertAtFromY(clientY: number, list: DragList): number {
  const els = listElements(list);
  for (let i = 0; i < els.length; i++) {
    const rect = els[i].getBoundingClientRect();
    if (clientY < rect.top + rect.height / 2) return i;
  }
  return els.length;
}

function sameList(list: DragList, other: DragList): boolean {
  if (list.kind === "root") return other.kind === "root";
  return other.kind === "repeat" && list.nodeIndex === other.nodeIndex;
}

function isLifting(list: DragList, index: number): boolean {
  return drag.value != null && sameList(drag.value.list, list) && drag.value.from === index;
}

function showDropLine(list: DragList, index: number): boolean {
  return drag.value != null && sameList(drag.value.list, list) && drag.value.insertAt === index;
}

function commitMove(list: DragList, from: number, to: number) {
  const next = cloneLayout();
  if (list.kind === "root") {
    const length = next.nodes.length;
    const moved = moveLayoutNode(next.nodes, from, to);
    if (moved === next.nodes) return;
    next.nodes = moved;
    if (editingNewIndex.value != null) {
      editingNewIndex.value = movedLayoutIndex(editingNewIndex.value, from, to, length);
    }
    if (editingRepeat.value != null) {
      editingRepeat.value = movedLayoutIndex(editingRepeat.value, from, to, length);
    }
    commit(next);
    return;
  }
  const node = next.nodes[list.nodeIndex];
  if (node?.type !== "repeat") return;
  const moved = moveLayoutNode(node.nodes, from, to);
  if (moved === node.nodes) return;
  node.nodes = moved;
  commit(next);
}

function onGripKey(list: DragList, from: number, direction: -1 | 1) {
  commitMove(list, from, direction < 0 ? from - 1 : from + 2);
}

function onDragMove(event: PointerEvent) {
  if (!drag.value) return;
  drag.value = { ...drag.value, insertAt: insertAtFromY(event.clientY, drag.value.list) };
}

function detachDrag() {
  const current = drag.value;
  if (!current) return null;
  current.target.removeEventListener("pointermove", onDragMove);
  current.target.removeEventListener("pointerup", endDrag);
  current.target.removeEventListener("pointercancel", cancelDrag);
  drag.value = null;
  return current;
}

function cancelDrag() {
  detachDrag();
}

function endDrag() {
  const current = detachDrag();
  if (current) commitMove(current.list, current.from, current.insertAt);
}

function startDrag(list: DragList, from: number, event: PointerEvent) {
  if (event.button !== 0) return;
  event.preventDefault();
  const target = event.currentTarget as HTMLElement;
  target.setPointerCapture?.(event.pointerId);
  drag.value = { list, from, insertAt: from, target };
  target.addEventListener("pointermove", onDragMove);
  target.addEventListener("pointerup", endDrag);
  target.addEventListener("pointercancel", cancelDrag);
}

function onRootGripKey(nodeIndex: number, event: KeyboardEvent) {
  const direction = event.key === "ArrowUp" ? -1 : event.key === "ArrowDown" ? 1 : 0;
  if (direction === 0) return;
  event.preventDefault();
  onGripKey({ kind: "root" }, nodeIndex, direction);
}

onBeforeUnmount(cancelDrag);

watch(
  () => props.editable,
  (editable) => {
    if (!editable) {
      cancelDrag();
      editingRepeat.value = null;
      editingNewIndex.value = null;
      pendingRepeatRemove.value = null;
    }
  }
);

watch(
  () => props.editingMetrics,
  (editingMetrics) => {
    if (editingMetrics) editingNewIndex.value = null;
  }
);
</script>

<template>
  <section ref="listRoot" class="block-layout">
    <div v-if="showHeading" class="section-heading">
      <h3 v-if="title != null">{{ title }}</h3>
      <div class="heading-actions">
        <slot name="actions" />
      </div>
    </div>

    <BlockLayoutTimeline
      :block-layout="modelValue"
      :group="group"
      :ftp-watts="ftpWatts"
      :map-watts="mapWatts"
      :per-kg="perKg"
      :weight-kg="weightKg"
      :show-trailer="editable"
    >
      <template #node="{ node, index: nodeIndex }">
        <div
          class="reorder-item"
          data-reorder-list="root"
          :data-reorder-index="nodeIndex"
          :class="{ lifting: isLifting({ kind: 'root' }, nodeIndex) }"
        >
          <div
            v-if="showDropLine({ kind: 'root' }, nodeIndex)"
            class="drop-line before"
            aria-hidden="true"
          />
          <ExpandableCard
            v-if="node.type === 'repeat'"
            class="repeat-card"
            title="Repeated block"
            icon="fa-solid fa-repeat"
            :is-expandable="false"
            aria-label="Repeated block"
          >
            <template #actions>
              <label v-if="editingAll || editingRepeat === nodeIndex" class="repeat-count">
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
                v-if="
                  editable && isNewNode(nodeIndex) && editingRepeat === nodeIndex && !editingAll
                "
                type="button"
                class="icon-action"
                aria-label="Save repeated block"
                title="Save"
                @click="finishEditingNew"
              >
                <i class="fa-solid fa-floppy-disk" aria-hidden="true" />
              </button>
              <button
                v-else-if="editable && editingRepeat === nodeIndex && !editingAll"
                type="button"
                class="icon-action"
                aria-label="Done editing repeated block"
                title="Done"
                @click="editingRepeat = null"
              >
                <i class="fa-solid fa-floppy-disk" aria-hidden="true" />
              </button>
              <button
                v-else-if="editable && !editingAll"
                type="button"
                class="icon-action"
                aria-label="Edit repeated block"
                title="Edit"
                @click="editingRepeat = nodeIndex"
              >
                <i class="fa-solid fa-pen" aria-hidden="true" />
              </button>
              <button
                v-if="editable"
                type="button"
                class="icon-action"
                aria-label="Convert repeated block to single block"
                title="Convert to single block"
                @click="convertToStep(nodeIndex)"
              >
                <i class="fa-solid fa-repeat" aria-hidden="true" />
              </button>
              <button
                v-if="editable"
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
              <button
                v-if="editable"
                type="button"
                class="drag-grip"
                aria-label="Reorder repeated block"
                :aria-grabbed="isLifting({ kind: 'root' }, nodeIndex)"
                title="Drag to reorder"
                @pointerdown="startDrag({ kind: 'root' }, nodeIndex, $event)"
                @keydown="onRootGripKey(nodeIndex, $event)"
              >
                <i class="fa-solid fa-grip-vertical" aria-hidden="true" />
              </button>
            </template>

            <div class="repeat-steps">
              <template v-for="(step, childIndex) in node.nodes" :key="childIndex">
                <div
                  v-if="step.type === 'step'"
                  class="reorder-item"
                  :data-reorder-list="`repeat-${nodeIndex}`"
                  :data-reorder-index="childIndex"
                  :class="{
                    lifting: isLifting({ kind: 'repeat', nodeIndex }, childIndex),
                  }"
                >
                  <div
                    v-if="showDropLine({ kind: 'repeat', nodeIndex }, childIndex)"
                    class="drop-line before"
                    aria-hidden="true"
                  />
                  <BlockLayoutStepCard
                    :step="step"
                    :ftp-watts="ftpWatts"
                    :map-watts="mapWatts"
                    :per-kg="perKg"
                    :weight-kg="weightKg"
                    :editing="editingAll || editingRepeat === nodeIndex || null"
                    hide-actions
                    :reorderable="editable"
                    :reordering="isLifting({ kind: 'repeat', nodeIndex }, childIndex)"
                    :measurement-points="measurementPoints"
                    :measurement-metrics="measurementMetrics"
                    :measurement-duration="measurementDuration"
                    @patch="patchStep(nodeIndex, childIndex, $event)"
                    @reorderstart="startDrag({ kind: 'repeat', nodeIndex }, childIndex, $event)"
                    @reorderstep="onGripKey({ kind: 'repeat', nodeIndex }, childIndex, $event)"
                  />
                  <div
                    v-if="
                      childIndex === node.nodes.length - 1 &&
                      showDropLine({ kind: 'repeat', nodeIndex }, node.nodes.length)
                    "
                    class="drop-line after"
                    aria-hidden="true"
                  />
                </div>
              </template>
            </div>
          </ExpandableCard>

          <BlockLayoutStepCard
            v-else
            :step="node"
            :ftp-watts="ftpWatts"
            :map-watts="mapWatts"
            :per-kg="perKg"
            :weight-kg="weightKg"
            :editing="editingAll || isNewNode(nodeIndex) ? true : null"
            :confirm-icon="isNewNode(nodeIndex) && !editingAll ? 'floppy-disk' : 'check'"
            :hide-actions="!editable"
            :convertible="editable"
            :reorderable="editable"
            :reordering="isLifting({ kind: 'root' }, nodeIndex)"
            :measurement-points="measurementPoints"
            :measurement-metrics="measurementMetrics"
            :measurement-duration="measurementDuration"
            @patch="patchStep(nodeIndex, null, $event)"
            @remove="removeNode(nodeIndex)"
            @convert="convertToRepeat(nodeIndex)"
            @confirm="finishEditingNew"
            @reorderstart="startDrag({ kind: 'root' }, nodeIndex, $event)"
            @reorderstep="onGripKey({ kind: 'root' }, nodeIndex, $event)"
          />
          <div
            v-if="
              nodeIndex === modelValue.nodes.length - 1 &&
              showDropLine({ kind: 'root' }, modelValue.nodes.length)
            "
            class="drop-line after"
            aria-hidden="true"
          />
        </div>
      </template>
      <template v-if="editable" #trailer>
        <DropdownMenu class="add-menu" align="left" :scrollable="false">
          <template #trigger="{ open, toggle, triggerAttrs }">
            <div class="add-card-anchor" :class="{ open }" data-dropdown-anchor>
              <ExpandableCard
                class="add-card"
                title="New block"
                icon="fa-solid fa-plus"
                :is-expandable="false"
              />
              <button
                v-bind="triggerAttrs"
                type="button"
                class="add-card-hit"
                aria-label="Add block"
                title="Add block"
                @click="toggle"
              />
            </div>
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
            <button
              v-if="canAddFromMeasurement"
              type="button"
              class="add-option"
              role="menuitem"
              @click="
                () => {
                  close();
                  addFromMeasurement();
                }
              "
            >
              <i class="fa-solid fa-chart-line" aria-hidden="true" />
              From measurement
            </button>
          </template>
        </DropdownMenu>
      </template>
    </BlockLayoutTimeline>

    <ConfirmDialog
      :open="pendingRepeatRemove != null"
      title="Remove repeated block"
      message="Are you sure you want to remove this repeated block?"
      confirm-text="Remove"
      @cancel="pendingRepeatRemove = null"
      @confirm="confirmRemoveRepeat"
    />
  </section>
</template>

<style scoped>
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

/* Without a title of its own the row holds only the actions, which belong on
 * the right just as they do next to a title. */
.section-heading:not(:has(h3)) {
  justify-content: flex-end;
}

.section-heading h3 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.heading-actions {
  display: flex;
  align-items: center;
  gap: var(--numbers-4);
}

.repeat-steps {
  display: grid;
  gap: var(--numbers-10);
}

.reorder-item {
  position: relative;
}

.reorder-item.lifting :deep(.expandable-card) {
  opacity: 0.4;
}

.drop-line {
  position: absolute;
  z-index: 1;
  right: 0;
  left: 0;
  height: var(--stroke-width-lg);
  border-radius: var(--radius-sm);
  background: var(--color-brand);
  pointer-events: none;
}

.drop-line.before {
  top: 0;
  transform: translateY(-50%);
}

.drop-line.after {
  bottom: 0;
  transform: translateY(50%);
}

.repeat-count {
  display: flex;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-6);
}

.repeat-count :deep(input) {
  width: var(--numbers-56);
}

.drag-grip {
  touch-action: none;
}

.icon-action {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
}

.icon-action:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.icon-action:hover:not(:disabled) {
  color: var(--content-brand);
}

.icon-action.danger:hover:not(:disabled) {
  color: var(--content-negative);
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
  color: var(--content-brand);
}

.add-menu {
  display: block;
  width: 100%;
}

.add-card-anchor {
  position: relative;
}

.add-card-anchor :deep(.expandable-card) {
  border: var(--stroke-width-md) dashed var(--border-secondary);
}

.add-card :deep(.title-icon) {
  background: transparent;
  color: var(--content-tertiary);
}

.add-card :deep(.title-text) {
  color: var(--content-tertiary);
}

.add-card-anchor.open :deep(.expandable-card) {
  border-color: var(--color-brand);
}

.add-card-hit {
  position: absolute;
  z-index: 1;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
  inset: 0;
}
</style>
