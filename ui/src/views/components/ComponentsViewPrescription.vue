<script setup lang="ts">
import { ref } from "vue";
import PlannedWorkoutEditor from "../../components/PlannedWorkoutEditor.vue";
import WorkoutPrescriptionEditor from "../../components/WorkoutPrescriptionEditor.vue";
import WorkoutPrescriptionProfile from "../../components/WorkoutPrescriptionProfile.vue";
import type { PlannedWorkoutPatch, WorkoutTemplateCreate } from "../../lib/api";
import { timeStep } from "../../lib/prescription";

const draft = ref<WorkoutTemplateCreate>({
  id: "playground",
  name: "Playground session",
  group: "power_interval",
  description: "Dumb builder playground",
  environment: "unspecified",
  default_duration_s: 3600,
  default_distance_m: null,
  prescription: {
    nodes: [
      timeStep("Warmup", 600, "ftp", 0.55),
      {
        type: "repeat",
        count: 3,
        nodes: [timeStep("Work", 300, "ftp", 1.05), timeStep("Recover", 180, "ftp", 0.5)],
      },
      timeStep("Cooldown", 600, "ftp", 0.5),
    ],
    duration_behavior: "fill",
    remaining_target: { basis: "ftp", value: 0.55 },
  },
});

const planned = ref<PlannedWorkoutPatch>({
  name: draft.value.name,
  total_duration_s: draft.value.default_duration_s ?? undefined,
  distance_m: 30000,
  prescription: structuredClone(draft.value.prescription),
});
</script>

<template>
  <section class="playground">
    <h2>Prescription builder</h2>
    <p>Local fixture only — nothing is saved.</p>
    <WorkoutPrescriptionProfile
      :prescription="draft.prescription"
      :group="draft.group"
      :ftp-watts="280"
      :map-watts="360"
      :total-duration-s="draft.default_duration_s"
    />
    <h3>Planned-session editor</h3>
    <PlannedWorkoutEditor
      v-model="planned"
      group="power_interval"
      :ftp-watts="280"
      :map-watts="360"
    />
    <h3>Catalog template editor</h3>
    <WorkoutPrescriptionEditor v-model="draft" :ftp-watts="280" :map-watts="360" />
  </section>
</template>

<style scoped>
.playground {
  display: grid;
  gap: 1rem;
}

h2,
h3,
p {
  margin: 0;
}

p {
  color: var(--content-tertiary);
}
</style>
