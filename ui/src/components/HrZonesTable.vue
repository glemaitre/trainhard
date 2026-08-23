<script setup lang="ts">
import { HR_ZONE_ROWS, type HrZoneRow } from "../lib/zones";

withDefaults(
  defineProps<{
    hrMax: number;
    showSummary?: boolean;
  }>(),
  { showSummary: true }
);

function fmtBpm(z: HrZoneRow, hrMax: number): string {
  if (!z.significant) return "N/S";
  if (z.lower === null && z.upper !== null) {
    return `<${Math.round(z.upper * hrMax)} bpm`;
  }
  if (z.upper === null && z.lower !== null) {
    return `>${Math.round(z.lower * hrMax)} bpm`;
  }
  if (z.lower !== null && z.upper !== null) {
    return `${Math.round(z.lower * hrMax)}–${Math.round(z.upper * hrMax)} bpm`;
  }
  return "";
}
function fmtPct(z: HrZoneRow): string {
  if (!z.significant) return "N/S";
  if (z.lower === null && z.upper !== null) return `<${Math.round(z.upper * 100)}%`;
  if (z.upper === null && z.lower !== null) return `>${Math.round(z.lower * 100)}%`;
  if (z.lower !== null && z.upper !== null) {
    return `${Math.round(z.lower * 100)}–${Math.round(z.upper * 100)}%`;
  }
  return "";
}
</script>

<template>
  <div class="hr-zones">
    <div v-if="showSummary" class="anchor-row">
      <span class="anchor-pill">HRmax {{ Math.round(hrMax) }} bpm</span>
      <span class="anchor-pill ghost">Grappe ESIE — % of HRmax</span>
    </div>
    <table class="ztable">
      <thead>
        <tr>
          <th>Effort</th>
          <th>Zone</th>
          <th class="num">% HRmax</th>
          <th class="num">Heart rate</th>
          <th>Sensation</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="z in HR_ZONE_ROWS" :key="z.key" :class="{ 'not-significant': !z.significant }">
          <td class="effort">{{ z.label }}</td>
          <td class="zone-key" :title="`${z.frenchName} / ${z.englishName}`">
            {{ z.key }}
          </td>
          <td class="num">{{ fmtPct(z) }}</td>
          <td class="num bpm">{{ fmtBpm(z, hrMax) }}</td>
          <td class="sensation">{{ z.sensation }}</td>
        </tr>
      </tbody>
    </table>
    <p class="hint">
      I6 and I7 are tagged N/S (non-significatif) — heart rate can't track anaerobic / sprint
      efforts fast enough to be meaningful.
    </p>
  </div>
</template>

<style scoped>
.hr-zones {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.anchor-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
}

.anchor-pill {
  display: inline-flex;
  align-items: center;
  padding: 0.22rem 0.55rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-primary);
  font-size: var(--text-size-supporting);
  font-weight: var(--font-weight-semibold);
}

.anchor-pill.ghost {
  background: transparent;
  color: var(--content-secondary);
  font-weight: var(--font-weight-medium);
}

.ztable {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-table);
}

.ztable th,
.ztable td {
  padding: 0.4rem 0.55rem;
  border-bottom: 1px solid var(--border-primary);
  text-align: left;
}

.ztable th.num,
.ztable td.num {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.ztable th {
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
}

.ztable .effort {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
}

.ztable .zone-key {
  color: var(--content-secondary);
  font-family: var(--font-family-mono);
  font-size: var(--text-size-supporting);
}

.ztable td.bpm {
  font-weight: var(--font-weight-semibold);
}

.ztable .sensation {
  color: var(--content-secondary);
  font-size: var(--text-size-compact);
}

.ztable tr.not-significant {
  color: var(--content-tertiary);
}

.ztable tr.not-significant .effort,
.ztable tr.not-significant td.bpm {
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.hint {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-annotation);
}
</style>
