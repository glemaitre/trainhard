<script setup lang="ts">
import { computed, ref } from "vue";
import {
  addPowerCurveWindow,
  MAX_POWER_CURVE_WINDOWS,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import {
  afterWorkToLevel,
  effortCaption,
  effortLevels,
  formatWork,
  levelToAfterWork,
} from "../lib/effort";
import type { ThemeToken } from "../lib/theme";
import {
  TIME_WINDOW_PRESET_LABELS,
  timeWindowRangeLabels,
  type TimeWindow,
} from "../lib/timeWindow";
import EffortSlider from "./EffortSlider.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

const windows = defineModel<PowerCurveWindow[]>({ required: true });

const {
  rideCounts,
  fixedCurve,
  reservedColors = [],
  allowAdd = true,
  effortMaxWork,
  maxWorks,
  perKg = false,
  weightKg = null,
  fixedAfterWork = 0,
  fixedMaxWork = null,
  fixedEffortDisabled = false,
  fixedEffortHint = "",
} = defineProps<{
  rideCounts?: Record<string, number>;
  fixedCurve?: {
    label: string;
    color: ThemeToken;
    range: { start: string; end: string };
  };
  reservedColors?: ThemeToken[];
  allowAdd?: boolean;
  /** Athlete's history max work in the current unit; omit on heart-rate curves. */
  effortMaxWork?: number | null;
  /** Each window's max work in the current unit. */
  maxWorks?: Record<string, number>;
  perKg?: boolean;
  weightKg?: number | null;
  fixedAfterWork?: number;
  fixedMaxWork?: number | null;
  fixedEffortDisabled?: boolean;
  fixedEffortHint?: string;
}>();

const emit = defineEmits<{
  "update:fixedAfterWork": [number];
}>();

const expandedId = ref<string | null>(null);

const showEffort = computed(() => effortMaxWork !== undefined);

const levels = computed(() => effortLevels(effortMaxWork, perKg));

const canAdd = computed(
  () => allowAdd && windows.value.length + (fixedCurve ? 1 : 0) < MAX_POWER_CURVE_WINDOWS
);

const rows = computed(() =>
  windows.value.map((item, index) => {
    const labels = timeWindowRangeLabels(item.window);
    return {
      ...item,
      name: `Curve ${index + 1}`,
      labels,
      dateChoice: `${TIME_WINDOW_PRESET_LABELS[item.window.preset]} · ${labels.start} – ${labels.end}`,
      level: afterWorkToLevel(item.afterWork, perKg, weightKg),
      maxWork: maxWorks?.[item.id] ?? effortMaxWork ?? null,
    };
  })
);

const fixedLevel = computed(() => afterWorkToLevel(fixedAfterWork, perKg, weightKg));

const fixedDate = computed(() => {
  if (!fixedCurve) return "";
  const { start, end } = fixedCurve.range;
  return start === end ? start : `${start} – ${end}`;
});

function rideCountLabel(count: number): string {
  return `${count} ${count === 1 ? "ride" : "rides"}`;
}

function remove(id: string) {
  if (!fixedCurve && windows.value.length <= 1) return;
  windows.value = windows.value.filter((item) => item.id !== id);
  if (expandedId.value === id) expandedId.value = null;
}

function setWindow(id: string, next: TimeWindow) {
  const current = windows.value.find((item) => item.id === id);
  const identity = windowIdentity(next, current?.afterWork ?? 0);
  if (
    windows.value.some(
      (item) => item.id !== id && windowIdentity(item.window, item.afterWork) === identity
    )
  ) {
    return;
  }
  windows.value = windows.value.map((item) => (item.id === id ? { ...item, window: next } : item));
}

function setAfterWork(id: string, level: number) {
  const afterWork = levelToAfterWork(level, perKg, weightKg);
  windows.value = windows.value.map((item) => (item.id === id ? { ...item, afterWork } : item));
}

function setFixedAfterWork(level: number) {
  emit("update:fixedAfterWork", levelToAfterWork(level, perKg, weightKg));
}

function add() {
  const next = addPowerCurveWindow(windows.value, reservedColors);
  if (!next) return;
  windows.value = next;
  expandedId.value = next[next.length - 1]?.id ?? null;
}

function toggleDate(id: string) {
  expandedId.value = expandedId.value === id ? null : id;
}
</script>

<template>
  <section class="section">
    <h3 class="heading">Curves</h3>
    <div v-if="fixedCurve" class="curve fixed">
      <div class="header">
        <span
          class="swatch"
          :style="{ background: `var(${fixedCurve.color})` }"
          aria-hidden="true"
        />
        <span class="name fixed-label">{{ fixedCurve.label }}</span>
        <span v-if="fixedMaxWork != null" class="work">{{ formatWork(fixedMaxWork, perKg) }}</span>
        <span v-if="showEffort" class="effort-meta">
          <span class="effort-label">Effort</span>
          <span class="effort-caption" :style="{ color: `var(${fixedCurve.color})` }">
            {{ effortCaption(fixedLevel, perKg) }}
          </span>
        </span>
      </div>
      <div class="date-line static">
        <span class="sub-label">Date</span>
        <span class="date-choice">{{ fixedDate }}</span>
      </div>
      <EffortSlider
        v-if="showEffort"
        class="effort"
        :model-value="fixedLevel"
        :levels="levels"
        :max-value="fixedMaxWork"
        :per-kg="perKg"
        :color="`var(${fixedCurve.color})`"
        :disabled="fixedEffortDisabled"
        :hint="fixedEffortHint"
        :show-header="false"
        @update:model-value="setFixedAfterWork"
      />
    </div>
    <div v-for="item in rows" :key="item.id" class="curve">
      <div class="header">
        <span class="swatch" :style="{ background: `var(${item.color})` }" aria-hidden="true" />
        <span class="name">{{ item.name }}</span>
        <span v-if="rideCounts?.[item.id] != null" class="count">
          {{ rideCountLabel(rideCounts[item.id]) }}
        </span>
        <span v-if="showEffort" class="effort-meta">
          <span class="effort-label">Effort</span>
          <span class="effort-caption" :style="{ color: `var(${item.color})` }">
            {{ effortCaption(item.level, perKg) }}
          </span>
        </span>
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
      <button
        type="button"
        class="date-line"
        :aria-expanded="expandedId === item.id"
        @click="toggleDate(item.id)"
      >
        <span class="sub-label">Date</span>
        <span class="date-choice">{{ item.dateChoice }}</span>
        <i
          class="fa-solid"
          :class="expandedId === item.id ? 'fa-chevron-up' : 'fa-chevron-down'"
          aria-hidden="true"
        />
      </button>
      <TimeWindowSelect
        v-if="expandedId === item.id"
        class="editor"
        hide-heading
        :model-value="item.window"
        @update:model-value="setWindow(item.id, $event)"
        @done="expandedId = null"
      />
      <EffortSlider
        v-if="showEffort"
        class="effort"
        :model-value="item.level"
        :levels="levels"
        :max-value="item.maxWork"
        :per-kg="perKg"
        :color="`var(${item.color})`"
        :show-header="false"
        @update:model-value="setAfterWork(item.id, $event)"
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

.curve {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-6) var(--numbers-10) var(--numbers-8) var(--numbers-12);
  gap: var(--numbers-4);
}

.curve + .curve {
  border-top: var(--stroke-width-md) solid var(--border-primary);
}

.header {
  display: flex;
  min-height: var(--numbers-24);
  align-items: center;
  gap: var(--numbers-6);
}

.swatch {
  display: inline-block;
  width: var(--numbers-14);
  height: var(--numbers-1);
  flex-shrink: 0;
}

.name {
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  font-weight: var(--font-weight-semibold);
}

.fixed-label {
  color: var(--content-primary);
}

.count,
.work {
  color: var(--content-muted);
  font-size: var(--text-size-caption);
  white-space: nowrap;
}

.work {
  margin-left: auto;
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
}

.effort-meta {
  display: inline-flex;
  align-items: baseline;
  gap: var(--numbers-4);
  white-space: nowrap;
}

.effort-label {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.effort-caption {
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

.curve.fixed .effort-meta {
  margin-left: auto;
}

.curve.fixed .work + .effort-meta {
  margin-left: var(--numbers-6);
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
  margin-left: auto;
  background: transparent;
  color: var(--content-muted);
  cursor: pointer;
}

.remove:disabled {
  color: var(--border-primary);
  cursor: not-allowed;
}

.date-line {
  display: flex;
  width: 100%;
  min-width: 0;
  align-items: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-4);
  text-align: left;
}

.date-line.static {
  cursor: default;
}

.date-line i {
  flex-shrink: 0;
  color: var(--content-muted);
  font-size: var(--text-size-tiny);
}

.sub-label {
  flex-shrink: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.date-choice {
  overflow: hidden;
  min-width: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.date-line:not(.static):hover .date-choice,
.date-line:not(.static):hover i,
.date-line:focus-visible {
  color: var(--color-brand);
}

.date-line:focus-visible {
  border-radius: var(--radius-sm);
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: var(--numbers-1);
}

.editor {
  min-width: 0;
  padding: 0;
}

.effort {
  margin-top: var(--numbers-4);
}

.remove:hover:not(:disabled) {
  color: var(--color-brand);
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
