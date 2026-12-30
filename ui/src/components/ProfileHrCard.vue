<script setup lang="ts">
import { computed, ref } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import type { AthleteHrCurvePoint, HrZoneReference } from "../lib/api";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { resolveHrZones, type HrZoneAnchors } from "../lib/zones";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import HrZonesTable from "./HrZonesTable.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import ResizablePlot from "./ResizablePlot.vue";

type HrView = "curve" | "zones";

const props = defineProps<{
  hrZoneReference: HrZoneReference;
  anchors: HrZoneAnchors;
  hrCurveWindows: PowerCurveWindow[];
  hrCurveChartWindows: {
    id: string;
    label: string;
    colorToken: ThemeToken;
    points: AthleteHrCurvePoint[];
  }[];
  hrCurveLegendSeries: { color: string; range: { start: string; end: string } }[];
  hrCurveRideCounts: Record<string, number>;
  hrCurveHasChart: boolean;
  hrCurveLoading: boolean;
  hrCurveError: string | null;
  hrCurveLoadingIds?: string[];
}>();

const emit = defineEmits<{
  "update:hrCurveWindows": [PowerCurveWindow[]];
}>();

const view = ref<HrView>("curve");
const resolved = computed(() => resolveHrZones(props.hrZoneReference, props.anchors));
const hrCurvePlaceholder = computed<string | null>(() => {
  if (props.hrCurveHasChart) return null;
  if (props.hrCurveLoading) return "Loading heart-rate curve…";
  if (props.hrCurveError) return props.hrCurveError;
  return "No rides with heart-rate data in this window.";
});
const hrCurveWindowsModel = computed({
  get: () => props.hrCurveWindows,
  set: (next: PowerCurveWindow[]) => emit("update:hrCurveWindows", next),
});
const chartWindows = computed(() =>
  props.hrCurveChartWindows.map((window) => ({
    id: window.id,
    label: window.label,
    colorToken: window.colorToken,
    points: window.points.map((point) => ({
      duration_s: point.duration_s,
      max_power: point.max_hr,
      best_day: point.best_day,
    })),
  }))
);
</script>

<template>
  <div class="hr-analytics">
    <ExpandableCard title="Heart rate" icon="fa-solid fa-heart-pulse">
      <template #actions>
        <div class="header-actions">
          <div
            class="segmented"
            role="tablist"
            @keydown="onSegmentedKeydown"
            aria-label="Heart rate view"
          >
            <button
              id="hr-view-curve"
              type="button"
              class="segmented-btn"
              :class="{ active: view === 'curve' }"
              role="tab"
              :tabindex="view === 'curve' ? 0 : -1"
              :aria-selected="view === 'curve'"
              aria-controls="hr-panel-curve"
              @click="view = 'curve'"
            >
              Curve
            </button>
            <button
              id="hr-view-zones"
              type="button"
              class="segmented-btn"
              :class="{ active: view === 'zones' }"
              role="tab"
              :tabindex="view === 'zones' ? 0 : -1"
              :aria-selected="view === 'zones'"
              aria-controls="hr-panel-zones"
              @click="view = 'zones'"
            >
              Zones
            </button>
          </div>
        </div>
      </template>

      <div
        v-if="view === 'curve'"
        id="hr-panel-curve"
        class="curve-view"
        role="tabpanel"
        aria-labelledby="hr-view-curve"
      >
        <ResizablePlot storage-key="profile-hr-curve" label="Resize heart-rate curve height">
          <PowerCurveCompare
            :ride="null"
            :athlete="null"
            :windows="chartWindows"
            :heading="false"
            unit="bpm"
          >
            <template #selectors>
              <ChartLegendSelect title="Mean Max Heart Rate" :series="hrCurveLegendSeries">
                <PowerCurveWindows
                  v-model="hrCurveWindowsModel"
                  :ride-counts="hrCurveRideCounts"
                  :loading-ids="hrCurveLoadingIds ?? []"
                />
              </ChartLegendSelect>
            </template>
            <template v-if="hrCurvePlaceholder" #placeholder>
              <p
                class="state-line chart-placeholder"
                :class="{ error: hrCurveError }"
                :role="hrCurveError ? 'alert' : undefined"
              >
                {{ hrCurvePlaceholder }}
              </p>
            </template>
            <template v-else-if="hrCurveError" #notice>
              <p class="state-line chart-notice error" :title="hrCurveError" role="alert">
                {{ hrCurveError }}
              </p>
            </template>
          </PowerCurveCompare>
        </ResizablePlot>
      </div>

      <div v-else id="hr-panel-zones" role="tabpanel" aria-labelledby="hr-view-zones">
        <HrZonesTable
          v-if="resolved"
          :reference="resolved.reference"
          :anchors="anchors"
          :show-summary="false"
        />
        <p v-else class="state-line">No heart-rate thresholds configured.</p>
      </div>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.hr-analytics {
  min-width: 0;

  .header-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--numbers-8) var(--numbers-12);
  }

  .curve-view {
    min-height: 0;
  }

  .state-line {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .state-line.error {
    color: var(--content-negative);
  }
}
</style>
