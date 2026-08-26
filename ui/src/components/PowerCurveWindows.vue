<script setup lang="ts">
import { computed, ref } from "vue";
import {
  addPowerCurveWindow,
  MAX_POWER_CURVE_WINDOWS,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import TimeWindowSelect from "./TimeWindowSelect.vue";

const windows = defineModel<PowerCurveWindow[]>({ required: true });

const {
  rideCounts,
  fixedCurve,
  reservedColors = [],
  allowAdd = true,
} = defineProps<{
  rideCounts?: Record<string, number>;
  fixedCurve?: {
    label: string;
    color: ThemeToken;
    range: { start: string; end: string };
  };
  reservedColors?: ThemeToken[];
  allowAdd?: boolean;
}>();

const expandedId = ref<string | null>(null);

const canAdd = computed(
  () => allowAdd && windows.value.length + (fixedCurve ? 1 : 0) < MAX_POWER_CURVE_WINDOWS
);

const rows = computed(() =>
  windows.value.map((item) => ({
    ...item,
    labels: timeWindowRangeLabels(item.window),
  }))
);

function remove(id: string) {
  if (!fixedCurve && windows.value.length <= 1) return;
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
  const next = addPowerCurveWindow(windows.value, reservedColors);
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
    <div v-if="fixedCurve" class="curve fixed">
      <div class="row">
        <div class="range">
          <span
            class="swatch"
            :style="{ background: `var(${fixedCurve.color})` }"
            aria-hidden="true"
          />
          <span class="fixed-label">{{ fixedCurve.label }}</span>
          <span>from</span>
          <span class="date" :style="{ color: `var(${fixedCurve.color})` }">
            {{ fixedCurve.range.start }}
          </span>
          <span>to</span>
          <span class="date" :style="{ color: `var(${fixedCurve.color})` }">
            {{ fixedCurve.range.end }}
          </span>
        </div>
      </div>
    </div>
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
          :disabled="!fixedCurve && windows.length <= 1"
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
  padding-bottom: var(--numbers-6);
}

.heading {
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-6);
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

.row {
  display: flex;
  min-height: var(--numbers-36);
  align-items: center;
  padding: var(--numbers-1) var(--numbers-10) var(--numbers-1) var(--numbers-26);
  gap: var(--numbers-4);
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
  gap: var(--numbers-4);
  text-align: left;
  white-space: nowrap;
}

.range i {
  font-size: var(--text-size-tiny);
}

.fixed-label {
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
}

.swatch {
  display: inline-block;
  width: var(--numbers-14);
  height: var(--numbers-1);
  flex-shrink: 0;
}

.count {
  color: var(--content-muted);
  font-size: var(--text-size-caption);
}

.remove {
  display: inline-flex;
  width: var(--numbers-22);
  height: var(--numbers-22);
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
  padding: 0 var(--numbers-6) var(--numbers-4) var(--numbers-32);
}

.add {
  display: flex;
  width: 100%;
  min-height: var(--numbers-36);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-16) var(--numbers-9) var(--numbers-12);
  border-top: var(--stroke-width-md) solid var(--border-primary);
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
