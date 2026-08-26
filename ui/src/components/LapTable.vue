<script setup lang="ts">
import Simplebar from "simplebar-vue";
import type { Lap } from "../lib/api";
import { fmtBpm, fmtKm, fmtNumber, fmtSecondsAsHMS, fmtSpeedKmh, fmtWatts } from "../lib/format";

withDefaults(
  defineProps<{
    laps: Lap[];
    embedded?: boolean;
  }>(),
  { embedded: false }
);
</script>

<template>
  <div :class="embedded ? 'lap-embedded' : 'card lap-card'">
    <div v-if="!embedded" class="card-title">Laps</div>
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
          <tr v-for="lap in laps" :key="lap.lap_index">
            <td>{{ lap.lap_index + 1 }}</td>
            <td>{{ fmtSecondsAsHMS(lap.total_elapsed_time_s) }}</td>
            <td>{{ fmtKm(lap.total_distance_m, 2) }}</td>
            <td>{{ fmtBpm(lap.avg_heart_rate) }}</td>
            <td>{{ fmtBpm(lap.max_heart_rate) }}</td>
            <td>{{ fmtWatts(lap.avg_power) }}</td>
            <td>{{ fmtWatts(lap.normalized_power) }}</td>
            <td>{{ fmtWatts(lap.max_power) }}</td>
            <td>{{ fmtNumber(lap.avg_cadence, 0) }} rpm</td>
            <td>{{ fmtSpeedKmh(lap.avg_speed_mps) }}</td>
            <td>{{ fmtNumber(lap.total_ascent_m, 0) }} m</td>
          </tr>
        </tbody>
      </table>
    </Simplebar>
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
