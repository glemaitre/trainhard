<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import RecoveryDayCards from "../components/RecoveryDayCards.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import { api, type AthleteDetail, type RecoveryDay } from "../lib/api";
import { currentUser, resolveViewMode, viewMode } from "../lib/auth";
import { fmtActivityWhen } from "../lib/format";

const props = defineProps<{
  athleteId: string;
  date: string;
  embedded?: boolean;
}>();

const router = useRouter();

const loading = ref(true);
const error = ref<string | null>(null);
const day = ref<RecoveryDay | null>(null);
const athlete = ref<AthleteDetail | null>(null);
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
]);

const whenLabel = computed(() => fmtActivityWhen(null, props.date));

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

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const [recovery, profile] = await Promise.all([
      api.recoveryDay(props.athleteId, props.date),
      api.athlete(props.athleteId),
    ]);
    day.value = recovery;
    athlete.value = profile;
    updateCrumb();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

function goBack() {
  void router.push(planningPath.value);
}

async function onSelect(key: string) {
  if (key === WORKSPACE_TAB) return;
  activeCard.value = key;
  if (key === "overview-sleep") {
    cards.value?.expandOverview();
    await nextTick();
    document
      .getElementById("block-overview-sleep")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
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
    <div class="recovery-page" :class="{ page: !embedded }">
      <p v-if="loading" class="state">Loading…</p>
      <p v-else-if="error" class="state error">{{ error }}</p>
      <RecoveryDayCards v-else-if="day" ref="cards" :day="day" />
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
