<script setup lang="ts">
import type { Lap } from '../lib/api'
import {
  fmtBpm,
  fmtKm,
  fmtNumber,
  fmtSecondsAsHMS,
  fmtSpeedKmh,
  fmtWatts,
} from '../lib/format'

withDefaults(
  defineProps<{
    laps: Lap[]
    embedded?: boolean
  }>(),
  { embedded: false },
)
</script>

<template>
  <div :class="embedded ? 'lap-embedded' : 'card lap-card'">
    <div v-if="!embedded" class="card-title">Laps</div>
    <div class="table-wrap">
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
    </div>
  </div>
</template>

<style scoped>
.lap-card {
  padding: 1.1rem 1.2rem 1.3rem;
}
.card-title {
  font-weight: 700;
  font-size: 1rem;
  margin-bottom: 0.7rem;
}
.table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88rem;
}
th,
td {
  text-align: right;
  padding: 0.45rem 0.6rem;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
th:first-child,
td:first-child {
  text-align: left;
}
th {
  font-weight: 600;
  font-size: 0.74rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--text-tertiary);
  border-bottom: 1px solid var(--border-primary);
}
tbody tr:hover {
  background: var(--bg-hover);
}
tbody tr + tr td {
  border-top: 1px solid var(--border-muted);
}
@media (max-width: 640px) {
  .lap-card {
    padding: 0.85rem 0.9rem 1rem;
  }
  table {
    font-size: 0.76rem;
  }
  th,
  td {
    padding: 0.35rem 0.45rem;
  }
}
</style>
