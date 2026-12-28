<script setup lang="ts">
import { computed } from "vue";
import {
  fmtBpm,
  fmtKm,
  fmtMeters,
  fmtNumber,
  fmtPowerWithWeight,
  fmtSecondsAsHMS,
} from "../lib/format";
import type { WorkoutOverviewStats } from "../lib/workoutOverviewStats";
import MetricHint from "./MetricHint.vue";

const props = withDefaults(
  defineProps<{
    stats: WorkoutOverviewStats;
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  { perKg: false, weightKg: null }
);

const hasSubStats = computed(
  () =>
    props.stats.avg_power != null ||
    props.stats.np != null ||
    props.stats.max_power != null ||
    props.stats.intensity != null
);
const hasTableRows = computed(
  () =>
    props.stats.avg_hr != null ||
    props.stats.max_hr != null ||
    props.stats.avg_cadence != null ||
    props.stats.calories != null ||
    props.stats.energy_kj != null ||
    props.stats.elapsed_s != null
);
</script>

<template>
  <div class="overview-stats" aria-label="Workout summary">
    <div class="stats-inline">
      <div class="stats-big">
        <div class="stat-big">
          <div class="value">{{ fmtKm(stats.distance_m, 2) }}</div>
          <div class="label">Distance</div>
        </div>
        <div class="stat-big">
          <div class="value">{{ fmtSecondsAsHMS(stats.elapsed_s) }}</div>
          <div class="label">Moving Time</div>
        </div>
        <div class="stat-big">
          <div class="value">{{ fmtMeters(stats.elevation_m) }}</div>
          <div class="label">Elevation</div>
        </div>
        <div class="stat-big">
          <div class="value">{{ fmtNumber(stats.tss, 0) }}</div>
          <div class="label">TSS <MetricHint metric="tss" /></div>
        </div>
      </div>

      <div v-if="hasSubStats" class="stats-sub">
        <div v-if="stats.avg_power != null" class="stat-sub">
          <div class="value">{{ fmtPowerWithWeight(stats.avg_power, weightKg, perKg) }}</div>
          <div class="label">Avg Power</div>
        </div>
        <div v-if="stats.np != null" class="stat-sub">
          <div class="value">{{ fmtPowerWithWeight(stats.np, weightKg, perKg) }}</div>
          <div class="label">NP</div>
        </div>
        <div v-if="stats.max_power != null" class="stat-sub">
          <div class="value">{{ fmtPowerWithWeight(stats.max_power, weightKg, perKg) }}</div>
          <div class="label">Max Power</div>
        </div>
        <div v-if="stats.intensity != null" class="stat-sub">
          <div class="value">{{ fmtNumber(stats.intensity, 2) }}</div>
          <div class="label">IF <MetricHint metric="if" /></div>
        </div>
      </div>
    </div>

    <table v-if="hasTableRows" class="ride-table">
      <thead>
        <tr>
          <th class="col-key"></th>
          <th>Avg</th>
          <th>Max</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="stats.avg_hr != null || stats.max_hr != null">
          <th class="col-key">Heart Rate</th>
          <td>{{ fmtBpm(stats.avg_hr) }}</td>
          <td>{{ fmtBpm(stats.max_hr) }}</td>
        </tr>
        <tr v-if="stats.avg_cadence != null">
          <th class="col-key">Cadence</th>
          <td>{{ fmtNumber(stats.avg_cadence, 0) }} rpm</td>
          <td>—</td>
        </tr>
        <tr v-if="stats.calories != null">
          <th class="col-key">Calories</th>
          <td>{{ fmtNumber(stats.calories, 0) }} kcal</td>
          <td></td>
        </tr>
        <tr v-if="stats.energy_kj != null">
          <th class="col-key">Energy</th>
          <td>{{ fmtNumber(stats.energy_kj, 0) }} kJ</td>
          <td></td>
        </tr>
        <tr v-if="stats.elapsed_s != null">
          <th class="col-key">Elapsed Time</th>
          <td>{{ fmtSecondsAsHMS(stats.elapsed_s) }}</td>
          <td></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.overview-stats {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--numbers-10);
}

.stats-inline {
  display: flex;
  width: 100%;
  flex-direction: column;
  container: workout-stats / inline-size;
  gap: 0;
}

.stats-inline .stats-big {
  display: grid;
  padding: 0 0 var(--numbers-12);
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  margin: 0;
  gap: var(--numbers-12) var(--numbers-10);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stats-inline .stats-sub {
  display: grid;
  padding: var(--numbers-12) 0 0;
  margin: 0;
  gap: var(--numbers-12) var(--numbers-10);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stat-big {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-2);
}

.stat-big .value {
  color: var(--content-primary);
  font-size: var(--text-size-stat);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-normal);
  letter-spacing: var(--tracking-tight);
  line-height: var(--line-height-display);
}

.stat-big .label,
.stat-sub .label {
  display: inline-flex;
  align-items: center;
  color: var(--content-tertiary);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-4);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.stat-big .label {
  font-size: var(--text-size-tiny-md);
}

.stat-sub {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-2);
}

.stat-sub .value {
  font-size: var(--text-size-base);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-medium);
}

.stat-sub .label {
  font-size: var(--text-size-tiny);
}

.stats-inline .stat-big,
.stats-inline .stat-sub {
  min-width: 0;
  text-align: left;
}

.stats-inline .stat-big .value,
.stats-inline .stat-sub .value {
  white-space: nowrap;
}

.stats-inline .stat-big .value {
  font-size: var(--text-size-workout-stat-fluid);
}

.stats-inline .stat-sub .value {
  font-size: var(--text-size-workout-stat-fluid-sm);
}

.stats-inline .stat-big .label,
.stats-inline .stat-sub .label {
  font-size: var(--text-size-micro-md);
}

.ride-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-tiny);
  font-variant-numeric: tabular-nums;
}

.ride-table th,
.ride-table td {
  padding: var(--numbers-4) 0;
  color: var(--content-primary);
  font-weight: var(--font-weight-medium);
  text-align: right;
}

.ride-table thead th {
  padding-bottom: var(--numbers-4);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  color: var(--content-tertiary);
  font-size: var(--text-size-table-heading);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.ride-table tbody tr {
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
}

.ride-table .col-key {
  width: 40%;
  color: var(--content-secondary);
  font-weight: var(--font-weight-medium);
  text-align: left;
}

.ride-table thead .col-key {
  border-bottom-color: transparent;
}

@container workout-stats (width < 380px) {
  .stats-inline .stats-big,
  .stats-inline .stats-sub {
    --text-size-workout-stat-fluid: clamp(var(--numbers-14), 9cqi, var(--numbers-22));
    --text-size-workout-stat-fluid-sm: calc(
      var(--text-size-workout-stat-fluid) * var(--text-scale-workout-stat-sub)
    );

    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
