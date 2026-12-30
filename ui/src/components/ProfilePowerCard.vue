<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import type { AthleteDurability, AthletePowerCurvePoint, PowerZoneReference } from "../lib/api";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { hasPositiveWeight } from "../lib/format";
import type { TimeWindow } from "../lib/timeWindow";
import { resolvePowerZones, type PowerZoneAnchors, type PowerZoneDisplay } from "../lib/zones";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import PowerDurability from "./PowerDurability.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import ResizablePlot from "./ResizablePlot.vue";
import ZonesTable from "./ZonesTable.vue";

type PowerView = "curve" | "durability" | "zones";

const props = defineProps<{
  powerZoneReference: PowerZoneReference;
  anchors: PowerZoneAnchors;
  perKg: boolean;
  weightKg: number | null;
  powerCurveWindows: PowerCurveWindow[];
  powerCurveChartWindows: {
    id: string;
    label: string;
    colorToken: ThemeToken;
    points: AthletePowerCurvePoint[];
  }[];
  powerCurveLegendSeries: {
    color: string;
    range: { start: string; end: string };
    chip?: string;
  }[];
  powerCurveRideCounts: Record<string, number>;
  powerCurveMaxWorks?: Record<string, number>;
  powerCurveEffortMax?: number | null;
  powerCurveHasChart: boolean;
  powerCurveLoading: boolean;
  powerCurveError: string | null;
  powerCurveLoadingIds?: string[];
  durabilityData: AthleteDurability | null;
  durabilityWindow: TimeWindow;
  durabilityLoading: boolean;
  durabilityError: string | null;
}>();

const emit = defineEmits<{
  "view-change": [view: PowerView];
  "update:perKg": [boolean];
  "update:durabilityWindow": [TimeWindow];
  "update:powerCurveWindows": [PowerCurveWindow[]];
}>();

const view = ref<PowerView>("curve");
watch(view, (next) => emit("view-change", next));

const resolved = computed(() => resolvePowerZones(props.powerZoneReference, props.anchors));
const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const curveZoneDisplay = computed<PowerZoneDisplay>(() => resolved.value?.reference ?? "none");
const powerCurveWindowsModel = computed({
  get: () => props.powerCurveWindows,
  set: (next: PowerCurveWindow[]) => emit("update:powerCurveWindows", next),
});
const powerCurvePlaceholder = computed<string | null>(() => {
  if (props.powerCurveHasChart) return null;
  if (props.powerCurveLoading) return "Loading power curve…";
  if (props.powerCurveError) return props.powerCurveError;
  return "No rides with power data in this window.";
});
</script>

<template>
  <div class="power-analytics">
    <ExpandableCard title="Power" icon="fa-solid fa-bolt">
      <template #actions>
        <div class="header-actions">
          <PowerUnitToggle
            :per-kg="displayPerKg"
            :weight-kg="weightKg"
            @update:per-kg="emit('update:perKg', $event)"
          />
          <div
            class="segmented"
            role="tablist"
            @keydown="onSegmentedKeydown"
            aria-label="Power view"
          >
            <button
              id="power-view-curve"
              type="button"
              class="segmented-btn"
              :class="{ active: view === 'curve' }"
              role="tab"
              :tabindex="view === 'curve' ? 0 : -1"
              :aria-selected="view === 'curve'"
              aria-controls="power-panel-curve"
              @click="view = 'curve'"
            >
              Curve
            </button>
            <button
              id="power-view-durability"
              type="button"
              class="segmented-btn"
              :class="{ active: view === 'durability' }"
              role="tab"
              :tabindex="view === 'durability' ? 0 : -1"
              :aria-selected="view === 'durability'"
              aria-controls="power-panel-durability"
              @click="view = 'durability'"
            >
              Durability
            </button>
            <button
              id="power-view-zones"
              type="button"
              class="segmented-btn"
              :class="{ active: view === 'zones' }"
              role="tab"
              :tabindex="view === 'zones' ? 0 : -1"
              :aria-selected="view === 'zones'"
              aria-controls="power-panel-zones"
              @click="view = 'zones'"
            >
              Zones
            </button>
          </div>
        </div>
      </template>

      <div
        v-if="view === 'curve'"
        id="power-panel-curve"
        class="curve-view"
        role="tabpanel"
        aria-labelledby="power-view-curve"
      >
        <ResizablePlot storage-key="profile-power-curve" label="Resize power curve height">
          <PowerCurveCompare
            :ride="null"
            :athlete="null"
            :windows="powerCurveChartWindows"
            :heading="false"
            :unit="displayPerKg ? 'W/kg' : 'W'"
            :anchors="anchors"
            :weight-kg="weightKg"
            :default-zone-reference="resolved?.reference ?? null"
            :zone-display="curveZoneDisplay"
          >
            <template #selectors>
              <ChartLegendSelect title="Mean Max Power" :series="powerCurveLegendSeries">
                <PowerCurveWindows
                  v-model="powerCurveWindowsModel"
                  :ride-counts="powerCurveRideCounts"
                  :max-works="powerCurveMaxWorks ?? {}"
                  :effort-max-work="powerCurveEffortMax ?? null"
                  :per-kg="displayPerKg"
                  :weight-kg="weightKg"
                  :loading-ids="powerCurveLoadingIds ?? []"
                />
              </ChartLegendSelect>
            </template>
            <template v-if="powerCurvePlaceholder" #placeholder>
              <p
                class="state-line chart-placeholder"
                :class="{ error: powerCurveError }"
                :role="powerCurveError ? 'alert' : undefined"
              >
                {{ powerCurvePlaceholder }}
              </p>
            </template>
            <template v-else-if="powerCurveError" #notice>
              <p class="state-line chart-notice error" :title="powerCurveError" role="alert">
                {{ powerCurveError }}
              </p>
            </template>
          </PowerCurveCompare>
        </ResizablePlot>
      </div>

      <div
        v-else-if="view === 'durability'"
        id="power-panel-durability"
        class="durability-view"
        role="tabpanel"
        aria-labelledby="power-view-durability"
      >
        <PowerDurability
          :data="durabilityData"
          :window="durabilityWindow"
          :per-kg="displayPerKg"
          :loading="durabilityLoading"
          :error="durabilityError"
          @update:window="emit('update:durabilityWindow', $event)"
        />
      </div>

      <div v-else id="power-panel-zones" role="tabpanel" aria-labelledby="power-view-zones">
        <ZonesTable
          v-if="resolved"
          :reference="resolved.reference"
          :anchors="anchors"
          :show-summary="false"
          :per-kg="displayPerKg"
          :weight-kg="weightKg"
        />
        <p v-else class="state-line">No power thresholds configured.</p>
      </div>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.power-analytics {
  min-width: 0;

  .header-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--numbers-8) var(--numbers-12);
  }

  .curve-view,
  .durability-view {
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
