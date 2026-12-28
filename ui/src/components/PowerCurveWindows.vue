<script setup lang="ts">
import { computed, nextTick, ref, useId } from "vue";
import {
  addPowerCurveWindow,
  MAX_POWER_CURVE_WINDOWS,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import {
  afterWorkToLevel,
  effortChip,
  effortLevels,
  formatWork,
  levelToAfterWork,
} from "../lib/effort";
import type { ThemeToken } from "../lib/theme";
import { timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import EffortSlider from "./EffortSlider.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

const FIXED_ID = "fixed";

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
  loadingIds = [],
  fixedLoading = false,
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
  /** Curves whose request is in flight; their old count and max work are hidden. */
  loadingIds?: string[];
  /** Whether the fixed ride curve is loading. */
  fixedLoading?: boolean;
}>();

const emit = defineEmits<{
  "update:fixedAfterWork": [number];
}>();

const root = ref<HTMLElement | null>(null);
const baseId = useId();

const showEffort = computed(() => effortMaxWork !== undefined);

const expandedId = ref<string | null>(
  showEffort.value && fixedCurve ? FIXED_ID : (windows.value[0]?.id ?? null)
);

const levels = computed(() => effortLevels(effortMaxWork, perKg));

const canAdd = computed(
  () => allowAdd && windows.value.length + (fixedCurve ? 1 : 0) < MAX_POWER_CURVE_WINDOWS
);

const rows = computed(() =>
  windows.value.map((item) => {
    const labels = timeWindowRangeLabels(item.window);
    const level = afterWorkToLevel(item.afterWork, perKg, weightKg);
    return {
      ...item,
      labels,
      level,
      chip: level > 0 ? effortChip(level, perKg) : "",
      maxWork: maxWorks?.[item.id] ?? effortMaxWork ?? null,
      loading: loadingIds.includes(item.id),
    };
  })
);

function editorId(id: string): string {
  return `curve-settings-${baseId}-${id}`;
}

const fixedLevel = computed(() => afterWorkToLevel(fixedAfterWork, perKg, weightKg));

const fixedChip = computed(() =>
  showEffort.value && !fixedEffortDisabled && fixedLevel.value > 0
    ? effortChip(fixedLevel.value, perKg)
    : ""
);

const fixedDate = computed(() => {
  if (!fixedCurve) return "";
  const { start, end } = fixedCurve.range;
  return start === end ? start : `${start} – ${end}`;
});

const effortNote = computed(() => `work done before, ${perKg ? "kJ/kg" : "kJ"}`);

const fixedEffortNote = computed(() =>
  fixedMaxWork == null ? effortNote.value : `Ride reached ${formatWork(fixedMaxWork, perKg)}`
);

function remove(id: string) {
  if (!fixedCurve && windows.value.length <= 1) return;
  windows.value = windows.value.filter((item) => item.id !== id);
  if (expandedId.value === id) expandedId.value = null;
  focusAfterRemove();
}

function focusAfterRemove() {
  void nextTick(() => {
    const target =
      root.value?.querySelector<HTMLElement>(".curve-title:not(.static)") ??
      root.value?.querySelector<HTMLElement>(".add") ??
      root.value?.closest<HTMLElement>(".dropdown-panel")?.querySelector<HTMLElement>(".header");
    target?.focus();
  });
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

function toggle(id: string) {
  expandedId.value = expandedId.value === id ? null : id;
}
</script>

<template>
  <section ref="root" class="curves">
    <div v-if="fixedCurve" class="curve fixed">
      <div class="curve-row" :class="{ open: expandedId === FIXED_ID }">
        <button
          v-if="showEffort"
          type="button"
          class="curve-title"
          :aria-expanded="expandedId === FIXED_ID"
          :aria-controls="expandedId === FIXED_ID ? editorId(FIXED_ID) : undefined"
          @click="toggle(FIXED_ID)"
        >
          <span
            class="swatch"
            :style="{ background: `var(${fixedCurve.color})` }"
            aria-hidden="true"
          />
          <span class="name">{{ fixedCurve.label }}</span>
          <span class="date">{{ fixedDate }}</span>
          <span v-if="fixedChip" class="chip">{{ fixedChip }}</span>
          <span v-if="fixedLoading" class="loading">Loading…</span>
          <i
            class="fa-solid"
            :class="expandedId === FIXED_ID ? 'fa-chevron-up' : 'fa-chevron-down'"
            aria-hidden="true"
          />
        </button>
        <span v-else class="curve-title static">
          <span
            class="swatch"
            :style="{ background: `var(${fixedCurve.color})` }"
            aria-hidden="true"
          />
          <span class="name">{{ fixedCurve.label }}</span>
          <span class="date">{{ fixedDate }}</span>
        </span>
      </div>
      <div v-if="showEffort && expandedId === FIXED_ID" :id="editorId(FIXED_ID)" class="editor">
        <section class="section">
          <div class="section-heading">
            <h3 class="section-title">Effort</h3>
            <span class="section-note">{{ fixedEffortNote }}</span>
          </div>
          <EffortSlider
            :model-value="fixedLevel"
            :levels="levels"
            :max-value="fixedMaxWork"
            :per-kg="perKg"
            :color="`var(${fixedCurve.color})`"
            :disabled="fixedEffortDisabled"
            :hint="fixedEffortHint"
            :show-header="false"
            label="Effort, this ride"
            @update:model-value="setFixedAfterWork"
          />
        </section>
      </div>
    </div>
    <div v-for="item in rows" :key="item.id" class="curve">
      <div class="curve-row" :class="{ open: expandedId === item.id }">
        <button
          type="button"
          class="curve-title"
          :aria-expanded="expandedId === item.id"
          :aria-controls="expandedId === item.id ? editorId(item.id) : undefined"
          @click="toggle(item.id)"
        >
          <span class="swatch" :style="{ background: `var(${item.color})` }" aria-hidden="true" />
          <span class="range">
            <span>from</span>
            <span class="date" :style="{ color: `var(${item.color})` }">
              {{ item.labels.start }}
            </span>
            <span>to</span>
            <span class="date" :style="{ color: `var(${item.color})` }">
              {{ item.labels.end }}
            </span>
          </span>
          <span v-if="item.chip" class="chip">{{ item.chip }}</span>
          <span v-if="item.loading" class="loading">Loading…</span>
          <i
            class="fa-solid"
            :class="expandedId === item.id ? 'fa-chevron-up' : 'fa-chevron-down'"
            aria-hidden="true"
          />
        </button>
        <button
          v-if="fixedCurve || windows.length > 1"
          type="button"
          class="remove"
          :aria-label="`Remove curve from ${item.labels.start} to ${item.labels.end}`"
          @click="remove(item.id)"
        >
          <i class="fa-solid fa-xmark" aria-hidden="true" />
        </button>
      </div>
      <div v-if="expandedId === item.id" :id="editorId(item.id)" class="editor">
        <TimeWindowSelect
          :model-value="item.window"
          :ride-count="rideCounts?.[item.id] ?? null"
          @update:model-value="setWindow(item.id, $event)"
        />
        <section v-if="showEffort" class="section">
          <div class="section-heading">
            <h3 class="section-title">Effort</h3>
            <span class="section-note">{{ effortNote }}</span>
          </div>
          <EffortSlider
            :model-value="item.level"
            :levels="levels"
            :max-value="item.maxWork"
            :per-kg="perKg"
            :color="`var(${item.color})`"
            :show-header="false"
            @update:model-value="setAfterWork(item.id, $event)"
          />
        </section>
      </div>
    </div>
    <button v-if="canAdd" type="button" class="add" @click="add">+ Add curve</button>
  </section>
</template>

<style scoped>
.curves {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.curve + .curve {
  border-top: var(--stroke-width-md) solid var(--border-primary);
}

.curve-row {
  display: flex;
  min-height: var(--numbers-32);
  align-items: center;
  padding: 0 var(--numbers-8) 0 var(--numbers-12);
  gap: var(--numbers-4);
}

.curve-row.open {
  background: var(--background-secondary);
}

.curve.fixed .curve-row {
  padding-right: var(--numbers-12);
}

.curve-title {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  padding: var(--numbers-6) 0;
  border: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-6);
  text-align: left;
}

.curve-title.static {
  cursor: default;
}

.curve-title i {
  flex-shrink: 0;
  color: var(--content-muted);
  font-size: var(--text-size-tiny);
}

.curve-title:focus-visible {
  border-radius: var(--radius-sm);
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-2) * -1);
}

.swatch {
  display: inline-block;
  width: var(--numbers-14);
  height: var(--numbers-2);
  flex-shrink: 0;
  background: var(--content-muted);
}

.name {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.range {
  display: inline-flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  font-size: var(--text-size-caption);
  gap: var(--numbers-4);
}

.date {
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.curve-title:not(.static):hover .date,
.curve-title:not(.static):hover i {
  color: var(--content-brand);
}

.loading {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  white-space: nowrap;
}

.chip {
  padding: 0 var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-tiny);
  line-height: var(--line-height-snug);
  white-space: nowrap;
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

.remove:focus-visible {
  border-radius: var(--radius-sm);
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-2) * -1);
}

.remove:hover:not(:disabled) {
  color: var(--content-brand);
}

.editor {
  display: flex;
  flex-direction: column;
  background: var(--background-secondary);
}

.section {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-12);
  gap: var(--numbers-6);
}

.editor > .section:not(:first-child) {
  border-top: var(--stroke-width-md) dashed var(--border-secondary);
}

.section-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.section-title {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

.section-note {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.add {
  display: flex;
  width: 100%;
  min-height: var(--numbers-36);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-12);
  border: 0;
  border-top: var(--stroke-width-md) solid var(--border-primary);
  background: transparent;
  color: var(--content-brand);
  cursor: pointer;
  font: inherit;
  text-align: left;
}

.add:hover {
  background: var(--background-hover);
}

.add:focus-visible {
  border-radius: var(--radius-sm);
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-2) * -1);
}
</style>
