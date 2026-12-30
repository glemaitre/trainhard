<script setup lang="ts">
import { computed, ref } from "vue";
import PhysiologyCapacityCard from "../../components/PhysiologyCapacityCard.vue";
import RideWPrimeCard from "../../components/RideWPrimeCard.vue";
import { onSegmentedKeydown } from "../../composables/useSegmentedTabs";
import type { AthleteEditPayload, LabTest, LabTestCreatePayload } from "../../lib/api";
import type { TimeWindow } from "../../lib/timeWindow";
import { labTestFixtures, makePhysiologyFixture, rideWPrimeFixture } from "./physiologyFixtures";

const level = ref<1 | 2 | 3>(1);
const window = ref<TimeWindow>({ preset: "1y" });
const perKg = ref(false);
const lastAction = ref("Fixture-only actions");
const model = computed(() => makePhysiologyFixture(level.value));
const rideWPrime = computed(() => ({
  ...rideWPrimeFixture,
  calibration_level: level.value,
}));

function applyThresholds(payload: AthleteEditPayload) {
  lastAction.value = `Apply FTP ${payload.ftp_watts} W and MAP ${payload.map_watts} W`;
}

function createLabTest(payload: LabTestCreatePayload) {
  lastAction.value = `Create ${payload.test_type} with ${payload.stages.length} stages`;
}

function deleteLabTest(test: LabTest) {
  lastAction.value = `Delete lab test ${test.id}`;
}
</script>

<template>
  <section class="physiology-playground">
    <div class="fixture-bar">
      <div
        class="segmented"
        role="tablist"
        aria-label="Physiology fixture"
        @keydown="onSegmentedKeydown"
      >
        <button
          v-for="option in [1, 2, 3] as const"
          :id="`physiology-fixture-${option}`"
          :key="option"
          type="button"
          class="segmented-btn"
          :class="{ active: level === option }"
          role="tab"
          :tabindex="level === option ? 0 : -1"
          :aria-selected="level === option"
          @click="level = option"
        >
          Level {{ option }}
        </button>
      </div>
      <span class="fixture-note">Static fixtures · no API calls</span>
    </div>
    <PhysiologyCapacityCard
      :model="model"
      :lab-tests="labTestFixtures"
      :window="window"
      :per-kg="perKg"
      :weight-kg="72"
      @update:window="window = $event"
      @update:per-kg="perKg = $event"
      @apply-thresholds="applyThresholds"
      @create-lab-test="createLabTest"
      @delete-lab-test="deleteLabTest"
    />
    <RideWPrimeCard :data="rideWPrime" :per-kg="perKg" :weight-kg="72" />
    <p class="action-output" role="status">{{ lastAction }}</p>
  </section>
</template>

<style scoped>
.physiology-playground {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-16);
}

.fixture-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.segmented {
  display: inline-flex;
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
}

.segmented-btn {
  min-height: var(--numbers-32);
  padding: var(--numbers-4) var(--numbers-12);
  border: 0;
  border-left: var(--stroke-width-md) solid var(--border-primary);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
}

.segmented-btn:first-child {
  border-left: 0;
}

.segmented-btn.active {
  background: var(--background-brand-subtle);
  color: var(--content-brand-strong);
  font-weight: var(--font-weight-semibold);
}

.fixture-note,
.action-output {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.action-output {
  margin: 0;
}
</style>
