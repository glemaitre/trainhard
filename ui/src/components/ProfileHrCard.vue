<script setup lang="ts">
import { computed, ref } from "vue";
import type { AthleteHrCurvePoint, HrSource, ThresholdEvent } from "../lib/api";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { formatIsoDay, timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import HrZoneDistribution from "./HrZoneDistribution.vue";
import HrZonesTable from "./HrZonesTable.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import ResizablePlot from "./ResizablePlot.vue";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

type HrView = "curve" | "zones";

const UNSET_HINT =
  "HRmax is not set. Open See more, pick a time of interest, then save the observed max.";
const UNSAVED_HINT = "This HRmax differs from the saved value. Save to update the badge and zones.";
const TODAY = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000)
  .toISOString()
  .slice(0, 10);

const props = defineProps<{
  storedHrMax: number | null;
  storedHrSource: HrSource | null;
  thresholdsUpdatedAt: string | null;
  observedHrMax: number | null;
  observedBestDay: string | null;
  observedLoading: boolean;
  observedError: string | null;
  estimateWindow: TimeWindow;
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
  hrDistributionSeconds: number[];
  hrDistributionLoading: boolean;
  hrDistributionError: string | null;
  saving?: boolean;
  history?: ThresholdEvent[];
  historyTotal?: number;
  historyPage?: number;
  historyPageSize?: number;
  historyLoading?: boolean;
  historyError?: string | null;
  deletingHistoryId?: number | null;
}>();

const emit = defineEmits<{
  expanded: [boolean];
  "update:estimateWindow": [TimeWindow];
  "update:hrCurveWindows": [PowerCurveWindow[]];
  save: [
    {
      hr_max_bpm: number | null;
      hr_source: HrSource | null;
      threshold_effective_on: string;
    },
  ];
  "history-page": [number];
  "delete-history": [ThresholdEvent];
}>();

const card = ref<InstanceType<typeof ExpandableCard> | null>(null);

defineExpose({ expand: () => card.value?.expand() });

const view = ref<HrView>("curve");
const effectiveOn = ref(TODAY);

const estimateWindowModel = computed({
  get: () => props.estimateWindow,
  set: (next: TimeWindow) => emit("update:estimateWindow", next),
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

function persistedSource(): HrSource {
  const preset = props.estimateWindow.preset;
  if (preset === "3m") return "window_3m";
  if (preset === "6m") return "window_6m";
  if (preset === "1y") return "window_1y";
  return "observed";
}

const draftHrMax = computed<number | null>(() => props.observedHrMax);

const hrChanged = computed(
  () =>
    Math.round(draftHrMax.value ?? 0) !== Math.round(props.storedHrMax ?? 0) ||
    persistedSource() !== props.storedHrSource
);

const savedOn = computed(() => {
  if (!props.thresholdsUpdatedAt) return null;
  const date = new Date(props.thresholdsUpdatedAt);
  return Number.isNaN(date.getTime())
    ? null
    : date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
});

const hrStatus = computed<"unsaved" | "never" | "set" | "saved">(() => {
  if (hrChanged.value) return "unsaved";
  if (props.storedHrMax == null) return "never";
  return savedOn.value ? "set" : "saved";
});

function save() {
  emit("save", {
    hr_max_bpm: draftHrMax.value,
    hr_source: persistedSource(),
    threshold_effective_on: effectiveOn.value,
  });
}
</script>

<template>
  <ExpandableCard
    ref="card"
    title="Heart rate"
    icon="fa-solid fa-heart-pulse"
    @expanded="emit('expanded', $event)"
  >
    <template #actions>
      <div class="header-actions">
        <div class="pills" aria-label="Saved heart-rate threshold">
          <span class="pill" :class="{ ghost: storedHrMax == null }">
            <i
              v-if="storedHrMax == null"
              class="fa-solid fa-triangle-exclamation warn"
              role="img"
              :title="UNSET_HINT"
              :aria-label="UNSET_HINT"
            />
            HRmax {{ storedHrMax != null ? `${Math.round(storedHrMax)} bpm` : "not set" }}
          </span>
        </div>
        <div class="segmented" role="tablist" aria-label="Heart rate view">
          <button
            id="hr-view-curve"
            type="button"
            class="segmented-btn"
            :class="{ active: view === 'curve' }"
            role="tab"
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
      <div v-if="!hrCurveHasChart" class="curve-toolbar">
        <ChartLegendSelect title="Mean Max Heart Rate" :series="hrCurveLegendSeries" scrollable>
          <template #default>
            <PowerCurveWindows v-model="hrCurveWindowsModel" :ride-counts="hrCurveRideCounts" />
          </template>
        </ChartLegendSelect>
      </div>
      <p v-if="hrCurveLoading" class="state-line">Loading heart-rate curve…</p>
      <p v-else-if="hrCurveError" class="state-line error">{{ hrCurveError }}</p>
      <ResizablePlot
        v-else-if="hrCurveHasChart"
        storage-key="profile-hr-curve"
        label="Resize heart-rate curve height"
      >
        <PowerCurveCompare
          :ride="null"
          :athlete="null"
          :windows="chartWindows"
          :heading="false"
          unit="bpm"
        >
          <template #selectors>
            <ChartLegendSelect title="Mean Max Heart Rate" :series="hrCurveLegendSeries" scrollable>
              <template #default>
                <PowerCurveWindows v-model="hrCurveWindowsModel" :ride-counts="hrCurveRideCounts" />
              </template>
            </ChartLegendSelect>
          </template>
        </PowerCurveCompare>
      </ResizablePlot>
      <p v-else class="state-line">No rides with heart-rate data in this window.</p>
    </div>

    <div v-else id="hr-panel-zones" role="tabpanel" aria-labelledby="hr-view-zones">
      <HrZonesTable v-if="storedHrMax != null" :hr-max="storedHrMax" :show-summary="false" />
      <p v-else class="state-line">{{ UNSET_HINT }}</p>
    </div>

    <template #expandableContent>
      <section
        id="block-hr-max"
        class="thresholds"
        data-block-key="hr-max"
        aria-labelledby="hr-threshold-title"
      >
        <div class="section-heading">
          <h2 id="hr-threshold-title">Set HRmax</h2>
          <div class="legend-frame" data-dropdown-anchor>
            <ChartLegendSelect
              title="Time of interest"
              :range="timeWindowRangeLabels(estimateWindow)"
            >
              <template #default="{ close }">
                <TimeWindowSelect v-model="estimateWindowModel" @done="close" />
              </template>
            </ChartLegendSelect>
          </div>
        </div>
        <p v-if="observedError" class="state-line error">{{ observedError }}</p>
        <div class="sources">
          <HrZoneDistribution
            :seconds-per-bpm="hrDistributionSeconds"
            :hr-max="draftHrMax ?? storedHrMax"
            :loading="hrDistributionLoading"
            :error="hrDistributionError"
          />
          <div class="anchor">
            <div class="threshold" :class="{ changed: hrChanged }">
              <div class="threshold-main">
                <div class="threshold-head">
                  <span class="threshold-label">HRmax</span>
                  <span v-if="hrChanged" class="threshold-flag">New</span>
                </div>
                <div class="threshold-value" :class="{ muted: draftHrMax == null }">
                  <template v-if="draftHrMax != null">
                    {{ Math.round(draftHrMax) }}<span class="threshold-unit">bpm</span>
                  </template>
                  <template v-else>—</template>
                </div>
                <p class="threshold-meta">
                  <template v-if="observedLoading">Loading observed max…</template>
                  <template v-else-if="observedHrMax == null">
                    No observed max in this window
                  </template>
                  <template v-else-if="observedBestDay">
                    Observed on
                    <span class="threshold-date">{{ formatIsoDay(observedBestDay) }}</span>
                  </template>
                  <template v-else>Observed max</template>
                  <template v-if="!observedLoading">
                    <span> - </span>
                    <template v-if="hrStatus === 'unsaved'">Not saved yet</template>
                    <template v-else-if="hrStatus === 'never'">Never set</template>
                    <template v-else-if="hrStatus === 'set'">
                      Set on <span class="threshold-date">{{ savedOn }}</span>
                    </template>
                    <template v-else>Saved</template>
                  </template>
                </p>
              </div>
            </div>
            <div class="save-row">
              <label class="effective-date">
                <span>Effective from</span>
                <input
                  v-model="effectiveOn"
                  type="date"
                  :max="TODAY"
                  required
                  aria-label="HRmax effective date"
                />
              </label>
              <button
                type="button"
                class="save"
                :disabled="saving || !hrChanged || draftHrMax == null || !effectiveOn"
                :title="hrChanged ? UNSAVED_HINT : undefined"
                @click="save"
              >
                <i
                  v-if="hrChanged"
                  class="fa-solid fa-triangle-exclamation warn"
                  aria-hidden="true"
                />
                <span>{{ saving ? "Saving…" : "Save" }}</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      <section
        id="block-heart-rate-history"
        class="history"
        data-block-key="heart-rate-history"
        aria-labelledby="heart-rate-history-title"
      >
        <div class="section-heading">
          <h2 id="heart-rate-history-title">History</h2>
        </div>
        <ThresholdHistoryTable
          :items="history ?? []"
          :total="historyTotal ?? 0"
          :page="historyPage ?? 1"
          :page-size="historyPageSize ?? 10"
          :loading="historyLoading ?? false"
          :error="historyError ?? null"
          :deleting-id="deletingHistoryId ?? null"
          @page="emit('history-page', $event)"
          @delete="emit('delete-history', $event)"
        />
      </section>
    </template>
  </ExpandableCard>
</template>

<style scoped>
.header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--numbers-8) var(--numbers-12);
}

.segmented {
  display: inline-flex;
  overflow: hidden;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.segmented-btn {
  padding: var(--numbers-6) var(--numbers-10);
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
  transition:
    background 0.12s ease,
    color 0.12s ease;
}

.segmented-btn:hover {
  background: var(--background-hover);
}

.segmented-btn.active,
.segmented-btn.active:hover {
  background: var(--color-brand);
  color: var(--content-inverse);
}

.pills {
  display: inline-flex;
  flex-wrap: wrap;
  gap: var(--numbers-6);
}

.pill {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-1) var(--numbers-8);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-4);
  white-space: nowrap;
}

.pill.ghost {
  background: transparent;
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.curve-view {
  min-height: 0;
}

.curve-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: var(--numbers-10);
}

.thresholds {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.thresholds h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.history {
  display: flex;
  flex-direction: column;
  padding-top: var(--numbers-14);
  border-top: var(--stroke-width-md) solid var(--border-primary);
  margin-top: var(--numbers-14);
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.history h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.section-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-10) var(--numbers-16);
}

.legend-frame {
  display: inline-flex;
  padding: var(--numbers-4) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.state-line {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.state-line.error {
  color: var(--content-negative);
}

.sources {
  display: grid;
  align-items: stretch;
  gap: var(--numbers-10);
  grid-template-columns: 3fr 1fr;
}

.anchor {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-10);
}

.save-row {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: end;
  gap: var(--numbers-8);
}

.effective-date {
  display: flex;
  min-width: 0;
  flex: 1 1 8rem;
  flex-direction: column;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-4);
}

.effective-date input {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  padding: var(--numbers-6) var(--numbers-8);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

.threshold {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  padding: var(--numbers-14) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
  gap: var(--numbers-8) var(--numbers-16);
}

.threshold.changed {
  border-color: var(--data-brand-muted);
  background: var(--background-brand-muted);
}

.anchor .threshold {
  flex: 1;
  align-items: flex-start;
}

.threshold-main {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-4);
}

.threshold-head {
  display: flex;
  align-items: center;
  gap: var(--numbers-8);
}

.threshold-label {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.threshold-flag {
  padding: var(--numbers-1) var(--numbers-6);
  border-radius: var(--radius-sm);
  background: var(--color-brand);
  color: var(--content-inverse);
  font-size: var(--text-size-tiny);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.threshold-value {
  color: var(--content-primary);
  font-size: var(--text-size-page-stat);
  font-weight: var(--font-weight-bold);
  line-height: var(--line-height-tight);
  white-space: nowrap;
}

.threshold-value.muted {
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.threshold-unit {
  margin-left: var(--numbers-4);
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-medium);
}

.threshold-meta {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.threshold-date {
  color: var(--color-brand);
  font-weight: var(--font-weight-semibold);
}

.warn {
  color: var(--color-brand);
  cursor: help;
  font-size: var(--text-size-control);
}

.save {
  display: inline-flex;
  align-items: center;
  align-self: stretch;
  justify-content: center;
  padding: var(--numbers-9) var(--numbers-18);
  border: var(--stroke-width-md) solid transparent;
  border-radius: var(--radius-md);
  background: var(--color-brand);
  color: var(--content-inverse);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-6);
  white-space: nowrap;
}

.save .warn {
  color: inherit;
  cursor: inherit;
}

.save:disabled {
  border-color: var(--border-primary);
  background: var(--background-tertiary);
  color: var(--content-tertiary);
  cursor: not-allowed;
}

.save:hover:not(:disabled) {
  background: var(--color-brand-hover);
}

@media (width <= 760px) {
  .sources {
    grid-template-columns: 1fr;
  }

  .save {
    align-self: stretch;
  }
}
</style>
