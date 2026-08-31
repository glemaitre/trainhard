<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { BlockLayout, BlockLayoutStep, TemplateGroup } from "../lib/api";
import { timeStep } from "../lib/blockLayout";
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
    /** Blocks can be added, removed, converted and their repeats retimed. */
    editable?: boolean;
    /** Every block exposes its duration, power and cadence fields at once. */
    editingMetrics?: boolean;
    /** Null lets a host that already has a heading of its own drop this one. */
    title?: string | null;
  }>(),
  {
    group: null,
    ftpWatts: null,
    mapWatts: null,
    editable: false,
    editingMetrics: false,
    title: "Block layout",
  }
);
const emit = defineEmits<{ "update:modelValue": [value: BlockLayout] }>();

const editingRepeat = ref<number | null>(null);
const pendingRepeatRemove = ref<number | null>(null);

const editingAll = computed(() => props.editable && props.editingMetrics);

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
  editingRepeat.value = null;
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
  commit(next);
}

function addRepeat() {
  const next = cloneLayout();
  next.nodes.push({
    type: "repeat",
    count: 4,
    nodes: [timeStep(300, "ftp", 0.98), timeStep(180, "ftp", 0.65)],
  });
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
  commit(next);
}

function convertToStep(nodeIndex: number) {
  const next = cloneLayout();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "repeat") return;
  const first = node.nodes[0];
  if (first?.type !== "step") return;
  next.nodes[nodeIndex] = first;
  editingRepeat.value = null;
  commit(next);
}

watch(
  () => props.editable,
  (editable) => {
    if (!editable) {
      editingRepeat.value = null;
      pendingRepeatRemove.value = null;
    }
  }
);
</script>

<template>
  <section class="block-layout">
    <div v-if="title != null || editable" class="section-heading">
      <h3 v-if="title != null">{{ title }}</h3>
      <div class="heading-actions">
        <slot name="actions" />
        <DropdownMenu v-if="editable" align="right" :scrollable="false">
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
    </div>

    <BlockLayoutTimeline
      :block-layout="modelValue"
      :group="group"
      :ftp-watts="ftpWatts"
      :map-watts="mapWatts"
    >
      <template #node="{ node, index: nodeIndex }">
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
              v-if="editable && editingRepeat === nodeIndex && !editingAll"
              type="button"
              class="icon-action"
              aria-label="Done editing repeated block"
              title="Done"
              @click="editingRepeat = null"
            >
              <i class="fa-solid fa-check" aria-hidden="true" />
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
          </template>

          <div class="repeat-steps">
            <template v-for="(step, childIndex) in node.nodes" :key="childIndex">
              <BlockLayoutStepCard
                v-if="step.type === 'step'"
                :step="step"
                :ftp-watts="ftpWatts"
                :map-watts="mapWatts"
                :editing="editingAll || editingRepeat === nodeIndex || null"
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
          :editing="editingAll ? true : null"
          :hide-actions="!editable"
          :convertible="editable"
          @patch="patchStep(nodeIndex, null, $event)"
          @remove="removeNode(nodeIndex)"
          @convert="convertToRepeat(nodeIndex)"
        />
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
  color: var(--color-brand);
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
  color: var(--color-brand);
}
</style>
