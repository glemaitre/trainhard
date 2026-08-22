<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  api,
  type AthleteDetail,
  type WorkoutDetail,
  type RidePowerCurve,
  type AthletePowerCurve,
  type ZoneRow,
} from '../lib/api'
import {
  fmtBpm,
  fmtKm,
  fmtNumber,
  fmtSecondsAsHMS,
  fmtWatts,
} from '../lib/format'
import { METRIC_SPECS, type MetricSpec } from '../lib/metrics'
import { defaultGroup, sortedZoneRows } from '../lib/zones'
import {
  computeHrZoneTimes,
  computePowerZoneTimes,
} from '../lib/powerZoneTimeDistribution'
import { useTrack } from '../lib/useTrack'
import LapTable from '../components/LapTable.vue'
import RouteMap from '../components/RouteMap.vue'
import MetricChart from '../components/MetricChart.vue'
import MetricDistribution from '../components/MetricDistribution.vue'
import ElevationBrushPanel from '../components/ElevationBrushPanel.vue'
import CombinedChart from '../components/CombinedChart.vue'
import PowerCurveCompare from '../components/PowerCurveCompare.vue'
import PowerZoneDistributionTable from '../components/PowerZoneDistributionTable.vue'
import WorkoutSidebar, { type SidebarItem } from '../components/WorkoutSidebar.vue'
import { clearCrumb, setCrumb } from '../composables/useBreadcrumb'
import { currentUser, resolveViewMode, viewMode } from '../lib/auth'

const props = defineProps<{ workoutId: string }>()

const workout = ref<WorkoutDetail | null>(null)
const athleteDetail = ref<AthleteDetail | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const activeSection = ref<string>('overview')

const workoutIdNum = computed(() => Number(props.workoutId))
const tt = useTrack(workoutIdNum)
/** `true` = single combined chart; `false` = multiple MetricChart rows + distributions */
const combined = ref(false)
const distributionBinMode = ref<'uniform' | 'zones'>('zones')

/** Shared plot height (px) for the ride chart and histogram in each metric row. */
const METRIC_ROW_CHART_HEIGHT = 200

// Power curve (loaded on demand when the user opens that view)
const ridePc = ref<RidePowerCurve | null>(null)
const athletePc = ref<AthletePowerCurve | null>(null)
const pcLoading = ref(false)
const pcError = ref<string | null>(null)
// Period for the consolidated curve. Keys:
//   '3m' / '6m' / '1y' / 'all' → maps to backend `period` shortcut
//   'year-YYYY'                → resolves to that calendar year
const pcPeriod = ref<string>('3m')

const yearOptions = computed(() => {
  const y = new Date().getFullYear()
  return [y, y - 1, y - 2, y - 3, y - 4]
})

function periodToParams(p: string): Parameters<typeof api.athletePowerCurve>[1] {
  if (p === '3m' || p === '6m' || p === '1y' || p === 'all') return { period: p }
  if (p.startsWith('year-')) {
    const y = p.slice(5)
    return { start: `${y}-01-01`, end: `${y}-12-31` }
  }
  return {}
}

function periodLabel(p: string): string {
  if (p === '3m') return 'last 3 months'
  if (p === '6m') return 'last 6 months'
  if (p === '1y') return 'last 12 months'
  if (p === 'all') return 'all time'
  if (p.startsWith('year-')) return p.slice(5)
  return p
}

async function fetchAthletePc() {
  if (!workout.value) return
  pcLoading.value = true
  pcError.value = null
  try {
    athletePc.value = await api.athletePowerCurve(
      workout.value.athlete_id,
      periodToParams(pcPeriod.value),
    )
  } catch (e) {
    pcError.value = (e as Error).message
  } finally {
    pcLoading.value = false
  }
}

async function loadPowerCurves() {
  if (!workout.value) return
  pcLoading.value = true
  pcError.value = null
  try {
    const [ride, athlete] = await Promise.all([
      ridePc.value
        ? Promise.resolve(ridePc.value)
        : api.ridePowerCurve(workout.value.workout_id),
      api.athletePowerCurve(
        workout.value.athlete_id,
        periodToParams(pcPeriod.value),
      ),
    ])
    ridePc.value = ride
    athletePc.value = athlete
  } catch (e) {
    pcError.value = (e as Error).message
  } finally {
    pcLoading.value = false
  }
}

watch(pcPeriod, () => {
  if (activeSection.value === 'power-curve') fetchAthletePc()
})

const headline = computed(() => {
  const w = workout.value
  if (!w) return ''
  return w.title || w.sport || `Workout #${w.workout_id}`
})

function athleteDisplayName(): string {
  const a = athleteDetail.value
  if (!a) return 'Athlete'
  const parts = [a.first_name, a.last_name].filter(Boolean)
  if (parts.length) return parts.join(' ')
  return a.email ?? 'Athlete'
}

function updateCrumb() {
  if (!workout.value) {
    clearCrumb()
    return
  }
  const mode = currentUser.value ? resolveViewMode(currentUser.value) : 'coach'
  const athleteId = workout.value.athlete_id
  if (mode === 'athlete') {
    setCrumb({
      parent: {
        label: 'Back to calendar',
        to: `/athletes/${athleteId}?section=calendar`,
      },
    })
    return
  }
  setCrumb({
    parent: {
      label: athleteDisplayName(),
      to: `/athletes/${athleteId}?section=calendar`,
    },
    current: headline.value,
  })
}

async function load() {
  loading.value = true
  error.value = null
  workout.value = null
  athleteDetail.value = null
  activeSection.value = 'overview'
  ridePc.value = null
  athletePc.value = null
  distributionBinMode.value = 'zones'
  combined.value = false
  try {
    workout.value = await api.workout(workoutIdNum.value)
    if (workout.value) {
      try {
        athleteDetail.value = await api.athlete(workout.value.athlete_id)
      } catch {
        athleteDetail.value = null
      }
    }
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
    updateCrumb()
  }
}

onMounted(load)
onBeforeUnmount(clearCrumb)
watch(workoutIdNum, load)
watch([workout, athleteDetail, headline, viewMode], updateCrumb)

const activityWhenLabel = computed(() => {
  const w = workout.value
  if (!w) return ''
  const iso = w.ride?.start_time
  if (iso) {
    const d = new Date(iso)
    if (!Number.isNaN(d.getTime())) {
      return d.toLocaleString(undefined, {
        weekday: 'short',
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      })
    }
  }
  const day = w.workout_day
  if (day) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day)
    if (m) {
      const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
      return d.toLocaleDateString(undefined, {
        weekday: 'short',
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      })
    }
  }
  return ''
})

const m = computed(() => {
  const w = workout.value
  if (!w) return null
  const r = w.ride
  return {
    distance_m: r?.total_distance_m ?? w.distance_actual_m,
    elapsed_s:
      r?.total_elapsed_time_s ??
      (w.total_time_actual_h != null ? w.total_time_actual_h * 3600 : null),
    elevation_m: r?.total_ascent_m ?? w.elevation_gain_m,
    tss: r?.training_stress_score ?? w.tss_actual,
    intensity: r?.intensity_factor ?? w.if_actual,
    avg_power: r?.avg_power ?? w.avg_power,
    max_power: r?.max_power ?? w.max_power,
    np: r?.normalized_power ?? w.normalized_power,
    avg_hr: r?.avg_heart_rate ?? w.avg_hr,
    max_hr: r?.max_heart_rate ?? w.max_hr,
    avg_cadence: r?.avg_cadence ?? w.avg_cadence,
    calories: r?.total_calories_kcal ?? null,
    energy_kj: w.energy_kj,
  }
})

const lapCount = computed(() => workout.value?.ride?.laps.length ?? 0)
const hasElevation = computed(
  () => tt.track.value?.available_metrics.includes('alt') ?? false,
)
const elevationYs = computed(() =>
  tt.filteredPoints.value.map((p) => p.alt),
)
const metricCharts = computed(() => {
  if (!tt.track.value) return []
  return METRIC_SPECS.filter(
    (spec) =>
      spec.key !== 'alt' && tt.track.value!.available_metrics.includes(spec.key),
  ).map((spec) => ({
    spec,
    ys: tt.filteredPoints.value.map((p) => spec.accessor(p)),
  }))
})

const powerZonesRows = computed(() =>
  sortedZoneRows(defaultGroup(athleteDetail.value?.settings?.powerZones)?.zones),
)

const hrZonesRows = computed(() =>
  sortedZoneRows(defaultGroup(athleteDetail.value?.settings?.heartRateZones)?.zones),
)

const hasTrainingZonesCached = computed(() => {
  const s = athleteDetail.value?.settings
  if (!s) return false
  const p = defaultGroup(s.powerZones)?.zones?.length
  const h = defaultGroup(s.heartRateZones)?.zones?.length
  return !!(p || h)
})

function distributionBinModeFor(spec: MetricSpec): 'uniform' | 'zones' {
  if (distributionBinMode.value === 'uniform') return 'uniform'
  if (spec.key !== 'power' && spec.key !== 'hr') return 'uniform'
  return 'zones'
}

function zonesForMetric(spec: MetricSpec): ZoneRow[] | null {
  if (spec.key === 'power')
    return powerZonesRows.value.length ? powerZonesRows.value : null
  if (spec.key === 'hr') return hrZonesRows.value.length ? hrZonesRows.value : null
  return null
}

const powerZoneTimeDistribution = computed(() =>
  computePowerZoneTimes(tt.filteredPoints.value, powerZonesRows.value),
)
const hrZoneTimeDistribution = computed(() =>
  computeHrZoneTimes(tt.filteredPoints.value, hrZonesRows.value),
)

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'overview', label: 'Overview', style: 'item' },
  { key: 'analysis', label: 'Analysis', style: 'header', disabled: true },
  {
    key: 'heart-rate',
    label: 'Heart Rate',
    style: 'sub-item',
    disabled: !workout.value?.ride,
  },
  {
    key: 'power-curve',
    label: 'Power curve',
    style: 'sub-item',
    disabled: !workout.value?.ride,
  },
  { key: 'laps', label: 'Laps', style: 'item', disabled: lapCount.value === 0 },
])

function onSelect(key: string) {
  activeSection.value = key
  window.scrollTo({ top: 0, behavior: 'smooth' })
  if (key === 'power-curve') {
    loadPowerCurves()
  }
}

function onChartHover(t: number | null) {
  tt.hoverT.value = t
}
</script>

<template>
  <p v-if="loading" class="state">Loading…</p>
  <p v-else-if="error" class="state error">{{ error }}</p>

  <div v-else-if="workout && m" class="workout-page">
    <WorkoutSidebar
      :active="activeSection"
      :items="sidebarItems"
      @select="onSelect"
    />

    <div class="workout-content">

      <div v-if="workout.description || workout.coach_comments" class="notes-block">
        <div v-if="workout.description" class="prose">
          <h3>Description</h3>
          <p>{{ workout.description }}</p>
        </div>
        <div v-if="workout.coach_comments" class="prose">
          <h3>Coach comments</h3>
          <p>{{ workout.coach_comments }}</p>
        </div>
      </div>

      <div class="page-body">

          <section v-if="activeSection === 'overview'" class="overview-top hero-overview">
            <div class="card map-card">
              <div class="card-header">
                <h3>
                  <i class="fa-solid fa-map card-icon" aria-hidden="true"></i>
                  Map
                </h3>
              </div>
              <div class="card-content flush map-content">
                <RouteMap
                  v-if="tt.track.value && tt.track.value.has_gps"
                  :points="tt.track.value.points"
                  :bounds="tt.track.value.bounds"
                  :cursor-point="tt.hoverPoint.value"
                />
                <p v-else-if="tt.loading.value" class="map-state text-muted">
                  Loading map…
                </p>
                <p v-else class="map-state text-muted">
                  No GPS data for this activity.
                </p>
              </div>
            </div>

            <div class="card details-card">
              <div class="card-header">
                <h3>
                  <i class="fa-solid fa-circle-info card-icon" aria-hidden="true"></i>
                  Details
                </h3>
              </div>
              <div class="card-content">
                <div class="ride-title-block">
                  <h2 class="ride-title">{{ headline }}</h2>
                  <p v-if="activityWhenLabel" class="ride-when">{{ activityWhenLabel }}</p>
                </div>

                <div class="stats-inline">
                  <div class="stats-big">
                    <div class="stat-big">
                      <div class="value">{{ fmtKm(m.distance_m, 2).replace(' km', '') }}<span class="unit"> km</span></div>
                      <div class="label">Distance</div>
                    </div>
                    <div class="stat-big">
                      <div class="value">{{ fmtSecondsAsHMS(m.elapsed_s) }}</div>
                      <div class="label">Moving Time</div>
                    </div>
                    <div class="stat-big">
                      <div class="value">{{ fmtNumber(m.elevation_m, 0) }}<span class="unit"> m</span></div>
                      <div class="label">Elevation</div>
                    </div>
                    <div class="stat-big">
                      <div class="value accent">{{ fmtNumber(m.tss, 0) }}</div>
                      <div class="label">Training Load</div>
                    </div>
                  </div>

                  <div class="stats-sub">
                    <div class="stat-sub">
                      <div class="value">{{ fmtWatts(m.avg_power) }}</div>
                      <div class="label">Avg Power</div>
                    </div>
                    <div class="stat-sub">
                      <div class="value">{{ fmtWatts(m.np) }}</div>
                      <div class="label">NP</div>
                    </div>
                    <div class="stat-sub">
                      <div class="value">{{ fmtNumber(m.calories, 0) }}</div>
                      <div class="label">Calories</div>
                    </div>
                    <div class="stat-sub">
                      <div class="value">{{ fmtNumber(m.intensity, 2) }}</div>
                      <div class="label">IF</div>
                    </div>
                  </div>
                </div>

                <table class="ride-table">
                  <thead>
                    <tr>
                      <th class="col-key"></th>
                      <th>Avg</th>
                      <th>Max</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <th class="col-key">Heart Rate</th>
                      <td>{{ fmtBpm(m.avg_hr) }}</td>
                      <td>{{ fmtBpm(m.max_hr) }}</td>
                    </tr>
                    <tr>
                      <th class="col-key">Cadence</th>
                      <td>{{ m.avg_cadence != null ? `${fmtNumber(m.avg_cadence, 0)} rpm` : '—' }}</td>
                      <td>—</td>
                    </tr>
                    <tr>
                      <th class="col-key">Power</th>
                      <td>{{ fmtWatts(m.avg_power) }}</td>
                      <td>{{ fmtWatts(m.max_power) }}</td>
                    </tr>
                    <tr>
                      <th class="col-key">Calories</th>
                      <td>{{ m.calories != null ? `${fmtNumber(m.calories, 0)} kcal` : '—' }}</td>
                      <td></td>
                    </tr>
                    <tr>
                      <th class="col-key">Energy</th>
                      <td>{{ m.energy_kj != null ? `${fmtNumber(m.energy_kj, 0)} kJ` : '—' }}</td>
                      <td></td>
                    </tr>
                    <tr>
                      <th class="col-key">Elapsed Time</th>
                      <td>{{ fmtSecondsAsHMS(m.elapsed_s) }}</td>
                      <td></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          <section
            v-if="activeSection === 'overview' && tt.track.value"
            class="plots hero-plots"
          >
            <ElevationBrushPanel
              v-if="hasElevation && tt.totalDuration.value > 0"
              :xs="tt.xs.value"
              :elevation="elevationYs"
              :laps="tt.track.value.laps"
              :total-duration="tt.totalDuration.value"
              :range="tt.range.value"
              @update:range="(r) => (tt.range.value = r)"
              @hover="onChartHover"
            />

            <div class="metric-controls">
              <div class="segmented" role="group" aria-label="Chart layout">
                <button
                  type="button"
                  class="segmented-btn"
                  :class="{ active: combined }"
                  @click="combined = true"
                >
                  Single chart
                </button>
                <button
                  type="button"
                  class="segmented-btn"
                  :class="{ active: !combined }"
                  @click="combined = false"
                >
                  Multiple charts
                </button>
              </div>
              <div v-if="!combined" class="metric-controls-right">
                <div class="segmented" role="group" aria-label="Histogram bins">
                  <button
                    type="button"
                    class="segmented-btn"
                    :class="{ active: distributionBinMode === 'uniform' }"
                    @click="distributionBinMode = 'uniform'"
                  >
                    Uniform bins
                  </button>
                  <button
                    type="button"
                    class="segmented-btn"
                    :class="{ active: distributionBinMode === 'zones' }"
                    @click="distributionBinMode = 'zones'"
                  >
                    Training zones
                  </button>
                </div>
                <p
                  v-if="distributionBinMode === 'zones' && !hasTrainingZonesCached"
                  class="zones-hint text-muted"
                >
                  No zones cached — sync the athlete from the profile page
                </p>
              </div>
            </div>

            <CombinedChart
              v-if="combined"
              :points="tt.filteredPoints.value"
              :available-metrics="tt.track.value.available_metrics"
              @hover="onChartHover"
            />
            <div v-else class="metrics-grid">
              <div
                v-for="mc in metricCharts"
                :key="mc.spec.key"
                class="metric-row"
              >
                <MetricChart
                  :title="mc.spec.label"
                  :color="mc.spec.color"
                  :unit="mc.spec.unit"
                  :xs="tt.xs.value"
                  :ys="mc.ys"
                  :height="METRIC_ROW_CHART_HEIGHT"
                  @hover="onChartHover"
                />
                <MetricDistribution
                  :values="mc.ys"
                  :color="mc.spec.color"
                  :unit="mc.spec.unit"
                  :height="METRIC_ROW_CHART_HEIGHT"
                  :bin-mode="distributionBinModeFor(mc.spec)"
                  :zones="zonesForMetric(mc.spec)"
                />
              </div>
            </div>
          </section>
      </div>

      <!-- Power Curve view -->
      <template v-if="activeSection === 'power-curve' && workout.ride">
        <section class="card pc-card">
          <div class="card-header pc-card-header">
            <h3>
              <i class="fa-solid fa-bolt card-icon" aria-hidden="true"></i>
              Power curve
            </h3>
            <label class="pc-period">
              <span class="pc-period-label">Compare with</span>
              <select v-model="pcPeriod" class="pc-period-select">
                <option value="3m">Last 3 months</option>
                <option value="6m">Last 6 months</option>
                <option value="1y">Last 12 months</option>
                <option
                  v-for="y in yearOptions"
                  :key="y"
                  :value="`year-${y}`"
                >
                  {{ y }}
                </option>
                <option value="all">All time</option>
              </select>
            </label>
          </div>
          <div class="card-content pc-card-body">
            <p v-if="pcLoading" class="empty">Loading power curves…</p>
            <p v-else-if="pcError" class="empty error">{{ pcError }}</p>
            <template v-else>
              <PowerCurveCompare
                :ride="ridePc"
                :athlete="athletePc"
                :athlete-label="`Best (${periodLabel(pcPeriod)})`"
                :heading="false"
              />

              <div class="pc-zone-section">
                <h4 class="pc-subsection-title">
                  <i class="fa-solid fa-chart-simple card-icon" aria-hidden="true"></i>
                  Power zone distribution
                </h4>
                <p v-if="tt.loading.value" class="empty text-muted">Loading track for zones…</p>
                <p v-else-if="tt.error.value" class="empty error">{{ tt.error.value }}</p>
                <template v-else>
                  <p class="zone-track-hint text-muted">
                    Times use the same subsampled track as the charts above (plus elevation brush range when set).
                  </p>
                  <p v-if="powerZonesRows.length === 0" class="empty-zones text-muted">
                    No power zones in cached athlete settings. Tap
                    <strong>Sync</strong> on the athlete overview.
                  </p>
                  <PowerZoneDistributionTable
                    v-else
                    :rows="powerZoneTimeDistribution.rows"
                    :total-seconds="powerZoneTimeDistribution.totalSeconds"
                  />
                </template>
              </div>
            </template>
          </div>
        </section>
      </template>

      <!-- Heart Rate view -->
      <template v-else-if="activeSection === 'heart-rate' && workout.ride">
        <section class="card pc-card">
          <div class="card-header pc-card-header">
            <h3>
              <i class="fa-solid fa-heart-pulse card-icon" aria-hidden="true"></i>
              Heart rate
            </h3>
          </div>
          <div class="card-content pc-card-body">
            <div class="pc-zone-section">
              <h4 class="pc-subsection-title">
                <i class="fa-solid fa-chart-simple card-icon" aria-hidden="true"></i>
                Heart-rate zone distribution
              </h4>
              <p v-if="tt.loading.value" class="empty text-muted">Loading track for zones…</p>
              <p v-else-if="tt.error.value" class="empty error">{{ tt.error.value }}</p>
              <template v-else>
                <p class="zone-track-hint text-muted">
                  Times use the same subsampled track as the charts above (plus elevation brush range when set).
                </p>
                <p v-if="hrZonesRows.length === 0" class="empty-zones text-muted">
                  No heart-rate zones in cached athlete settings. Tap
                  <strong>Sync</strong> on the athlete overview.
                </p>
                <PowerZoneDistributionTable
                  v-else
                  :rows="hrZoneTimeDistribution.rows"
                  :total-seconds="hrZoneTimeDistribution.totalSeconds"
                  range-column-label="Heart-rate range"
                  bar-color="#ef4444"
                  empty-message="No heart-rate samples with timing in this track window."
                />
              </template>
            </div>
          </div>
        </section>
      </template>

      <!-- Laps view -->
      <template v-else-if="activeSection === 'laps' && lapCount > 0">
        <section class="card laps-card">
          <div class="card-header">
            <h3>
              <i class="fa-solid fa-flag-checkered card-icon" aria-hidden="true"></i>
              Laps
            </h3>
          </div>
          <div class="card-content">
            <LapTable :laps="workout.ride!.laps" embedded />
          </div>
        </section>
      </template>

      <p
        v-if="
          ((activeSection === 'power-curve' || activeSection === 'heart-rate') && !workout.ride) ||
          (activeSection === 'laps' && lapCount === 0)
        "
        class="empty"
      >
        Nothing to show.
      </p>
    </div>
  </div>
</template>

<style scoped>
.state {
  padding: 2rem;
  color: var(--text-tertiary);
}
.state.error {
  color: var(--status-error);
}

.workout-page {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: start;
  min-height: calc(100vh - var(--navbar-height));
  font-family: 'Plus Jakarta Sans', Inter, system-ui, sans-serif;
  color: var(--text-primary);
  background: var(--bg-primary);
  font-size: 0.92rem;
}

.workout-content {
  max-width: 1100px;
  padding: 1.5rem 2rem 2.5rem;
  min-width: 0;
}

@media (max-width: 768px) {
  .workout-page {
    grid-template-columns: 1fr;
  }
  .workout-content {
    padding: 1rem 1rem 2rem;
  }
}

/* ---- Back bar + page-level wrappers ---- */
.back-bar {
  margin-bottom: 0.75rem;
}
.breadcrumb-back {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--text-secondary);
  text-decoration: none;
  padding: 0.35rem 0.65rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--bg-primary);
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}
.breadcrumb-back:hover {
  color: var(--brand-primary);
  border-color: var(--brand-primary);
  background: var(--bg-tertiary);
}
.notes-block {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
  margin-bottom: 1rem;
}
.page-body {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

/* ---- Ride title block (top of Details card: title + date, then rule) ---- */
.ride-title-block {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.65rem 1rem;
  flex-wrap: wrap;
  padding-bottom: 0.75rem;
  margin-bottom: 0.85rem;
  border-bottom: 1px solid var(--border-muted);
}
.ride-title {
  margin: 0;
  font-size: 1.3rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.2;
  color: var(--text-primary);
  flex: 1;
  min-width: 0;
}
.ride-when {
  margin: 0;
  flex-shrink: 0;
  color: var(--text-tertiary);
  font-size: 0.72rem;
  font-weight: 500;
  letter-spacing: 0.02em;
}

.prose {
  background: var(--bg-secondary);
  border: 1px solid var(--border-muted);
  border-radius: var(--radius-md);
  padding: 0.75rem 0.95rem;
}
.prose h3 {
  margin: 0 0 0.2rem;
  font-size: 0.68rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-tertiary);
  font-weight: 600;
}
.prose p {
  margin: 0;
  white-space: pre-wrap;
  line-height: 1.45;
  color: var(--text-secondary);
  font-size: 0.88rem;
}

/* Card chrome (.card / .card-header / .card-content / .card-icon) is now
   defined in theme.css so all views share it. */

/* ---- Overview top: map + details side by side ---- */
.overview-top {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  gap: 1rem;
  align-items: stretch;
  margin-top: 0;
}
.map-content {
  position: relative;
  height: 100%;
}
.map-content :deep(.route-map) {
  height: 100%;
  min-height: 360px;
  border-radius: 0;
  border: none;
}
.map-state {
  height: 100%;
  min-height: 360px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-tertiary);
}

/* ---- Big / sub stats: first row = big block, second row = sub block ---- */
.stats-inline {
  display: flex;
  flex-direction: column;
  gap: 0;
  padding-bottom: 0.85rem;
  margin-bottom: 0.35rem;
  border-bottom: 1px solid var(--border-muted);
}
.stats-inline .stats-big {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.35rem 0.4rem;
  padding: 0 0 0.75rem;
  margin: 0;
  border-right: none;
  border-bottom: 1px solid var(--border-muted);
}
.stats-inline .stats-sub {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.3rem 0.4rem;
  padding: 0.75rem 0 0;
  margin: 0;
  border-bottom: none;
}
.stats-inline .stat-big,
.stats-inline .stat-sub {
  text-align: center;
  min-width: 0;
}
.stats-inline .stat-big .value {
  font-size: clamp(0.95rem, 2.4vw, 1.4rem);
}
.stats-inline .stat-sub .value {
  font-size: clamp(0.8rem, 2vw, 0.98rem);
}
.stats-inline .stat-big .label,
.stats-inline .stat-sub .label {
  font-size: 0.6rem;
}
.stat-big {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
}
.stat-big .value {
  font-size: 1.55rem;
  font-weight: 400;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
  line-height: 1.05;
}
.stat-big .value.accent {
  color: var(--brand-primary);
}
.stat-big .unit {
  font-size: 0.85rem;
  color: var(--text-tertiary);
  margin-left: 0.05em;
}
.stat-big .label {
  font-size: 0.66rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  font-weight: 600;
  color: var(--text-tertiary);
}

.stat-sub {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
}
.stat-sub .value {
  font-size: 1rem;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}
.stat-sub .label {
  font-size: 0.65rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  font-weight: 600;
  color: var(--text-tertiary);
}

/* ---- Avg / Max table ---- */
.ride-table {
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
  font-size: 0.65rem;
  margin-top: 0.4rem;
}
.ride-table th,
.ride-table td {
  padding: 0.26rem 0;
  text-align: right;
  font-weight: 500;
  color: var(--text-primary);
}
.ride-table thead th {
  font-size: 0.52rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-tertiary);
  font-weight: 600;
  padding-bottom: 0.3rem;
  border-bottom: 1px solid var(--border-primary);
}
.ride-table tbody tr {
  border-bottom: 1px solid var(--border-muted);
}
.ride-table .col-key {
  text-align: left;
  color: var(--text-secondary);
  font-weight: 500;
  width: 40%;
}
.ride-table thead .col-key {
  border-bottom-color: transparent;
}

/* ---- Plots (elevation + brush + per-metric) ---- */
.plots {
  margin-top: 1.5rem;
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}
.plots.hero-plots {
  margin-top: 0;
}
.metric-controls {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-top: 0.4rem;
  border-top: 1px solid var(--border-muted);
}
.metric-controls-right {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.35rem;
  max-width: min(100%, 22rem);
}
.zones-hint {
  margin: 0;
  font-size: 0.72rem;
  line-height: 1.35;
  text-align: right;
}
.segmented {
  display: inline-flex;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--bg-tertiary);
}
.segmented-btn {
  margin: 0;
  padding: 0.38rem 0.65rem;
  font-size: 0.78rem;
  font-weight: 500;
  color: var(--text-secondary);
  background: transparent;
  border: none;
  cursor: pointer;
  transition:
    background 0.12s ease,
    color 0.12s ease;
}
.segmented-btn:hover {
  background: var(--bg-hover);
}
.segmented-btn.active {
  background: var(--brand-primary);
  color: #fff;
}
.segmented-btn.active:hover {
  background: var(--brand-primary);
  filter: brightness(1.05);
}
.metrics-grid {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.metric-row {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
  gap: 0.85rem;
  align-items: stretch;
}

.empty {
  margin: 1.5rem 0;
  color: var(--text-tertiary);
  font-size: 0.92rem;
}
.empty.error {
  color: var(--status-error);
}

/* Power-curve card: header is flex with title on left, period select on right */
.pc-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}
.pc-card-body {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}
.pc-zone-section {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  padding-top: 0.25rem;
  border-top: 1px solid var(--border-muted);
}
.pc-subsection-title {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 0.45rem;
  font-size: 1rem;
  font-weight: 600;
  color: var(--text-primary);
}
.pc-subsection-title .card-icon {
  font-size: 0.95rem;
}
.zone-track-hint {
  margin: 0 0 0.75rem;
  font-size: 0.8rem;
}
.empty-zones {
  margin: 0;
  font-size: 0.88rem;
}
.pc-period {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}
.pc-period-label {
  font-size: 0.78rem;
  color: var(--text-tertiary);
}
.pc-period-select {
  font: inherit;
  font-size: 0.85rem;
  padding: 0.3rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--bg-primary);
  color: var(--text-primary);
  cursor: pointer;
}
.pc-period-select:focus {
  outline: 2px solid var(--brand-300);
  outline-offset: 1px;
}

/* Stack the two-column overview at narrower widths */
@media (max-width: 1080px) {
  .overview-top {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 860px) {
  .metric-row {
    grid-template-columns: 1fr;
  }
}

/* Phones: collapse 4-column stat grids to 2 — four big numbers side-by-side
 * crush at <500px. Map gets a shorter min-height too. */
@media (max-width: 640px) {
  .stats-inline .stats-big,
  .stats-inline .stats-sub {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .map-content :deep(.route-map),
  .map-state {
    min-height: 240px;
  }
}
</style>
