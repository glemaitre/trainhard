<script setup lang="ts">
import { computed, ref } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  LogarithmicScale,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import { useTheme } from "../composables/useTheme";
import type {
  AthleteEditPayload,
  CapacityProfile,
  CpetStagePayload,
  LabTest,
  LabTestCreatePayload,
  LabTestType,
  LactateStagePayload,
  ParameterEstimate,
  ParameterSource,
  PhysiologyModel,
} from "../lib/api";
import { fmtDecimal, fmtDurationShort, fmtPower, hasPositiveWeight } from "../lib/format";
import { readThemeToken } from "../lib/theme";
import { formatIsoDay, timeWindowRangeLabels, todayIso, type TimeWindow } from "../lib/timeWindow";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ExpandableCard from "./ExpandableCard.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

ChartJS.register(
  CategoryScale,
  LinearScale,
  LogarithmicScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Filler
);

const props = withDefaults(
  defineProps<{
    model: PhysiologyModel | null;
    labTests?: LabTest[];
    window: TimeWindow;
    perKg: boolean;
    weightKg: number | null;
    loading?: boolean;
    error?: string | null;
    savingLabTest?: boolean;
    deletingLabTestId?: number | null;
    applyingThresholds?: boolean;
    actionError?: string | null;
  }>(),
  {
    labTests: () => [],
    loading: false,
    error: null,
    savingLabTest: false,
    deletingLabTestId: null,
    applyingThresholds: false,
    actionError: null,
  }
);

const emit = defineEmits<{
  expanded: [boolean];
  "update:window": [TimeWindow];
  "update:perKg": [boolean];
  "apply-thresholds": [AthleteEditPayload];
  "create-lab-test": [LabTestCreatePayload];
  "delete-lab-test": [LabTest];
}>();

const { resolved } = useTheme();

const card = ref<InstanceType<typeof ExpandableCard> | null>(null);
const labType = ref<LabTestType>("lactate_step");
const testedOn = ref(todayIso());
const protocol = ref("");
const notes = ref("");
const formError = ref<string | null>(null);
const sprintPower = ref<number | null>(null);
const sprintDuration = ref<number | null>(15);
const sprintDelta = ref<number | null>(null);
const vo2Max = ref<number | null>(null);

interface LactateDraftRow {
  id: number;
  power_watts: number | null;
  lactate_mmol_l: number | null;
  duration_s: number | null;
  hr_bpm: number | null;
}

interface CpetDraftRow {
  id: number;
  power_watts: number | null;
  vo2_ml_min: number | null;
  vco2_ml_min: number | null;
  hr_bpm: number | null;
}

let nextRowId = 5;
const lactateRows = ref<LactateDraftRow[]>([
  { id: 1, power_watts: null, lactate_mmol_l: null, duration_s: 180, hr_bpm: null },
  { id: 2, power_watts: null, lactate_mmol_l: null, duration_s: 180, hr_bpm: null },
  { id: 3, power_watts: null, lactate_mmol_l: null, duration_s: 180, hr_bpm: null },
]);
const cpetRows = ref<CpetDraftRow[]>([
  { id: 4, power_watts: null, vo2_ml_min: null, vco2_ml_min: null, hr_bpm: null },
  { id: 5, power_watts: null, vo2_ml_min: null, vco2_ml_min: null, hr_bpm: null },
]);

const profile = computed<CapacityProfile | null>(() => props.model?.profile ?? null);
const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const windowModel = computed({
  get: () => props.window,
  set: (next: TimeWindow) => emit("update:window", next),
});
const calibration = computed(() => {
  const current = profile.value;
  if (!current) return null;
  return {
    label: `Level ${current.calibration_level} · ${current.calibration_label}`,
    class:
      current.calibration_level === 1
        ? "warning"
        : current.calibration_level === 2
          ? "info"
          : "positive",
  };
});
const warnings = computed(() => [
  ...new Set([...(props.model?.warnings ?? []), ...(props.model?.profile?.warnings ?? [])]),
]);
const chartTheme = computed(() => {
  void resolved.value;
  return {
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    ink: readThemeToken("--data-ink"),
    brand: readThemeToken("--data-brand"),
    sky: readThemeToken("--data-sky"),
    skyFill: readThemeToken("--data-sky-muted"),
    purple: readThemeToken("--data-purple"),
    purpleFill: readThemeToken("--data-purple-muted"),
    negative: readThemeToken("--data-negative"),
    negativeFill: readThemeToken("--data-negative-fill-soft"),
  };
});

const sourceLabels: Record<ParameterSource, string> = {
  measured: "Measured",
  prior_guided: "Prior-guided",
  power_fit: "Power fit",
  derived: "Derived",
};

const capacityBoxes = computed(() => {
  const current = profile.value;
  if (!current) return [];
  const durability = current.durability;
  return [
    {
      key: "alactic",
      title: "Alactic (PCr)",
      primary: withStderr(current.p_max, scaledPower),
      secondary: `E_alac ${scaledEnergy(current.e_alac_kj.value)} · W′ ${scaledEnergy(current.w_prime_kj.value)}`,
      source: current.p_max.source,
    },
    {
      key: "lactic",
      title: "Lactic (Glycolytic)",
      primary: withStderr(current.vlamax_mmol_l_s, (value) => `${fmtDecimal(value, 2)} mmol/(L·s)`),
      secondary: `W′ ${scaledEnergy(current.w_prime_kj.value)} · Pmax ${scaledPower(current.p_max.value)}`,
      source: current.vlamax_mmol_l_s.source,
    },
    {
      key: "aerobic",
      title: "Aerobic Ceiling",
      primary: `CP ${withStderr(current.cp, scaledPower)} · MAP ${scaledPower(current.map_watts.value)}`,
      secondary: `VO₂max ${current.vo2_max_ml_min_kg ? `${fmtDecimal(current.vo2_max_ml_min_kg.value, 1)} mL/(min·kg)` : "—"} · GE ${(current.gross_efficiency.value * 100).toFixed(1)}%`,
      source: current.cp.source,
    },
    {
      key: "thresholds",
      title: "Thresholds",
      primary: `LT1 ${scaledPower(current.lt1.value)} · LT2 ${withStderr(current.lt2, scaledPower)}`,
      secondary: `FatMax ${withStderr(current.fatmax, scaledPower)} · FTP ${scaledPower(current.ftp.value)}`,
      source: current.lt2.source,
    },
    {
      key: "durability",
      title: "Durability",
      primary: durability
        ? `CP −${fmtDecimal(durability.cp_drop_15_kj_kg_pct, 1)}% / 15 kJ/kg${current.cp.stderr == null ? "" : ` · CP ±${scaledPower(current.cp.stderr)}`}`
        : "No decay fit",
      secondary: durability
        ? `W′ −${fmtDecimal(durability.w_prime_drop_15_kj_kg_pct, 1)}% · ${durability.sample_levels} levels`
        : "Fresh curve only",
      source: current.cp.source,
    },
  ];
});

const decompositionData = computed<ChartData<"line">>(() => {
  void chartTheme.value;
  const points = props.model?.decomposition ?? [];
  const scale = (value: number) =>
    displayPerKg.value && hasPositiveWeight(props.weightKg) ? value / props.weightKg : value;
  const xy = (
    key:
      | "aerobic_watts"
      | "lactic_watts"
      | "alactic_watts"
      | "total_watts"
      | "ci_low_watts"
      | "ci_high_watts"
  ) => points.map((point) => ({ x: point.duration_s, y: scale(point[key]) }));
  const energy = points.map((point) => ({
    x: point.duration_s,
    aerobic: scale(point.aerobic_watts),
    lactic: scale(point.aerobic_watts + point.lactic_watts),
    alactic: scale(point.aerobic_watts + point.lactic_watts + point.alactic_watts),
    rawAerobic: scale(point.aerobic_watts),
    rawLactic: scale(point.lactic_watts),
    rawAlactic: scale(point.alactic_watts),
  }));
  return {
    datasets: [
      {
        label: "Aerobic",
        data: energy.map((point) => ({
          x: point.x,
          y: point.aerobic,
          rawValue: point.rawAerobic,
        })),
        borderColor: chartTheme.value.sky,
        backgroundColor: chartTheme.value.skyFill,
        fill: "origin",
        pointRadius: 0,
        borderWidth: 1.4,
      },
      {
        label: "Lactic",
        data: energy.map((point) => ({
          x: point.x,
          y: point.lactic,
          rawValue: point.rawLactic,
        })),
        borderColor: chartTheme.value.purple,
        backgroundColor: chartTheme.value.purpleFill,
        fill: "-1",
        pointRadius: 0,
        borderWidth: 1.4,
      },
      {
        label: "Alactic",
        data: energy.map((point) => ({
          x: point.x,
          y: point.alactic,
          rawValue: point.rawAlactic,
        })),
        borderColor: chartTheme.value.negative,
        backgroundColor: chartTheme.value.negativeFill,
        fill: "-1",
        pointRadius: 0,
        borderWidth: 1.4,
      },
      {
        label: "CI lower",
        data: xy("ci_low_watts"),
        borderColor: "transparent",
        backgroundColor: "transparent",
        fill: false,
        pointRadius: 0,
      },
      {
        label: "±CI",
        data: xy("ci_high_watts"),
        borderColor: "transparent",
        backgroundColor: chartTheme.value.grid,
        fill: "-1",
        pointRadius: 0,
      },
      {
        label: "Total fitted",
        data: xy("total_watts"),
        borderColor: chartTheme.value.ink,
        backgroundColor: "transparent",
        fill: false,
        pointRadius: 0,
        borderWidth: 2,
      },
      {
        label: "Observed MMP",
        data: (props.model?.observed_points ?? []).map((point) => ({
          x: point.duration_s,
          y: scale(point.max_power),
        })),
        borderColor: chartTheme.value.brand,
        backgroundColor: chartTheme.value.brand,
        showLine: false,
        pointRadius: 3,
      },
    ],
  };
});

const durabilityData = computed<ChartData<"line">>(() => {
  void chartTheme.value;
  const colors = [
    chartTheme.value.brand,
    chartTheme.value.sky,
    chartTheme.value.purple,
    chartTheme.value.negative,
  ];
  const scale = (value: number) =>
    displayPerKg.value && hasPositiveWeight(props.weightKg) ? value / props.weightKg : value;
  return {
    datasets: (props.model?.durability_curves ?? []).map((series, index) => ({
      label: series.work_kj_kg === 0 ? "Fresh 0 kJ/kg" : `${series.work_kj_kg} kJ/kg`,
      data: series.points.map((point) => ({ x: point.duration_s, y: scale(point.power_watts) })),
      borderColor: colors[index % colors.length],
      backgroundColor: "transparent",
      fill: false,
      pointRadius: 1.5,
      borderWidth: 1.8,
      tension: 0.25,
    })),
  };
});

const decompositionOptions = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "index", intersect: false },
  scales: {
    x: {
      type: "logarithmic",
      title: { display: true, text: "Duration", color: chartTheme.value.axis },
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.axis,
        callback: (value) => {
          const labels: Record<number, string> = {
            1: "1s",
            5: "5s",
            30: "30s",
            180: "3m",
            600: "10m",
            1800: "30m",
            3600: "1h",
            14400: "4h",
          };
          return labels[Number(value)] ?? "";
        },
      },
    },
    y: {
      beginAtZero: true,
      title: {
        display: true,
        text: `Power (${displayPerKg.value ? "W/kg" : "W"})`,
        color: chartTheme.value.axis,
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axis },
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtDurationShort(items[0].parsed.x ?? 0),
        label: (context: TooltipItem<"line">) => {
          const rawValue = (context.raw as { rawValue?: number } | undefined)?.rawValue;
          const value = typeof rawValue === "number" ? rawValue : context.parsed.y;
          return `${context.dataset.label}: ${fmtPower(value, displayPerKg.value)}`;
        },
      },
    },
  },
}));

const durabilityOptions = computed<ChartOptions<"line">>(() => ({
  ...decompositionOptions.value,
  scales: {
    ...decompositionOptions.value.scales,
    x: {
      ...decompositionOptions.value.scales?.x,
      ticks: {
        color: chartTheme.value.axis,
        callback: (value) => {
          const labels: Record<number, string> = {
            60: "1m",
            300: "5m",
            600: "10m",
            1800: "30m",
            3600: "1h",
          };
          return labels[Number(value)] ?? "";
        },
      },
    },
  },
}));

const coachingRows = computed(() => {
  const current = profile.value;
  if (!current) return [];
  return [
    { label: "FatMax", value: withStderr(current.fatmax, scaledPower) },
    { label: "LT1 / VT1", value: withStderr(current.lt1, scaledPower) },
    {
      label: "LT2 / MLSS / CP",
      value: `${withStderr(current.lt2, scaledPower)} / ${withStderr(current.cp, scaledPower)}`,
    },
    {
      label: "MAP (at T_MAP)",
      value: `${withStderr(current.map_watts, scaledPower)} @ ${fmtDurationShort(current.t_map_s)}`,
    },
    {
      label: "Gross Efficiency",
      value: withStderr(current.gross_efficiency, (value) => `${(value * 100).toFixed(1)}%`),
    },
    {
      label: "CHO @ LT2 (g/h)",
      value:
        current.cho_g_per_h_at_lt2 == null
          ? "—"
          : `${fmtDecimal(current.cho_g_per_h_at_lt2, 1)} g/h`,
    },
    { label: "Model R²", value: current.r_squared.toFixed(3) },
  ];
});

function scaledPower(value: number | null): string {
  if (value == null) return "—";
  const scaled =
    displayPerKg.value && hasPositiveWeight(props.weightKg) ? value / props.weightKg : value;
  return `${fmtDecimal(scaled, 2)} ${displayPerKg.value ? "W/kg" : "W"}`;
}

function scaledEnergy(value: number | null): string {
  if (value == null) return "—";
  const scaled =
    displayPerKg.value && hasPositiveWeight(props.weightKg)
      ? (value * 1000) / props.weightKg
      : value;
  return `${fmtDecimal(scaled, 2)} ${displayPerKg.value ? "J/kg" : "kJ"}`;
}

function withStderr(estimate: ParameterEstimate, format: (value: number) => string): string {
  const base = format(estimate.value);
  return estimate.stderr == null ? base : `${base} ±${format(estimate.stderr)}`;
}

function emptyLactateRow(): LactateDraftRow {
  nextRowId += 1;
  return { id: nextRowId, power_watts: null, lactate_mmol_l: null, duration_s: 180, hr_bpm: null };
}

function emptyCpetRow(): CpetDraftRow {
  nextRowId += 1;
  return { id: nextRowId, power_watts: null, vo2_ml_min: null, vco2_ml_min: null, hr_bpm: null };
}

function applyThresholds() {
  const current = profile.value;
  if (!current) return;
  const lt1 = Math.round(current.lt1.value);
  const lt2 = Math.round(current.lt2.value);
  const payload: AthleteEditPayload = {
    ftp_watts: Math.round(current.ftp.value),
    ftp_source: "manual",
    map_watts: Math.round(current.map_watts.value),
    map_source: "manual",
    lt2_watts: lt2,
    lt2_watts_source: "manual",
    threshold_effective_on: todayIso(),
  };
  if (lt1 < lt2) {
    payload.lt1_watts = lt1;
    payload.lt1_watts_source = "manual";
  }
  emit("apply-thresholds", payload);
}

function selectLabType(next: LabTestType) {
  labType.value = next;
  formError.value = null;
}

function addStage() {
  if (labType.value === "lactate_step") lactateRows.value.push(emptyLactateRow());
  else cpetRows.value.push(emptyCpetRow());
}

function removeStage(index: number) {
  if (labType.value === "lactate_step") lactateRows.value.splice(index, 1);
  else cpetRows.value.splice(index, 1);
}

function toOptNum(value: unknown): number | null {
  if (value === "" || value == null) return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function inRange(
  value: unknown,
  minimum: number,
  maximum: number,
  integer = false
): value is number {
  const numeric = toOptNum(value);
  return (
    numeric != null &&
    numeric >= minimum &&
    numeric <= maximum &&
    (!integer || Number.isInteger(numeric))
  );
}

function positiveInRange(value: unknown, maximum: number): value is number {
  return inRange(value, Number.EPSILON, maximum);
}

function optionalInRange(value: unknown, minimum: number, maximum: number): boolean {
  return toOptNum(value) == null || inRange(value, minimum, maximum);
}

function lactatePayload(): LactateStagePayload[] {
  const stages: LactateStagePayload[] = [];
  for (const row of lactateRows.value) {
    const power = toOptNum(row.power_watts);
    const lactate = toOptNum(row.lactate_mmol_l);
    const duration = toOptNum(row.duration_s);
    const hr = toOptNum(row.hr_bpm);
    const touched =
      power != null || lactate != null || hr != null || (duration != null && duration !== 180);
    if (!touched) continue;
    if (
      !positiveInRange(power, 2500) ||
      !inRange(lactate, 0, 30) ||
      (duration != null && !inRange(duration, 30, 3600, true)) ||
      !optionalInRange(hr, 40, 240)
    ) {
      throw new Error("Check lactate stage power, lactate, duration, and HR bounds.");
    }
    stages.push({
      power_watts: power,
      lactate_mmol_l: lactate,
      duration_s: duration ?? 180,
      hr_bpm: hr,
    });
  }
  return stages;
}

function cpetPayload(): CpetStagePayload[] {
  const stages: CpetStagePayload[] = [];
  for (const row of cpetRows.value) {
    const power = toOptNum(row.power_watts);
    const vo2 = toOptNum(row.vo2_ml_min);
    const vco2 = toOptNum(row.vco2_ml_min);
    const hr = toOptNum(row.hr_bpm);
    const touched = power != null || vo2 != null || vco2 != null || hr != null;
    if (!touched) continue;
    if (
      !positiveInRange(power, 2500) ||
      !positiveInRange(vo2, 9000) ||
      (vo2 != null && vo2 <= 200) ||
      !optionalInRange(vco2, 100, 9000) ||
      (vco2 != null && vco2 <= 100) ||
      !optionalInRange(hr, 40, 240)
    ) {
      throw new Error("Check CPET stage power, VO₂, VCO₂, and HR bounds.");
    }
    stages.push({
      power_watts: power,
      vo2_ml_min: vo2,
      vco2_ml_min: vco2,
      hr_bpm: hr,
    });
  }
  return stages;
}

function resetDraft() {
  testedOn.value = todayIso();
  protocol.value = "";
  notes.value = "";
  lactateRows.value = [emptyLactateRow(), emptyLactateRow(), emptyLactateRow()];
  cpetRows.value = [emptyCpetRow(), emptyCpetRow()];
  sprintPower.value = null;
  sprintDuration.value = 15;
  sprintDelta.value = null;
  vo2Max.value = null;
  formError.value = null;
}

function submitLabTest() {
  formError.value = null;
  try {
    if (!testedOn.value || testedOn.value > todayIso()) {
      throw new Error("Choose a tested-on date no later than today.");
    }
    if (protocol.value.length > 64 || notes.value.length > 1000) {
      throw new Error("Protocol or notes is too long.");
    }

    const base: LabTestCreatePayload = {
      tested_on: testedOn.value,
      test_type: labType.value,
      protocol: protocol.value.trim() || null,
      stages: [],
      notes: notes.value.trim() || null,
    };
    if (labType.value === "lactate_step") {
      const power = toOptNum(sprintPower.value);
      const duration = toOptNum(sprintDuration.value);
      const delta = toOptNum(sprintDelta.value);
      if (
        !optionalInRange(power, 0, 3000) ||
        (power != null && power <= 0) ||
        !optionalInRange(duration, 3.5, 60) ||
        (duration != null && duration <= 3.5) ||
        !optionalInRange(delta, 0, 25) ||
        (delta != null && delta <= 0)
      ) {
        throw new Error("Check sprint bounds.");
      }
      const stages = lactatePayload();
      if (stages.length < 3 && !(delta != null && delta > 0)) {
        throw new Error("Add at least 3 valid lactate stages or a positive sprint ΔLa.");
      }
      emit("create-lab-test", {
        ...base,
        stages,
        sprint_power_watts: power,
        sprint_duration_s: duration,
        sprint_delta_lactate_mmol_l: delta,
      });
    } else {
      const maxVo2 = toOptNum(vo2Max.value);
      if (!optionalInRange(maxVo2, 500, 9000) || (maxVo2 != null && maxVo2 <= 500)) {
        throw new Error("Check VO₂max bounds.");
      }
      const stages = cpetPayload();
      if (stages.length < 2 && !(maxVo2 != null && maxVo2 > 500)) {
        throw new Error("Add at least 2 valid CPET stages or a positive VO₂max.");
      }
      emit("create-lab-test", { ...base, stages, vo2_max_ml_min: maxVo2 });
    }
    resetDraft();
  } catch (error) {
    formError.value = (error as Error).message;
  }
}

function labHighlight(test: LabTest): string {
  if (test.test_type === "cpet" && test.vo2_max_ml_min != null) {
    return `VO₂max ${fmtDecimal(test.vo2_max_ml_min, 0)} mL/min`;
  }
  if (test.sprint_delta_lactate_mmol_l != null) {
    return `ΔLa ${fmtDecimal(test.sprint_delta_lactate_mmol_l, 2)} mmol/L`;
  }
  return `${test.stages.length} stages`;
}

defineExpose({ expand: () => card.value?.expand() });
</script>

<template>
  <div class="physiology-capacity">
    <ExpandableCard
      ref="card"
      title="Physiological capacity"
      icon="fa-solid fa-dna"
      @expanded="emit('expanded', $event)"
    >
      <template #actions>
        <div class="header-actions">
          <PowerUnitToggle
            :per-kg="displayPerKg"
            :weight-kg="weightKg"
            @update:per-kg="emit('update:perKg', $event)"
          />
          <span v-if="calibration" class="calibration-badge" :class="calibration.class">
            {{ calibration.label }}
          </span>
          <ChartLegendSelect title="Time of interest" :range="timeWindowRangeLabels(window)">
            <TimeWindowSelect v-model="windowModel" hide-heading />
          </ChartLegendSelect>
        </div>
      </template>

      <div v-if="warnings.length" class="model-notice" role="status">
        <strong>Model notes</strong>
        <ul>
          <li v-for="warning in warnings" :key="warning">{{ warning }}</li>
        </ul>
      </div>
      <p v-if="loading" class="state-line" role="status">Loading physiological capacity…</p>
      <p v-else-if="error" class="state-line error" role="alert">{{ error }}</p>
      <p v-else-if="model && !model.available" class="state-line" role="status">
        No capacity model is available for this window.
      </p>
      <p v-else-if="!profile" class="state-line" role="status">No physiology data yet.</p>

      <template v-else>
        <div class="capacity-grid">
          <section v-for="box in capacityBoxes" :key="box.key" class="capacity-box">
            <header>
              <h3>{{ box.title }}</h3>
              <span class="source-badge">{{ sourceLabels[box.source] }}</span>
            </header>
            <p class="primary">{{ box.primary }}</p>
            <p class="secondary">{{ box.secondary }}</p>
          </section>
        </div>

        <div class="charts">
          <section class="chart-card">
            <h3>Energy-System Decomposition <span>1 s – 4 h</span></h3>
            <div class="chart-legend" aria-label="Decomposition legend">
              <span><i class="swatch aerobic" />Aerobic</span>
              <span><i class="swatch lactic" />Lactic</span>
              <span><i class="swatch alactic" />Alactic</span>
              <span><i class="swatch total" />Total</span>
              <span><i class="swatch observed" />Observed</span>
              <span><i class="swatch ci" />±CI</span>
            </div>
            <div class="plot">
              <Line :data="decompositionData" :options="decompositionOptions" />
            </div>
          </section>
          <section class="chart-card">
            <h3>Durability Surface <span>P(t, E)</span></h3>
            <div v-if="model?.durability_curves.length" class="plot">
              <Line :data="durabilityData" :options="durabilityOptions" />
            </div>
            <p v-else class="state-line">No durability surface is available for this fit.</p>
          </section>
        </div>

        <section class="coaching">
          <div class="section-heading">
            <h3>Derived coaching parameters</h3>
            <button
              type="button"
              class="apply"
              :disabled="applyingThresholds"
              @click="applyThresholds"
            >
              {{ applyingThresholds ? "Applying…" : "Apply model thresholds" }}
            </button>
          </div>
          <p v-if="actionError" class="state-line error" role="alert">{{ actionError }}</p>
          <div class="table-wrap">
            <table>
              <tbody>
                <tr v-for="row in coachingRows" :key="row.label">
                  <th scope="row">{{ row.label }}</th>
                  <td>{{ row.value }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <template #expandableContent>
        <section id="block-lab-tests" data-block-key="lab-tests" class="lab-tests">
          <div class="section-heading">
            <h3>Lab calibration tests</h3>
            <span class="muted">{{ labTests.length }} saved</span>
          </div>
          <p v-if="labTests.length === 0" class="state-line">No lab tests saved yet.</p>
          <ul v-else class="lab-list">
            <li v-for="test in labTests" :key="test.id" class="lab-row">
              <div>
                <strong>{{ formatIsoDay(test.tested_on) }}</strong>
                <span class="type-badge">{{
                  test.test_type === "lactate_step" ? "Lactate step" : "CPET"
                }}</span>
                <span class="muted"
                  >{{ test.protocol || "No protocol" }} · {{ test.stages.length }} stages ·
                  {{ labHighlight(test) }}</span
                >
                <span v-if="test.notes" class="muted notes">{{ test.notes }}</span>
              </div>
              <button
                type="button"
                class="delete"
                :aria-label="`Delete lab test ${test.id}`"
                :disabled="deletingLabTestId === test.id"
                @click="emit('delete-lab-test', test)"
              >
                {{ deletingLabTestId === test.id ? "Deleting…" : "Delete" }}
              </button>
            </li>
          </ul>

          <form class="lab-form" @submit.prevent="submitLabTest">
            <h3>Add lab test</h3>
            <div
              class="segmented"
              role="tablist"
              aria-label="Lab test type"
              @keydown="onSegmentedKeydown"
            >
              <button
                id="lab-type-lactate"
                type="button"
                class="segmented-btn"
                :class="{ active: labType === 'lactate_step' }"
                role="tab"
                :tabindex="labType === 'lactate_step' ? 0 : -1"
                :aria-selected="labType === 'lactate_step'"
                aria-controls="lab-form-fields"
                @click="selectLabType('lactate_step')"
              >
                Lactate step
              </button>
              <button
                id="lab-type-cpet"
                type="button"
                class="segmented-btn"
                :class="{ active: labType === 'cpet' }"
                role="tab"
                :tabindex="labType === 'cpet' ? 0 : -1"
                :aria-selected="labType === 'cpet'"
                aria-controls="lab-form-fields"
                @click="selectLabType('cpet')"
              >
                CPET
              </button>
            </div>

            <div
              id="lab-form-fields"
              class="form-grid"
              role="tabpanel"
              :aria-labelledby="labType === 'lactate_step' ? 'lab-type-lactate' : 'lab-type-cpet'"
            >
              <label>
                <span>Tested on</span>
                <input
                  v-model="testedOn"
                  type="date"
                  :max="todayIso()"
                  aria-label="Tested on"
                  required
                />
              </label>
              <label>
                <span>Protocol <small>optional</small></span>
                <input
                  v-model="protocol"
                  type="text"
                  maxlength="64"
                  aria-label="Protocol"
                  placeholder="Optional protocol"
                />
              </label>
              <label class="wide">
                <span>Notes <small>optional</small></span>
                <textarea v-model="notes" maxlength="1000" aria-label="Notes" rows="2" />
              </label>
            </div>

            <div v-if="labType === 'lactate_step'" class="stage-list">
              <div v-for="(row, index) in lactateRows" :key="row.id" class="stage-row">
                <label>
                  <span>Power W</span>
                  <input
                    v-model.number="row.power_watts"
                    type="number"
                    min="0"
                    max="2500"
                    step="any"
                    :aria-label="`Lactate stage ${index + 1} power W`"
                    placeholder="Power W"
                  />
                </label>
                <label>
                  <span>Lactate mmol/L</span>
                  <input
                    v-model.number="row.lactate_mmol_l"
                    type="number"
                    min="0"
                    max="30"
                    step="0.1"
                    :aria-label="`Lactate stage ${index + 1} lactate mmol/L`"
                    placeholder="Lactate"
                  />
                </label>
                <label>
                  <span>Duration s</span>
                  <input
                    v-model.number="row.duration_s"
                    type="number"
                    min="30"
                    max="3600"
                    step="1"
                    :aria-label="`Lactate stage ${index + 1} duration s`"
                  />
                </label>
                <label>
                  <span>HR bpm <small>optional</small></span>
                  <input
                    v-model.number="row.hr_bpm"
                    type="number"
                    min="40"
                    max="240"
                    step="1"
                    :aria-label="`Lactate stage ${index + 1} HR bpm`"
                    placeholder="HR"
                  />
                </label>
                <button
                  type="button"
                  class="remove"
                  :aria-label="`Remove lactate stage ${index + 1}`"
                  @click="removeStage(index)"
                >
                  Remove
                </button>
              </div>
              <fieldset class="sprint-fields">
                <legend>Optional 15 s sprint</legend>
                <label>
                  <span>Sprint power W</span>
                  <input
                    v-model.number="sprintPower"
                    type="number"
                    min="0"
                    max="3000"
                    step="any"
                    aria-label="Sprint power W"
                  />
                </label>
                <label>
                  <span>Sprint duration s</span>
                  <input
                    v-model.number="sprintDuration"
                    type="number"
                    min="3.5"
                    max="60"
                    step="0.5"
                    aria-label="Sprint duration s"
                  />
                </label>
                <label>
                  <span>ΔLactate mmol/L</span>
                  <input
                    v-model.number="sprintDelta"
                    type="number"
                    min="0"
                    max="25"
                    step="0.1"
                    aria-label="ΔLactate mmol/L"
                  />
                </label>
              </fieldset>
            </div>

            <div v-else class="stage-list">
              <div v-for="(row, index) in cpetRows" :key="row.id" class="stage-row">
                <label>
                  <span>Power W</span>
                  <input
                    v-model.number="row.power_watts"
                    type="number"
                    min="0"
                    max="2500"
                    step="any"
                    :aria-label="`CPET stage ${index + 1} power W`"
                    placeholder="Power W"
                  />
                </label>
                <label>
                  <span>VO₂ mL/min</span>
                  <input
                    v-model.number="row.vo2_ml_min"
                    type="number"
                    min="200"
                    max="9000"
                    step="any"
                    :aria-label="`CPET stage ${index + 1} VO₂ mL/min`"
                    placeholder="VO₂"
                  />
                </label>
                <label>
                  <span>VCO₂ mL/min <small>optional</small></span>
                  <input
                    v-model.number="row.vco2_ml_min"
                    type="number"
                    min="100"
                    max="9000"
                    step="any"
                    :aria-label="`CPET stage ${index + 1} VCO₂ mL/min`"
                    placeholder="VCO₂"
                  />
                </label>
                <label>
                  <span>HR bpm <small>optional</small></span>
                  <input
                    v-model.number="row.hr_bpm"
                    type="number"
                    min="40"
                    max="240"
                    step="1"
                    :aria-label="`CPET stage ${index + 1} HR bpm`"
                    placeholder="HR"
                  />
                </label>
                <button
                  type="button"
                  class="remove"
                  :aria-label="`Remove CPET stage ${index + 1}`"
                  @click="removeStage(index)"
                >
                  Remove
                </button>
              </div>
              <label class="vo2-max">
                <span>VO₂max (mL/min) <small>optional</small></span>
                <input
                  v-model.number="vo2Max"
                  type="number"
                  min="500"
                  max="9000"
                  step="any"
                  aria-label="VO₂max (mL/min)"
                />
              </label>
            </div>

            <div class="form-actions">
              <button type="button" class="ghost" @click="addStage">+ Add stage</button>
              <button type="submit" class="save" :disabled="savingLabTest">
                {{ savingLabTest ? "Saving…" : "Save lab test" }}
              </button>
            </div>
            <p v-if="formError" class="state-line error" role="alert">{{ formError }}</p>
          </form>
        </section>
      </template>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.physiology-capacity {
  min-width: 0;

  .header-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--numbers-8);
  }

  .calibration-badge,
  .source-badge,
  .type-badge {
    display: inline-flex;
    align-items: center;
    padding: var(--numbers-2) var(--numbers-6);
    border: var(--stroke-width-md) solid currentcolor;
    border-radius: var(--radius-sm);
    background: var(--background-card);
    font-size: var(--text-size-tiny);
    font-weight: var(--font-weight-semibold);
    white-space: nowrap;
  }

  .calibration-badge.warning {
    color: var(--content-warning);
  }

  .calibration-badge.info {
    color: var(--content-brand);
  }

  .calibration-badge.positive {
    color: var(--content-positive);
  }

  .model-notice {
    padding: var(--numbers-8) var(--numbers-12);
    border-left: var(--numbers-2) solid var(--content-warning);
    margin-bottom: var(--numbers-12);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .model-notice ul {
    padding-left: var(--numbers-20);
    margin: var(--numbers-4) 0 0;
  }

  .state-line {
    margin: var(--numbers-8) 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .state-line.error {
    color: var(--content-negative);
  }

  .capacity-grid {
    display: grid;
    margin-bottom: var(--numbers-16);
    gap: var(--numbers-8);
    grid-template-columns: repeat(5, minmax(0, 1fr));
  }

  .capacity-box {
    min-width: 0;
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);

    header {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: var(--numbers-6);
    }

    h3 {
      margin: 0;
      color: var(--content-secondary);
      font-size: var(--text-size-caption);
      font-weight: var(--font-weight-semibold);
    }

    .source-badge {
      flex-shrink: 0;
      border-color: var(--border-primary);
      color: var(--content-tertiary);
      font-weight: var(--font-weight-normal);
    }

    .primary {
      margin: var(--numbers-12) 0 var(--numbers-6);
      color: var(--content-primary);
      font-size: var(--text-size-body);
      font-weight: var(--font-weight-semibold);
      overflow-wrap: anywhere;
    }

    .secondary {
      margin: 0;
      color: var(--content-tertiary);
      font-size: var(--text-size-caption);
      overflow-wrap: anywhere;
    }
  }

  .charts {
    display: grid;
    margin-bottom: var(--numbers-16);
    gap: var(--numbers-16);
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .chart-legend {
    display: flex;
    flex-wrap: wrap;
    margin-bottom: var(--numbers-8);
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    gap: var(--numbers-8) var(--numbers-12);

    span {
      display: inline-flex;
      align-items: center;
      gap: var(--numbers-4);
    }
  }

  .chart-card {
    min-width: 0;
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);

    h3 {
      margin: 0 0 var(--numbers-8);
      color: var(--content-primary);
      font-size: var(--text-size-card-title);
    }

    h3 span {
      color: var(--content-tertiary);
      font-size: var(--text-size-caption);
      font-weight: var(--font-weight-normal);
    }
  }

  .swatch {
    display: inline-block;
    width: var(--numbers-14);
    height: var(--numbers-4);
    border-radius: var(--radius-sm);
  }

  .swatch.aerobic {
    background: var(--data-sky);
  }

  .swatch.lactic {
    background: var(--data-purple);
  }

  .swatch.alactic {
    background: var(--data-negative);
  }

  .swatch.total {
    background: var(--data-ink);
  }

  .swatch.observed {
    background: var(--data-brand);
  }

  .swatch.ci {
    background: var(--data-grid);
  }

  .plot {
    width: 100%;
    min-width: 0;
    height: calc(var(--numbers-56) * 5);
  }

  .section-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--numbers-8);
    gap: var(--numbers-8);

    h3 {
      margin: 0;
      color: var(--content-primary);
      font-size: var(--text-size-card-title);
    }
  }

  .coaching {
    margin-bottom: var(--numbers-8);
  }

  .apply,
  .save {
    padding: var(--input-padding-y) var(--input-padding-x);
    border: 0;
    border-radius: var(--radius-sm);
    background: var(--background-brand);
    color: var(--content-on-brand);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-control);
  }

  .apply:disabled,
  .save:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .table-wrap {
    overflow-x: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: var(--text-size-supporting);

    th,
    td {
      padding: var(--numbers-6) var(--numbers-8);
      border-bottom: var(--stroke-width-md) solid var(--border-secondary);
      text-align: left;
    }

    th {
      color: var(--content-secondary);
      font-weight: var(--font-weight-normal);
    }

    td {
      color: var(--content-primary);
      font-variant-numeric: tabular-nums;
      text-align: right;
    }
  }

  .lab-tests {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .muted {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .lab-list {
    display: flex;
    flex-direction: column;
    padding: 0;
    margin: 0;
    gap: var(--numbers-8);
    list-style: none;
  }

  .lab-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: var(--numbers-8) var(--numbers-10);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    gap: var(--numbers-12);

    > div {
      display: flex;
      min-width: 0;
      flex-wrap: wrap;
      align-items: center;
      gap: var(--numbers-6) var(--numbers-10);
    }

    .notes {
      flex-basis: 100%;
    }
  }

  .type-badge {
    border-color: var(--border-primary);
    color: var(--content-brand);
  }

  .delete,
  .remove,
  .ghost {
    padding: var(--numbers-4) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-caption);
  }

  .delete {
    flex-shrink: 0;
    color: var(--content-negative);
  }

  .delete:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .lab-form {
    display: flex;
    flex-direction: column;
    padding-top: var(--numbers-12);
    border-top: var(--stroke-width-md) solid var(--border-secondary);
    gap: var(--numbers-12);

    h3 {
      margin: 0;
      color: var(--content-primary);
      font-size: var(--text-size-card-title);
    }
  }

  .segmented {
    display: inline-flex;
    overflow: hidden;
    align-self: flex-start;
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
  }

  .segmented-btn {
    min-height: var(--numbers-32);
    padding: var(--numbers-4) var(--numbers-12);
    border: 0;
    border-left: var(--stroke-width-md) solid var(--border-primary);
    background: transparent;
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
  }

  .segmented-btn:first-child {
    border-left: 0;
  }

  .segmented-btn.active {
    background: var(--background-brand-subtle);
    color: var(--content-brand-strong);
    font-weight: var(--font-weight-semibold);
  }

  .form-grid {
    display: grid;
    gap: var(--numbers-8) var(--numbers-12);
    grid-template-columns: repeat(2, minmax(0, 1fr));

    .wide {
      grid-column: 1 / -1;
    }
  }

  label {
    display: flex;
    min-width: 0;
    flex-direction: column;
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    gap: var(--numbers-4);

    small {
      color: var(--content-tertiary);
      font-size: var(--text-size-tiny);
    }
  }

  input,
  textarea {
    width: 100%;
    min-width: 0;
    box-sizing: border-box;
    padding: var(--input-padding-y) var(--input-padding-x);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
    font-size: var(--text-size-control);
  }

  .stage-list {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-8);
  }

  .stage-row {
    display: grid;
    align-items: end;
    gap: var(--numbers-8);
    grid-template-columns: repeat(4, minmax(0, 1fr)) auto;
  }

  .sprint-fields {
    display: grid;
    padding: var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    gap: var(--numbers-8);
    grid-template-columns: repeat(3, minmax(0, 1fr));

    legend {
      padding: 0 var(--numbers-4);
      color: var(--content-secondary);
      font-size: var(--text-size-caption);
    }
  }

  .vo2-max {
    max-width: calc(var(--numbers-56) * 6);
  }

  .form-actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: var(--numbers-8);
  }

  @media (width < 1100px) {
    .capacity-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (width < 860px) {
    .charts {
      grid-template-columns: 1fr;
    }

    .stage-row {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (width < 560px) {
    .capacity-grid,
    .form-grid,
    .sprint-fields {
      grid-template-columns: 1fr;
    }

    .stage-row {
      grid-template-columns: 1fr;
    }

    .lab-row {
      flex-direction: column;
      align-items: flex-start;
    }
  }
}
</style>
