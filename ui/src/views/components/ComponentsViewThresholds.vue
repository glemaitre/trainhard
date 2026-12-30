<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import ProfileHrThresholdsCard from "../../components/ProfileHrThresholdsCard.vue";
import ProfilePowerThresholdsCard from "../../components/ProfilePowerThresholdsCard.vue";
import type {
  AthleteEditPayload,
  HrZoneReference,
  PowerZoneReference,
  ThresholdEvent,
  ThresholdHistoryPage,
  ThresholdMetric,
} from "../../lib/api";
import type { TimeWindow } from "../../lib/timeWindow";
import type { HrZoneAnchors, PowerZoneAnchors } from "../../lib/zones";

const powerReference = ref<PowerZoneReference>("lactate");
const hrReference = ref<HrZoneReference>("coggan");
const perKg = ref(false);
const powerAnchors = reactive<PowerZoneAnchors>({
  ftp: 250,
  map: 320,
  lt1: 200,
  lt2: 280,
  vt1: null,
  vt2: null,
});
const hrAnchors = reactive<HrZoneAnchors>({
  hrMax: 190,
  lthr: 170,
  lt1Hr: 150,
  lt2Hr: 180,
  vt1Hr: null,
  vt2Hr: null,
});
const estimateWindow = ref<TimeWindow>({ preset: "3m" });
const powerHistoryWindow = ref<TimeWindow>({
  preset: "custom",
  start: "2026-01-01",
  end: "2026-12-31",
});
const hrHistoryWindow = ref<TimeWindow>({
  preset: "custom",
  start: "2026-01-01",
  end: "2026-12-31",
});
const events = ref<ThresholdEvent[]>([
  fixture(1, "ftp", 240, "2026-01-01"),
  fixture(2, "ftp", 250, "2026-06-01"),
  fixture(3, "map", 320, "2026-06-01"),
  fixture(4, "lt1_watts", 200, "2026-01-01"),
  fixture(5, "lt1_watts", 210, "2026-06-01"),
  fixture(6, "lt2_watts", 280, "2026-06-01"),
  fixture(7, "hr_max", 190, "2026-01-01"),
  fixture(8, "lthr", 170, "2026-06-01"),
  fixture(9, "lt1_hr", 150, "2026-06-01"),
  fixture(10, "lt2_hr", 180, "2026-06-01"),
]);
const pages = reactive<Partial<Record<ThresholdMetric, number>>>({});
const lastPowerSave = ref<AthleteEditPayload | null>(null);
const lastHrSave = ref<AthleteEditPayload | null>(null);
const hrDistributionSeconds = Array.from({ length: 241 }, (_, bpm) =>
  bpm >= 120 && bpm <= 190 ? Math.max(0, 60 - Math.abs(bpm - 155)) : 0
);

const eventsByMetric = computed(() => {
  const result: Partial<Record<ThresholdMetric, ThresholdEvent[]>> = {};
  for (const event of events.value) {
    const metricEvents = result[event.metric] ?? [];
    metricEvents.push(event);
    result[event.metric] = metricEvents;
  }
  return result;
});
const history = computed<Partial<Record<ThresholdMetric, ThresholdHistoryPage>>>(() => {
  const result: Partial<Record<ThresholdMetric, ThresholdHistoryPage>> = {};
  for (const [metric, metricEvents] of Object.entries(eventsByMetric.value)) {
    const key = metric as ThresholdMetric;
    const page = pages[key] ?? 1;
    const pageSize = 10;
    const sorted = [...(metricEvents ?? [])].sort((a, b) =>
      b.effective_on.localeCompare(a.effective_on)
    );
    result[key] = {
      items: sorted.slice((page - 1) * pageSize, page * pageSize),
      total: sorted.length,
      page,
      page_size: pageSize,
    };
  }
  return result;
});
const lastPowerLabel = computed(() => JSON.stringify(lastPowerSave.value, null, 2));
const lastHrLabel = computed(() => JSON.stringify(lastHrSave.value, null, 2));

function fixture(id: number, metric: ThresholdMetric, value: number, day: string): ThresholdEvent {
  return {
    id,
    athlete_id: "playground",
    metric,
    value,
    source: "manual",
    effective_on: day,
    created_at: `${day}T10:00:00Z`,
    updated_at: `${day}T10:00:00Z`,
  };
}

function setHistoryPage(metric: ThresholdMetric, page: number) {
  pages[metric] = page;
}

function deleteHistory(event: ThresholdEvent) {
  events.value = events.value.filter((item) => item.id !== event.id);
}

function savePower(payload: AthleteEditPayload) {
  lastPowerSave.value = payload;
  if (payload.ftp_watts !== undefined) powerAnchors.ftp = payload.ftp_watts;
  if (payload.map_watts !== undefined) powerAnchors.map = payload.map_watts;
  if (payload.lt1_watts !== undefined) powerAnchors.lt1 = payload.lt1_watts;
  if (payload.lt2_watts !== undefined) powerAnchors.lt2 = payload.lt2_watts;
  if (payload.vt1_watts !== undefined) powerAnchors.vt1 = payload.vt1_watts;
  if (payload.vt2_watts !== undefined) powerAnchors.vt2 = payload.vt2_watts;
}

function saveHr(payload: AthleteEditPayload) {
  lastHrSave.value = payload;
  if (payload.hr_max_bpm !== undefined) hrAnchors.hrMax = payload.hr_max_bpm;
  if (payload.lthr_bpm !== undefined) hrAnchors.lthr = payload.lthr_bpm;
  if (payload.lt1_hr_bpm !== undefined) hrAnchors.lt1Hr = payload.lt1_hr_bpm;
  if (payload.lt2_hr_bpm !== undefined) hrAnchors.lt2Hr = payload.lt2_hr_bpm;
  if (payload.vt1_hr_bpm !== undefined) hrAnchors.vt1Hr = payload.vt1_hr_bpm;
  if (payload.vt2_hr_bpm !== undefined) hrAnchors.vt2Hr = payload.vt2_hr_bpm;
}
</script>

<template>
  <section class="playground">
    <h2>Threshold cards</h2>
    <p>Fixture-only state. Convention changes, editors, charts, and saves stay in this page.</p>
    <div class="cards">
      <div>
        <ProfilePowerThresholdsCard
          v-model:power-zone-reference="powerReference"
          v-model:per-kg="perKg"
          v-model:estimate-window="estimateWindow"
          v-model:history-window="powerHistoryWindow"
          :anchors="powerAnchors"
          :weight-kg="72.4"
          :events="eventsByMetric"
          :history="history"
          @save="savePower"
          @history-page="setHistoryPage"
          @delete-history="deleteHistory"
        />
        <pre v-if="lastPowerSave" class="payload">{{ lastPowerLabel }}</pre>
      </div>
      <div>
        <ProfileHrThresholdsCard
          v-model:hr-zone-reference="hrReference"
          v-model:estimate-window="estimateWindow"
          v-model:history-window="hrHistoryWindow"
          :anchors="hrAnchors"
          :observed-hr-max="188"
          observed-best-day="2026-05-20"
          :hr-distribution-seconds="hrDistributionSeconds"
          :events="eventsByMetric"
          :history="history"
          @save="saveHr"
          @history-page="setHistoryPage"
          @delete-history="deleteHistory"
        />
        <pre v-if="lastHrSave" class="payload">{{ lastHrLabel }}</pre>
      </div>
    </div>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h2,
  p {
    margin: 0;
  }

  .cards {
    display: grid;
    align-items: start;
    gap: var(--numbers-16);
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .payload {
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    overflow-x: auto;
  }

  @media (width <= 1200px) {
    .cards {
      grid-template-columns: 1fr;
    }
  }
}
</style>
