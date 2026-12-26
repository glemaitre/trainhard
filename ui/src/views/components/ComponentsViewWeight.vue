<script setup lang="ts">
import { computed, ref } from "vue";
import ProfileWeightCard from "../../components/ProfileWeightCard.vue";
import type { ThresholdEvent } from "../../lib/api";
import type { TimeWindow } from "../../lib/timeWindow";

const storedWeight = ref<number | null>(72.4);
const window = ref<TimeWindow>({
  preset: "custom",
  start: "2026-01-01",
  end: "2026-12-31",
});
const events = ref<ThresholdEvent[]>([
  {
    id: 1,
    athlete_id: "playground",
    metric: "weight_kg",
    value: 73.1,
    source: "manual",
    effective_on: "2026-01-15",
    created_at: "2026-01-15T10:00:00Z",
    updated_at: "2026-01-15T10:00:00Z",
  },
  {
    id: 2,
    athlete_id: "playground",
    metric: "weight_kg",
    value: 72.4,
    source: "manual",
    effective_on: "2026-06-15",
    created_at: "2026-06-15T10:00:00Z",
    updated_at: "2026-06-15T10:00:00Z",
  },
]);
const page = ref(1);
const pageSize = 10;
const history = computed(() => ({
  items: events.value
    .slice()
    .sort((a, b) => b.effective_on.localeCompare(a.effective_on))
    .slice((page.value - 1) * pageSize, page.value * pageSize),
  total: events.value.length,
  page: page.value,
  page_size: pageSize,
}));

function save(body: { weight_kg: number; threshold_effective_on: string }) {
  storedWeight.value = body.weight_kg;
  const existing = events.value.find((event) => event.effective_on === body.threshold_effective_on);
  if (existing) {
    existing.value = body.weight_kg;
    return;
  }
  events.value.push({
    id: Math.max(0, ...events.value.map((event) => event.id)) + 1,
    athlete_id: "playground",
    metric: "weight_kg",
    value: body.weight_kg,
    source: "manual",
    effective_on: body.threshold_effective_on,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  });
}

function deleteHistory(event: ThresholdEvent) {
  events.value = events.value.filter((item) => item.id !== event.id);
  storedWeight.value =
    events.value.slice().sort((a, b) => b.effective_on.localeCompare(a.effective_on))[0]?.value ??
    null;
}
</script>

<template>
  <section class="playground">
    <h2>Weight</h2>
    <ProfileWeightCard
      :stored-weight="storedWeight"
      v-model:window="window"
      :events="events"
      :history="history"
      @save="save"
      @history-page="page = $event"
      @delete-history="deleteHistory"
    />
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

h2 {
  margin: 0;
}
</style>
