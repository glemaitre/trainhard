<script setup lang="ts">
import { onBeforeUnmount } from "vue";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import type { PlannedWorkout } from "../lib/api";
import PlannedSessionDetail from "./planning/PlannedSessionDetail.vue";

const props = defineProps<{ athleteId: string; plannedId: string }>();

function onLoaded(row: PlannedWorkout) {
  setCrumb({
    parent: {
      label: "Back to planning",
      to: `/athletes/${props.athleteId}?section=planning#forecasting`,
    },
    current: row.session_type_name ?? row.template_name ?? "Planned session",
  });
}

onBeforeUnmount(clearCrumb);
</script>

<template>
  <main class="planned-session">
    <PlannedSessionDetail :athlete-id="athleteId" :planned-id="plannedId" @loaded="onLoaded" />
  </main>
</template>

<style scoped>
.planned-session {
  height: 100%;
  box-sizing: border-box;
  padding: var(--numbers-20);
  overflow-y: auto;
}
</style>
