<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  api,
  type AthleteDetail,
  type AthleteDurability,
  type AthleteEditPayload,
  type AthleteFtp,
  type AthleteHrCurve,
  type AthleteMap,
  type AthletePmc,
  type AthletePowerCurve,
  type CoachLink,
  type EffectiveThresholds,
  type InvitationCreated,
  type InvitationSummary,
  type FtpSource,
  type HrSource,
  type MapSource,
  type MatchAmbiguity,
  type PlannedWorkoutCreate,
  type ReceivedInvitation,
  type RecoveryDay,
  type SyncProgressEvent,
  type ThresholdEvent,
  type ThresholdHistoryPage,
  type ThresholdMetric,
  type WorkoutTemplateCreate,
  type WorkoutTemplatePatch,
} from "../lib/api";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import AthleteSettings from "../components/AthleteSettings.vue";
import AthleteRequests from "../components/AthleteRequests.vue";
import CoachesCard from "../components/CoachesCard.vue";
import SentInvitationsCard from "../components/SentInvitationsCard.vue";
import PmcChart, { PMC_SERIES, PMC_SERIES_ALL } from "../components/PmcChart.vue";
import ExpandableCard from "../components/ExpandableCard.vue";
import ProfileHrCard from "../components/ProfileHrCard.vue";
import ProfilePowerCard from "../components/ProfilePowerCard.vue";
import ProfileWeightCard from "../components/ProfileWeightCard.vue";
import ProfileRecoveryCard from "../components/ProfileRecoveryCard.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import ResizablePlot from "../components/ResizablePlot.vue";
import ChartLegendSelect from "../components/ChartLegendSelect.vue";
import FloatingTooltip from "../components/FloatingTooltip.vue";
import ChartSeriesToggle from "../components/ChartSeriesToggle.vue";
import TimeWindowSelect from "../components/TimeWindowSelect.vue";
import SyncProgressLog from "../components/SyncProgressLog.vue";
import AthleteHomeEmpty from "../components/AthleteHomeEmpty.vue";
import FitnessWeeklySummary from "../components/FitnessWeeklySummary.vue";
import ForecastingCalendar from "../components/ForecastingCalendar.vue";
import ForecastingWeeklySummary from "../components/ForecastingWeeklySummary.vue";
import WorkoutSessionsCard from "../components/WorkoutSessionsCard.vue";
import RouteRecordsCard from "../components/RouteRecordsCard.vue";
import PlanMatchModal from "../components/PlanMatchModal.vue";
import {
  timeWindowBounds,
  timeWindowLabel,
  timeWindowParams,
  timeWindowRangeLabels,
  todayIso,
  type TimeWindow,
} from "../lib/timeWindow";
import { currentPmcPoint } from "../lib/pmc";
import { hasPositiveWeight } from "../lib/format";
import {
  afterWorkToLevel,
  clampAfterWorkToMax,
  effortChip,
  effortQueryParams,
  snapAfterWork,
} from "../lib/effort";
import { recoveryBaselines } from "../lib/recoveryBaseline";
import {
  cssVar,
  defaultPowerCurveWindows,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import { defaultGroup } from "../lib/zones";
import type { PlannedRoute } from "../lib/plannedRoute";
import { fetchRouteElevations, fetchRouteLeg } from "../lib/routeServices";
import { clearCrumb, setCrumb, workspaceCrumbSelects } from "../composables/useBreadcrumb";
import { usePowerUnit } from "../composables/usePowerUnit";
import { getViewMode, resolveViewMode, currentUser, viewMode } from "../lib/auth";
import type { ActivityDescriptor } from "../lib/activity";
import ActivityDetailDrawer from "./activities/ActivityDetailDrawer.vue";

const props = defineProps<{ athleteId: string }>();

const route = useRoute();
const router = useRouter();
const { perKg: storedPowerPerKg } = usePowerUnit();

const athlete = ref<AthleteDetail | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const activeSection = ref<string>("profile");
const activeBlock = ref<string | null>(null);
const workspace = ref<InstanceType<typeof WorkspaceLayout> | null>(null);
const fitnessCard = ref<InstanceType<typeof ExpandableCard> | null>(null);
const powerCard = ref<InstanceType<typeof ProfilePowerCard> | null>(null);
const weightCard = ref<InstanceType<typeof ProfileWeightCard> | null>(null);
const hrCard = ref<InstanceType<typeof ProfileHrCard> | null>(null);
const forecastingCard = ref<InstanceType<typeof ExpandableCard> | null>(null);
const forecastSummary = ref<InstanceType<typeof ForecastingWeeklySummary> | null>(null);
const forecastingCalendar = ref<InstanceType<typeof ForecastingCalendar> | null>(null);
const routeRecordsCard = ref<InstanceType<typeof RouteRecordsCard> | null>(null);
const selectedActivity = ref<ActivityDescriptor | null>(null);
const drawerActivities = ref<ActivityDescriptor[]>([]);
const hasTpCookie = ref(false);
const inviteCoachSubmitting = ref(false);
const inviteCoachError = ref<string | null>(null);
const inviteCoachResult = ref<InvitationCreated | null>(null);
const settingsInviteSubmitting = ref(false);
const settingsInviteError = ref<string | null>(null);
const settingsInviteResult = ref<InvitationCreated | null>(null);
const coaches = ref<CoachLink[]>([]);
const coachesLoading = ref(false);
const coachesError = ref<string | null>(null);
const receivedInvitations = ref<ReceivedInvitation[]>([]);
const coachCardError = ref<string | null>(null);
const homeRequestError = ref<string | null>(null);
const coachingActionBusyId = ref<string | null>(null);
const replacedLinks = ref<Record<string, string>>({});
const TOP_SECTIONS = new Set(["profile", "planning", "settings"]);
const LEGACY_SUBITEM_TO_SECTION: Record<string, string> = {
  overview: "profile",
  summary: "profile",
  calendar: "planning",
  manager: "profile",
  "power-curve": "profile",
  hr: "profile",
  map: "profile",
  ftp: "profile",
  "planning-summary": "planning",
  "planning-calendar": "planning",
  "planning-forecast": "planning",
};
const LEGACY_BLOCK_KEYS: Record<string, string> = {
  overview: "fitness-status",
  summary: "fitness-weekly",
  calendar: "forecasting",
  "planning-summary": "forecasting-weekly",
  "planning-calendar": "forecasting",
  "planning-forecast": "forecasting",
  "power-zones": "power",
  "profile-power-curve": "power",
  "session-types": "workout-sessions",
};

function sectionFromRoute(): string {
  const s = String(route.query.section ?? "");
  if (TOP_SECTIONS.has(s)) return s;
  return LEGACY_SUBITEM_TO_SECTION[s] ?? "profile";
}

function blockFromRoute(): string | null {
  const hash = route.hash.replace(/^#/, "");
  if (hash) return LEGACY_BLOCK_KEYS[hash] ?? hash;
  const s = String(route.query.section ?? "");
  if (!TOP_SECTIONS.has(s) && LEGACY_SUBITEM_TO_SECTION[s]) {
    return LEGACY_BLOCK_KEYS[s] ?? s;
  }
  return null;
}

function syncRouteState(scrollToBlock = false) {
  activeSection.value = sectionFromRoute();
  activeBlock.value = blockFromRoute();
  if (scrollToBlock && activeBlock.value) {
    const key = activeBlock.value;
    void nextTick(async () => {
      await revealBlock(key);
      scrollToBlockKey(key);
    });
  }
}

function cardForBlock(key: string): { expand: () => void } | null {
  if (key === "fitness-status") return fitnessCard.value;
  if (key === "power") return powerCard.value;
  if (key === "weight") return weightCard.value;
  if (key === "heart-rate") return hrCard.value;
  if (key === "forecasting") return forecastingCard.value;
  if (key === "route-records") return routeRecordsCard.value;
  return null;
}

/** Opens the "See more" pane owning an anchor, so there is something to scroll to. */
async function revealBlock(key: string): Promise<void> {
  const parentKey = workspaceItems.value.find((item) => item.key === key)?.parentKey;
  const parent = workspaceItems.value.find((item) => item.key === parentKey);
  if (!parent?.parentKey) return;
  cardForBlock(parent.key)?.expand();
  await nextTick();
}

function scrollToBlockKey(key: string) {
  workspace.value?.scrollElement
    ?.querySelector<HTMLElement>(`#block-${key}`)
    ?.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Profile charts carry their own window selector, inline in the chart corner.
const profilePmcWindow = ref<TimeWindow>({ preset: "3m" });
const profilePmcSeries = ref<string[]>([...PMC_SERIES_ALL]);
const profilePmcData = ref<AthletePmc | null>(null);
const profilePmcLoading = ref(false);
const profilePmcError = ref<string | null>(null);

// Sidebar values keep the last good answer; a failed refresh must not blank them.
const glancePmc = ref<ReturnType<typeof currentPmcPoint>>(null);
const showGlanceStats = computed(
  () => activeSection.value === "profile" || activeSection.value === "planning"
);
const powerPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(athlete.value?.weight_kg)
);

/** Dates the stored thresholds took effect, shown in the glance tooltips. */
const currentThresholds = ref<EffectiveThresholds | null>(null);

// Last month of nights: the newest one is the glance value, the rest its usual level.
const glanceRecoveryDays = ref<RecoveryDay[]>([]);
const glanceRecoveryBaselines = computed(() => recoveryBaselines(glanceRecoveryDays.value));

async function loadCurrentThresholds() {
  try {
    currentThresholds.value = await api.effectiveThresholds(props.athleteId, todayIso());
  } catch {
    currentThresholds.value = null;
  }
}

const profileWeightWindow = ref<TimeWindow>({ preset: "1y" });

// The Recovery card averages whatever window the reader picks in its header.
const profileRecoveryWindow = ref<TimeWindow>({ preset: "1m" });
const profileRecoveryDays = ref<RecoveryDay[]>([]);
const profileRecoveryLoading = ref(false);
const profileRecoveryError = ref<string | null>(null);

async function loadProfileRecovery() {
  const { start, end } = timeWindowBounds(profileRecoveryWindow.value);
  profileRecoveryLoading.value = true;
  profileRecoveryError.value = null;
  try {
    profileRecoveryDays.value = await api.recoveryDays(props.athleteId, start, end);
  } catch (e) {
    profileRecoveryDays.value = [];
    profileRecoveryError.value = (e as Error).message;
  } finally {
    profileRecoveryLoading.value = false;
  }
}

async function loadGlanceRecovery() {
  const { start, end } = timeWindowBounds({ preset: "1m" });
  try {
    glanceRecoveryDays.value = await api.recoveryDays(props.athleteId, start, end);
  } catch {
    glanceRecoveryDays.value = [];
  }
}

let pmcLoadId = 0;

async function loadProfilePmc() {
  if (!athlete.value) return;
  const id = ++pmcLoadId;
  profilePmcLoading.value = true;
  profilePmcError.value = null;
  try {
    const data = await api.athletePmc(athlete.value.athlete_id, {
      ...timeWindowParams(profilePmcWindow.value),
      forecastDays: 0,
    });
    if (id !== pmcLoadId) return;
    profilePmcData.value = data;
    glancePmc.value = currentPmcPoint(data.points);
  } catch (e) {
    if (id !== pmcLoadId) return;
    profilePmcData.value = null;
    profilePmcError.value = (e as Error).message;
  } finally {
    if (id === pmcLoadId) profilePmcLoading.value = false;
  }
}

const profilePmcPlaceholder = computed<string | null>(() => {
  if ((profilePmcData.value?.points.length ?? 0) > 0) return null;
  if (profilePmcLoading.value) return "Loading fitness status…";
  if (profilePmcError.value) return profilePmcError.value;
  return "No TSS data yet for this athlete. Sync some workouts first.";
});

watch(profilePmcWindow, () => {
  if (activeSection.value === "profile") loadProfilePmc();
});

type ProfilePcSeries = PowerCurveWindow & {
  data: AthletePowerCurve | null;
  loading: boolean;
  error: string | null;
};

const profilePcSeries = ref<ProfilePcSeries[]>(
  defaultPowerCurveWindows().map((item) => ({
    ...item,
    data: null,
    loading: false,
    error: null,
  }))
);

const profilePcWindows = computed({
  get: (): PowerCurveWindow[] =>
    profilePcSeries.value.map(({ id, window, color, afterWork }) => ({
      id,
      window,
      color,
      afterWork,
    })),
  set: (next) => applyProfilePcWindows(next),
});

const profilePcLegendSeries = computed(() =>
  profilePcSeries.value.map((item) => {
    const level = afterWorkToLevel(item.afterWork, powerPerKg.value, athlete.value?.weight_kg);
    return {
      color: cssVar(item.color),
      range: timeWindowRangeLabels(item.window),
      ...(level > 0 ? { chip: effortChip(level, powerPerKg.value) } : {}),
    };
  })
);

const profilePcChartWindows = computed(() =>
  profilePcSeries.value.map((item) => ({
    id: item.id,
    label: timeWindowLabel(item.window),
    colorToken: item.color,
    points: item.data?.points ?? [],
  }))
);

const profilePcRideCounts = computed(() => {
  const counts: Record<string, number> = {};
  for (const item of profilePcSeries.value) {
    if (item.data && !item.loading) counts[item.id] = item.data.ride_count;
  }
  return counts;
});

const profilePcMaxWorks = computed(() => {
  const works: Record<string, number> = {};
  for (const item of profilePcSeries.value) {
    if (item.data && !item.loading && item.data.max_work != null) {
      works[item.id] = item.data.max_work;
    }
  }
  return works;
});

const profilePcLoadingIds = computed(() =>
  profilePcSeries.value.filter((item) => item.loading).map((item) => item.id)
);

const profilePcEffortMax = computed(
  () =>
    profilePcSeries.value.find((item) => item.data?.history_max_work != null)?.data
      ?.history_max_work ?? null
);

const profilePcHasChart = computed(() =>
  profilePcSeries.value.some((item) => (item.data?.points.length ?? 0) > 0)
);

const profilePcLoading = computed(
  () =>
    profilePcSeries.value.some((item) => item.loading) &&
    !profilePcSeries.value.some((item) => (item.data?.points.length ?? 0) > 0)
);

const profilePcError = computed(() =>
  curveError(profilePcSeries.value, profilePcSeries.value.length > 1)
);

/** A single curve keeps the raw error; several curves are named by their dates. */
function curveError(
  series: { window: TimeWindow; error: string | null }[],
  labelEach: boolean
): string | null {
  const failed = series.filter((item) => item.error != null);
  if (failed.length === 0) return null;
  if (!labelEach) return failed[0]!.error;
  return failed
    .map((item) => {
      const { start, end } = timeWindowRangeLabels(item.window);
      return `from ${start} to ${end}: ${item.error}`;
    })
    .join(" · ");
}

function applyProfilePcWindows(next: PowerCurveWindow[]) {
  const prevById = new Map(profilePcSeries.value.map((item) => [item.id, item]));
  profilePcSeries.value = next.map((item) => {
    const prev = prevById.get(item.id);
    const same =
      prev != null &&
      windowIdentity(prev.window, prev.afterWork) === windowIdentity(item.window, item.afterWork);
    return {
      id: item.id,
      window: item.window,
      color: item.color,
      afterWork: item.afterWork,
      // Keep the previous curve on screen until the new one arrives.
      data: prev?.data ?? null,
      loading: same ? prev.loading : false,
      error: same ? prev.error : null,
    };
  });
  for (const item of next) {
    const prev = prevById.get(item.id);
    if (
      !prev ||
      windowIdentity(prev.window, prev.afterWork) !== windowIdentity(item.window, item.afterWork)
    ) {
      void loadProfilePowerCurveSeries(item.id);
    }
  }
}

async function loadProfilePowerCurveSeries(id: string) {
  if (!athlete.value) return;
  const index = profilePcSeries.value.findIndex((item) => item.id === id);
  if (index < 0) return;
  const series = profilePcSeries.value[index];
  const perKg = powerPerKg.value;
  const weightKg = athlete.value.weight_kg;
  const identity = windowIdentity(series.window, series.afterWork);
  const level = afterWorkToLevel(series.afterWork, perKg, weightKg);
  const params = {
    ...timeWindowParams(series.window),
    perKg,
    ...effortQueryParams(level, perKg),
  };
  if (series.window.preset === "custom" && params.start == null) {
    profilePcSeries.value[index] = { ...series, loading: false, error: null };
    return;
  }
  profilePcSeries.value[index] = { ...series, loading: true, error: null };
  try {
    const data = await api.athletePowerCurve(athlete.value.athlete_id, params);
    if (params.perKg !== powerPerKg.value) return;
    const current = profilePcSeries.value.findIndex((item) => item.id === id);
    if (current < 0) return;
    const currentItem = profilePcSeries.value[current];
    if (windowIdentity(currentItem.window, currentItem.afterWork) !== identity) return;
    const clamped = clampAfterWorkToMax(currentItem.afterWork, data.max_work, perKg, weightKg);
    if (clamped != null) {
      profilePcSeries.value[current] = { ...currentItem, afterWork: clamped };
      void loadProfilePowerCurveSeries(id);
      return;
    }
    profilePcSeries.value[current] = { ...currentItem, data, loading: false, error: null };
  } catch (e) {
    if (params.perKg !== powerPerKg.value) return;
    const current = profilePcSeries.value.findIndex((item) => item.id === id);
    if (current < 0) return;
    const currentItem = profilePcSeries.value[current];
    if (windowIdentity(currentItem.window, currentItem.afterWork) !== identity) return;
    profilePcSeries.value[current] = {
      ...currentItem,
      data: null,
      loading: false,
      error: (e as Error).message,
    };
  }
}

async function loadProfilePowerCurve() {
  await Promise.all(profilePcSeries.value.map((item) => loadProfilePowerCurveSeries(item.id)));
}

type ProfileHrSeries = PowerCurveWindow & {
  data: AthleteHrCurve | null;
  loading: boolean;
  error: string | null;
};

const profileHrSeries = ref<ProfileHrSeries[]>(
  defaultPowerCurveWindows().map((item) => ({
    ...item,
    data: null,
    loading: false,
    error: null,
  }))
);

const profileHrWindows = computed({
  get: (): PowerCurveWindow[] =>
    profileHrSeries.value.map(({ id, window, color, afterWork }) => ({
      id,
      window,
      color,
      afterWork,
    })),
  set: (next) => applyProfileHrWindows(next),
});

const profileHrLegendSeries = computed(() =>
  profileHrSeries.value.map((item) => ({
    color: cssVar(item.color),
    range: timeWindowRangeLabels(item.window),
  }))
);

const profileHrChartWindows = computed(() =>
  profileHrSeries.value.map((item) => ({
    id: item.id,
    label: timeWindowLabel(item.window),
    colorToken: item.color,
    points: item.data?.points ?? [],
  }))
);

const profileHrRideCounts = computed(() => {
  const counts: Record<string, number> = {};
  for (const item of profileHrSeries.value) {
    if (item.data && !item.loading) counts[item.id] = item.data.ride_count;
  }
  return counts;
});

const profileHrLoadingIds = computed(() =>
  profileHrSeries.value.filter((item) => item.loading).map((item) => item.id)
);

const profileHrHasChart = computed(() =>
  profileHrSeries.value.some((item) => (item.data?.points.length ?? 0) > 0)
);

const profileHrLoading = computed(
  () =>
    profileHrSeries.value.some((item) => item.loading) &&
    !profileHrSeries.value.some((item) => (item.data?.points.length ?? 0) > 0)
);

const profileHrError = computed(() =>
  curveError(profileHrSeries.value, profileHrSeries.value.length > 1)
);

function applyProfileHrWindows(next: PowerCurveWindow[]) {
  const prevById = new Map(profileHrSeries.value.map((item) => [item.id, item]));
  profileHrSeries.value = next.map((item) => {
    const prev = prevById.get(item.id);
    const same =
      prev != null &&
      windowIdentity(prev.window, prev.afterWork) === windowIdentity(item.window, item.afterWork);
    return {
      id: item.id,
      window: item.window,
      color: item.color,
      afterWork: item.afterWork,
      // Keep the previous curve on screen until the new one arrives.
      data: prev?.data ?? null,
      loading: same ? prev.loading : false,
      error: same ? prev.error : null,
    };
  });
  for (const item of next) {
    const prev = prevById.get(item.id);
    if (
      !prev ||
      windowIdentity(prev.window, prev.afterWork) !== windowIdentity(item.window, item.afterWork)
    ) {
      void loadProfileHrCurveSeries(item.id);
    }
  }
}

async function loadProfileHrCurveSeries(id: string) {
  if (!athlete.value) return;
  const index = profileHrSeries.value.findIndex((item) => item.id === id);
  if (index < 0) return;
  const series = profileHrSeries.value[index];
  const identity = windowIdentity(series.window, series.afterWork);
  const params = timeWindowParams(series.window);
  if (series.window.preset === "custom" && params.start == null) {
    profileHrSeries.value[index] = { ...series, loading: false, error: null };
    return;
  }
  profileHrSeries.value[index] = { ...series, loading: true, error: null };
  try {
    const data = await api.athleteHrCurve(athlete.value.athlete_id, params);
    const current = profileHrSeries.value.findIndex((item) => item.id === id);
    if (current < 0) return;
    const currentItem = profileHrSeries.value[current];
    if (windowIdentity(currentItem.window, currentItem.afterWork) !== identity) return;
    profileHrSeries.value[current] = {
      ...currentItem,
      data,
      loading: false,
      error: null,
    };
  } catch (e) {
    const current = profileHrSeries.value.findIndex((item) => item.id === id);
    if (current < 0) return;
    const currentItem = profileHrSeries.value[current];
    if (windowIdentity(currentItem.window, currentItem.afterWork) !== identity) return;
    profileHrSeries.value[current] = {
      ...currentItem,
      data: null,
      loading: false,
      error: (e as Error).message,
    };
  }
}

async function loadProfileHrCurve() {
  await Promise.all(profileHrSeries.value.map((item) => loadProfileHrCurveSeries(item.id)));
}

const profileEstimateWindow = ref<TimeWindow>({ preset: "3m" });
const profileMapData = ref<AthleteMap | null>(null);
const profileMapChartData = ref<AthleteMap | null>(null);
const profileMapLoading = ref(false);
const profileMapError = ref<string | null>(null);
const profileFtpData = ref<AthleteFtp | null>(null);
const profileFtpChartData = ref<AthleteFtp | null>(null);
const profileFtpLoading = ref(false);
const profileFtpError = ref<string | null>(null);
const profileDurabilityWindow = ref<TimeWindow>({ preset: "3m" });
const profileDurability = ref<AthleteDurability | null>(null);
const profileDurabilityLoading = ref(false);
const profileDurabilityError = ref<string | null>(null);
let durabilityRequest = 0;
const thresholdsSaving = ref(false);
const THRESHOLD_HISTORY_PAGE_SIZE = 10;

function thresholdHistoryState(metric: ThresholdMetric) {
  const page = ref<ThresholdHistoryPage>({
    items: [],
    total: 0,
    page: 1,
    page_size: THRESHOLD_HISTORY_PAGE_SIZE,
  });
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function load(next = page.value.page) {
    loading.value = true;
    error.value = null;
    try {
      page.value = await api.thresholdHistory(
        props.athleteId,
        metric,
        next,
        THRESHOLD_HISTORY_PAGE_SIZE
      );
    } catch (e) {
      error.value = (e as Error).message;
    } finally {
      loading.value = false;
    }
  }

  return reactive({ page, loading, error, load });
}

const ftpHistory = thresholdHistoryState("ftp");
const mapHistory = thresholdHistoryState("map");
const hrHistory = thresholdHistoryState("hr_max");
const weightHistory = thresholdHistoryState("weight_kg");
const weightChartEvents = ref<ThresholdEvent[]>([]);
const weightChartLoading = ref(false);
const weightChartError = ref<string | null>(null);
const deletingHistoryId = ref<number | null>(null);

async function loadWeightChartHistory() {
  weightChartLoading.value = true;
  weightChartError.value = null;
  try {
    const first = await api.thresholdHistory(props.athleteId, "weight_kg", 1, 100);
    const rest = await Promise.all(
      Array.from({ length: Math.max(0, Math.ceil(first.total / 100) - 1) }, (_, index) =>
        api.thresholdHistory(props.athleteId, "weight_kg", index + 2, 100)
      )
    );
    weightChartEvents.value = [...first.items, ...rest.flatMap((page) => page.items)];
  } catch (e) {
    weightChartEvents.value = [];
    weightChartError.value = (e as Error).message;
  } finally {
    weightChartLoading.value = false;
  }
}

async function loadProfileEstimates() {
  if (!athlete.value) return;
  const opts = timeWindowParams(profileEstimateWindow.value);
  const perKg = powerPerKg.value;
  profileMapLoading.value = true;
  profileFtpLoading.value = true;
  profileMapError.value = null;
  profileFtpError.value = null;
  try {
    const mapWatts = api.athleteMap(athlete.value.athlete_id, opts);
    const ftpWatts = api.athleteFtp(athlete.value.athlete_id, opts);
    const [map, ftp, mapChart, ftpChart] = await Promise.all([
      mapWatts,
      ftpWatts,
      perKg ? api.athleteMap(athlete.value.athlete_id, { ...opts, perKg: true }) : mapWatts,
      perKg ? api.athleteFtp(athlete.value.athlete_id, { ...opts, perKg: true }) : ftpWatts,
    ]);
    if (perKg !== powerPerKg.value) return;
    profileMapData.value = map;
    profileFtpData.value = ftp;
    profileMapChartData.value = mapChart;
    profileFtpChartData.value = ftpChart;
  } catch (e) {
    if (perKg !== powerPerKg.value) return;
    profileMapError.value = (e as Error).message;
    profileFtpError.value = (e as Error).message;
  } finally {
    if (perKg === powerPerKg.value) {
      profileMapLoading.value = false;
      profileFtpLoading.value = false;
    }
  }
}

async function loadProfileDurability() {
  if (!athlete.value) return;
  const request = ++durabilityRequest;
  const params = timeWindowParams(profileDurabilityWindow.value);
  const perKg = powerPerKg.value;
  if (profileDurabilityWindow.value.preset === "custom" && params.start == null) {
    profileDurability.value = null;
    profileDurabilityLoading.value = false;
    profileDurabilityError.value = null;
    return;
  }
  profileDurabilityLoading.value = true;
  profileDurabilityError.value = null;
  try {
    const data = await api.athleteDurability(athlete.value.athlete_id, {
      ...params,
      workUnit: perKg ? "kj_per_kg" : "kj",
      perKg,
    });
    if (request !== durabilityRequest) return;
    profileDurability.value = data;
  } catch (e) {
    if (request !== durabilityRequest) return;
    profileDurability.value = null;
    profileDurabilityError.value = (e as Error).message;
  } finally {
    if (request === durabilityRequest) profileDurabilityLoading.value = false;
  }
}

function clearProfilePowerData() {
  profilePcSeries.value = profilePcSeries.value.map((item) => ({
    ...item,
    data: null,
    loading: false,
    error: null,
  }));
  profileMapData.value = null;
  profileMapChartData.value = null;
  profileFtpData.value = null;
  profileFtpChartData.value = null;
  profileMapLoading.value = false;
  profileFtpLoading.value = false;
  profileMapError.value = null;
  profileFtpError.value = null;
  durabilityRequest += 1;
  profileDurability.value = null;
  profileDurabilityLoading.value = false;
  profileDurabilityError.value = null;
}

watch(powerPerKg, (next) => {
  const weightKg = athlete.value?.weight_kg;
  profilePcSeries.value = profilePcSeries.value.map((item) => ({
    ...item,
    afterWork: snapAfterWork(item.afterWork, next, weightKg),
  }));
  clearProfilePowerData();
  if (activeSection.value !== "profile" || !athlete.value) return;
  void loadProfilePowerCurve();
  void loadProfileEstimates();
  void loadProfileDurability();
});

watch(profileEstimateWindow, () => {
  if (activeSection.value === "profile") loadProfileEstimates();
});

watch(profileDurabilityWindow, () => {
  if (activeSection.value === "profile") void loadProfileDurability();
});

const profileHrEstimateWindow = ref<TimeWindow>({ preset: "3m" });
const profileHrObserved = ref<{
  hr_max: number | null;
  best_day: string | null;
  workout_count: number;
} | null>(null);
const profileHrObservedLoading = ref(false);
const profileHrObservedError = ref<string | null>(null);
const profileHrDistribution = ref<number[]>([]);
const profileHrDistributionLoading = ref(false);
const profileHrDistributionError = ref<string | null>(null);

function hrEstimateWindowFromSource(source: HrSource | null): TimeWindow {
  if (source === "window_6m") return { preset: "6m" };
  if (source === "window_1y") return { preset: "1y" };
  return { preset: "3m" };
}

async function loadProfileHrObserved() {
  if (!athlete.value) return;
  const opts = timeWindowParams(profileHrEstimateWindow.value);
  if (profileHrEstimateWindow.value.preset === "custom" && opts.start == null) {
    profileHrObserved.value = null;
    profileHrObservedLoading.value = false;
    profileHrObservedError.value = null;
    return;
  }
  profileHrObservedLoading.value = true;
  profileHrObservedError.value = null;
  try {
    const data = await api.athleteHrMax(athlete.value.athlete_id, opts);
    profileHrObserved.value = data.observed
      ? {
          hr_max: data.observed.hr_max,
          best_day: data.observed.best_day,
          workout_count: data.observed.workout_count,
        }
      : null;
  } catch (e) {
    profileHrObservedError.value = (e as Error).message;
    profileHrObserved.value = null;
  } finally {
    profileHrObservedLoading.value = false;
  }
}

async function loadProfileHrDistribution() {
  if (!athlete.value) return;
  const opts = timeWindowParams(profileHrEstimateWindow.value);
  if (profileHrEstimateWindow.value.preset === "custom" && opts.start == null) {
    profileHrDistribution.value = [];
    profileHrDistributionLoading.value = false;
    profileHrDistributionError.value = null;
    return;
  }
  profileHrDistributionLoading.value = true;
  profileHrDistributionError.value = null;
  try {
    const data = await api.athleteHrDistribution(athlete.value.athlete_id, opts);
    profileHrDistribution.value = data.seconds_per_bpm;
  } catch (e) {
    profileHrDistributionError.value = (e as Error).message;
    profileHrDistribution.value = [];
  } finally {
    profileHrDistributionLoading.value = false;
  }
}

watch(profileHrEstimateWindow, () => {
  if (activeSection.value !== "profile") return;
  void loadProfileHrObserved();
  void loadProfileHrDistribution();
});

async function saveThresholds(body: {
  ftp_watts: number | null;
  map_watts: number | null;
  ftp_source: FtpSource | null;
  map_source: MapSource | null;
  threshold_effective_on: string;
}) {
  thresholdsSaving.value = true;
  try {
    athlete.value = await api.editAthlete(props.athleteId, body);
    await Promise.all([ftpHistory.load(1), mapHistory.load(1), loadCurrentThresholds()]);
  } finally {
    thresholdsSaving.value = false;
  }
}

async function saveHrMax(body: {
  hr_max_bpm: number | null;
  hr_source: HrSource | null;
  threshold_effective_on: string;
}) {
  thresholdsSaving.value = true;
  try {
    athlete.value = await api.editAthlete(props.athleteId, body);
    await Promise.all([hrHistory.load(1), loadCurrentThresholds()]);
  } finally {
    thresholdsSaving.value = false;
  }
}

async function saveWeight(body: {
  weight_kg: number;
  weight_source: "manual";
  threshold_effective_on: string;
}) {
  thresholdsSaving.value = true;
  try {
    athlete.value = await api.editAthlete(props.athleteId, body);
    await Promise.all([weightHistory.load(1), loadWeightChartHistory(), loadCurrentThresholds()]);
  } finally {
    thresholdsSaving.value = false;
  }
}

async function deleteThresholdHistory(event: ThresholdEvent) {
  const label =
    event.metric === "hr_max"
      ? "HRmax"
      : event.metric === "weight_kg"
        ? "Weight"
        : event.metric.toUpperCase();
  if (!confirm(`Delete the ${label} entry effective on ${event.effective_on}?`)) return;
  const history = {
    ftp: ftpHistory,
    map: mapHistory,
    hr_max: hrHistory,
    weight_kg: weightHistory,
  }[event.metric];
  deletingHistoryId.value = event.id;
  try {
    await api.deleteThresholdEvent(props.athleteId, event.id);
    athlete.value = await api.athlete(props.athleteId);
    const current = history.page;
    await Promise.all([
      history.load(
        current.items.length === 1 && current.page > 1 ? current.page - 1 : current.page
      ),
      loadCurrentThresholds(),
      event.metric === "weight_kg" ? loadWeightChartHistory() : Promise.resolve(),
    ]);
  } finally {
    deletingHistoryId.value = null;
  }
}

// TrainingPeaks-synced FTP, used by the Profile power card.
const tpFtp = computed<number | null>(() => {
  const group = defaultGroup(athlete.value?.settings?.powerZones);
  const t = group?.threshold;
  return typeof t === "number" && t > 0 ? t : null;
});

function athleteDisplayName(): string {
  const a = athlete.value;
  if (!a) return "Athlete";
  const parts = [a.first_name, a.last_name].filter(Boolean);
  if (parts.length) return parts.join(" ");
  return a.email ?? "Athlete";
}

function updateCrumb() {
  if (!athlete.value) {
    clearCrumb();
    return;
  }
  const mode = currentUser.value ? resolveViewMode(currentUser.value) : getViewMode();
  if (mode === "athlete") {
    clearCrumb();
    return;
  }
  setCrumb({
    athlete: {
      athleteId: props.athleteId,
      label: athleteDisplayName(),
      to: `/athletes/${props.athleteId}`,
    },
    ...workspaceCrumbSelects(
      workspaceItems.value,
      activeSection.value,
      activeBlock.value,
      onSelect
    ),
  });
}

async function load() {
  loading.value = true;
  error.value = null;
  athlete.value = null;
  profilePmcData.value = null;
  pmcLoadId += 1;
  profilePmcLoading.value = false;
  glancePmc.value = null;
  clearProfilePowerData();
  syncRouteState();
  try {
    athlete.value = await api.athlete(props.athleteId);
    if (athlete.value?.hr_source) {
      profileHrEstimateWindow.value = hrEstimateWindowFromSource(athlete.value.hr_source);
    }
    await Promise.all([
      ftpHistory.load(1),
      mapHistory.load(1),
      hrHistory.load(1),
      weightHistory.load(1),
      loadWeightChartHistory(),
      loadProfilePmc(),
      loadCurrentThresholds(),
      loadGlanceRecovery(),
      loadTpCookieState(),
    ]);
    if (isOwnProfile.value) {
      await Promise.all([loadInvites(), loadCoaches(), loadReceivedInvitations()]);
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
    syncRouteState(true);
    updateCrumb();
    await nextTick();
    refreshScrollspy();
  }
}

const isOwnProfile = computed(() => currentUser.value?.owned_athlete_id === props.athleteId);

const invites = ref<InvitationSummary[]>([]);
const invitesLoading = ref(false);
const invitesError = ref<string | null>(null);

async function loadInvites() {
  invitesLoading.value = true;
  invitesError.value = null;
  try {
    invites.value = await api.listInvitations();
  } catch (e) {
    invitesError.value = (e as Error).message;
  } finally {
    invitesLoading.value = false;
  }
}

const coachingRequests = computed(() =>
  receivedInvitations.value.filter(
    (invite) => invite.kind === "coach_invites_athlete" && !invite.athlete_display
  )
);
const permissionRequests = computed(() =>
  coaches.value.filter((coach) => coach.integrations_requested_at != null)
);
const sentCoachInvites = computed(() =>
  invites.value.filter((invite) => invite.kind === "athlete_invites_coach")
);

async function loadCoaches() {
  coachesLoading.value = true;
  coachesError.value = null;
  try {
    coaches.value = await api.listCoaches(props.athleteId);
  } catch (e) {
    coaches.value = [];
    coachesError.value = (e as Error).message;
  } finally {
    coachesLoading.value = false;
  }
}

async function loadReceivedInvitations() {
  try {
    receivedInvitations.value = await api.listReceivedInvitations();
  } catch {
    receivedInvitations.value = [];
  }
}

async function submitSettingsCoachInvitation(payload: {
  email: string;
  canManageIntegrations: boolean;
}) {
  settingsInviteSubmitting.value = true;
  settingsInviteError.value = null;
  try {
    settingsInviteResult.value = await api.createInvitation({
      kind: "athlete_invites_coach",
      invitee_email: payload.email,
      can_manage_integrations: payload.canManageIntegrations,
    });
    await loadInvites();
  } catch (e) {
    settingsInviteError.value = (e as Error).message;
  } finally {
    settingsInviteSubmitting.value = false;
  }
}

async function setCoachPermission(coachUserId: string, allowed: boolean) {
  coachingActionBusyId.value = coachUserId;
  coachCardError.value = null;
  try {
    const updated = await api.setCoachIntegrationPermission(props.athleteId, coachUserId, allowed);
    coaches.value = coaches.value.map((coach) =>
      coach.coach_user_id === coachUserId ? updated : coach
    );
  } catch (e) {
    coachCardError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

function onSetCoachPermission(payload: { coachUserId: string; allowed: boolean }) {
  void setCoachPermission(payload.coachUserId, payload.allowed);
}

async function removeCoach(coachUserId: string) {
  coachingActionBusyId.value = coachUserId;
  coachCardError.value = null;
  try {
    await api.removeCoach(props.athleteId, coachUserId);
    coaches.value = coaches.value.filter((coach) => coach.coach_user_id !== coachUserId);
  } catch (e) {
    coachCardError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function replaceCoachInviteLink(invitationId: string) {
  coachingActionBusyId.value = invitationId;
  coachCardError.value = null;
  try {
    const created = await api.replaceInvitationLink(invitationId);
    replacedLinks.value = { ...replacedLinks.value, [invitationId]: created.accept_url };
    invites.value = invites.value.map((invite) =>
      invite.id === invitationId ? { ...invite, expires_at: created.expires_at } : invite
    );
  } catch (e) {
    coachCardError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function cancelCoachInvitation(invitationId: string) {
  coachingActionBusyId.value = invitationId;
  coachCardError.value = null;
  try {
    await api.deleteInvitation(invitationId);
    invites.value = invites.value.filter((invite) => invite.id !== invitationId);
  } catch (e) {
    coachCardError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function acceptCoachingRequest(payload: { id: string; canManageIntegrations: boolean }) {
  coachingActionBusyId.value = payload.id;
  homeRequestError.value = null;
  try {
    const resp = await api.acceptInvitationById(payload.id, payload.canManageIntegrations);
    currentUser.value = resp.user;
    receivedInvitations.value = receivedInvitations.value.filter(
      (invite) => invite.id !== payload.id
    );
    await loadCoaches();
  } catch (e) {
    homeRequestError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function declineCoachingRequest(invitationId: string) {
  coachingActionBusyId.value = invitationId;
  homeRequestError.value = null;
  try {
    await api.declineInvitationById(invitationId);
    receivedInvitations.value = receivedInvitations.value.filter(
      (invite) => invite.id !== invitationId
    );
    await loadCoaches();
  } catch (e) {
    homeRequestError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function allowIntegrations(coachUserId: string) {
  coachingActionBusyId.value = coachUserId;
  homeRequestError.value = null;
  try {
    const updated = await api.setCoachIntegrationPermission(props.athleteId, coachUserId, true);
    coaches.value = coaches.value.map((coach) =>
      coach.coach_user_id === coachUserId ? updated : coach
    );
  } catch (e) {
    homeRequestError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function dismissIntegrationRequest(coachUserId: string) {
  coachingActionBusyId.value = coachUserId;
  homeRequestError.value = null;
  try {
    await api.clearIntegrationRequest(props.athleteId, coachUserId);
    coaches.value = coaches.value.map((coach) =>
      coach.coach_user_id === coachUserId ? { ...coach, integrations_requested_at: null } : coach
    );
  } catch (e) {
    homeRequestError.value = (e as Error).message;
  } finally {
    coachingActionBusyId.value = null;
  }
}

async function editAthlete(body: AthleteEditPayload) {
  await api.editAthlete(props.athleteId, body);
}
async function listTpAthletes() {
  return api.getCoachTpAthletes();
}
async function loadTpCookieState() {
  try {
    hasTpCookie.value = (await api.getCoachTpCredentials()).connected;
  } catch {
    hasTpCookie.value = false;
  }
}
async function saveTpCookie(cookie: string) {
  if (cookie.length < 10) {
    throw new Error("Paste your Production_tpAuth cookie value.");
  }
  await api.setCoachTpCredentials(cookie);
  hasTpCookie.value = true;
}
async function connectTp(tpAthleteId: number) {
  await api.connectAthleteTrainingPeaks(props.athleteId, tpAthleteId);
}
async function disconnectTp() {
  await api.disconnectAthleteTrainingPeaks(props.athleteId);
}
async function syncActivitiesFn() {
  await api.syncAthlete(props.athleteId);
}

async function connectPolar() {
  const { authorization_url } = await api.polarConnect(props.athleteId);
  window.location.assign(authorization_url);
}

async function disconnectPolar() {
  await api.polarDisconnect(props.athleteId);
}

function loadRecovery(start: string, end: string) {
  return api.recoveryDays(props.athleteId, start, end);
}

const syncing = ref(false);
const syncChecked = ref(false);
const syncError = ref<string | null>(null);
const syncLogOpen = ref(false);
const syncLogRunning = ref(false);
const syncLogIntegration = ref("TrainingPeaks");
const syncLogCurrent = ref(0);
const syncLogTotal = ref(0);
let syncLogCloseTimer: ReturnType<typeof setTimeout> | null = null;

const showEmptyHome = computed(
  () =>
    isOwnProfile.value &&
    athlete.value !== null &&
    athlete.value.workout_count === 0 &&
    syncChecked.value &&
    !syncing.value &&
    !syncLogRunning.value
);

const syncAction = computed(() => {
  if (athlete.value?.tp_athlete_id == null && athlete.value?.polar_user_id == null) {
    return undefined;
  }
  if (syncing.value) {
    return {
      icon: "fa-solid fa-rotate fa-spin",
      label: "Syncing all integrations…",
      disabled: true,
    };
  }
  if (syncError.value) {
    return {
      icon: "fa-solid fa-triangle-exclamation",
      label: `Sync incomplete: ${syncError.value}`,
    };
  }
  return { icon: "fa-solid fa-rotate", label: "Sync all integrations" };
});

function applySyncProgress(event: SyncProgressEvent) {
  if (event.integrations?.length) {
    syncLogIntegration.value = event.integrations[0];
  } else if (event.integration) {
    syncLogIntegration.value = event.integration;
  }
  if (event.kind === "listed" || event.kind === "item") {
    if (event.current != null) syncLogCurrent.value = event.current;
    if (event.total != null) syncLogTotal.value = event.total;
  }
  if (event.kind === "done" && event.ambiguities?.length) {
    matchAmbiguities.value = event.ambiguities;
  }
}

async function syncActivities() {
  if (syncLogCloseTimer != null) {
    clearTimeout(syncLogCloseTimer);
    syncLogCloseTimer = null;
  }
  syncing.value = true;
  syncError.value = null;
  syncLogOpen.value = true;
  syncLogRunning.value = true;
  syncLogCurrent.value = 0;
  syncLogTotal.value = 0;
  let sawDone = false;
  try {
    await api.syncAthleteStream(props.athleteId, (event) => {
      applySyncProgress(event);
      if (event.kind === "done") sawDone = true;
      if (event.kind === "error") {
        syncError.value = event.message;
      }
    });
    if (!sawDone && !syncError.value) {
      syncError.value = "Lost the sync progress; reload to see its status.";
      return;
    }
    if (syncError.value) return;
    await load();
    syncLogCloseTimer = setTimeout(() => {
      syncLogOpen.value = false;
      syncLogCloseTimer = null;
    }, 2500);
  } catch (e) {
    syncError.value = (e as Error).message;
  } finally {
    syncLogRunning.value = false;
    syncing.value = false;
    // The failure is spelled out on the bar button; a frozen bar adds nothing.
    if (syncError.value) syncLogOpen.value = false;
  }
}
async function restoreSync() {
  syncChecked.value = false;
  try {
    const status = await api.syncStatus(props.athleteId);
    if (status.status === "running") {
      void syncActivities();
    } else if (status.status === "interrupted" || status.status === "error") {
      syncError.value = status.message;
    }
  } catch {
    // The workspace still loads when no sync status is available.
  } finally {
    syncChecked.value = true;
  }
}

async function initialize() {
  await load();
  await restoreSync();
}

async function submitCoachInvitation(payload: { email: string; canManageIntegrations: boolean }) {
  inviteCoachSubmitting.value = true;
  inviteCoachError.value = null;
  try {
    inviteCoachResult.value = await api.createInvitation({
      kind: "athlete_invites_coach",
      invitee_email: payload.email,
      can_manage_integrations: payload.canManageIntegrations,
    });
    await loadInvites();
  } catch (e) {
    inviteCoachError.value = (e as Error).message;
  } finally {
    inviteCoachSubmitting.value = false;
  }
}

function goConnectRides() {
  void onSelect("integrations");
}

function goPlanWorkout() {
  void onSelect("planning");
}

const matchAmbiguities = ref<MatchAmbiguity[]>([]);

function loadWorkouts(start?: string, end?: string) {
  return api.workouts(props.athleteId, start, end);
}
function loadWorkoutsRange(start: string, end: string) {
  return api.workouts(props.athleteId, start, end);
}
function loadPmcRange(start: string, end: string) {
  return api.athletePmc(props.athleteId, { start, end });
}
function loadPlanned(start: string, end: string) {
  return api.plannedWorkouts(props.athleteId, { start, end });
}
function loadPlannedDetail(id: number) {
  return api.plannedWorkout(props.athleteId, id);
}
function deletePlanned(id: number) {
  return api.deletePlannedWorkout(props.athleteId, id);
}
function unlinkPlanned(id: number) {
  return api.unlinkPlannedWorkout(props.athleteId, id);
}
function deleteWorkout(id: number) {
  return api.deleteWorkout(id);
}
function loadTemplates() {
  return api.workoutTemplates();
}
async function createWorkoutTemplate(body: WorkoutTemplateCreate) {
  await api.createWorkoutTemplate(body);
}
async function patchWorkoutTemplate(id: string, body: WorkoutTemplatePatch) {
  await api.patchWorkoutTemplate(id, body);
}
async function archiveWorkoutTemplate(id: string) {
  await api.deleteWorkoutTemplate(id);
}
function loadSavedRoutes() {
  return api.savedRoutes(props.athleteId);
}
function loadSavedRoute(id: number) {
  return api.savedRoute(props.athleteId, id);
}
function createSavedRoute(geometry: PlannedRoute) {
  return api.createSavedRoute(props.athleteId, geometry);
}
function patchSavedRoute(id: number, geometry: PlannedRoute) {
  return api.patchSavedRoute(props.athleteId, id, geometry);
}
function duplicateSavedRoute(id: number, geometry: PlannedRoute) {
  return api.duplicateSavedRoute(props.athleteId, id, geometry);
}
function deleteSavedRoute(id: number) {
  return api.deleteSavedRoute(props.athleteId, id);
}
async function createPlanned(body: PlannedWorkoutCreate) {
  await api.createPlannedWorkout(props.athleteId, body);
  await routeRecordsCard.value?.reload();
}
async function linkPlannedWorkout(plannedId: number, workoutId: number) {
  await api.linkPlannedWorkout(props.athleteId, plannedId, workoutId);
}
function loadForecastRange(start: string, end: string) {
  return api.athletePmc(props.athleteId, {
    start,
    end,
    forecastDays: forecastDaysUntil(end),
    includePlanned: true,
  });
}

/** Days from today to `end`, within the bounds the PMC endpoint accepts. */
function forecastDaysUntil(end: string): number {
  const days = Math.ceil((Date.parse(end) - Date.parse(todayIso())) / 86_400_000);
  return Math.min(60, Math.max(0, days));
}
let scrollspyObserver: IntersectionObserver | null = null;

// A pane that just opened brings its own anchors into the page.
async function onCardExpanded() {
  await nextTick();
  refreshScrollspy();
}

function openActivityDrawer(activity: ActivityDescriptor, activities: ActivityDescriptor[]) {
  selectedActivity.value = activity;
  drawerActivities.value = activities;
}

function closeActivityDrawer() {
  selectedActivity.value = null;
}

async function onPlannedChanged() {
  await forecastingCalendar.value?.reload();
  await forecastSummary.value?.reload();
  await routeRecordsCard.value?.reload();
}

function refreshScrollspy() {
  scrollspyObserver?.disconnect();
  const scrollElement = workspace.value?.scrollElement;
  if (!scrollElement) return;
  const els = Array.from(scrollElement.querySelectorAll<HTMLElement>("[data-block-key]"));
  if (els.length === 0) {
    activeBlock.value = blockFromRoute();
    return;
  }
  scrollspyObserver = new IntersectionObserver(
    (entries) => {
      const visible = entries.filter((e) => e.isIntersecting);
      if (visible.length === 0) return;
      visible.sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      activeBlock.value = (visible[0].target as HTMLElement).dataset.blockKey ?? null;
    },
    {
      root: scrollElement,
      rootMargin: "-15% 0px -70% 0px",
      threshold: [0, 0.5, 1],
    }
  );
  els.forEach((el) => scrollspyObserver!.observe(el));
}

onMounted(initialize);
onBeforeUnmount(() => {
  clearCrumb();
  scrollspyObserver?.disconnect();
  if (syncLogCloseTimer != null) clearTimeout(syncLogCloseTimer);
});
watch(() => props.athleteId, initialize);
watch([athlete, viewMode, activeSection, activeBlock], updateCrumb);

watch(
  () => [route.query.section, route.hash] as const,
  () => {
    if (!loading.value) {
      syncRouteState(true);
    }
  }
);

watch(activeSection, async () => {
  await nextTick();
  refreshScrollspy();
});

// Trigger section-specific loads when the active section changes (covers
// both sidebar clicks and direct ?section=<key> URL navigation).
watch(
  [activeSection, athlete],
  ([section, ath]) => {
    if (!ath) return;
    if (section === "profile") {
      if (!profilePcSeries.value.some((item) => item.data || item.loading)) loadProfilePowerCurve();
      if (!profileHrSeries.value.some((item) => item.data || item.loading)) loadProfileHrCurve();
      if (!profileMapData.value && !profileMapLoading.value) loadProfileEstimates();
      if (!profileDurability.value && !profileDurabilityLoading.value) {
        void loadProfileDurability();
      }
      if (!profilePmcData.value && !profilePmcLoading.value) loadProfilePmc();
      if (!profileHrObservedLoading.value && profileHrObserved.value == null) {
        void loadProfileHrObserved();
      }
      if (!profileHrDistributionLoading.value && profileHrDistribution.value.length === 0) {
        void loadProfileHrDistribution();
      }
      if (!profileRecoveryLoading.value && profileRecoveryDays.value.length === 0) {
        void loadProfileRecovery();
      }
    }
  },
  { immediate: true }
);

watch(profileRecoveryWindow, () => {
  void loadProfileRecovery();
});

const workspaceItems = computed<WorkspaceNavItem[]>(() => {
  const items: WorkspaceNavItem[] = [
    { key: "profile", label: "Profile", icon: "fa-solid fa-user" },
    {
      key: "fitness-status",
      label: "Fitness",
      parentKey: "profile",
      icon: "fa-solid fa-dumbbell",
    },
    {
      key: "fitness-weekly",
      label: "Weekly summary",
      parentKey: "fitness-status",
    },
    {
      key: "power",
      label: "Power",
      parentKey: "profile",
      icon: "fa-solid fa-bolt",
    },
    {
      key: "power-estimate",
      label: "Set MAP and FTP",
      parentKey: "power",
    },
    {
      key: "power-approach",
      label: "Estimation approach",
      parentKey: "power",
    },
    {
      key: "power-history",
      label: "History",
      parentKey: "power",
    },
    {
      key: "weight",
      label: "Weight",
      parentKey: "profile",
      icon: "fa-solid fa-weight-scale",
    },
    {
      key: "weight-edit",
      label: "Set weight",
      parentKey: "weight",
    },
    {
      key: "weight-history",
      label: "History",
      parentKey: "weight",
    },
    {
      key: "heart-rate",
      label: "Heart rate",
      parentKey: "profile",
      icon: "fa-solid fa-heart-pulse",
    },
    {
      key: "hr-max",
      label: "Set HRmax",
      parentKey: "heart-rate",
    },
    {
      key: "heart-rate-history",
      label: "History",
      parentKey: "heart-rate",
    },
    {
      key: "recovery",
      label: "Recovery",
      parentKey: "profile",
      icon: "fa-solid fa-moon",
    },
  ];
  if (isOwnProfile.value) {
    items.push({
      key: "sent-invitations",
      label: "Sent invitations",
      parentKey: "profile",
      icon: "fa-solid fa-envelope",
    });
  }
  items.push(
    {
      key: "planning",
      label: "Planning",
      icon: "fa-solid fa-clipboard-list",
    },
    {
      key: "forecasting",
      label: "Forecasting",
      parentKey: "planning",
      icon: "fa-solid fa-chart-line",
    },
    {
      key: "forecasting-weekly",
      label: "Fatigue-Fitness",
      parentKey: "forecasting",
    },
    {
      key: "workout-sessions",
      label: "Workout templates",
      parentKey: "planning",
      icon: "fa-solid fa-layer-group",
    },
    {
      key: "route-records",
      label: "Route records",
      parentKey: "planning",
      icon: "fa-solid fa-route",
    },
    {
      key: "route-record-list",
      label: "Route list",
      parentKey: "route-records",
    },
    { key: "settings", label: "Settings", icon: "fa-solid fa-gear" },
    {
      key: "personal-info",
      label: "Personal info",
      parentKey: "settings",
      icon: "fa-solid fa-id-card",
    },
    {
      key: "integrations",
      label: "Integrations",
      parentKey: "settings",
      icon: "fa-solid fa-plug",
    }
  );
  return items;
});

async function onSelect(key: string) {
  const item = workspaceItems.value.find((i) => i.key === key);
  if (!item) return;
  if (!item.parentKey) {
    activeSection.value = key;
    activeBlock.value = null;
    await router.replace({ query: { ...route.query, section: key }, hash: "" });
    workspace.value?.scrollElement?.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }
  // A submenu entry sits under a tab; its own entries sit one level deeper.
  const parent = workspaceItems.value.find((i) => i.key === item.parentKey);
  const section = parent?.parentKey ?? item.parentKey;
  const switched = activeSection.value !== section;
  activeSection.value = section;
  activeBlock.value = key;
  await router.replace({
    query: { ...route.query, section },
    hash: `#${key}`,
  });
  if (switched) await nextTick();
  await revealBlock(key);
  scrollToBlockKey(key);
}
</script>

<template>
  <p v-if="loading" class="state">Loading…</p>
  <p v-else-if="error" class="state error">{{ error }}</p>

  <WorkspaceLayout
    v-else-if="athlete"
    ref="workspace"
    :active-tab="activeSection"
    :active-anchor="activeBlock"
    :items="workspaceItems"
    :action="syncAction"
    aria-label="Athlete workspace"
    @select="onSelect"
    @action="syncActivities"
  >
    <template v-if="showGlanceStats" #panel-stats="{ collapsed }">
      <WorkspaceStatsPane
        :map-watts="athlete.map_watts"
        :ftp-watts="athlete.ftp_watts"
        :per-kg="powerPerKg"
        :weight-kg="athlete.weight_kg"
        :hr-max-bpm="athlete.hr_max_bpm"
        :ctl="glancePmc?.ctl ?? null"
        :atl="glancePmc?.atl ?? null"
        :tsb="glancePmc?.tsb ?? null"
        :map-set-on="currentThresholds?.map?.effective_on ?? null"
        :ftp-set-on="currentThresholds?.ftp?.effective_on ?? null"
        :hr-max-set-on="currentThresholds?.hr_max?.effective_on ?? null"
        :pmc-day="glancePmc?.day ?? null"
        :recovery-baselines="glanceRecoveryBaselines"
        :collapsed="collapsed"
      />
    </template>
    <SyncProgressLog
      :open="syncLogOpen"
      :running="syncLogRunning"
      :integration="syncLogIntegration"
      :current="syncLogCurrent"
      :total="syncLogTotal"
    />
    <div class="athlete-content">
      <template v-if="activeSection === 'profile'">
        <AthleteRequests
          v-if="isOwnProfile"
          :requests="coachingRequests"
          :permission-requests="permissionRequests"
          :busy-id="coachingActionBusyId"
          :error="homeRequestError"
          @accept="acceptCoachingRequest"
          @decline="declineCoachingRequest"
          @allow="allowIntegrations"
          @dismiss="dismissIntegrationRequest"
        />
        <AthleteHomeEmpty
          v-if="showEmptyHome"
          :invitation-result="inviteCoachResult"
          :invitation-submitting="inviteCoachSubmitting"
          :invitation-error="inviteCoachError"
          @connect-rides="goConnectRides"
          @plan-workout="goPlanWorkout"
          @submit-invitation="submitCoachInvitation"
        />
        <ExpandableCard
          id="block-fitness-status"
          ref="fitnessCard"
          data-block-key="fitness-status"
          class="block"
          title="Fitness"
          icon="fa-solid fa-dumbbell"
          @expanded="onCardExpanded"
        >
          <ResizablePlot storage-key="profile-fitness-status" label="Resize fitness status height">
            <PmcChart
              :points="profilePmcData?.points ?? []"
              :forecast-start="null"
              :series="profilePmcSeries"
            >
              <template #selectors>
                <ChartLegendSelect
                  title="Fitness–Fatigue"
                  :range="timeWindowRangeLabels(profilePmcWindow)"
                >
                  <template v-if="profilePmcData" #info>
                    <FloatingTooltip placement="bottom-end">
                      <template #default="{ tooltipId }">
                        <button
                          type="button"
                          class="model-info-button"
                          aria-label="Model details"
                          :aria-describedby="tooltipId"
                        >
                          <i class="fa-solid fa-circle-info" aria-hidden="true" />
                        </button>
                      </template>
                      <template #tooltipContent>
                        Fitness–fatigue model · τ<sub>CTL</sub>={{ profilePmcData.tau_ctl }}d ·
                        τ<sub>ATL</sub>={{ profilePmcData.tau_atl }}d ·
                        {{ profilePmcData.ride_count }} TSS-bearing workouts.
                      </template>
                    </FloatingTooltip>
                  </template>
                  <TimeWindowSelect v-model="profilePmcWindow" />
                  <ChartSeriesToggle v-model="profilePmcSeries" :items="PMC_SERIES" />
                </ChartLegendSelect>
              </template>
              <template v-if="profilePmcPlaceholder" #placeholder>
                <p
                  class="state-line chart-placeholder"
                  :class="profilePmcError ? 'error' : 'text-muted'"
                >
                  {{ profilePmcPlaceholder }}
                </p>
              </template>
            </PmcChart>
          </ResizablePlot>
          <p v-if="profilePmcError && !profilePmcPlaceholder" class="state-line error">
            {{ profilePmcError }}
          </p>
          <template #expandableContent>
            <div id="block-fitness-weekly" data-block-key="fitness-weekly">
              <FitnessWeeklySummary :load-workouts="loadWorkouts" :load-pmc="loadPmcRange" />
            </div>
          </template>
        </ExpandableCard>
        <div id="block-power" data-block-key="power" class="block">
          <ProfilePowerCard
            ref="powerCard"
            @expanded="onCardExpanded"
            :per-kg="powerPerKg"
            :weight-kg="athlete.weight_kg"
            @update:per-kg="storedPowerPerKg = $event"
            :stored-ftp="athlete.ftp_watts"
            :stored-map="athlete.map_watts"
            :stored-ftp-source="athlete.ftp_source"
            :stored-map-source="athlete.map_source"
            :thresholds-updated-at="athlete.thresholds_updated_at"
            :ftp-data="profileFtpData"
            :map-data="profileMapData"
            :ftp-chart-data="profileFtpChartData"
            :map-chart-data="profileMapChartData"
            :ftp-loading="profileFtpLoading"
            :map-loading="profileMapLoading"
            :ftp-error="profileFtpError"
            :map-error="profileMapError"
            :tp-ftp="tpFtp"
            :estimate-window="profileEstimateWindow"
            :power-curve-windows="profilePcWindows"
            :power-curve-chart-windows="profilePcChartWindows"
            :power-curve-legend-series="profilePcLegendSeries"
            :power-curve-ride-counts="profilePcRideCounts"
            :power-curve-max-works="profilePcMaxWorks"
            :power-curve-effort-max="profilePcEffortMax"
            :power-curve-has-chart="profilePcHasChart"
            :power-curve-loading="profilePcLoading"
            :power-curve-error="profilePcError"
            :power-curve-loading-ids="profilePcLoadingIds"
            :durability-data="profileDurability"
            :durability-window="profileDurabilityWindow"
            :durability-loading="profileDurabilityLoading"
            :durability-error="profileDurabilityError"
            :saving="thresholdsSaving"
            :ftp-history="ftpHistory.page"
            :map-history="mapHistory.page"
            :ftp-history-loading="ftpHistory.loading"
            :map-history-loading="mapHistory.loading"
            :ftp-history-error="ftpHistory.error"
            :map-history-error="mapHistory.error"
            :deleting-history-id="deletingHistoryId"
            @update:estimate-window="profileEstimateWindow = $event"
            @update:durability-window="profileDurabilityWindow = $event"
            @update:power-curve-windows="profilePcWindows = $event"
            @history-page="
              (metric, page) => (metric === 'ftp' ? ftpHistory : mapHistory).load(page)
            "
            @delete-history="deleteThresholdHistory"
            @save="saveThresholds"
          />
        </div>
        <div id="block-weight" data-block-key="weight" class="block">
          <ProfileWeightCard
            ref="weightCard"
            :stored-weight="athlete.weight_kg"
            :window="profileWeightWindow"
            :events="weightChartEvents"
            :history="weightHistory.page"
            :loading="weightChartLoading"
            :error="weightChartError"
            :history-loading="weightHistory.loading"
            :history-error="weightHistory.error"
            :saving="thresholdsSaving"
            :deleting-history-id="deletingHistoryId"
            @expanded="onCardExpanded"
            @update:window="profileWeightWindow = $event"
            @history-page="weightHistory.load($event)"
            @delete-history="deleteThresholdHistory"
            @save="saveWeight"
          />
        </div>
        <div id="block-heart-rate" data-block-key="heart-rate" class="block">
          <ProfileHrCard
            ref="hrCard"
            :stored-hr-max="athlete.hr_max_bpm"
            :stored-hr-source="athlete.hr_source"
            :thresholds-updated-at="athlete.thresholds_updated_at"
            :observed-hr-max="profileHrObserved?.hr_max ?? null"
            :observed-best-day="profileHrObserved?.best_day ?? null"
            :observed-loading="profileHrObservedLoading"
            :observed-error="profileHrObservedError"
            :estimate-window="profileHrEstimateWindow"
            :hr-curve-windows="profileHrWindows"
            :hr-curve-chart-windows="profileHrChartWindows"
            :hr-curve-legend-series="profileHrLegendSeries"
            :hr-curve-ride-counts="profileHrRideCounts"
            :hr-curve-has-chart="profileHrHasChart"
            :hr-curve-loading="profileHrLoading"
            :hr-curve-error="profileHrError"
            :hr-curve-loading-ids="profileHrLoadingIds"
            :hr-distribution-seconds="profileHrDistribution"
            :hr-distribution-loading="profileHrDistributionLoading"
            :hr-distribution-error="profileHrDistributionError"
            :saving="thresholdsSaving"
            :history="hrHistory.page.items"
            :history-total="hrHistory.page.total"
            :history-page="hrHistory.page.page"
            :history-page-size="hrHistory.page.page_size"
            :history-loading="hrHistory.loading"
            :history-error="hrHistory.error"
            :deleting-history-id="deletingHistoryId"
            @expanded="onCardExpanded"
            @update:estimate-window="profileHrEstimateWindow = $event"
            @update:hr-curve-windows="profileHrWindows = $event"
            @history-page="hrHistory.load($event)"
            @delete-history="deleteThresholdHistory"
            @save="saveHrMax"
          />
        </div>
        <div id="block-recovery" data-block-key="recovery" class="block">
          <ProfileRecoveryCard
            v-model:window="profileRecoveryWindow"
            :days="profileRecoveryDays"
            :loading="profileRecoveryLoading"
            :error="profileRecoveryError"
          />
        </div>
        <template v-if="isOwnProfile">
          <div id="block-sent-invitations" data-block-key="sent-invitations" class="block">
            <SentInvitationsCard
              :invites="invites"
              :loading="invitesLoading"
              :error="invitesError"
            />
          </div>
        </template>
      </template>

      <template v-else-if="activeSection === 'planning'">
        <ExpandableCard
          id="block-forecasting"
          ref="forecastingCard"
          data-block-key="forecasting"
          class="block"
          title="Forecasting"
          icon="fa-solid fa-chart-line"
          @expanded="onCardExpanded"
        >
          <ForecastingCalendar
            ref="forecastingCalendar"
            :athlete-id="props.athleteId"
            :load-planned="loadPlanned"
            :load-planned-detail="loadPlannedDetail"
            :load-workouts="loadWorkouts"
            :load-recovery="loadRecovery"
            :load-templates="loadTemplates"
            :delete-planned="deletePlanned"
            :delete-workout="deleteWorkout"
            :unlink-planned="unlinkPlanned"
            :create-planned="createPlanned"
            :load-saved-routes="loadSavedRoutes"
            :load-saved-route="loadSavedRoute"
            :route-leg="fetchRouteLeg"
            :route-elevation="fetchRouteElevations"
            :ftp-watts="athlete.ftp_watts"
            :map-watts="athlete.map_watts"
            :per-kg="powerPerKg"
            :weight-kg="athlete.weight_kg"
            @open-activity="openActivityDrawer"
            @changed="forecastSummary?.reload()"
          />
          <template #expandableContent>
            <div id="block-forecasting-weekly" data-block-key="forecasting-weekly">
              <ForecastingWeeklySummary
                ref="forecastSummary"
                :load-workouts="loadWorkoutsRange"
                :load-planned="loadPlanned"
                :load-pmc="loadForecastRange"
              />
            </div>
          </template>
        </ExpandableCard>
        <div id="block-workout-sessions" data-block-key="workout-sessions" class="block">
          <WorkoutSessionsCard
            :is-coach="currentUser?.is_coach ?? false"
            :load-templates="loadTemplates"
            :create-template="createWorkoutTemplate"
            :patch-template="patchWorkoutTemplate"
            :archive-template="archiveWorkoutTemplate"
            :ftp-watts="athlete.ftp_watts"
            :map-watts="athlete.map_watts"
            :per-kg="powerPerKg"
            :weight-kg="athlete.weight_kg"
            @update:per-kg="storedPowerPerKg = $event"
          />
        </div>
        <div id="block-route-records" data-block-key="route-records" class="block">
          <RouteRecordsCard
            ref="routeRecordsCard"
            :load-saved-routes="loadSavedRoutes"
            :load-saved-route="loadSavedRoute"
            :create-saved-route="createSavedRoute"
            :patch-saved-route="patchSavedRoute"
            :duplicate-saved-route="duplicateSavedRoute"
            :delete-saved-route="deleteSavedRoute"
            :route-leg="fetchRouteLeg"
            :route-elevation="fetchRouteElevations"
            @expanded="onCardExpanded"
          />
        </div>
        <PlanMatchModal
          v-if="matchAmbiguities.length"
          :ambiguities="matchAmbiguities"
          :link-plan="linkPlannedWorkout"
          @close="matchAmbiguities = []"
        />
      </template>

      <template v-else-if="activeSection === 'settings'">
        <div v-if="isOwnProfile" class="coaches-block">
          <CoachesCard
            :coaches="coaches"
            :coaches-loading="coachesLoading"
            :coaches-error="coachesError"
            :sent-invites="sentCoachInvites"
            :invitations-loading="invitesLoading"
            :invitations-error="invitesError"
            :new-links="replacedLinks"
            :invitation-result="settingsInviteResult"
            :invitation-submitting="settingsInviteSubmitting"
            :invitation-error="settingsInviteError"
            :action-error="coachCardError"
            :busy-coach-id="coachingActionBusyId"
            @submit-invitation="submitSettingsCoachInvitation"
            @set-permission="onSetCoachPermission"
            @remove-coach="removeCoach"
            @new-link="replaceCoachInviteLink"
            @cancel-invitation="cancelCoachInvitation"
          />
        </div>
        <AthleteSettings
          :athlete="athlete"
          :edit-athlete="editAthlete"
          :list-tp-athletes-fn="listTpAthletes"
          :connect-tp-fn="connectTp"
          :disconnect-tp-fn="disconnectTp"
          :sync-activities-fn="syncActivitiesFn"
          :connect-polar-fn="connectPolar"
          :disconnect-polar-fn="disconnectPolar"
          :has-tp-cookie="hasTpCookie"
          :save-tp-cookie-fn="saveTpCookie"
          @updated="load"
        />
      </template>
    </div>
  </WorkspaceLayout>
  <ActivityDetailDrawer
    :open="selectedActivity != null"
    :activity="selectedActivity"
    :activities="drawerActivities"
    :weight-kg="athlete?.weight_kg ?? null"
    @close="closeActivityDrawer"
    @select="selectedActivity = $event"
    @changed="onPlannedChanged"
  />
</template>

<style scoped>
.state {
  padding: var(--numbers-32);
  color: var(--content-tertiary);
}

.state.error {
  color: var(--content-negative);
}

.athlete-content {
  width: 100%;
  min-width: 0;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  font-family: var(--font-family-workspace);
  font-size: var(--text-size-chart-title);
}

.block {
  scroll-margin-top: var(--numbers-16);
}

.coaches-block {
  margin-bottom: var(--numbers-20);
}

.block + .block,
.pc-toolbar + .block {
  margin-top: var(--numbers-20);
}

@media (width <= 768px) {
  .athlete-content {
    padding: var(--numbers-16) 0 var(--numbers-32);
  }
}

.back-bar {
  margin-bottom: var(--numbers-14);
}

.breadcrumb-back {
  display: inline-block;
  padding: var(--numbers-6) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  text-decoration: none;
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}

.breadcrumb-back:hover {
  border-color: var(--color-brand);
  background: var(--background-tertiary);
  color: var(--color-brand);
}

.pc-toolbar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  margin-top: var(--numbers-20);
}

.zones-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-10) var(--numbers-16);
}

.manual-input {
  width: var(--numbers-72);
  padding: var(--numbers-4) var(--numbers-6);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  margin-left: var(--numbers-6);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  font-size: var(--text-size-control);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.manual-input:focus {
  border-color: var(--color-brand);
  box-shadow: var(--focus-ring);
  outline: none;
}

.manual-unit {
  margin-left: var(--numbers-4);
  color: var(--content-tertiary);
  font-size: var(--text-size-compact);
}

.hr-window-grid {
  display: grid;
  gap: var(--numbers-14);
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
}

.hr-window-card {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
  gap: var(--numbers-4);
}

.hr-window-label {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.hr-window-value {
  color: var(--content-primary);
  font-size: var(--text-size-page-stat);
  font-weight: var(--font-weight-bold);
  line-height: var(--line-height-tight);
}

.hr-window-value.muted {
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.hr-window-unit {
  margin-left: var(--numbers-4);
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-medium);
}

.hr-window-meta {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.hr-window-meta .muted {
  color: var(--content-tertiary);
}

.hr-best-link {
  color: var(--color-brand);
  font-weight: var(--font-weight-semibold);
  text-decoration: none;
}

.hr-best-link:hover {
  text-decoration: underline;
}

.model-info-button {
  display: grid;
  padding: 0;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: inherit;
  line-height: var(--line-height-none);
  place-items: center;
}

.model-info-button i {
  display: block;
  line-height: var(--line-height-none);
}

.model-info-button:hover,
.model-info-button:focus-visible {
  color: var(--color-brand);
  outline: none;
}
</style>
