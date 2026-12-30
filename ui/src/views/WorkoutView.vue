<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type Ref } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import { useRouter } from "vue-router";
import {
  api,
  type AthleteDetail,
  type AthleteHrCurve,
  type AthletePmc,
  type BlockLayout,
  type WorkoutDetail,
  type RidePowerCurve,
  type RideWPrimeBalance,
  type AthletePowerCurve,
  type EffectiveThreshold,
  type EffectiveThresholds,
  type TrackPoint,
  type WorkoutTemplate,
} from "../lib/api";
import { meanMaxCurve } from "../lib/meanMax";
import {
  blockLayoutCadenceOverlay as buildBlockLayoutCadenceOverlay,
  blockLayoutCadenceOverlayFromLaps as buildBlockLayoutCadenceOverlayFromLaps,
  blockLayoutOverlay as buildBlockLayoutOverlay,
  blockLayoutOverlayFromLaps as buildBlockLayoutOverlayFromLaps,
  expandBlockLayout,
  extendBlockLayoutPowerOverlay,
  fallbackBlockLayout,
} from "../lib/blockLayout";
import {
  POWER_CURVE_WINDOW_COLORS,
  defaultPowerCurveWindows,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import { formatIsoDay, todayIso } from "../lib/timeWindow";
import {
  afterWorkToLevel,
  clampAfterWorkToMax,
  effortQueryParams,
  snapAfterWork,
  type EffortQueryParams,
} from "../lib/effort";
import { currentPmcPoint } from "../lib/pmc";
import { fmtActivityWhen, fmtPowerWithWeight, hasPositiveWeight } from "../lib/format";
import { workoutOverviewStats } from "../lib/workoutOverviewStats";
import { METRIC_SPECS, fmtChartTime, type MetricSpec } from "../lib/metrics";
import {
  hrAnchorDatesFromEffective,
  hrAnchorsFromAthlete,
  hrAnchorsFromEffective,
  powerAnchorDatesFromEffective,
  powerAnchorsFromAthlete,
  powerAnchorsFromEffective,
  resolveHrZones,
  resolvePowerZones,
} from "../lib/zones";
import { computeHrZoneTimes, computePowerZoneTimes } from "../lib/powerZoneTimeDistribution";
import { rollingMean } from "../lib/track";
import { useTrack } from "../lib/useTrack";
import LapTable from "../components/LapTable.vue";
import LapAnalysisBar, {
  type LapAnalysisSegment,
  type LapSource,
} from "../components/LapAnalysisBar.vue";
import RouteMap from "../components/RouteMap.vue";
import MetricChart from "../components/MetricChart.vue";
import type { ChartXDomain } from "../components/ChartAxisToggle.vue";
import MetricDistribution from "../components/MetricDistribution.vue";
import PowerZoneDistributionTable from "../components/PowerZoneDistributionTable.vue";
import ExpandableCard from "../components/ExpandableCard.vue";
import RangeSelectionBadge from "../components/RangeSelectionBadge.vue";
import RideOverviewStats from "../components/RideOverviewStats.vue";
import PowerUnitToggle from "../components/PowerUnitToggle.vue";
import ResizablePlot from "../components/ResizablePlot.vue";
import RideWPrimeCard from "../components/RideWPrimeCard.vue";
import BlockLayoutEditor from "../components/BlockLayoutEditor.vue";
import WorkoutMeanMaxChart from "../components/WorkoutMeanMaxChart.vue";
import WorkoutOverviewNotes from "../components/WorkoutOverviewNotes.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import CompactRideCurves, { type CompactCurve } from "../components/CompactRideCurves.vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import { usePowerUnit } from "../composables/usePowerUnit";
import { currentUser, resolveViewMode, viewMode } from "../lib/auth";
import { useCurveSeries, type CurveSeries } from "./useCurveSeries";
import { useCompactRide, type CompactCurveKey, type RideView } from "./useCompactRide";

const props = defineProps<{
  workoutId: string;
  /** Rendered inside another page (drawer, planned session): no breadcrumb of
   * our own, no workspace shell, and the host owns the scroll. */
  embedded?: boolean;
  /** Nested under a planned session: hide ride-type duplication, keep metadata edit. */
  embeddedInPlan?: boolean;
  /** Planned session already owns the fused overview card. */
  omitOverview?: boolean;
  blockLayoutOverlay?: { xs: number[]; ys: (number | null)[] } | null;
  cadenceBlockLayoutOverlay?: { xs: number[]; ys: (number | null)[] } | null;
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
const { perKg: storedPowerPerKg } = usePowerUnit();
const {
  view: storedRideView,
  hiddenCurves,
  overviewOpen: compactOverviewOpen,
  curvesOpen: compactCurvesOpen,
} = useCompactRide();
const tt = useTrack(() => Number(props.workoutId));

const workout = ref<WorkoutDetail | null>(null);
const athleteDetail = ref<AthleteDetail | null>(null);
const glancePmcData = ref<AthletePmc | null>(null);
/** Thresholds in force today, dating the stored values in the workspace panel. */
const currentThresholds = ref<EffectiveThresholds | null>(null);
const effectiveThresholds = ref<EffectiveThresholds | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
type MetricView = "ride" | "distribution" | "meanmax" | "wprime";
type HeartRateView = Exclude<MetricView, "wprime">;
type CadenceView = "ride" | "distribution";
type LapsView = "device" | "detected";
type TrackRange = { start: number; end: number } | null;
type MetricSmoothing = 1 | 5 | 30;
const powerView = ref<MetricView>("ride");
const powerSmoothing = ref<MetricSmoothing>(1);
const heartRateView = ref<HeartRateView>("ride");
const heartRateSmoothing = ref<MetricSmoothing>(1);
const cadenceView = ref<CadenceView>("ride");
const cadenceSmoothing = ref<MetricSmoothing>(1);
const elevationSmoothing = ref<MetricSmoothing>(1);
const lapsView = ref<LapsView>("detected");
const powerRange = ref<TrackRange>(null);
const heartRateRange = ref<TrackRange>(null);
const cadenceRange = ref<TrackRange>(null);
const compactRange = ref<TrackRange>(null);
const powerLapSource = ref<LapSource>("detected");
const heartRateLapSource = ref<LapSource>("detected");
const cadenceLapSource = ref<LapSource>("detected");
const powerLapIndex = ref<number | null>(null);
const heartRateLapIndex = ref<number | null>(null);
const cadenceLapIndex = ref<number | null>(null);
type PlotArea = { left: number; right: number } | null;
/** Reported by each ride chart, so its lap selector lines up with the x-axis. */
const powerPlotArea = ref<PlotArea>(null);
const heartRatePlotArea = ref<PlotArea>(null);
const cadencePlotArea = ref<PlotArea>(null);
const powerXDomain = ref<ChartXDomain>("distance");
const heartRateXDomain = ref<ChartXDomain>("distance");
const cadenceXDomain = ref<ChartXDomain>("distance");
const elevationXDomain = ref<ChartXDomain>("distance");
const activeCard = ref<string | null>("overview");
const ridePc = ref<RidePowerCurve | null>(null);
/** Total work of the ride, normalized to canonical kJ. */
const rideTotalWorkKj = ref<number | null>(null);
const rideAfterWork = ref(0);
const pcLoading = ref(false);
const pcError = ref<string | null>(null);
const wPrimeBalance = ref<RideWPrimeBalance | null>(null);
const wPrimeLoading = ref(false);
const wPrimeError = ref<string | null>(null);
let wPrimeToken = 0;
const powerComparisonLoaded = ref(false);
const hrComparisonLoaded = ref(false);
const rideLoading = ref(false);
let loadToken = 0;
let pcToken = 0;
let rideToken = 0;
let selectToken = 0;
let cancelExpansionWait: (() => void) | null = null;
let scrollspyObserver: IntersectionObserver | null = null;
let scrollspyScrollRoot: HTMLElement | null = null;
let scrollspyVisible = new Set<Element>();
let scrollspyElements: HTMLElement[] = [];

const workspace = ref<InstanceType<typeof WorkspaceLayout> | null>(null);
const cards = ref<HTMLElement | null>(null);
type CardRef = InstanceType<typeof ExpandableCard> | null;
const overviewCard = ref<CardRef>(null);
const powerCard = ref<CardRef>(null);
const heartRateCard = ref<CardRef>(null);
const cadenceCard = ref<CardRef>(null);
const compactCurvesCard = ref<InstanceType<typeof CompactRideCurves> | null>(null);
/** Cards whose submenu entries live behind their "See more" pane. */
const expandableCards = computed<Record<string, CardRef>>(() => ({
  overview: overviewCard.value,
  power: powerCard.value,
  "heart-rate": heartRateCard.value,
  cadence: cadenceCard.value,
}));
const templates = ref<WorkoutTemplate[]>([]);
const editing = ref(false);
const saving = ref(false);
const notesError = ref<string | null>(null);
const draftDescription = ref<string | null>(null);
const draftTemplateId = ref<string | null>(null);
const draftTitle = ref("");
const draftBlockLayout = ref<BlockLayout | null>(null);
/** The layout as it was last persisted; an untouched draft is not sent. */
let layoutBaseline = "";
/** Layout fields publish on every keystroke, so autosaves wait for a pause. */
const LAYOUT_AUTOSAVE_MS = 500;
let layoutSaveTimer: ReturnType<typeof setTimeout> | null = null;

/** Shared plot height (px) for each card's primary raw trace. */
const METRIC_CHART_HEIGHT = 240;
/** The workspace shell has a single, static tab; the cards are its entries. */
const WORKSPACE_TAB = "workout";

function defaultComparisonWindows(): PowerCurveWindow[] {
  return defaultPowerCurveWindows().map((item) => ({
    ...item,
    color: POWER_CURVE_WINDOW_COLORS[1],
  }));
}

const headline = computed(() => {
  const w = workout.value;
  if (!w) return "";
  return w.title || w.sport || `Workout #${w.workout_id}`;
});

/** A planned-session host owns the heading, so it hides the pen with the notes. */
const titleEditable = computed(() => workout.value != null);
/** Hosts render the title, so they need the draft while the pen is open. */
const displayTitle = computed(() => (editing.value ? draftTitle.value : headline.value));

const activityWhenLabel = computed(() =>
  workout.value ? fmtActivityWhen(workout.value.ride?.start_time, workout.value.workout_day) : ""
);

const m = computed(() => (workout.value ? workoutOverviewStats(workout.value) : null));
const compactView = computed(() => !props.embedded && storedRideView.value === "compact");
const ridePowerPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(workout.value?.weight_kg)
);
const workspacePowerPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(athleteDetail.value?.weight_kg)
);

const deviceLaps = computed(() => workout.value?.ride?.laps ?? []);
const detectedLaps = computed(() => {
  const track = tt.track.value;
  if (!track?.layout_matched) return [];
  return track.detected_laps ?? [];
});
const deviceAnalysisLaps = computed((): LapAnalysisSegment[] => {
  const times = tt.track.value?.laps ?? [];
  if (!times.length) return [];
  const summaries = workout.value?.ride?.laps ?? [];
  const segments: LapAnalysisSegment[] = [];
  for (let i = 0; i < times.length; i++) {
    const start = times[i].start_t;
    const end = times[i].end_t;
    if (start == null || end == null || end <= start) continue;
    // Device laps carry no prescription, so each one is simply its own colour.
    segments.push({
      start,
      end,
      group: segments.length,
      normalizedPower: summaries[i]?.normalized_power ?? null,
    });
  }
  return segments;
});
const detectedAnalysisLaps = computed((): LapAnalysisSegment[] =>
  detectedLaps.value.flatMap((lap) => {
    const start = lap.start_t;
    const end = lap.end_t;
    if (start == null || end == null || end <= start) return [];
    return [{ start, end, group: lap.step_group ?? null, normalizedPower: lap.normalized_power }];
  })
);
const showLaps = computed(() => Boolean(workout.value?.ride));
const activeLapsView = computed<LapsView>(() => {
  if (lapsView.value === "device" && deviceLaps.value.length) return "device";
  if (detectedLaps.value.length) return "detected";
  if (deviceLaps.value.length) return "device";
  return "detected";
});
const visibleLaps = computed(() =>
  activeLapsView.value === "detected" ? detectedLaps.value : deviceLaps.value
);
const powerSpec = METRIC_SPECS.find((spec) => spec.key === "power")!;
const heartRateSpec = METRIC_SPECS.find((spec) => spec.key === "hr")!;
const cadenceSpec = METRIC_SPECS.find((spec) => spec.key === "cadence")!;
const elevationSpec = METRIC_SPECS.find((spec) => spec.key === "alt")!;
const fullTrackPoints = computed(() => tt.track.value?.points ?? []);
const trackSeries = computed(() => tt.series.value);
const analysisXs = computed(() => trackSeries.value.times);
const analysisDistanceXs = computed(() => trackSeries.value.distanceSamples);
const powerYs = computed(() => trackSeries.value.power);
const smoothedPowerYs = computed(() =>
  powerSmoothing.value === 1
    ? powerYs.value
    : rollingMean(analysisXs.value, powerYs.value, powerSmoothing.value)
);
const heartRateYs = computed(() => trackSeries.value.hr);
const smoothedHeartRateYs = computed(() =>
  heartRateSmoothing.value === 1
    ? heartRateYs.value
    : rollingMean(analysisXs.value, heartRateYs.value, heartRateSmoothing.value)
);
const cadenceYs = computed(() => trackSeries.value.cadence);
const smoothedCadenceYs = computed(() =>
  cadenceSmoothing.value === 1
    ? cadenceYs.value
    : rollingMean(analysisXs.value, cadenceYs.value, cadenceSmoothing.value)
);
const elevationYs = computed(() => trackSeries.value.alt);
const smoothedElevationYs = computed(() =>
  elevationSmoothing.value === 1
    ? elevationYs.value
    : rollingMean(analysisXs.value, elevationYs.value, elevationSmoothing.value)
);
const hasPower = computed(() => tt.track.value?.available_metrics.includes("power") ?? false);
const hasHeartRate = computed(() => tt.track.value?.available_metrics.includes("hr") ?? false);
const hasCadence = computed(() => tt.track.value?.available_metrics.includes("cadence") ?? false);
const hasElevation = computed(() => tt.track.value?.available_metrics.includes("alt") ?? false);
const compactCurves = computed<CompactCurve[]>(() => {
  if (!workout.value?.ride) return [];
  const available: Record<MetricSpec["key"], boolean> = {
    alt: hasElevation.value,
    power: hasPower.value,
    hr: hasHeartRate.value,
    cadence: hasCadence.value,
  };
  const series: Record<MetricSpec["key"], (number | null)[]> = {
    alt: elevationYs.value,
    power: powerYs.value,
    hr: heartRateYs.value,
    cadence: cadenceYs.value,
  };
  return [elevationSpec, powerSpec, heartRateSpec, cadenceSpec].flatMap((spec) =>
    available[spec.key]
      ? [
          {
            key: spec.key,
            title: spec.label,
            unit: spec.unit,
            icon: spec.icon,
            colorToken: spec.colorToken,
            fillColorToken: spec.fillToken,
            ys: series[spec.key],
          },
        ]
      : []
  );
});

function analysisLapsFor(source: LapSource): LapAnalysisSegment[] {
  const detected = detectedAnalysisLaps.value;
  const device = deviceAnalysisLaps.value;
  if (source === "device" && device.length) return device;
  if (detected.length) return detected;
  return device;
}

function rangeFromLap(source: LapSource, index: number | null): TrackRange {
  if (index == null) return null;
  const lap = analysisLapsFor(source)[index];
  if (!lap) return null;
  return { start: lap.start, end: lap.end };
}

function matchingLapIndex(source: LapSource, range: TrackRange): number | null {
  if (!range) return null;
  const index = analysisLapsFor(source).findIndex(
    (lap) => Math.abs(lap.start - range.start) < 0.5 && Math.abs(lap.end - range.end) < 0.5
  );
  return index >= 0 ? index : null;
}

function bindLapCard(source: Ref<LapSource>, index: Ref<number | null>, range: Ref<TrackRange>) {
  return {
    onSource(next: LapSource) {
      source.value = next;
      index.value = null;
      range.value = null;
    },
    onIndex(next: number | null) {
      index.value = next;
      range.value = rangeFromLap(source.value, next);
    },
    onRange(next: TrackRange) {
      range.value = next;
      index.value = matchingLapIndex(source.value, next);
    },
    clear() {
      range.value = null;
      index.value = null;
    },
    /** Collapsing the Analysis pane hands the card back to the full ride. */
    onExpanded(open: boolean) {
      if (open) return;
      range.value = null;
      index.value = null;
    },
  };
}

const powerLap = bindLapCard(powerLapSource, powerLapIndex, powerRange);
const heartRateLap = bindLapCard(heartRateLapSource, heartRateLapIndex, heartRateRange);
const cadenceLap = bindLapCard(cadenceLapSource, cadenceLapIndex, cadenceRange);

function onCardExpanded() {
  void nextTick(refreshScrollspy);
}

function onPowerExpanded(open: boolean) {
  powerLap.onExpanded(open);
  onCardExpanded();
}

function onHeartRateExpanded(open: boolean) {
  heartRateLap.onExpanded(open);
  onCardExpanded();
}

function onCadenceExpanded(open: boolean) {
  cadenceLap.onExpanded(open);
  onCardExpanded();
}

function pointsInRange(range: TrackRange): TrackPoint[] {
  if (!range) return fullTrackPoints.value;
  return fullTrackPoints.value.filter(
    (point) => point.t != null && point.t >= range.start && point.t <= range.end
  );
}

const powerPoints = computed(() => pointsInRange(powerRange.value));
const heartRatePoints = computed(() => pointsInRange(heartRateRange.value));
const cadencePoints = computed(() => pointsInRange(cadenceRange.value));
const cadenceValues = computed(() => cadencePoints.value.map(cadenceSpec.accessor));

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

const powerCurveError = computed<string | null>(() => {
  const parts: string[] = [];
  if (!powerRange.value && pcError.value) parts.push(`This ride: ${pcError.value}`);
  if (powerComparisonError.value) parts.push(powerComparisonError.value);
  return parts.length > 0 ? parts.join(" · ") : null;
});

const powerCurveHasPoints = computed(
  () =>
    (powerRideCurve.value?.points.length ?? 0) > 0 ||
    powerChartComparisonSeries.value.some((series) => series.points.length > 0)
);

const powerCurvePlaceholder = computed<string | null>(() => {
  if (powerCurveHasPoints.value) return null;
  if (!powerRange.value && (pcLoading.value || tt.loading.value)) return "Loading power curves…";
  if (powerCurveError.value) return powerCurveError.value;
  return "No power samples for a mean-max curve.";
});

const hrCurveHasPoints = computed(
  () =>
    (rideHrCurve.value?.points.length ?? 0) > 0 ||
    hrChartComparisonSeries.value.some((series) => series.points.length > 0)
);

const hrCurvePlaceholder = computed<string | null>(() => {
  if (hrCurveHasPoints.value) return null;
  return hrComparisonError.value ?? "No heart-rate samples for a mean-max curve.";
});

const rideTotalWorkCurrent = computed(() => {
  const kj = rideTotalWorkKj.value;
  if (kj == null) return null;
  const weight = workout.value?.weight_kg;
  return ridePowerPerKg.value && hasPositiveWeight(weight) ? kj / weight : kj;
});

const rideEffortMaxWork = computed(() => {
  const history = powerComparisonSeries.value.find((item) => item.data?.history_max_work != null)
    ?.data?.history_max_work;
  return history ?? rideTotalWorkCurrent.value ?? null;
});

function onRideAfterWork(afterWork: number) {
  rideAfterWork.value = afterWork;
  void loadRidePowerCurve();
}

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

const powerComparisonCurves = useCurveSeries<AthletePowerCurve>({
  sourceId: () => workout.value?.athlete_id,
  fetchCurve: (athleteId, params) => api.athletePowerCurve(athleteId, params),
  initial: defaultComparisonWindows,
  effort: true,
  includePerKg: "whenTrue",
  perKg: () => ridePowerPerKg.value,
  weightKg: () => workout.value?.weight_kg,
  maxWork: (data) => data.max_work,
  labelEachError: () => true,
});
const hrComparisonCurves = useCurveSeries<AthletePowerCurve>({
  sourceId: () => workout.value?.athlete_id,
  fetchCurve: async (athleteId, params) =>
    mapAthleteHrCurve(await api.athleteHrCurve(athleteId, params)),
  initial: defaultComparisonWindows,
  labelEachError: () => true,
});
const powerComparisonSeries = powerComparisonCurves.series;
const hrComparisonSeries = hrComparisonCurves.series;
const powerComparisonWindows = powerComparisonCurves.windows;
const hrComparisonWindows = hrComparisonCurves.windows;
const powerLoadingIds = powerComparisonCurves.loadingIds;
const hrLoadingIds = hrComparisonCurves.loadingIds;
const powerComparisonError = powerComparisonCurves.error;
const hrComparisonError = hrComparisonCurves.error;

function chartComparisonSeries(series: Ref<CurveSeries<AthletePowerCurve>[]>) {
  return computed(() =>
    series.value.map((item) => ({
      id: item.id,
      color: item.color,
      points: item.data?.points ?? [],
      rideCount: item.loading ? null : (item.data?.ride_count ?? null),
      maxWork: item.loading ? null : (item.data?.max_work ?? null),
    }))
  );
}

const powerChartComparisonSeries = chartComparisonSeries(powerComparisonSeries);
const hrChartComparisonSeries = chartComparisonSeries(hrComparisonSeries);

const rideTypeEditable = computed(() => workout.value?.planned_workout_id == null);
/** The layout the ride was aligned against: its own override, else the plan's
 * snapshot, else the template it is tagged with. */
const resolvedLayout = computed(() => workout.value?.block_layout ?? null);
/** A planned-session host already shows the layout in its own summary. */
const layoutVisible = computed(
  () => !props.embeddedInPlan && (editing.value || resolvedLayout.value != null)
);
const editedLayout = computed(() => draftBlockLayout.value ?? resolvedLayout.value ?? null);
/** While editing, the colour follows the type being picked, not the saved one. */
const activeTemplateGroup = computed(() => {
  if (!editing.value) return workout.value?.template_group ?? null;
  if (draftTemplateId.value == null) return null;
  return (
    templates.value.find((item) => item.template_id === draftTemplateId.value)?.group ??
    workout.value?.template_group ??
    null
  );
});

const taggedSteps = computed(() => {
  const layout = resolvedLayout.value;
  if (!layout) return [];
  try {
    return expandBlockLayout(layout, {
      ftpWatts: effectiveThresholds.value?.ftp?.value ?? null,
      mapWatts: effectiveThresholds.value?.map?.value ?? null,
    });
  } catch {
    return [];
  }
});

const overviewNotesVisible = computed(() => {
  const w = workout.value;
  if (!w) return false;
  if (editing.value) return true;
  return Boolean(w.coach_comments || w.description || (!props.embeddedInPlan && w.template_name));
});

const layoutMatched = computed(() => tt.track.value?.layout_matched === true);
const layoutOffsetS = computed(() =>
  layoutMatched.value ? (tt.track.value?.layout_offset_s ?? 0) : 0
);
const prescribedDetectedLaps = computed(() =>
  detectedLaps.value.filter((lap) => {
    const start = lap.start_t;
    const end = lap.end_t;
    return lap.step_group != null && start != null && end != null && end > start;
  })
);

/** A planned-session host owns the overlay (and reports compliance itself). */
const powerOverlay = computed(() => {
  if (!layoutMatched.value) return null;
  const offset = layoutOffsetS.value;
  let overlay: { xs: number[]; ys: (number | null)[] } | null;
  if (prescribedDetectedLaps.value.length && taggedSteps.value.length) {
    overlay = buildBlockLayoutOverlayFromLaps(prescribedDetectedLaps.value, taggedSteps.value);
  } else if (props.blockLayoutOverlay) {
    overlay = !offset
      ? props.blockLayoutOverlay
      : {
          xs: props.blockLayoutOverlay.xs.map((x) => x + offset),
          ys: props.blockLayoutOverlay.ys,
        };
  } else {
    overlay = taggedSteps.value.length ? buildBlockLayoutOverlay(taggedSteps.value, offset) : null;
  }
  return overlay
    ? extendBlockLayoutPowerOverlay(
        overlay,
        tt.track.value?.layout_default_power_watts ?? null,
        tt.totalDuration.value
      )
    : null;
});

const cadenceOverlay = computed(() => {
  if (!layoutMatched.value) return null;
  const offset = layoutOffsetS.value;
  if (prescribedDetectedLaps.value.length && taggedSteps.value.length) {
    return buildBlockLayoutCadenceOverlayFromLaps(prescribedDetectedLaps.value, taggedSteps.value);
  }
  if (props.cadenceBlockLayoutOverlay) {
    if (!offset) return props.cadenceBlockLayoutOverlay;
    return {
      xs: props.cadenceBlockLayoutOverlay.xs.map((x) => x + offset),
      ys: props.cadenceBlockLayoutOverlay.ys,
    };
  }
  return taggedSteps.value.length
    ? buildBlockLayoutCadenceOverlay(taggedSteps.value, offset)
    : null;
});

const ridePowerAnchors = computed(() => powerAnchorsFromEffective(effectiveThresholds.value));
const rideHrAnchors = computed(() => hrAnchorsFromEffective(effectiveThresholds.value));
const resolvedRidePowerZones = computed(() =>
  resolvePowerZones(athleteDetail.value?.power_zone_reference, ridePowerAnchors.value)
);
const resolvedRideHrZones = computed(() =>
  resolveHrZones(athleteDetail.value?.hr_zone_reference, rideHrAnchors.value)
);
const powerZonesRows = computed(() => resolvedRidePowerZones.value?.rows ?? []);
const hrZonesRows = computed(() => resolvedRideHrZones.value?.rows ?? []);

function latestEffectiveDay(thresholds: (EffectiveThreshold | null | undefined)[]): string | null {
  const days = thresholds
    .flatMap((threshold) => (threshold?.effective_on ? [threshold.effective_on] : []))
    .sort();
  const latest = days.at(-1);
  return latest ? formatIsoDay(latest) : null;
}

function formatRidePower(value: number | null | undefined): string {
  return fmtPowerWithWeight(value, workout.value?.weight_kg, ridePowerPerKg.value);
}

function formatRideBpm(value: number | null | undefined): string {
  return value == null ? "—" : `${Math.round(value)} bpm`;
}

const powerDistributionThreshold = computed(() => {
  const reference = resolvedRidePowerZones.value?.reference;
  const thresholds = effectiveThresholds.value;
  if (!reference || !thresholds) return null;
  if (reference === "esie") {
    const threshold = thresholds.map;
    return threshold?.value == null
      ? null
      : {
          label: "MAP",
          value: formatRidePower(threshold.value),
          date: latestEffectiveDay([threshold]),
        };
  }
  if (reference === "coggan") {
    const threshold = thresholds.ftp;
    return threshold?.value == null
      ? null
      : {
          label: "FTP",
          value: formatRidePower(threshold.value),
          date: latestEffectiveDay([threshold]),
        };
  }
  const first = reference === "lactate" ? thresholds.lt1_watts : thresholds.vt1_watts;
  const second = reference === "lactate" ? thresholds.lt2_watts : thresholds.vt2_watts;
  if (first?.value == null || second?.value == null) return null;
  return {
    label: reference === "lactate" ? "LT1 / LT2" : "VT1 / VT2",
    value: `${formatRidePower(first.value)} / ${formatRidePower(second.value)}`,
    date: latestEffectiveDay([first, second]),
  };
});

const heartRateDistributionThreshold = computed(() => {
  const reference = resolvedRideHrZones.value?.reference;
  const thresholds = effectiveThresholds.value;
  if (!reference || !thresholds) return null;
  if (reference === "esie") {
    const threshold = thresholds.hr_max;
    return threshold?.value == null
      ? null
      : {
          label: "HRmax",
          value: formatRideBpm(threshold.value),
          date: latestEffectiveDay([threshold]),
        };
  }
  if (reference === "coggan") {
    const threshold = thresholds.lthr;
    return threshold?.value == null
      ? null
      : {
          label: "LTHR",
          value: formatRideBpm(threshold.value),
          date: latestEffectiveDay([threshold]),
        };
  }
  const first = reference === "lactate" ? thresholds.lt1_hr : thresholds.vt1_hr;
  const second = reference === "lactate" ? thresholds.lt2_hr : thresholds.vt2_hr;
  if (first?.value == null || second?.value == null) return null;
  return {
    label: reference === "lactate" ? "LT1 / LT2 HR" : "VT1 / VT2 HR",
    value: `${formatRideBpm(first.value)} / ${formatRideBpm(second.value)}`,
    date: latestEffectiveDay([first, second]),
  };
});

const powerZoneTimeDistribution = computed(() =>
  computePowerZoneTimes(
    powerPoints.value,
    powerZonesRows.value,
    ridePowerPerKg.value,
    workout.value?.weight_kg ?? null
  )
);
const hrZoneTimeDistribution = computed(() =>
  computeHrZoneTimes(heartRatePoints.value, hrZonesRows.value)
);

const glancePmc = computed(() => currentPmcPoint(glancePmcData.value?.points));
const workspaceStatsProps = computed(() => ({
  mapWatts: athleteDetail.value?.map_watts ?? null,
  ftpWatts: athleteDetail.value?.ftp_watts ?? null,
  perKg: workspacePowerPerKg.value,
  weightKg: athleteDetail.value?.weight_kg ?? null,
  hrMaxBpm: athleteDetail.value?.hr_max_bpm ?? null,
  ctl: glancePmc.value?.ctl ?? null,
  atl: glancePmc.value?.atl ?? null,
  tsb: glancePmc.value?.tsb ?? null,
  mapSetOn: currentThresholds.value?.map?.effective_on ?? null,
  ftpSetOn: currentThresholds.value?.ftp?.effective_on ?? null,
  hrMaxSetOn: currentThresholds.value?.hr_max?.effective_on ?? null,
  weightSetOn: currentThresholds.value?.weight_kg?.effective_on ?? null,
  pmcDay: glancePmc.value?.day ?? null,
  powerZoneReference: athleteDetail.value?.power_zone_reference,
  hrZoneReference: athleteDetail.value?.hr_zone_reference,
  powerAnchors: powerAnchorsFromAthlete(athleteDetail.value),
  powerAnchorDates: powerAnchorDatesFromEffective(currentThresholds.value),
  hrAnchors: hrAnchorsFromAthlete(athleteDetail.value),
  hrAnchorDates: hrAnchorDatesFromEffective(currentThresholds.value),
}));

const workspaceItems = computed<WorkspaceNavItem[]>(() => {
  const hasRide = Boolean(workout.value?.ride);
  if (compactView.value) {
    return [
      {
        key: "overview",
        label: "Overview",
        icon: "fa-solid fa-circle-info",
        parentKey: WORKSPACE_TAB,
        disabled: !workout.value || props.omitOverview,
        expanded: true,
      },
      {
        key: "overview-layout",
        label: "Block layout",
        parentKey: "overview",
        disabled: props.omitOverview || !layoutVisible.value,
      },
      {
        key: "overview-map",
        label: "Map",
        parentKey: "overview",
        disabled: props.omitOverview || !workout.value,
      },
      {
        key: "curves",
        label: "Ride curves",
        icon: "fa-solid fa-chart-line",
        parentKey: WORKSPACE_TAB,
        disabled: !hasRide || compactCurves.value.length === 0,
        expanded: true,
      },
      ...compactCurves.value.map((curve) => ({
        key: `curve-${curve.key}`,
        label: curve.title,
        icon: curve.icon,
        parentKey: "curves",
        toggle: true,
        pressed: !hiddenCurves.value.includes(curve.key),
      })),
      {
        key: "curves-analysis",
        label: "Laps analysis",
        parentKey: "curves",
        disabled: !hasRide || !tt.track.value || compactCurves.value.length === 0,
      },
    ];
  }
  return [
    {
      key: "overview",
      label: "Overview",
      icon: "fa-solid fa-circle-info",
      parentKey: WORKSPACE_TAB,
      disabled: !workout.value || props.omitOverview,
    },
    {
      key: "overview-layout",
      label: "Block layout",
      parentKey: "overview",
      disabled: props.omitOverview || !layoutVisible.value,
    },
    {
      key: "overview-map",
      label: "Map",
      parentKey: "overview",
      disabled: props.omitOverview || !workout.value,
    },
    {
      key: "overview-elevation",
      label: "Elevation",
      parentKey: "overview",
      disabled: props.omitOverview || !hasRide || !hasElevation.value,
    },
    {
      key: "power",
      label: "Power",
      icon: "fa-solid fa-bolt",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
    {
      key: "power-analysis",
      label: "Laps analysis",
      parentKey: "power",
      disabled: !hasRide || !tt.track.value,
    },
    {
      key: "heart-rate",
      label: "Heart rate",
      icon: "fa-solid fa-heart-pulse",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
    },
    {
      key: "heart-rate-analysis",
      label: "Laps analysis",
      parentKey: "heart-rate",
      disabled: !hasRide || !tt.track.value,
    },
    {
      key: "cadence",
      label: "Cadence",
      icon: "fa-solid fa-gauge-high",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide || !hasCadence.value,
    },
    {
      key: "cadence-analysis",
      label: "Laps analysis",
      parentKey: "cadence",
      disabled: !hasRide || !hasCadence.value || !tt.track.value,
    },
    {
      key: "laps",
      label: "Laps",
      icon: "fa-solid fa-flag-checkered",
      parentKey: WORKSPACE_TAB,
      disabled: !hasRide,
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

function ensurePowerComparisonCurves() {
  if (powerView.value !== "meanmax" || powerComparisonLoaded.value || !workout.value) return;
  if (tt.loading.value || (!tt.track.value && !tt.error.value)) return;
  powerComparisonLoaded.value = true;
  for (const item of powerComparisonSeries.value) void powerComparisonCurves.loadSeries(item.id);
}

function ensureHrComparisonCurves() {
  if (heartRateView.value !== "meanmax" || hrComparisonLoaded.value || !workout.value) return;
  if (tt.loading.value || (!tt.track.value && !tt.error.value)) return;
  hrComparisonLoaded.value = true;
  for (const item of hrComparisonSeries.value) void hrComparisonCurves.loadSeries(item.id);
}

function rideEffortParams(): EffortQueryParams {
  const perKg = ridePowerPerKg.value;
  const level = afterWorkToLevel(rideAfterWork.value, perKg, workout.value?.weight_kg);
  return effortQueryParams(level, perKg);
}

function normalizeRideTotalWork(
  totalWork: number | null | undefined,
  params: EffortQueryParams,
  weightKg: number | null | undefined
): number | null {
  if (totalWork == null) return null;
  if (params.afterKjPerKg != null) {
    return hasPositiveWeight(weightKg) ? totalWork * weightKg : null;
  }
  return totalWork;
}

async function loadRidePowerCurve() {
  const w = workout.value;
  if (!w) return;
  const token = ++rideToken;
  const params = rideEffortParams();
  rideLoading.value = true;
  try {
    const ride = await api.ridePowerCurve(w.workout_id, params);
    if (token !== rideToken) return;
    rideTotalWorkKj.value = normalizeRideTotalWork(ride.total_work, params, w.weight_kg);
    const clamped = clampAfterWorkToMax(
      rideAfterWork.value,
      ride.total_work,
      ridePowerPerKg.value,
      w.weight_kg
    );
    if (clamped != null) {
      rideAfterWork.value = clamped;
      void loadRidePowerCurve();
      return;
    }
    ridePc.value = ride;
    pcError.value = null;
  } catch (e) {
    if (token !== rideToken) return;
    ridePc.value = null;
    pcError.value = (e as Error).message;
  } finally {
    if (token === rideToken) rideLoading.value = false;
  }
}

async function loadWPrimeBalance() {
  const workoutId = Number(props.workoutId);
  if (!Number.isFinite(workoutId)) return;
  const token = ++wPrimeToken;
  wPrimeLoading.value = true;
  wPrimeError.value = null;
  try {
    const data = await api.workoutWPrimeBalance(workoutId);
    if (token !== wPrimeToken || workoutId !== Number(props.workoutId)) return;
    wPrimeBalance.value = data;
  } catch (e) {
    if (token !== wPrimeToken || workoutId !== Number(props.workoutId)) return;
    wPrimeBalance.value = null;
    wPrimeError.value = (e as Error).message;
  } finally {
    if (token === wPrimeToken) wPrimeLoading.value = false;
  }
}

async function loadPowerCurves() {
  const w = workout.value;
  if (!w) return;
  const token = ++pcToken;
  pcLoading.value = true;
  pcError.value = null;
  ensurePowerComparisonCurves();
  ensureHrComparisonCurves();
  await loadRidePowerCurve();
  if (token === pcToken) pcLoading.value = false;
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

function stopExpansionWait() {
  cancelExpansionWait?.();
}

function waitForExpansion(card: HTMLElement | null): Promise<boolean> {
  const inner = card?.querySelector<HTMLElement>(":scope > .inner");
  if (!inner) return Promise.resolve(true);
  const style = getComputedStyle(inner);
  const properties = style.transitionProperty.split(",").map((property) => property.trim());
  const durations = style.transitionDuration
    .split(",")
    .map((duration) => Number.parseFloat(duration));
  const index = properties.indexOf("grid-template-rows");
  const hasTransition =
    index >= 0 && durations.length > 0 && durations[index % durations.length] > 0;
  if (!hasTransition) return Promise.resolve(true);
  return new Promise((resolve) => {
    const cleanup = () => {
      inner.removeEventListener("transitionend", onTransitionEnd);
      inner.removeEventListener("transitioncancel", onTransitionCancel);
      if (cancelExpansionWait === cancel) cancelExpansionWait = null;
    };
    const finish = (expanded: boolean) => {
      cleanup();
      resolve(expanded);
    };
    const onTransitionEnd = (event: TransitionEvent) => {
      if (event.target === inner && event.propertyName === "grid-template-rows") finish(true);
    };
    const onTransitionCancel = (event: TransitionEvent) => {
      if (event.target === inner && event.propertyName === "grid-template-rows") finish(false);
    };
    const cancel = () => finish(false);
    cancelExpansionWait = cancel;
    inner.addEventListener("transitionend", onTransitionEnd);
    inner.addEventListener("transitioncancel", onTransitionCancel);
  });
}

function setRideView(next: RideView) {
  if (props.embedded || storedRideView.value === next) return;
  selectToken += 1;
  stopExpansionWait();
  storedRideView.value = next;
  activeCard.value = "overview";
  compactRange.value = null;
  tt.hoverT.value = null;
  void nextTick(refreshScrollspy);
}

function toggleCurve(key: CompactCurveKey) {
  const next = new Set(hiddenCurves.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  hiddenCurves.value = [...next];
}

function onOverviewExpanded(open: boolean) {
  if (compactView.value) compactOverviewOpen.value = open;
  onCardExpanded();
}

function onCompactCurvesExpanded(open: boolean) {
  compactCurvesOpen.value = open;
  onCardExpanded();
}

async function onCardSelect(key: string) {
  const token = ++selectToken;
  stopExpansionWait();
  if (key === WORKSPACE_TAB) return;
  if (compactView.value && key.startsWith("curve-")) {
    toggleCurve(key.slice("curve-".length) as CompactCurveKey);
    return;
  }
  activeCard.value = key;
  const parentKey = workspaceItems.value.find((item) => item.key === key)?.parentKey;
  // Submenu entries are sections of their card's expandable pane.
  if (parentKey && parentKey !== WORKSPACE_TAB) {
    const card = cards.value?.querySelector<HTMLElement>(`#card-${parentKey}`) ?? null;
    const expandable =
      compactView.value && parentKey === "curves"
        ? compactCurvesCard.value
        : expandableCards.value[parentKey];
    const collapsed =
      card?.querySelector(":scope > .more")?.getAttribute("aria-expanded") === "false";
    expandable?.expand();
    await nextTick();
    if (token !== selectToken) return;
    const entering = card
      ?.querySelector<HTMLElement>(":scope > .inner")
      ?.classList.contains("expand-enter-active");
    // The entering pane clips overflow, so scrolling now would scroll that pane too.
    if (collapsed || entering) {
      const expanded = await waitForExpansion(card);
      if (!expanded || token !== selectToken) return;
    }
    refreshScrollspy();
    cards.value
      ?.querySelector<HTMLElement>(`#block-${key}`)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  cards.value
    ?.querySelector<HTMLElement>(`#card-${key}`)
    ?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function disconnectScrollspy() {
  scrollspyObserver?.disconnect();
  scrollspyObserver = null;
  scrollspyScrollRoot?.removeEventListener("scroll", updateScrollspy);
  scrollspyScrollRoot = null;
  scrollspyVisible = new Set();
  scrollspyElements = [];
}

function updateScrollspy() {
  const scrollElement = scrollspyScrollRoot;
  const els = scrollspyElements;
  if (!scrollElement || els.length === 0) return;
  const maxScroll = scrollElement.scrollHeight - scrollElement.clientHeight;
  if (maxScroll > 0 && scrollElement.scrollTop >= maxScroll - 2) {
    activeCard.value = els[els.length - 1].dataset.blockKey ?? null;
    return;
  }
  let active: HTMLElement | null = null;
  for (const el of els) {
    if (scrollspyVisible.has(el)) active = el;
  }
  if (active) activeCard.value = active.dataset.blockKey ?? null;
}

function refreshScrollspy() {
  disconnectScrollspy();
  const scrollElement = workspace.value?.scrollElement;
  if (!scrollElement || typeof IntersectionObserver === "undefined") return;
  const els = Array.from(scrollElement.querySelectorAll<HTMLElement>("[data-block-key]"));
  if (els.length === 0) {
    activeCard.value = "overview";
    return;
  }
  scrollspyScrollRoot = scrollElement;
  scrollspyElements = els;
  scrollspyObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) scrollspyVisible.add(entry.target);
        else scrollspyVisible.delete(entry.target);
      }
      updateScrollspy();
    },
    {
      root: scrollElement,
      rootMargin: "-15% 0px -70% 0px",
      threshold: [0, 0.5, 1],
    }
  );
  els.forEach((el) => scrollspyObserver!.observe(el));
  scrollElement.addEventListener("scroll", updateScrollspy, { passive: true });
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
  if (props.embeddedInPlan || templates.value.length > 0) return;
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
  // The draft already tracks the persisted layout, so a pending autosave only
  // has to hand its changes over to the pen.
  cancelLayoutAutosave();
  notesError.value = null;
  editing.value = true;
  void loadTemplates();
}

/** A ride with no session to inherit from starts from an empty layout, which
 * only becomes an override once the athlete actually adds a block to it. */
function seedLayoutDraft() {
  const layout = workout.value?.block_layout;
  draftBlockLayout.value = layout
    ? (JSON.parse(JSON.stringify(layout)) as BlockLayout)
    : fallbackBlockLayout();
  layoutBaseline = JSON.stringify(draftBlockLayout.value);
}

/** Picking a ride type adopts that template's prescription, so the draft follows
 * the catalog layout; left untouched it is not sent, and the ride keeps
 * resolving its layout from the template rather than gaining an override. */
function applyTemplate(templateId: string | null) {
  draftTemplateId.value = templateId;
  const template = templates.value.find((item) => item.template_id === templateId);
  draftBlockLayout.value = template
    ? (JSON.parse(JSON.stringify(template.block_layout)) as BlockLayout)
    : fallbackBlockLayout();
  layoutBaseline = JSON.stringify(draftBlockLayout.value);
}

function cancelLayoutAutosave() {
  if (layoutSaveTimer == null) return;
  clearTimeout(layoutSaveTimer);
  layoutSaveTimer = null;
}

/** The layout stands on its own outside the pen, so it persists its own edits. */
function onLayoutChange(next: BlockLayout) {
  draftBlockLayout.value = next;
  if (editing.value) return;
  cancelLayoutAutosave();
  layoutSaveTimer = setTimeout(() => {
    layoutSaveTimer = null;
    void saveLayoutOverride();
  }, LAYOUT_AUTOSAVE_MS);
}

async function saveLayoutOverride() {
  const w = workout.value;
  const layout = draftBlockLayout.value;
  // A reset in flight reseeds the draft itself, so its layout wins.
  if (!w || layout == null || saving.value) return;
  if (JSON.stringify(layout) === layoutBaseline) return;
  saving.value = true;
  notesError.value = null;
  try {
    workout.value = await api.patchWorkout(w.workout_id, { block_layout: layout });
    layoutBaseline = JSON.stringify(layout);
    emit("changed");
  } catch (e) {
    notesError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

async function resetBlockLayout() {
  const w = workout.value;
  if (!w || saving.value) return;
  cancelLayoutAutosave();
  saving.value = true;
  notesError.value = null;
  try {
    workout.value = await api.patchWorkout(w.workout_id, { block_layout: null });
    seedLayoutDraft();
    emit("changed");
  } catch (e) {
    notesError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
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
    const layout = draftBlockLayout.value;
    const layoutChanged = layout != null && JSON.stringify(layout) !== layoutBaseline;
    workout.value = await api.patchWorkout(w.workout_id, {
      title: draftTitle.value.trim() || null,
      description: draftDescription.value,
      ...(rideTypeEditable.value ? { template_id: draftTemplateId.value } : {}),
      ...(layoutChanged ? { block_layout: layout } : {}),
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
  selectToken += 1;
  stopExpansionWait();
  disconnectScrollspy();
  pcToken += 1;
  rideToken += 1;
  wPrimeToken += 1;
  wPrimeBalance.value = null;
  wPrimeLoading.value = false;
  wPrimeError.value = null;
  loading.value = true;
  error.value = null;
  workout.value = null;
  athleteDetail.value = null;
  glancePmcData.value = null;
  currentThresholds.value = null;
  effectiveThresholds.value = null;
  ridePc.value = null;
  rideLoading.value = false;
  rideTotalWorkKj.value = null;
  rideAfterWork.value = 0;
  editing.value = false;
  notesError.value = null;
  cancelLayoutAutosave();
  draftBlockLayout.value = null;
  powerComparisonCurves.reset();
  hrComparisonCurves.reset();
  powerComparisonLoaded.value = false;
  hrComparisonLoaded.value = false;
  pcError.value = null;
  powerView.value = "ride";
  powerSmoothing.value = 1;
  heartRateView.value = "ride";
  heartRateSmoothing.value = 1;
  cadenceView.value = "ride";
  cadenceSmoothing.value = 1;
  elevationSmoothing.value = 1;
  lapsView.value = "detected";
  powerRange.value = null;
  heartRateRange.value = null;
  cadenceRange.value = null;
  compactRange.value = null;
  powerLapSource.value = "detected";
  heartRateLapSource.value = "detected";
  cadenceLapSource.value = "detected";
  powerLapIndex.value = null;
  heartRateLapIndex.value = null;
  cadenceLapIndex.value = null;
  activeCard.value = "overview";
  try {
    const nextWorkout = await api.workout(Number(props.workoutId));
    if (token !== loadToken) return;
    workout.value = nextWorkout;
    if (nextWorkout) {
      seedLayoutDraft();
      // The ride renders from the workout record; sidebar context arrives alongside it.
      loading.value = false;
      void nextTick(refreshScrollspy);
      void loadTemplates();
      try {
        // The last two only feed the workspace panel, which embedded hosts drop.
        const [athleteResult, thresholdResult, pmcResult, currentThresholdResult] =
          await Promise.allSettled([
            api.athlete(nextWorkout.athlete_id),
            nextWorkout.workout_day
              ? api.effectiveThresholds(nextWorkout.athlete_id, nextWorkout.workout_day)
              : Promise.resolve(null),
            props.embedded
              ? Promise.resolve(null)
              : api.athletePmc(nextWorkout.athlete_id, { period: "3m", forecastDays: 0 }),
            props.embedded
              ? Promise.resolve(null)
              : api.effectiveThresholds(nextWorkout.athlete_id, todayIso()),
          ]);
        if (token !== loadToken) return;
        athleteDetail.value = athleteResult.status === "fulfilled" ? athleteResult.value : null;
        effectiveThresholds.value =
          thresholdResult.status === "fulfilled" ? thresholdResult.value : null;
        glancePmcData.value = pmcResult.status === "fulfilled" ? pmcResult.value : null;
        currentThresholds.value =
          currentThresholdResult.status === "fulfilled" ? currentThresholdResult.value : null;
      } catch {
        if (token !== loadToken) return;
        athleteDetail.value = null;
        effectiveThresholds.value = null;
        glancePmcData.value = null;
        currentThresholds.value = null;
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
  wPrimeToken += 1;
  selectToken += 1;
  stopExpansionWait();
  if (layoutSaveTimer != null) {
    cancelLayoutAutosave();
    void saveLayoutOverride();
  }
  disconnectScrollspy();
  if (!props.embedded) clearCrumb();
});

watch(
  [() => tt.loading.value, () => workout.value?.workout_id, () => workout.value?.ride != null],
  ([trackLoading, workoutId, hasRide]) => {
    if (!trackLoading && workoutId && hasRide) {
      void loadPowerCurves();
      void nextTick(refreshScrollspy);
    }
  }
);
watch(() => props.workoutId, load);
watch(ridePowerPerKg, (next) => {
  if (!workout.value) return;
  const weightKg = workout.value.weight_kg;
  rideAfterWork.value = snapAfterWork(rideAfterWork.value, next, weightKg);
  powerComparisonSeries.value = powerComparisonSeries.value.map((item) => ({
    ...item,
    afterWork: snapAfterWork(item.afterWork, next, weightKg),
  }));
  powerComparisonCurves.clear();
  powerComparisonLoaded.value = false;
  if (tt.loading.value || (!tt.track.value && !tt.error.value)) return;
  ensurePowerComparisonCurves();
  if (rideAfterWork.value > 0) void loadRidePowerCurve();
});
watch(powerView, (view) => {
  if (view === "meanmax") ensurePowerComparisonCurves();
  if (view === "wprime") void loadWPrimeBalance();
});
watch(layoutVisible, () => onCardExpanded());
watch(heartRateView, (view) => {
  if (view === "meanmax") ensureHrComparisonCurves();
});
watch([workout, athleteDetail, headline, viewMode], updateCrumb);
watch(activityWhenLabel, (label) => emit("when", label), { immediate: true });
watch(editing, (value) => emit("update:editing", value));
watch(titleEditable, (value) => emit("update:editable", value), { immediate: true });
watch(displayTitle, (value) => emit("update:title", value), { immediate: true });

defineExpose({ save, setTitle, expandCard: onCardSelect });
</script>

<template>
  <component :is="embedded ? 'div' : WorkspaceLayout" ref="workspace" v-bind="shellProps">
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
    <template v-if="!embedded" #panel-view="{ collapsed }">
      <div
        class="segmented ride-view-switch"
        :class="{ collapsed }"
        role="group"
        aria-label="Ride view"
      >
        <button
          type="button"
          class="segmented-btn"
          :class="{ active: storedRideView === 'cards' }"
          :aria-pressed="storedRideView === 'cards'"
          :aria-label="collapsed ? 'Cards view' : undefined"
          :title="collapsed ? 'Cards view' : undefined"
          @click="setRideView('cards')"
        >
          <i class="fa-solid fa-table-cells-large" aria-hidden="true" />
          <span v-if="!collapsed">Cards</span>
        </button>
        <button
          type="button"
          class="segmented-btn"
          :class="{ active: storedRideView === 'compact' }"
          :aria-pressed="storedRideView === 'compact'"
          :aria-label="collapsed ? 'Compact view' : undefined"
          :title="collapsed ? 'Compact view' : undefined"
          @click="setRideView('compact')"
        >
          <i class="fa-solid fa-chart-line" aria-hidden="true" />
          <span v-if="!collapsed">Compact</span>
        </button>
      </div>
    </template>
    <template v-if="!embedded && athleteDetail" #panel-stats="{ collapsed }">
      <WorkspaceStatsPane v-bind="workspaceStatsProps" :collapsed="collapsed" />
    </template>
    <div class="workout" :class="{ page: !embedded }">
      <p v-if="loading" class="state">Loading…</p>
      <p v-else-if="error" class="state error" role="alert">{{ error }}</p>

      <div v-else-if="workout && m" ref="cards" class="cards">
        <ExpandableCard
          v-if="!omitOverview"
          :key="`${workout.workout_id}-${compactView ? 'compact' : 'cards'}`"
          id="card-overview"
          ref="overviewCard"
          title="Overview"
          icon="fa-solid fa-circle-info"
          data-block-key="overview"
          :initially-expanded="compactView ? compactOverviewOpen : false"
          @expanded="onOverviewExpanded"
        >
          <template #actions>
            <button
              type="button"
              class="summary-toggle"
              :aria-label="editing ? 'Done editing' : 'Edit'"
              :title="editing ? 'Done' : 'Edit'"
              :disabled="saving"
              @click="onEditToggle"
            >
              <i
                :class="editing ? 'fa-solid fa-floppy-disk' : 'fa-solid fa-pen'"
                aria-hidden="true"
              />
            </button>
          </template>
          <div class="overview-main" :class="{ single: !overviewNotesVisible && !notesError }">
            <div v-if="overviewNotesVisible || notesError">
              <WorkoutOverviewNotes
                v-if="overviewNotesVisible"
                :description="editing ? draftDescription : workout.description"
                :coach-comments="workout.coach_comments"
                :template-id="editing ? draftTemplateId : workout.template_id"
                :template-name="workout.template_name"
                :template-group="workout.template_group"
                :templates="templates"
                :editing="editing"
                :show-type="!embeddedInPlan"
                :type-editable="rideTypeEditable"
                @update:description="draftDescription = $event"
                @update:template-id="applyTemplate($event)"
              />
              <p v-if="notesError" class="notes-error" role="alert">{{ notesError }}</p>
            </div>

            <RideOverviewStats
              v-if="m"
              :stats="m"
              :per-kg="ridePowerPerKg"
              :weight-kg="workout.weight_kg"
            />
          </div>

          <template #expandableContent>
            <div class="overview-details">
              <section
                v-if="layoutVisible"
                id="block-overview-layout"
                class="overview-section"
                data-block-key="overview-layout"
              >
                <BlockLayoutEditor
                  v-if="editedLayout"
                  :model-value="editedLayout"
                  :group="activeTemplateGroup"
                  :ftp-watts="effectiveThresholds?.ftp?.value"
                  :map-watts="effectiveThresholds?.map?.value"
                  :per-kg="ridePowerPerKg"
                  :weight-kg="workout.weight_kg"
                  editable
                  :editing-metrics="editing"
                  :measurement-points="fullTrackPoints"
                  :measurement-metrics="tt.track.value?.available_metrics ?? []"
                  :measurement-duration="tt.totalDuration.value"
                  @update:model-value="onLayoutChange"
                >
                  <template #actions>
                    <button
                      v-if="workout.block_layout_overridden"
                      type="button"
                      class="reset-layout"
                      @click="resetBlockLayout"
                    >
                      Reset to ride-type layout
                    </button>
                  </template>
                </BlockLayoutEditor>
              </section>

              <section
                id="block-overview-map"
                class="overview-section"
                data-block-key="overview-map"
              >
                <h2>Map</h2>
                <div class="map-block">
                  <RouteMap
                    v-if="tt.track.value && tt.track.value.has_gps"
                    :points="tt.track.value.points"
                    :bounds="tt.track.value.bounds"
                    :cursor-point="tt.hoverPoint.value"
                    :selected-range="compactView ? compactRange : null"
                  />
                  <p v-else-if="tt.loading.value" class="map-state text-muted">Loading map…</p>
                  <p v-else class="map-state text-muted">No GPS data for this activity.</p>
                </div>
              </section>

              <section
                v-if="!compactView && workout.ride && hasElevation"
                id="block-overview-elevation"
                class="overview-section"
                data-block-key="overview-elevation"
              >
                <h2>Elevation</h2>
                <ResizablePlot
                  storage-key="workout-elevation-ride"
                  label="Resize elevation curve height"
                >
                  <MetricChart
                    :title="elevationSpec.label"
                    :color-token="elevationSpec.colorToken"
                    :fill-color-token="elevationSpec.fillToken"
                    :unit="elevationSpec.unit"
                    :xs="analysisXs"
                    :distance-xs="analysisDistanceXs"
                    :ys="smoothedElevationYs"
                    v-model:smoothing="elevationSmoothing"
                    :total-duration="tt.totalDuration.value"
                    :range="null"
                    :selectable="false"
                    fill
                    :height="METRIC_CHART_HEIGHT"
                    v-model:x-domain="elevationXDomain"
                    @hover="onChartHover"
                  />
                </ResizablePlot>
              </section>
            </div>
          </template>
        </ExpandableCard>

        <CompactRideCurves
          v-if="compactView && workout.ride && tt.track.value"
          :key="`compact-${workout.workout_id}`"
          ref="compactCurvesCard"
          :workout-id="workout.workout_id"
          :curves="compactCurves"
          :hidden-curves="hiddenCurves"
          :xs="analysisXs"
          :distance-xs="analysisDistanceXs"
          :total-duration="tt.totalDuration.value"
          :device-laps="deviceAnalysisLaps"
          :detected-laps="detectedAnalysisLaps"
          :full-normalized-power="m?.np ?? null"
          :per-kg="ridePowerPerKg"
          :weight-kg="workout.weight_kg"
          :initially-expanded="compactCurvesOpen"
          @hover="onChartHover"
          @expanded="onCompactCurvesExpanded"
          @commit:range="compactRange = $event"
          @update:per-kg="storedPowerPerKg = $event"
        />
        <p v-else-if="compactView && workout.ride && tt.loading.value" class="empty">
          Loading ride curves…
        </p>
        <p
          v-else-if="compactView && workout.ride && tt.error.value"
          class="empty error"
          role="alert"
        >
          {{ tt.error.value }}
        </p>
        <ExpandableCard
          v-if="!compactView && workout.ride"
          id="card-power"
          ref="powerCard"
          title="Power"
          icon="fa-solid fa-bolt"
          data-block-key="power"
          @expanded="onPowerExpanded"
        >
          <template v-if="powerRange" #title-extra>
            <RangeSelectionBadge
              metric="Power"
              :start="powerRange.start"
              :end="powerRange.end"
              @clear="powerLap.clear"
            />
          </template>
          <template #actions>
            <div class="power-actions">
              <PowerUnitToggle
                :per-kg="ridePowerPerKg"
                :weight-kg="workout.weight_kg"
                @update:per-kg="storedPowerPerKg = $event"
              />
              <div
                class="segmented"
                role="tablist"
                @keydown="onSegmentedKeydown"
                aria-label="Power view"
              >
                <button
                  id="power-view-ride"
                  type="button"
                  class="segmented-btn"
                  :class="{ active: powerView === 'ride' }"
                  role="tab"
                  :tabindex="powerView === 'ride' ? 0 : -1"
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
                  :tabindex="powerView === 'distribution' ? 0 : -1"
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
                  :tabindex="powerView === 'meanmax' ? 0 : -1"
                  :aria-selected="powerView === 'meanmax'"
                  aria-controls="power-panel-meanmax"
                  @click="powerView = 'meanmax'"
                >
                  Mean max
                </button>
                <button
                  id="power-view-wprime"
                  type="button"
                  class="segmented-btn"
                  :class="{ active: powerView === 'wprime' }"
                  role="tab"
                  :tabindex="powerView === 'wprime' ? 0 : -1"
                  :aria-selected="powerView === 'wprime'"
                  aria-controls="power-panel-wprime"
                  @click="powerView = 'wprime'"
                >
                  W′ balance
                </button>
              </div>
            </div>
          </template>

          <p
            v-if="powerView !== 'meanmax' && powerView !== 'wprime' && tt.loading.value"
            class="empty text-muted"
          >
            Loading power data…
          </p>
          <p
            v-else-if="powerView !== 'meanmax' && powerView !== 'wprime' && tt.error.value"
            class="empty error"
            role="alert"
          >
            {{ tt.error.value }}
          </p>
          <div
            v-else-if="powerView === 'ride'"
            id="power-panel-ride"
            role="tabpanel"
            aria-labelledby="power-view-ride"
          >
            <p v-if="!hasPower" class="empty text-muted">No power samples for this activity.</p>
            <template v-else>
              <ResizablePlot storage-key="workout-power-ride" label="Resize power curve height">
                <MetricChart
                  :title="powerSpec.label"
                  :color-token="powerSpec.colorToken"
                  :fill-color-token="powerSpec.fillToken"
                  :unit="powerSpec.unit"
                  :per-kg="ridePowerPerKg"
                  :weight-kg="workout.weight_kg"
                  :xs="analysisXs"
                  :distance-xs="analysisDistanceXs"
                  :ys="smoothedPowerYs"
                  v-model:smoothing="powerSmoothing"
                  :overlay-xs="powerOverlay?.xs"
                  :overlay-ys="powerOverlay?.ys"
                  overlay-label="Planned block layout"
                  :overlay-score="tt.track.value?.layout_match_score"
                  :total-duration="tt.totalDuration.value"
                  :range="powerRange"
                  :height="METRIC_CHART_HEIGHT"
                  v-model:x-domain="powerXDomain"
                  @hover="onChartHover"
                  @update:range="powerLap.onRange"
                  @plot-area="powerPlotArea = $event"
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
              No power thresholds are available for this workout date.
            </p>
            <PowerZoneDistributionTable
              v-else
              :title="powerSpec.label"
              :threshold-label="powerDistributionThreshold?.label"
              :threshold-value="powerDistributionThreshold?.value"
              :threshold-date="powerDistributionThreshold?.date ?? undefined"
              :rows="powerZoneTimeDistribution.rows"
              :total-seconds="powerZoneTimeDistribution.totalSeconds"
            />
          </div>
          <div
            v-else-if="powerView === 'meanmax'"
            id="power-panel-meanmax"
            role="tabpanel"
            aria-labelledby="power-view-meanmax"
          >
            <ResizablePlot
              storage-key="workout-power-mean-max"
              label="Resize mean max power height"
            >
              <WorkoutMeanMaxChart
                title="Mean Max Power"
                :anchors="ridePowerAnchors"
                :default-zone-reference="resolvedRidePowerZones?.reference ?? null"
                :zone-display="resolvedRidePowerZones?.reference ?? 'none'"
                :per-kg="ridePowerPerKg"
                :weight-kg="workout?.weight_kg ?? null"
                :ride="powerRideCurve"
                :ride-range="powerRideCurveRange"
                :ride-after-work="rideAfterWork"
                :ride-total-work="rideTotalWorkCurrent"
                :effort-max-work="rideEffortMaxWork"
                :ride-effort-disabled="powerRange != null"
                ride-effort-hint="Clear the selected range to set an effort level"
                :windows="powerComparisonWindows"
                :series="powerChartComparisonSeries"
                :placeholder="powerCurvePlaceholder"
                :placeholder-error="Boolean(powerCurveError)"
                :error="powerCurveError"
                :loading-ids="powerLoadingIds"
                :fixed-loading="rideLoading"
                allow-comparisons
                @update:windows="powerComparisonWindows = $event"
                @update:ride-after-work="onRideAfterWork"
              />
            </ResizablePlot>
          </div>
          <div v-else id="power-panel-wprime" role="tabpanel" aria-labelledby="power-view-wprime">
            <RideWPrimeCard
              :data="wPrimeBalance"
              :loading="wPrimeLoading"
              :error="wPrimeError"
              :per-kg="ridePowerPerKg"
              :weight-kg="workout?.weight_kg ?? null"
            />
          </div>

          <template #expandableContent>
            <section
              id="block-power-analysis"
              class="overview-section"
              data-block-key="power-analysis"
            >
              <p v-if="tt.loading.value" class="empty text-muted">Loading power data…</p>
              <p v-else-if="!tt.track.value" class="empty text-muted">
                No track samples for this activity.
              </p>
              <LapAnalysisBar
                v-else
                :source="powerLapSource"
                :selected-index="powerLapIndex"
                :range="powerRange"
                :device-laps="deviceAnalysisLaps"
                :detected-laps="detectedAnalysisLaps"
                :total-duration="tt.totalDuration.value"
                :xs="analysisXs"
                :distance-xs="analysisDistanceXs"
                :x-domain="powerXDomain"
                :ys="powerYs"
                :unit="powerSpec.unit"
                :per-kg="ridePowerPerKg"
                :weight-kg="workout.weight_kg"
                metric="Power"
                show-normalized-power
                :full-normalized-power="m?.np ?? null"
                :axis-inset="powerPlotArea"
                @update:source="powerLap.onSource"
                @update:selected-index="powerLap.onIndex"
              />
            </section>
          </template>
        </ExpandableCard>

        <ExpandableCard
          v-if="!compactView && workout.ride"
          id="card-heart-rate"
          ref="heartRateCard"
          title="Heart rate"
          icon="fa-solid fa-heart-pulse"
          data-block-key="heart-rate"
          @expanded="onHeartRateExpanded"
        >
          <template v-if="heartRateRange" #title-extra>
            <RangeSelectionBadge
              metric="Heart rate"
              :start="heartRateRange.start"
              :end="heartRateRange.end"
              @clear="heartRateLap.clear"
            />
          </template>
          <template #actions>
            <div
              class="segmented"
              role="tablist"
              @keydown="onSegmentedKeydown"
              aria-label="Heart-rate view"
            >
              <button
                id="hr-view-ride"
                type="button"
                class="segmented-btn"
                :class="{ active: heartRateView === 'ride' }"
                role="tab"
                :tabindex="heartRateView === 'ride' ? 0 : -1"
                :aria-selected="heartRateView === 'ride'"
                aria-controls="hr-panel-active"
                @click="heartRateView = 'ride'"
              >
                Ride curve
              </button>
              <button
                id="hr-view-distribution"
                type="button"
                class="segmented-btn"
                :class="{ active: heartRateView === 'distribution' }"
                role="tab"
                :tabindex="heartRateView === 'distribution' ? 0 : -1"
                :aria-selected="heartRateView === 'distribution'"
                aria-controls="hr-panel-active"
                @click="heartRateView = 'distribution'"
              >
                Distribution
              </button>
              <button
                id="hr-view-meanmax"
                type="button"
                class="segmented-btn"
                :class="{ active: heartRateView === 'meanmax' }"
                role="tab"
                :tabindex="heartRateView === 'meanmax' ? 0 : -1"
                :aria-selected="heartRateView === 'meanmax'"
                aria-controls="hr-panel-active"
                @click="heartRateView = 'meanmax'"
              >
                Mean max
              </button>
            </div>
          </template>

          <div id="hr-panel-active" role="tabpanel" :aria-labelledby="`hr-view-${heartRateView}`">
            <p v-if="tt.loading.value" class="empty text-muted">Loading heart-rate data…</p>
            <p v-else-if="tt.error.value" class="empty error" role="alert">
              {{ tt.error.value }}
            </p>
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
                :xs="analysisXs"
                :distance-xs="analysisDistanceXs"
                :ys="smoothedHeartRateYs"
                v-model:smoothing="heartRateSmoothing"
                :total-duration="tt.totalDuration.value"
                :range="heartRateRange"
                :height="METRIC_CHART_HEIGHT"
                v-model:x-domain="heartRateXDomain"
                @hover="onChartHover"
                @update:range="heartRateLap.onRange"
                @plot-area="heartRatePlotArea = $event"
              />
            </ResizablePlot>
            <p v-else-if="heartRateView === 'ride'" class="empty text-muted">
              No heart-rate samples for this activity.
            </p>
            <template v-else-if="heartRateView === 'distribution'">
              <p v-if="hrZonesRows.length === 0" class="empty text-muted">
                No heart-rate thresholds are available for this workout date.
              </p>
              <PowerZoneDistributionTable
                v-else
                :title="heartRateSpec.label"
                :threshold-label="heartRateDistributionThreshold?.label"
                :threshold-value="heartRateDistributionThreshold?.value"
                :threshold-date="heartRateDistributionThreshold?.date ?? undefined"
                :rows="hrZoneTimeDistribution.rows"
                :total-seconds="hrZoneTimeDistribution.totalSeconds"
                range-column-label="Heart-rate range"
                :bar-color-token="heartRateSpec.colorToken"
                empty-message="No heart-rate samples with timing in this track window."
              />
            </template>
            <template v-else>
              <ResizablePlot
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
                  :placeholder="hrCurvePlaceholder"
                  :placeholder-error="Boolean(hrComparisonError)"
                  :error="hrComparisonError"
                  :loading-ids="hrLoadingIds"
                  allow-comparisons
                  @update:windows="hrComparisonWindows = $event"
                />
              </ResizablePlot>
            </template>
          </div>

          <template #expandableContent>
            <section
              id="block-heart-rate-analysis"
              class="overview-section"
              data-block-key="heart-rate-analysis"
            >
              <p v-if="tt.loading.value" class="empty text-muted">Loading heart-rate data…</p>
              <p v-else-if="!tt.track.value" class="empty text-muted">
                No track samples for this activity.
              </p>
              <LapAnalysisBar
                v-else
                :source="heartRateLapSource"
                :selected-index="heartRateLapIndex"
                :range="heartRateRange"
                :device-laps="deviceAnalysisLaps"
                :detected-laps="detectedAnalysisLaps"
                :total-duration="tt.totalDuration.value"
                :xs="analysisXs"
                :distance-xs="analysisDistanceXs"
                :x-domain="heartRateXDomain"
                :ys="heartRateYs"
                :unit="heartRateSpec.unit"
                metric="Heart rate"
                :axis-inset="heartRatePlotArea"
                @update:source="heartRateLap.onSource"
                @update:selected-index="heartRateLap.onIndex"
              />
            </section>
          </template>
        </ExpandableCard>

        <ExpandableCard
          v-if="!compactView && workout.ride && hasCadence"
          id="card-cadence"
          ref="cadenceCard"
          title="Cadence"
          icon="fa-solid fa-gauge-high"
          data-block-key="cadence"
          @expanded="onCadenceExpanded"
        >
          <template v-if="cadenceRange" #title-extra>
            <RangeSelectionBadge
              metric="Cadence"
              :start="cadenceRange.start"
              :end="cadenceRange.end"
              @clear="cadenceLap.clear"
            />
          </template>
          <template #actions>
            <div
              class="segmented"
              role="tablist"
              @keydown="onSegmentedKeydown"
              aria-label="Cadence view"
            >
              <button
                id="cadence-view-ride"
                type="button"
                class="segmented-btn"
                :class="{ active: cadenceView === 'ride' }"
                role="tab"
                :tabindex="cadenceView === 'ride' ? 0 : -1"
                :aria-selected="cadenceView === 'ride'"
                aria-controls="cadence-panel-active"
                @click="cadenceView = 'ride'"
              >
                Ride curve
              </button>
              <button
                id="cadence-view-distribution"
                type="button"
                class="segmented-btn"
                :class="{ active: cadenceView === 'distribution' }"
                role="tab"
                :tabindex="cadenceView === 'distribution' ? 0 : -1"
                :aria-selected="cadenceView === 'distribution'"
                aria-controls="cadence-panel-active"
                @click="cadenceView = 'distribution'"
              >
                Distribution
              </button>
            </div>
          </template>

          <div
            id="cadence-panel-active"
            role="tabpanel"
            :aria-labelledby="`cadence-view-${cadenceView}`"
          >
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
                :xs="analysisXs"
                :distance-xs="analysisDistanceXs"
                :ys="smoothedCadenceYs"
                v-model:smoothing="cadenceSmoothing"
                :overlay-xs="cadenceOverlay?.xs"
                :overlay-ys="cadenceOverlay?.ys"
                overlay-label="Planned block layout"
                :overlay-score="tt.track.value?.layout_match_score"
                :total-duration="tt.totalDuration.value"
                :range="cadenceRange"
                :height="METRIC_CHART_HEIGHT"
                v-model:x-domain="cadenceXDomain"
                @hover="onChartHover"
                @update:range="cadenceLap.onRange"
                @plot-area="cadencePlotArea = $event"
              />
            </ResizablePlot>
            <ResizablePlot
              v-else
              storage-key="workout-cadence-distribution"
              label="Resize cadence distribution height"
            >
              <MetricDistribution
                :title="cadenceSpec.label"
                :values="cadenceValues"
                :color-token="cadenceSpec.colorToken"
                :fill-color-token="cadenceSpec.strongFillToken"
                :unit="cadenceSpec.unit"
                :height="METRIC_CHART_HEIGHT"
                bin-mode="uniform"
              />
            </ResizablePlot>
          </div>

          <template #expandableContent>
            <section
              id="block-cadence-analysis"
              class="overview-section"
              data-block-key="cadence-analysis"
            >
              <p v-if="tt.loading.value" class="empty text-muted">Loading cadence data…</p>
              <p v-else-if="!tt.track.value" class="empty text-muted">
                No track samples for this activity.
              </p>
              <LapAnalysisBar
                v-else
                :source="cadenceLapSource"
                :selected-index="cadenceLapIndex"
                :range="cadenceRange"
                :device-laps="deviceAnalysisLaps"
                :detected-laps="detectedAnalysisLaps"
                :total-duration="tt.totalDuration.value"
                :xs="analysisXs"
                :distance-xs="analysisDistanceXs"
                :x-domain="cadenceXDomain"
                :ys="cadenceYs"
                :unit="cadenceSpec.unit"
                metric="Cadence"
                :axis-inset="cadencePlotArea"
                @update:source="cadenceLap.onSource"
                @update:selected-index="cadenceLap.onIndex"
              />
            </section>
          </template>
        </ExpandableCard>

        <ExpandableCard
          v-if="!compactView && showLaps"
          id="card-laps"
          title="Laps"
          icon="fa-solid fa-flag-checkered"
          data-block-key="laps"
        >
          <template #actions>
            <div
              class="segmented"
              role="tablist"
              @keydown="onSegmentedKeydown"
              aria-label="Laps view"
            >
              <button
                id="laps-view-detected"
                type="button"
                class="segmented-btn"
                :class="{ active: activeLapsView === 'detected' }"
                role="tab"
                :tabindex="activeLapsView === 'detected' ? 0 : -1"
                :aria-selected="activeLapsView === 'detected'"
                aria-controls="laps-panel-active"
                :disabled="!detectedLaps.length"
                @click="lapsView = 'detected'"
              >
                Automatic
              </button>
              <button
                id="laps-view-device"
                type="button"
                class="segmented-btn"
                :class="{ active: activeLapsView === 'device' }"
                role="tab"
                :tabindex="activeLapsView === 'device' ? 0 : -1"
                :aria-selected="activeLapsView === 'device'"
                aria-controls="laps-panel-active"
                :disabled="!deviceLaps.length"
                @click="lapsView = 'device'"
              >
                Manual
              </button>
            </div>
          </template>
          <div
            id="laps-panel-active"
            role="tabpanel"
            :aria-labelledby="`laps-view-${activeLapsView}`"
          >
            <LapTable
              :laps="visibleLaps"
              :per-kg="ridePowerPerKg"
              :weight-kg="workout.weight_kg"
              embedded
            />
          </div>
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

.overview-main.single {
  grid-template-columns: minmax(0, 1fr);
}

.ride-view-switch {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.ride-view-switch .segmented-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--numbers-6);
}

.ride-view-switch.collapsed {
  display: flex;
  width: var(--numbers-32);
  flex-direction: column;
}

.ride-view-switch.collapsed .segmented-btn {
  width: var(--numbers-32);
  height: var(--numbers-32);
  padding: 0;
}

.notes-error {
  margin: var(--numbers-8) 0 0;
  color: var(--content-negative);
  font-size: var(--text-size-body-compact);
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
  color: var(--content-brand);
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

.reset-layout {
  padding: var(--numbers-4) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  white-space: nowrap;
}

.reset-layout:hover {
  border-color: var(--color-brand);
  color: var(--content-brand);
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

.power-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--numbers-8);
}

.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-chart-title);
}

.empty.error {
  color: var(--content-negative);
}

@media (width <= 800px) {
  .overview-main {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (width <= 640px) {
  .map-block :deep(.route-map) {
    min-height: 240px;
  }
}
</style>
