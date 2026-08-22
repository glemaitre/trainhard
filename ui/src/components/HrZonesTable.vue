<script setup lang="ts">
defineProps<{
  hrMax: number;
}>();

interface HrZone {
  key: string;
  label: string;
  frenchName: string;
  englishName: string;
  // null for either bound means open-ended (<upper or >lower). Both null
  // means "not significant" — HR can't track these efforts (I6, I7).
  lower: number | null;
  upper: number | null;
  significant: boolean;
  sensation: string;
}

const ZONES: HrZone[] = [
  {
    key: "I1",
    label: "Recovery",
    frenchName: "Intensité légère",
    englishName: "Light / Recovery",
    lower: null,
    upper: 0.75,
    significant: true,
    sensation: "Relaxed, easy conversation",
  },
  {
    key: "I2",
    label: "Endurance",
    frenchName: "Intensité moyenne",
    englishName: "Fundamental Endurance",
    lower: 0.75,
    upper: 0.85,
    significant: true,
    sensation: "Exhaustion after 3–4 h, easy conversation",
  },
  {
    key: "I3",
    label: "Tempo",
    frenchName: "Intensité soutenue",
    englishName: "Tempo",
    lower: 0.85,
    upper: 0.92,
    significant: true,
    sensation: "Progressive muscle pain, difficult conversation",
  },
  {
    key: "I4",
    label: "Threshold",
    frenchName: "Intensité seuil",
    englishName: "Threshold",
    lower: 0.92,
    upper: 0.96,
    significant: true,
    sensation: "Difficult conversation, exhaustion after 20 min",
  },
  {
    key: "I5",
    label: "VO₂max",
    frenchName: "Intensité sure-critique",
    englishName: "VO₂max",
    lower: 0.96,
    upper: 1.0,
    significant: true,
    sensation: "Conversation impossible, exhaustion after 5 min",
  },
  {
    key: "I6",
    label: "Anaerobic",
    frenchName: "Intensité sous-maximale",
    englishName: "Anaerobic",
    lower: null,
    upper: null,
    significant: false,
    sensation: "Extreme suffering, maximal muscle pain",
  },
  {
    key: "I7",
    label: "Sprint",
    frenchName: "Intensité maximale",
    englishName: "Sprint",
    lower: null,
    upper: null,
    significant: false,
    sensation: "Feeling of apnea",
  },
];

function fmtBpm(z: HrZone, hrMax: number): string {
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
function fmtPct(z: HrZone): string {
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
    <div class="anchor-row">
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
        <tr v-for="z in ZONES" :key="z.key" :class="{ 'not-significant': !z.significant }">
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
