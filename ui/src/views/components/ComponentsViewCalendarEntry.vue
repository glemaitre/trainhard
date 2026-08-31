<script setup lang="ts">
import { computed, ref } from "vue";
import DrawerToolbar from "../../components/DrawerToolbar.vue";
import CalendarEntry from "../../components/CalendarEntry.vue";
import SideDrawer from "../../components/SideDrawer.vue";

const removed = ref<string[]>([]);
const duplicated = ref<string[]>([]);

const busyDay = [
  {
    kind: "matched" as const,
    label: "Sweet spot 2x20",
    distanceM: 52000,
    durationH: 1.75,
    tss: 92,
    plannedTss: 80,
  },
  {
    kind: "planned" as const,
    label: "Endurance 2h",
    distanceM: 60000,
    durationH: 2,
    tss: 80,
  },
  {
    kind: "planned" as const,
    label: "Threshold over-unders",
    distanceM: 40000,
    durationH: 1.5,
    tss: 95,
  },
  { kind: "actual" as const, label: "Commute", distanceM: 12000, durationH: 0.6, tss: 28 },
];

const drawerIndex = ref<number | null>(null);
const copied = ref(false);
const drawerEntry = computed(() => (drawerIndex.value == null ? null : busyDay[drawerIndex.value]));

function openDrawer(index: number) {
  drawerIndex.value = index;
  copied.value = false;
}

function moveDrawer(offset: number) {
  if (drawerIndex.value == null) return;
  drawerIndex.value = Math.min(busyDay.length - 1, Math.max(0, drawerIndex.value + offset));
  copied.value = false;
}
</script>

<template>
  <section class="playground">
    <h2>Kinds</h2>
    <div class="day">
      <CalendarEntry
        kind="planned"
        label="Endurance 2h"
        group="endurance"
        :distance-m="60000"
        :duration-h="2"
        :tss="80"
        @open="openDrawer(1)"
        @duplicate="duplicated.push('Endurance 2h')"
        @remove="removed.push('Endurance 2h')"
      />
      <CalendarEntry
        kind="matched"
        label="Sweet spot 2x20"
        group="endurance"
        :distance-m="52000"
        :duration-h="1.75"
        :tss="92"
        @open="openDrawer(0)"
        @duplicate="duplicated.push('Sweet spot 2x20')"
        @remove="removed.push('Sweet spot 2x20')"
      />
      <CalendarEntry
        kind="actual"
        label="Commute"
        :distance-m="12000"
        :duration-h="0.6"
        :tss="28"
        @open="openDrawer(3)"
        @duplicate="duplicated.push('Commute')"
        @remove="removed.push('Commute')"
      />
    </div>
    <p v-if="removed.length">Removed: {{ removed.join(", ") }}</p>
    <p v-if="duplicated.length">Duplicated: {{ duplicated.join(", ") }}</p>

    <h2>Long labels in a narrow day</h2>
    <div class="day narrow">
      <CalendarEntry
        kind="planned"
        label="Over-unders 4x8min at 105 percent of threshold"
        :distance-m="38000"
        :duration-h="1.4"
        :tss="110"
        @open="openDrawer(2)"
      />
      <CalendarEntry
        kind="matched"
        label="Long endurance ride with tempo finish"
        :distance-m="95000"
        :duration-h="3.5"
        :tss="140"
        @open="openDrawer(0)"
      />
    </div>

    <h2>A full day cell</h2>
    <div class="cell">
      <span class="cell-day">Sep 1</span>
      <div class="day">
        <CalendarEntry
          v-for="entry in busyDay"
          :key="entry.label"
          :kind="entry.kind"
          :label="entry.label"
          :distance-m="entry.distanceM"
          :duration-h="entry.durationH"
          :tss="entry.tss"
          :planned-tss="entry.plannedTss"
          @open="openDrawer(busyDay.indexOf(entry))"
          @duplicate="duplicated.push(entry.label)"
          @remove="removed.push(entry.label)"
        />
      </div>
    </div>

    <SideDrawer
      :open="drawerEntry != null"
      :aria-label="drawerEntry ? `${drawerEntry.label} fixture details` : 'Fixture details'"
      @close="drawerIndex = null"
    >
      <template #toolbar>
        <DrawerToolbar
          :has-previous="drawerIndex != null && drawerIndex > 0"
          :has-next="drawerIndex != null && drawerIndex < busyDay.length - 1"
          show-expand
          show-copy
          :copied="copied"
          previous-label="Previous activity"
          next-label="Next activity"
          @close="drawerIndex = null"
          @expand="drawerIndex = null"
          @previous="moveDrawer(-1)"
          @next="moveDrawer(1)"
          @copy="copied = true"
        />
      </template>
      <template #title>
        <strong>{{ drawerEntry?.label }}</strong>
      </template>
      <div v-if="drawerEntry" class="fixture-detail">
        <h2>{{ drawerEntry.label }}</h2>
        <p>
          {{ drawerEntry.kind === "actual" ? "Completed activity" : "Planned session" }}
        </p>
        <div class="fixture-stats">
          <span><i class="fa-solid fa-route" /> {{ drawerEntry.distanceM / 1000 }} km</span>
          <span><i class="fa-solid fa-clock" /> {{ drawerEntry.durationH }} h</span>
          <span><i class="fa-solid fa-bolt" /> {{ drawerEntry.tss }} TSS</span>
        </div>
      </div>
    </SideDrawer>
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

p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}

.day {
  display: flex;
  max-width: 20rem;
  flex-direction: column;
  gap: var(--numbers-1);
}

.day.narrow {
  max-width: 11rem;
}

/* Mirrors a ForecastingCalendar day so spacing can be judged in context. */
.cell {
  display: flex;
  width: 11rem;
  height: 250px;
  flex-direction: column;
  padding: var(--numbers-6) var(--numbers-8);
  border: var(--stroke-width-md) solid var(--border-primary);
  background: var(--background-primary);
  gap: var(--numbers-4);
}

.cell .day {
  max-width: none;
  min-height: 0;
  overflow-y: auto;
}

.cell-day {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.fixture-detail {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.fixture-detail h2,
.fixture-detail p {
  margin: 0;
}

.fixture-stats {
  display: flex;
  flex-wrap: wrap;
  color: var(--content-secondary);
  gap: var(--numbers-16);
}
</style>
