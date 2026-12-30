<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import type {
  AthleteEditPayload,
  HrSource,
  HrZoneReference,
  LactateSource,
  LthrSource,
  ThresholdEvent,
  ThresholdHistoryPage,
  ThresholdMetric,
  VentilatorySource,
} from "../lib/api";
import type { ThemeToken } from "../lib/theme";
import { formatIsoDay, timeWindowRangeLabels, todayIso, type TimeWindow } from "../lib/timeWindow";
import {
  HR_ZONE_REFERENCE_LABELS,
  isHrConventionConfigured,
  type HrZoneAnchors,
} from "../lib/zones";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import HrZoneDistribution from "./HrZoneDistribution.vue";
import HrZonesTable from "./HrZonesTable.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import NumericInput from "./NumericInput.vue";
import ThresholdHistoryChart from "./ThresholdHistoryChart.vue";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

type HrView = "zones" | "history";
type HrMaxMode = "observed" | "manual";

const EMPTY_HISTORY: ThresholdHistoryPage = { items: [], total: 0, page: 1, page_size: 10 };
const METRIC_LABELS: Partial<Record<ThresholdMetric, string>> = {
  hr_max: "HRmax",
  lthr: "LTHR",
  lt1_hr: "LT1 HR",
  lt2_hr: "LT2 HR",
  vt1_hr: "VT1 HR",
  vt2_hr: "VT2 HR",
};
const METRIC_COLORS: Partial<Record<ThresholdMetric, ThemeToken>> = {
  hr_max: "--data-negative",
  lthr: "--data-brand",
  lt1_hr: "--data-sky",
  lt2_hr: "--data-brand",
  vt1_hr: "--data-sky",
  vt2_hr: "--data-brand",
};

const props = withDefaults(
  defineProps<{
    hrZoneReference: HrZoneReference;
    anchors: HrZoneAnchors;
    storedHrSource?: HrSource | null;
    lthrSource?: LthrSource | null;
    lactateSource?: LactateSource | null;
    ventilatorySource?: VentilatorySource | null;
    observedHrMax?: number | null;
    observedBestDay?: string | null;
    observedLoading?: boolean;
    observedError?: string | null;
    estimateWindow: TimeWindow;
    historyWindow: TimeWindow;
    hrDistributionSeconds?: number[];
    hrDistributionLoading?: boolean;
    hrDistributionError?: string | null;
    events?: Partial<Record<ThresholdMetric, ThresholdEvent[]>>;
    history?: Partial<Record<ThresholdMetric, ThresholdHistoryPage>>;
    historyLoading?: boolean;
    historyError?: string | null;
    error?: string | null;
    saving?: boolean;
    deletingHistoryId?: number | null;
  }>(),
  {
    storedHrSource: null,
    lthrSource: null,
    lactateSource: null,
    ventilatorySource: null,
    observedHrMax: null,
    observedBestDay: null,
    observedLoading: false,
    observedError: null,
    hrDistributionSeconds: () => [],
    hrDistributionLoading: false,
    hrDistributionError: null,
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
  "update:hrZoneReference": [HrZoneReference];
  "update:estimateWindow": [TimeWindow];
  "update:historyWindow": [TimeWindow];
  save: [AthleteEditPayload];
  "history-page": [metric: ThresholdMetric, page: number];
  "delete-history": [ThresholdEvent];
}>();

const card = ref<InstanceType<typeof ExpandableCard> | null>(null);
const view = ref<HrView>("zones");
const effectiveOn = ref(todayIso());
const hrMaxMode = ref<HrMaxMode>(props.storedHrSource === "manual" ? "manual" : "observed");
const manualHrMax = ref<number | null>(props.anchors.hrMax ?? null);
const hrMaxDirty = ref(false);
const lthr = ref<number | null>(props.anchors.lthr ?? null);
const lthrMethod = ref<LthrSource>(props.lthrSource ?? "manual");
const lt1Hr = ref<number | null>(props.anchors.lt1Hr ?? null);
const lt2Hr = ref<number | null>(props.anchors.lt2Hr ?? null);
const vt1Hr = ref<number | null>(props.anchors.vt1Hr ?? null);
const vt2Hr = ref<number | null>(props.anchors.vt2Hr ?? null);
const lactateProtocol = ref<LactateSource>(props.lactateSource ?? "manual");
const ventilatoryProtocol = ref<VentilatorySource>(props.ventilatorySource ?? "manual");
const historyMetric = ref<ThresholdMetric>("hr_max");

const configured = computed(() => isHrConventionConfigured(props.hrZoneReference, props.anchors));
const estimateWindowModel = computed({
  get: () => props.estimateWindow,
  set: (next: TimeWindow) => {
    hrMaxDirty.value = true;
    emit("update:estimateWindow", next);
  },
});
const referenceOptions = computed(() =>
  (["esie", "coggan", "lactate", "ventilatory"] as HrZoneReference[]).map((value) => ({
    value,
    label: HR_ZONE_REFERENCE_LABELS[value],
  }))
);
const draftHrSource = computed<HrSource>(() => {
  if (hrMaxMode.value === "manual") return "manual";
  if (props.estimateWindow.preset === "3m") return "window_3m";
  if (props.estimateWindow.preset === "6m") return "window_6m";
  if (props.estimateWindow.preset === "1y") return "window_1y";
  return "observed";
});
const draftHrMax = computed(() =>
  hrMaxMode.value === "manual" ? manualHrMax.value : props.observedHrMax
);
const hrMaxChanged = computed(() => {
  const valueChanged = Math.round(draftHrMax.value ?? 0) !== Math.round(props.anchors.hrMax ?? 0);
  const sourceChanged =
    draftHrMax.value != null &&
    props.storedHrSource != null &&
    draftHrSource.value !== props.storedHrSource;
  return valueChanged || sourceChanged;
});
const conventionPopulated = computed(() => {
  if (props.hrZoneReference === "coggan") return lthr.value != null;
  if (props.hrZoneReference === "lactate") return lt1Hr.value != null || lt2Hr.value != null;
  if (props.hrZoneReference === "ventilatory") return vt1Hr.value != null || vt2Hr.value != null;
  return false;
});
const hrMaxSaveable = computed(() => {
  if (!validHrMax(draftHrMax.value)) return false;
  if (props.hrZoneReference === "esie") {
    return hrMaxDirty.value || hrMaxChanged.value || props.anchors.hrMax == null;
  }
  return hrMaxDirty.value;
});
const conventionError = computed(() => {
  if (props.hrZoneReference === "coggan") {
    return validSubMaxHr(lthr.value) ? null : "Enter LTHR between 40 and 240 bpm.";
  }
  if (props.hrZoneReference === "lactate") {
    if (!validSubMaxHr(lt1Hr.value) || !validSubMaxHr(lt2Hr.value)) {
      return "Enter LT1 HR and LT2 HR between 40 and 240 bpm.";
    }
    return lt1Hr.value >= lt2Hr.value ? "LT1 HR must be less than LT2 HR." : null;
  }
  if (props.hrZoneReference === "ventilatory") {
    if (!validSubMaxHr(vt1Hr.value) || !validSubMaxHr(vt2Hr.value)) {
      return "Enter VT1 HR and VT2 HR between 40 and 240 bpm.";
    }
    return vt1Hr.value >= vt2Hr.value ? "VT1 HR must be less than VT2 HR." : null;
  }
  return null;
});
const pairError = computed(() =>
  !conventionPopulated.value && hrMaxSaveable.value ? null : conventionError.value
);
const saveDisabled = computed(() => {
  if (props.saving || !effectiveOn.value) return true;
  if (props.hrZoneReference === "esie") return !hrMaxSaveable.value;
  if (conventionPopulated.value) return conventionError.value !== null;
  return !hrMaxSaveable.value;
});
const chartMetrics = computed(() => metricsForReference(props.hrZoneReference));
const activeMetrics = computed<ThresholdMetric[]>(() => [
  ...new Set<ThresholdMetric>(["hr_max", ...chartMetrics.value]),
]);
const activeHistory = computed(() => props.history[historyMetric.value] ?? EMPTY_HISTORY);
const chartSeries = computed(() =>
  chartMetrics.value.map((metric) => ({
    id: metric,
    label: METRIC_LABELS[metric] ?? metric,
    colorToken: METRIC_COLORS[metric] ?? "--data-brand",
    events: props.events[metric] ?? [],
  }))
);
const hrMaxModeOptions: MenuSelectOption[] = [
  { value: "observed", label: "Observed max" },
  { value: "manual", label: "Manual override" },
];
const lthrMethodOptions: MenuSelectOption[] = [
  { value: "lthr_20min", label: "20-min test" },
  { value: "lthr_30min", label: "30-min test" },
  { value: "field_test", label: "Field test" },
  { value: "tp", label: "TrainingPeaks" },
  { value: "manual", label: "Manual" },
];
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

function metricsForReference(reference: HrZoneReference): ThresholdMetric[] {
  switch (reference) {
    case "esie":
      return ["hr_max"];
    case "coggan":
      return ["lthr"];
    case "lactate":
      return ["lt1_hr", "lt2_hr"];
    case "ventilatory":
      return ["vt1_hr", "vt2_hr"];
  }
}

function validHrMax(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 100 && value <= 240;
}

function validSubMaxHr(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 40 && value <= 240;
}

function bpmLabel(value: number | null | undefined): string {
  return value == null ? "not set" : `${Math.round(value)} bpm`;
}

function metricLabel(metric: ThresholdMetric): string {
  return METRIC_LABELS[metric] ?? metric;
}

function setHrMaxMode(mode: HrMaxMode) {
  hrMaxMode.value = mode;
  hrMaxDirty.value = true;
}

function setManualHrMax(value: number | null) {
  manualHrMax.value = value;
  hrMaxDirty.value = true;
}

function selectReference(reference: HrZoneReference) {
  emit("update:hrZoneReference", reference);
  if (!isHrConventionConfigured(reference, props.anchors)) {
    view.value = "zones";
    card.value?.expand();
  }
}

function save() {
  if (saveDisabled.value) return;
  const payload: AthleteEditPayload = { threshold_effective_on: effectiveOn.value };
  if (hrMaxSaveable.value) {
    payload.hr_max_bpm = draftHrMax.value;
    payload.hr_source = draftHrSource.value;
  }
  if (conventionPopulated.value) {
    if (props.hrZoneReference === "coggan") {
      payload.lthr_bpm = lthr.value;
      payload.lthr_source = lthrMethod.value;
    } else if (props.hrZoneReference === "lactate") {
      payload.lt1_hr_bpm = lt1Hr.value;
      payload.lt1_hr_source = lactateProtocol.value;
      payload.lt2_hr_bpm = lt2Hr.value;
      payload.lt2_hr_source = lactateProtocol.value;
    } else if (props.hrZoneReference === "ventilatory") {
      payload.vt1_hr_bpm = vt1Hr.value;
      payload.vt1_hr_source = ventilatoryProtocol.value;
      payload.vt2_hr_bpm = vt2Hr.value;
      payload.vt2_hr_source = ventilatoryProtocol.value;
    }
  }
  emit("save", payload);
}

watch(
  () => props.hrZoneReference,
  () => {
    historyMetric.value = "hr_max";
  }
);
watch(
  () => [props.anchors.hrMax, props.storedHrSource] as const,
  () => {
    manualHrMax.value = props.anchors.hrMax ?? null;
    hrMaxMode.value = props.storedHrSource === "manual" ? "manual" : "observed";
    hrMaxDirty.value = false;
  }
);
watch(
  () => [props.anchors.lthr, props.lthrSource] as const,
  () => {
    lthr.value = props.anchors.lthr ?? null;
    lthrMethod.value = props.lthrSource ?? "manual";
  }
);
watch(
  () => [props.anchors.lt1Hr, props.anchors.lt2Hr, props.lactateSource] as const,
  () => {
    lt1Hr.value = props.anchors.lt1Hr ?? null;
    lt2Hr.value = props.anchors.lt2Hr ?? null;
    lactateProtocol.value = props.lactateSource ?? "manual";
  }
);
watch(
  () => [props.anchors.vt1Hr, props.anchors.vt2Hr, props.ventilatorySource] as const,
  () => {
    vt1Hr.value = props.anchors.vt1Hr ?? null;
    vt2Hr.value = props.anchors.vt2Hr ?? null;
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
  <div class="hr-thresholds">
    <ExpandableCard
      ref="card"
      title="Heart rate thresholds"
      icon="fa-solid fa-heart-pulse"
      @expanded="emit('expanded', $event)"
    >
      <template #actions>
        <div class="header-actions">
          <div
            class="segmented"
            role="tablist"
            aria-label="Heart rate zone reference"
            @keydown="onSegmentedKeydown"
          >
            <button
              v-for="option in referenceOptions"
              :id="`hr-ref-${option.value}`"
              :key="option.value"
              type="button"
              class="segmented-btn"
              :class="{ active: hrZoneReference === option.value }"
              role="tab"
              :tabindex="hrZoneReference === option.value ? 0 : -1"
              :aria-selected="hrZoneReference === option.value"
              :aria-controls="`hr-panel-${view}`"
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
          aria-label="Heart rate thresholds view"
          @keydown="onSegmentedKeydown"
        >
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
          <button
            id="hr-view-history"
            type="button"
            class="segmented-btn"
            :class="{ active: view === 'history' }"
            role="tab"
            :tabindex="view === 'history' ? 0 : -1"
            :aria-selected="view === 'history'"
            aria-controls="hr-panel-history"
            @click="view = 'history'"
          >
            History
          </button>
        </div>
      </div>

      <div
        v-if="view === 'zones'"
        id="hr-panel-zones"
        role="tabpanel"
        aria-labelledby="hr-view-zones"
      >
        <p v-if="!configured" class="state-line">
          Open See more and save the active anchors to display these zones.
        </p>
        <HrZonesTable
          v-else
          :reference="hrZoneReference"
          :anchors="anchors"
          :show-summary="false"
        />
      </div>
      <div v-else id="hr-panel-history" role="tabpanel" aria-labelledby="hr-view-history">
        <ThresholdHistoryChart
          :series="chartSeries"
          :window="historyWindow"
          unit="bpm"
          :storage-key="`profile-hr-thresholds-${hrZoneReference}`"
          resize-label="Resize heart rate threshold history height"
          @update:window="emit('update:historyWindow', $event)"
        />
      </div>

      <template #expandableContent>
        <div class="details">
          <section v-if="view === 'zones'" id="block-hr-max" data-block-key="hr-max" class="editor">
            <div class="section-heading">
              <h2>Set heart rate thresholds</h2>
              <div v-if="hrMaxMode === 'observed'" class="legend-frame" data-dropdown-anchor>
                <ChartLegendSelect
                  title="Time of interest"
                  :range="timeWindowRangeLabels(estimateWindow)"
                >
                  <TimeWindowSelect v-model="estimateWindowModel" />
                </ChartLegendSelect>
              </div>
            </div>

            <div class="hr-max-grid">
              <div class="hr-max-editor">
                <h3>HRmax</h3>
                <label class="field">
                  <span>Mode</span>
                  <MenuSelect
                    :model-value="hrMaxMode"
                    aria-label="HRmax mode"
                    :options="hrMaxModeOptions"
                    align="left"
                    @update:model-value="setHrMaxMode($event as HrMaxMode)"
                  />
                </label>
                <template v-if="hrMaxMode === 'observed'">
                  <p v-if="observedLoading" class="state-line">Loading observed max…</p>
                  <p v-else-if="observedError" class="state-line error" role="alert">
                    {{ observedError }}
                  </p>
                  <p v-else class="observed">
                    Observed max <strong>{{ bpmLabel(observedHrMax) }}</strong>
                    <span v-if="observedBestDay"> on {{ formatIsoDay(observedBestDay) }}</span>
                  </p>
                </template>
                <label v-else class="field">
                  <span>Manual HRmax</span>
                  <span class="input-unit">
                    <NumericInput
                      :model-value="manualHrMax"
                      @update:model-value="setManualHrMax"
                      integer
                      :min="100"
                      :max="240"
                      required
                      aria-label="Manual HRmax (bpm)"
                    />
                    <span>bpm</span>
                  </span>
                </label>
              </div>
              <HrZoneDistribution
                :seconds-per-bpm="hrDistributionSeconds"
                :hr-max="draftHrMax ?? anchors.hrMax ?? null"
                :loading="hrDistributionLoading"
                :error="hrDistributionError"
              />
            </div>

            <div v-if="hrZoneReference === 'coggan'" class="convention-fields">
              <label class="field">
                <span>LTHR</span>
                <span class="input-unit">
                  <NumericInput
                    v-model="lthr"
                    integer
                    :min="40"
                    :max="240"
                    required
                    aria-label="LTHR (bpm)"
                  />
                  <span>bpm</span>
                </span>
              </label>
              <label class="field">
                <span>Method</span>
                <MenuSelect
                  :model-value="lthrMethod"
                  aria-label="LTHR method"
                  :options="lthrMethodOptions"
                  align="left"
                  @update:model-value="lthrMethod = $event as LthrSource"
                />
              </label>
            </div>

            <div v-else-if="hrZoneReference === 'lactate'" class="convention-fields">
              <label class="field method-field">
                <span>Protocol</span>
                <MenuSelect
                  :model-value="lactateProtocol"
                  aria-label="Lactate HR protocol"
                  :options="lactateProtocolOptions"
                  align="left"
                  @update:model-value="lactateProtocol = $event as LactateSource"
                />
              </label>
              <label class="field">
                <span>LT1 HR</span>
                <span class="input-unit">
                  <NumericInput
                    v-model="lt1Hr"
                    integer
                    :min="40"
                    :max="240"
                    required
                    aria-label="LT1 HR (bpm)"
                  />
                  <span>bpm</span>
                </span>
              </label>
              <label class="field">
                <span>LT2 HR</span>
                <span class="input-unit">
                  <NumericInput
                    v-model="lt2Hr"
                    integer
                    :min="40"
                    :max="240"
                    required
                    aria-label="LT2 HR (bpm)"
                  />
                  <span>bpm</span>
                </span>
              </label>
            </div>

            <div v-else-if="hrZoneReference === 'ventilatory'" class="convention-fields">
              <label class="field method-field">
                <span>Protocol</span>
                <MenuSelect
                  :model-value="ventilatoryProtocol"
                  aria-label="Ventilatory HR protocol"
                  :options="ventilatoryProtocolOptions"
                  align="left"
                  @update:model-value="ventilatoryProtocol = $event as VentilatorySource"
                />
              </label>
              <label class="field">
                <span>VT1 HR</span>
                <span class="input-unit">
                  <NumericInput
                    v-model="vt1Hr"
                    integer
                    :min="40"
                    :max="240"
                    required
                    aria-label="VT1 HR (bpm)"
                  />
                  <span>bpm</span>
                </span>
              </label>
              <label class="field">
                <span>VT2 HR</span>
                <span class="input-unit">
                  <NumericInput
                    v-model="vt2Hr"
                    integer
                    :min="40"
                    :max="240"
                    required
                    aria-label="VT2 HR (bpm)"
                  />
                  <span>bpm</span>
                </span>
              </label>
            </div>
            <p v-if="pairError" class="field-error" role="alert">{{ pairError }}</p>

            <div class="save-row">
              <label class="field">
                <span>Effective from</span>
                <input
                  v-model="effectiveOn"
                  type="date"
                  :max="todayIso()"
                  required
                  aria-label="HR thresholds effective date"
                />
              </label>
              <button type="button" class="save" :disabled="saveDisabled" @click="save">
                {{ saving ? "Saving…" : "Save" }}
              </button>
            </div>
          </section>

          <section
            v-else
            id="block-heart-rate-history"
            data-block-key="heart-rate-history"
            class="history"
          >
            <div class="section-heading">
              <h2>History</h2>
              <div
                v-if="activeMetrics.length > 1"
                class="segmented"
                role="tablist"
                aria-label="Heart rate history metric"
                @keydown="onSegmentedKeydown"
              >
                <button
                  v-for="metric in activeMetrics"
                  :id="`hr-history-${metric}`"
                  :key="metric"
                  type="button"
                  class="segmented-btn"
                  :class="{ active: historyMetric === metric }"
                  role="tab"
                  :tabindex="historyMetric === metric ? 0 : -1"
                  :aria-selected="historyMetric === metric"
                  aria-controls="hr-history-table"
                  @click="historyMetric = metric"
                >
                  {{ metricLabel(metric) }}
                </button>
              </div>
            </div>
            <div
              id="hr-history-table"
              :role="activeMetrics.length > 1 ? 'tabpanel' : undefined"
              :aria-labelledby="
                activeMetrics.length > 1 ? `hr-history-${historyMetric}` : undefined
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
.hr-thresholds {
  min-width: 0;

  .header-actions,
  .save-row,
  .input-unit,
  .section-heading,
  .convention-fields {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
  }

  .header-actions {
    justify-content: flex-end;
    gap: var(--numbers-8) var(--numbers-12);
  }

  .convention-fields {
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
  .history,
  .hr-max-editor {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  h2,
  h3 {
    margin: 0;
    color: var(--content-primary);
    font-weight: var(--font-weight-semibold);
  }

  h2 {
    font-size: var(--text-size-section-title);
  }

  h3 {
    font-size: var(--text-size-body);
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

  .hr-max-grid {
    display: grid;
    align-items: start;
    gap: var(--numbers-12);
    grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
  }

  .hr-max-editor,
  .convention-fields {
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-tertiary);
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

  .observed,
  .state-line {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .state-line.error,
  .field-error {
    color: var(--content-negative);
  }

  .field-error {
    margin: 0;
    font-size: var(--text-size-supporting);
  }

  .save-row {
    align-items: flex-end;
    gap: var(--numbers-12);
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

  @media (width <= 1024px) {
    .hr-max-grid {
      grid-template-columns: 1fr;
    }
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
