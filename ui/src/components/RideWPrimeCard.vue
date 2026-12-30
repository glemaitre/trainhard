<script setup lang="ts">
import { computed } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { RideWPrimeBalance } from "../lib/api";
import { fmtDecimal, fmtPower, hasPositiveWeight } from "../lib/format";
import { fmtChartTime } from "../lib/metrics";
import { readThemeToken } from "../lib/theme";
import ResizablePlot from "./ResizablePlot.vue";

ChartJS.register(
  CategoryScale,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

const props = withDefaults(
  defineProps<{
    data: RideWPrimeBalance | null;
    loading?: boolean;
    error?: string | null;
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  { loading: false, error: null, perKg: false, weightKg: null }
);

const { resolved } = useTheme();

const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const points = computed(() => props.data?.points ?? []);
const calibration = computed(() => {
  const level = props.data?.calibration_level;
  if (level == null) return null;
  return {
    label:
      level === 1
        ? "Level 1 · Power-only"
        : level === 2
          ? "Level 2 · Threshold-anchored"
          : "Level 3 · Lab-calibrated",
    class: level === 1 ? "warning" : level === 2 ? "info" : "positive",
  };
});
const chartTheme = computed(() => {
  void resolved.value;
  return {
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    purple: readThemeToken("--data-purple"),
    purpleFill: readThemeToken("--data-purple-muted"),
    sky: readThemeToken("--data-sky"),
    negative: readThemeToken("--data-negative"),
  };
});
const initialCp = computed(() => points.value[0]?.cp_eff_w ?? null);
const finalCp = computed(() => points.value.at(-1)?.cp_eff_w ?? null);
const cpDriftPct = computed(() => {
  const initial = initialCp.value;
  const final = finalCp.value;
  return initial != null && final != null && initial !== 0
    ? ((final - initial) / initial) * 100
    : null;
});
const lowestPct = computed(() => {
  const data = props.data;
  return data?.initial_w_prime_kj && data.min_w_prime_bal_kj != null
    ? (data.min_w_prime_bal_kj / data.initial_w_prime_kj) * 100
    : null;
});
const summaryMetrics = computed(() => {
  const data = props.data;
  if (!data) return [];
  return [
    {
      label: "Lowest W′ balance",
      value: `${formatEnergy(data.min_w_prime_bal_kj)} (${formatPercent(lowestPct.value)})`,
    },
    { label: "Matches burned", value: String(data.matches_burned) },
    {
      label: "Effective CP drift",
      value: `${formatPower(initialCp.value)} → ${formatPower(finalCp.value)} (${formatSignedPercent(cpDriftPct.value)})`,
    },
    {
      label: "Estimated CHO burn",
      value: data.cho_g == null ? "—" : `${fmtDecimal(data.cho_g, 1)} g`,
    },
  ];
});
const domainSegments = computed(() => {
  void chartTheme.value;
  const work = props.data?.domain_work;
  if (!work || work.total_kj <= 0) return [];
  return [
    {
      key: "moderate",
      label: "Moderate <T1",
      value: work.moderate_kj,
      color: chartTheme.value.sky,
    },
    { key: "heavy", label: "Heavy T1–T2", value: work.heavy_kj, color: chartTheme.value.purple },
    { key: "severe", label: "Severe >T2", value: work.severe_kj, color: chartTheme.value.negative },
  ].map((segment) => ({ ...segment, share: (segment.value / work.total_kj) * 100 }));
});
const domainAria = computed(() => {
  const work = props.data?.domain_work;
  if (!work) return "No domain work";
  return `Total ${fmtDecimal(work.total_kj, 1)} kJ. ${domainSegments.value
    .map(
      (segment) =>
        `${segment.label}: ${fmtDecimal(segment.value, 1)} kJ, ${fmtDecimal(segment.share, 1)}%`
    )
    .join("; ")}`;
});
const chartData = computed<ChartData<"line">>(() => {
  void chartTheme.value;
  return {
    datasets: [
      {
        label: "W′ balance",
        data: points.value.map((point) => ({ x: point.t, y: energyValue(point.w_prime_bal_kj) })),
        yAxisID: "wprime",
        borderColor: chartTheme.value.purple,
        backgroundColor: chartTheme.value.purpleFill,
        fill: "origin",
        pointRadius: 0,
        borderWidth: 2,
        tension: 0.25,
      },
      {
        label: "Effective CP(E)",
        data: points.value.map((point) => ({ x: point.t, y: powerValue(point.cp_eff_w) })),
        yAxisID: "cp",
        borderColor: chartTheme.value.sky,
        backgroundColor: "transparent",
        borderDash: [6, 4],
        pointRadius: 0,
        borderWidth: 1.8,
        tension: 0.25,
      },
    ],
  };
});
const chartOptions = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "index", intersect: false },
  scales: {
    x: {
      type: "linear",
      title: { display: true, text: "Ride elapsed time", color: chartTheme.value.axis },
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.axis,
        maxTicksLimit: 8,
        callback: (value) => fmtChartTime(Number(value)),
      },
    },
    wprime: {
      position: "left",
      beginAtZero: true,
      title: {
        display: true,
        text: `W′ balance (${displayPerKg.value ? "J/kg" : "kJ"})`,
        color: chartTheme.value.purple,
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.purple },
    },
    cp: {
      position: "right",
      beginAtZero: true,
      title: {
        display: true,
        text: `Effective CP (${displayPerKg.value ? "W/kg" : "W"})`,
        color: chartTheme.value.sky,
      },
      grid: { display: false },
      ticks: { color: chartTheme.value.sky },
    },
  },
  plugins: {
    legend: {
      display: true,
      position: "bottom",
      labels: { color: chartTheme.value.axis, boxWidth: 12 },
    },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtChartTime(items[0]?.parsed.x ?? 0),
        label: (context: TooltipItem<"line">) => {
          const value = context.parsed.y ?? 0;
          const formatted =
            context.dataset.yAxisID === "wprime"
              ? displayPerKg.value
                ? `${Math.round(value)} J/kg`
                : `${value.toFixed(1)} kJ`
              : fmtPower(value, displayPerKg.value);
          return `${context.dataset.label}: ${formatted}`;
        },
      },
    },
  },
}));

function energyValue(value: number): number {
  return displayPerKg.value && hasPositiveWeight(props.weightKg)
    ? (value * 1000) / props.weightKg
    : value;
}

function powerValue(value: number): number {
  return displayPerKg.value && hasPositiveWeight(props.weightKg) ? value / props.weightKg : value;
}

function formatEnergy(value: number | null): string {
  if (value == null) return "—";
  return `${fmtDecimal(energyValue(value), 2)} ${displayPerKg.value ? "J/kg" : "kJ"}`;
}

function formatPower(value: number | null): string {
  if (value == null) return "—";
  return `${fmtDecimal(powerValue(value), 2)} ${displayPerKg.value ? "W/kg" : "W"}`;
}

function formatPercent(value: number | null): string {
  return value == null ? "—" : `${fmtDecimal(value, 1)}%`;
}

function formatSignedPercent(value: number | null): string {
  if (value == null) return "—";
  return `${value >= 0 ? "+" : ""}${fmtDecimal(value, 1)}%`;
}
</script>

<template>
  <section class="ride-w-prime">
    <p v-if="loading" class="state" role="status">Loading W′ balance…</p>
    <p v-else-if="error" class="state error" role="alert">{{ error }}</p>
    <div v-else-if="!data?.available" class="state" role="status">
      <p>
        {{
          data?.warnings.length
            ? "W′ balance is unavailable."
            : "Need a power track and capacity model to compute W′ balance."
        }}
      </p>
      <ul v-if="data?.warnings.length">
        <li v-for="warning in data.warnings" :key="warning">{{ warning }}</li>
      </ul>
    </div>

    <template v-else>
      <div v-if="data.warnings.length" class="warnings" role="status">
        <strong>Model notes</strong>
        <ul>
          <li v-for="warning in data.warnings" :key="warning">{{ warning }}</li>
        </ul>
      </div>
      <header v-if="calibration" class="header">
        <span class="calibration" :class="calibration.class">{{ calibration.label }}</span>
      </header>

      <div class="summary-grid">
        <section v-for="metric in summaryMetrics" :key="metric.label" class="metric">
          <h3>{{ metric.label }}</h3>
          <p>{{ metric.value }}</p>
        </section>
      </div>

      <section v-if="data.domain_work" class="domain-work">
        <div class="section-heading">
          <h3>Domain work</h3>
          <span>{{ fmtDecimal(data.domain_work.total_kj, 1) }} kJ total</span>
        </div>
        <div class="domain-bar" role="img" :aria-label="domainAria">
          <div
            v-for="segment in domainSegments"
            :key="segment.key"
            class="domain-segment"
            :style="{ width: `${segment.share}%`, background: segment.color }"
          >
            <span v-if="segment.share >= 12">{{ fmtDecimal(segment.share, 0) }}%</span>
          </div>
        </div>
        <ul class="domain-legend">
          <li v-for="segment in domainSegments" :key="segment.key">
            <i :style="{ background: segment.color }" aria-hidden="true" />
            <span>{{ segment.label }}</span>
            <strong
              >{{ fmtDecimal(segment.value, 1) }} kJ · {{ fmtDecimal(segment.share, 1) }}%</strong
            >
          </li>
        </ul>
      </section>
      <p v-else class="state">No domain work is available.</p>

      <ResizablePlot
        v-if="points.length"
        storage-key="ride-w-prime-balance"
        label="Resize W′ balance height"
      >
        <div class="plot">
          <Line :data="chartData" :options="chartOptions" />
        </div>
      </ResizablePlot>
      <p v-else class="state">No W′ balance points are available.</p>
    </template>
  </section>
</template>

<style scoped>
.ride-w-prime {
  min-width: 0;

  .state {
    margin: var(--numbers-8) 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .state.error {
    color: var(--content-negative);
  }

  .warnings,
  .model-notice {
    padding: var(--numbers-8) var(--numbers-12);
    border-left: var(--numbers-2) solid var(--content-warning);
    margin-bottom: var(--numbers-12);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .warnings ul,
  .state ul {
    padding-left: var(--numbers-20);
    margin: var(--numbers-4) 0 0;
  }

  .header {
    display: flex;
    margin-bottom: var(--numbers-12);
  }

  .calibration {
    display: inline-flex;
    padding: var(--numbers-2) var(--numbers-6);
    border: var(--stroke-width-md) solid currentcolor;
    border-radius: var(--radius-sm);
    background: var(--background-card);
    font-size: var(--text-size-tiny);
    font-weight: var(--font-weight-semibold);
  }

  .calibration.warning {
    color: var(--content-warning);
  }

  .calibration.info {
    color: var(--content-brand);
  }

  .calibration.positive {
    color: var(--content-positive);
  }

  .summary-grid {
    display: grid;
    margin-bottom: var(--numbers-16);
    gap: var(--numbers-8);
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }

  .metric {
    min-width: 0;
    padding: var(--numbers-10);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);

    h3 {
      margin: 0 0 var(--numbers-6);
      color: var(--content-secondary);
      font-size: var(--text-size-caption);
      font-weight: var(--font-weight-semibold);
    }

    p {
      margin: 0;
      color: var(--content-primary);
      font-size: var(--text-size-body);
      font-weight: var(--font-weight-semibold);
      overflow-wrap: anywhere;
    }
  }

  .domain-work {
    margin-bottom: var(--numbers-16);
  }

  .section-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: var(--numbers-8);
    gap: var(--numbers-8);

    h3 {
      margin: 0;
      color: var(--content-primary);
      font-size: var(--text-size-card-title);
    }

    span {
      color: var(--content-tertiary);
      font-size: var(--text-size-caption);
    }
  }

  .domain-bar {
    display: flex;
    overflow: hidden;
    width: 100%;
    min-height: var(--numbers-24);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
  }

  .domain-segment {
    display: flex;
    min-width: 0;
    align-items: center;
    justify-content: center;
    color: var(--content-on-brand);
    font-size: var(--text-size-tiny);
    font-weight: var(--font-weight-semibold);
  }

  .domain-legend {
    display: grid;
    padding: 0;
    margin: var(--numbers-8) 0 0;
    gap: var(--numbers-8);
    grid-template-columns: repeat(3, minmax(0, 1fr));
    list-style: none;

    li {
      display: flex;
      min-width: 0;
      flex-wrap: wrap;
      align-items: center;
      color: var(--content-secondary);
      font-size: var(--text-size-caption);
      gap: var(--numbers-4);
    }

    i {
      display: inline-block;
      width: var(--numbers-12);
      height: var(--numbers-4);
      border-radius: var(--radius-sm);
    }

    strong {
      color: var(--content-primary);
      font-weight: var(--font-weight-semibold);
    }
  }

  .plot {
    width: 100%;
    min-width: 0;
    height: calc(var(--numbers-56) * 5);
  }

  @media (width < 860px) {
    .summary-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (width < 560px) {
    .summary-grid,
    .domain-legend {
      grid-template-columns: 1fr;
    }
  }
}
</style>
