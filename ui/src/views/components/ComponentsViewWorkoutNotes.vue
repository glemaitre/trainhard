<script setup lang="ts">
import { ref } from "vue";
import type { TemplateGroup, WorkoutTemplate } from "../../lib/api";
import WorkoutOverviewNotes from "../../components/WorkoutOverviewNotes.vue";

function template(group: TemplateGroup, name: string): WorkoutTemplate {
  return {
    id: `${group}-id`,
    template_id: `${group}-id`,
    name,
    group,
    category: null,
    environment: "unspecified",
    description: "",
    default_duration_s: 3600,
    default_distance_m: null,
    block_layout: {
      nodes: [],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    },
    archived_at: null,
    created_at: "2026-08-01T00:00:00Z",
    updated_at: "2026-08-01T00:00:00Z",
    segments: [],
    duration_h: 1,
    intensity_factor: 0.75,
    tss: 56,
  };
}

const templates = [
  template("endurance", "Long ride"),
  template("sprint", "Sprints"),
  template("power_interval", "VO2 set"),
  template("cadence_force", "High cadence"),
];

const editing = ref(false);
const description = ref<string | null>("Hold **Z2** on the climbs.");
const templateId = ref<string | null>("endurance-id");

function selectedTemplate() {
  return templates.find((item) => item.template_id === templateId.value) ?? null;
}
</script>

<template>
  <section class="playground">
    <h2>Workout notes</h2>
    <p>
      Ride type from the catalog, then a markdown description. Pen/check lives on the host card.
    </p>
    <label class="toggle">
      <input v-model="editing" type="checkbox" />
      Editing
    </label>
    <WorkoutOverviewNotes
      :description="description"
      :coach-comments="null"
      :template-id="templateId"
      :template-name="selectedTemplate()?.name ?? null"
      :template-group="selectedTemplate()?.group ?? null"
      :templates="templates"
      :editing="editing"
      @update:description="description = $event"
      @update:template-id="templateId = $event"
    />
  </section>
</template>

<style scoped>
.playground {
  display: grid;
  gap: var(--numbers-16);
}

h2,
p {
  margin: 0;
}

h2 {
  font-size: var(--text-size-section-title);
}

p {
  color: var(--content-secondary);
}

.toggle {
  display: inline-flex;
  align-items: center;
  color: var(--content-secondary);
  font-size: var(--text-size-control);
  gap: var(--numbers-8);
}
</style>
