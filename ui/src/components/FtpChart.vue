<script setup lang="ts">
import { computed, ref, watch } from "vue";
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
import { onSegmentedKeydown } from "../composables/useSegmentedTabs";
import { useTheme } from "../composables/useTheme";
import type { AthleteFtp, FtpMethod } from "../lib/api";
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

type EstimationView = "compare" | FtpMethod;

interface ParamChip {
  key: string;
  label: string;
  value: string;
  accent?: boolean;
}

interface ModelBrief {
  name: string;
  colorVar: string;
  formula: string;
  description: string;
  params: ParamChip[];
}

const props = withDefaults(defineProps<{ data: AthleteFtp; perKg?: boolean }>(), {
  perKg: false,
});

const { resolved } = useTheme();

const activeView = ref<EstimationView>("compare");
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    ftp20: readThemeToken("--content-amber"),
    ftp60: readThemeToken("--data-endurance"),
    cp2: readThemeToken("--data-sky"),
    cp2Line: readThemeToken("--data-sky-muted"),
    cp3: readThemeToken("--data-purple"),
    cp3Line: readThemeToken("--data-purple-muted"),
    brand: readThemeToken("--data-brand"),
    point: readThemeToken("--data-ink"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    card: readThemeToken("--background-card"),
    borderInverse: readThemeToken("--border-inverse"),
  };
});

const conversionPct = computed(() => Math.round(props.data.cp_to_ftp_ratio * 100));

const mmp20 = computed<number | null>(() => {
  const fromPoints = props.data.fit_points.find((p) => p.duration_s === 1200)?.max_power;
  if (fromPoints != null) return fromPoints;
  return props.data.ftp_20min != null ? props.data.ftp_20min / 0.95 : null;
});

const mmp60 = computed<number | null>(() => props.data.ftp_60min);

const viewOptions = computed<
  { value: EstimationView; label: string; colorVar?: string; disabled: boolean }[]
>(() => [
  { value: "compare", label: "Compare", disabled: false },
  {
    value: "ftp_20min",
    label: "20-min × 0.95",
    colorVar: "var(--content-amber)",
    disabled: props.data.ftp_20min == null,
  },
  {
    value: "ftp_60min",
    label: "60-min direct",
    colorVar: "var(--data-endurance)",
    disabled: props.data.ftp_60min == null,
  },
  {
    value: "ftp_cp2",
    label: "2-param CP",
    colorVar: "var(--data-sky)",
    disabled: props.data.cp2 == null,
  },
  {
    value: "ftp_cp3",
    label: "3-param Morton",
    colorVar: "var(--data-purple)",
    disabled: props.data.cp3 == null,
  },
]);

const activeBrief = computed<ModelBrief | null>(() => {
  const d = props.data;
  if (activeView.value === "ftp_20min" && d.ftp_20min != null) {
    const raw = mmp20.value ?? d.ftp_20min / 0.95;
    const drop = raw - d.ftp_20min;
    return {
      name: "20-min × 0.95 (Allen & Coggan)",
      colorVar: "var(--content-amber)",
      formula: "FTP = 0.95 × MMP(20 min)",
      description:
        "Classic field-test proxy: discounts best 20-minute mean-maximal power by 5% to remove the typical severe-domain (W′) contribution over an all-out 20-minute effort.",
      params: [
        { key: "ftp", label: "FTP", value: fmtPower(d.ftp_20min, props.perKg), accent: true },
        { key: "mmp20", label: "MMP 20m", value: fmtPower(raw, props.perKg) },
        {
          key: "discount",
          label: "Discount",
          value: `−5% (−${fmtPower(drop, props.perKg)})`,
        },
      ],
    };
  }
  if (activeView.value === "ftp_60min" && d.ftp_60min != null) {
    return {
      name: "60-min direct",
      colorVar: "var(--data-endurance)",
      formula: "FTP = MMP(60 min)",
      description:
        "Direct best 60-minute mean-maximal power with no model assumption. Most faithful when a maximal 1-hour effort exists in the window; underestimates otherwise.",
      params: [
        { key: "ftp", label: "FTP", value: fmtPower(d.ftp_60min, props.perKg), accent: true },
        { key: "mmp60", label: "MMP 60m", value: fmtPower(d.ftp_60min, props.perKg) },
        { key: "window", label: "Duration", value: "60 min" },
      ],
    };
  }
  if (activeView.value === "ftp_cp2" && d.cp2) {
    return {
      name: "2-parameter Critical Power (Monod & Scherrer)",
      colorVar: "var(--data-sky)",
      formula: `P(t) = CP + W′ / t · FTP = ${conversionPct.value}% CP`,
      description: `Hyperbolic power–duration model fitted over ${d.fit_min_s / 60}–${d.fit_max_s / 60} min. CP is the aerobic ceiling (heavy/severe boundary); W′ is the finite severe-domain work battery sustainable above CP (shaded on the curve).`,
      params: [
        ...(d.ftp_cp2 != null
          ? [
              {
                key: "ftp",
                label: `FTP (${conversionPct.value}% CP)`,
                value: fmtPower(d.ftp_cp2, props.perKg),
                accent: true,
              },
            ]
          : []),
        { key: "cp", label: "CP", value: fmtPower(d.cp2.cp, props.perKg) },
        { key: "wprime", label: "W′", value: fmtWPrime(d.cp2.w_prime_j) },
        { key: "r2", label: "R²", value: d.cp2.r_squared.toFixed(3) },
      ],
    };
  }
  if (activeView.value === "ftp_cp3" && d.cp3) {
    const pMax = d.cp3.k_s < 0 ? d.cp3.cp - d.cp3.w_prime_j / d.cp3.k_s : null;
    return {
      name: "3-parameter Critical Power (Morton, 1996)",
      colorVar: "var(--data-purple)",
      formula: `P(t) = CP + W′ / (t − k) · FTP = ${conversionPct.value}% CP`,
      description:
        "Extends 2-param CP with time constant k < 0 so predicted power approaches a finite peak ceiling Pmax = CP − W′/k as t → 0, avoiding the infinite-power singularity.",
      params: [
        ...(d.ftp_cp3 != null
          ? [
              {
                key: "ftp",
                label: `FTP (${conversionPct.value}% CP)`,
                value: fmtPower(d.ftp_cp3, props.perKg),
                accent: true,
              },
            ]
          : []),
        { key: "cp", label: "CP", value: fmtPower(d.cp3.cp, props.perKg) },
        { key: "wprime", label: "W′", value: fmtWPrime(d.cp3.w_prime_j) },
        { key: "k", label: "k", value: `${d.cp3.k_s.toFixed(0)} s` },
        ...(pMax != null && Number.isFinite(pMax) && pMax > 0
          ? [{ key: "pmax", label: "Pmax", value: fmtPower(pMax, props.perKg) }]
          : []),
        { key: "r2", label: "R²", value: d.cp3.r_squared.toFixed(3) },
      ],
    };
  }
  return null;
});

const legendTitle = computed(() => {
  switch (activeView.value) {
    case "ftp_20min":
      return "20-min × 0.95";
    case "ftp_60min":
      return "60-min direct";
    case "ftp_cp2":
      return "2-param CP";
    case "ftp_cp3":
      return "3-param Morton";
    default:
      return "FTP";
  }
});

const legendItems = computed<ChartSeriesLegendItem[]>(() => {
  const d = props.data;
  const view = activeView.value;
  if (view === "ftp_20min") {
    return [
      { label: "MMP 20 min", color: "var(--content-amber)", shape: "point" },
      { label: "FTP (0.95 × MMP 20m)", color: "var(--content-amber)", shape: "dashed" },
      { label: "Record powers", color: "var(--data-ink)", shape: "point" },
    ];
  }
  if (view === "ftp_60min") {
    return [
      { label: "MMP 60 min", color: "var(--data-endurance)", shape: "point" },
      { label: "FTP direct", color: "var(--data-endurance)", shape: "dashed" },
      { label: "Record powers", color: "var(--data-ink)", shape: "point" },
    ];
  }
  if (view === "ftp_cp2") {
    return [
      { label: "P(t) = CP + W′/t", color: "var(--data-sky)", shape: "line" },
      { label: "CP asymptote", color: "var(--data-sky-muted)", shape: "dashed" },
      { label: `FTP (${conversionPct.value}% CP)`, color: "var(--data-brand)", shape: "dashed" },
      {
        label: `Fit points (${d.fit_min_s / 60}–${d.fit_max_s / 60} min)`,
        color: "var(--data-ink)",
        shape: "point",
      },
    ];
  }
  if (view === "ftp_cp3") {
    return [
      { label: "P(t) = CP + W′/(t − k)", color: "var(--data-purple)", shape: "line" },
      { label: "CP asymptote", color: "var(--data-purple-muted)", shape: "dashed" },
      { label: `FTP (${conversionPct.value}% CP)`, color: "var(--data-brand)", shape: "dashed" },
      {
        label: `Fit points (${d.fit_min_s / 60}–${d.fit_max_s / 60} min)`,
        color: "var(--data-ink)",
        shape: "point",
      },
    ];
  }
  return [
    ...(d.cp2
      ? [
          { label: "2-param CP fit", color: "var(--data-sky)", shape: "line" as const },
          { label: "CP (2-param)", color: "var(--data-sky-muted)", shape: "dashed" as const },
        ]
      : []),
    ...(d.cp3
      ? [
          { label: "3-param Morton fit", color: "var(--data-purple)", shape: "line" as const },
          { label: "CP (3-param)", color: "var(--data-purple-muted)", shape: "dashed" as const },
        ]
      : []),
    ...(d.ftp_20min != null
      ? [{ label: "20-min × 0.95", color: "var(--content-amber)", shape: "dashed" as const }]
      : []),
    ...(d.ftp_60min != null
      ? [{ label: "60-min direct", color: "var(--data-endurance)", shape: "dashed" as const }]
      : []),
    {
      label: `Record powers (${d.fit_min_s / 60}–${d.fit_max_s / 60} min)`,
      color: "var(--data-ink)",
      shape: "point",
    },
  ];
});

const xMin = computed(() => Math.max(60, props.data.fit_min_s * 0.6));
const xMax = computed(() => Math.max(4200, props.data.fit_max_s * 3.5));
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
  const view = activeView.value;
  const xs = curveXs.value;
  const datasets: any[] = [];

  if ((view === "compare" || view === "ftp_cp2") && d.cp2) {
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
      borderWidth: 1.4,
      borderDash: [5, 4],
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
    if (view === "ftp_cp2" && d.ftp_cp2 != null) {
      datasets.push({
        label: `FTP (${conversionPct.value}% CP) = ${fmtPower(d.ftp_cp2, props.perKg)}`,
        data: [
          { x: xMin.value, y: d.ftp_cp2 },
          { x: xMax.value, y: d.ftp_cp2 },
        ],
        borderColor: chartTheme.value.brand,
        borderWidth: 1.4,
        borderDash: [3, 3],
        pointRadius: 0,
        tension: 0,
        fill: false,
        showLine: true,
      });
    }
  }

  if ((view === "compare" || view === "ftp_cp3") && d.cp3) {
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
      borderWidth: 1.4,
      borderDash: [5, 4],
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
    if (view === "ftp_cp3" && d.ftp_cp3 != null) {
      datasets.push({
        label: `FTP (${conversionPct.value}% CP) = ${fmtPower(d.ftp_cp3, props.perKg)}`,
        data: [
          { x: xMin.value, y: d.ftp_cp3 },
          { x: xMax.value, y: d.ftp_cp3 },
        ],
        borderColor: chartTheme.value.brand,
        borderWidth: 1.4,
        borderDash: [3, 3],
        pointRadius: 0,
        tension: 0,
        fill: false,
        showLine: true,
      });
    }
  }

  if ((view === "compare" || view === "ftp_20min") && d.ftp_20min != null) {
    datasets.push({
      label: `20-min × 0.95 = ${fmtPower(d.ftp_20min, props.perKg)}`,
      data: [
        { x: xMin.value, y: d.ftp_20min },
        { x: xMax.value, y: d.ftp_20min },
      ],
      borderColor: chartTheme.value.ftp20,
      borderWidth: view === "ftp_20min" ? 1.8 : 1.2,
      borderDash: view === "ftp_20min" ? [6, 4] : [2, 3],
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    });
  }

  if ((view === "compare" || view === "ftp_60min") && d.ftp_60min != null) {
    datasets.push({
      label: `60-min direct = ${fmtPower(d.ftp_60min, props.perKg)}`,
      data: [
        { x: xMin.value, y: d.ftp_60min },
        { x: xMax.value, y: d.ftp_60min },
      ],
      borderColor: chartTheme.value.ftp60,
      borderWidth: view === "ftp_60min" ? 1.8 : 1.2,
      borderDash: view === "ftp_60min" ? [6, 4] : [2, 3],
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
    pointRadius: view === "ftp_20min" || view === "ftp_60min" ? 3.5 : 4.5,
    pointHoverRadius: 6.5,
    showLine: false,
  });

  if (view === "ftp_20min" && mmp20.value != null) {
    datasets.push({
      label: `MMP 20 min = ${fmtPower(mmp20.value, props.perKg)}`,
      data: [{ x: 1200, y: mmp20.value }],
      borderColor: chartTheme.value.borderInverse,
      borderWidth: 2,
      backgroundColor: chartTheme.value.ftp20,
      pointBackgroundColor: chartTheme.value.ftp20,
      pointBorderColor: chartTheme.value.borderInverse,
      pointRadius: 7,
      pointHoverRadius: 8,
      showLine: false,
    });
  }

  if (view === "ftp_60min" && mmp60.value != null) {
    datasets.push({
      label: `MMP 60 min = ${fmtPower(mmp60.value, props.perKg)}`,
      data: [{ x: 3600, y: mmp60.value }],
      borderColor: chartTheme.value.borderInverse,
      borderWidth: 2,
      backgroundColor: chartTheme.value.ftp60,
      pointBackgroundColor: chartTheme.value.ftp60,
      pointBorderColor: chartTheme.value.borderInverse,
      pointRadius: 7,
      pointHoverRadius: 8,
      showLine: false,
    });
  }

  return { datasets };
});

const annotationPlugin: Plugin<"line"> = {
  id: "ftpModelAnnotations",
  afterDatasetsDraw(chart) {
    const view = activeView.value;
    if (view === "compare") return;
    const xScale = chart.scales.x;
    const yScale = chart.scales.y;
    const { left, right, top, bottom } = chart.chartArea;
    if (!xScale || !yScale) return;

    const ctx = chart.ctx;
    const theme = chartTheme.value;
    const d = props.data;
    ctx.save();

    if (view === "ftp_cp2" && d.cp2) {
      drawWPrimeShade(
        ctx,
        xScale,
        yScale,
        top,
        bottom,
        d.fit_min_s,
        d.fit_max_s,
        (t) => d.cp2!.w_prime_j / t + d.cp2!.cp,
        d.cp2.cp,
        theme.cp2
      );
      const midT = Math.sqrt(d.fit_min_s * d.fit_max_s);
      const midY =
        (yScale.getPixelForValue(d.cp2.w_prime_j / midT + d.cp2.cp) +
          yScale.getPixelForValue(d.cp2.cp)) /
        2;
      drawTag(
        ctx,
        clamp(xScale.getPixelForValue(midT), left + 6, right - 6),
        clamp(midY, top + 14, bottom - 14),
        `W′ = ${fmtWPrime(d.cp2.w_prime_j)}`,
        theme.cp2,
        theme.card,
        "center"
      );
      const cpY = yScale.getPixelForValue(d.cp2.cp);
      if (cpY >= top && cpY <= bottom) {
        drawTag(
          ctx,
          right - 6,
          clamp(cpY - 12, top + 12, bottom - 12),
          `CP = ${fmtPower(d.cp2.cp, props.perKg)}`,
          theme.cp2,
          theme.card,
          "right"
        );
      }
      if (d.ftp_cp2 != null) {
        const ftpY = yScale.getPixelForValue(d.ftp_cp2);
        if (ftpY >= top && ftpY <= bottom) {
          drawTag(
            ctx,
            right - 6,
            clamp(ftpY + 13, top + 12, bottom - 12),
            `FTP = ${fmtPower(d.ftp_cp2, props.perKg)}`,
            theme.brand,
            theme.card,
            "right"
          );
        }
      }
    } else if (view === "ftp_cp3" && d.cp3) {
      drawWPrimeShade(
        ctx,
        xScale,
        yScale,
        top,
        bottom,
        d.fit_min_s,
        d.fit_max_s,
        (t) => d.cp3!.w_prime_j / (t - d.cp3!.k_s) + d.cp3!.cp,
        d.cp3.cp,
        theme.cp3
      );
      const midT = Math.sqrt(d.fit_min_s * d.fit_max_s);
      const midY =
        (yScale.getPixelForValue(d.cp3.w_prime_j / (midT - d.cp3.k_s) + d.cp3.cp) +
          yScale.getPixelForValue(d.cp3.cp)) /
        2;
      drawTag(
        ctx,
        clamp(xScale.getPixelForValue(midT), left + 6, right - 6),
        clamp(midY, top + 14, bottom - 14),
        `W′ = ${fmtWPrime(d.cp3.w_prime_j)} · k = ${d.cp3.k_s.toFixed(0)} s`,
        theme.cp3,
        theme.card,
        "center"
      );
      const cpY = yScale.getPixelForValue(d.cp3.cp);
      if (cpY >= top && cpY <= bottom) {
        drawTag(
          ctx,
          right - 6,
          clamp(cpY - 12, top + 12, bottom - 12),
          `CP = ${fmtPower(d.cp3.cp, props.perKg)}`,
          theme.cp3,
          theme.card,
          "right"
        );
      }
      if (d.ftp_cp3 != null) {
        const ftpY = yScale.getPixelForValue(d.ftp_cp3);
        if (ftpY >= top && ftpY <= bottom) {
          drawTag(
            ctx,
            right - 6,
            clamp(ftpY + 13, top + 12, bottom - 12),
            `FTP = ${fmtPower(d.ftp_cp3, props.perKg)}`,
            theme.brand,
            theme.card,
            "right"
          );
        }
      }
    } else if (view === "ftp_20min" && d.ftp_20min != null && mmp20.value != null) {
      const x20 = xScale.getPixelForValue(1200);
      const y20 = yScale.getPixelForValue(mmp20.value);
      const yFtp = yScale.getPixelForValue(d.ftp_20min);
      ctx.strokeStyle = theme.ftp20;
      ctx.lineWidth = 1.2;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(x20, top);
      ctx.lineTo(x20, bottom);
      ctx.stroke();

      ctx.setLineDash([]);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x20 + 10, y20);
      ctx.lineTo(x20 + 10, yFtp);
      ctx.stroke();

      drawTag(
        ctx,
        clamp(x20 - 8, left + 80, right - 8),
        clamp(y20 - 12, top + 12, bottom - 12),
        `MMP(20m) = ${fmtPower(mmp20.value, props.perKg)}`,
        theme.ftp20,
        theme.card,
        "right"
      );
      drawTag(
        ctx,
        right - 6,
        clamp(yFtp + 13, top + 12, bottom - 12),
        `FTP = ${fmtPower(d.ftp_20min, props.perKg)} (× 0.95)`,
        theme.ftp20,
        theme.card,
        "right"
      );
    } else if (view === "ftp_60min" && d.ftp_60min != null) {
      const x60 = xScale.getPixelForValue(3600);
      const y60 = yScale.getPixelForValue(d.ftp_60min);
      ctx.strokeStyle = theme.ftp60;
      ctx.lineWidth = 1.2;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(x60, top);
      ctx.lineTo(x60, bottom);
      ctx.stroke();

      drawTag(
        ctx,
        clamp(x60 - 10, left + 90, right - 6),
        clamp(y60 - 14, top + 12, bottom - 12),
        `FTP = MMP(60m) = ${fmtPower(d.ftp_60min, props.perKg)}`,
        theme.ftp60,
        theme.card,
        "right"
      );
    }

    ctx.restore();
  },
};

const chartPlugins = [annotationPlugin];

const options = computed<ChartOptions<"line">>(() => {
  void activeView.value;
  return {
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
  };
});

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

function fmtWPrime(value: number): string {
  return props.perKg ? `${Math.round(value)} J/kg` : `${(value / 1000).toFixed(1)} kJ`;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function drawWPrimeShade(
  ctx: CanvasRenderingContext2D,
  xScale: { getPixelForValue: (v: number) => number },
  yScale: { getPixelForValue: (v: number) => number },
  top: number,
  bottom: number,
  tStart: number,
  tEnd: number,
  fn: (t: number) => number,
  cp: number,
  color: string
) {
  const steps = 40;
  const lo = Math.log(tStart);
  const hi = Math.log(tEnd);
  const yCp = clamp(yScale.getPixelForValue(cp), top, bottom);
  ctx.save();
  ctx.beginPath();
  for (let i = 0; i <= steps; i++) {
    const t = Math.exp(lo + ((hi - lo) * i) / steps);
    const px = xScale.getPixelForValue(t);
    const py = clamp(yScale.getPixelForValue(fn(t)), top, bottom);
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.lineTo(xScale.getPixelForValue(tEnd), yCp);
  ctx.lineTo(xScale.getPixelForValue(tStart), yCp);
  ctx.closePath();
  ctx.globalAlpha = 0.16;
  ctx.fillStyle = color;
  ctx.fill();
  ctx.restore();
}

function drawTag(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  text: string,
  color: string,
  fill: string,
  align: "left" | "center" | "right"
) {
  ctx.save();
  ctx.font = "600 11px ui-monospace, SFMono-Regular, Menlo, monospace";
  const textWidth = ctx.measureText(text).width;
  const padX = 6;
  const w = textWidth + padX * 2;
  const h = 19;
  const rx = align === "right" ? x - w : align === "center" ? x - w / 2 : x;
  const ry = y - h / 2;
  ctx.fillStyle = fill;
  ctx.strokeStyle = color;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.roundRect(rx, ry, w, h, 4);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, rx + w / 2, y + 0.5);
  ctx.restore();
}

watch(
  () => props.data,
  () => {
    const selected = viewOptions.value.find((opt) => opt.value === activeView.value);
    if (selected?.disabled) activeView.value = "compare";
  }
);
</script>

<template>
  <div class="ftp-chart">
    <div class="view-bar">
      <div
        class="segmented"
        role="tablist"
        aria-label="FTP estimation model"
        @keydown="onSegmentedKeydown"
      >
        <button
          v-for="opt in viewOptions"
          :id="`ftp-model-${opt.value}`"
          :key="opt.value"
          type="button"
          class="segmented-btn"
          :class="{ active: activeView === opt.value }"
          role="tab"
          :disabled="opt.disabled"
          :tabindex="activeView === opt.value ? 0 : -1"
          :aria-selected="activeView === opt.value"
          @click="activeView = opt.value"
        >
          <span
            v-if="opt.colorVar"
            class="tab-swatch"
            :style="{ background: opt.colorVar }"
            aria-hidden="true"
          />
          {{ opt.label }}
        </button>
      </div>
    </div>

    <div v-if="activeView === 'compare'" class="readout">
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
            <td><span class="swatch ftp20" /> 20-min × 0.95</td>
            <td class="num">
              <span v-if="data.ftp_20min != null">{{ fmtPower(data.ftp_20min, perKg) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td colspan="4" class="muted">classic field-test proxy</td>
          </tr>
          <tr>
            <td><span class="swatch ftp60" /> 60-min direct</td>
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

    <div v-else-if="activeBrief" class="brief-strip">
      <div class="brief-head">
        <span class="swatch" :style="{ background: activeBrief.colorVar }" aria-hidden="true" />
        <strong class="brief-name">{{ activeBrief.name }}</strong>
        <code class="formula">{{ activeBrief.formula }}</code>
      </div>
      <p class="brief-desc">{{ activeBrief.description }}</p>
      <div class="param-row">
        <span
          v-for="param in activeBrief.params"
          :key="param.key"
          class="param-chip"
          :class="{ accent: param.accent }"
        >
          <span class="param-label">{{ param.label }}</span>
          <span class="param-value">{{ param.value }}</span>
        </span>
      </div>
    </div>

    <div class="chart-wrap">
      <ChartSelectorBar @height="onSelectorBarHeight">
        <ChartLegendSelect :title="legendTitle">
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
.ftp-chart {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);

  .view-bar {
    display: flex;
    justify-content: flex-end;
  }

  .tab-swatch {
    display: inline-block;
    width: var(--numbers-8);
    height: var(--numbers-8);
    border-radius: 50%;
    margin-right: var(--numbers-4);
    vertical-align: middle;
  }

  .segmented-btn.active .tab-swatch {
    background: var(--content-on-brand) !important;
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
    color: var(--content-secondary);
  }

  .param-value {
    color: var(--content-primary);
    font-family: var(--font-family-mono);
    font-variant-numeric: tabular-nums;
    font-weight: var(--font-weight-semibold);
  }

  .swatch {
    display: inline-block;
    width: var(--numbers-10);
    height: var(--numbers-10);
    border-radius: 50%;
    margin-right: var(--numbers-6);
    vertical-align: middle;
  }

  .swatch.ftp20 {
    background: var(--content-amber);
  }

  .swatch.ftp60 {
    background: var(--data-endurance);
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
}
</style>
