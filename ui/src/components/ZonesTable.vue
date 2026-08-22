<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  // FTP anchor (W) for the Coggan column. Required — the card is hidden by
  // the parent when no FTP method is available.
  ftp: number
  // PMA / MAP anchor (W) for the Grappe column. When null the Grappe
  // columns render an em-dash.
  map: number | null
}>()

// Bounds are fractions of the anchor power. Lower=null → "<upper", upper=null
// → ">lower". Integer percent labels mirror the source tables exactly
// (Z2: "56–75%", not 55–75% — the 1% gap matches the published convention).
interface ZoneSpec {
  key: string
  pctLabel: string
  lower: number | null
  upper: number | null
}
interface Row {
  label: string
  coggan: ZoneSpec
  grappe: ZoneSpec & { frenchName: string; englishName: string }
}

const ROWS: Row[] = [
  {
    label: 'Recovery',
    coggan: { key: 'Z1', pctLabel: '<55%', lower: null, upper: 0.55 },
    grappe: {
      key: 'I1',
      pctLabel: '<50%',
      lower: null,
      upper: 0.5,
      frenchName: 'Récupération',
      englishName: 'Recovery',
    },
  },
  {
    label: 'Endurance',
    coggan: { key: 'Z2', pctLabel: '56–75%', lower: 0.56, upper: 0.75 },
    grappe: {
      key: 'I2',
      pctLabel: '50–65%',
      lower: 0.5,
      upper: 0.65,
      frenchName: 'Endurance fondamentale',
      englishName: 'Fundamental Endurance',
    },
  },
  {
    label: 'Tempo',
    coggan: { key: 'Z3', pctLabel: '76–90%', lower: 0.76, upper: 0.9 },
    grappe: {
      key: 'I3',
      pctLabel: '65–75%',
      lower: 0.65,
      upper: 0.75,
      frenchName: 'Intensité soutenue',
      englishName: 'Tempo',
    },
  },
  {
    label: 'Threshold',
    coggan: { key: 'Z4', pctLabel: '91–105%', lower: 0.91, upper: 1.05 },
    grappe: {
      key: 'I4',
      pctLabel: '75–85%',
      lower: 0.75,
      upper: 0.85,
      frenchName: 'Intensité critique',
      englishName: 'Threshold (SV2)',
    },
  },
  {
    label: 'VO₂max',
    coggan: { key: 'Z5', pctLabel: '106–120%', lower: 1.06, upper: 1.2 },
    grappe: {
      key: 'I5',
      pctLabel: '85–100%',
      lower: 0.85,
      upper: 1.0,
      frenchName: 'Intensité sur-critique',
      englishName: 'PMA / VO₂max',
    },
  },
  {
    label: 'Anaerobic',
    coggan: { key: 'Z6', pctLabel: '121–150%', lower: 1.21, upper: 1.5 },
    grappe: {
      key: 'I6',
      pctLabel: '100–180%',
      lower: 1.0,
      upper: 1.8,
      frenchName: 'Capacité anaérobie',
      englishName: 'Anaerobic Lactic',
    },
  },
  {
    label: 'Sprint',
    coggan: { key: 'Z7', pctLabel: 'Max', lower: 1.5, upper: null },
    grappe: {
      key: 'I7',
      pctLabel: '>180%',
      lower: 1.8,
      upper: null,
      frenchName: 'Puissance maximale',
      englishName: 'Sprint',
    },
  },
]

function fmtWatts(spec: ZoneSpec, anchor: number): string {
  if (spec.lower === null && spec.upper !== null) {
    return `<${Math.round(spec.upper * anchor)} W`
  }
  if (spec.upper === null && spec.lower !== null) {
    return `>${Math.round(spec.lower * anchor)} W`
  }
  if (spec.lower !== null && spec.upper !== null) {
    return `${Math.round(spec.lower * anchor)}–${Math.round(spec.upper * anchor)} W`
  }
  return ''
}

// FTP/PMA ratio is a useful sanity check on the chosen FTP — if it drifts
// outside ~0.65-0.85 the two referentials are misaligned.
const ratio = computed(() => (props.map ? props.ftp / props.map : null))
</script>

<template>
  <div class="zones">
    <div v-if="ratio !== null" class="anchor-row">
      <span class="anchor-pill">FTP {{ Math.round(ftp) }} W</span>
      <span class="anchor-pill">MAP {{ Math.round(map!) }} W</span>
      <span class="anchor-pill ghost">FTP / MAP = {{ ratio.toFixed(2) }}</span>
    </div>
    <div v-else class="anchor-row">
      <span class="anchor-pill">FTP {{ Math.round(ftp) }} W</span>
      <span class="anchor-pill ghost">MAP unavailable — Grappe column hidden</span>
    </div>

    <table class="ztable">
      <thead>
        <tr>
          <th rowspan="2" class="effort">Effort</th>
          <th colspan="3" class="group coggan-group">Coggan (FTP-based)</th>
          <th
            v-if="map !== null"
            colspan="3"
            class="group grappe-group"
          >
            Grappe ESIE (MAP-based)
          </th>
        </tr>
        <tr>
          <th>Zone</th>
          <th class="num">% FTP</th>
          <th class="num">Power</th>
          <template v-if="map !== null">
            <th>Zone</th>
            <th class="num">% MAP</th>
            <th class="num">Power</th>
          </template>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in ROWS" :key="row.label">
          <td class="effort">{{ row.label }}</td>
          <td class="zone-key">{{ row.coggan.key }}</td>
          <td class="num">{{ row.coggan.pctLabel }}</td>
          <td class="num watts">{{ fmtWatts(row.coggan, ftp) }}</td>
          <template v-if="map !== null">
            <td
              class="zone-key"
              :title="`${row.grappe.frenchName} / ${row.grappe.englishName}`"
            >
              {{ row.grappe.key }}
            </td>
            <td class="num">{{ row.grappe.pctLabel }}</td>
            <td class="num watts">{{ fmtWatts(row.grappe, map) }}</td>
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
  gap: 0.45rem;
  align-items: center;
}
.anchor-pill {
  display: inline-flex;
  align-items: center;
  font-size: 0.82rem;
  font-weight: 600;
  padding: 0.22rem 0.55rem;
  border-radius: var(--radius-sm);
  background: var(--bg-tertiary);
  color: var(--text-primary);
  border: 1px solid var(--border-primary);
}
.anchor-pill.ghost {
  background: transparent;
  color: var(--text-secondary);
  font-weight: 500;
}
.ztable {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.84rem;
}
.ztable th,
.ztable td {
  text-align: left;
  padding: 0.4rem 0.55rem;
  border-bottom: 1px solid var(--border-primary);
}
.ztable th.num,
.ztable td.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.ztable th {
  font-weight: 600;
  color: var(--text-secondary);
  background: var(--bg-tertiary);
}
.ztable th.group {
  text-align: center;
  font-size: 0.78rem;
  letter-spacing: 0.02em;
  text-transform: uppercase;
}
/* Subtle column-group accent on the second header row's underline. */
.ztable th.coggan-group {
  color: #0ea5e9;
}
.ztable th.grappe-group {
  color: #a855f7;
}
.ztable .effort {
  font-weight: 600;
  color: var(--text-primary);
}
.ztable .zone-key {
  font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
  font-size: 0.82rem;
  color: var(--text-secondary);
}
.ztable td.watts {
  font-weight: 600;
}
</style>
