<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import type {
  AthleteEditPayload,
  AthleteFtp,
  AthleteMap,
  FtpMethod,
  FtpSource,
  LactateSource,
  MapSource,
  PowerZoneReference,
  ThresholdEvent,
  ThresholdHistoryPage,
  ThresholdMetric,
  VentilatorySource,
} from "../lib/api";
import { FTP_METHOD_LABELS } from "../lib/durability";
import { fmtPowerWithWeight, hasPositiveWeight } from "../lib/format";
import type { ThemeToken } from "../lib/theme";
import { timeWindowRangeLabels, todayIso, type TimeWindow } from "../lib/timeWindow";
import {
  isPowerConventionConfigured,
  MAP_FROM_FTP_RATIO,
  POWER_ZONE_REFERENCE_LABELS,
  type PowerZoneAnchors,
} from "../lib/zones";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import FtpChart from "./FtpChart.vue";
import MapChart from "./MapChart.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import NumericInput from "./NumericInput.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import ResizablePlot from "./ResizablePlot.vue";
import ThresholdHistoryChart from "./ThresholdHistoryChart.vue";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";
import ZonesTable from "./ZonesTable.vue";

type PowerView = "zones" | "history";

const EMPTY_HISTORY: ThresholdHistoryPage = { items: [], total: 0, page: 1, page_size: 10 };
const METRIC_LABELS: Partial<Record<ThresholdMetric, string>> = {
  ftp: "FTP",
  map: "MAP",
  lt1_watts: "LT1",
  lt2_watts: "LT2",
  vt1_watts: "VT1",
  vt2_watts: "VT2",
};
const METRIC_COLORS: Partial<Record<ThresholdMetric, ThemeToken>> = {
  ftp: "--data-brand",
  map: "--data-endurance",
  lt1_watts: "--data-sky",
  lt2_watts: "--data-brand",
  vt1_watts: "--data-sky",
  vt2_watts: "--data-brand",
};

const props = withDefaults(
  defineProps<{
    powerZoneReference: PowerZoneReference;
    anchors: PowerZoneAnchors;
    perKg: boolean;
    weightKg: number | null;
    storedFtpSource?: FtpSource | null;
    storedMapSource?: MapSource | null;
    lactateSource?: LactateSource | null;
    ventilatorySource?: VentilatorySource | null;
    ftpData?: AthleteFtp | null;
    mapData?: AthleteMap | null;
    ftpChartData?: AthleteFtp | null;
    mapChartData?: AthleteMap | null;
    tpFtp?: number | null;
    ftpLoading?: boolean;
    mapLoading?: boolean;
    ftpError?: string | null;
    mapError?: string | null;
    estimateWindow: TimeWindow;
    historyWindow: TimeWindow;
    events?: Partial<Record<ThresholdMetric, ThresholdEvent[]>>;
    history?: Partial<Record<ThresholdMetric, ThresholdHistoryPage>>;
    historyLoading?: boolean;
    historyError?: string | null;
    error?: string | null;
    saving?: boolean;
    deletingHistoryId?: number | null;
  }>(),
  {
    storedFtpSource: null,
    storedMapSource: null,
    lactateSource: null,
    ventilatorySource: null,
    ftpData: null,
    mapData: null,
    ftpChartData: null,
    mapChartData: null,
    tpFtp: null,
    ftpLoading: false,
    mapLoading: false,
    ftpError: null,
    mapError: null,
    events: () => ({}),
    history: () => ({}),
    historyLoading: false,
    historyError: null,
    error: null,
    saving: false,
    deletingHistoryId: null,
  }
);

const emit = defineEmits<{
  expanded: [boolean];
  "update:powerZoneReference": [PowerZoneReference];
  "update:perKg": [boolean];
  "update:estimateWindow": [TimeWindow];
  "update:historyWindow": [TimeWindow];
  save: [AthleteEditPayload];
  "history-page": [metric: ThresholdMetric, page: number];
  "delete-history": [ThresholdEvent];
}>();

const card = ref<InstanceType<typeof ExpandableCard> | null>(null);
const view = ref<PowerView>("zones");
const effectiveOn = ref(todayIso());
const ftpSource = ref<FtpSource | null>(
  props.storedFtpSource ?? (props.anchors.ftp != null ? "manual" : null)
);
const mapSource = ref<MapSource>(
  props.storedMapSource ?? (props.anchors.map != null ? "manual" : "estimate")
);
const ftpManual = ref<number | null>(props.anchors.ftp ?? null);
const mapManual = ref<number | null>(props.anchors.map ?? null);
const lt1 = ref<number | null>(props.anchors.lt1 ?? null);
const lt2 = ref<number | null>(props.anchors.lt2 ?? null);
const vt1 = ref<number | null>(props.anchors.vt1 ?? null);
const vt2 = ref<number | null>(props.anchors.vt2 ?? null);
const lactateProtocol = ref<LactateSource>(props.lactateSource ?? "manual");
const ventilatoryProtocol = ref<VentilatorySource>(props.ventilatorySource ?? "manual");
const alsoSetFtp = ref(props.powerZoneReference === "lactate");
const historyMetric = ref<ThresholdMetric>(metricsForReference(props.powerZoneReference)[0]);

const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const configured = computed(() =>
  isPowerConventionConfigured(props.powerZoneReference, props.anchors)
);
const estimateWindowModel = computed({
  get: () => props.estimateWindow,
  set: (next: TimeWindow) => emit("update:estimateWindow", next),
});
const referenceOptions = computed(() =>
  (["coggan", "esie", "lactate", "ventilatory"] as PowerZoneReference[]).map((value) => ({
    value,
    label: POWER_ZONE_REFERENCE_LABELS[value],
  }))
);
const availableFtpMethods = computed<FtpMethod[]>(() => {
  const data = props.ftpData;
  if (!data) return [];
  return (["ftp_20min", "ftp_60min", "ftp_cp2", "ftp_cp3"] as FtpMethod[]).filter(
    (method) => data[method] != null
  );
});
const mapWithoutFtp = computed<number | null>(() => {
  if (mapSource.value === "manual") {
    return isPositive(mapManual.value) ? mapManual.value : null;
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
  if (source === "manual") return isPositive(ftpManual.value) ? ftpManual.value : null;
  if (source === "tp") return props.tpFtp;
  if (source === "map") return ftpFromMap.value;
  return props.ftpData?.[source] ?? null;
});
const draftMap = computed<number | null>(() =>
  mapSource.value === "ftp"
    ? draftFtp.value != null
      ? draftFtp.value / MAP_FROM_FTP_RATIO
      : null
    : mapWithoutFtp.value
);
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
const lactateProtocolOptions: MenuSelectOption[] = [
  { value: "lactate_mod_dmax", label: "Lactate step · Mod-Dmax" },
  {
    value: "lactate_baseline_4mmol",
    label: "Lactate step · Baseline +0.5 / 4.0 mmol/L",
  },
  { value: "mlss_30min", label: "MLSS 30-min" },
  { value: "field_proxy", label: "Field proxy · Aerobic drift / DFA α1" },
  { value: "manual", label: "Manual" },
];
const ventilatoryProtocolOptions: MenuSelectOption[] = [
  { value: "cpet_ramp", label: "CPET Ramp · V-slope / RCP" },
  { value: "cpet_step", label: "CPET Step" },
  { value: "talk_test", label: "Field Talk Test" },
  { value: "manual", label: "Manual" },
];
const pairError = computed(() => {
  if (props.powerZoneReference === "lactate") {
    if (!isPositive(lt1.value) || !isPositive(lt2.value)) return "Enter LT1 and LT2 above 0 W.";
    return lt1.value >= lt2.value ? "LT1 must be less than LT2." : null;
  }
  if (props.powerZoneReference === "ventilatory") {
    if (!isPositive(vt1.value) || !isPositive(vt2.value)) return "Enter VT1 and VT2 above 0 W.";
    return vt1.value >= vt2.value ? "VT1 must be less than VT2." : null;
  }
  return null;
});
const saveDisabled = computed(() => {
  if (props.saving || !effectiveOn.value) return true;
  if (props.powerZoneReference === "coggan") {
    return ftpSource.value === null || !isPositive(draftFtp.value);
  }
  if (props.powerZoneReference === "esie") return !isPositive(draftMap.value);
  return pairError.value !== null;
});
const activeMetrics = computed(() => metricsForReference(props.powerZoneReference));
const activeHistory = computed(() => props.history[historyMetric.value] ?? EMPTY_HISTORY);
const chartSeries = computed(() =>
  activeMetrics.value.map((metric) => ({
    id: metric,
    label: METRIC_LABELS[metric] ?? metric,
    colorToken: METRIC_COLORS[metric] ?? "--data-brand",
    events: props.events[metric] ?? [],
  }))
);
const chartUnit = computed<"W" | "W/kg">(() => (displayPerKg.value ? "W/kg" : "W"));

function metricsForReference(reference: PowerZoneReference): ThresholdMetric[] {
  switch (reference) {
    case "coggan":
      return ["ftp"];
    case "esie":
      return ["map"];
    case "lactate":
      return ["lt1_watts", "lt2_watts"];
    case "ventilatory":
      return ["vt1_watts", "vt2_watts"];
  }
}

function isPositive(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value) && value > 0;
}

function powerLabel(value: number | null | undefined): string {
  return value == null ? "not set" : fmtPowerWithWeight(value, props.weightKg, displayPerKg.value);
}

function estimateLabel(value: number): string {
  const watts = `${Math.round(value)} W`;
  return displayPerKg.value ? `${watts} (${powerLabel(value)})` : watts;
}

function metricLabel(metric: ThresholdMetric): string {
  return METRIC_LABELS[metric] ?? metric;
}

function selectReference(reference: PowerZoneReference) {
  emit("update:powerZoneReference", reference);
  if (!isPowerConventionConfigured(reference, props.anchors)) {
    view.value = "zones";
    card.value?.expand();
  }
}

function save() {
  if (saveDisabled.value) return;
  const effective = { threshold_effective_on: effectiveOn.value };
  if (props.powerZoneReference === "coggan") {
    const payload: AthleteEditPayload = {
      ftp_watts: draftFtp.value,
      ftp_source: ftpSource.value,
      ...effective,
    };
    emit("save", payload);
    return;
  }
  if (props.powerZoneReference === "esie") {
    const payload: AthleteEditPayload = {
      map_watts: draftMap.value,
      map_source: mapSource.value,
      ...effective,
    };
    emit("save", payload);
    return;
  }
  if (props.powerZoneReference === "lactate") {
    const payload: AthleteEditPayload = {
      lt1_watts: lt1.value,
      lt1_watts_source: lactateProtocol.value,
      lt2_watts: lt2.value,
      lt2_watts_source: lactateProtocol.value,
      ...(alsoSetFtp.value ? { ftp_watts: lt2.value, ftp_source: "manual" } : {}),
      ...effective,
    };
    emit("save", payload);
    return;
  }
  const payload: AthleteEditPayload = {
    vt1_watts: vt1.value,
    vt1_watts_source: ventilatoryProtocol.value,
    vt2_watts: vt2.value,
    vt2_watts_source: ventilatoryProtocol.value,
    ...(alsoSetFtp.value ? { ftp_watts: vt2.value, ftp_source: "manual" } : {}),
    ...effective,
  };
  emit("save", payload);
}

watch(
  () => props.powerZoneReference,
  (reference) => {
    historyMetric.value = metricsForReference(reference)[0];
    alsoSetFtp.value = reference === "lactate";
  }
);
watch(
  () => [props.anchors.ftp, props.storedFtpSource] as const,
  () => {
    ftpManual.value = props.anchors.ftp ?? null;
    ftpSource.value = props.storedFtpSource ?? (props.anchors.ftp != null ? "manual" : null);
  }
);
watch(
  () => [props.anchors.map, props.storedMapSource] as const,
  () => {
    mapManual.value = props.anchors.map ?? null;
    mapSource.value = props.storedMapSource ?? (props.anchors.map != null ? "manual" : "estimate");
  }
);
watch(
  () => [props.anchors.lt1, props.anchors.lt2, props.lactateSource] as const,
  () => {
    lt1.value = props.anchors.lt1 ?? null;
    lt2.value = props.anchors.lt2 ?? null;
    lactateProtocol.value = props.lactateSource ?? "manual";
  }
);
watch(
  () => [props.anchors.vt1, props.anchors.vt2, props.ventilatorySource] as const,
  () => {
    vt1.value = props.anchors.vt1 ?? null;
    vt2.value = props.anchors.vt2 ?? null;
    ventilatoryProtocol.value = props.ventilatorySource ?? "manual";
  }
);

defineExpose({
  expand: () => card.value?.expand(),
  showEditor: () => {
    view.value = "zones";
    card.value?.expand();
  },
  showHistory: () => {
    view.value = "history";
    card.value?.expand();
  },
});
</script>

<template>
  <div class="power-thresholds">
    <ExpandableCard
      ref="card"
      title="Power thresholds"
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
          <div
            class="segmented"
            role="tablist"
            aria-label="Power zone reference"
            @keydown="onSegmentedKeydown"
          >
            <button
              v-for="option in referenceOptions"
              :id="`power-ref-${option.value}`"
              :key="option.value"
              type="button"
              class="segmented-btn"
              :class="{ active: powerZoneReference === option.value }"
              role="tab"
              :tabindex="powerZoneReference === option.value ? 0 : -1"
              :aria-selected="powerZoneReference === option.value"
              :aria-controls="`power-panel-${view}`"
              @click="selectReference(option.value)"
            >
              {{ option.label }}
            </button>
          </div>
        </div>
      </template>

      <p v-if="error" class="state-line error" role="alert">{{ error }}</p>
      <p v-if="!configured" class="setup" role="status">
        <strong>Setup needed.</strong>
        Save this convention’s thresholds to activate it; analytics fall back to a configured
        convention until then.
      </p>
      <div class="view-bar">
        <div
          class="segmented view-toggle"
          role="tablist"
          aria-label="Power thresholds view"
          @keydown="onSegmentedKeydown"
        >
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
          <button
            id="power-view-history"
            type="button"
            class="segmented-btn"
            :class="{ active: view === 'history' }"
            role="tab"
            :tabindex="view === 'history' ? 0 : -1"
            :aria-selected="view === 'history'"
            aria-controls="power-panel-history"
            @click="view = 'history'"
          >
            History
          </button>
        </div>
      </div>

      <div
        v-if="view === 'zones'"
        id="power-panel-zones"
        role="tabpanel"
        aria-labelledby="power-view-zones"
      >
        <p v-if="!configured" class="state-line">
          Open See more and save the active anchors to display these zones.
        </p>
        <ZonesTable
          v-else
          :reference="powerZoneReference"
          :anchors="anchors"
          :per-kg="displayPerKg"
          :weight-kg="weightKg"
          :show-summary="false"
        />
      </div>
      <div v-else id="power-panel-history" role="tabpanel" aria-labelledby="power-view-history">
        <ThresholdHistoryChart
          :series="chartSeries"
          :window="historyWindow"
          :unit="chartUnit"
          :per-kg="displayPerKg"
          :weight-kg="weightKg"
          :storage-key="`profile-power-thresholds-${powerZoneReference}`"
          resize-label="Resize power threshold history height"
          @update:window="emit('update:historyWindow', $event)"
        />
      </div>

      <template #expandableContent>
        <div class="details">
          <template v-if="view === 'zones'">
            <section
              v-if="powerZoneReference === 'coggan' || powerZoneReference === 'esie'"
              id="block-power-estimate"
              data-block-key="power-estimate"
              class="editor"
            >
              <h2>Set {{ powerZoneReference === "coggan" ? "FTP" : "MAP" }}</h2>
              <div class="save-row">
                <label class="field method-field">
                  <span>Estimation method</span>
                  <MenuSelect
                    v-if="powerZoneReference === 'coggan'"
                    :model-value="ftpSource ?? ''"
                    aria-label="FTP estimation method"
                    placeholder="Choose a method…"
                    :options="ftpSourceOptions"
                    align="left"
                    @update:model-value="ftpSource = $event as FtpSource"
                  />
                  <MenuSelect
                    v-else
                    :model-value="mapSource"
                    aria-label="MAP estimation method"
                    :options="mapSourceOptions"
                    align="left"
                    @update:model-value="mapSource = $event as MapSource"
                  />
                </label>
                <label
                  v-if="powerZoneReference === 'coggan' && ftpSource === 'manual'"
                  class="field"
                >
                  <span>FTP</span>
                  <span class="input-unit">
                    <NumericInput
                      v-model="ftpManual"
                      integer
                      :min="1"
                      :max="3000"
                      required
                      aria-label="Manual FTP (W)"
                    />
                    <span>W</span>
                  </span>
                </label>
                <label v-if="powerZoneReference === 'esie' && mapSource === 'manual'" class="field">
                  <span>MAP</span>
                  <span class="input-unit">
                    <NumericInput
                      v-model="mapManual"
                      integer
                      :min="1"
                      :max="3000"
                      required
                      aria-label="Manual MAP (W)"
                    />
                    <span>W</span>
                  </span>
                </label>
                <label class="field">
                  <span>Effective from</span>
                  <input
                    v-model="effectiveOn"
                    type="date"
                    :max="todayIso()"
                    required
                    aria-label="Power thresholds effective date"
                  />
                </label>
                <button type="button" class="save" :disabled="saveDisabled" @click="save">
                  {{ saving ? "Saving…" : "Save" }}
                </button>
              </div>
            </section>

            <section
              v-else
              id="block-power-estimate"
              data-block-key="power-estimate"
              class="editor"
            >
              <h2>Set {{ powerZoneReference === "lactate" ? "LT1 and LT2" : "VT1 and VT2" }}</h2>
              <div class="save-row">
                <label class="field method-field">
                  <span>Protocol</span>
                  <MenuSelect
                    v-if="powerZoneReference === 'lactate'"
                    :model-value="lactateProtocol"
                    aria-label="Lactate protocol"
                    :options="lactateProtocolOptions"
                    align="left"
                    @update:model-value="lactateProtocol = $event as LactateSource"
                  />
                  <MenuSelect
                    v-else
                    :model-value="ventilatoryProtocol"
                    aria-label="Ventilatory protocol"
                    :options="ventilatoryProtocolOptions"
                    align="left"
                    @update:model-value="ventilatoryProtocol = $event as VentilatorySource"
                  />
                </label>
                <label class="field">
                  <span>{{ powerZoneReference === "lactate" ? "LT1" : "VT1" }}</span>
                  <span class="input-unit">
                    <NumericInput
                      v-if="powerZoneReference === 'lactate'"
                      v-model="lt1"
                      integer
                      :min="1"
                      :max="3000"
                      required
                      aria-label="LT1 power (W)"
                    />
                    <NumericInput
                      v-else
                      v-model="vt1"
                      integer
                      :min="1"
                      :max="3000"
                      required
                      aria-label="VT1 power (W)"
                    />
                    <span>W</span>
                  </span>
                </label>
                <label class="field">
                  <span>{{ powerZoneReference === "lactate" ? "LT2" : "VT2" }}</span>
                  <span class="input-unit">
                    <NumericInput
                      v-if="powerZoneReference === 'lactate'"
                      v-model="lt2"
                      integer
                      :min="1"
                      :max="3000"
                      required
                      aria-label="LT2 power (W)"
                    />
                    <NumericInput
                      v-else
                      v-model="vt2"
                      integer
                      :min="1"
                      :max="3000"
                      required
                      aria-label="VT2 power (W)"
                    />
                    <span>W</span>
                  </span>
                </label>
                <label class="field">
                  <span>Effective from</span>
                  <input
                    v-model="effectiveOn"
                    type="date"
                    :max="todayIso()"
                    required
                    aria-label="Power thresholds effective date"
                  />
                </label>
                <button type="button" class="save" :disabled="saveDisabled" @click="save">
                  {{ saving ? "Saving…" : "Save" }}
                </button>
              </div>
              <p v-if="pairError" class="field-error" role="alert">{{ pairError }}</p>
              <label class="checkbox">
                <input v-model="alsoSetFtp" type="checkbox" />
                <span>
                  Also set FTP = {{ powerZoneReference === "lactate" ? "LT2" : "VT2" }} (for TSS/IF)
                </span>
              </label>
            </section>

            <section
              v-if="powerZoneReference === 'coggan' || powerZoneReference === 'esie'"
              id="block-power-approach"
              data-block-key="power-approach"
              class="estimation"
            >
              <div class="section-heading">
                <h2>Estimation approach</h2>
                <div class="legend-frame" data-dropdown-anchor>
                  <ChartLegendSelect
                    title="Time of interest"
                    :range="timeWindowRangeLabels(estimateWindow)"
                  >
                    <TimeWindowSelect v-model="estimateWindowModel" />
                  </ChartLegendSelect>
                </div>
              </div>
              <template v-if="powerZoneReference === 'coggan'">
                <p v-if="ftpLoading" class="state-line">Loading FTP estimate…</p>
                <p v-else-if="ftpError" class="state-line error" role="alert">{{ ftpError }}</p>
                <ResizablePlot
                  v-else-if="ftpChartData && ftpChartData.fit_points.length >= 2"
                  storage-key="profile-power-threshold-ftp-estimate"
                  label="Resize FTP estimators height"
                >
                  <FtpChart :data="ftpChartData" :per-kg="displayPerKg" />
                </ResizablePlot>
                <p v-else class="state-line">Not enough record powers to fit a CP model.</p>
              </template>
              <template v-else>
                <p v-if="mapLoading" class="state-line">Loading MAP regression…</p>
                <p v-else-if="mapError" class="state-line error" role="alert">{{ mapError }}</p>
                <ResizablePlot
                  v-else-if="mapChartData && mapChartData.fit_points.length >= 3"
                  storage-key="profile-power-threshold-map-estimate"
                  label="Resize MAP regression height"
                >
                  <MapChart :data="mapChartData" :per-kg="displayPerKg" />
                </ResizablePlot>
                <p v-else class="state-line">Not enough record powers to fit the regression.</p>
              </template>
            </section>
          </template>

          <section v-else id="block-power-history" data-block-key="power-history" class="history">
            <div class="section-heading">
              <h2>History</h2>
              <div
                v-if="activeMetrics.length > 1"
                class="segmented"
                role="tablist"
                aria-label="Power history metric"
                @keydown="onSegmentedKeydown"
              >
                <button
                  v-for="metric in activeMetrics"
                  :id="`power-history-${metric}`"
                  :key="metric"
                  type="button"
                  class="segmented-btn"
                  :class="{ active: historyMetric === metric }"
                  role="tab"
                  :tabindex="historyMetric === metric ? 0 : -1"
                  :aria-selected="historyMetric === metric"
                  aria-controls="power-history-table"
                  @click="historyMetric = metric"
                >
                  {{ metricLabel(metric) }}
                </button>
              </div>
            </div>
            <div
              id="power-history-table"
              :role="activeMetrics.length > 1 ? 'tabpanel' : undefined"
              :aria-labelledby="
                activeMetrics.length > 1 ? `power-history-${historyMetric}` : undefined
              "
            >
              <ThresholdHistoryTable
                :items="activeHistory.items"
                :total="activeHistory.total"
                :page="activeHistory.page"
                :page-size="activeHistory.page_size"
                :loading="historyLoading"
                :error="historyError"
                :deleting-id="deletingHistoryId"
                :per-kg="displayPerKg"
                :weight-kg="weightKg"
                @page="emit('history-page', historyMetric, $event)"
                @delete="emit('delete-history', $event)"
              />
            </div>
          </section>
        </div>
      </template>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.power-thresholds {
  min-width: 0;

  .header-actions,
  .save-row,
  .input-unit,
  .section-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
  }

  .header-actions {
    justify-content: flex-end;
    gap: var(--numbers-8) var(--numbers-12);
  }

  .setup {
    padding: var(--numbers-8) var(--numbers-12);
    border: var(--stroke-width-md) solid var(--content-warning);
    border-radius: var(--radius-md);
    margin: 0 0 var(--numbers-10);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .view-bar {
    display: flex;
    justify-content: flex-end;
    margin-bottom: var(--numbers-12);
  }

  .details,
  .editor,
  .estimation,
  .history {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .estimation {
    padding-top: var(--numbers-14);
    border-top: var(--stroke-width-md) solid var(--border-primary);
  }

  h2 {
    margin: 0;
    color: var(--content-primary);
    font-size: var(--text-size-section-title);
    font-weight: var(--font-weight-semibold);
  }

  .save-row {
    align-items: flex-end;
    gap: var(--numbers-12);
  }

  .field {
    display: flex;
    flex-direction: column;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
    gap: var(--numbers-4);
  }

  .method-field {
    min-width: min(100%, var(--numbers-128));
    flex: 1;
  }

  .field input,
  .field :deep(input) {
    min-height: var(--numbers-36);
    box-sizing: border-box;
    padding: var(--input-padding-y) var(--input-padding-x);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
  }

  .input-unit {
    flex-wrap: nowrap;
    gap: var(--numbers-6);
  }

  .field-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .checkbox {
    display: inline-flex;
    align-items: center;
    align-self: flex-start;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
    gap: var(--numbers-8);
  }

  .save {
    display: inline-flex;
    min-height: var(--numbers-36);
    align-items: center;
    justify-content: center;
    padding: var(--numbers-8) var(--numbers-18);
    border: var(--stroke-width-md) solid transparent;
    border-radius: var(--radius-md);
    background: var(--color-brand);
    color: var(--content-on-brand);
    cursor: pointer;
    font: inherit;
    font-weight: var(--font-weight-semibold);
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

  .section-heading {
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

  @media (width <= 800px) {
    .method-field {
      min-width: 100%;
    }

    .save {
      align-self: stretch;
    }
  }
}
</style>
