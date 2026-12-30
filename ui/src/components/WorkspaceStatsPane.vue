<script setup lang="ts">
import { computed } from "vue";
import type { HrZoneReference, PowerZoneReference } from "../lib/api";
import { fmtBpm, fmtNumber, fmtPowerWithWeight } from "../lib/format";
import { type RecoveryBaselines, type RecoveryMetric } from "../lib/recoveryBaseline";
import { formatIsoDay } from "../lib/timeWindow";
import type { HrZoneAnchors, PowerZoneAnchors } from "../lib/zones";
import FloatingTooltip from "./FloatingTooltip.vue";
import MetricHint from "./MetricHint.vue";

const props = withDefaults(
  defineProps<{
    mapWatts: number | null;
    ftpWatts: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    hrMaxBpm: number | null;
    powerZoneReference?: PowerZoneReference;
    hrZoneReference?: HrZoneReference;
    powerAnchors?: PowerZoneAnchors;
    powerAnchorDates?: Partial<Record<keyof PowerZoneAnchors, string | null>>;
    hrAnchors?: HrZoneAnchors;
    hrAnchorDates?: Partial<Record<keyof HrZoneAnchors, string | null>>;
    ctl: number | null;
    atl: number | null;
    tsb: number | null;
    /** Effective day of each stored threshold, shown in its tooltip. */
    mapSetOn: string | null;
    ftpSetOn: string | null;
    hrMaxSetOn: string | null;
    weightSetOn?: string | null;
    /** Day the fitness, fatigue and form values were computed for. */
    pmcDay: string | null;
    /** Rolling usual level for the compact recovery glance; omit a metric to drop its row. */
    recoveryBaselines?: RecoveryBaselines | null;
    /** Folded to icons only, with the label and value moved into a tooltip. */
    collapsed?: boolean;
    /** Compact horizontal strip of the headline metrics for narrow screens. */
    strip?: boolean;
  }>(),
  { perKg: false, weightKg: null, strip: false }
);

type HintMetric =
  | "map"
  | "ftp"
  | "lt1"
  | "lt2"
  | "vt1"
  | "vt2"
  | "lthr"
  | "hrmax"
  | "weight"
  | "fitness"
  | "fatigue"
  | "form"
  | "sleepscore"
  | "hrv"
  | "overnighthr"
  | "breathing";

interface StatRow {
  key: string;
  icon: string;
  label: string;
  hint: HintMetric;
  value: string;
  note: string | null;
  muted: boolean;
  tone?: "positive" | "negative";
}

/** The recovery metrics compact enough for a glance; the rest stay on the day page. */
const RECOVERY_ROWS: {
  key: string;
  icon: string;
  label: string;
  hint: HintMetric;
  metric: RecoveryMetric;
  unit: string;
  digits: number;
}[] = [
  {
    key: "sleep-score",
    icon: "fa-solid fa-bed",
    label: "Sleep score",
    hint: "sleepscore",
    metric: "sleep_score",
    unit: "",
    digits: 0,
  },
  {
    key: "hrv",
    icon: "fa-solid fa-wave-square",
    label: "HRV",
    hint: "hrv",
    metric: "hrv_avg",
    unit: "ms",
    digits: 0,
  },
  {
    key: "overnight-hr",
    icon: "fa-solid fa-moon",
    label: "Overnight HR",
    hint: "overnighthr",
    metric: "overnight_hr_avg",
    unit: "bpm",
    digits: 0,
  },
  {
    key: "breathing",
    icon: "fa-solid fa-lungs",
    label: "Breathing",
    hint: "breathing",
    metric: "breathing_rate_avg",
    unit: "/min",
    digits: 1,
  },
];

function fmtDecimal(value: number | null): string {
  return value == null ? "—" : value.toFixed(1);
}

function fmtSigned(value: number | null): string {
  if (value == null) return "—";
  const formatted = value.toFixed(1);
  return value >= 0 ? `+${formatted}` : formatted;
}

/** Thresholds carry the day they took effect; an unset one has nothing to date. */
function setOn(value: number | null | undefined, day: string | null | undefined): string | null {
  return value == null || day == null ? null : `Set on ${formatIsoDay(day)}`;
}

/** Training load is recomputed daily rather than set, so it is dated "as of". */
function asOf(value: number | null, day: string | null): string | null {
  return value == null || day == null ? null : `As of ${formatIsoDay(day)}`;
}

const powerAnchors = computed<PowerZoneAnchors>(() => ({
  ftp: props.ftpWatts,
  map: props.mapWatts,
  ...props.powerAnchors,
}));
const hrAnchors = computed<HrZoneAnchors>(() => ({
  hrMax: props.hrMaxBpm,
  ...props.hrAnchors,
}));

function powerRow(
  key: string,
  label: string,
  hint: HintMetric,
  value: number | null | undefined,
  day: string | null | undefined,
  icon = "fa-solid fa-bolt"
): StatRow {
  return {
    key,
    icon,
    label,
    hint,
    value: fmtPowerWithWeight(value, props.weightKg, props.perKg),
    note: setOn(value, day),
    muted: value == null,
  };
}

function hrRow(
  key: string,
  label: string,
  hint: HintMetric,
  value: number | null | undefined,
  day: string | null | undefined
): StatRow {
  return {
    key,
    icon: "fa-solid fa-heart-pulse",
    label,
    hint,
    value: fmtBpm(value),
    note: setOn(value, day),
    muted: value == null,
  };
}

const thresholdRows = computed<StatRow[]>(() => {
  const hrMax = hrRow(
    "hr-max",
    "HRmax",
    "hrmax",
    hrAnchors.value.hrMax,
    props.hrAnchorDates?.hrMax ?? props.hrMaxSetOn
  );
  const hasWeight = props.weightKg != null && props.weightKg > 0;
  const weight: StatRow = {
    key: "weight",
    icon: "fa-solid fa-weight-scale",
    label: "Weight",
    hint: "weight",
    value: hasWeight ? `${props.weightKg!.toFixed(1)} kg` : "—",
    note: setOn(hasWeight ? props.weightKg! : null, props.weightSetOn ?? null),
    muted: !hasWeight,
  };
  if (props.powerZoneReference == null) {
    return [
      powerRow("map", "MAP", "map", props.mapWatts, props.mapSetOn),
      powerRow("ftp", "FTP", "ftp", props.ftpWatts, props.ftpSetOn, "fa-solid fa-gauge-high"),
      hrMax,
      weight,
    ];
  }

  const anchors = powerAnchors.value;
  const dates = props.powerAnchorDates;
  const rows: StatRow[] = [];
  if (props.powerZoneReference === "esie") {
    rows.push(powerRow("map", "MAP", "map", anchors.map, dates?.map ?? props.mapSetOn));
  } else if (props.powerZoneReference === "coggan") {
    rows.push(
      powerRow(
        "ftp",
        "FTP",
        "ftp",
        anchors.ftp,
        dates?.ftp ?? props.ftpSetOn,
        "fa-solid fa-gauge-high"
      )
    );
  } else if (props.powerZoneReference === "lactate") {
    rows.push(
      powerRow("lt1", "LT1", "lt1", anchors.lt1, dates?.lt1),
      powerRow("lt2", "LT2", "lt2", anchors.lt2, dates?.lt2)
    );
  } else {
    rows.push(
      powerRow("vt1", "VT1", "vt1", anchors.vt1, dates?.vt1),
      powerRow("vt2", "VT2", "vt2", anchors.vt2, dates?.vt2)
    );
  }
  rows.push(hrMax);

  const hr = hrAnchors.value;
  const hrDates = props.hrAnchorDates;
  if (props.hrZoneReference === "coggan") {
    rows.push(hrRow("lthr", "LTHR", "lthr", hr.lthr, hrDates?.lthr));
  } else if (props.hrZoneReference === "lactate") {
    rows.push(
      hrRow("lt1-hr", "LT1 HR", "lt1", hr.lt1Hr, hrDates?.lt1Hr),
      hrRow("lt2-hr", "LT2 HR", "lt2", hr.lt2Hr, hrDates?.lt2Hr)
    );
  } else if (props.hrZoneReference === "ventilatory") {
    rows.push(
      hrRow("vt1-hr", "VT1 HR", "vt1", hr.vt1Hr, hrDates?.vt1Hr),
      hrRow("vt2-hr", "VT2 HR", "vt2", hr.vt2Hr, hrDates?.vt2Hr)
    );
  }
  rows.push(weight);
  return rows;
});

const fitnessRows = computed<StatRow[]>(() => [
  {
    key: "fitness",
    icon: "fa-solid fa-dumbbell",
    label: "Fitness",
    hint: "fitness",
    value: fmtDecimal(props.ctl),
    note: asOf(props.ctl, props.pmcDay),
    muted: props.ctl == null,
  },
  {
    key: "fatigue",
    icon: "fa-solid fa-battery-half",
    label: "Fatigue",
    hint: "fatigue",
    value: fmtDecimal(props.atl),
    note: asOf(props.atl, props.pmcDay),
    muted: props.atl == null,
  },
  {
    key: "form",
    icon: "fa-solid fa-scale-balanced",
    label: "Form",
    hint: "form",
    value: fmtSigned(props.tsb),
    note: asOf(props.tsb, props.pmcDay),
    muted: props.tsb == null,
    tone:
      props.tsb == null || props.tsb === 0 ? undefined : props.tsb > 0 ? "positive" : "negative",
  },
]);

const trainingRows = computed<StatRow[]>(() => [...thresholdRows.value, ...fitnessRows.value]);

/** Only metrics with a usual level: an athlete without Polar has none. */
const recoveryRows = computed<StatRow[]>(() =>
  RECOVERY_ROWS.flatMap((spec) => {
    const baseline = props.recoveryBaselines?.[spec.metric];
    if (baseline == null) return [];
    return [
      {
        key: spec.key,
        icon: spec.icon,
        label: spec.label,
        hint: spec.hint,
        value: [fmtNumber(baseline, spec.digits), spec.unit].filter(Boolean).join(" "),
        note: "Usual last month",
        muted: false,
      },
    ];
  })
);

const rows = computed<StatRow[]>(() => [...trainingRows.value, ...recoveryRows.value]);

const groups = computed<{ key: string; label: string; rows: StatRow[] }[]>(() =>
  [
    { key: "thresholds", label: "Thresholds", rows: thresholdRows.value },
    { key: "load", label: "Training load", rows: fitnessRows.value },
    { key: "recovery", label: "Recovery", rows: recoveryRows.value },
  ].filter((group) => group.rows.length > 0)
);

const LEGACY_STRIP_ROWS: { key: string; label: string }[] = [
  { key: "ftp", label: "FTP" },
  { key: "map", label: "MAP" },
  { key: "fitness", label: "CTL" },
  { key: "fatigue", label: "ATL" },
  { key: "form", label: "TSB" },
];
const STRIP_LABELS: Record<string, string> = { fitness: "CTL", fatigue: "ATL", form: "TSB" };

const stripRows = computed<StatRow[]>(() => {
  if (props.powerZoneReference != null) {
    return [
      ...thresholdRows.value,
      ...fitnessRows.value.map((row) => ({ ...row, label: STRIP_LABELS[row.key] ?? row.label })),
    ];
  }
  return LEGACY_STRIP_ROWS.flatMap(({ key, label }) => {
    const row = trainingRows.value.find((candidate) => candidate.key === key);
    return row ? [{ ...row, label }] : [];
  });
});

function tooltipText(row: StatRow): string {
  return `${row.label} — ${row.value}${row.note ? ` · ${row.note}` : ""}`;
}
</script>

<template>
  <dl v-if="strip" class="stats strip">
    <div v-for="row in stripRows" :key="row.key" class="strip-item">
      <dt>{{ row.label }}</dt>
      <dd :class="{ muted: row.muted }">
        <span class="value" :class="row.tone">{{ row.value }}</span>
      </dd>
    </div>
  </dl>

  <div v-else-if="collapsed" class="stats rail">
    <FloatingTooltip v-for="row in rows" :key="row.key" :text="tooltipText(row)" placement="right">
      <span class="badge" role="img" :aria-label="`${row.label} ${row.value}`" tabindex="0">
        <i :class="['stat-icon', row.icon, { muted: row.muted }]" aria-hidden="true" />
      </span>
    </FloatingTooltip>
  </div>

  <div v-else class="stats">
    <div
      v-for="group in groups"
      :key="group.key"
      class="group"
      role="group"
      :aria-label="group.label"
    >
      <p class="group-label" aria-hidden="true">{{ group.label }}</p>
      <dl class="group-list">
        <div v-for="row in group.rows" :key="row.key" class="row">
          <dt>
            <i :class="['stat-icon', row.icon]" aria-hidden="true" />
            <span>{{ row.label }}</span>
          </dt>
          <dd :class="{ muted: row.muted }">
            <span class="value" :class="row.tone">{{ row.value }}</span>
            <MetricHint :metric="row.hint" :note="row.note" />
          </dd>
        </div>
      </dl>
    </div>
  </div>
</template>

<style scoped>
.stats {
  display: flex;
  flex-direction: column;
  margin: 0;
  gap: var(--numbers-8);
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-6);
}

.group-list {
  display: flex;
  flex-direction: column;
  margin: 0;
  gap: var(--numbers-2);
}

.group + .group {
  padding-top: var(--numbers-8);
  border-top: var(--stroke-width-md) solid var(--border-muted);
}

.group-label {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-overline-sm);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.stats.rail {
  align-items: center;
  gap: var(--numbers-2);
}

.stats.strip {
  flex-flow: row wrap;
  align-items: baseline;
  padding: var(--numbers-8) var(--numbers-12);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
  gap: var(--numbers-8) var(--numbers-12);
}

.strip-item {
  display: inline-flex;
  min-width: 0;
  align-items: baseline;
  gap: var(--numbers-4);
}

.row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-12);
}

dt {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-6);
}

.stat-icon {
  display: inline-flex;
  width: 1.05em;
  justify-content: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
}

dd {
  display: inline-flex;
  align-items: center;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-supporting);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-6);
  white-space: nowrap;
}

dd.muted {
  color: var(--content-muted);
  font-weight: var(--font-weight-medium);
}

.stats.strip dt {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
}

.stats.strip dd {
  font-family: var(--font-family-mono);
}

.value.positive {
  color: var(--content-positive);
}

.value.negative {
  color: var(--content-negative);
}

/* Pins the hints into a column flush with the pane's right edge. */
dd .metric-hint {
  font-size: var(--text-size-tiny);
}

/* Quiet until pointed at, while staying above the 3:1 UI contrast floor. */
dd .metric-hint :deep(.info) {
  opacity: 0.7;
}

dd .metric-hint :deep(.info:hover),
dd .metric-hint :deep(.info:focus-visible) {
  opacity: 1;
}

.stat-icon.muted {
  color: var(--content-muted);
}

.stats.rail .stat-icon {
  font-size: var(--text-size-nav-relative);
}

.badge {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-30);
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  cursor: help;
}

.badge:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.badge:hover .stat-icon,
.badge:focus-visible .stat-icon {
  color: var(--content-brand);
}
</style>
