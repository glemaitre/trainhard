<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { AthleteFtp, AthleteMap, FtpMethod, FtpSource, MapSource } from "../lib/api";
import { MAP_FROM_FTP_RATIO } from "../lib/zones";
import ExpandableCard from "./ExpandableCard.vue";
import FtpChart from "./FtpChart.vue";
import MapChart from "./MapChart.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import ZonesTable from "./ZonesTable.vue";

const FTP_METHOD_LABELS: Record<FtpMethod, string> = {
  ftp_20min: "20-min × 0.95",
  ftp_60min: "60-min direct",
  ftp_cp2: "CP (2-param)",
  ftp_cp3: "CP (3-param Morton)",
};

type EstimatePeriod = "3m" | "6m" | "1y" | "all";
const ESTIMATE_PERIOD_OPTIONS: MenuSelectOption[] = [
  { value: "3m", label: "Last 3 months" },
  { value: "6m", label: "Last 6 months" },
  { value: "1y", label: "Last 12 months" },
  { value: "all", label: "All time" },
];

const props = defineProps<{
  storedFtp: number | null;
  storedMap: number | null;
  storedFtpSource: FtpSource | null;
  storedMapSource: MapSource | null;
  ftpData: AthleteFtp | null;
  mapData: AthleteMap | null;
  ftpLoading: boolean;
  mapLoading: boolean;
  ftpError: string | null;
  mapError: string | null;
  tpFtp: number | null;
  estimatePeriod: EstimatePeriod;
  saving?: boolean;
}>();

const emit = defineEmits<{
  "update:estimatePeriod": [EstimatePeriod];
  save: [
    {
      ftp_watts: number | null;
      map_watts: number | null;
      ftp_source: FtpSource | null;
      map_source: MapSource | null;
    },
  ];
}>();

const ftpSource = ref<FtpSource | null>(props.storedFtpSource);
const mapSource = ref<MapSource>(props.storedMapSource ?? "estimate");
const ftpManual = ref<number | null>(props.storedFtpSource === "manual" ? props.storedFtp : null);
const mapManual = ref<number | null>(props.storedMapSource === "manual" ? props.storedMap : null);

watch(
  () => [props.storedFtp, props.storedMap, props.storedFtpSource, props.storedMapSource] as const,
  () => {
    ftpSource.value = props.storedFtpSource;
    mapSource.value = props.storedMapSource ?? "estimate";
    ftpManual.value = props.storedFtpSource === "manual" ? props.storedFtp : ftpManual.value;
    mapManual.value = props.storedMapSource === "manual" ? props.storedMap : mapManual.value;
  }
);

const availableFtpMethods = computed<FtpMethod[]>(() => {
  const d = props.ftpData;
  if (!d) return [];
  const all: FtpMethod[] = ["ftp_20min", "ftp_60min", "ftp_cp2", "ftp_cp3"];
  return all.filter((m) => d[m] != null);
});

const draftFtp = computed<number | null>(() => {
  const source = ftpSource.value;
  if (source === null) return null;
  if (source === "manual") {
    return ftpManual.value && ftpManual.value > 0 ? ftpManual.value : null;
  }
  if (source === "tp") return props.tpFtp;
  return props.ftpData?.[source] ?? null;
});

const draftMap = computed<number | null>(() => {
  const source = mapSource.value;
  if (source === "manual") {
    return mapManual.value && mapManual.value > 0 ? mapManual.value : null;
  }
  if (source === "ftp") {
    return draftFtp.value != null ? draftFtp.value / MAP_FROM_FTP_RATIO : null;
  }
  return props.mapData?.map_power ?? null;
});

const storedDiffers = computed(() => {
  const ftpChanged =
    Math.round(draftFtp.value ?? 0) !== Math.round(props.storedFtp ?? 0) ||
    ftpSource.value !== props.storedFtpSource;
  const mapChanged =
    Math.round(draftMap.value ?? 0) !== Math.round(props.storedMap ?? 0) ||
    mapSource.value !== (props.storedMapSource ?? "estimate");
  return ftpChanged || mapChanged;
});

const ftpSourceOptions = computed<MenuSelectOption[]>(() => [
  ...availableFtpMethods.value.map((method) => ({
    value: method,
    label:
      props.ftpData?.[method] != null
        ? `${FTP_METHOD_LABELS[method]} (${Math.round(props.ftpData[method]!)} W)`
        : FTP_METHOD_LABELS[method],
  })),
  {
    value: "tp",
    label:
      props.tpFtp != null
        ? `TrainingPeaks zones (${Math.round(props.tpFtp)} W)`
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
        ? `Pinot & Grappe (${Math.round(props.mapData.map_power)} W)`
        : "Pinot & Grappe",
  },
  {
    value: "ftp",
    label:
      draftFtp.value != null
        ? `FTP / 0.79 (${Math.round(draftFtp.value / MAP_FROM_FTP_RATIO)} W)`
        : "FTP / 0.79",
    disabled: draftFtp.value === null,
  },
  { value: "manual", label: "Manual override…" },
]);

function save() {
  emit("save", {
    ftp_watts: draftFtp.value,
    map_watts: draftMap.value,
    ftp_source: ftpSource.value,
    map_source: mapSource.value,
  });
}
</script>

<template>
  <ExpandableCard title="Power zones" icon="fa-solid fa-layer-group">
    <template v-if="storedFtp != null || storedMap != null" #title-extra>
      <span class="pills">
        <span v-if="storedFtp != null" class="pill">FTP {{ Math.round(storedFtp) }} W</span>
        <span v-if="storedMap != null" class="pill">MAP {{ Math.round(storedMap) }} W</span>
      </span>
    </template>

    <ZonesTable :ftp="storedFtp" :map="storedMap" />

    <template #expandableContent>
      <div class="define">
        <p class="lead">
          Confirm MAP and FTP from the estimators below. The zone table uses the saved values until
          you save a new choice.
        </p>

        <MenuSelect
          :model-value="estimatePeriod"
          label="Estimate window"
          :options="ESTIMATE_PERIOD_OPTIONS"
          align="left"
          @update:model-value="emit('update:estimatePeriod', $event as EstimatePeriod)"
        />

        <div class="sources">
          <div class="period">
            <MenuSelect
              :model-value="ftpSource ?? ''"
              label="FTP from"
              placeholder="Choose a method…"
              :options="ftpSourceOptions"
              align="left"
              @update:model-value="ftpSource = $event as FtpSource"
            />
            <input
              v-if="ftpSource === 'manual'"
              v-model.number="ftpManual"
              type="number"
              min="50"
              max="600"
              step="1"
              class="manual-input"
              aria-label="Manual FTP (W)"
            />
            <span v-if="ftpSource === 'manual'" class="manual-unit">W</span>
          </div>
          <div class="period">
            <MenuSelect
              :model-value="mapSource"
              label="MAP from"
              :options="mapSourceOptions"
              align="left"
              @update:model-value="mapSource = $event as MapSource"
            />
            <input
              v-if="mapSource === 'manual'"
              v-model.number="mapManual"
              type="number"
              min="100"
              max="800"
              step="1"
              class="manual-input"
              aria-label="Manual MAP (W)"
            />
            <span v-if="mapSource === 'manual'" class="manual-unit">W</span>
          </div>
        </div>

        <p v-if="storedDiffers && (draftFtp != null || draftMap != null)" class="hint">
          Draft FTP {{ draftFtp != null ? `${Math.round(draftFtp)} W` : "—" }} · MAP
          {{ draftMap != null ? `${Math.round(draftMap)} W` : "—" }} — not saved yet.
        </p>

        <div class="charts">
          <div>
            <h3>FTP estimators</h3>
            <p v-if="ftpLoading" class="state-line">Loading FTP estimate…</p>
            <p v-else-if="ftpError" class="state-line error">{{ ftpError }}</p>
            <FtpChart v-else-if="ftpData && ftpData.fit_points.length >= 2" :data="ftpData" />
            <p v-else class="state-line">
              Not enough record powers in the 3 – 20 min window to fit a CP model.
            </p>
          </div>
          <div>
            <h3>MAP (Pinot &amp; Grappe 2014)</h3>
            <p v-if="mapLoading" class="state-line">Loading MAP regression…</p>
            <p v-else-if="mapError" class="state-line error">{{ mapError }}</p>
            <MapChart v-else-if="mapData && mapData.fit_points.length >= 3" :data="mapData" />
            <p v-else class="state-line">
              Not enough record powers in the 10 min – 4 h window to fit the regression.
            </p>
          </div>
        </div>

        <div class="save-row">
          <button type="button" class="save" :disabled="saving" @click="save">
            {{ saving ? "Saving…" : "Save MAP and FTP" }}
          </button>
        </div>
      </div>
    </template>
  </ExpandableCard>
</template>

<style scoped>
.pills {
  display: inline-flex;
  flex-wrap: wrap;
  margin-left: 0.5rem;
  gap: 0.35rem;
}

.pill {
  display: inline-flex;
  padding: 0.15rem 0.45rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  font-weight: var(--font-weight-semibold);
}

.define {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}

.lead,
.hint,
.state-line {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.state-line.error {
  color: var(--content-negative);
}

.sources {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem 1rem;
}

.period {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}

.manual-input {
  width: 5rem;
  padding: 0.3rem 0.4rem;
  border: 1px solid var(--border-secondary);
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

.charts {
  display: flex;
  flex-direction: column;
  gap: 1.1rem;
}

.charts h3 {
  margin: 0 0 0.45rem;
  color: var(--content-primary);
  font-size: var(--text-size-chart-title);
  font-weight: var(--font-weight-semibold);
}

.save-row {
  display: flex;
  justify-content: flex-end;
}

.save {
  padding: 0.4rem 0.75rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--color-brand);
  color: var(--content-inverse);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-semibold);
}

.save:disabled {
  cursor: not-allowed;
  opacity: 0.65;
}
</style>
