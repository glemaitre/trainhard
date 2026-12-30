<script setup lang="ts">
import { computed } from "vue";
import type { HrZoneReference } from "../lib/api";
import {
  buildHrZones,
  fmtComputedZoneHr,
  HR_ZONE_REFERENCE_LABELS,
  isHrConventionConfigured,
  type HrZoneAnchors,
} from "../lib/zones";

const props = withDefaults(
  defineProps<{
    hrMax?: number | null;
    reference?: HrZoneReference;
    anchors?: HrZoneAnchors;
    showSummary?: boolean;
  }>(),
  { hrMax: null, reference: "esie", anchors: undefined, showSummary: true }
);

const effectiveAnchors = computed<HrZoneAnchors>(() => ({
  hrMax: props.hrMax,
  ...props.anchors,
}));
const zones = computed(() => buildHrZones(props.reference, effectiveAnchors.value));
const configured = computed(() =>
  isHrConventionConfigured(props.reference, effectiveAnchors.value)
);
const physiological = computed(
  () => props.reference === "lactate" || props.reference === "ventilatory"
);
const anchorEntries = computed(() => {
  const anchors = effectiveAnchors.value;
  switch (props.reference) {
    case "coggan":
      return [{ key: "lthr", label: "LTHR", value: anchors.lthr }];
    case "lactate":
      return [
        { key: "lt1", label: "LT1 HR", value: anchors.lt1Hr },
        { key: "lt2", label: "LT2 HR", value: anchors.lt2Hr },
      ];
    case "ventilatory":
      return [
        { key: "vt1", label: "VT1 HR", value: anchors.vt1Hr },
        { key: "vt2", label: "VT2 HR", value: anchors.vt2Hr },
      ];
    default:
      return [];
  }
});

function bpmLabel(value: number | null | undefined): string {
  return value == null ? "not set" : `${Math.round(value)} bpm`;
}
</script>

<template>
  <div class="hr-zones">
    <div v-if="showSummary" class="anchor-row">
      <span class="anchor-pill" :class="{ ghost: effectiveAnchors.hrMax == null }">
        HRmax {{ bpmLabel(effectiveAnchors.hrMax) }}
      </span>
      <span
        v-for="entry in anchorEntries"
        :key="entry.key"
        class="anchor-pill"
        :class="{ ghost: entry.value == null }"
      >
        {{ entry.label }} {{ bpmLabel(entry.value) }}
      </span>
      <span class="anchor-pill ghost">{{ HR_ZONE_REFERENCE_LABELS[reference] }}</span>
    </div>

    <p v-if="!configured" class="empty">
      Set {{ HR_ZONE_REFERENCE_LABELS[reference] }} anchors to compute heart-rate zones.
    </p>
    <div v-else class="table-scroll">
      <table class="ztable">
        <thead>
          <tr>
            <th>Effort</th>
            <th v-if="physiological">Domain</th>
            <th>Zone</th>
            <th class="num">% / anchor</th>
            <th class="num">Heart rate</th>
            <th v-if="reference === 'esie'">Sensation</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="zone in zones"
            :key="zone.key"
            :class="{ 'not-significant': !zone.significant }"
          >
            <td class="effort">{{ zone.label }}</td>
            <td v-if="physiological" class="domain">{{ zone.domain }}</td>
            <td
              class="zone-key"
              :title="
                zone.frenchName && zone.englishName
                  ? `${zone.frenchName} / ${zone.englishName}`
                  : undefined
              "
            >
              <span
                class="zone-swatch"
                :style="{ background: `var(${zone.colorToken})` }"
                aria-hidden="true"
              />{{ zone.key }}
            </td>
            <td class="num">{{ zone.pctLabel }}</td>
            <td class="num bpm">{{ fmtComputedZoneHr(zone) }}</td>
            <td v-if="reference === 'esie'" class="sensation">{{ zone.sensation }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.hr-zones {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);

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

    .effort {
      color: var(--content-primary);
      font-weight: var(--font-weight-semibold);
    }

    .domain,
    .sensation {
      color: var(--content-secondary);
      font-size: var(--text-size-compact);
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

    td.bpm {
      font-weight: var(--font-weight-semibold);
      white-space: nowrap;
    }

    tr.not-significant,
    tr.not-significant .effort,
    tr.not-significant td.bpm {
      color: var(--content-tertiary);
      font-weight: var(--font-weight-medium);
    }
  }
}
</style>
