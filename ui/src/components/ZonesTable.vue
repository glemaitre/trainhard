<script setup lang="ts">
import { computed } from "vue";
import { fmtPowerWithWeight, hasPositiveWeight } from "../lib/format";
import { fmtZonePower, POWER_ZONE_ROWS } from "../lib/zones";

const props = withDefaults(
  defineProps<{
    ftp: number | null;
    map: number | null;
    showSummary?: boolean;
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  { showSummary: true, perKg: false, weightKg: null }
);

const ratio = computed(() =>
  props.ftp != null && props.map != null && props.map > 0 ? props.ftp / props.map : null
);
const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
</script>

<template>
  <div class="zones">
    <div v-if="showSummary" class="anchor-row">
      <span v-if="ftp != null" class="anchor-pill"
        >FTP {{ fmtPowerWithWeight(ftp, weightKg, displayPerKg) }}</span
      >
      <span v-else class="anchor-pill ghost">FTP not set</span>
      <span v-if="map != null" class="anchor-pill"
        >MAP {{ fmtPowerWithWeight(map, weightKg, displayPerKg) }}</span
      >
      <span v-else class="anchor-pill ghost">MAP not set</span>
      <span v-if="ratio !== null" class="anchor-pill ghost"
        >FTP / MAP = {{ ratio.toFixed(2) }}</span
      >
    </div>

    <p v-if="ftp == null && map == null" class="empty">
      Set MAP and FTP below to compute Coggan and Grappe zones.
    </p>

    <table v-else class="ztable">
      <thead>
        <tr>
          <th rowspan="2" class="effort">Effort</th>
          <th v-if="ftp != null" colspan="3" class="group">Coggan (FTP-based)</th>
          <th v-if="map != null" colspan="3" class="group">Grappe ESIE (MAP-based)</th>
        </tr>
        <tr>
          <template v-if="ftp != null">
            <th>Zone</th>
            <th class="num">% FTP</th>
            <th class="num">Power</th>
          </template>
          <template v-if="map != null">
            <th>Zone</th>
            <th class="num">% MAP</th>
            <th class="num">Power</th>
          </template>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in POWER_ZONE_ROWS" :key="row.label">
          <td class="effort">{{ row.label }}</td>
          <template v-if="ftp != null">
            <td class="zone-key">{{ row.coggan.key }}</td>
            <td class="num">{{ row.coggan.pctLabel }}</td>
            <td class="num watts">{{ fmtZonePower(row.coggan, ftp, perKg, weightKg) }}</td>
          </template>
          <template v-if="map != null">
            <td class="zone-key" :title="`${row.grappe.frenchName} / ${row.grappe.englishName}`">
              {{ row.grappe.key }}
            </td>
            <td class="num">{{ row.grappe.pctLabel }}</td>
            <td class="num watts">{{ fmtZonePower(row.grappe, map, perKg, weightKg) }}</td>
          </template>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.zones {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);
}

.anchor-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-8);
}

.anchor-pill {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-4) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-primary);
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

.empty {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.ztable {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-table);
}

.ztable th,
.ztable td {
  padding: var(--numbers-6) var(--numbers-9);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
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

.ztable th.group {
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  letter-spacing: var(--tracking-label);
  text-align: center;
  text-transform: uppercase;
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

.ztable td.watts {
  font-weight: var(--font-weight-semibold);
}
</style>
