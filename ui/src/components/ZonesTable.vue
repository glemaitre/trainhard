<script setup lang="ts">
import { computed } from "vue";
import { fmtZoneWatts, POWER_ZONE_ROWS } from "../lib/zones";

const props = withDefaults(
  defineProps<{
    ftp: number | null;
    map: number | null;
    showSummary?: boolean;
  }>(),
  { showSummary: true }
);

const ratio = computed(() =>
  props.ftp != null && props.map != null && props.map > 0 ? props.ftp / props.map : null
);
</script>

<template>
  <div class="zones">
    <div v-if="showSummary" class="anchor-row">
      <span v-if="ftp != null" class="anchor-pill">FTP {{ Math.round(ftp) }} W</span>
      <span v-else class="anchor-pill ghost">FTP not set</span>
      <span v-if="map != null" class="anchor-pill">MAP {{ Math.round(map) }} W</span>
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
          <th v-if="ftp != null" colspan="3" class="group coggan-group">Coggan (FTP-based)</th>
          <th v-if="map != null" colspan="3" class="group grappe-group">Grappe ESIE (MAP-based)</th>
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
            <td class="num watts">{{ fmtZoneWatts(row.coggan, ftp) }}</td>
          </template>
          <template v-if="map != null">
            <td class="zone-key" :title="`${row.grappe.frenchName} / ${row.grappe.englishName}`">
              {{ row.grappe.key }}
            </td>
            <td class="num">{{ row.grappe.pctLabel }}</td>
            <td class="num watts">{{ fmtZoneWatts(row.grappe, map) }}</td>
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

.ztable th.group {
  font-size: var(--text-size-caption);
  letter-spacing: var(--tracking-label);
  text-align: center;
  text-transform: uppercase;
}

.ztable th.coggan-group {
  color: var(--data-sky);
}

.ztable th.grappe-group {
  color: var(--data-purple);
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
