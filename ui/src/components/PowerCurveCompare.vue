<script setup lang="ts">
import { computed, ref, useSlots } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  Chart as ChartJS,
  type ChartOptions,
  type Plugin,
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
import type { RidePowerCurve, AthletePowerCurve, PowerZoneReference } from "../lib/api";
import { fmtDurationShort, fmtPower, hasPositiveWeight, scalePower } from "../lib/format";
import { readThemeToken, type ThemeToken } from "../lib/theme";
import { formatIsoDay } from "../lib/timeWindow";
import {
  buildPowerZones,
  normalizePowerZoneReference,
  ZONE_COLOR_TOKENS,
  type PowerZoneAnchors,
  type PowerZoneDisplay,
  type ZoneSystem,
} from "../lib/zones";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import FloatingTooltip from "./FloatingTooltip.vue";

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

const props = defineProps<{
  ride: RidePowerCurve | null;
  athlete: AthletePowerCurve | null;
  athleteLabel?: string;
  /** When `false`, no title row is shown inside the chart frame. Default label is "Power curve". */
  heading?: string | false;
  ftp?: number | null;
  map?: number | null;
  anchors?: PowerZoneAnchors;
  weightKg?: number | null;
  defaultZoneReference?: PowerZoneReference | null;
  zoneSystem?: ZoneSystem | null;
  /** Overlay MMP curves for extra time windows. Replaces the single athlete series. */
  windows?: {
    id: string;
    label: string;
    colorToken: ThemeToken;
    points: { duration_s: number; max_power: number; best_day?: string | null }[];
  }[];
  /** Y-axis unit. Heart-rate curves reuse this chart with `bpm`. */
  unit?: "W" | "W/kg" | "bpm" | "rpm";
}>();

const scaleForPerKg = computed(() => props.unit === "W/kg" && hasPositiveWeight(props.weightKg));
const unitSuffix = computed(() =>
  props.unit === "bpm" ? "bpm" : props.unit === "rpm" ? "rpm" : "W"
);
const yAxisTitle = computed(() =>
  props.unit === "bpm"
    ? "Heart rate (bpm)"
    : props.unit === "rpm"
      ? "Cadence (rpm)"
      : `Power (${props.unit ?? "W"})`
);

const zoneDisplay = defineModel<PowerZoneDisplay>("zoneDisplay", { default: "none" });

const slots = useSlots();
const hasSelectorBar = computed(() => Boolean(slots.selectors));
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

const { resolved } = useTheme();

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value;
  return {
    aggregate: readThemeToken("--data-slate-dark"),
    aggregateFill: readThemeToken("--data-comparison-fill"),
    ride: readThemeToken("--data-brand"),
    rideFill: readThemeToken("--data-brand-fill"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    ink: readThemeToken("--data-ink"),
    zoneFills: ZONE_COLOR_TOKENS.map((token) => readThemeToken(token)),
  };
});

const effectiveAnchors = computed<PowerZoneAnchors>(() => ({
  ftp: props.ftp,
  map: props.map,
  ...props.anchors,
}));

const activeZoneSystem = computed<PowerZoneReference | null>(() => {
  const system =
    zoneDisplay.value !== "none"
      ? zoneDisplay.value
      : (props.defaultZoneReference ?? props.zoneSystem ?? null);
  return system == null ? null : normalizePowerZoneReference(system);
});

const zoneBands = computed(() => {
  if (props.unit === "W/kg" && !hasPositiveWeight(props.weightKg)) return [];
  const system = activeZoneSystem.value;
  if (system == null) return [];
  return buildPowerZones(system, effectiveAnchors.value).map((zone, index) => ({
    key: zone.key,
    label: zone.label,
    min:
      zone.minWatts == null ? null : scalePower(zone.minWatts, scaleForPerKg.value, props.weightKg),
    max:
      zone.maxWatts == null ? null : scalePower(zone.maxWatts, scaleForPerKg.value, props.weightKg),
    fill: chartTheme.value.zoneFills[index],
  }));
});

const zoneAnchorValues = computed(() => {
  if (props.unit === "W/kg" && !hasPositiveWeight(props.weightKg)) return [];
  const system = activeZoneSystem.value;
  if (system == null || zoneBands.value.length === 0) return [];
  const anchors = effectiveAnchors.value;
  let values: (number | null | undefined)[] = [];
  if (system === "coggan") values = [anchors.ftp];
  else if (system === "esie") values = [anchors.map];
  else {
    const t1 = system === "lactate" ? anchors.lt1 : anchors.vt1;
    const t2 = system === "lactate" ? anchors.lt2 : anchors.vt2;
    const map = zoneBands.value.length >= 6 && positive(anchors.map) ? [anchors.map] : [];
    values = [t1, t2, ...map];
  }
  return values
    .filter(positive)
    .map((value) => scalePower(value, scaleForPerKg.value, props.weightKg));
});

function positive(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value) && value > 0;
}

const zoneBandsPlugin: Plugin<"line"> = {
  id: "zoneWattBands",
  beforeDraw(chart) {
    const bands = zoneBands.value;
    if (bands.length === 0) return;
    const yScale = chart.scales.y;
    const { left, right, top, bottom } = chart.chartArea;
    const ctx = chart.ctx;
    ctx.save();
    for (const band of bands) {
      const yMax = band.max == null ? yScale.max : band.max;
      const yMin = band.min == null ? yScale.min : band.min;
      const pyTop = Math.max(top, yScale.getPixelForValue(yMax));
      const pyBot = Math.min(bottom, yScale.getPixelForValue(yMin));
      if (pyBot <= pyTop) continue;
      ctx.globalAlpha = 0.16;
      ctx.fillStyle = band.fill;
      ctx.fillRect(left, pyTop, right - left, pyBot - pyTop);
    }
    for (const anchor of zoneAnchorValues.value) {
      const py = yScale.getPixelForValue(anchor);
      if (py >= top && py <= bottom) {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = chartTheme.value.ink;
        ctx.setLineDash([4, 3]);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(left, py);
        ctx.lineTo(right, py);
        ctx.stroke();
      }
    }
    ctx.restore();
  },
};

const chartPlugins = [zoneBandsPlugin];

const showHeading = computed(() => props.heading !== false);

const headingText = computed(() => {
  if (props.heading === false) return "";
  if (typeof props.heading === "string" && props.heading.length > 0) return props.heading;
  return "Power curve";
});

const chartData = computed<ChartData<"line">>(() => {
  void chartTheme.value;
  const datasets: any[] = [];
  if (props.ride) {
    datasets.push({
      label: "This ride",
      data: props.ride.points.map((p) => ({ x: p.duration_s, y: p.max_power })),
      borderColor: chartTheme.value.ride,
      backgroundColor: chartTheme.value.rideFill,
      borderWidth: 2,
      pointRadius: 3,
      pointHoverRadius: 5.5,
      tension: 0.25,
      fill: true,
    });
  }
  if (props.windows && props.windows.length > 0) {
    for (const series of props.windows) {
      if (series.points.length === 0) continue;
      datasets.push({
        label: series.label,
        data: series.points.map((p) => ({
          x: p.duration_s,
          y: p.max_power,
          day: p.best_day ?? null,
        })),
        borderColor: readThemeToken(series.colorToken),
        backgroundColor: "transparent",
        borderWidth: 2,
        pointRadius: 2.5,
        pointHoverRadius: 5,
        tension: 0.25,
        fill: false,
      });
    }
  } else if (props.athlete) {
    datasets.push({
      label: props.athleteLabel ?? "Best (last 3 months)",
      data: props.athlete.points.map((p) => ({
        x: p.duration_s,
        y: p.max_power,
        day: p.best_day,
      })),
      borderColor: chartTheme.value.aggregate,
      backgroundColor: chartTheme.value.aggregateFill,
      borderWidth: 1.8,
      borderDash: [5, 4],
      pointRadius: 2.5,
      pointHoverRadius: 5,
      tension: 0.25,
      fill: false,
    });
  }
  return { datasets };
});

const aggregateInfo = computed(() => {
  const a = props.athlete;
  if (!a) return null;
  const outliersLabel =
    a.exclude_outliers && a.excluded_outliers > 0
      ? `${a.excluded_outliers} outlier values dropped`
      : a.exclude_outliers
        ? "Outlier filtering on — none dropped"
        : "Outlier exclusion off";
  return {
    rideCount: a.ride_count,
    outliersLabel,
  };
});

const options = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "index", intersect: false },
  layout: {
    padding: {
      // The bar overhangs the frame; the plot clears it by the shared amount.
      top: hasSelectorBar.value ? selectorBarHeight.value : 40,
      right: 10,
      left: 4,
      bottom: 4,
    },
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
          // Only label "nice" durations on the log axis.
          const nice = [1, 5, 10, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200];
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
    legend: {
      display: false,
    },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtDurationShort(items[0].parsed.x ?? 0),
        // The colour box already says which curve this is, so name the day the
        // effort was ridden instead of repeating the window.
        label: (ctx: TooltipItem<"line">) => {
          const value =
            props.unit == null || props.unit === "W" || props.unit === "W/kg"
              ? fmtPower(ctx.parsed.y, props.unit === "W/kg")
              : `${Math.round(ctx.parsed.y ?? 0)} ${unitSuffix.value}`;
          const day = (ctx.raw as { day?: string | null } | null)?.day;
          return day ? `${value} · ${formatIsoDay(day)}` : `${ctx.dataset.label}: ${value}`;
        },
      },
    },
  },
}));
</script>

<template>
  <div class="pc-chart" :data-zone-system="activeZoneSystem ?? 'none'">
    <div v-if="showHeading" class="chart-header">
      <span class="dot" aria-hidden="true" />
      <span class="title">{{ headingText }}</span>
    </div>
    <!-- Outside the padded wrap, so the bar meets the figure's own border. -->
    <ChartSelectorBar v-if="hasSelectorBar" @height="onSelectorBarHeight">
      <slot name="selectors" />
    </ChartSelectorBar>
    <div class="pc-chart-wrap">
      <div v-if="!hasSelectorBar" class="pc-chart-overlay">
        <div class="pc-legend-inline">
          <div v-if="ride" class="pc-leg-row">
            <span class="legend-swatch ride" aria-hidden="true" />
            <span>This ride</span>
          </div>
          <div v-if="athlete" class="pc-leg-row">
            <span class="legend-swatch agg" aria-hidden="true" />
            <span>{{ athleteLabel ?? "Best" }}</span>
          </div>
        </div>
        <FloatingTooltip v-if="aggregateInfo" placement="bottom-end" class="pc-info-wrap">
          <template #default="{ tooltipId }">
            <button
              type="button"
              class="pc-info-btn"
              aria-label="Aggregation details"
              :aria-describedby="tooltipId"
            >
              <i class="fa-solid fa-circle-info" aria-hidden="true" />
            </button>
          </template>
          <template #tooltipContent>
            <p class="pc-tip-line">
              <i class="fa-solid fa-person-biking" aria-hidden="true" />
              <span>Based on {{ aggregateInfo.rideCount }} rides</span>
            </p>
            <p class="pc-tip-line">
              <i class="fa-solid fa-filter" aria-hidden="true" />
              <span>{{ aggregateInfo.outliersLabel }}</span>
            </p>
          </template>
        </FloatingTooltip>
      </div>
      <slot v-if="$slots.placeholder" name="placeholder" />
      <template v-else>
        <Line :data="chartData" :options="options" :plugins="chartPlugins" />
        <slot name="notice" />
      </template>
    </div>
  </div>
</template>

<style scoped>
/* Same header + wrap pattern as MetricChart.vue and ElevationBrushPanel.vue */
.pc-chart {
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

.chart-header {
  display: flex;
  flex-shrink: 0;
  align-items: baseline;
  margin-bottom: var(--numbers-4);
  gap: var(--numbers-8);
}

.dot {
  display: inline-block;
  width: var(--numbers-9);
  height: var(--numbers-9);
  border-radius: 50%;
  background: var(--data-brand);
  transform: translateY(-1px);
}

.title {
  font-size: var(--text-size-chart-title);
  font-weight: var(--font-weight-semibold);
}

.pc-chart-wrap {
  position: relative;
  min-height: 0;
  flex: 1;
}

.pc-chart-overlay {
  position: absolute;
  z-index: 2;
  top: var(--numbers-10);
  right: 0;
  display: flex;
  max-width: calc(100% - var(--numbers-28));
  align-items: center;
  gap: var(--numbers-9);
  pointer-events: none;
}

.pc-legend-inline {
  display: flex;
  flex-flow: row wrap;
  align-items: center;
  justify-content: flex-end;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-10);
  line-height: var(--line-height-snug);
}

.pc-leg-row {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  gap: var(--numbers-6);
}

.legend-swatch {
  display: inline-block;
  width: var(--numbers-18);
  height: var(--numbers-2);
  flex-shrink: 0;
  vertical-align: middle;
}

.legend-swatch.ride {
  background: var(--data-brand);
}

.legend-swatch.agg {
  background: var(--data-slate-dark);
  background-image: linear-gradient(to right, var(--data-slate-dark) 0 4px, transparent 4px 8px);
  background-size: var(--numbers-8) 100%;
}

.pc-info-wrap {
  flex-shrink: 0;
  align-items: center;
  pointer-events: auto;
}

.pc-info-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: var(--text-size-caption);
  line-height: var(--line-height-none);
}

.pc-info-btn i {
  display: block;
  line-height: var(--line-height-none);
}

.pc-info-btn:hover,
.pc-info-btn:focus-visible {
  color: var(--content-brand);
  outline: none;
}

.pc-info-btn:focus-visible {
  box-shadow: 0 0 0 2px var(--border-focus);
}

.pc-tip-line {
  display: flex;
  align-items: flex-start;
  margin: 0;
  gap: var(--numbers-8);
}

.pc-tip-line + .pc-tip-line {
  margin-top: var(--numbers-6);
}

.pc-tip-line i {
  width: var(--numbers-16);
  flex-shrink: 0;
  margin-top: var(--numbers-2);
  color: var(--content-tertiary);
  text-align: center;
}

@media (width <= 800px) {
  .pc-chart {
    padding: var(--numbers-8);
  }
}
</style>
