<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import {
  api,
  type AthleteDetail,
  type WorkoutDetail,
  type RidePowerCurve,
  type AthletePowerCurve,
  type ZoneRow,
} from "../lib/api";
import { fmtBpm, fmtKm, fmtNumber, fmtSecondsAsHMS, fmtWatts } from "../lib/format";
import { METRIC_SPECS, type MetricSpec } from "../lib/metrics";
import { defaultGroup, sortedZoneRows } from "../lib/zones";
import { computeHrZoneTimes, computePowerZoneTimes } from "../lib/powerZoneTimeDistribution";
import { useTrack } from "../lib/useTrack";
import LapTable from "../components/LapTable.vue";
import RouteMap from "../components/RouteMap.vue";
import MetricChart from "../components/MetricChart.vue";
import MetricDistribution from "../components/MetricDistribution.vue";
import ElevationBrushPanel from "../components/ElevationBrushPanel.vue";
import CombinedChart from "../components/CombinedChart.vue";
import PowerCurveCompare from "../components/PowerCurveCompare.vue";
import PowerZoneDistributionTable from "../components/PowerZoneDistributionTable.vue";
import ExpandableCard from "../components/ExpandableCard.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import { currentUser, resolveViewMode, viewMode } from "../lib/auth";

const props = defineProps<{
  workoutId: string;
  /** Rendered inside another page (drawer, planned session): no breadcrumb of
   * our own, no workspace shell, and the host owns the scroll. */
  embedded?: boolean;
}>();

const router = useRouter();
const tt = useTrack(() => Number(props.workoutId));

const workout = ref<WorkoutDetail | null>(null);
const athleteDetail = ref<AthleteDetail | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
/** `true` = single combined chart; `false` = multiple MetricChart rows + distributions */
const combined = ref(false);
const distributionBinMode = ref<"uniform" | "zones">("zones");
const powerView = ref<"curve" | "distribution">("curve");
const activeCard = ref<string | null>(null);
const ridePc = ref<RidePowerCurve | null>(null);
const athletePc = ref<AthletePowerCurve | null>(null);
const pcLoading = ref(false);
const pcError = ref<string | null>(null);
let loadToken = 0;
let pcToken = 0;

const cards = ref<HTMLElement | null>(null);

/** Shared plot height (px) for the ride chart and histogram in each metric row. */
const METRIC_ROW_CHART_HEIGHT = 200;
/** The workspace shell has a single, static tab; the cards are its entries. */
const WORKSPACE_TAB = "workout";
/** The comparison curve is always the athlete's best over the same window. */
const ATHLETE_CURVE_PARAMS = { period: "3m" } as const;
const ATHLETE_CURVE_LABEL = "Best (last 3 months)";

const headline = computed(() => {
  const w = workout.value;
  if (!w) return "";
  return w.title || w.sport || `Workout #${w.workout_id}`;
});

const activityWhenLabel = computed(() => {
  const w = workout.value;
  if (!w) return "";
  const iso = w.ride?.start_time;
  if (iso) {
    const d = new Date(iso);
    if (!Number.isNaN(d.getTime())) {
      return d.toLocaleString(undefined, {
        weekday: "short",
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
    }
  }
  const day = w.workout_day;
  if (day) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
    if (m) {
      const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
      return d.toLocaleDateString(undefined, {
        weekday: "short",
        year: "numeric",
        month: "short",
        day: "numeric",
      });
    }
  }
  return "";
});

const m = computed(() => {
  const w = workout.value;
  if (!w) return null;
  const r = w.ride;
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
  };
});

const lapCount = computed(() => workout.value?.ride?.laps.length ?? 0);
const hasElevation = computed(() => tt.track.value?.available_metrics.includes("alt") ?? false);
const elevationYs = computed(() => tt.filteredPoints.value.map((p) => p.alt));
const metricCharts = computed(() => {
  if (!tt.track.value) return [];
  return METRIC_SPECS.filter(
    (spec) => spec.key !== "alt" && tt.track.value!.available_metrics.includes(spec.key)
  ).map((spec) => ({
    spec,
    ys: tt.filteredPoints.value.map((p) => spec.accessor(p)),
  }));
});

const powerZonesRows = computed(() =>
  sortedZoneRows(defaultGroup(athleteDetail.value?.settings?.powerZones)?.zones)
);

const hrZonesRows = computed(() =>
  sortedZoneRows(defaultGroup(athleteDetail.value?.settings?.heartRateZones)?.zones)
);

const hasTrainingZonesCached = computed(() => {
  const s = athleteDetail.value?.settings;
  if (!s) return false;
  const p = defaultGroup(s.powerZones)?.zones?.length;
  const h = defaultGroup(s.heartRateZones)?.zones?.length;
  return !!(p || h);
});

const powerZoneTimeDistribution = computed(() =>
  computePowerZoneTimes(tt.filteredPoints.value, powerZonesRows.value)
);
const hrZoneTimeDistribution = computed(() =>
  computeHrZoneTimes(tt.filteredPoints.value, hrZonesRows.value)
);

const workspaceItems = computed<WorkspaceNavItem[]>(() => {
  const hasRide = Boolean(workout.value?.ride);
  return [
    {
      key: "overview",
      label: "Overview",
      icon: "fa-solid fa-circle-info",
      parentKey: WORKSPACE_TAB,
      disabled: !workout.value,
    },
    {
      key: "power",
      label: "Power",
      icon: "fa-solid fa-bolt",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
    {
      key: "heart-rate",
      label: "Heart rate",
      icon: "fa-solid fa-heart-pulse",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
    {
      key: "laps",
      label: "Laps",
      icon: "fa-solid fa-flag-checkered",
      parentKey: WORKSPACE_TAB,
      disabled: lapCount.value === 0,
    },
  ];
});

/** Embedded hosts (drawer, planned session) own their own chrome, so the cards
 * are rendered bare; on our own route the workspace shell wraps them. */
const shellProps = computed<Record<string, unknown>>(() =>
  props.embedded
    ? {}
    : {
        activeTab: WORKSPACE_TAB,
        activeAnchor: activeCard.value,
        items: workspaceItems.value,
        back: { label: "Back" },
        heading: headline.value,
        headingIcon: "fa-solid fa-person-biking",
        detail: activityWhenLabel.value,
        onSelect: onCardSelect,
        onBack: goBack,
      }
);

async function loadPowerCurves() {
  const w = workout.value;
  if (!w) return;
  const token = ++pcToken;
  pcLoading.value = true;
  pcError.value = null;
  try {
    const [ride, athlete] = await Promise.all([
      api.ridePowerCurve(w.workout_id),
      api.athletePowerCurve(w.athlete_id, ATHLETE_CURVE_PARAMS),
    ]);
    if (token !== pcToken) return;
    ridePc.value = ride;
    athletePc.value = athlete;
  } catch (e) {
    if (token !== pcToken) return;
    pcError.value = (e as Error).message;
  } finally {
    if (token === pcToken) pcLoading.value = false;
  }
}

function calendarPath(athleteId: string): string {
  return `/athletes/${athleteId}?section=calendar`;
}

function goBack() {
  const athleteId = workout.value?.athlete_id;
  if (athleteId) {
    void router.push(calendarPath(athleteId));
    return;
  }
  void router.back();
}

function onCardSelect(key: string) {
  if (key === WORKSPACE_TAB) return;
  activeCard.value = key;
  cards.value
    ?.querySelector<HTMLElement>(`#card-${key}`)
    ?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function athleteDisplayName(): string {
  const a = athleteDetail.value;
  if (!a) return "Athlete";
  const parts = [a.first_name, a.last_name].filter(Boolean);
  if (parts.length) return parts.join(" ");
  return a.email ?? "Athlete";
}

function updateCrumb() {
  if (props.embedded) return;
  if (!workout.value) {
    clearCrumb();
    return;
  }
  const mode = currentUser.value ? resolveViewMode(currentUser.value) : "coach";
  const athleteId = workout.value.athlete_id;
  if (mode === "athlete") {
    setCrumb({
      parent: {
        label: "Back to calendar",
        to: calendarPath(athleteId),
      },
      current: headline.value,
    });
    return;
  }
  setCrumb({
    athlete: {
      athleteId,
      label: athleteDisplayName(),
      to: calendarPath(athleteId),
    },
    current: headline.value,
  });
}

async function load() {
  const token = ++loadToken;
  pcToken += 1;
  loading.value = true;
  error.value = null;
  workout.value = null;
  athleteDetail.value = null;
  ridePc.value = null;
  athletePc.value = null;
  pcError.value = null;
  powerView.value = "curve";
  distributionBinMode.value = "zones";
  combined.value = false;
  activeCard.value = null;
  try {
    const nextWorkout = await api.workout(Number(props.workoutId));
    if (token !== loadToken) return;
    workout.value = nextWorkout;
    if (nextWorkout) {
      if (nextWorkout.ride) void loadPowerCurves();
      try {
        const nextAthlete = await api.athlete(nextWorkout.athlete_id);
        if (token !== loadToken) return;
        athleteDetail.value = nextAthlete;
      } catch {
        if (token !== loadToken) return;
        athleteDetail.value = null;
      }
    }
  } catch (e) {
    if (token !== loadToken) return;
    error.value = (e as Error).message;
  } finally {
    if (token !== loadToken) return;
    loading.value = false;
    updateCrumb();
  }
}

function distributionBinModeFor(spec: MetricSpec): "uniform" | "zones" {
  if (distributionBinMode.value === "uniform") return "uniform";
  if (spec.key !== "power" && spec.key !== "hr") return "uniform";
  return "zones";
}

function zonesForMetric(spec: MetricSpec): ZoneRow[] | null {
  if (spec.key === "power") return powerZonesRows.value.length ? powerZonesRows.value : null;
  if (spec.key === "hr") return hrZonesRows.value.length ? hrZonesRows.value : null;
  return null;
}

function onChartHover(t: number | null) {
  tt.hoverT.value = t;
}

onMounted(load);
onBeforeUnmount(() => {
  if (!props.embedded) clearCrumb();
});

watch(() => props.workoutId, load);
watch([workout, athleteDetail, headline, viewMode], updateCrumb);
</script>

<template>
  <component :is="embedded ? 'div' : WorkspaceLayout" v-bind="shellProps">
    <div class="workout" :class="{ page: !embedded }">
      <p v-if="loading" class="state">Loading…</p>
      <p v-else-if="error" class="state error">{{ error }}</p>

      <div v-else-if="workout && m" ref="cards" class="cards">
        <ExpandableCard id="card-overview" title="Overview" icon="fa-solid fa-circle-info">
          <div class="overview-main">
            <div class="notes">
              <div v-if="workout.description" class="prose">
                <h3>Description</h3>
                <p>{{ workout.description }}</p>
              </div>
              <div v-if="workout.coach_comments" class="prose">
                <h3>Coach comments</h3>
                <p>{{ workout.coach_comments }}</p>
              </div>
              <p v-if="!workout.description && !workout.coach_comments" class="notes-empty">
                No description or coach comments for this workout.
              </p>
            </div>

            <div class="overview-stats">
              <div class="stats-inline">
                <div class="stats-big">
                  <div class="stat-big">
                    <div class="value">
                      {{ fmtKm(m.distance_m, 2).replace(" km", "") }}<span class="unit"> km</span>
                    </div>
                    <div class="label">Distance</div>
                  </div>
                  <div class="stat-big">
                    <div class="value">{{ fmtSecondsAsHMS(m.elapsed_s) }}</div>
                    <div class="label">Moving Time</div>
                  </div>
                  <div class="stat-big">
                    <div class="value">
                      {{ fmtNumber(m.elevation_m, 0) }}<span class="unit"> m</span>
                    </div>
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
                    <td>
                      {{ m.avg_cadence != null ? `${fmtNumber(m.avg_cadence, 0)} rpm` : "—" }}
                    </td>
                    <td>—</td>
                  </tr>
                  <tr>
                    <th class="col-key">Power</th>
                    <td>{{ fmtWatts(m.avg_power) }}</td>
                    <td>{{ fmtWatts(m.max_power) }}</td>
                  </tr>
                  <tr>
                    <th class="col-key">Calories</th>
                    <td>{{ m.calories != null ? `${fmtNumber(m.calories, 0)} kcal` : "—" }}</td>
                    <td></td>
                  </tr>
                  <tr>
                    <th class="col-key">Energy</th>
                    <td>{{ m.energy_kj != null ? `${fmtNumber(m.energy_kj, 0)} kJ` : "—" }}</td>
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

          <template #expandableContent>
            <div class="overview-details">
              <div class="map-block">
                <RouteMap
                  v-if="tt.track.value && tt.track.value.has_gps"
                  :points="tt.track.value.points"
                  :bounds="tt.track.value.bounds"
                  :cursor-point="tt.hoverPoint.value"
                />
                <p v-else-if="tt.loading.value" class="map-state text-muted">Loading map…</p>
                <p v-else class="map-state text-muted">No GPS data for this activity.</p>
              </div>

              <section v-if="tt.track.value" class="plots">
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
                  <div v-for="mc in metricCharts" :key="mc.spec.key" class="metric-row">
                    <MetricChart
                      :title="mc.spec.label"
                      :color-token="mc.spec.colorToken"
                      :fill-color-token="mc.spec.fillToken"
                      :unit="mc.spec.unit"
                      :xs="tt.xs.value"
                      :ys="mc.ys"
                      :height="METRIC_ROW_CHART_HEIGHT"
                      @hover="onChartHover"
                    />
                    <MetricDistribution
                      :values="mc.ys"
                      :color-token="mc.spec.colorToken"
                      :fill-color-token="mc.spec.strongFillToken"
                      :unit="mc.spec.unit"
                      :height="METRIC_ROW_CHART_HEIGHT"
                      :bin-mode="distributionBinModeFor(mc.spec)"
                      :zones="zonesForMetric(mc.spec)"
                    />
                  </div>
                </div>
              </section>
            </div>
          </template>
        </ExpandableCard>

        <ExpandableCard v-if="workout.ride" id="card-power" title="Power" icon="fa-solid fa-bolt">
          <template #actions>
            <div class="power-actions">
              <div class="segmented" role="tablist" aria-label="Power view">
                <button
                  id="power-view-curve"
                  type="button"
                  class="segmented-btn"
                  :class="{ active: powerView === 'curve' }"
                  role="tab"
                  :aria-selected="powerView === 'curve'"
                  aria-controls="power-panel-curve"
                  @click="powerView = 'curve'"
                >
                  Curve
                </button>
                <button
                  id="power-view-distribution"
                  type="button"
                  class="segmented-btn"
                  :class="{ active: powerView === 'distribution' }"
                  role="tab"
                  :aria-selected="powerView === 'distribution'"
                  aria-controls="power-panel-distribution"
                  @click="powerView = 'distribution'"
                >
                  Distribution
                </button>
              </div>
            </div>
          </template>

          <div
            v-if="powerView === 'curve'"
            id="power-panel-curve"
            role="tabpanel"
            aria-labelledby="power-view-curve"
          >
            <p v-if="pcLoading" class="empty">Loading power curves…</p>
            <p v-else-if="pcError" class="empty error">{{ pcError }}</p>
            <PowerCurveCompare
              v-else
              :ride="ridePc"
              :athlete="athletePc"
              :athlete-label="ATHLETE_CURVE_LABEL"
              :heading="false"
            />
          </div>

          <div
            v-else
            id="power-panel-distribution"
            role="tabpanel"
            aria-labelledby="power-view-distribution"
          >
            <p v-if="tt.loading.value" class="empty text-muted">Loading track for zones…</p>
            <p v-else-if="tt.error.value" class="empty error">{{ tt.error.value }}</p>
            <p v-else-if="powerZonesRows.length === 0" class="empty text-muted">
              No power zones in cached athlete settings. Tap
              <strong>Sync</strong> on the athlete overview.
            </p>
            <PowerZoneDistributionTable
              v-else
              :rows="powerZoneTimeDistribution.rows"
              :total-seconds="powerZoneTimeDistribution.totalSeconds"
            />
          </div>
        </ExpandableCard>

        <ExpandableCard
          v-if="workout.ride"
          id="card-heart-rate"
          title="Heart rate"
          icon="fa-solid fa-heart-pulse"
        >
          <p v-if="tt.loading.value" class="empty text-muted">Loading track for zones…</p>
          <p v-else-if="tt.error.value" class="empty error">{{ tt.error.value }}</p>
          <p v-else-if="hrZonesRows.length === 0" class="empty text-muted">
            No heart-rate zones in cached athlete settings. Tap
            <strong>Sync</strong> on the athlete overview.
          </p>
          <PowerZoneDistributionTable
            v-else
            :rows="hrZoneTimeDistribution.rows"
            :total-seconds="hrZoneTimeDistribution.totalSeconds"
            range-column-label="Heart-rate range"
            bar-color-token="--data-negative"
            empty-message="No heart-rate samples with timing in this track window."
          />
        </ExpandableCard>

        <ExpandableCard
          v-if="lapCount > 0"
          id="card-laps"
          title="Laps"
          icon="fa-solid fa-flag-checkered"
        >
          <LapTable :laps="workout.ride!.laps" embedded />
        </ExpandableCard>
      </div>
    </div>
  </component>
</template>

<style scoped>
.workout {
  min-width: 0;
  color: var(--content-primary);
  font-family: var(--font-family-workspace);
  font-size: var(--text-size-chart-title);
}

/* Own route: the workspace shell owns the horizontal padding and the scroll.
 * Embedded, the drawer or host page already pads and scrolls. */
.workout.page {
  padding: 1.25rem 0;
}

.state {
  padding: 2rem;
  color: var(--content-tertiary);
}

.state.error {
  color: var(--content-negative);
}

.cards {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

/* ---- Overview body: notes on a third, summary stats on two thirds ---- */
.overview-main {
  display: grid;
  align-items: stretch;
  gap: 1rem 1.25rem;
  grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
}

.overview-stats {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.6rem;
}

.notes-empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-body-compact);
  line-height: var(--line-height-copy);
}

/* ---- Big / sub stats: first row = big block, second row = sub block ---- */
.stats-inline {
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: 0;
}

.stats-inline .stats-big {
  display: grid;
  padding: 0 0 0.75rem;
  border-bottom: 1px solid var(--border-muted);
  margin: 0;
  gap: 0.35rem 0.4rem;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stats-inline .stats-sub {
  display: grid;
  padding: 0.75rem 0 0;
  margin: 0;
  gap: 0.3rem 0.4rem;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stat-big {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
}

.stat-big .value {
  color: var(--content-primary);
  font-size: var(--text-size-stat);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-normal);
  letter-spacing: var(--tracking-tight);
  line-height: var(--line-height-display);
}

.stat-big .value.accent {
  color: var(--color-brand);
}

.stat-big .unit {
  margin-left: 0.05em;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}

.stat-big .label {
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-md);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.stat-sub {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
}

.stat-sub .value {
  font-size: var(--text-size-base);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-medium);
}

.stat-sub .label {
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.stats-inline .stat-big,
.stats-inline .stat-sub {
  min-width: 0;
  text-align: center;
}

.stats-inline .stat-big .value {
  font-size: var(--text-size-workout-responsive);
}

.stats-inline .stat-sub .value {
  font-size: var(--text-size-workout-responsive-sm);
}

.stats-inline .stat-big .label,
.stats-inline .stat-sub .label {
  font-size: var(--text-size-micro-md);
}

/* ---- Overview "See more": map and plots ---- */
.overview-details {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.notes {
  display: flex;
  min-height: 100%;
  flex-direction: column;
  gap: 0.7rem;
}

.prose {
  display: flex;
  min-height: 0;
  flex: 1 1 auto;
  flex-direction: column;
  padding: 0.75rem 0.95rem;
  border: 1px solid var(--border-muted);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
}

.prose h3 {
  margin: 0 0 0.2rem;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-lg);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.prose p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body-compact);
  line-height: var(--line-height-copy);
  white-space: pre-wrap;
}

.map-block {
  overflow: hidden;
  border: 1px solid var(--border-muted);
  border-radius: var(--radius-md);
}

.map-block :deep(.route-map) {
  height: 100%;
  min-height: 360px;
  border: none;
  border-radius: 0;
}

.map-state {
  display: flex;
  height: 100%;
  min-height: 240px;
  align-items: center;
  justify-content: center;
  margin: 0;
  background: var(--background-tertiary);
}

/* ---- Avg / Max table ---- */
.ride-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-tiny);
  font-variant-numeric: tabular-nums;
}

.ride-table th,
.ride-table td {
  padding: 0.26rem 0;
  color: var(--content-primary);
  font-weight: var(--font-weight-medium);
  text-align: right;
}

.ride-table thead th {
  padding-bottom: 0.3rem;
  border-bottom: 1px solid var(--border-primary);
  color: var(--content-tertiary);
  font-size: var(--text-size-micro);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.ride-table tbody tr {
  border-bottom: 1px solid var(--border-muted);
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

/* ---- Plots (elevation + brush + per-metric) ---- */
.plots {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}

.metric-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  padding-top: 0.4rem;
  border-top: 1px solid var(--border-muted);
  gap: 1rem;
}

.metric-controls-right {
  display: flex;
  max-width: min(100%, 22rem);
  flex-direction: column;
  align-items: flex-end;
  gap: 0.35rem;
}

.zones-hint {
  margin: 0;
  font-size: var(--text-size-overline);
  line-height: var(--line-height-copy-tight);
  text-align: right;
}

.metrics-grid {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.metric-row {
  display: grid;
  align-items: stretch;
  gap: 0.85rem;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
}

/* ---- Power card header controls ---- */
.power-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 0.5rem 0.75rem;
}

.segmented {
  display: inline-flex;
  overflow: hidden;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.segmented-btn {
  padding: 0.38rem 0.65rem;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
  transition:
    background 0.12s ease,
    color 0.12s ease;
}

.segmented-btn:hover {
  background: var(--background-hover);
}

.segmented-btn.active {
  background: var(--color-brand);
  color: var(--content-inverse);
}

.segmented-btn.active:hover {
  background: var(--color-brand);
  filter: brightness(1.05);
}

.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-chart-title);
}

.empty.error {
  color: var(--content-negative);
}

@media (width <= 860px) {
  .metric-row {
    grid-template-columns: 1fr;
  }

  .overview-main {
    grid-template-columns: minmax(0, 1fr);
  }
}

/* Phones: collapse 4-column stat grids to 2 — four big numbers side-by-side
 * crush at <500px. Map gets a shorter min-height too. */
@media (width <= 640px) {
  .stats-inline .stats-big,
  .stats-inline .stats-sub {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .map-block :deep(.route-map) {
    min-height: 240px;
  }
}
</style>
