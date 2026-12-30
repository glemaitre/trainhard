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
  type Plugin,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { AthleteMap } from "../lib/api";
import { fmtDurationShort, fmtPower } from "../lib/format";
import { readThemeToken } from "../lib/theme";
import ChartInlineLegend from "./ChartInlineLegend.vue";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import ChartSeriesLegend, { type ChartSeriesLegendItem } from "./ChartSeriesLegend.vue";
import MetricHint from "./MetricHint.vue";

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

const props = withDefaults(defineProps<{ data: AthleteMap; perKg?: boolean }>(), {
  perKg: false,
});

const { resolved } = useTheme();

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    band: readThemeToken("--data-bar-muted"),
    bandFill: readThemeToken("--data-band-fill"),
    regression: readThemeToken("--data-slate-dark"),
    fit: readThemeToken("--data-ink"),
    above: readThemeToken("--data-brand"),
    inBand: readThemeToken("--data-slate"),
    below: readThemeToken("--data-slate-darker"),
    map: readThemeToken("--data-endurance"),
    mapBorder: readThemeToken("--border-inverse"),
    card: readThemeToken("--background-card"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
  };
});

// 80 evenly log-spaced x's between candidate_min_s and fit_max_s — enough to
// look smooth on a log x-axis without bloating the dataset.
const yAxisTitle = computed(() => `Power (${props.perKg ? "W/kg" : "W"})`);

const bandXs = computed<number[]>(() => {
  const d = props.data;
  const xLo = Math.log(d.candidate_min_s);
  const xHi = Math.log(d.fit_max_s);
  const n = 80;
  return Array.from({ length: n }, (_, i) => Math.exp(xLo + ((xHi - xLo) * i) / (n - 1)));
});

const equation = computed(() => {
  const d = props.data;
  if (d.slope == null || d.intercept == null) return "";
  const a = d.slope.toFixed(props.perKg ? 2 : 1);
  const b = d.intercept.toFixed(props.perKg ? 2 : 0);
  const sign = d.intercept >= 0 ? "+" : "−";
  return `P(t) = ${a} · ln(t) ${sign} ${Math.abs(Number(b))}`;
});

const legendItems = computed<ChartSeriesLegendItem[]>(() => [
  { label: "Regression", color: "var(--data-slate-dark)", shape: "line" },
  { label: "Band (± 2·SD)", color: "var(--data-bar-muted)", shape: "dashed" },
  { label: "Fit window (10 min – 4 h)", color: "var(--data-ink)", shape: "point" },
  { label: "Anaerobic (above band)", color: "var(--data-brand)", shape: "point" },
  { label: "Candidate inside band", color: "var(--data-slate)", shape: "point" },
  { label: "Below band", color: "var(--data-slate-darker)", shape: "point" },
  ...(props.data.map_power != null
    ? [{ label: "MAP point", color: "var(--data-endurance)", shape: "point" as const }]
    : []),
]);

const chartData = computed<ChartData<"line">>(() => {
  const d = props.data;
  const band = 2 * (d.residual_sd ?? 0);
  const xs = bandXs.value;

  // Color the chosen MAP point separately from other in_band candidates.
  const inBandOthers = d.candidates.filter(
    (c) => c.status === "in_band" && c.duration_s !== d.map_duration_s
  );
  const mapPoint = d.candidates.find(
    (c) => c.duration_s === d.map_duration_s && c.status === "in_band"
  );

  const datasets: any[] = [
    {
      label: "Upper band (+2·SD)",
      data: xs.map((x) => ({ x, y: predict(x) + band })),
      borderColor: chartTheme.value.band,
      borderDash: [4, 4],
      borderWidth: 1.2,
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    },
    {
      label: "Lower band (−2·SD)",
      data: xs.map((x) => ({ x, y: predict(x) - band })),
      borderColor: chartTheme.value.band,
      borderDash: [4, 4],
      borderWidth: 1.2,
      pointRadius: 0,
      tension: 0,
      fill: "-1",
      backgroundColor: chartTheme.value.bandFill,
      showLine: true,
    },
    {
      label: "Regression",
      data: xs.map((x) => ({ x, y: predict(x) })),
      borderColor: chartTheme.value.regression,
      borderWidth: 2,
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    },
    {
      label: "Fit window (10 min – 4 h)",
      data: d.fit_points.map((p) => ({ x: p.duration_s, y: p.max_power })),
      borderColor: "transparent",
      backgroundColor: chartTheme.value.fit,
      pointBackgroundColor: chartTheme.value.fit,
      pointBorderColor: chartTheme.value.fit,
      pointRadius: 4,
      pointHoverRadius: 6,
      showLine: false,
    },
    {
      label: "Anaerobic-dominated (above band)",
      data: d.candidates
        .filter((c) => c.status === "above")
        .map((c) => ({ x: c.duration_s, y: c.max_power })),
      borderColor: "transparent",
      backgroundColor: chartTheme.value.above,
      pointBackgroundColor: chartTheme.value.above,
      pointBorderColor: chartTheme.value.above,
      pointRadius: 4,
      pointHoverRadius: 6,
      showLine: false,
    },
    {
      label: "Candidate inside band",
      data: inBandOthers.map((c) => ({ x: c.duration_s, y: c.max_power })),
      borderColor: "transparent",
      backgroundColor: chartTheme.value.inBand,
      pointBackgroundColor: chartTheme.value.inBand,
      pointBorderColor: chartTheme.value.inBand,
      pointRadius: 3.5,
      pointHoverRadius: 5.5,
      showLine: false,
    },
    {
      label: "Below band",
      data: d.candidates
        .filter((c) => c.status === "below")
        .map((c) => ({ x: c.duration_s, y: c.max_power })),
      borderColor: "transparent",
      backgroundColor: chartTheme.value.below,
      pointBackgroundColor: chartTheme.value.below,
      pointBorderColor: chartTheme.value.below,
      pointRadius: 3.5,
      pointHoverRadius: 5.5,
      showLine: false,
    },
  ];
  if (mapPoint) {
    datasets.push({
      label: `MAP (TMAP = ${fmtDurationShort(mapPoint.duration_s)})`,
      data: [{ x: mapPoint.duration_s, y: mapPoint.max_power }],
      borderColor: chartTheme.value.map,
      backgroundColor: chartTheme.value.map,
      pointBackgroundColor: chartTheme.value.map,
      pointBorderColor: chartTheme.value.mapBorder,
      pointBorderWidth: 2,
      pointRadius: 7,
      pointHoverRadius: 8,
      showLine: false,
    });
  }
  return { datasets };
});

const mapAnnotationPlugin: Plugin<"line"> = {
  id: "mapCalloutAnnotation",
  afterDatasetsDraw(chart) {
    const d = props.data;
    if (d.map_power == null || d.map_duration_s == null) return;
    const xScale = chart.scales.x;
    const yScale = chart.scales.y;
    const { left, right, top, bottom } = chart.chartArea;
    if (!xScale || !yScale) return;

    const px = xScale.getPixelForValue(d.map_duration_s);
    const py = yScale.getPixelForValue(d.map_power);
    if (px < left || px > right || py < top || py > bottom) return;

    const ctx = chart.ctx;
    const theme = chartTheme.value;
    ctx.save();
    ctx.strokeStyle = theme.map;
    ctx.lineWidth = 1.2;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(px, top);
    ctx.lineTo(px, bottom);
    ctx.moveTo(left, py);
    ctx.lineTo(px, py);
    ctx.stroke();

    const text = `MAP ${fmtPower(d.map_power, props.perKg)} · TMAP ${fmtDurationShort(d.map_duration_s)}`;
    ctx.setLineDash([]);
    ctx.font = "600 11px ui-monospace, SFMono-Regular, Menlo, monospace";
    const textWidth = ctx.measureText(text).width;
    const w = textWidth + 12;
    const h = 19;
    const placeRight = px + 10 + w <= right - 4;
    const rx = placeRight ? px + 10 : Math.max(left + 4, px - 10 - w);
    const ry = Math.max(top + 4, Math.min(bottom - h - 4, py - h / 2));
    ctx.fillStyle = theme.card;
    ctx.strokeStyle = theme.map;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(rx, ry, w, h, 4);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = theme.map;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, rx + w / 2, ry + h / 2 + 0.5);
    ctx.restore();
  },
};

const chartPlugins = [mapAnnotationPlugin];

const options = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "nearest", intersect: true },
  layout: {
    // The corner bar overhangs the frame; the plot clears it by the shared amount.
    padding: { top: selectorBarHeight.value, right: 14, left: 4, bottom: 4 },
  },
  scales: {
    x: {
      type: "logarithmic",
      title: { display: true, text: "Duration", color: chartTheme.value.axis },
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.axis,
        callback: (v) => {
          const n = Number(v);
          const nice = [60, 180, 300, 600, 1200, 1800, 3600, 7200, 14400];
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

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

function fmtResidual(value: number): string {
  return props.perKg ? fmtPower(value, true) : `${value.toFixed(1)} W`;
}

function predict(t: number): number {
  const d = props.data;
  return (d.slope ?? 0) * Math.log(t / 60) + (d.intercept ?? 0);
}
</script>

<template>
  <div class="map-chart">
    <div class="brief-strip">
      <div class="brief-head">
        <span class="swatch" aria-hidden="true" />
        <strong class="brief-name">Pinot &amp; Grappe (2014) log-linear model</strong>
        <code class="formula">{{ equation || "P(t) = a · ln(t) + b" }}</code>
      </div>
      <p class="brief-desc">
        Fits the aerobic power–duration line over {{ fmtDurationShort(data.fit_min_s) }}–{{
          fmtDurationShort(data.fit_max_s)
        }}, projects a ±2·SD tolerance band toward shorter durations, and picks the shortest
        candidate inside the band (before anaerobic power breaks above it) as MAP at
        T<sub>MAP</sub>.
      </p>
      <div class="param-row">
        <span class="param-chip accent">
          <span class="param-label">MAP <MetricHint metric="map" /></span>
          <span class="param-value">
            {{ data.map_power != null ? fmtPower(data.map_power, perKg) : "—" }}
          </span>
        </span>
        <span class="param-chip">
          <span class="param-label">T<sub>MAP</sub></span>
          <span class="param-value">
            {{ data.map_duration_s != null ? fmtDurationShort(data.map_duration_s) : "—" }}
          </span>
        </span>
        <span class="param-chip">
          <span class="param-label">R²</span>
          <span class="param-value">
            {{ data.r_squared != null ? data.r_squared.toFixed(3) : "—" }}
          </span>
        </span>
        <span class="param-chip">
          <span class="param-label">Residual SD</span>
          <span class="param-value">
            {{ data.residual_sd != null ? fmtResidual(data.residual_sd) : "—" }}
          </span>
        </span>
        <span class="param-chip">
          <span class="param-label">Fit window</span>
          <span class="param-value">
            {{ fmtDurationShort(data.fit_min_s) }}–{{ fmtDurationShort(data.fit_max_s) }}
          </span>
        </span>
      </div>
      <p v-if="data.map_power == null && data.slope != null" class="hint">
        No deflection found in the
        {{ fmtDurationShort(data.candidate_min_s) }}–{{ fmtDurationShort(data.candidate_max_s) }}
        candidate window.
      </p>
    </div>

    <div class="chart-wrap">
      <ChartSelectorBar @height="onSelectorBarHeight">
        <ChartLegendSelect :title="equation ? `MAP · ${equation}` : 'MAP'">
          <template #default>
            <ChartSeriesLegend :items="legendItems" />
          </template>
        </ChartLegendSelect>
      </ChartSelectorBar>
      <div class="plot">
        <Line :data="chartData" :options="options" :plugins="chartPlugins" />
      </div>
      <ChartInlineLegend :items="legendItems" />
    </div>
  </div>
</template>

<style scoped>
.map-chart {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);

  .brief-strip {
    display: flex;
    flex-direction: column;
    padding: var(--numbers-12) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);
    gap: var(--numbers-8);
  }

  .brief-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--numbers-8);
  }

  .swatch {
    display: inline-block;
    width: var(--numbers-10);
    height: var(--numbers-10);
    border-radius: 50%;
    background: var(--data-endurance);
  }

  .brief-name {
    color: var(--content-primary);
    font-size: var(--text-size-body);
    font-weight: var(--font-weight-semibold);
  }

  .formula {
    padding: var(--numbers-2) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    color: var(--content-primary);
    font-family: var(--font-family-mono);
    font-size: var(--text-size-caption);
  }

  .brief-desc {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .param-row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--numbers-8);
  }

  .param-chip {
    display: inline-flex;
    align-items: baseline;
    padding: var(--numbers-4) var(--numbers-10);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    font-size: var(--text-size-caption);
    gap: var(--numbers-6);
  }

  .param-chip.accent {
    border-color: var(--border-brand);
  }

  .param-label {
    display: inline-flex;
    align-items: center;
    color: var(--content-secondary);
    gap: var(--numbers-4);
  }

  .param-value {
    color: var(--content-primary);
    font-family: var(--font-family-mono);
    font-variant-numeric: tabular-nums;
    font-weight: var(--font-weight-semibold);
  }

  .hint {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-annotation);
  }

  /* Same framing as the other plots, so the corner bar has a border to sit on. */
  .chart-wrap {
    position: relative;
    display: flex;
    overflow: hidden;
    height: var(--chart-height, clamp(320px, 60vh, 480px));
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
}
</style>
