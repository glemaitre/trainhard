<script setup lang="ts">
import { computed } from "vue";
import { fmtPowerWithWeight, hasPositiveWeight } from "../lib/format";
import type { PowerZoneReference } from "../lib/api";
import {
  buildPhysiologicalDomains,
  buildPowerZones,
  fmtComputedZonePower,
  fmtZonePower,
  isPowerConventionConfigured,
  POWER_ZONE_REFERENCE_LABELS,
  POWER_ZONE_ROWS,
  type PowerZoneAnchors,
} from "../lib/zones";

const props = withDefaults(
  defineProps<{
    ftp?: number | null;
    map?: number | null;
    reference?: PowerZoneReference | null;
    anchors?: PowerZoneAnchors;
    showSummary?: boolean;
    showDomains?: boolean;
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  {
    ftp: null,
    map: null,
    reference: null,
    anchors: undefined,
    showSummary: true,
    showDomains: true,
    perKg: false,
    weightKg: null,
  }
);

const effectiveAnchors = computed<PowerZoneAnchors>(() => ({
  ftp: props.ftp,
  map: props.map,
  ...props.anchors,
}));
const activeZones = computed(() =>
  props.reference ? buildPowerZones(props.reference, effectiveAnchors.value) : []
);
const domains = computed(() =>
  props.reference === "lactate" || props.reference === "ventilatory"
    ? buildPhysiologicalDomains(props.reference, effectiveAnchors.value)
    : []
);
const activeConfigured = computed(() =>
  props.reference ? isPowerConventionConfigured(props.reference, effectiveAnchors.value) : false
);
const activeAnchorEntries = computed(() => {
  const anchors = effectiveAnchors.value;
  switch (props.reference) {
    case "coggan":
      return [{ key: "ftp", label: "FTP", value: anchors.ftp }];
    case "esie":
      return [{ key: "map", label: "MAP", value: anchors.map }];
    case "lactate":
      return [
        { key: "lt1", label: "LT1", value: anchors.lt1 },
        { key: "lt2", label: "LT2", value: anchors.lt2 },
      ];
    case "ventilatory":
      return [
        { key: "vt1", label: "VT1", value: anchors.vt1 },
        { key: "vt2", label: "VT2", value: anchors.vt2 },
      ];
    default:
      return [];
  }
});
const ratio = computed(() =>
  props.ftp != null && props.map != null && props.map > 0 ? props.ftp / props.map : null
);
const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const activeEmptyLabel = computed(() =>
  props.reference
    ? `Set ${POWER_ZONE_REFERENCE_LABELS[props.reference]} anchors to compute zones.`
    : ""
);

function powerLabel(value: number | null | undefined): string {
  return value == null ? "not set" : fmtPowerWithWeight(value, props.weightKg, displayPerKg.value);
}
</script>

<template>
  <div class="zones">
    <template v-if="reference">
      <div v-if="showSummary" class="anchor-row">
        <span
          v-for="entry in activeAnchorEntries"
          :key="entry.key"
          class="anchor-pill"
          :class="{ ghost: entry.value == null }"
        >
          {{ entry.label }} {{ powerLabel(entry.value) }}
        </span>
      </div>

      <div
        v-if="showDomains && domains.length > 0"
        class="domain-bar"
        aria-label="Physiological domains"
      >
        <div
          v-for="domain in domains"
          :key="domain.key"
          class="domain"
          :style="{ borderColor: `var(${domain.colorToken})` }"
        >
          <span>{{ domain.label }}</span>
          <small>{{ domain.pctLabel }}</small>
        </div>
      </div>

      <p v-if="!activeConfigured" class="empty">{{ activeEmptyLabel }}</p>
      <div v-else class="table-scroll">
        <table class="ztable active-table">
          <thead>
            <tr>
              <th>Effort / Domain</th>
              <th>Zone</th>
              <th class="num">% / anchor</th>
              <th class="num">Power</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="zone in activeZones" :key="zone.key">
              <td class="effort">
                {{ zone.label }}
                <small v-if="zone.domain" class="domain-name">{{ zone.domain }}</small>
              </td>
              <td class="zone-key">
                <span
                  class="zone-swatch"
                  :style="{ background: `var(${zone.colorToken})` }"
                  aria-hidden="true"
                />{{ zone.key }}
              </td>
              <td class="num">{{ zone.pctLabel }}</td>
              <td class="num watts">{{ fmtComputedZonePower(zone, perKg, weightKg) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <template v-else>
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
        Set MAP and FTP below to compute Coggan and ESIE zones.
      </p>

      <div v-else class="table-scroll">
        <table class="ztable">
          <thead>
            <tr>
              <th rowspan="2" class="effort">Effort</th>
              <th v-if="ftp != null" colspan="3" class="group">Coggan (FTP-based)</th>
              <th v-if="map != null" colspan="3" class="group">ESIE (MAP-based)</th>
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
                <td
                  class="zone-key"
                  :title="`${row.grappe.frenchName} / ${row.grappe.englishName}`"
                >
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
  </div>
</template>

<style scoped>
.zones {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);

  .anchor-row,
  .domain-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: stretch;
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

  .domain-bar {
    overflow: hidden;
    flex-wrap: nowrap;
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
  }

  .domain {
    min-width: 0;
    flex: 1;
    padding: var(--numbers-6) var(--numbers-8);
    border-top: var(--numbers-4) solid;
    background: var(--background-tertiary);
    color: var(--content-primary);
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-semibold);
    text-align: center;

    span,
    small {
      display: block;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    small {
      color: var(--content-secondary);
      font-family: var(--font-family-mono);
      font-size: var(--text-size-tiny);
      font-weight: var(--font-weight-medium);
    }
  }

  .empty {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .table-scroll {
    overflow-x: auto;
  }

  .ztable {
    width: 100%;
    border-collapse: collapse;
    font-size: var(--text-size-table);

    th,
    td {
      padding: var(--numbers-6) var(--numbers-9);
      border-bottom: var(--stroke-width-md) solid var(--border-primary);
      text-align: left;
    }

    th.num,
    td.num {
      font-variant-numeric: tabular-nums;
      text-align: right;
    }

    th {
      background: var(--background-tertiary);
      color: var(--content-secondary);
      font-weight: var(--font-weight-semibold);
    }

    th.group {
      color: var(--content-primary);
      font-size: var(--text-size-caption);
      letter-spacing: var(--tracking-label);
      text-align: center;
      text-transform: uppercase;
    }

    .effort {
      color: var(--content-primary);
      font-weight: var(--font-weight-semibold);
    }

    .domain-name {
      display: block;
      color: var(--content-secondary);
      font-size: var(--text-size-tiny);
      font-weight: var(--font-weight-medium);
    }

    .zone-key {
      color: var(--content-secondary);
      font-family: var(--font-family-mono);
      font-size: var(--text-size-supporting);
      white-space: nowrap;
    }

    .zone-swatch {
      display: inline-block;
      width: var(--numbers-8);
      height: var(--numbers-8);
      border-radius: var(--radius-sm);
      margin-right: var(--numbers-6);
    }

    td.watts {
      font-weight: var(--font-weight-semibold);
      white-space: nowrap;
    }
  }
}
</style>
