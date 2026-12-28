<script setup lang="ts">
import { computed, ref } from "vue";
import { Bar } from "vue-chartjs";
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  LinearScale,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { ZoneRow } from "../lib/api";
import { readThemeNumber, readThemeToken, type ThemeToken } from "../lib/theme";
import { sortedZoneRows } from "../lib/zones";
import { CHART_SELECTOR_BAR_GAP, CHART_SELECTOR_BAR_PADDING } from "./ChartSelectorBar.vue";
import PlotHintLegend from "./PlotHintLegend.vue";

ChartJS.register(CategoryScale, LinearScale, BarElement, Tooltip);

const props = withDefaults(
  defineProps<{
    title?: string;
    hint?: string;
    values: (number | null)[];
    colorToken: ThemeToken;
    fillColorToken: ThemeToken;
    unit: string;
    height?: number;
    binMode?: "uniform" | "zones";
    zones?: ZoneRow[] | null;
  }>(),
  { title: "Distribution", height: 160, binMode: "uniform", zones: null }
);

const { resolved } = useTheme();

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    color: readThemeToken(props.colorToken),
    fill: readThemeToken(props.fillColorToken),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});

function fmtEdge(x: number, unit: string): string {
  if (unit === "W" || unit === "bpm" || unit === "rpm") return String(Math.round(x));
  if (unit === "m") return String(Math.round(x));
  return x.toFixed(1);
}

function buildUniformHist(raw: number[]): {
  binLabels: string[];
  counts: number[];
  totalN: number;
} {
  const totalN = raw.length;
  const min = Math.min(...raw);
  const max = Math.max(...raw);
  const BINS = 10;
  if (Math.abs(max - min) < 1e-12) {
    const label = `${fmtEdge(min, props.unit)}${props.unit ? ` ${props.unit}` : ""}`;
    return {
      binLabels: [label],
      counts: [totalN],
      totalN,
    };
  }
  const w = (max - min) / BINS;
  const counts = new Array(BINS).fill(0);
  for (const x of raw) {
    let i = Math.floor((x - min) / w);
    if (i >= BINS) i = BINS - 1;
    if (i < 0) i = 0;
    counts[i]++;
  }
  const u = props.unit ? ` ${props.unit}` : "";
  const binLabels = counts.map((_, i) => {
    const lo = min + i * w;
    const hi = min + (i + 1) * w;
    const a = fmtEdge(lo, props.unit);
    const b = fmtEdge(hi, props.unit);
    return `${a}–${b}${u}`;
  });
  return { binLabels, counts, totalN };
}

function upperInclusive(z: ZoneRow, index: number, sorted: ZoneRow[]): number {
  if (z.maximum > 0) return z.maximum;
  if (index === sorted.length - 1) return Number.POSITIVE_INFINITY;
  return sorted[index + 1].minimum;
}

function buildZoneHist(
  raw: number[],
  zoneRows: ZoneRow[]
): { binLabels: string[]; counts: number[]; totalN: number } {
  const sorted = sortedZoneRows(zoneRows);
  const n = sorted.length;
  const totalN = raw.length;
  if (n === 0) {
    return { binLabels: [], counts: [], totalN: 0 };
  }

  const u = props.unit ? ` ${props.unit}` : "";
  const counts = new Array(n).fill(0);
  let below = 0;
  let above = 0;

  for (const v of raw) {
    if (v < sorted[0].minimum) {
      below++;
      continue;
    }
    const lastZ = sorted[n - 1];
    if (lastZ.maximum > 0 && v > lastZ.maximum) {
      above++;
      continue;
    }

    let matched = false;
    for (let i = 0; i < n; i++) {
      const z = sorted[i];
      const ub = upperInclusive(z, i, sorted);
      if (v >= z.minimum && v <= ub) {
        counts[i]++;
        matched = true;
        break;
      }
    }

    if (!matched) {
      let best = 0;
      let bestD = Number.POSITIVE_INFINITY;
      for (let i = 0; i < n; i++) {
        const z = sorted[i];
        const ub = upperInclusive(z, i, sorted);
        const lo = z.minimum;
        const hi = Number.isFinite(ub) ? ub : lo + 1;
        const mid = (lo + hi) / 2;
        const d = Math.abs(v - mid);
        if (d < bestD) {
          bestD = d;
          best = i;
        }
      }
      counts[best]++;
    }
  }

  const zoneLabels = sorted.map((z, i) => {
    const lo = fmtEdge(z.minimum, props.unit);
    const ub = upperInclusive(z, i, sorted);
    const hi = Number.isFinite(ub) ? fmtEdge(ub, props.unit) : "∞";
    // Compact: Z1, Z2, … prefix + numeric range. The descriptive zone name
    // (e.g. "Endurance") is dropped here to save vertical room; tooltip still
    // shows the bin's count + percentage.
    return `Z${i + 1} · ${lo}–${hi}${u}`;
  });

  const binLabels: string[] = [...zoneLabels];
  const outCounts = [...counts];

  if (below > 0) {
    binLabels.unshift(`Below ${fmtEdge(sorted[0].minimum, props.unit)}${u}`);
    outCounts.unshift(below);
  }
  if (above > 0) {
    const lm = sorted[n - 1].maximum;
    binLabels.push(`Above ${fmtEdge(lm, props.unit)}${u}`);
    outCounts.push(above);
  }

  return { binLabels, counts: outCounts, totalN };
}

const effectiveMode = computed(() => {
  if (props.binMode !== "zones" || !props.zones?.length) return "uniform";
  return "zones";
});

const hist = computed(() => {
  const raw = props.values.filter((v): v is number => v != null && Number.isFinite(v));
  const totalN = raw.length;
  if (totalN === 0) {
    return { binLabels: [] as string[], counts: [] as number[], totalN: 0 };
  }

  if (effectiveMode.value === "zones" && props.zones?.length) {
    return buildZoneHist(raw, props.zones);
  }
  return buildUniformHist(raw);
});

const hasData = computed(() => hist.value.totalN > 0);

/** Grow the chart so every bin gets enough vertical room for its two-line
 * label without `autoSkip` dropping any. Falls back to the prop default
 * (uniform mode or empty data). */
const effectiveHeight = computed(() => {
  const bins = hist.value.binLabels.length;
  if (bins === 0) return props.height;
  const perBar = 22; // px per zone row, fits a single-line "Z1 · 138–187 W"
  const axisOverhead = 50; // x-axis labels + chart padding
  return Math.max(props.height, bins * perBar + axisOverhead);
});

const proportions = computed(() =>
  hist.value.counts.map((c) => (hist.value.totalN > 0 ? c / hist.value.totalN : 0))
);

const chartData = computed(() => ({
  labels: hist.value.binLabels,
  datasets: [
    {
      label: "Proportion",
      data: proportions.value,
      backgroundColor: chartTheme.value.fill,
      borderColor: chartTheme.value.color,
      borderWidth: 1,
      borderRadius: { topRight: 4, bottomRight: 4 },
    },
  ],
}));

const yAxisTitle = computed(() => {
  if (props.unit === "W") return "Power (W)";
  if (props.unit === "bpm") return "Heart rate (bpm)";
  if (props.unit === "rpm") return "Cadence (rpm)";
  if (props.unit === "m") return "Elevation (m)";
  return props.unit ? `Level (${props.unit})` : "Level";
});

const options = computed(() => ({
  indexAxis: "y" as const,
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  // Keeps the plot clear of the corner legend, which overhangs the frame.
  layout: { padding: { top: selectorBarHeight.value } },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"bar">[]) => {
          const i = items[0]?.dataIndex;
          if (i == null) return "";
          return hist.value.binLabels[i] ?? "";
        },
        label: (ctx: TooltipItem<"bar">) => {
          const i = ctx.dataIndex;
          const cnt = hist.value.counts[i] ?? 0;
          const p = ctx.parsed.x;
          const pct = p != null && typeof p === "number" ? (p * 100).toFixed(1) : "0";
          return `${cnt} samples (${pct}% of track)`;
        },
      },
    },
  },
  scales: {
    x: {
      type: "linear" as const,
      min: 0,
      max: 1,
      title: {
        display: true,
        text: "Proportion",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      ticks: {
        color: chartTheme.value.axis,
        callback: (v: string | number) => `${Math.round(Number(v) * 100)}%`,
        maxTicksLimit: 6,
      },
      grid: { color: chartTheme.value.grid },
    },
    y: {
      type: "category" as const,
      offset: true,
      title: {
        display: true,
        text: yAxisTitle.value,
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      ticks: {
        // Render every zone — never drop labels.
        color: chartTheme.value.axis,
        autoSkip: false,
        font: { size: chartTheme.value.fontTick },
      },
      grid: { display: false },
    },
  },
}));
</script>

<template>
  <div class="metric-distribution" :style="{ height: `var(--chart-height, ${effectiveHeight}px)` }">
    <PlotHintLegend :title="title" :hint="hint" @height="onSelectorBarHeight" />
    <div v-if="hasData" class="plot">
      <Bar :data="chartData" :options="options" />
    </div>
    <p v-else class="dist-empty text-muted">No samples</p>
  </div>
</template>

<style scoped>
/* Same framing as the profile plots, so the corner bar has a border to sit on. */
.metric-distribution {
  position: relative;
  display: flex;

  /* Clips the corner bar to the rounded border it is flush with. */
  overflow: hidden;
  min-width: 0;
  box-sizing: border-box;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

/* The legend is a label, so it must not swallow hover over the plot. */
.metric-distribution :deep(.chart-selector-bar) {
  pointer-events: none;
}

.plot {
  position: relative;
  min-height: 0;
  flex: 1 1 auto;
}

.dist-empty {
  margin: auto;
  font-size: var(--text-size-supporting);
  text-align: center;
}
</style>
