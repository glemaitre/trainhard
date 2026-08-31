<script setup lang="ts">
import { computed } from "vue";
import { fmtBpm, fmtWatts } from "../lib/format";
import { formatIsoDay } from "../lib/timeWindow";
import FloatingTooltip from "./FloatingTooltip.vue";
import MetricHint from "./MetricHint.vue";

const props = defineProps<{
  mapWatts: number | null;
  ftpWatts: number | null;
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
  /** Folded to icons only, with the label and value moved into a tooltip. */
  collapsed?: boolean;
}>();

type HintMetric = "map" | "ftp" | "hrmax" | "fitness" | "fatigue" | "form";

interface StatRow {
  key: string;
  icon: string;
  label: string;
  hint: HintMetric;
  value: string;
  note: string | null;
  muted: boolean;
}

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

const rows = computed<StatRow[]>(() => [
  {
    key: "map",
    icon: "fa-solid fa-bolt",
    label: "MAP",
    hint: "map",
    value: fmtWatts(props.mapWatts),
    note: setOn(props.mapWatts, props.mapSetOn),
    muted: props.mapWatts == null,
  },
  {
    key: "ftp",
    icon: "fa-solid fa-gauge-high",
    label: "FTP",
    hint: "ftp",
    value: fmtWatts(props.ftpWatts),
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
  },
]);
</script>

<template>
  <div v-if="collapsed" class="stats rail">
    <FloatingTooltip
      v-for="row in rows"
      :key="row.key"
      :text="`${row.label} — ${row.value}${row.note ? ` · ${row.note}` : ''}`"
      placement="right"
    >
      <span class="badge" role="img" :aria-label="`${row.label} ${row.value}`" tabindex="0">
        <i :class="['stat-icon', row.icon, { muted: row.muted }]" aria-hidden="true" />
      </span>
    </FloatingTooltip>
  </div>

  <dl v-else class="stats">
    <div v-for="row in rows" :key="row.key" class="row">
      <dt>
        <i :class="['stat-icon', row.icon]" aria-hidden="true" />
        <span>{{ row.label }}</span>
      </dt>
      <dd :class="{ muted: row.muted }">
        <span class="value">{{ row.value }}</span>
        <MetricHint :metric="row.hint" :note="row.note" />
      </dd>
    </div>
  </dl>
</template>

<style scoped>
.stats {
  display: flex;
  flex-direction: column;
  margin: 0;
  gap: var(--numbers-6);
}

.stats.rail {
  align-items: center;
  gap: var(--numbers-2);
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

/* Pins the hints into a column flush with the pane's right edge. */
dd .metric-hint {
  font-size: var(--text-size-tiny);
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
  color: var(--color-brand);
}
</style>
