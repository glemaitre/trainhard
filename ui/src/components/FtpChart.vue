<script setup lang="ts">
import { computed, ref } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  Chart as ChartJS,
  type ChartOptions,
  Filler,
  LinearScale,
  LineElement,
  LogarithmicScale,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { AthleteFtp } from "../lib/api";
import { fmtDurationShort, fmtPower } from "../lib/format";
import { readThemeToken } from "../lib/theme";
import ChartInlineLegend from "./ChartInlineLegend.vue";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import MetricHint from "./MetricHint.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import ChartSeriesLegend, { type ChartSeriesLegendItem } from "./ChartSeriesLegend.vue";

ChartJS.register(
  CategoryScale,
  LinearScale,
  LogarithmicScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Filler
);

const props = withDefaults(defineProps<{ data: AthleteFtp; perKg?: boolean }>(), {
  perKg: false,
});

const { resolved } = useTheme();

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    cp2: readThemeToken("--data-sky"),
    cp2Line: readThemeToken("--data-sky-muted"),
    cp3: readThemeToken("--data-purple"),
    cp3Line: readThemeToken("--data-purple-muted"),
    point: readThemeToken("--data-ink"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
  };
});

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

const legendItems = computed<ChartSeriesLegendItem[]>(() => [
  ...(props.data.cp2
    ? [
        { label: "2-param CP fit", color: "var(--data-sky)", shape: "line" as const },
        { label: "CP (2-param)", color: "var(--data-sky-muted)", shape: "dashed" as const },
      ]
    : []),
  ...(props.data.cp3
    ? [
        { label: "3-param Morton fit", color: "var(--data-purple)", shape: "line" as const },
        { label: "CP (3-param)", color: "var(--data-purple-muted)", shape: "dashed" as const },
      ]
    : []),
  {
    label: `Record powers (${props.data.fit_min_s / 60}–${props.data.fit_max_s / 60} min)`,
    color: "var(--data-ink)",
    shape: "point",
  },
]);

function fmtWPrime(value: number): string {
  return props.perKg ? `${Math.round(value)} J/kg` : `${(value / 1000).toFixed(1)} kJ`;
}

const xMin = computed(() => Math.max(60, props.data.fit_min_s * 0.6));
const xMax = computed(() => Math.max(3600, props.data.fit_max_s * 3));
const yAxisTitle = computed(() => `Power (${props.perKg ? "W/kg" : "W"})`);

// 100 log-spaced x's for smooth model curves across the visible range.
const curveXs = computed<number[]>(() => {
  const lo = Math.log(xMin.value);
  const hi = Math.log(xMax.value);
  const n = 100;
  return Array.from({ length: n }, (_, i) => Math.exp(lo + ((hi - lo) * i) / (n - 1)));
});

const chartData = computed<ChartData<"line">>(() => {
  const d = props.data;
  const xs = curveXs.value;

  const datasets: any[] = [];

  if (d.cp2) {
    const { cp, w_prime_j } = d.cp2;
    datasets.push({
      label: `2-param CP fit (CP = ${fmtPower(cp, props.perKg)})`,
      data: xs.map((x) => ({ x, y: w_prime_j / x + cp })),
      borderColor: chartTheme.value.cp2,
      borderWidth: 2,
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
    datasets.push({
      label: `CP (2-param) = ${fmtPower(cp, props.perKg)}`,
      data: [
        { x: xMin.value, y: cp },
        { x: xMax.value, y: cp },
      ],
      borderColor: chartTheme.value.cp2Line,
      borderWidth: 1.2,
      borderDash: [5, 4],
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
  }
  if (d.cp3) {
    const { cp, w_prime_j, k_s } = d.cp3;
    datasets.push({
      label: `3-param Morton (CP = ${fmtPower(cp, props.perKg)}, k = ${k_s.toFixed(0)} s)`,
      data: xs.filter((x) => x - k_s > 1).map((x) => ({ x, y: w_prime_j / (x - k_s) + cp })),
      borderColor: chartTheme.value.cp3,
      borderWidth: 2,
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
    datasets.push({
      label: `CP (3-param) = ${fmtPower(cp, props.perKg)}`,
      data: [
        { x: xMin.value, y: cp },
        { x: xMax.value, y: cp },
      ],
      borderColor: chartTheme.value.cp3Line,
      borderWidth: 1.2,
      borderDash: [5, 4],
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
  }

  datasets.push({
    label: `Record powers (${d.fit_min_s / 60}–${d.fit_max_s / 60} min)`,
    data: d.fit_points.map((p) => ({ x: p.duration_s, y: p.max_power })),
    borderColor: "transparent",
    backgroundColor: chartTheme.value.point,
    pointBackgroundColor: chartTheme.value.point,
    pointBorderColor: chartTheme.value.point,
    pointRadius: 4.5,
    pointHoverRadius: 6.5,
    showLine: false,
  });

  return { datasets };
});

const options = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "nearest", intersect: true },
  // The corner bar overhangs the frame; the plot clears it by the shared amount.
  layout: { padding: { top: selectorBarHeight.value, right: 14, left: 4, bottom: 4 } },
  scales: {
    x: {
      type: "logarithmic",
      title: { display: true, text: "Duration", color: chartTheme.value.axis },
      grid: { color: chartTheme.value.grid },
      min: xMin.value,
      max: xMax.value,
      ticks: {
        color: chartTheme.value.axis,
        callback: (v) => {
          const n = Number(v);
          const nice = [60, 180, 300, 600, 1200, 1800, 3600, 7200];
          return nice.includes(n) ? fmtDurationShort(n) : "";
        },
      },
    },
    y: {
      title: { display: true, text: yAxisTitle.value, color: chartTheme.value.axis },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axis },
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtDurationShort(items[0].parsed.x ?? 0),
        label: (ctx: TooltipItem<"line">) =>
          `${ctx.dataset.label}: ${fmtPower(ctx.parsed.y, props.perKg)}`,
      },
    },
  },
}));

const conversionPct = computed(() => Math.round(props.data.cp_to_ftp_ratio * 100));
</script>

<template>
  <div class="ftp-chart">
    <div class="readout">
      <table class="methods">
        <thead>
          <tr>
            <th>Method</th>
            <th class="num">
              <span>FTP</span>
              <MetricHint metric="ftp" />
            </th>
            <th class="num">
              <span>CP</span>
              <MetricHint metric="cp" />
            </th>
            <th class="num">
              <span>W′</span>
              <MetricHint metric="wprime" />
            </th>
            <th class="num">
              <span>k</span>
              <MetricHint metric="k" />
            </th>
            <th class="num">R²</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>20-min × 0.95</td>
            <td class="num">
              <span v-if="data.ftp_20min != null">{{ fmtPower(data.ftp_20min, perKg) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td colspan="4" class="muted">classic field-test proxy</td>
          </tr>
          <tr>
            <td>60-min direct</td>
            <td class="num">
              <span v-if="data.ftp_60min != null">{{ fmtPower(data.ftp_60min, perKg) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td colspan="4" class="muted">best 60-min mean-maximal</td>
          </tr>
          <tr>
            <td><span class="swatch cp2" /> CP (2-param)</td>
            <td class="num">
              <span v-if="data.ftp_cp2 != null">{{ fmtPower(data.ftp_cp2, perKg) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td class="num">
              <span v-if="data.cp2">{{ fmtPower(data.cp2.cp, perKg) }}</span>
            </td>
            <td class="num">
              <span v-if="data.cp2">{{ fmtWPrime(data.cp2.w_prime_j) }}</span>
            </td>
            <td class="num muted">—</td>
            <td class="num">
              <span v-if="data.cp2">{{ data.cp2.r_squared.toFixed(3) }}</span>
            </td>
          </tr>
          <tr>
            <td><span class="swatch cp3" /> CP (3-param Morton)</td>
            <td class="num">
              <span v-if="data.ftp_cp3 != null">{{ fmtPower(data.ftp_cp3, perKg) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td class="num">
              <span v-if="data.cp3">{{ fmtPower(data.cp3.cp, perKg) }}</span>
            </td>
            <td class="num">
              <span v-if="data.cp3">{{ fmtWPrime(data.cp3.w_prime_j) }}</span>
            </td>
            <td class="num">
              <span v-if="data.cp3">{{ data.cp3.k_s.toFixed(0) }} s</span>
            </td>
            <td class="num">
              <span v-if="data.cp3">{{ data.cp3.r_squared.toFixed(3) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="hint">
        FTP = {{ conversionPct }}% of CP for the 2- and 3-param methods. Fit window:
        {{ data.fit_min_s / 60 }}–{{ data.fit_max_s / 60 }} min.
      </p>
    </div>
    <div class="chart-wrap">
      <ChartSelectorBar @height="onSelectorBarHeight">
        <ChartLegendSelect title="FTP">
          <template #default>
            <ChartSeriesLegend :items="legendItems" />
          </template>
        </ChartLegendSelect>
      </ChartSelectorBar>
      <div class="plot">
        <Line :data="chartData" :options="options" />
      </div>
      <ChartInlineLegend :items="legendItems" />
    </div>
  </div>
</template>

<style scoped>
.ftp-chart {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.readout {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-4);
}

.methods {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-table);
}

.methods th,
.methods td {
  padding: var(--numbers-6) var(--numbers-9);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  text-align: left;
}

.methods th {
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
}

.methods td.num,
.methods th.num {
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

.methods th.num span {
  margin-right: var(--numbers-4);
}

.muted {
  color: var(--content-tertiary);
}

.hint {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-annotation);
}

.swatch {
  display: inline-block;
  width: var(--numbers-10);
  height: var(--numbers-10);
  border-radius: 50%;
  margin-right: var(--numbers-6);
  vertical-align: middle;
}

.swatch.cp2 {
  background: var(--data-sky);
}

.swatch.cp3 {
  background: var(--data-purple);
}

/* Same framing as the other plots, so the corner bar has a border to sit on. */
.chart-wrap {
  position: relative;
  display: flex;
  overflow: hidden;
  height: var(--chart-height, clamp(320px, 55vh, 460px));
  box-sizing: border-box;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.plot {
  position: relative;
  min-height: 0;
  flex: 1 1 auto;
}
</style>
