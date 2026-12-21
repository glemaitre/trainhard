<script setup lang="ts">
import { ref } from "vue";
import ExpandableCard from "../../components/ExpandableCard.vue";
import LapAnalysisBar, { type LapSource } from "../../components/LapAnalysisBar.vue";

const source = ref<LapSource>("detected");
const selectedIndex = ref<number | null>(null);
const xs = [0, 30, 60, 90, 120];
const ys = [180, 240, 200, 260, 190];
const deviceLaps = [
  { start: 0, end: 60, group: 0, normalizedPower: 205 },
  { start: 60, end: 120, group: 1, normalizedPower: 230 },
];
// Warmup, then 2x(effort, recovery): each repeat keeps its step colour.
const detectedLaps = [
  { start: 0, end: 20, group: 0, normalizedPower: 180 },
  { start: 20, end: 50, group: 1, normalizedPower: 280 },
  { start: 50, end: 80, group: 2, normalizedPower: 160 },
  { start: 80, end: 100, group: 1, normalizedPower: 285 },
  { start: 100, end: 115, group: 2, normalizedPower: 165 },
  { start: 115, end: 120, group: null, normalizedPower: 120 },
];

function onSource(next: LapSource) {
  source.value = next;
  selectedIndex.value = null;
}

function onExpanded(open: boolean) {
  if (!open) selectedIndex.value = null;
}
</script>

<template>
  <section class="playground">
    <h2>Lap analysis</h2>
    <ExpandableCard title="Power" icon="fa-solid fa-bolt" @expanded="onExpanded">
      <p>The ride curve stays the card body. See more opens the Analysis pane.</p>
      <template #expandableContent>
        <section class="card-section">
          <LapAnalysisBar
            :source="source"
            :selected-index="selectedIndex"
            :device-laps="deviceLaps"
            :detected-laps="detectedLaps"
            :total-duration="120"
            :xs="xs"
            :ys="ys"
            unit="W"
            metric="Power"
            show-normalized-power
            :full-normalized-power="220"
            @update:source="onSource"
            @update:selected-index="selectedIndex = $event"
          />
        </section>
      </template>
    </ExpandableCard>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-16);
}

h2 {
  margin: var(--numbers-12) 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.card-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}
</style>
