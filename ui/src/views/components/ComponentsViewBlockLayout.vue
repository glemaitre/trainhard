<script setup lang="ts">
import { ref, toRaw } from "vue";
import PlannedWorkoutEditor from "../../components/PlannedWorkoutEditor.vue";
import BlockLayoutStepCard from "../../components/BlockLayoutStepCard.vue";
import WorkoutBlockLayoutProfile from "../../components/WorkoutBlockLayoutProfile.vue";
import BlockLayoutEditor from "../../components/BlockLayoutEditor.vue";
import type { PlannedWorkoutPatch, BlockLayoutStep, WorkoutTemplateCreate } from "../../lib/api";
import { fallbackBlockLayout, timeStep } from "../../lib/blockLayout";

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
      timeStep(600, "ftp", 0.55),
      {
        type: "repeat",
        count: 3,
        nodes: [timeStep(300, "ftp", 1.05), timeStep(180, "ftp", 0.5)],
      },
      timeStep(600, "ftp", 0.5),
    ],
    duration_behavior: "fill",
    default_power: { basis: "map", value: 0.575 },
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
  end: { kind: "time", duration_s: 900 },
  power: { basis: "ftp", value: 0.83 },
  cadence: { target: null, min: 85, max: 95 },
});

const emptyLayout = ref(fallbackBlockLayout());
const editableLayout = ref(structuredClone(toRaw(draft.value.block_layout)));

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
    <h3>Completed overview</h3>
    <BlockLayoutEditor
      :model-value="draft.block_layout"
      :group="draft.group"
      :ftp-watts="280"
      :map-watts="360"
      :title="null"
    />
    <h3>Empty layout</h3>
    <BlockLayoutEditor
      v-model="emptyLayout"
      :group="draft.group"
      :ftp-watts="280"
      :map-watts="360"
      editable
    />
    <h3>Editable layout</h3>
    <BlockLayoutEditor
      v-model="editableLayout"
      :group="draft.group"
      :ftp-watts="280"
      :map-watts="360"
      editable
    />
    <h3>Single block</h3>
    <BlockLayoutStepCard
      :step="block"
      :ftp-watts="280"
      :map-watts="360"
      @patch="patchBlock"
      @remove="() => {}"
    />
    <h3>Shared workout editor</h3>
    <PlannedWorkoutEditor
      v-model="planned"
      group="power_interval"
      :ftp-watts="280"
      :map-watts="360"
      reveal-block-layout
    />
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
