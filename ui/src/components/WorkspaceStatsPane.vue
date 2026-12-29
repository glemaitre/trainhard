<script setup lang="ts">
import { computed } from "vue";
import { fmtBpm, fmtNumber, fmtPowerWithWeight } from "../lib/format";
import { type RecoveryBaselines, type RecoveryMetric } from "../lib/recoveryBaseline";
import { formatIsoDay } from "../lib/timeWindow";
import FloatingTooltip from "./FloatingTooltip.vue";
import MetricHint from "./MetricHint.vue";

const props = withDefaults(
  defineProps<{
    mapWatts: number | null;
    ftpWatts: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    hrMaxBpm: number | null;
    ctl: number | null;
    atl: number | null;
    tsb: number | null;
    /** Effective day of each stored threshold, shown in its tooltip. */
    mapSetOn: string | null;
    ftpSetOn: string | null;
    hrMaxSetOn: string | null;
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
  | "hrmax"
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
function setOn(value: number | null, day: string | null): string | null {
  return value == null || day == null ? null : `Set on ${formatIsoDay(day)}`;
}

/** Training load is recomputed daily rather than set, so it is dated "as of". */
function asOf(value: number | null, day: string | null): string | null {
  return value == null || day == null ? null : `As of ${formatIsoDay(day)}`;
}

const trainingRows = computed<StatRow[]>(() => [
  {
    key: "map",
    icon: "fa-solid fa-bolt",
    label: "MAP",
    hint: "map",
    value: fmtPowerWithWeight(props.mapWatts, props.weightKg, props.perKg),
    note: setOn(props.mapWatts, props.mapSetOn),
    muted: props.mapWatts == null,
  },
  {
    key: "ftp",
    icon: "fa-solid fa-gauge-high",
    label: "FTP",
    hint: "ftp",
    value: fmtPowerWithWeight(props.ftpWatts, props.weightKg, props.perKg),
    note: setOn(props.ftpWatts, props.ftpSetOn),
    muted: props.ftpWatts == null,
  },
  {
    key: "hr-max",
    icon: "fa-solid fa-heart-pulse",
    label: "HRmax",
    hint: "hrmax",
    value: fmtBpm(props.hrMaxBpm),
    note: setOn(props.hrMaxBpm, props.hrMaxSetOn),
    muted: props.hrMaxBpm == null,
  },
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

const groups = computed<{ key: string; label: string; rows: StatRow[] }[]>(() => {
  const [map, ftp, hrmax, fitness, fatigue, form] = trainingRows.value;
  return [
    { key: "thresholds", label: "Thresholds", rows: [map, ftp, hrmax] },
    { key: "load", label: "Training load", rows: [fitness, fatigue, form] },
    { key: "recovery", label: "Recovery", rows: recoveryRows.value },
  ].filter((group) => group.rows.length > 0);
});

const STRIP_ROWS: { key: string; label: string }[] = [
  { key: "ftp", label: "FTP" },
  { key: "map", label: "MAP" },
  { key: "fitness", label: "CTL" },
  { key: "fatigue", label: "ATL" },
  { key: "form", label: "TSB" },
];

const stripRows = computed<StatRow[]>(() =>
  STRIP_ROWS.flatMap(({ key, label }) => {
    const row = trainingRows.value.find((candidate) => candidate.key === key);
    return row ? [{ ...row, label }] : [];
  })
);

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
  display: grid;
  margin: 0;
  gap: var(--numbers-6);
  grid-template-columns: repeat(2, minmax(0, 1fr));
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
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  padding: var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  gap: var(--numbers-2);
}

dt {
  display: inline-flex;
  width: 100%;
  min-width: 0;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-overline-sm);
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-4);
}

dt span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
  width: 100%;
  align-items: center;
  justify-content: space-between;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-supporting);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-2);
  white-space: nowrap;
}

dd.muted {
  color: var(--content-muted);
  font-weight: var(--font-weight-medium);
}

.stats.strip dt {
  width: auto;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
}

.stats.strip dd {
  width: auto;
  justify-content: flex-start;
  font-family: var(--font-family-mono);
}

.value.positive {
  color: var(--content-positive);
}

.value.negative {
  color: var(--content-negative);
}

/* Keep hints aligned at each tile's right edge. */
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
