<script setup lang="ts">
import { computed } from "vue";
import type { ThresholdEvent } from "../lib/api";
import { formatIsoDay } from "../lib/timeWindow";

const props = defineProps<{
  items: ThresholdEvent[];
  total: number;
  page: number;
  pageSize: number;
  loading: boolean;
  error: string | null;
  deletingId: number | null;
}>();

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

function metricLabel(metric: ThresholdEvent["metric"]): string {
  if (metric === "hr_max") return "HRmax";
  return metric.toUpperCase();
}

function valueLabel(event: ThresholdEvent): string {
  if (event.value == null) return "Not set";
  return `${Math.round(event.value)} ${event.metric === "hr_max" ? "bpm" : "W"}`;
}

function sourceLabel(source: string | null): string {
  if (!source) return "—";
  return source.replaceAll("_", " ");
}

function savedLabel(value: string): string {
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
            <th>Value</th>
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
            <td>{{ formatIsoDay(event.effective_on) }}</td>
            <td>{{ savedLabel(event.updated_at || event.created_at) }}</td>
            <td class="actions">
              <button
                type="button"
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
  font-weight: var(--font-weight-medium);
}

.source {
  text-transform: capitalize;
}

.actions {
  text-align: right;
}

.actions button,
.pagination button {
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
}

.actions button {
  width: var(--numbers-32);
  height: var(--numbers-32);
}

button:disabled {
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

.pagination button {
  width: var(--numbers-32);
  height: var(--numbers-32);
}

.actions button:hover:not(:disabled),
.pagination button:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-negative);
}

.pagination button:hover:not(:disabled) {
  color: var(--content-brand);
}
</style>
