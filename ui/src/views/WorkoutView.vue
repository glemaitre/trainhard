<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type Ref } from "vue";
import { useRouter } from "vue-router";
import {
  api,
  type AthleteDetail,
  type AthleteHrCurve,
  type WorkoutDetail,
  type RidePowerCurve,
  type AthletePowerCurve,
  type EffectiveThresholds,
  type TrackPoint,
  type WorkoutTemplate,
} from "../lib/api";
import { meanMaxCurve } from "../lib/meanMax";
import {
  blockLayoutCompliance,
  blockLayoutOverlay as buildBlockLayoutOverlay,
  expandBlockLayout,
} from "../lib/blockLayout";
import {
  POWER_CURVE_WINDOW_COLORS,
  defaultPowerCurveWindows,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import { formatIsoDay, timeWindowParams } from "../lib/timeWindow";
import {
  fmtActivityWhen,
  fmtBpm,
  fmtKm,
  fmtMeters,
  fmtNumber,
  fmtSecondsAsHMS,
  fmtWatts,
} from "../lib/format";
import { METRIC_SPECS, fmtChartTime } from "../lib/metrics";
import { heartRateZoneRowsFromMax, powerZoneRowsFromMap } from "../lib/zones";
import { computeHrZoneTimes, computePowerZoneTimes } from "../lib/powerZoneTimeDistribution";
import { useTrack } from "../lib/useTrack";
import LapTable from "../components/LapTable.vue";
import RouteMap from "../components/RouteMap.vue";
import MetricChart from "../components/MetricChart.vue";
import MetricDistribution from "../components/MetricDistribution.vue";
import CombinedChart from "../components/CombinedChart.vue";
import PowerZoneDistributionTable from "../components/PowerZoneDistributionTable.vue";
import ExpandableCard from "../components/ExpandableCard.vue";
import MetricHint from "../components/MetricHint.vue";
import RangeSelectionBadge from "../components/RangeSelectionBadge.vue";
import ResizablePlot from "../components/ResizablePlot.vue";
import WorkoutBlockLayoutReadout from "../components/WorkoutBlockLayoutReadout.vue";
import WorkoutMeanMaxChart from "../components/WorkoutMeanMaxChart.vue";
import WorkoutOverviewNotes from "../components/WorkoutOverviewNotes.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import { currentUser, resolveViewMode, viewMode } from "../lib/auth";

const props = defineProps<{
  workoutId: string;
  /** Rendered inside another page (drawer, planned session): no breadcrumb of
   * our own, no workspace shell, and the host owns the scroll. */
  embedded?: boolean;
  /** Skip the TrainingPeaks description (a planned session already shows notes). */
  hideDescription?: boolean;
  blockLayoutOverlay?: { xs: number[]; ys: (number | null)[] } | null;
}>();

/** Lets an embedded host (the drawer) label the activity with its start time,
 * and follow the overview pen to edit the title in its own heading. */
const emit = defineEmits<{
  when: [label: string];
  changed: [];
  "update:editing": [value: boolean];
  "update:editable": [value: boolean];
  "update:title": [value: string];
}>();

const router = useRouter();
const tt = useTrack(() => Number(props.workoutId));

const workout = ref<WorkoutDetail | null>(null);
const athleteDetail = ref<AthleteDetail | null>(null);
const effectiveThresholds = ref<EffectiveThresholds | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
type MetricView = "ride" | "distribution" | "meanmax";
type CadenceView = Exclude<MetricView, "meanmax">;
type TrackRange = { start: number; end: number } | null;
const powerView = ref<MetricView>("ride");
const heartRateView = ref<MetricView>("ride");
const cadenceView = ref<CadenceView>("ride");
const powerRange = ref<TrackRange>(null);
const heartRateRange = ref<TrackRange>(null);
const cadenceRange = ref<TrackRange>(null);
const activeCard = ref<string | null>(null);
const ridePc = ref<RidePowerCurve | null>(null);
const pcLoading = ref(false);
const pcError = ref<string | null>(null);
let loadToken = 0;
let pcToken = 0;

const cards = ref<HTMLElement | null>(null);
const overviewCard = ref<InstanceType<typeof ExpandableCard> | null>(null);
const templates = ref<WorkoutTemplate[]>([]);
const editing = ref(false);
const saving = ref(false);
const notesError = ref<string | null>(null);
const draftDescription = ref<string | null>(null);
const draftTemplateId = ref<string | null>(null);
const draftTitle = ref("");

/** Shared plot height (px) for each card's primary raw trace. */
const METRIC_CHART_HEIGHT = 240;
/** The workspace shell has a single, static tab; the cards are its entries. */
const WORKSPACE_TAB = "workout";

type ComparisonSeries = PowerCurveWindow & {
  data: AthletePowerCurve | null;
  loading: boolean;
  error: string | null;
};

function defaultComparisonSeries(): ComparisonSeries[] {
  return defaultPowerCurveWindows().map((item) => ({
    ...item,
    color: POWER_CURVE_WINDOW_COLORS[1],
    data: null,
    loading: false,
    error: null,
  }));
}

const powerComparisonSeries = ref<ComparisonSeries[]>(defaultComparisonSeries());
const hrComparisonSeries = ref<ComparisonSeries[]>(defaultComparisonSeries());

const headline = computed(() => {
  const w = workout.value;
  if (!w) return "";
  return w.title || w.sport || `Workout #${w.workout_id}`;
});

/** A planned-session host owns the heading, so it hides the pen with the notes. */
const titleEditable = computed(() => workout.value != null && !props.hideDescription);
/** Hosts render the title, so they need the draft while the pen is open. */
const displayTitle = computed(() => (editing.value ? draftTitle.value : headline.value));

const activityWhenLabel = computed(() =>
  workout.value ? fmtActivityWhen(workout.value.ride?.start_time, workout.value.workout_day) : ""
);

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
    tss: w.tss_actual,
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
const powerSpec = METRIC_SPECS.find((spec) => spec.key === "power")!;
const heartRateSpec = METRIC_SPECS.find((spec) => spec.key === "hr")!;
const cadenceSpec = METRIC_SPECS.find((spec) => spec.key === "cadence")!;
const fullTrackPoints = computed(() => tt.track.value?.points ?? []);
const hasPower = computed(() => tt.track.value?.available_metrics.includes("power") ?? false);
const hasHeartRate = computed(() => tt.track.value?.available_metrics.includes("hr") ?? false);
const hasCadence = computed(() => tt.track.value?.available_metrics.includes("cadence") ?? false);

function pointsInRange(range: TrackRange): TrackPoint[] {
  if (!range) return fullTrackPoints.value;
  return fullTrackPoints.value.filter(
    (point) => point.t != null && point.t >= range.start && point.t <= range.end
  );
}

const powerPoints = computed(() => pointsInRange(powerRange.value));
const heartRatePoints = computed(() => pointsInRange(heartRateRange.value));
const cadencePoints = computed(() => pointsInRange(cadenceRange.value));

function rideMeanMaxCurve(
  accessor: (point: TrackPoint) => number | null,
  trackPoints: TrackPoint[]
): RidePowerCurve | null {
  const w = workout.value;
  if (!w) return null;
  const samples = trackPoints.flatMap((point) => {
    const t = point.t;
    const v = accessor(point);
    return t != null && v != null ? [{ t, v }] : [];
  });
  const points = meanMaxCurve(samples).map((point) => ({
    duration_s: point.duration_s,
    max_power: point.max_value,
    samples_count: 1,
  }));
  if (points.length === 0) return null;
  return { workout_id: w.workout_id, athlete_id: w.athlete_id, points };
}

const rangedPowerCurve = computed(() => rideMeanMaxCurve(powerSpec.accessor, powerPoints.value));
const powerRideCurve = computed(() => (powerRange.value ? rangedPowerCurve.value : ridePc.value));
const rideHrCurve = computed(() => rideMeanMaxCurve(heartRateSpec.accessor, heartRatePoints.value));

function rideCurveRange(range: TrackRange): { start: string; end: string } {
  if (range) {
    return { start: fmtChartTime(range.start), end: fmtChartTime(range.end) };
  }
  const day = workout.value?.workout_day;
  const label = day ? formatIsoDay(day) : "This ride";
  return { start: label, end: label };
}

const powerRideCurveRange = computed(() => rideCurveRange(powerRange.value));
const heartRateRideCurveRange = computed(() => rideCurveRange(heartRateRange.value));

function mapAthleteHrCurve(curve: AthleteHrCurve): AthletePowerCurve {
  return {
    athlete_id: curve.athlete_id,
    start: curve.start,
    end: curve.end,
    period: curve.period,
    ride_count: curve.ride_count,
    excluded_outliers: curve.excluded_outliers,
    exclude_outliers: curve.exclude_outliers,
    points: curve.points.map((point) => ({
      duration_s: point.duration_s,
      max_power: point.max_hr,
      p50: point.p50,
      p90: point.p90,
      p95: point.p95,
      p99: point.p99,
      best_day: point.best_day,
      samples_count: point.samples_count,
      ride_count: point.ride_count,
    })),
  };
}

function comparisonWindowsModel(target: Ref<ComparisonSeries[]>, loadSeries: (id: string) => void) {
  return computed({
    get: (): PowerCurveWindow[] =>
      target.value.map(({ id, window, color }) => ({ id, window, color })),
    set: (next: PowerCurveWindow[]) => {
      const previous = new Map(target.value.map((item) => [item.id, item]));
      target.value = next.map((item) => {
        const existing = previous.get(item.id);
        const unchanged =
          existing != null && windowIdentity(existing.window) === windowIdentity(item.window);
        return {
          ...item,
          data: unchanged ? existing.data : null,
          loading: unchanged ? existing.loading : false,
          error: unchanged ? existing.error : null,
        };
      });
      for (const item of next) {
        const existing = previous.get(item.id);
        if (!existing || windowIdentity(existing.window) !== windowIdentity(item.window)) {
          loadSeries(item.id);
        }
      }
    },
  });
}

function chartComparisonSeries(series: Ref<ComparisonSeries[]>) {
  return computed(() =>
    series.value.map((item) => ({
      id: item.id,
      color: item.color,
      points: item.data?.points ?? [],
      rideCount: item.data?.ride_count ?? null,
    }))
  );
}

const powerComparisonWindows = comparisonWindowsModel(powerComparisonSeries, (id) => {
  void loadPowerComparisonSeries(id);
});
const hrComparisonWindows = comparisonWindowsModel(hrComparisonSeries, (id) => {
  void loadHrComparisonSeries(id);
});
const powerChartComparisonSeries = chartComparisonSeries(powerComparisonSeries);
const hrChartComparisonSeries = chartComparisonSeries(hrComparisonSeries);

/** The session this ride was tagged with, stretched over the ride's own
 * duration: its estimated time and TSS belong to the plan, not to what was
 * actually done, so only the shape of the targets is carried over. */
const taggedTemplate = computed(
  () =>
    templates.value.find((candidate) => candidate.template_id === workout.value?.template_id) ??
    null
);
const rideTypeEditable = computed(() => workout.value?.planned_workout_id == null);
/** A planned-session host already shows the layout in its own summary. */
const taggedLayout = computed(() =>
  !props.hideDescription && taggedTemplate.value?.block_layout.nodes.length
    ? taggedTemplate.value.block_layout
    : null
);

const taggedSteps = computed(() => {
  const template = taggedTemplate.value;
  if (!template) return [];
  try {
    return expandBlockLayout(template.block_layout, {
      ftpWatts: effectiveThresholds.value?.ftp?.value ?? null,
      mapWatts: effectiveThresholds.value?.map?.value ?? null,
      totalDurationS: tt.totalDuration.value || null,
    });
  } catch {
    return [];
  }
});

/** A planned-session host owns the overlay (and reports compliance itself). */
const powerOverlay = computed(() => {
  if (props.blockLayoutOverlay) return props.blockLayoutOverlay;
  return taggedSteps.value.length ? buildBlockLayoutOverlay(taggedSteps.value) : null;
});

const taggedCompliance = computed(() => {
  if (props.blockLayoutOverlay || !taggedSteps.value.length) return null;
  const points = tt.track.value?.points;
  if (!points?.length) return null;
  return blockLayoutCompliance(taggedSteps.value, points);
});

const powerZonesRows = computed(() =>
  powerZoneRowsFromMap(effectiveThresholds.value?.map?.value ?? null)
);

const hrZonesRows = computed(() =>
  heartRateZoneRowsFromMax(effectiveThresholds.value?.hr_max?.value ?? null)
);

const powerDistributionThreshold = computed(() => {
  const threshold = effectiveThresholds.value?.map;
  if (!threshold || threshold.value == null) return null;
  return {
    label: "MAP",
    value: `${Math.round(threshold.value)} W`,
    date: formatIsoDay(threshold.effective_on),
  };
});

const heartRateDistributionThreshold = computed(() => {
  const threshold = effectiveThresholds.value?.hr_max;
  if (!threshold || threshold.value == null) return null;
  return {
    label: "HRmax",
    value: `${Math.round(threshold.value)} bpm`,
    date: formatIsoDay(threshold.effective_on),
  };
});

const powerZoneTimeDistribution = computed(() =>
  computePowerZoneTimes(powerPoints.value, powerZonesRows.value)
);
const hrZoneTimeDistribution = computed(() =>
  computeHrZoneTimes(heartRatePoints.value, hrZonesRows.value)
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
      key: "overview-layout",
      label: "Block layout",
      parentKey: "overview",
      disabled: !taggedLayout.value,
    },
    {
      key: "overview-map",
      label: "Map",
      parentKey: "overview",
      disabled: !workout.value,
    },
    {
      key: "overview-analysis",
      label: "Measurements",
      parentKey: "overview",
      disabled: !tt.track.value,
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
      key: "cadence",
      label: "Cadence",
      icon: "fa-solid fa-gauge-high",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide || !hasCadence.value,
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

async function loadComparisonSeries(
  target: Ref<ComparisonSeries[]>,
  id: string,
  fetchCurve: (
    athleteId: string,
    params: ReturnType<typeof timeWindowParams>
  ) => Promise<AthletePowerCurve>
) {
  const w = workout.value;
  if (!w) return;
  const token = pcToken;
  const index = target.value.findIndex((item) => item.id === id);
  if (index < 0) return;
  const series = target.value[index];
  const params = timeWindowParams(series.window);
  if (series.window.preset === "custom" && params.start == null) {
    target.value[index] = { ...series, data: null, loading: false, error: null };
    return;
  }
  target.value[index] = { ...series, loading: true, error: null };
  try {
    const data = await fetchCurve(w.athlete_id, params);
    if (token !== pcToken) return;
    const current = target.value.findIndex((item) => item.id === id);
    if (current < 0) return;
    target.value[current] = { ...target.value[current], data, loading: false, error: null };
  } catch (e) {
    if (token !== pcToken) return;
    const current = target.value.findIndex((item) => item.id === id);
    if (current < 0) return;
    target.value[current] = {
      ...target.value[current],
      data: null,
      loading: false,
      error: (e as Error).message,
    };
  }
}

async function loadPowerComparisonSeries(id: string) {
  await loadComparisonSeries(powerComparisonSeries, id, api.athletePowerCurve);
}

async function loadHrComparisonSeries(id: string) {
  await loadComparisonSeries(hrComparisonSeries, id, async (athleteId, params) =>
    mapAthleteHrCurve(await api.athleteHrCurve(athleteId, params))
  );
}

async function loadPowerCurves() {
  const w = workout.value;
  if (!w) return;
  const token = ++pcToken;
  pcLoading.value = true;
  pcError.value = null;
  void Promise.all([
    ...powerComparisonSeries.value.map((item) => loadPowerComparisonSeries(item.id)),
    ...hrComparisonSeries.value.map((item) => loadHrComparisonSeries(item.id)),
  ]);
  try {
    const ride = await api.ridePowerCurve(w.workout_id);
    if (token !== pcToken) return;
    ridePc.value = ride;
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

async function onCardSelect(key: string) {
  if (key === WORKSPACE_TAB) return;
  activeCard.value = key;
  const parentKey = workspaceItems.value.find((item) => item.key === key)?.parentKey;
  // Overview sections still live in its expandable pane.
  if (parentKey && parentKey !== WORKSPACE_TAB) {
    overviewCard.value?.expand();
    await nextTick();
    cards.value
      ?.querySelector<HTMLElement>(`#block-${key}`)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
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

async function loadTemplates() {
  if (props.hideDescription || templates.value.length > 0) return;
  try {
    templates.value = await api.workoutTemplates();
  } catch {
    templates.value = [];
  }
}

function startEditing() {
  const w = workout.value;
  if (!w) return;
  draftTitle.value = w.title ?? "";
  draftDescription.value = w.description;
  draftTemplateId.value = w.template_id;
  notesError.value = null;
  editing.value = true;
  void loadTemplates();
}

/** The title is edited in the host heading, so hosts follow the card's pen. */
function setTitle(value: string) {
  draftTitle.value = value;
}

async function save() {
  const w = workout.value;
  if (!w || saving.value) return;
  saving.value = true;
  notesError.value = null;
  try {
    workout.value = await api.patchWorkout(w.workout_id, {
      title: draftTitle.value.trim() || null,
      description: draftDescription.value,
      ...(rideTypeEditable.value ? { template_id: draftTemplateId.value } : {}),
    });
    editing.value = false;
    emit("changed");
  } catch (e) {
    notesError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

function onEditToggle() {
  if (editing.value) void save();
  else startEditing();
}

async function load() {
  const token = ++loadToken;
  pcToken += 1;
  loading.value = true;
  error.value = null;
  workout.value = null;
  athleteDetail.value = null;
  effectiveThresholds.value = null;
  ridePc.value = null;
  editing.value = false;
  notesError.value = null;
  powerComparisonSeries.value = defaultComparisonSeries();
  hrComparisonSeries.value = defaultComparisonSeries();
  pcError.value = null;
  powerView.value = "ride";
  heartRateView.value = "ride";
  cadenceView.value = "ride";
  powerRange.value = null;
  heartRateRange.value = null;
  cadenceRange.value = null;
  activeCard.value = null;
  try {
    const nextWorkout = await api.workout(Number(props.workoutId));
    if (token !== loadToken) return;
    workout.value = nextWorkout;
    if (nextWorkout) {
      void loadTemplates();
      if (nextWorkout.ride) void loadPowerCurves();
      try {
        const [athleteResult, thresholdResult] = await Promise.allSettled([
          api.athlete(nextWorkout.athlete_id),
          nextWorkout.workout_day
            ? api.effectiveThresholds(nextWorkout.athlete_id, nextWorkout.workout_day)
            : Promise.resolve(null),
        ]);
        if (token !== loadToken) return;
        athleteDetail.value = athleteResult.status === "fulfilled" ? athleteResult.value : null;
        effectiveThresholds.value =
          thresholdResult.status === "fulfilled" ? thresholdResult.value : null;
      } catch {
        if (token !== loadToken) return;
        athleteDetail.value = null;
        effectiveThresholds.value = null;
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

function onChartHover(t: number | null) {
  tt.hoverT.value = t;
}

onMounted(load);
onBeforeUnmount(() => {
  if (!props.embedded) clearCrumb();
});

watch(() => props.workoutId, load);
watch([workout, athleteDetail, headline, viewMode], updateCrumb);
watch(activityWhenLabel, (label) => emit("when", label), { immediate: true });
watch(editing, (value) => emit("update:editing", value));
watch(titleEditable, (value) => emit("update:editable", value), { immediate: true });
watch(displayTitle, (value) => emit("update:title", value), { immediate: true });

defineExpose({ save, setTitle });
</script>

<template>
  <component :is="embedded ? 'div' : WorkspaceLayout" v-bind="shellProps">
    <template v-if="!embedded" #heading>
      <input
        v-if="editing"
        class="title-input"
        aria-label="Title"
        placeholder="Untitled"
        :value="draftTitle"
        @input="setTitle(($event.target as HTMLInputElement).value)"
      />
      <span v-else :class="{ 'heading-title': titleEditable }">{{ headline }}</span>
    </template>
    <div class="workout" :class="{ page: !embedded }">
      <p v-if="loading" class="state">Loading…</p>
      <p v-else-if="error" class="state error">{{ error }}</p>

      <div v-else-if="workout && m" ref="cards" class="cards">
        <ExpandableCard
          id="card-overview"
          ref="overviewCard"
          title="Overview"
          icon="fa-solid fa-circle-info"
        >
          <template v-if="!hideDescription" #actions>
            <button
              type="button"
              class="summary-toggle"
              :aria-label="editing ? 'Done editing' : 'Edit'"
              :title="editing ? 'Done' : 'Edit'"
              :disabled="saving"
              @click="onEditToggle"
            >
              <i :class="editing ? 'fa-solid fa-check' : 'fa-solid fa-pen'" aria-hidden="true" />
            </button>
          </template>
          <div class="overview-main">
            <div>
              <WorkoutOverviewNotes
                v-if="!hideDescription || workout.coach_comments"
                :description="
                  hideDescription ? null : editing ? draftDescription : workout.description
                "
                :coach-comments="workout.coach_comments"
                :template-id="editing ? draftTemplateId : workout.template_id"
                :template-name="workout.template_name"
                :template-group="workout.template_group"
                :templates="templates"
                :editing="editing"
                :show-type="!hideDescription"
                :type-editable="rideTypeEditable"
                @update:description="draftDescription = $event"
                @update:template-id="draftTemplateId = $event"
              />
              <p v-if="notesError" class="notes-error" role="alert">{{ notesError }}</p>
            </div>

            <div class="overview-stats">
              <div class="stats-inline">
                <div class="stats-big">
                  <div class="stat-big">
                    <div class="value">{{ fmtKm(m.distance_m, 2) }}</div>
                    <div class="label">Distance</div>
                  </div>
                  <div class="stat-big">
                    <div class="value">{{ fmtSecondsAsHMS(m.elapsed_s) }}</div>
                    <div class="label">Moving Time</div>
                  </div>
                  <div class="stat-big">
                    <div class="value">{{ fmtMeters(m.elevation_m) }}</div>
                    <div class="label">Elevation</div>
                  </div>
                  <div class="stat-big">
                    <div class="value accent">{{ fmtNumber(m.tss, 0) }}</div>
                    <div class="label">TSS <MetricHint metric="tss" /></div>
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
                    <div class="label">IF <MetricHint metric="if" /></div>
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
              <section v-if="taggedLayout" id="block-overview-layout" class="overview-section">
                <h2>Block layout</h2>
                <WorkoutBlockLayoutReadout
                  :block-layout="taggedLayout"
                  :group="workout.template_group"
                  :ftp-watts="effectiveThresholds?.ftp?.value"
                  :map-watts="effectiveThresholds?.map?.value"
                />
              </section>

              <section id="block-overview-map" class="overview-section">
                <h2>Map</h2>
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
              </section>

              <section
                v-if="tt.track.value"
                id="block-overview-analysis"
                class="overview-section plots"
              >
                <h2>Measurements</h2>
                <ResizablePlot
                  storage-key="workout-overview-measurements"
                  label="Resize measurements height"
                >
                  <CombinedChart
                    :points="tt.track.value.points"
                    :available-metrics="tt.track.value.available_metrics"
                    @hover="onChartHover"
                  />
                </ResizablePlot>
              </section>
            </div>
          </template>
        </ExpandableCard>

        <ExpandableCard v-if="workout.ride" id="card-power" title="Power" icon="fa-solid fa-bolt">
          <template v-if="powerRange" #title-extra>
            <RangeSelectionBadge
              metric="Power"
              :start="powerRange.start"
              :end="powerRange.end"
              @clear="powerRange = null"
            />
          </template>
          <template #actions>
            <div class="segmented" role="tablist" aria-label="Power view">
              <button
                id="power-view-ride"
                type="button"
                class="segmented-btn"
                :class="{ active: powerView === 'ride' }"
                role="tab"
                :aria-selected="powerView === 'ride'"
                aria-controls="power-panel-ride"
                @click="powerView = 'ride'"
              >
                Ride curve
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
              <button
                id="power-view-meanmax"
                type="button"
                class="segmented-btn"
                :class="{ active: powerView === 'meanmax' }"
                role="tab"
                :aria-selected="powerView === 'meanmax'"
                aria-controls="power-panel-meanmax"
                @click="powerView = 'meanmax'"
              >
                Mean max
              </button>
            </div>
          </template>

          <p v-if="tt.loading.value" class="empty text-muted">Loading power data…</p>
          <p v-else-if="tt.error.value" class="empty error">{{ tt.error.value }}</p>
          <div
            v-else-if="powerView === 'ride'"
            id="power-panel-ride"
            role="tabpanel"
            aria-labelledby="power-view-ride"
          >
            <p v-if="!hasPower" class="empty text-muted">No power samples for this activity.</p>
            <template v-else>
              <p v-if="taggedCompliance != null" class="overlay-note">
                {{ workout.template_name }} targets ·
                <strong>{{ Math.round(taggedCompliance * 100) }}% in band</strong>
              </p>
              <ResizablePlot storage-key="workout-power-ride" label="Resize power curve height">
                <MetricChart
                  :title="powerSpec.label"
                  :color-token="powerSpec.colorToken"
                  :fill-color-token="powerSpec.fillToken"
                  :unit="powerSpec.unit"
                  :xs="fullTrackPoints.map((point) => point.t ?? 0)"
                  :ys="fullTrackPoints.map(powerSpec.accessor)"
                  :overlay-xs="powerOverlay?.xs"
                  :overlay-ys="powerOverlay?.ys"
                  overlay-label="Block layout"
                  :total-duration="tt.totalDuration.value"
                  :range="powerRange"
                  :height="METRIC_CHART_HEIGHT"
                  @hover="onChartHover"
                  @update:range="powerRange = $event"
                />
              </ResizablePlot>
            </template>
          </div>
          <div
            v-else-if="powerView === 'distribution'"
            id="power-panel-distribution"
            role="tabpanel"
            aria-labelledby="power-view-distribution"
          >
            <p v-if="powerZonesRows.length === 0" class="empty text-muted">
              No MAP history is available for this workout date.
            </p>
            <PowerZoneDistributionTable
              v-else
              :title="powerSpec.label"
              :threshold-label="powerDistributionThreshold?.label"
              :threshold-value="powerDistributionThreshold?.value"
              :threshold-date="powerDistributionThreshold?.date"
              :rows="powerZoneTimeDistribution.rows"
              :total-seconds="powerZoneTimeDistribution.totalSeconds"
            />
          </div>
          <div v-else id="power-panel-meanmax" role="tabpanel" aria-labelledby="power-view-meanmax">
            <p v-if="!powerRange && pcLoading" class="empty">Loading power curves…</p>
            <p v-else-if="!powerRange && pcError" class="empty error">{{ pcError }}</p>
            <ResizablePlot
              v-else-if="powerRideCurve"
              storage-key="workout-power-mean-max"
              label="Resize mean max power height"
            >
              <WorkoutMeanMaxChart
                title="Mean Max Power"
                unit="W"
                :ride="powerRideCurve"
                :ride-range="powerRideCurveRange"
                :windows="powerComparisonWindows"
                :series="powerChartComparisonSeries"
                allow-comparisons
                @update:windows="powerComparisonWindows = $event"
              />
            </ResizablePlot>
            <p v-else class="empty text-muted">No power samples for a mean-max curve.</p>
          </div>
        </ExpandableCard>

        <ExpandableCard
          v-if="workout.ride"
          id="card-heart-rate"
          title="Heart rate"
          icon="fa-solid fa-heart-pulse"
        >
          <template v-if="heartRateRange" #title-extra>
            <RangeSelectionBadge
              metric="Heart rate"
              :start="heartRateRange.start"
              :end="heartRateRange.end"
              @clear="heartRateRange = null"
            />
          </template>
          <template #actions>
            <div class="segmented" role="tablist" aria-label="Heart-rate view">
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: heartRateView === 'ride' }"
                @click="heartRateView = 'ride'"
              >
                Ride curve
              </button>
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: heartRateView === 'distribution' }"
                @click="heartRateView = 'distribution'"
              >
                Distribution
              </button>
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: heartRateView === 'meanmax' }"
                @click="heartRateView = 'meanmax'"
              >
                Mean max
              </button>
            </div>
          </template>

          <p v-if="tt.loading.value" class="empty text-muted">Loading heart-rate data…</p>
          <p v-else-if="tt.error.value" class="empty error">{{ tt.error.value }}</p>
          <ResizablePlot
            v-else-if="heartRateView === 'ride' && hasHeartRate"
            storage-key="workout-heart-rate-ride"
            label="Resize heart-rate curve height"
          >
            <MetricChart
              :title="heartRateSpec.label"
              :color-token="heartRateSpec.colorToken"
              :fill-color-token="heartRateSpec.fillToken"
              :unit="heartRateSpec.unit"
              :xs="fullTrackPoints.map((point) => point.t ?? 0)"
              :ys="fullTrackPoints.map(heartRateSpec.accessor)"
              :total-duration="tt.totalDuration.value"
              :range="heartRateRange"
              :height="METRIC_CHART_HEIGHT"
              @hover="onChartHover"
              @update:range="heartRateRange = $event"
            />
          </ResizablePlot>
          <p v-else-if="heartRateView === 'ride'" class="empty text-muted">
            No heart-rate samples for this activity.
          </p>
          <template v-else-if="heartRateView === 'distribution'">
            <p v-if="hrZonesRows.length === 0" class="empty text-muted">
              No HRmax history is available for this workout date.
            </p>
            <PowerZoneDistributionTable
              v-else
              :title="heartRateSpec.label"
              :threshold-label="heartRateDistributionThreshold?.label"
              :threshold-value="heartRateDistributionThreshold?.value"
              :threshold-date="heartRateDistributionThreshold?.date"
              :rows="hrZoneTimeDistribution.rows"
              :total-seconds="hrZoneTimeDistribution.totalSeconds"
              range-column-label="Heart-rate range"
              :bar-color-token="heartRateSpec.colorToken"
              empty-message="No heart-rate samples with timing in this track window."
            />
          </template>
          <ResizablePlot
            v-else-if="rideHrCurve"
            storage-key="workout-heart-rate-mean-max"
            label="Resize mean max heart-rate height"
          >
            <WorkoutMeanMaxChart
              title="Mean Max Heart Rate"
              unit="bpm"
              :ride="rideHrCurve"
              :ride-range="heartRateRideCurveRange"
              :windows="hrComparisonWindows"
              :series="hrChartComparisonSeries"
              allow-comparisons
              @update:windows="hrComparisonWindows = $event"
            />
          </ResizablePlot>
          <p v-else class="empty text-muted">No heart-rate samples for a mean-max curve.</p>
        </ExpandableCard>

        <ExpandableCard
          v-if="workout.ride && hasCadence"
          id="card-cadence"
          title="Cadence"
          icon="fa-solid fa-gauge-high"
        >
          <template v-if="cadenceRange" #title-extra>
            <RangeSelectionBadge
              metric="Cadence"
              :start="cadenceRange.start"
              :end="cadenceRange.end"
              @clear="cadenceRange = null"
            />
          </template>
          <template #actions>
            <div class="segmented" role="tablist" aria-label="Cadence view">
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: cadenceView === 'ride' }"
                @click="cadenceView = 'ride'"
              >
                Ride curve
              </button>
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: cadenceView === 'distribution' }"
                @click="cadenceView = 'distribution'"
              >
                Distribution
              </button>
            </div>
          </template>

          <ResizablePlot
            v-if="cadenceView === 'ride'"
            storage-key="workout-cadence-ride"
            label="Resize cadence curve height"
          >
            <MetricChart
              :title="cadenceSpec.label"
              :color-token="cadenceSpec.colorToken"
              :fill-color-token="cadenceSpec.fillToken"
              :unit="cadenceSpec.unit"
              :xs="fullTrackPoints.map((point) => point.t ?? 0)"
              :ys="fullTrackPoints.map(cadenceSpec.accessor)"
              :total-duration="tt.totalDuration.value"
              :range="cadenceRange"
              :height="METRIC_CHART_HEIGHT"
              @hover="onChartHover"
              @update:range="cadenceRange = $event"
            />
          </ResizablePlot>
          <ResizablePlot
            v-else
            storage-key="workout-cadence-distribution"
            label="Resize cadence distribution height"
          >
            <MetricDistribution
              :title="cadenceSpec.label"
              :values="cadencePoints.map(cadenceSpec.accessor)"
              :color-token="cadenceSpec.colorToken"
              :fill-color-token="cadenceSpec.strongFillToken"
              :unit="cadenceSpec.unit"
              :height="METRIC_CHART_HEIGHT"
              bin-mode="uniform"
            />
          </ResizablePlot>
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
  padding: var(--numbers-20) 0;
}

.state {
  padding: var(--numbers-32);
  color: var(--content-tertiary);
}

.state.error {
  color: var(--content-negative);
}

.cards {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

/* ---- Overview body: notes and summary stats share the row equally ---- */
.overview-main {
  display: grid;
  align-items: stretch;
  gap: var(--numbers-16) var(--numbers-20);
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}

.overview-stats {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--numbers-10);
}

.notes-error {
  margin: var(--numbers-8) 0 0;
  color: var(--content-negative);
  font-size: var(--text-size-body-compact);
}

.overlay-note {
  margin: 0 0 var(--numbers-8);
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.overlay-note strong {
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
}

.heading-title {
  text-decoration: underline;
  text-decoration-color: var(--color-brand);
  text-decoration-thickness: var(--stroke-width-lg);
  text-underline-offset: var(--numbers-4);
}

.summary-toggle {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
}

.summary-toggle:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.summary-toggle:hover:not(:disabled) {
  color: var(--color-brand);
}

/* ---- Big / sub stats: first row = big block, second row = sub block ---- */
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
  gap: var(--numbers-6) var(--numbers-6);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stats-inline .stats-sub {
  display: grid;
  padding: var(--numbers-12) 0 0;
  margin: 0;
  gap: var(--numbers-4) var(--numbers-6);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stat-big {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-1);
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

.stat-big .label {
  display: inline-flex;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-md);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-4);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.stat-sub {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-1);
}

.stat-sub .value {
  font-size: var(--text-size-base);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-medium);
}

.stat-sub .label {
  display: inline-flex;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-4);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.stats-inline .stat-big,
.stats-inline .stat-sub {
  min-width: 0;
  text-align: center;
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

/* ---- Overview "See more": map and plots ---- */
.overview-details {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-22);
}

.overview-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.overview-section h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.map-block {
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-muted);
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
  padding: var(--numbers-4) 0;
  color: var(--content-primary);
  font-weight: var(--font-weight-medium);
  text-align: right;
}

.ride-table thead th {
  padding-bottom: var(--numbers-4);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  color: var(--content-tertiary);
  font-size: var(--text-size-micro);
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

/* ---- Analysis plots ---- */
.plots {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-14);
}

.segmented {
  display: inline-flex;
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.segmented-btn {
  padding: var(--numbers-6) var(--numbers-10);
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
  .overview-main {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (width <= 640px) {
  .map-block :deep(.route-map) {
    min-height: 240px;
  }
}

/* Below this, four columns squeeze the base size down far enough that the
 * derived sub value collapses to the size of its own label, so trade columns
 * for width: doubling the cell width roughly doubles the base coefficient.
 * The `-sm` derivation is restated because a derived property reads the base as
 * of its own declaration, so the root one still holds `4.6cqi`.
 * The container cannot be the subject of its own query, hence the two grids. */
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
