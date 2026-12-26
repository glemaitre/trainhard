<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type {
  AthleteDurability,
  AthleteFtp,
  AthleteMap,
  AthletePowerCurvePoint,
  FtpMethod,
  FtpSource,
  MapSource,
  ThresholdEvent,
  ThresholdHistoryPage,
} from "../lib/api";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { FTP_METHOD_LABELS } from "../lib/durability";
import { fmtPowerWithWeight, hasPositiveWeight } from "../lib/format";
import { timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import { MAP_FROM_FTP_RATIO } from "../lib/zones";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import FtpChart from "./FtpChart.vue";
import MetricHint from "./MetricHint.vue";
import MapChart from "./MapChart.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import NumericInput from "./NumericInput.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import PowerDurability from "./PowerDurability.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import ResizablePlot from "./ResizablePlot.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";
import ZonesTable from "./ZonesTable.vue";

type PowerView = "curve" | "durability" | "zones";
type EstimateView = "ftp" | "map";

const UNSAVED_HINT =
  "These thresholds differ from the saved ones. Save to update the badges and zones.";
const FTP_UNSET_HINT =
  "FTP is not set. Open See more, pick an estimation method, then save MAP and FTP.";
const MAP_UNSET_HINT =
  "MAP is not set. Open See more, pick an estimation method, then save MAP and FTP.";
const METHOD_HINT = "using the following method";
const TODAY = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000)
  .toISOString()
  .slice(0, 10);

const props = defineProps<{
  storedFtp: number | null;
  storedMap: number | null;
  perKg: boolean;
  weightKg: number | null;
  storedFtpSource: FtpSource | null;
  storedMapSource: MapSource | null;
  thresholdsUpdatedAt: string | null;
  ftpData: AthleteFtp | null;
  mapData: AthleteMap | null;
  ftpChartData: AthleteFtp | null;
  mapChartData: AthleteMap | null;
  ftpLoading: boolean;
  mapLoading: boolean;
  ftpError: string | null;
  mapError: string | null;
  tpFtp: number | null;
  estimateWindow: TimeWindow;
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
  durabilityData: AthleteDurability | null;
  durabilityWindow: TimeWindow;
  durabilityLoading: boolean;
  durabilityError: string | null;
  saving?: boolean;
  ftpHistory?: ThresholdHistoryPage;
  mapHistory?: ThresholdHistoryPage;
  ftpHistoryLoading?: boolean;
  mapHistoryLoading?: boolean;
  ftpHistoryError?: string | null;
  mapHistoryError?: string | null;
  deletingHistoryId?: number | null;
}>();

const EMPTY_HISTORY: ThresholdHistoryPage = { items: [], total: 0, page: 1, page_size: 10 };

const emit = defineEmits<{
  expanded: [boolean];
  "update:perKg": [boolean];
  "update:estimateWindow": [TimeWindow];
  "update:durabilityWindow": [TimeWindow];
  "update:powerCurveWindows": [PowerCurveWindow[]];
  save: [
    {
      ftp_watts: number | null;
      map_watts: number | null;
      ftp_source: FtpSource | null;
      map_source: MapSource | null;
      threshold_effective_on: string;
    },
  ];
  "history-page": [metric: "ftp" | "map", page: number];
  "delete-history": [ThresholdEvent];
}>();

const card = ref<InstanceType<typeof ExpandableCard> | null>(null);

defineExpose({ expand: () => card.value?.expand() });

const view = ref<PowerView>("curve");
const estimateView = ref<EstimateView>("ftp");
const ftpSource = ref<FtpSource | null>(props.storedFtpSource);
const mapSource = ref<MapSource>(props.storedMapSource ?? "estimate");
const ftpManual = ref<number | null>(props.storedFtpSource === "manual" ? props.storedFtp : null);
const mapManual = ref<number | null>(props.storedMapSource === "manual" ? props.storedMap : null);
const effectiveOn = ref(TODAY);

const estimateWindowModel = computed({
  get: () => props.estimateWindow,
  set: (next: TimeWindow) => emit("update:estimateWindow", next),
});

const powerCurveWindowsModel = computed({
  get: () => props.powerCurveWindows,
  set: (next: PowerCurveWindow[]) => emit("update:powerCurveWindows", next),
});

const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));

const availableFtpMethods = computed<FtpMethod[]>(() => {
  const d = props.ftpData;
  if (!d) return [];
  const all: FtpMethod[] = ["ftp_20min", "ftp_60min", "ftp_cp2", "ftp_cp3"];
  return all.filter((m) => d[m] != null);
});

// MAP as read from its own estimate or a manual entry. The "from FTP" case is
// left out so the two conversions cannot feed each other.
const mapWithoutFtp = computed<number | null>(() => {
  if (mapSource.value === "manual") {
    return mapManual.value && mapManual.value > 0 ? mapManual.value : null;
  }
  if (mapSource.value === "ftp") return null;
  return props.mapData?.map_power ?? null;
});

const ftpFromMap = computed<number | null>(() =>
  mapWithoutFtp.value != null ? mapWithoutFtp.value * MAP_FROM_FTP_RATIO : null
);

const draftFtp = computed<number | null>(() => {
  const source = ftpSource.value;
  if (source === null) return null;
  if (source === "manual") {
    return ftpManual.value && ftpManual.value > 0 ? ftpManual.value : null;
  }
  if (source === "tp") return props.tpFtp;
  if (source === "map") return ftpFromMap.value;
  return props.ftpData?.[source] ?? null;
});

const draftMap = computed<number | null>(() => {
  if (mapSource.value === "ftp") {
    return draftFtp.value != null ? draftFtp.value / MAP_FROM_FTP_RATIO : null;
  }
  return mapWithoutFtp.value;
});

const ftpChanged = computed(
  () =>
    Math.round(draftFtp.value ?? 0) !== Math.round(props.storedFtp ?? 0) ||
    ftpSource.value !== props.storedFtpSource
);

const mapChanged = computed(
  () =>
    Math.round(draftMap.value ?? 0) !== Math.round(props.storedMap ?? 0) ||
    mapSource.value !== (props.storedMapSource ?? "estimate")
);

const storedDiffers = computed(() => ftpChanged.value || mapChanged.value);

const savedOn = computed(() => {
  if (!props.thresholdsUpdatedAt) return null;
  const date = new Date(props.thresholdsUpdatedAt);
  return Number.isNaN(date.getTime())
    ? null
    : date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
});

function thresholdStatus(
  changed: boolean,
  stored: number | null
): "unsaved" | "never" | "set" | "saved" {
  if (changed) return "unsaved";
  if (stored == null) return "never";
  return savedOn.value ? "set" : "saved";
}

const ftpStatus = computed(() => thresholdStatus(ftpChanged.value, props.storedFtp));
const mapStatus = computed(() => thresholdStatus(mapChanged.value, props.storedMap));

const ftpSourceOptions = computed<MenuSelectOption[]>(() => [
  ...availableFtpMethods.value.map((method) => ({
    value: method,
    label:
      props.ftpData?.[method] != null
        ? `${FTP_METHOD_LABELS[method]} (${estimateLabel(props.ftpData[method]!)})`
        : FTP_METHOD_LABELS[method],
  })),
  {
    value: "map",
    label:
      ftpFromMap.value != null ? `MAP × 0.79 (${estimateLabel(ftpFromMap.value)})` : "MAP × 0.79",
    disabled: ftpFromMap.value === null,
  },
  {
    value: "tp",
    label:
      props.tpFtp != null
        ? `TrainingPeaks zones (${estimateLabel(props.tpFtp)})`
        : "TrainingPeaks zones (not synced)",
    disabled: props.tpFtp === null,
  },
  { value: "manual", label: "Manual override…" },
]);

const mapSourceOptions = computed<MenuSelectOption[]>(() => [
  {
    value: "estimate",
    label:
      props.mapData?.map_power != null
        ? `Pinot & Grappe (${estimateLabel(props.mapData.map_power)})`
        : "Pinot & Grappe",
  },
  {
    value: "ftp",
    label:
      draftFtp.value != null
        ? `FTP / 0.79 (${estimateLabel(draftFtp.value / MAP_FROM_FTP_RATIO)})`
        : "FTP / 0.79",
    disabled: draftFtp.value === null,
  },
  { value: "manual", label: "Manual override…" },
]);

function powerLabel(value: number | null): string {
  if (value == null) return "not set";
  return fmtPowerWithWeight(value, props.weightKg, displayPerKg.value);
}

function estimateLabel(value: number): string {
  const watts = `${Math.round(value)} W`;
  return displayPerKg.value ? `${watts} (${powerLabel(value)})` : watts;
}

watch(
  () => [props.storedFtp, props.storedMap, props.storedFtpSource, props.storedMapSource] as const,
  () => {
    ftpSource.value = props.storedFtpSource;
    mapSource.value = props.storedMapSource ?? "estimate";
    ftpManual.value = props.storedFtpSource === "manual" ? props.storedFtp : ftpManual.value;
    mapManual.value = props.storedMapSource === "manual" ? props.storedMap : mapManual.value;
  }
);

function save() {
  emit("save", {
    ftp_watts: draftFtp.value,
    map_watts: draftMap.value,
    ftp_source: ftpSource.value,
    map_source: mapSource.value,
    threshold_effective_on: effectiveOn.value,
  });
}
</script>

<template>
  <ExpandableCard
    ref="card"
    title="Power"
    icon="fa-solid fa-bolt"
    @expanded="emit('expanded', $event)"
  >
    <template #actions>
      <div class="header-actions">
        <PowerUnitToggle
          :per-kg="displayPerKg"
          :weight-kg="weightKg"
          @update:per-kg="emit('update:perKg', $event)"
        />
        <div class="pills" aria-label="Saved power thresholds">
          <span class="pill" :class="{ ghost: storedFtp == null }">
            <i
              v-if="storedFtp == null"
              class="fa-solid fa-triangle-exclamation warn"
              role="img"
              :title="FTP_UNSET_HINT"
              :aria-label="FTP_UNSET_HINT"
            />
            FTP {{ powerLabel(storedFtp) }}
          </span>
          <span class="pill" :class="{ ghost: storedMap == null }">
            <i
              v-if="storedMap == null"
              class="fa-solid fa-triangle-exclamation warn"
              role="img"
              :title="MAP_UNSET_HINT"
              :aria-label="MAP_UNSET_HINT"
            />
            MAP {{ powerLabel(storedMap) }}
          </span>
        </div>
        <div class="segmented" role="tablist" aria-label="Power view">
          <button
            id="power-view-curve"
            type="button"
            class="segmented-btn"
            :class="{ active: view === 'curve' }"
            role="tab"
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
      <div v-if="!powerCurveHasChart" class="curve-toolbar">
        <ChartLegendSelect title="Mean Max Power" :series="powerCurveLegendSeries" scrollable>
          <template #default>
            <PowerCurveWindows
              v-model="powerCurveWindowsModel"
              :ride-counts="powerCurveRideCounts"
              :max-works="powerCurveMaxWorks ?? {}"
              :effort-max-work="powerCurveEffortMax ?? null"
              :per-kg="displayPerKg"
              :weight-kg="weightKg"
            />
          </template>
        </ChartLegendSelect>
      </div>
      <p v-if="powerCurveLoading" class="state-line">Loading power curve…</p>
      <p v-else-if="powerCurveError" class="state-line error">{{ powerCurveError }}</p>
      <ResizablePlot
        v-else-if="powerCurveHasChart"
        storage-key="profile-power-curve"
        label="Resize power curve height"
      >
        <PowerCurveCompare
          :ride="null"
          :athlete="null"
          :windows="powerCurveChartWindows"
          :heading="false"
          :unit="displayPerKg ? 'W/kg' : 'W'"
        >
          <template #selectors>
            <ChartLegendSelect title="Mean Max Power" :series="powerCurveLegendSeries" scrollable>
              <template #default>
                <PowerCurveWindows
                  v-model="powerCurveWindowsModel"
                  :ride-counts="powerCurveRideCounts"
                  :max-works="powerCurveMaxWorks ?? {}"
                  :effort-max-work="powerCurveEffortMax ?? null"
                  :per-kg="displayPerKg"
                  :weight-kg="weightKg"
                />
              </template>
            </ChartLegendSelect>
          </template>
        </PowerCurveCompare>
      </ResizablePlot>
      <p v-else class="state-line">No rides with power data in this window.</p>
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
        :ftp="storedFtp"
        :map="storedMap"
        :show-summary="false"
        :per-kg="displayPerKg"
        :weight-kg="weightKg"
      />
    </div>

    <template #expandableContent>
      <div class="define">
        <section
          id="block-power-estimate"
          class="thresholds"
          data-block-key="power-estimate"
          aria-labelledby="power-thresholds-title"
        >
          <div class="section-heading">
            <h2 id="power-thresholds-title">Set MAP and FTP</h2>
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

          <div class="sources">
            <div class="threshold" :class="{ changed: ftpChanged }">
              <div class="threshold-main">
                <div class="threshold-head">
                  <span class="threshold-label">FTP</span>
                  <MetricHint metric="ftp" />
                  <span v-if="ftpChanged" class="threshold-flag">New</span>
                </div>
                <div class="threshold-value" :class="{ muted: draftFtp == null }">
                  <template v-if="draftFtp != null">
                    {{ Math.round(draftFtp) }}<span class="threshold-unit">W</span>
                    <span v-if="displayPerKg" class="threshold-alternate">
                      {{ powerLabel(draftFtp) }}
                    </span>
                  </template>
                  <template v-else>—</template>
                </div>
                <p class="threshold-meta">
                  <template v-if="ftpStatus === 'unsaved'">Not saved yet</template>
                  <template v-else-if="ftpStatus === 'never'">Never set</template>
                  <template v-else-if="ftpStatus === 'set'">
                    Set on <span class="threshold-date">{{ savedOn }}</span>
                  </template>
                  <template v-else>Saved</template>
                </p>
              </div>
              <div class="threshold-method">
                <span class="method-caption">{{ METHOD_HINT }}</span>
                <div class="period">
                  <MenuSelect
                    :model-value="ftpSource ?? ''"
                    :aria-label="METHOD_HINT"
                    placeholder="Choose a method…"
                    :options="ftpSourceOptions"
                    align="left"
                    @update:model-value="ftpSource = $event as FtpSource"
                  />
                  <NumericInput
                    v-if="ftpSource === 'manual'"
                    v-model="ftpManual"
                    integer
                    :min="50"
                    :max="600"
                    maxlength="3"
                    class="manual-input"
                    aria-label="Manual FTP (W)"
                  />
                  <span v-if="ftpSource === 'manual'" class="manual-unit">W</span>
                </div>
              </div>
            </div>
            <div class="threshold" :class="{ changed: mapChanged }">
              <div class="threshold-main">
                <div class="threshold-head">
                  <span class="threshold-label">MAP</span>
                  <MetricHint metric="map" />
                  <span v-if="mapChanged" class="threshold-flag">New</span>
                </div>
                <div class="threshold-value" :class="{ muted: draftMap == null }">
                  <template v-if="draftMap != null">
                    {{ Math.round(draftMap) }}<span class="threshold-unit">W</span>
                    <span v-if="displayPerKg" class="threshold-alternate">
                      {{ powerLabel(draftMap) }}
                    </span>
                  </template>
                  <template v-else>—</template>
                </div>
                <p class="threshold-meta">
                  <template v-if="mapStatus === 'unsaved'">Not saved yet</template>
                  <template v-else-if="mapStatus === 'never'">Never set</template>
                  <template v-else-if="mapStatus === 'set'">
                    Set on <span class="threshold-date">{{ savedOn }}</span>
                  </template>
                  <template v-else>Saved</template>
                </p>
              </div>
              <div class="threshold-method">
                <span class="method-caption">{{ METHOD_HINT }}</span>
                <div class="period">
                  <MenuSelect
                    :model-value="mapSource"
                    :aria-label="METHOD_HINT"
                    :options="mapSourceOptions"
                    align="left"
                    @update:model-value="mapSource = $event as MapSource"
                  />
                  <NumericInput
                    v-if="mapSource === 'manual'"
                    v-model="mapManual"
                    integer
                    :min="100"
                    :max="800"
                    maxlength="3"
                    class="manual-input"
                    aria-label="Manual MAP (W)"
                  />
                  <span v-if="mapSource === 'manual'" class="manual-unit">W</span>
                </div>
              </div>
            </div>
            <div class="save-stack">
              <label class="effective-date">
                <span>Effective from</span>
                <input
                  v-model="effectiveOn"
                  type="date"
                  :max="TODAY"
                  required
                  aria-label="Power thresholds effective date"
                />
              </label>
              <button
                type="button"
                class="save"
                :disabled="saving || !storedDiffers || !effectiveOn"
                :title="storedDiffers ? UNSAVED_HINT : undefined"
                @click="save"
              >
                <i
                  v-if="storedDiffers"
                  class="fa-solid fa-triangle-exclamation warn"
                  aria-hidden="true"
                />
                <span>{{ saving ? "Saving…" : "Save" }}</span>
              </button>
            </div>
          </div>
        </section>

        <section
          id="block-power-approach"
          class="estimates"
          data-block-key="power-approach"
          aria-labelledby="power-estimates-title"
        >
          <div class="section-heading">
            <h2 id="power-estimates-title">Estimation approach</h2>
            <div class="segmented" role="tablist" aria-label="Power estimation approach">
              <button
                id="estimate-view-ftp"
                type="button"
                class="segmented-btn"
                :class="{ active: estimateView === 'ftp' }"
                role="tab"
                :aria-selected="estimateView === 'ftp'"
                aria-controls="estimate-panel-ftp"
                @click="estimateView = 'ftp'"
              >
                FTP
              </button>
              <button
                id="estimate-view-map"
                type="button"
                class="segmented-btn"
                :class="{ active: estimateView === 'map' }"
                role="tab"
                :aria-selected="estimateView === 'map'"
                aria-controls="estimate-panel-map"
                @click="estimateView = 'map'"
              >
                MAP
              </button>
            </div>
          </div>

          <div
            v-if="estimateView === 'ftp'"
            id="estimate-panel-ftp"
            role="tabpanel"
            aria-labelledby="estimate-view-ftp"
          >
            <p v-if="ftpLoading" class="state-line">Loading FTP estimate…</p>
            <p v-else-if="ftpError" class="state-line error">{{ ftpError }}</p>
            <ResizablePlot
              v-else-if="ftpChartData && ftpChartData.fit_points.length >= 2"
              storage-key="profile-power-estimate"
              label="Resize FTP estimators height"
            >
              <FtpChart :data="ftpChartData" :per-kg="displayPerKg" />
            </ResizablePlot>
            <p v-else class="state-line">
              Not enough record powers in the 3 – 20 min window to fit a CP model.
            </p>
          </div>

          <div v-else id="estimate-panel-map" role="tabpanel" aria-labelledby="estimate-view-map">
            <p v-if="mapLoading" class="state-line">Loading MAP regression…</p>
            <p v-else-if="mapError" class="state-line error">{{ mapError }}</p>
            <ResizablePlot
              v-else-if="mapChartData && mapChartData.fit_points.length >= 3"
              storage-key="profile-power-estimate"
              label="Resize MAP regression height"
            >
              <MapChart :data="mapChartData" :per-kg="displayPerKg" />
            </ResizablePlot>
            <p v-else class="state-line">
              Not enough record powers in the 10 min – 4 h window to fit the regression.
            </p>
          </div>
        </section>

        <section
          id="block-power-history"
          class="history"
          data-block-key="power-history"
          aria-labelledby="power-history-title"
        >
          <div class="section-heading">
            <h2 id="power-history-title">History</h2>
          </div>
          <div class="history-grid">
            <div class="history-pane" aria-labelledby="power-history-ftp">
              <h3 id="power-history-ftp">FTP</h3>
              <ThresholdHistoryTable
                :items="(ftpHistory ?? EMPTY_HISTORY).items"
                :total="(ftpHistory ?? EMPTY_HISTORY).total"
                :page="(ftpHistory ?? EMPTY_HISTORY).page"
                :page-size="(ftpHistory ?? EMPTY_HISTORY).page_size"
                :loading="ftpHistoryLoading ?? false"
                :error="ftpHistoryError ?? null"
                :deleting-id="deletingHistoryId ?? null"
                :per-kg="displayPerKg"
                :weight-kg="weightKg"
                @page="emit('history-page', 'ftp', $event)"
                @delete="emit('delete-history', $event)"
              />
            </div>
            <div class="history-pane" aria-labelledby="power-history-map">
              <h3 id="power-history-map">MAP</h3>
              <ThresholdHistoryTable
                :items="(mapHistory ?? EMPTY_HISTORY).items"
                :total="(mapHistory ?? EMPTY_HISTORY).total"
                :page="(mapHistory ?? EMPTY_HISTORY).page"
                :page-size="(mapHistory ?? EMPTY_HISTORY).page_size"
                :loading="mapHistoryLoading ?? false"
                :error="mapHistoryError ?? null"
                :deleting-id="deletingHistoryId ?? null"
                :per-kg="displayPerKg"
                :weight-kg="weightKg"
                @page="emit('history-page', 'map', $event)"
                @delete="emit('delete-history', $event)"
              />
            </div>
          </div>
        </section>
      </div>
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

.segmented-btn:focus-visible {
  position: relative;
  z-index: 1;
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-1) * -1);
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

.curve-view,
.durability-view {
  min-height: 0;
}

.curve-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: var(--numbers-10);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  line-height: var(--line-height-snug);
}

.define {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-14);
}

.define h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.thresholds,
.estimates,
.history {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.estimates,
.history {
  padding-top: var(--numbers-14);
  border-top: var(--stroke-width-md) solid var(--border-primary);
}

.section-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-10) var(--numbers-16);
  line-height: var(--line-height-snug);
}

/* Same frame a plot gives its selector bar, so a legend that stands on its own
 * reads the same way. */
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
  grid-template-columns: repeat(2, minmax(0, 1fr)) auto;
}

.history-grid {
  display: grid;
  align-items: start;
  gap: var(--numbers-12) var(--numbers-16);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.history-pane {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-6);
}

.history-pane h3 {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.save-stack {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: stretch;
  justify-content: space-between;
  gap: var(--numbers-8);
}

.effective-date {
  display: flex;
  flex-direction: column;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-4);
}

.effective-date input {
  width: 100%;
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

.threshold-main {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-4);
}

.threshold-method {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--numbers-4);
}

.threshold.changed {
  border-color: var(--data-brand-muted);
  background: var(--background-brand-muted);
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

.method-caption {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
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

.threshold-alternate {
  display: inline-block;
  margin-left: var(--numbers-8);
  color: var(--content-secondary);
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

.period {
  display: inline-flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: var(--numbers-6);
}

/* NumericInput renders a fragment, so it never carries this component's scope
 * attribute: the rule has to reach it through :deep(). */
:deep(.manual-input) {
  width: var(--numbers-48);
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  font-size: var(--text-size-control);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.manual-unit {
  color: var(--content-tertiary);
  font-size: var(--text-size-compact);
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
  .sources,
  .history-grid {
    grid-template-columns: 1fr;
  }

  .save {
    align-self: stretch;
  }
}
</style>
