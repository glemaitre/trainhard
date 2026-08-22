<script setup lang="ts">
import { computed, ref } from "vue";
import {
  addPowerCurveWindow,
  MAX_POWER_CURVE_WINDOWS,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import { timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import TimeWindowSelect from "./TimeWindowSelect.vue";

const windows = defineModel<PowerCurveWindow[]>({ required: true });

const { rideCounts } = defineProps<{
  rideCounts?: Record<string, number>;
}>();

const expandedId = ref<string | null>(null);

const canAdd = computed(() => windows.value.length < MAX_POWER_CURVE_WINDOWS);

const rows = computed(() =>
  windows.value.map((item) => ({
    ...item,
    labels: timeWindowRangeLabels(item.window),
  }))
);

function remove(id: string) {
  if (windows.value.length <= 1) return;
  windows.value = windows.value.filter((item) => item.id !== id);
  if (expandedId.value === id) expandedId.value = null;
}

function setWindow(id: string, next: TimeWindow) {
  const identity = windowIdentity(next);
  if (windows.value.some((item) => item.id !== id && windowIdentity(item.window) === identity)) {
    return;
  }
  windows.value = windows.value.map((item) => (item.id === id ? { ...item, window: next } : item));
}

function add() {
  const next = addPowerCurveWindow(windows.value);
  if (!next) return;
  windows.value = next;
  expandedId.value = next[next.length - 1]?.id ?? null;
}

function toggleEditor(id: string) {
  expandedId.value = expandedId.value === id ? null : id;
}
</script>

<template>
  <section class="section">
    <h3 class="heading">Curves</h3>
    <div v-for="item in rows" :key="item.id" class="curve">
      <div class="row">
        <button
          type="button"
          class="range"
          :aria-expanded="expandedId === item.id"
          @click="toggleEditor(item.id)"
        >
          <span class="swatch" :style="{ background: `var(${item.color})` }" aria-hidden="true" />
          <span>from</span>
          <span class="date" :style="{ color: `var(${item.color})` }">{{ item.labels.start }}</span>
          <span>to</span>
          <span class="date" :style="{ color: `var(${item.color})` }">{{ item.labels.end }}</span>
          <span v-if="rideCounts?.[item.id] != null" class="count">
            · {{ rideCounts[item.id] }} rides
          </span>
          <i
            class="fa-solid"
            :class="expandedId === item.id ? 'fa-chevron-up' : 'fa-chevron-down'"
            aria-hidden="true"
          />
        </button>
        <button
          type="button"
          class="remove"
          :disabled="windows.length <= 1"
          :aria-label="`Remove curve from ${item.labels.start} to ${item.labels.end}`"
          @click="remove(item.id)"
        >
          <i class="fa-solid fa-xmark" aria-hidden="true" />
        </button>
      </div>
      <TimeWindowSelect
        v-if="expandedId === item.id"
        class="editor"
        hide-heading
        :model-value="item.window"
        @update:model-value="setWindow(item.id, $event)"
      />
    </div>
    <button v-if="canAdd" type="button" class="add" @click="add">+ Add curve</button>
  </section>
</template>

<style scoped>
.section {
  display: flex;
  min-width: 16rem;
  flex-direction: column;
  padding-bottom: 0.35rem;
}

.heading {
  padding: 0.6rem 0.8rem 0.4rem;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

.row {
  display: flex;
  min-height: 2.25rem;
  align-items: center;
  padding: 0.1rem 0.6rem 0.1rem 1.6rem;
  gap: 0.3rem;
}

.range {
  display: flex;
  flex: 1;
  align-items: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
  gap: 0.3rem;
  text-align: left;
  white-space: nowrap;
}

.range i {
  font-size: var(--text-size-tiny);
}

.swatch {
  display: inline-block;
  width: 14px;
  height: 2px;
  flex-shrink: 0;
}

.count {
  color: var(--content-muted);
  font-size: var(--text-size-caption);
}

.remove {
  display: inline-flex;
  width: 1.4rem;
  height: 1.4rem;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-muted);
  cursor: pointer;
}

.remove:disabled {
  color: var(--border-primary);
  cursor: not-allowed;
}

.range:hover,
.remove:hover:not(:disabled) {
  color: var(--color-brand);
}

.editor {
  padding: 0 0.4rem 0.3rem 2rem;
}

.add {
  display: flex;
  width: 100%;
  min-height: 2.25rem;
  align-items: center;
  padding: 0.55rem 1rem 0.55rem 0.8rem;
  border-top: 1px solid var(--border-primary);
  border-right: 0;
  border-bottom: 0;
  border-left: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  text-align: left;
}

.add:hover {
  background: var(--background-hover);
  color: var(--color-brand);
}
</style>
