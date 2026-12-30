<script setup lang="ts">
import { computed } from "vue";
import type { ThresholdEvent, ThresholdMetric } from "../lib/api";
import { fmtPowerWithWeight } from "../lib/format";
import { formatIsoDay } from "../lib/timeWindow";

const props = withDefaults(
  defineProps<{
    items: ThresholdEvent[];
    total: number;
    page: number;
    pageSize: number;
    loading: boolean;
    error: string | null;
    deletingId: number | null;
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  { perKg: false, weightKg: null }
);

const emit = defineEmits<{
  page: [number];
  delete: [ThresholdEvent];
}>();

const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
const rangeLabel = computed(() => {
  if (props.total === 0) return "0 entries";
  const start = (props.page - 1) * props.pageSize + 1;
  const end = Math.min(start + props.items.length - 1, props.total);
  return `${start}–${end} of ${props.total} entries`;
});

const METRIC_LABELS: Record<ThresholdMetric, string> = {
  ftp: "FTP",
  map: "MAP",
  hr_max: "HRmax",
  weight_kg: "Weight",
  lthr: "LTHR",
  lt1_watts: "LT1",
  lt1_hr: "LT1 HR",
  lt2_watts: "LT2",
  lt2_hr: "LT2 HR",
  vt1_watts: "VT1",
  vt1_hr: "VT1 HR",
  vt2_watts: "VT2",
  vt2_hr: "VT2 HR",
};

const HR_METRICS = new Set<ThresholdMetric>([
  "hr_max",
  "lthr",
  "lt1_hr",
  "lt2_hr",
  "vt1_hr",
  "vt2_hr",
]);

const SOURCE_LABELS: Record<string, string> = {
  lactate_mod_dmax: "Lactate step · Mod-Dmax",
  lactate_baseline_4mmol: "Lactate step · Baseline +0.5 / 4.0 mmol/L",
  mlss_30min: "MLSS 30-min",
  field_proxy: "Field proxy · Aerobic drift / DFA α1",
  cpet_ramp: "CPET Ramp · V-slope / RCP",
  cpet_step: "CPET Step",
  talk_test: "Field Talk Test",
  lthr_20min: "20-min test",
  lthr_30min: "30-min test",
  field_test: "Field test",
};

function metricLabel(metric: ThresholdMetric): string {
  return METRIC_LABELS[metric];
}

function valueLabel(event: ThresholdEvent): string {
  if (event.value == null) return "Not set";
  if (event.metric === "weight_kg") return `${event.value.toFixed(1)} kg`;
  if (HR_METRICS.has(event.metric)) return `${Math.round(event.value)} bpm`;
  return fmtPowerWithWeight(event.value, props.weightKg, props.perKg);
}

function sourceLabel(source: string | null): string {
  if (!source) return "—";
  return SOURCE_LABELS[source] ?? source.replaceAll("_", " ");
}

function savedLabel(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function fullTimestamp(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}
</script>

<template>
  <div class="threshold-history">
    <p v-if="loading" class="state-line">Loading threshold history…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>
    <p v-else-if="items.length === 0" class="state-line">No threshold history yet.</p>
    <div v-else class="table-scroll">
      <table>
        <thead>
          <tr>
            <th class="value">Value</th>
            <th>Method</th>
            <th>Effective date</th>
            <th>Saved at</th>
            <th><span class="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="event in items" :key="event.id">
            <td class="value">{{ valueLabel(event) }}</td>
            <td class="source">{{ sourceLabel(event.source) }}</td>
            <td :title="event.effective_on">{{ formatIsoDay(event.effective_on) }}</td>
            <td :title="fullTimestamp(event.updated_at || event.created_at)">
              {{ savedLabel(event.updated_at || event.created_at) }}
            </td>
            <td class="actions">
              <button
                type="button"
                class="btn-icon delete-btn"
                :aria-label="`Delete ${metricLabel(event.metric)} entry from ${formatIsoDay(event.effective_on)}`"
                :disabled="deletingId === event.id"
                @click="emit('delete', event)"
              >
                <i class="fa-solid fa-trash" aria-hidden="true" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <nav v-if="total > pageSize" class="pagination" aria-label="Threshold history pages">
      <button
        type="button"
        aria-label="Previous history page"
        :disabled="page <= 1 || loading"
        @click="emit('page', page - 1)"
      >
        <i class="fa-solid fa-chevron-left" aria-hidden="true" />
      </button>
      <span>{{ rangeLabel }}</span>
      <button
        type="button"
        aria-label="Next history page"
        :disabled="page >= pageCount || loading"
        @click="emit('page', page + 1)"
      >
        <i class="fa-solid fa-chevron-right" aria-hidden="true" />
      </button>
    </nav>
  </div>
</template>

<style scoped>
.threshold-history {
  min-width: 0;
}

.table-scroll {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th,
td {
  padding: var(--numbers-10) var(--numbers-12);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  text-align: left;
  white-space: nowrap;
}

th {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

td {
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.value {
  color: var(--content-primary);
  font-family: var(--font-family-mono);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-medium);
  text-align: right;
}

.actions {
  text-align: right;
}

.delete-btn {
  color: var(--content-tertiary);
  opacity: 0.55;
}

.delete-btn:focus-visible {
  box-shadow: var(--focus-ring);
  color: var(--content-negative);
  opacity: 1;
  outline: none;
}

.delete-btn:hover:not(:disabled) {
  color: var(--content-negative);
  opacity: 1;
}

.pagination button {
  width: var(--numbers-32);
  height: var(--numbers-32);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
}

.pagination button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding-top: var(--numbers-12);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-8);
}

.pagination button:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-brand);
}
</style>
