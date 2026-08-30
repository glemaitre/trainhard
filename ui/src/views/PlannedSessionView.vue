<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import { api, type AthleteDetail, type PlannedWorkout } from "../lib/api";
import { currentUser, resolveViewMode, viewMode } from "../lib/auth";
import PlannedSessionDetail from "./planning/PlannedSessionDetail.vue";

const props = defineProps<{ athleteId: string; plannedId: string }>();

const athlete = ref<AthleteDetail | null>(null);
const current = ref("");

function planningPath(): string {
  return `/athletes/${props.athleteId}?section=planning#forecasting`;
}

function athleteDisplayName(): string {
  const a = athlete.value;
  if (!a) return "Athlete";
  const parts = [a.first_name, a.last_name].filter(Boolean);
  if (parts.length) return parts.join(" ");
  return a.email ?? "Athlete";
}

function updateCrumb() {
  if (!current.value) {
    clearCrumb();
    return;
  }
  const mode = currentUser.value ? resolveViewMode(currentUser.value) : "coach";
  if (mode === "athlete") {
    setCrumb({
      parent: { label: "Back to calendar", to: planningPath() },
      current: current.value,
    });
    return;
  }
  setCrumb({
    athlete: {
      athleteId: props.athleteId,
      label: athleteDisplayName(),
      to: planningPath(),
    },
    current: current.value,
  });
}

function onLoaded(row: PlannedWorkout) {
  current.value =
    row.snapshot_name ?? row.session_type_name ?? row.template_name ?? "Planned session";
}

async function loadAthlete() {
  try {
    athlete.value = await api.athlete(props.athleteId);
  } catch {
    athlete.value = null;
  }
}

onMounted(loadAthlete);
onBeforeUnmount(clearCrumb);

watch(() => props.athleteId, loadAthlete);
watch([athlete, current, viewMode], updateCrumb);
</script>

<template>
  <PlannedSessionDetail
    :athlete-id="athleteId"
    :planned-id="plannedId"
    @loaded="onLoaded"
    @changed="onLoaded"
  />
</template>
