<script setup lang="ts">
import { ref, toRaw } from "vue";
import PlannedWorkoutEditor from "../../components/PlannedWorkoutEditor.vue";
import BlockLayoutStepCard from "../../components/BlockLayoutStepCard.vue";
import WorkoutBlockLayoutEditor from "../../components/WorkoutBlockLayoutEditor.vue";
import WorkoutBlockLayoutProfile from "../../components/WorkoutBlockLayoutProfile.vue";
import type { PlannedWorkoutPatch, BlockLayoutStep, WorkoutTemplateCreate } from "../../lib/api";
import { timeStep } from "../../lib/blockLayout";

const draft = ref<WorkoutTemplateCreate>({
  id: "playground",
  name: "Playground session",
  group: "power_interval",
  description: "Dumb builder playground",
  environment: "unspecified",
  default_duration_s: 3600,
  default_distance_m: null,
  block_layout: {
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
  block_layout: structuredClone(toRaw(draft.value.block_layout)),
});

const block = ref<BlockLayoutStep>({
  type: "step",
  label: "Z3 · Tempo",
  end: { kind: "time", duration_s: 900 },
  power: { basis: "ftp", value: null, min: 0.76, max: 0.9 },
  cadence: { target: null, min: 85, max: 95 },
});

function patchBlock(patch: Partial<BlockLayoutStep>) {
  block.value = { ...block.value, ...patch };
}
</script>

<template>
  <section class="playground">
    <h2>Block layout builder</h2>
    <p>Local fixture only — nothing is saved.</p>
    <WorkoutBlockLayoutProfile
      :block-layout="draft.block_layout"
      :group="draft.group"
      :ftp-watts="280"
      :map-watts="360"
      :total-duration-s="draft.default_duration_s"
    />
    <h3>Single block</h3>
    <BlockLayoutStepCard
      :step="block"
      :ftp-watts="280"
      :map-watts="360"
      @patch="patchBlock"
      @remove="() => {}"
    />
    <h3>Planned-session editor</h3>
    <PlannedWorkoutEditor
      v-model="planned"
      group="power_interval"
      :ftp-watts="280"
      :map-watts="360"
    />
    <h3>Catalog template editor</h3>
    <WorkoutBlockLayoutEditor v-model="draft" :ftp-watts="280" :map-watts="360" />
  </section>
</template>

<style scoped>
.playground {
  display: grid;
  gap: var(--numbers-16);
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
