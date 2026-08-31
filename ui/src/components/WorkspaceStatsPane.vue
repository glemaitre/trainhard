<script setup lang="ts">
import { computed } from "vue";
import { fmtBpm, fmtWatts } from "../lib/format";
import FloatingTooltip from "./FloatingTooltip.vue";
import MetricHint from "./MetricHint.vue";

const props = defineProps<{
  mapWatts: number | null;
  ftpWatts: number | null;
  hrMaxBpm: number | null;
  ctl: number | null;
  atl: number | null;
  tsb: number | null;
  /** Folded to icons only, with the label and value moved into a tooltip. */
  collapsed?: boolean;
}>();

type HintMetric = "map" | "ftp" | "fitness" | "fatigue" | "form";

interface StatRow {
  key: string;
  icon: string;
  label: string;
  hint?: HintMetric;
  value: string;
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

const rows = computed<StatRow[]>(() => [
  {
    key: "map",
    icon: "fa-solid fa-bolt",
    label: "MAP",
    hint: "map",
    value: fmtWatts(props.mapWatts),
    muted: props.mapWatts == null,
  },
  {
    key: "ftp",
    icon: "fa-solid fa-gauge-high",
    label: "FTP",
    hint: "ftp",
    value: fmtWatts(props.ftpWatts),
    muted: props.ftpWatts == null,
  },
  {
    key: "hr-max",
    icon: "fa-solid fa-heart-pulse",
    label: "HRmax",
    value: fmtBpm(props.hrMaxBpm),
    muted: props.hrMaxBpm == null,
  },
  {
    key: "fitness",
    icon: "fa-solid fa-dumbbell",
    label: "Fitness",
    hint: "fitness",
    value: fmtDecimal(props.ctl),
    muted: props.ctl == null,
  },
  {
    key: "fatigue",
    icon: "fa-solid fa-battery-half",
    label: "Fatigue",
    hint: "fatigue",
    value: fmtDecimal(props.atl),
    muted: props.atl == null,
  },
  {
    key: "form",
    icon: "fa-solid fa-scale-balanced",
    label: "Form",
    hint: "form",
    value: fmtSigned(props.tsb),
    muted: props.tsb == null,
  },
]);
</script>

<template>
  <div v-if="collapsed" class="stats rail">
    <FloatingTooltip
      v-for="row in rows"
      :key="row.key"
      :text="`${row.label} — ${row.value}`"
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
        <MetricHint v-if="row.hint" :metric="row.hint" />
      </dt>
      <dd :class="{ muted: row.muted }">{{ row.value }}</dd>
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
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-supporting);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

dd.muted {
  color: var(--content-muted);
  font-weight: var(--font-weight-medium);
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
