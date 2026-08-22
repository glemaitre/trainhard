<script setup lang="ts">
import { computed, ref } from "vue";
import AthleteBreadcrumb from "../../components/AthleteBreadcrumb.vue";
import BreadcrumbSelect from "../../components/BreadcrumbSelect.vue";
import type {
  BreadcrumbSelect as BreadcrumbSelectModel,
  BreadcrumbSelectOption,
} from "../../composables/useBreadcrumb";
import type { Athlete } from "../../lib/api";

const athletes: Athlete[] = [
  {
    athlete_id: "athlete-1",
    tp_athlete_id: null,
    first_name: "Zoe",
    last_name: "Young",
    email: null,
    workout_count: 4,
  },
  {
    athlete_id: "athlete-2",
    tp_athlete_id: null,
    first_name: "Alex",
    last_name: "Anders",
    email: null,
    workout_count: 2,
  },
  {
    athlete_id: "athlete-3",
    tp_athlete_id: null,
    first_name: "Bea",
    last_name: "Brown",
    email: null,
    workout_count: 8,
  },
];

const tabOptions: BreadcrumbSelectOption[] = [
  { key: "overview", label: "Overview", icon: "fa-solid fa-circle-info" },
  { key: "analysis", label: "Analysis", icon: "fa-solid fa-chart-line" },
  { key: "laps", label: "Laps", icon: "fa-solid fa-flag-checkered", disabled: true },
];

const blockOptions: BreadcrumbSelectOption[] = [
  { key: "power-curve", label: "Power curve", icon: "fa-solid fa-bolt" },
  { key: "heart-rate", label: "Heart rate", icon: "fa-solid fa-heart-pulse" },
];

const activeTab = ref("analysis");
const activeBlock = ref("power-curve");

const tab = computed<BreadcrumbSelectModel>(() => {
  const current = tabOptions.find((option) => option.key === activeTab.value) ?? tabOptions[0];
  return {
    activeKey: current.key,
    label: current.label,
    options: tabOptions,
    select: (key: string) => {
      const next = tabOptions.find((option) => option.key === key);
      if (!next || next.disabled) return;
      activeTab.value = key;
      if (key !== "analysis") activeBlock.value = "power-curve";
    },
  };
});

const block = computed<BreadcrumbSelectModel>(() => {
  const current =
    blockOptions.find((option) => option.key === activeBlock.value) ?? blockOptions[0];
  return {
    activeKey: current.key,
    label: current.label,
    options: blockOptions,
    select: (key: string) => {
      activeBlock.value = key;
    },
  };
});
</script>

<template>
  <section class="playground">
    <h2>Athlete trail with tab and panel selectors</h2>
    <div class="bar">
      <AthleteBreadcrumb
        :athlete="{
          athleteId: 'athlete-1',
          label: 'Zoe Young',
          to: '/athletes/athlete-1',
        }"
        current="Morning Ride"
        :tab="tab"
        :block="block"
        :athletes="athletes"
        :loading="false"
        :error="null"
      />
    </div>

    <h2>Standalone selector with a disabled option</h2>
    <BreadcrumbSelect :select="tab" label="Section" />
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  padding: 1.5rem 0 2.5rem;
  color: var(--content-primary);
  gap: 1rem;
}

h2 {
  margin: 0.75rem 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.bar {
  display: flex;
  width: 100%;
  min-width: 0;
  padding: 0.5rem 0.75rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
}
</style>
