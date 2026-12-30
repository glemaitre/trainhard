<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  api,
  type AthleteDetail,
  type AthleteDurability,
  type AthleteEditPayload,
  type AthleteFtp,
  type HrZoneReference,
  type LabTest,
  type LabTestCreatePayload,
  type PhysiologyModel,
  type AthleteHrCurve,
  type AthleteMap,
  type AthletePmc,
  type AthletePowerCurve,
  type EffectiveThresholds,
  type HrSource,
  type MatchAmbiguity,
  type PlannedWorkoutCreate,
  type PowerZoneReference,
  type RecoveryDay,
  type ThresholdEvent,
  type ThresholdHistoryPage,
  type ThresholdMetric,
  type WorkoutTemplateCreate,
  type WorkoutTemplatePatch,
} from "../lib/api";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import AthleteSettings from "../components/AthleteSettings.vue";
import TpReconnectCard from "../components/TpReconnectCard.vue";
import AthleteRequests from "../components/AthleteRequests.vue";
import CoachesCard from "../components/CoachesCard.vue";
import PmcChart, { PMC_SERIES, PMC_SERIES_ALL } from "../components/PmcChart.vue";
import ExpandableCard from "../components/ExpandableCard.vue";
import ProfileHrCard from "../components/ProfileHrCard.vue";
import ProfilePowerCard from "../components/ProfilePowerCard.vue";
import ProfilePowerThresholdsCard from "../components/ProfilePowerThresholdsCard.vue";
import ProfileHrThresholdsCard from "../components/ProfileHrThresholdsCard.vue";
import ProfileWeightCard from "../components/ProfileWeightCard.vue";
import PhysiologyCapacityCard from "../components/PhysiologyCapacityCard.vue";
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
import ConfirmDialog from "../components/ConfirmDialog.vue";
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
import { afterWorkToLevel, effortChip, snapAfterWork } from "../lib/effort";
import { recoveryBaselines } from "../lib/recoveryBaseline";
import { cssVar } from "../lib/powerCurveWindows";
import {
  defaultGroup,
  hrAnchorDatesFromEffective,
  hrAnchorsFromAthlete,
  powerAnchorDatesFromEffective,
  powerAnchorsFromAthlete,
} from "../lib/zones";
import type { PlannedRoute } from "../lib/plannedRoute";
import { fetchRouteElevations, fetchRouteLeg } from "../lib/routeServices";
import { clearCrumb, setCrumb, workspaceCrumbSelects } from "../composables/useBreadcrumb";
import { usePowerUnit } from "../composables/usePowerUnit";
import { getViewMode, resolveViewMode, currentUser, viewMode } from "../lib/auth";
import type { ActivityDescriptor } from "../lib/activity";
import ActivityDetailDrawer from "./activities/ActivityDetailDrawer.vue";
import { useCoaching } from "./useCoaching";
import { useCurveSeries } from "./useCurveSeries";
import { useSyncStream } from "./useSyncStream";
import { useThresholdHistory } from "./useThresholdHistory";

const props = defineProps<{ athleteId: string }>();

const route = useRoute();
const router = useRouter();
const { perKg: storedPowerPerKg } = usePowerUnit();

const athlete = ref<AthleteDetail | null>(null);

const pageHeading = computed(() => {
  const who = [athlete.value?.first_name, athlete.value?.last_name].filter(Boolean).join(" ");
  const section = workspaceItems.value.find((i) => i.key === activeSection.value)?.label;
  return [who || "Athlete", section].filter(Boolean).join(" — ");
});
const loading = ref(true);
const error = ref<string | null>(null);
const activeSection = ref<string>("performance");
const activeBlock = ref<string | null>(null);
const workspace = ref<InstanceType<typeof WorkspaceLayout> | null>(null);
const fitnessCard = ref<InstanceType<typeof ExpandableCard> | null>(null);
const powerThresholdsCard = ref<InstanceType<typeof ProfilePowerThresholdsCard> | null>(null);
const physiologyCard = ref<InstanceType<typeof PhysiologyCapacityCard> | null>(null);
const weightCard = ref<InstanceType<typeof ProfileWeightCard> | null>(null);
const hrThresholdsCard = ref<InstanceType<typeof ProfileHrThresholdsCard> | null>(null);
const forecastingCard = ref<InstanceType<typeof ExpandableCard> | null>(null);
const forecastSummary = ref<InstanceType<typeof ForecastingWeeklySummary> | null>(null);
const forecastingCalendar = ref<InstanceType<typeof ForecastingCalendar> | null>(null);
const routeRecordsCard = ref<InstanceType<typeof RouteRecordsCard> | null>(null);
const selectedActivity = ref<ActivityDescriptor | null>(null);
const drawerActivities = ref<ActivityDescriptor[]>([]);
const hasTpCookie = ref(false);
const {
  invitesLoading,
  invitesError,
  coaches,
  coachesLoading,
  coachesError,
  coachingRequests,
  permissionRequests,
  sentCoachInvites,
  coachCardError,
  homeRequestError,
  coachingActionBusyId,
  replacedLinks,
  homeInviteResult,
  homeInviteError,
  homeInviteSubmitting,
  cardInviteResult,
  cardInviteError,
  cardInviteSubmitting,
  loadCoaching,
  submitCoachInvitation,
  setCoachPermission,
  removeCoach,
  replaceCoachInviteLink,
  deleteCoachInvitation,
  acceptCoachingRequest,
  declineCoachingRequest,
  dismissIntegrationRequest,
} = useCoaching(() => props.athleteId);
const TOP_SECTIONS = new Set(["performance", "profile", "planning", "settings"]);
const LEGACY_SUBITEM_TO_SECTION: Record<string, string> = {
  overview: "performance",
  summary: "performance",
  manager: "performance",
  "power-curve": "performance",
  "profile-power-curve": "performance",
  "power-zones": "performance",
  power: "performance",
  hr: "performance",
  "heart-rate": "performance",
  recovery: "performance",
  ftp: "profile",
  map: "profile",
  "power-estimate": "profile",
  "power-approach": "profile",
  "power-history": "profile",
  "power-thresholds": "profile",
  "physiology-capacity": "profile",
  "lab-tests": "profile",
  "hr-max": "profile",
  "heart-rate-history": "profile",
  "hr-thresholds": "profile",
  weight: "profile",
  "weight-edit": "profile",
  "weight-history": "profile",
  calendar: "planning",
  "planning-summary": "planning",
  "planning-calendar": "planning",
  "planning-forecast": "planning",
};
const LEGACY_BLOCK_KEYS: Record<string, string> = {
  overview: "fitness-status",
  summary: "fitness-weekly",
  manager: "fitness-status",
  "power-curve": "power",
  "profile-power-curve": "power",
  "power-zones": "power",
  power: "power",
  hr: "heart-rate",
  "heart-rate": "heart-rate",
  recovery: "recovery",
  ftp: "power-estimate",
  map: "power-estimate",
  "power-estimate": "power-estimate",
  "power-approach": "power-estimate",
  "power-history": "power-history",
  "power-thresholds": "power-thresholds",
  "physiology-capacity": "physiology-capacity",
  "lab-tests": "lab-tests",
  "hr-max": "hr-max",
  "heart-rate-history": "heart-rate-history",
  "hr-thresholds": "hr-thresholds",
  weight: "weight",
  "weight-edit": "weight-edit",
  "weight-history": "weight-history",
  calendar: "forecasting",
  "planning-summary": "forecasting-weekly",
  "planning-calendar": "forecasting",
  "planning-forecast": "forecasting",
  "session-types": "workout-sessions",
};

function sectionFromRoute(): string {
  const section = String(route.query.section ?? "");
  if (TOP_SECTIONS.has(section)) return section;
  if (section) return LEGACY_SUBITEM_TO_SECTION[section] ?? "performance";
  const hash = route.hash.replace(/^#/, "");
  return LEGACY_SUBITEM_TO_SECTION[hash] ?? "performance";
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

function cardForBlock(
  key: string
): { expand?: () => void; showEditor?: () => void; showHistory?: () => void } | null {
  if (key === "fitness-status") return fitnessCard.value;
  if (key === "power-thresholds") return powerThresholdsCard.value;
  if (key === "physiology-capacity") return physiologyCard.value;
  if (key === "weight") return weightCard.value;
  if (key === "hr-thresholds") return hrThresholdsCard.value;
  if (key === "forecasting") return forecastingCard.value;
  if (key === "route-records") return routeRecordsCard.value;
  return null;
}

/** Opens the "See more" pane owning an anchor, so there is something to scroll to. */
async function revealBlock(key: string): Promise<void> {
  if (key === "physiology-capacity") {
    physiologyCard.value?.expand();
    await nextTick();
    return;
  }
  const parentKey = workspaceItems.value.find((item) => item.key === key)?.parentKey;
  const parent = workspaceItems.value.find((item) => item.key === parentKey);
  if (!parent?.parentKey) return;
  const card = cardForBlock(parent.key);
  if ((key === "power-history" || key === "heart-rate-history") && card?.showHistory) {
    card.showHistory();
  } else if ((key === "power-estimate" || key === "hr-max") && card?.showEditor) {
    card.showEditor();
  } else {
    card?.expand?.();
  }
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
  () => TOP_SECTIONS.has(activeSection.value) && activeSection.value !== "settings"
);
const powerPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(athlete.value?.weight_kg)
);

/** Dates the stored thresholds took effect, shown in the glance tooltips. */
const currentThresholds = ref<EffectiveThresholds | null>(null);
const athletePowerAnchors = computed(() => powerAnchorsFromAthlete(athlete.value));
const athleteHrAnchors = computed(() => hrAnchorsFromAthlete(athlete.value));
const powerAnchorDates = computed(() => powerAnchorDatesFromEffective(currentThresholds.value));
const hrAnchorDates = computed(() => hrAnchorDatesFromEffective(currentThresholds.value));

// Last month of nights: the newest one is the glance value, the rest its usual level.
const glanceRecoveryDays = ref<RecoveryDay[]>([]);
const glanceRecoveryBaselines = computed(() => recoveryBaselines(glanceRecoveryDays.value));
const workspaceStatsProps = computed(() => ({
  mapWatts: athlete.value?.map_watts ?? null,
  ftpWatts: athlete.value?.ftp_watts ?? null,
  perKg: powerPerKg.value,
  weightKg: athlete.value?.weight_kg ?? null,
  hrMaxBpm: athlete.value?.hr_max_bpm ?? null,
  ctl: glancePmc.value?.ctl ?? null,
  atl: glancePmc.value?.atl ?? null,
  tsb: glancePmc.value?.tsb ?? null,
  mapSetOn: currentThresholds.value?.map?.effective_on ?? null,
  ftpSetOn: currentThresholds.value?.ftp?.effective_on ?? null,
  hrMaxSetOn: currentThresholds.value?.hr_max?.effective_on ?? null,
  weightSetOn: currentThresholds.value?.weight_kg?.effective_on ?? null,
  pmcDay: glancePmc.value?.day ?? null,
  recoveryBaselines: glanceRecoveryBaselines.value,
  powerZoneReference: athlete.value?.power_zone_reference,
  hrZoneReference: athlete.value?.hr_zone_reference,
  powerAnchors: athletePowerAnchors.value,
  powerAnchorDates: powerAnchorDates.value,
  hrAnchors: athleteHrAnchors.value,
  hrAnchorDates: hrAnchorDates.value,
}));

async function loadCurrentThresholds() {
  try {
    currentThresholds.value = await api.effectiveThresholds(props.athleteId, todayIso());
  } catch {
    currentThresholds.value = null;
  }
}

const profileWeightWindow = ref<TimeWindow>({ preset: "1y" });
const profilePowerHistoryWindow = ref<TimeWindow>({ preset: "1y" });
const profileHrHistoryWindow = ref<TimeWindow>({ preset: "1y" });

const powerCardLoaded = ref(false);
const durabilityLoaded = ref(false);
const weightCardLoaded = ref(false);
const hrCardLoaded = ref(false);
const recoveryLoaded = ref(false);

// The Recovery card averages whatever window the reader picks in its header.
const profileRecoveryWindow = ref<TimeWindow>({ preset: "1m" });
const profileRecoveryDays = ref<RecoveryDay[]>([]);
const profileRecoveryLoading = ref(false);
const profileRecoveryError = ref<string | null>(null);
let recoveryRequest = 0;

async function loadProfileRecovery() {
  const request = ++recoveryRequest;
  const { start, end } = timeWindowBounds(profileRecoveryWindow.value);
  profileRecoveryLoading.value = true;
  profileRecoveryError.value = null;
  try {
    const days = await api.recoveryDays(props.athleteId, start, end);
    if (request !== recoveryRequest) return;
    profileRecoveryDays.value = days;
    recoveryLoaded.value = true;
    if (profileRecoveryWindow.value.preset !== "custom") glanceRecoveryDays.value = days;
  } catch (e) {
    if (request !== recoveryRequest) return;
    profileRecoveryDays.value = [];
    profileRecoveryError.value = (e as Error).message;
  } finally {
    if (request === recoveryRequest) profileRecoveryLoading.value = false;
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
  if (activeSection.value === "performance") loadProfilePmc();
});

const profilePcCurves = useCurveSeries<AthletePowerCurve>({
  sourceId: () => athlete.value?.athlete_id,
  fetchCurve: (athleteId, params) => api.athletePowerCurve(athleteId, params),
  effort: true,
  includePerKg: "always",
  perKg: () => powerPerKg.value,
  weightKg: () => athlete.value?.weight_kg,
  maxWork: (data) => data.max_work,
  labelEachError: (items) => items.length > 1,
});
const profilePcSeries = profilePcCurves.series;
const profilePcWindows = profilePcCurves.windows;
const profilePcLoadingIds = profilePcCurves.loadingIds;
const profilePcError = profilePcCurves.error;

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

const loadProfilePowerCurve = profilePcCurves.loadAll;

const profileHrCurves = useCurveSeries<AthleteHrCurve>({
  sourceId: () => athlete.value?.athlete_id,
  fetchCurve: (athleteId, params) => api.athleteHrCurve(athleteId, params),
  labelEachError: (items) => items.length > 1,
});
const profileHrSeries = profileHrCurves.series;
const profileHrWindows = profileHrCurves.windows;
const profileHrLoadingIds = profileHrCurves.loadingIds;
const profileHrError = profileHrCurves.error;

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

const profileHrHasChart = computed(() =>
  profileHrSeries.value.some((item) => (item.data?.points.length ?? 0) > 0)
);

const profileHrLoading = computed(
  () =>
    profileHrSeries.value.some((item) => item.loading) &&
    !profileHrSeries.value.some((item) => (item.data?.points.length ?? 0) > 0)
);

const loadProfileHrCurve = profileHrCurves.loadAll;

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
const THRESHOLD_METRICS = [
  "ftp",
  "map",
  "hr_max",
  "weight_kg",
  "lthr",
  "lt1_watts",
  "lt1_hr",
  "lt2_watts",
  "lt2_hr",
  "vt1_watts",
  "vt1_hr",
  "vt2_watts",
  "vt2_hr",
] as const satisfies readonly ThresholdMetric[];
const POWER_CONVENTION_METRICS: Record<PowerZoneReference, ThresholdMetric[]> = {
  coggan: ["ftp"],
  esie: ["map"],
  lactate: ["lt1_watts", "lt2_watts"],
  ventilatory: ["vt1_watts", "vt2_watts"],
};
const HR_CONVENTION_METRICS: Record<HrZoneReference, ThresholdMetric[]> = {
  esie: ["hr_max"],
  coggan: ["lthr"],
  lactate: ["lt1_hr", "lt2_hr"],
  ventilatory: ["vt1_hr", "vt2_hr"],
};
const thresholdHistories = Object.fromEntries(
  THRESHOLD_METRICS.map((metric) => [metric, useThresholdHistory(() => props.athleteId, metric)])
) as Record<ThresholdMetric, ReturnType<typeof useThresholdHistory>>;
const weightHistory = thresholdHistories.weight_kg;
const thresholdChartEvents = ref<Partial<Record<ThresholdMetric, ThresholdEvent[]>>>({});
const thresholdChartLoading = ref<Partial<Record<ThresholdMetric, boolean>>>({});
const thresholdChartError = ref<Partial<Record<ThresholdMetric, string | null>>>({});
const thresholdChartRequests: Partial<Record<ThresholdMetric, number>> = {};
const deletingHistoryId = ref<number | null>(null);
const physiologyModel = ref<PhysiologyModel | null>(null);
const physiologyLabTests = ref<LabTest[]>([]);
const physiologyWindow = ref<TimeWindow>({ preset: "1y" });
const physiologyCardLoaded = ref(false);
const physiologyLoading = ref(false);
const physiologyError = ref<string | null>(null);
const physiologyActionError = ref<string | null>(null);
const applyingPhysiologyThresholds = ref(false);
const savingLabTest = ref(false);
const deletingLabTestId = ref<number | null>(null);
const pendingLabDelete = ref<LabTest | null>(null);
let physiologyRequest = 0;
let physiologyLabRequest = 0;

const pendingLabDeleteMessage = computed(() => {
  const test = pendingLabDelete.value;
  if (!test) return "";
  const label = test.test_type === "lactate_step" ? "lactate step" : "CPET";
  return `Delete the ${label} test from ${test.tested_on}?`;
});

const weightChartEvents = computed(() => thresholdChartEvents.value.weight_kg ?? []);
const weightChartLoading = computed(() => thresholdChartLoading.value.weight_kg ?? false);
const weightChartError = computed(() => thresholdChartError.value.weight_kg ?? null);
const thresholdHistoryPages = computed(
  () =>
    Object.fromEntries(
      THRESHOLD_METRICS.map((metric) => [metric, thresholdHistories[metric].page])
    ) as Record<ThresholdMetric, ThresholdHistoryPage>
);
const powerThresholdError = ref<string | null>(null);
const hrThresholdError = ref<string | null>(null);
const powerRefRequest = ref(0);
const hrRefRequest = ref(0);
const powerHistoryLoading = computed(() =>
  powerProfileMetrics().some(
    (metric) => thresholdHistories[metric].loading || thresholdChartLoading.value[metric]
  )
);
const powerHistoryError = computed(() => {
  for (const metric of powerProfileMetrics()) {
    const error = thresholdHistories[metric].error ?? thresholdChartError.value[metric];
    if (error) return error;
  }
  return null;
});
const hrHistoryLoading = computed(() =>
  hrProfileMetrics().some(
    (metric) => thresholdHistories[metric].loading || thresholdChartLoading.value[metric]
  )
);
const hrHistoryError = computed(() => {
  for (const metric of hrProfileMetrics()) {
    const error = thresholdHistories[metric].error ?? thresholdChartError.value[metric];
    if (error) return error;
  }
  return null;
});

async function loadThresholdChartEvents(metric: ThresholdMetric) {
  const request = (thresholdChartRequests[metric] ?? 0) + 1;
  thresholdChartRequests[metric] = request;
  thresholdChartLoading.value = { ...thresholdChartLoading.value, [metric]: true };
  thresholdChartError.value = { ...thresholdChartError.value, [metric]: null };
  try {
    const first = await api.thresholdHistory(props.athleteId, metric, 1, 100);
    if (request !== thresholdChartRequests[metric]) return;
    const rest = await Promise.all(
      Array.from({ length: Math.max(0, Math.ceil(first.total / 100) - 1) }, (_, index) =>
        api.thresholdHistory(props.athleteId, metric, index + 2, 100)
      )
    );
    if (request !== thresholdChartRequests[metric]) return;
    thresholdChartEvents.value = {
      ...thresholdChartEvents.value,
      [metric]: [...first.items, ...rest.flatMap((page) => page.items)],
    };
  } catch (e) {
    if (request !== thresholdChartRequests[metric]) return;
    thresholdChartEvents.value = { ...thresholdChartEvents.value, [metric]: [] };
    thresholdChartError.value = { ...thresholdChartError.value, [metric]: (e as Error).message };
  } finally {
    if (request === thresholdChartRequests[metric]) {
      thresholdChartLoading.value = { ...thresholdChartLoading.value, [metric]: false };
    }
  }
}

function loadWeightChartHistory() {
  return loadThresholdChartEvents("weight_kg");
}

let estimatesRequest = 0;

async function loadProfileEstimates() {
  if (!athlete.value) return;
  const request = ++estimatesRequest;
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
    if (request !== estimatesRequest) return;
    profileMapData.value = map;
    profileFtpData.value = ftp;
    profileMapChartData.value = mapChart;
    profileFtpChartData.value = ftpChart;
  } catch (e) {
    if (request !== estimatesRequest) return;
    profileMapError.value = (e as Error).message;
    profileFtpError.value = (e as Error).message;
  } finally {
    if (request === estimatesRequest) {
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
  profilePcCurves.clear();
  profileMapData.value = null;
  profileMapChartData.value = null;
  profileFtpData.value = null;
  profileFtpChartData.value = null;
  profileMapLoading.value = false;
  profileFtpLoading.value = false;
  profileMapError.value = null;
  profileFtpError.value = null;
  estimatesRequest += 1;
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
  if (!athlete.value) return;
  if (activeSection.value === "performance") {
    void loadProfilePowerCurve();
    if (durabilityLoaded.value) void loadProfileDurability();
  }
  if (activeSection.value === "profile" && powerCardLoaded.value) {
    void loadProfileEstimates();
  }
});

watch(profileEstimateWindow, () => {
  if (activeSection.value === "profile" && powerCardLoaded.value) void loadProfileEstimates();
});

watch(physiologyWindow, () => {
  if (activeSection.value === "profile" && physiologyCardLoaded.value) {
    void loadPhysiologyModel();
  }
});

watch(profileDurabilityWindow, () => {
  if (activeSection.value === "performance" && durabilityLoaded.value) {
    void loadProfileDurability();
  }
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
let hrObservedRequest = 0;
let hrDistributionRequest = 0;

function hrEstimateWindowFromSource(source: HrSource | null): TimeWindow {
  if (source === "window_6m") return { preset: "6m" };
  if (source === "window_1y") return { preset: "1y" };
  return { preset: "3m" };
}

async function loadProfileHrObserved() {
  if (!athlete.value) return;
  const request = ++hrObservedRequest;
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
    if (request !== hrObservedRequest) return;
    profileHrObserved.value = data.observed
      ? {
          hr_max: data.observed.hr_max,
          best_day: data.observed.best_day,
          workout_count: data.observed.workout_count,
        }
      : null;
  } catch (e) {
    if (request !== hrObservedRequest) return;
    profileHrObservedError.value = (e as Error).message;
    profileHrObserved.value = null;
  } finally {
    if (request === hrObservedRequest) profileHrObservedLoading.value = false;
  }
}

async function loadProfileHrDistribution() {
  if (!athlete.value) return;
  const request = ++hrDistributionRequest;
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
    if (request !== hrDistributionRequest) return;
    profileHrDistribution.value = data.seconds_per_bpm;
  } catch (e) {
    if (request !== hrDistributionRequest) return;
    profileHrDistributionError.value = (e as Error).message;
    profileHrDistribution.value = [];
  } finally {
    if (request === hrDistributionRequest) profileHrDistributionLoading.value = false;
  }
}

function clearProfileHrData() {
  profileHrCurves.clear();
  profileHrObserved.value = null;
  profileHrObservedLoading.value = false;
  profileHrObservedError.value = null;
  profileHrDistribution.value = [];
  profileHrDistributionLoading.value = false;
  profileHrDistributionError.value = null;
  hrObservedRequest += 1;
  hrDistributionRequest += 1;
}

function resetProfileCardState() {
  powerThresholdError.value = null;
  hrThresholdError.value = null;
  powerCardLoaded.value = false;
  durabilityLoaded.value = false;
  weightCardLoaded.value = false;
  hrCardLoaded.value = false;
  recoveryLoaded.value = false;
  clearProfilePowerData();
  clearProfileHrData();
  for (const metric of THRESHOLD_METRICS) {
    thresholdHistories[metric].reset();
    thresholdChartRequests[metric] = (thresholdChartRequests[metric] ?? 0) + 1;
  }
  thresholdChartEvents.value = {};
  thresholdChartLoading.value = {};
  thresholdChartError.value = {};
  recoveryRequest += 1;
  profileRecoveryDays.value = [];
  profileRecoveryLoading.value = false;
  profileRecoveryError.value = null;
  physiologyCardLoaded.value = false;
  physiologyModel.value = null;
  physiologyLabTests.value = [];
  physiologyWindow.value = { preset: "1y" };
  physiologyLoading.value = false;
  physiologyError.value = null;
  physiologyActionError.value = null;
  applyingPhysiologyThresholds.value = false;
  savingLabTest.value = false;
  deletingLabTestId.value = null;
  pendingLabDelete.value = null;
  physiologyRequest += 1;
  physiologyLabRequest += 1;
}

async function loadPhysiologyModel() {
  const athleteId = props.athleteId;
  const request = ++physiologyRequest;
  physiologyLoading.value = true;
  physiologyError.value = null;
  try {
    const data = await api.athletePhysiologyModel(athleteId, {
      ...timeWindowParams(physiologyWindow.value),
      excludeOutliers: true,
    });
    if (request !== physiologyRequest || athleteId !== props.athleteId) return;
    physiologyModel.value = data;
  } catch (error) {
    if (request !== physiologyRequest || athleteId !== props.athleteId) return;
    physiologyModel.value = null;
    physiologyError.value = (error as Error).message;
  } finally {
    if (request === physiologyRequest) physiologyLoading.value = false;
  }
}

async function loadLabTests() {
  const athleteId = props.athleteId;
  const request = ++physiologyLabRequest;
  try {
    const rows = await api.listLabTests(athleteId);
    if (request !== physiologyLabRequest || athleteId !== props.athleteId) return;
    physiologyLabTests.value = rows;
  } catch (error) {
    if (request !== physiologyLabRequest || athleteId !== props.athleteId) return;
    physiologyActionError.value = (error as Error).message;
  }
}

async function loadPhysiologyCard() {
  await Promise.all([loadPhysiologyModel(), loadLabTests()]);
}

function ensurePhysiologyCardLoaded() {
  if (!athlete.value || activeSection.value !== "profile" || physiologyCardLoaded.value) return;
  physiologyCardLoaded.value = true;
  void loadPhysiologyCard();
}

async function onPhysiologyExpanded(expanded: boolean) {
  await onCardExpanded();
  if (expanded) ensurePhysiologyCardLoaded();
}

async function createLabTest(payload: LabTestCreatePayload) {
  const athleteId = props.athleteId;
  physiologyActionError.value = null;
  savingLabTest.value = true;
  try {
    await api.createLabTest(athleteId, payload);
    if (athleteId !== props.athleteId) return;
    await Promise.all([loadLabTests(), loadPhysiologyModel()]);
  } catch (error) {
    if (athleteId === props.athleteId) physiologyActionError.value = (error as Error).message;
  } finally {
    savingLabTest.value = false;
  }
}

function deleteLabTest(test: LabTest) {
  pendingLabDelete.value = test;
}

async function confirmDeleteLabTest() {
  const test = pendingLabDelete.value;
  pendingLabDelete.value = null;
  if (!test) return;
  const athleteId = props.athleteId;
  physiologyActionError.value = null;
  deletingLabTestId.value = test.id;
  try {
    await api.deleteLabTest(athleteId, test.id);
    if (athleteId !== props.athleteId) return;
    await Promise.all([loadLabTests(), loadPhysiologyModel()]);
  } catch (error) {
    if (athleteId === props.athleteId) physiologyActionError.value = (error as Error).message;
  } finally {
    deletingLabTestId.value = null;
  }
}

function powerProfileMetrics(): ThresholdMetric[] {
  return POWER_CONVENTION_METRICS[athlete.value?.power_zone_reference ?? "esie"];
}

function hrProfileMetrics(): ThresholdMetric[] {
  return [
    ...new Set<ThresholdMetric>([
      "hr_max",
      ...HR_CONVENTION_METRICS[athlete.value?.hr_zone_reference ?? "esie"],
    ]),
  ];
}

function loadMetricHistories(metrics: ThresholdMetric[]) {
  return Promise.all(
    metrics.flatMap((metric) => [
      thresholdHistories[metric].load(1),
      loadThresholdChartEvents(metric),
    ])
  );
}

function loadThresholdHistoryPage(metric: ThresholdMetric, page: number) {
  return thresholdHistories[metric].load(page);
}

function setThresholdActionError(metrics: ThresholdMetric[], message: string | null) {
  for (const metric of metrics) {
    if (metric === "ftp" || metric === "map" || metric.endsWith("_watts")) {
      powerThresholdError.value = message;
    }
    if (metric === "hr_max" || metric === "lthr" || metric.endsWith("_hr")) {
      hrThresholdError.value = message;
    }
    if (metric === "weight_kg") {
      weightHistory.error = message;
      thresholdChartError.value = { ...thresholdChartError.value, weight_kg: message };
    }
  }
}

function ensurePowerCardLoaded() {
  if (!athlete.value || activeSection.value !== "profile" || powerCardLoaded.value) return;
  powerCardLoaded.value = true;
  void loadProfileEstimates();
  void loadMetricHistories(powerProfileMetrics());
}

function onPowerExpanded(expanded: boolean) {
  onCardExpanded();
  if (!expanded) return;
  ensurePowerCardLoaded();
}

function onPowerViewChange(view: string) {
  if (
    view !== "durability" ||
    activeSection.value !== "performance" ||
    !athlete.value ||
    durabilityLoaded.value
  ) {
    return;
  }
  durabilityLoaded.value = true;
  void loadProfileDurability();
}

function ensureWeightCardLoaded() {
  if (!athlete.value || activeSection.value !== "profile" || weightCardLoaded.value) return;
  weightCardLoaded.value = true;
  void weightHistory.load(1);
  void loadWeightChartHistory();
}

function onWeightExpanded(expanded: boolean) {
  onCardExpanded();
  if (!expanded) return;
  ensureWeightCardLoaded();
}

function ensureHrCardLoaded() {
  if (!athlete.value || activeSection.value !== "profile" || hrCardLoaded.value) return;
  hrCardLoaded.value = true;
  void loadProfileHrObserved();
  void loadProfileHrDistribution();
  void loadMetricHistories(hrProfileMetrics());
}

function onHrExpanded(expanded: boolean) {
  onCardExpanded();
  if (!expanded) return;
  ensureHrCardLoaded();
}

async function changePowerZoneReference(reference: PowerZoneReference) {
  const request = ++powerRefRequest.value;
  const athleteId = props.athleteId;
  const metrics = POWER_CONVENTION_METRICS[reference];
  powerThresholdError.value = null;
  try {
    const updated = await api.editAthlete(athleteId, { power_zone_reference: reference });
    if (request !== powerRefRequest.value || athleteId !== props.athleteId) return;
    athlete.value = updated;
    await loadMetricHistories(metrics);
  } catch (e) {
    if (request !== powerRefRequest.value || athleteId !== props.athleteId) return;
    powerThresholdError.value = (e as Error).message;
  }
}

async function changeHrZoneReference(reference: HrZoneReference) {
  const request = ++hrRefRequest.value;
  const athleteId = props.athleteId;
  const metrics = [...new Set<ThresholdMetric>(["hr_max", ...HR_CONVENTION_METRICS[reference]])];
  hrThresholdError.value = null;
  try {
    const updated = await api.editAthlete(athleteId, { hr_zone_reference: reference });
    if (request !== hrRefRequest.value || athleteId !== props.athleteId) return;
    athlete.value = updated;
    await loadMetricHistories(metrics);
  } catch (e) {
    if (request !== hrRefRequest.value || athleteId !== props.athleteId) return;
    hrThresholdError.value = (e as Error).message;
  }
}

watch(profileHrEstimateWindow, () => {
  if (activeSection.value !== "profile" || !hrCardLoaded.value) return;
  void loadProfileHrObserved();
  void loadProfileHrDistribution();
});

const THRESHOLD_PAYLOAD_FIELDS: [ThresholdMetric, (keyof AthleteEditPayload)[]][] = [
  ["ftp", ["ftp_watts", "ftp_source"]],
  ["map", ["map_watts", "map_source"]],
  ["hr_max", ["hr_max_bpm", "hr_source"]],
  ["weight_kg", ["weight_kg", "weight_source"]],
  ["lthr", ["lthr_bpm", "lthr_source"]],
  ["lt1_watts", ["lt1_watts", "lt1_watts_source"]],
  ["lt1_hr", ["lt1_hr_bpm", "lt1_hr_source"]],
  ["lt2_watts", ["lt2_watts", "lt2_watts_source"]],
  ["lt2_hr", ["lt2_hr_bpm", "lt2_hr_source"]],
  ["vt1_watts", ["vt1_watts", "vt1_watts_source"]],
  ["vt1_hr", ["vt1_hr_bpm", "vt1_hr_source"]],
  ["vt2_watts", ["vt2_watts", "vt2_watts_source"]],
  ["vt2_hr", ["vt2_hr_bpm", "vt2_hr_source"]],
];

function metricsFromPayload(payload: AthleteEditPayload): ThresholdMetric[] {
  return THRESHOLD_PAYLOAD_FIELDS.flatMap(([metric, fields]) =>
    fields.some((field) => payload[field] !== undefined) ? [metric] : []
  );
}

async function applyPhysiologyThresholds(payload: AthleteEditPayload) {
  const athleteId = props.athleteId;
  physiologyActionError.value = null;
  applyingPhysiologyThresholds.value = true;
  try {
    athlete.value = await api.editAthlete(athleteId, payload);
    if (athleteId !== props.athleteId) return;
    await Promise.all([loadCurrentThresholds(), loadMetricHistories(metricsFromPayload(payload))]);
    if (physiologyCardLoaded.value) await loadPhysiologyModel();
  } catch (error) {
    if (athleteId === props.athleteId) physiologyActionError.value = (error as Error).message;
  } finally {
    applyingPhysiologyThresholds.value = false;
  }
}

async function saveThresholds(payload: AthleteEditPayload) {
  const metrics = metricsFromPayload(payload);
  setThresholdActionError(metrics, null);
  thresholdsSaving.value = true;
  try {
    athlete.value = await api.editAthlete(props.athleteId, payload);
    await Promise.all([loadCurrentThresholds(), loadMetricHistories(metrics)]);
    if (physiologyCardLoaded.value) await loadPhysiologyModel();
  } catch (e) {
    setThresholdActionError(metrics, (e as Error).message);
  } finally {
    thresholdsSaving.value = false;
  }
}

const THRESHOLD_METRIC_LABELS: Record<ThresholdMetric, string> = {
  ftp: "FTP",
  map: "MAP",
  hr_max: "HRmax",
  weight_kg: "Weight",
  lthr: "LTHR",
  lt1_watts: "LT1",
  lt1_hr: "LT1 HR",
  lt2_watts: "LT2",
  lt2_hr: "LT2 HR",
  vt1_watts: "VT1",
  vt1_hr: "VT1 HR",
  vt2_watts: "VT2",
  vt2_hr: "VT2 HR",
};
const pendingHistoryDelete = ref<ThresholdEvent | null>(null);

const pendingHistoryDeleteMessage = computed(() => {
  const event = pendingHistoryDelete.value;
  if (!event) return "";
  return `Delete the ${THRESHOLD_METRIC_LABELS[event.metric]} entry effective on ${event.effective_on}?`;
});

function deleteThresholdHistory(event: ThresholdEvent) {
  pendingHistoryDelete.value = event;
}

async function confirmDeleteThresholdHistory() {
  const event = pendingHistoryDelete.value;
  pendingHistoryDelete.value = null;
  if (!event) return;
  const history = thresholdHistories[event.metric];
  setThresholdActionError([event.metric], null);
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
      loadThresholdChartEvents(event.metric),
    ]);
    if (physiologyCardLoaded.value) await loadPhysiologyModel();
  } catch (e) {
    setThresholdActionError([event.metric], (e as Error).message);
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
  resetProfileCardState();
  syncRouteState();
  try {
    athlete.value = await api.athlete(props.athleteId);
    if (athlete.value?.hr_source) {
      profileHrEstimateWindow.value = hrEstimateWindowFromSource(athlete.value.hr_source);
    }
    // The workspace shell renders off the athlete record; the panels below fill in as they land.
    loading.value = false;
    const recoveryTask =
      activeSection.value === "performance" ? loadProfileRecovery() : loadGlanceRecovery();
    await Promise.all([
      loadProfilePmc(),
      loadCurrentThresholds(),
      recoveryTask,
      loadTpCookieState(),
    ]);
    if (isOwnProfile.value) await loadCoaching();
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
  const stats = await api.syncAthlete(props.athleteId);
  syncNotice.value =
    typeof stats.trainingpeaks_error === "string" ? stats.trainingpeaks_error : null;
}

async function requestIntegrationAccessFn() {
  athlete.value = await api.requestIntegrationAccess(props.athleteId);
}

async function openTpReconnect() {
  tpReconnectRequest.value += 1;
  await onSelect("integrations");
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

const tpReconnectRequest = ref(0);
const matchAmbiguities = ref<MatchAmbiguity[]>([]);

const sync = useSyncStream({
  athleteId: () => props.athleteId,
  refresh: load,
  onAmbiguities: (ambiguities) => {
    matchAmbiguities.value = ambiguities;
  },
});
const {
  syncing,
  checked: syncChecked,
  error: syncError,
  notice: syncNotice,
  logOpen: syncLogOpen,
  logRunning: syncLogRunning,
  logIntegration: syncLogIntegration,
  logCurrent: syncLogCurrent,
  logTotal: syncLogTotal,
} = sync;
const syncActivities = sync.start;
const restoreSync = sync.restore;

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
  if (athlete.value?.can_manage_integrations === false) return undefined;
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

async function initialize() {
  await load();
  await restoreSync();
}

function goConnectRides() {
  void onSelect("integrations");
}

function goPlanWorkout() {
  void onSelect("planning");
}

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
});
watch(
  () => props.athleteId,
  () => {
    powerRefRequest.value += 1;
    hrRefRequest.value += 1;
    powerThresholdError.value = null;
    hrThresholdError.value = null;
    sync.stop();
    void initialize();
  }
);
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
    if (section === "performance") {
      if (!profilePcSeries.value.some((item) => item.data || item.loading)) {
        void loadProfilePowerCurve();
      }
      if (durabilityLoaded.value && !profileDurability.value && !profileDurabilityLoading.value) {
        void loadProfileDurability();
      }
      if (!profileHrSeries.value.some((item) => item.data || item.loading)) {
        void loadProfileHrCurve();
      }
      if (!recoveryLoaded.value && !profileRecoveryLoading.value) {
        void loadProfileRecovery();
      }
      if (!profilePmcData.value && !profilePmcLoading.value) loadProfilePmc();
    }
    if (section === "profile") {
      ensurePhysiologyCardLoaded();
      ensurePowerCardLoaded();
      ensureHrCardLoaded();
      ensureWeightCardLoaded();
    }
  },
  { immediate: true }
);

watch(profileRecoveryWindow, () => {
  if (activeSection.value === "performance") void loadProfileRecovery();
});

const workspaceItems = computed<WorkspaceNavItem[]>(() => {
  const items: WorkspaceNavItem[] = [
    { key: "profile", label: "Profile", icon: "fa-solid fa-user" },
    {
      key: "physiology-capacity",
      label: "Physiological capacity",
      parentKey: "profile",
      icon: "fa-solid fa-dna",
    },
    {
      key: "lab-tests",
      label: "Lab tests",
      parentKey: "physiology-capacity",
    },
    {
      key: "power-thresholds",
      label: "Power thresholds",
      parentKey: "profile",
      icon: "fa-solid fa-bolt",
    },
    {
      key: "power-estimate",
      label: "Set thresholds",
      parentKey: "power-thresholds",
    },
    {
      key: "power-history",
      label: "History",
      parentKey: "power-thresholds",
    },
    {
      key: "hr-thresholds",
      label: "Heart rate thresholds",
      parentKey: "profile",
      icon: "fa-solid fa-heart-pulse",
    },
    {
      key: "hr-max",
      label: "Set HR thresholds",
      parentKey: "hr-thresholds",
    },
    {
      key: "heart-rate-history",
      label: "History",
      parentKey: "hr-thresholds",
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
    { key: "performance", label: "Performance", icon: "fa-solid fa-gauge-high" },
    {
      key: "fitness-status",
      label: "Fitness",
      parentKey: "performance",
      icon: "fa-solid fa-dumbbell",
    },
    {
      key: "fitness-weekly",
      label: "Weekly summary",
      parentKey: "fitness-status",
    },
    { key: "power", label: "Power", parentKey: "performance", icon: "fa-solid fa-bolt" },
    {
      key: "heart-rate",
      label: "Heart rate",
      parentKey: "performance",
      icon: "fa-solid fa-heart-pulse",
    },
    {
      key: "recovery",
      label: "Recovery",
      parentKey: "performance",
      icon: "fa-solid fa-moon",
    },
  ];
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
      label: "Fitness-Fatigue",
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
    {
      key: "settings",
      label: "Settings",
      icon: "fa-solid fa-gear",
      iconOnly: true,
      trailing: true,
    },
    ...(isOwnProfile.value
      ? [
          {
            key: "coaches",
            label: "Coaches",
            parentKey: "settings",
            icon: "fa-solid fa-user-group",
          },
        ]
      : []),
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
  <h1 class="sr-only">{{ pageHeading }}</h1>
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
      <WorkspaceStatsPane v-bind="workspaceStatsProps" :collapsed="collapsed" />
    </template>
    <SyncProgressLog
      :open="syncLogOpen"
      :running="syncLogRunning"
      :integration="syncLogIntegration"
      :current="syncLogCurrent"
      :total="syncLogTotal"
    />
    <div class="athlete-content">
      <p v-if="syncNotice" class="sync-notice" role="status">{{ syncNotice }}</p>
      <template v-if="activeSection === 'performance'">
        <AthleteRequests
          v-if="isOwnProfile"
          :requests="coachingRequests"
          :permission-requests="permissionRequests"
          :busy-id="coachingActionBusyId"
          :error="homeRequestError"
          @accept="acceptCoachingRequest"
          @decline="declineCoachingRequest"
          @allow="setCoachPermission($event, true, 'home')"
          @dismiss="dismissIntegrationRequest"
        />
        <TpReconnectCard
          v-if="athlete.tp_connected_by?.needs_reconnect"
          :is-caller="athlete.tp_connected_by.is_caller"
          :connector-name="athlete.tp_connected_by.display_name"
          @reconnect="openTpReconnect"
        />
        <AthleteHomeEmpty
          v-if="showEmptyHome"
          :invitation-result="homeInviteResult"
          :invitation-submitting="homeInviteSubmitting"
          :invitation-error="homeInviteError"
          @connect-rides="goConnectRides"
          @plan-workout="goPlanWorkout"
          @submit-invitation="submitCoachInvitation($event, 'home')"
        />
        <div class="mobile-stats" data-testid="mobile-stats">
          <WorkspaceStatsPane v-bind="workspaceStatsProps" strip />
        </div>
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
                      <template #default="{ tooltipId, isVisible }">
                        <button
                          type="button"
                          class="model-info-button"
                          aria-label="Model details"
                          :aria-describedby="isVisible ? tooltipId : undefined"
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
            :power-zone-reference="athlete.power_zone_reference ?? 'esie'"
            :anchors="athletePowerAnchors"
            @view-change="onPowerViewChange"
            :per-kg="powerPerKg"
            :weight-kg="athlete.weight_kg"
            @update:per-kg="storedPowerPerKg = $event"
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
            @update:durability-window="profileDurabilityWindow = $event"
            @update:power-curve-windows="profilePcWindows = $event"
          />
        </div>
        <div id="block-heart-rate" data-block-key="heart-rate" class="block">
          <ProfileHrCard
            :hr-zone-reference="athlete.hr_zone_reference ?? 'esie'"
            :anchors="athleteHrAnchors"
            :hr-curve-windows="profileHrWindows"
            :hr-curve-chart-windows="profileHrChartWindows"
            :hr-curve-legend-series="profileHrLegendSeries"
            :hr-curve-ride-counts="profileHrRideCounts"
            :hr-curve-has-chart="profileHrHasChart"
            :hr-curve-loading="profileHrLoading"
            :hr-curve-error="profileHrError"
            :hr-curve-loading-ids="profileHrLoadingIds"
            @update:hr-curve-windows="profileHrWindows = $event"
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
      </template>

      <template v-else-if="activeSection === 'profile'">
        <div class="mobile-stats" data-testid="mobile-stats-profile">
          <WorkspaceStatsPane v-bind="workspaceStatsProps" strip />
        </div>
        <div data-block-key="physiology-capacity" class="block">
          <PhysiologyCapacityCard
            id="block-physiology-capacity"
            ref="physiologyCard"
            :model="physiologyModel"
            :lab-tests="physiologyLabTests"
            :window="physiologyWindow"
            :per-kg="powerPerKg"
            :weight-kg="athlete.weight_kg"
            :loading="physiologyLoading"
            :error="physiologyError"
            :saving-lab-test="savingLabTest"
            :deleting-lab-test-id="deletingLabTestId"
            :applying-thresholds="applyingPhysiologyThresholds"
            :action-error="physiologyActionError"
            @expanded="onPhysiologyExpanded"
            @update:window="physiologyWindow = $event"
            @update:per-kg="storedPowerPerKg = $event"
            @apply-thresholds="applyPhysiologyThresholds"
            @create-lab-test="createLabTest"
            @delete-lab-test="deleteLabTest"
          />
        </div>
        <div id="block-power-thresholds" data-block-key="power-thresholds" class="block">
          <ProfilePowerThresholdsCard
            ref="powerThresholdsCard"
            :power-zone-reference="athlete.power_zone_reference ?? 'esie'"
            :anchors="athletePowerAnchors"
            :per-kg="powerPerKg"
            :weight-kg="athlete.weight_kg"
            :stored-ftp-source="athlete.ftp_source"
            :stored-map-source="athlete.map_source"
            :lactate-source="athlete.lt1_watts_source ?? athlete.lt2_watts_source ?? null"
            :ventilatory-source="athlete.vt1_watts_source ?? athlete.vt2_watts_source ?? null"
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
            :history-window="profilePowerHistoryWindow"
            :events="thresholdChartEvents"
            :history="thresholdHistoryPages"
            :history-loading="powerHistoryLoading"
            :history-error="powerHistoryError"
            :error="powerThresholdError"
            :saving="thresholdsSaving"
            :deleting-history-id="deletingHistoryId"
            @expanded="onPowerExpanded"
            @update:power-zone-reference="changePowerZoneReference"
            @update:per-kg="storedPowerPerKg = $event"
            @update:estimate-window="profileEstimateWindow = $event"
            @update:history-window="profilePowerHistoryWindow = $event"
            @history-page="loadThresholdHistoryPage"
            @delete-history="deleteThresholdHistory"
            @save="saveThresholds"
          />
        </div>
        <div id="block-hr-thresholds" data-block-key="hr-thresholds" class="block">
          <ProfileHrThresholdsCard
            ref="hrThresholdsCard"
            :hr-zone-reference="athlete.hr_zone_reference ?? 'esie'"
            :anchors="athleteHrAnchors"
            :stored-hr-source="athlete.hr_source"
            :lthr-source="athlete.lthr_source"
            :lactate-source="athlete.lt1_hr_source ?? athlete.lt2_hr_source ?? null"
            :ventilatory-source="athlete.vt1_hr_source ?? athlete.vt2_hr_source ?? null"
            :observed-hr-max="profileHrObserved?.hr_max ?? null"
            :observed-best-day="profileHrObserved?.best_day ?? null"
            :observed-loading="profileHrObservedLoading"
            :observed-error="profileHrObservedError"
            :estimate-window="profileHrEstimateWindow"
            :history-window="profileHrHistoryWindow"
            :hr-distribution-seconds="profileHrDistribution"
            :hr-distribution-loading="profileHrDistributionLoading"
            :hr-distribution-error="profileHrDistributionError"
            :events="thresholdChartEvents"
            :history="thresholdHistoryPages"
            :history-loading="hrHistoryLoading"
            :history-error="hrHistoryError"
            :error="hrThresholdError"
            :saving="thresholdsSaving"
            :deleting-history-id="deletingHistoryId"
            @expanded="onHrExpanded"
            @update:hr-zone-reference="changeHrZoneReference"
            @update:estimate-window="profileHrEstimateWindow = $event"
            @update:history-window="profileHrHistoryWindow = $event"
            @history-page="loadThresholdHistoryPage"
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
            @expanded="onWeightExpanded"
            @update:window="profileWeightWindow = $event"
            @history-page="weightHistory.load($event)"
            @delete-history="deleteThresholdHistory"
            @save="saveThresholds"
          />
        </div>
      </template>

      <template v-else-if="activeSection === 'planning'">
        <div class="mobile-stats" data-testid="mobile-stats-planning">
          <WorkspaceStatsPane v-bind="workspaceStatsProps" strip />
        </div>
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
        <div v-if="isOwnProfile" id="block-coaches" data-block-key="coaches" class="coaches-block">
          <CoachesCard
            :coaches="coaches"
            :coaches-loading="coachesLoading"
            :coaches-error="coachesError"
            :sent-invites="sentCoachInvites"
            :invitations-loading="invitesLoading"
            :invitations-error="invitesError"
            :new-links="replacedLinks"
            :invitation-result="cardInviteResult"
            :invitation-submitting="cardInviteSubmitting"
            :invitation-error="cardInviteError"
            :action-error="coachCardError"
            :busy-coach-id="coachingActionBusyId"
            @submit-invitation="submitCoachInvitation($event, 'card')"
            @set-permission="setCoachPermission($event.coachUserId, $event.allowed, 'card')"
            @remove-coach="removeCoach"
            @new-link="replaceCoachInviteLink"
            @cancel-invitation="deleteCoachInvitation"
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
          :is-owner="isOwnProfile"
          :request-integration-access-fn="requestIntegrationAccessFn"
          :reconnect-request="tpReconnectRequest"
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
  <ConfirmDialog
    :open="pendingHistoryDelete != null"
    title="Delete threshold entry"
    :message="pendingHistoryDeleteMessage"
    confirm-text="Delete"
    @cancel="pendingHistoryDelete = null"
    @confirm="confirmDeleteThresholdHistory"
  />
  <ConfirmDialog
    :open="pendingLabDelete != null"
    title="Delete lab test"
    :message="pendingLabDeleteMessage"
    confirm-text="Delete"
    @cancel="pendingLabDelete = null"
    @confirm="confirmDeleteLabTest"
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

.mobile-stats {
  display: none;
}

.block {
  scroll-margin-top: var(--numbers-16);
}

.coaches-block {
  margin-bottom: var(--numbers-20);
}

.block + .block {
  margin-top: var(--numbers-20);
}

@media (width <= 800px) {
  .mobile-stats {
    display: block;
    margin-bottom: var(--numbers-16);
  }

  .athlete-content {
    padding: var(--numbers-16) 0 var(--numbers-32);
  }
}

.model-info-button {
  display: grid;
  min-width: var(--numbers-24);
  min-height: var(--numbers-24);
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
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
  color: var(--content-brand);
}

.model-info-button:focus-visible {
  box-shadow: var(--focus-ring);
}

.sync-notice {
  padding: var(--numbers-12);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  margin: 0 0 var(--numbers-16);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}
</style>
