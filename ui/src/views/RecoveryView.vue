<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import RecoveryDayCards from "../components/RecoveryDayCards.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import { usePowerUnit } from "../composables/usePowerUnit";
import {
  api,
  type AthleteDetail,
  type AthletePmc,
  type EffectiveThresholds,
  type RecoveryDay,
} from "../lib/api";
import { currentUser, resolveViewMode, viewMode } from "../lib/auth";
import { fmtActivityWhen, hasPositiveWeight } from "../lib/format";
import { currentPmcPoint } from "../lib/pmc";
import { recoveryBaselines } from "../lib/recoveryBaseline";
import { addDaysIso, timeWindowPresetDays, todayIso } from "../lib/timeWindow";

const props = defineProps<{
  athleteId: string;
  date: string;
  embedded?: boolean;
}>();

const router = useRouter();
const { perKg: storedPowerPerKg } = usePowerUnit();

const loading = ref(true);
const error = ref<string | null>(null);
const day = ref<RecoveryDay | null>(null);
const athlete = ref<AthleteDetail | null>(null);
const baselineDays = ref<RecoveryDay[]>([]);
const glancePmcData = ref<AthletePmc | null>(null);
const currentThresholds = ref<EffectiveThresholds | null>(null);
const cards = ref<InstanceType<typeof RecoveryDayCards> | null>(null);
const activeCard = ref<string | null>(null);

/** The workspace shell has a single, static tab; the cards are its entries. */
const WORKSPACE_TAB = "recovery";

const planningPath = computed(() => `/athletes/${props.athleteId}?section=planning#forecasting`);

const navItems = computed<WorkspaceNavItem[]>(() => [
  {
    key: "overview",
    label: "Overview",
    icon: "fa-solid fa-circle-info",
    parentKey: WORKSPACE_TAB,
  },
  { key: "overview-sleep", label: "Sleep", parentKey: "overview" },
  { key: "overview-heart-rate", label: "Heart rate", parentKey: "overview" },
  { key: "overview-hrv", label: "Heart rate variability", parentKey: "overview" },
  { key: "overview-breathing", label: "Breathing rate", parentKey: "overview" },
]);

const whenLabel = computed(() => fmtActivityWhen(null, props.date));

const glancePmc = computed(() => currentPmcPoint(glancePmcData.value?.points));
const powerPerKg = computed(
  () => storedPowerPerKg.value && hasPositiveWeight(athlete.value?.weight_kg)
);
/** The night itself is left out, so it is not averaged into what it is compared with. */
const baselines = computed(() => recoveryBaselines(baselineDays.value, props.date));

/** Embedded hosts (the drawer) own their own chrome, so the cards render bare;
 * on our own route the workspace shell wraps them. */
const shellProps = computed<Record<string, unknown>>(() =>
  props.embedded
    ? {}
    : {
        activeTab: WORKSPACE_TAB,
        activeAnchor: activeCard.value,
        items: navItems.value,
        back: { label: "Back" },
        heading: "Recovery",
        headingIcon: "fa-solid fa-moon",
        detail: whenLabel.value,
        onSelect,
        onBack: goBack,
      }
);

function athleteDisplayName(): string {
  const a = athlete.value;
  if (!a) return "Athlete";
  const parts = [a.first_name, a.last_name].filter(Boolean);
  if (parts.length) return parts.join(" ");
  return a.email ?? "Athlete";
}

function updateCrumb() {
  if (props.embedded) return;
  const mode = currentUser.value ? resolveViewMode(currentUser.value) : "coach";
  if (mode === "athlete") {
    setCrumb({
      parent: { label: "Back to calendar", to: planningPath.value },
      current: `Recovery · ${props.date}`,
    });
    return;
  }
  setCrumb({
    athlete: {
      athleteId: props.athleteId,
      label: athleteDisplayName(),
      to: planningPath.value,
    },
    current: `Recovery · ${props.date}`,
  });
}

let loadSeq = 0;

async function load() {
  const seq = ++loadSeq;
  loading.value = true;
  error.value = null;
  try {
    const [recovery, profile] = await Promise.all([
      api.recoveryDay(props.athleteId, props.date),
      api.athlete(props.athleteId),
    ]);
    if (seq !== loadSeq) return;
    day.value = recovery;
    athlete.value = profile;
    updateCrumb();
  } catch (e) {
    if (seq !== loadSeq) return;
    error.value = (e as Error).message;
  } finally {
    if (seq === loadSeq) loading.value = false;
  }
  void loadBaselines(seq);
  if (!props.embedded) void loadGlanceStats(seq);
}

/** The month behind this night, not the month behind today, is what it is compared with. */
async function loadBaselines(seq: number) {
  try {
    const days = await api.recoveryDays(
      props.athleteId,
      addDaysIso(props.date, -timeWindowPresetDays("1m")),
      props.date
    );
    if (seq === loadSeq) baselineDays.value = days;
  } catch {
    if (seq === loadSeq) baselineDays.value = [];
  }
}

async function loadGlanceStats(seq: number) {
  const [pmc, thresholds] = await Promise.allSettled([
    api.athletePmc(props.athleteId, { period: "3m", forecastDays: 0 }),
    api.effectiveThresholds(props.athleteId, todayIso()),
  ]);
  if (seq !== loadSeq) return;
  glancePmcData.value = pmc.status === "fulfilled" ? pmc.value : null;
  currentThresholds.value = thresholds.status === "fulfilled" ? thresholds.value : null;
}

function goBack() {
  void router.push(planningPath.value);
}

async function onSelect(key: string) {
  if (key === WORKSPACE_TAB) return;
  activeCard.value = key;
  if (key.startsWith("overview-")) {
    cards.value?.expandOverview();
    await nextTick();
    document.getElementById(`block-${key}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  document.getElementById(`card-${key}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

onMounted(load);
onBeforeUnmount(() => {
  if (!props.embedded) clearCrumb();
});
watch(() => [props.athleteId, props.date], load);
watch([athlete, viewMode], updateCrumb);
</script>

<template>
  <component :is="embedded ? 'div' : WorkspaceLayout" v-bind="shellProps">
    <template v-if="!embedded && athlete" #panel-stats="{ collapsed }">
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
        :weight-set-on="currentThresholds?.weight_kg?.effective_on ?? null"
        :pmc-day="glancePmc?.day ?? null"
        :recovery-baselines="baselines"
        :collapsed="collapsed"
      />
    </template>
    <div class="recovery-page" :class="{ page: !embedded }">
      <p v-if="loading" class="state">Loading…</p>
      <p v-else-if="error" class="state error">{{ error }}</p>
      <RecoveryDayCards v-else-if="day" ref="cards" :day="day" :baselines="baselines" />
    </div>
  </component>
</template>

<style scoped>
.recovery-page {
  display: flex;
  min-width: 0;
  flex-direction: column;
  color: var(--content-primary);
  font-family: var(--font-family-workspace);
  font-size: var(--text-size-chart-title);
  gap: var(--numbers-16);
}

/* Own route: the workspace shell owns the horizontal padding and the scroll.
 * Embedded, the drawer already pads and scrolls. */
.recovery-page.page {
  padding: var(--numbers-20) 0;
}

.state {
  margin: 0;
  color: var(--content-tertiary);
}

.state.error {
  color: var(--content-negative);
}
</style>
