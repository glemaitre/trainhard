<script setup lang="ts">
import { computed, ref, watch } from "vue";
import Simplebar from "simplebar-vue";
import type { Lap } from "../lib/api";
import {
  fmtBpm,
  fmtKm,
  fmtNumber,
  fmtPowerWithWeight,
  fmtSecondsAsHMS,
  fmtSpeedKmh,
} from "../lib/format";

const PAGE_SIZE = 10;

const props = withDefaults(
  defineProps<{
    laps: Lap[];
    embedded?: boolean;
    heading?: string;
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  { embedded: false, perKg: false, weightKg: null }
);

const page = ref(1);

const pageCount = computed(() => Math.max(1, Math.ceil(props.laps.length / PAGE_SIZE)));
const visibleLaps = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE;
  return props.laps.slice(start, start + PAGE_SIZE);
});
const rangeLabel = computed(() => {
  const total = props.laps.length;
  if (total === 0) return "0 laps";
  const start = (page.value - 1) * PAGE_SIZE + 1;
  const end = Math.min(start + PAGE_SIZE - 1, total);
  return `${start}–${end} of ${total} laps`;
});

watch(
  () => props.laps.length,
  () => {
    if (page.value > pageCount.value) page.value = pageCount.value;
  }
);
</script>

<template>
  <div :class="embedded ? 'lap-embedded' : 'card lap-card'">
    <div v-if="!embedded" class="card-title">Laps</div>
    <h3 v-if="heading" class="table-heading">{{ heading }}</h3>
    <Simplebar class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Duration</th>
            <th>Distance</th>
            <th>Avg HR</th>
            <th>Max HR</th>
            <th>Avg Power</th>
            <th>NP</th>
            <th>Max Power</th>
            <th>Cadence</th>
            <th>Avg Speed</th>
            <th>Ascent</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="lap in visibleLaps" :key="lap.lap_index">
            <td>{{ lap.lap_index + 1 }}</td>
            <td>{{ fmtSecondsAsHMS(lap.total_elapsed_time_s) }}</td>
            <td>{{ fmtKm(lap.total_distance_m, 2) }}</td>
            <td>{{ fmtBpm(lap.avg_heart_rate) }}</td>
            <td>{{ fmtBpm(lap.max_heart_rate) }}</td>
            <td>{{ fmtPowerWithWeight(lap.avg_power, weightKg, perKg) }}</td>
            <td>{{ fmtPowerWithWeight(lap.normalized_power, weightKg, perKg) }}</td>
            <td>{{ fmtPowerWithWeight(lap.max_power, weightKg, perKg) }}</td>
            <td>{{ fmtNumber(lap.avg_cadence, 0) }} rpm</td>
            <td>{{ fmtSpeedKmh(lap.avg_speed_mps) }}</td>
            <td>{{ fmtNumber(lap.total_ascent_m, 0) }} m</td>
          </tr>
        </tbody>
      </table>
    </Simplebar>
    <nav
      v-if="pageCount > 1"
      class="pagination"
      :aria-label="heading ? `${heading} pages` : 'Laps pages'"
    >
      <span>{{ rangeLabel }}</span>
      <div class="page-actions">
        <button type="button" aria-label="Previous page" :disabled="page === 1" @click="page -= 1">
          <i class="fa-solid fa-chevron-left" aria-hidden="true" />
        </button>
        <span>Page {{ page }} of {{ pageCount }}</span>
        <button
          type="button"
          aria-label="Next page"
          :disabled="page === pageCount"
          @click="page += 1"
        >
          <i class="fa-solid fa-chevron-right" aria-hidden="true" />
        </button>
      </div>
    </nav>
  </div>
</template>

<style scoped>
.lap-card {
  padding: var(--numbers-18) var(--numbers-20) var(--numbers-20);
}

.card-title {
  margin-bottom: var(--numbers-11);
  font-size: var(--text-size-base);
  font-weight: var(--font-weight-bold);
}

.table-heading {
  margin: 0 0 var(--numbers-8);
  color: var(--content-primary);
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

.table-wrap {
  max-width: 100%;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-body-compact);
}

th,
td {
  padding: var(--numbers-8) var(--numbers-10);
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

th {
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  color: var(--content-tertiary);
  font-size: var(--text-size-table-heading);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

tbody tr:hover {
  background: var(--background-hover);
}

tbody tr + tr td {
  border-top: var(--stroke-width-md) solid var(--border-muted);
}

th:first-child,
td:first-child {
  text-align: left;
}

.pagination,
.page-actions {
  display: flex;
  align-items: center;
}

.pagination {
  justify-content: space-between;
  padding-top: var(--numbers-12);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-16);
}

.page-actions {
  gap: var(--numbers-10);
}

.page-actions button {
  display: inline-flex;
  width: var(--numbers-28);
  height: var(--numbers-28);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
}

.page-actions button:disabled {
  color: var(--content-muted);
  cursor: default;
  opacity: 0.6;
}

@media (width <= 640px) {
  .lap-card {
    padding: var(--numbers-14) var(--numbers-14) var(--numbers-16);
  }

  table {
    font-size: var(--text-size-annotation);
  }

  th,
  td {
    padding: var(--numbers-6) var(--numbers-8);
  }
}
</style>
