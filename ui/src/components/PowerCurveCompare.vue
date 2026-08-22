<script setup lang="ts">
import { computed } from 'vue'
import { Line } from 'vue-chartjs'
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
} from 'chart.js'
import { useTheme } from '../composables/useTheme'
import type { RidePowerCurve, AthletePowerCurve } from '../lib/api'
import { readThemeToken } from '../lib/theme'

ChartJS.register(
  CategoryScale,
  LinearScale,
  LogarithmicScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Filler,
)

const props = defineProps<{
  ride: RidePowerCurve | null
  athlete: AthletePowerCurve | null
  athleteLabel?: string
  /** When `false`, no title row is shown inside the chart frame. Default label is "Power curve". */
  heading?: string | false
}>()

const { resolved } = useTheme()

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value
  return {
    aggregate: readThemeToken('--data-slate-dark'),
    aggregateFill: readThemeToken('--data-comparison-fill'),
    ride: readThemeToken('--data-brand'),
    rideFill: readThemeToken('--data-brand-fill'),
    grid: readThemeToken('--data-grid'),
  }
})

const showHeading = computed(() => props.heading !== false)

const headingText = computed(() => {
  if (props.heading === false) return ''
  if (typeof props.heading === 'string' && props.heading.length > 0) return props.heading
  return 'Power curve'
})

function fmtDurationShort(secs: number): string {
  if (secs < 60) return `${Math.round(secs)}s`
  if (secs < 3600) return `${Math.round(secs / 60)}m`
  const h = secs / 3600
  return h >= 10 ? `${h.toFixed(0)}h` : `${h.toFixed(1)}h`
}

const chartData = computed<ChartData<'line'>>(() => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const datasets: any[] = []
  if (props.athlete) {
    datasets.push({
      label: props.athleteLabel ?? 'Best (last 3 months)',
      data: props.athlete.points.map((p) => ({ x: p.duration_s, y: p.max_power })),
      borderColor: chartTheme.value.aggregate,
      backgroundColor: chartTheme.value.aggregateFill,
      borderWidth: 1.8,
      borderDash: [5, 4],
      pointRadius: 2.5,
      pointHoverRadius: 5,
      tension: 0.25,
      fill: false,
    })
  }
  if (props.ride) {
    datasets.push({
      label: 'This ride',
      data: props.ride.points.map((p) => ({ x: p.duration_s, y: p.max_power })),
      borderColor: chartTheme.value.ride,
      backgroundColor: chartTheme.value.rideFill,
      borderWidth: 2,
      pointRadius: 3,
      pointHoverRadius: 5.5,
      tension: 0.25,
      fill: true,
    })
  }
  return { datasets }
})

const aggregateInfo = computed(() => {
  const a = props.athlete
  if (!a) return null
  const outliersLabel =
    a.exclude_outliers && a.excluded_outliers > 0
      ? `${a.excluded_outliers} outlier values dropped`
      : a.exclude_outliers
        ? 'Outlier filtering on — none dropped'
        : 'Outlier exclusion off'
  return {
    rideCount: a.ride_count,
    outliersLabel,
  }
})

const options = computed<ChartOptions<'line'>>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index', intersect: false },
    layout: {
      padding: {
        top: 40,
        right: 10,
        left: 4,
        bottom: 4,
      },
    },
  scales: {
    x: {
      type: 'logarithmic',
      title: { display: true, text: 'Duration' },
      grid: { color: chartTheme.value.grid },
      ticks: {
        callback: (v) => {
          const n = Number(v)
          // Only label "nice" durations on the log axis.
          const nice = [1, 5, 10, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200]
          return nice.includes(n) ? fmtDurationShort(n) : ''
        },
      },
    },
    y: {
      title: { display: true, text: 'Power (W)' },
      grid: { color: chartTheme.value.grid },
    },
  },
  plugins: {
    legend: {
      display: false,
    },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<'line'>[]) =>
          fmtDurationShort(items[0].parsed.x ?? 0),
        label: (ctx: TooltipItem<'line'>) =>
          `${ctx.dataset.label}: ${Math.round(ctx.parsed.y ?? 0)} W`,
      },
    },
  },
}))
</script>

<template>
  <div class="pc-chart">
    <div v-if="showHeading" class="chart-header">
      <span class="dot" aria-hidden="true" />
      <span class="title">{{ headingText }}</span>
    </div>
    <div class="pc-chart-wrap">
      <div class="pc-chart-overlay">
        <div class="pc-legend-inline">
          <div v-if="ride" class="pc-leg-row">
            <span class="legend-swatch ride" aria-hidden="true" />
            <span>This ride</span>
          </div>
          <div v-if="athlete" class="pc-leg-row">
            <span class="legend-swatch agg" aria-hidden="true" />
            <span>{{ athleteLabel ?? 'Best' }}</span>
          </div>
        </div>
        <div v-if="aggregateInfo" class="pc-info-wrap">
          <button
            type="button"
            class="pc-info-btn"
            aria-label="Aggregation details"
          >
            <i class="fa-solid fa-circle-info" aria-hidden="true" />
          </button>
          <div class="pc-tooltip" role="tooltip">
            <p class="pc-tip-line">
              <i class="fa-solid fa-person-biking" aria-hidden="true" />
              <span>Based on {{ aggregateInfo.rideCount }} rides</span>
            </p>
            <p class="pc-tip-line">
              <i class="fa-solid fa-filter" aria-hidden="true" />
              <span>{{ aggregateInfo.outliersLabel }}</span>
            </p>
          </div>
        </div>
      </div>
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
/* Same header + wrap pattern as MetricChart.vue and ElevationBrushPanel.vue */
.pc-chart {
  display: flex;
  flex-direction: column;
  height: clamp(320px, 60vh, 480px);
  background: var(--background-card);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  padding: 0.85rem 1rem 0.9rem;
  box-sizing: border-box;
}

.chart-header {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  margin-bottom: 0.3rem;
  flex-shrink: 0;
}

.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  display: inline-block;
  transform: translateY(-1px);
  background: var(--data-brand);
}

.title {
  font-weight: var(--font-weight-semibold);
  font-size: var(--text-size-chart-title);
}

.pc-chart-wrap {
  position: relative;
  flex: 1;
  min-height: 0;
}

.pc-chart-overlay {
  position: absolute;
  top: 0.65rem;
  right: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 0.55rem;
  max-width: calc(100% - 1.7rem);
  pointer-events: none;
}

.pc-legend-inline {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 0.65rem;
  font-size: var(--text-size-caption);
  color: var(--content-secondary);
  line-height: var(--line-height-snug);
}

.pc-leg-row {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  flex-shrink: 0;
}

.legend-swatch {
  display: inline-block;
  width: 18px;
  height: 2px;
  flex-shrink: 0;
  vertical-align: middle;
}

.legend-swatch.ride {
  background: var(--data-brand);
}

.legend-swatch.agg {
  background: var(--data-slate-dark);
  background-image: linear-gradient(
    to right,
    var(--data-slate-dark) 0 4px,
    transparent 4px 8px
  );
  background-size: 8px 100%;
}

.pc-info-wrap {
  position: relative;
  pointer-events: auto;
  flex-shrink: 0;
  display: flex;
  align-items: center;
}

.pc-info-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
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
  color: var(--color-brand);
  outline: none;
}

.pc-info-btn:focus-visible {
  box-shadow: 0 0 0 2px var(--border-focus);
}

.pc-tooltip {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  min-width: 12rem;
  padding: 0.55rem 0.65rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--background-primary);
  box-shadow: var(--shadow-popover);
  font-size: var(--text-size-annotation);
  color: var(--content-secondary);
  line-height: var(--line-height-copy);
  visibility: hidden;
  opacity: 0;
  transition:
    opacity 0.12s ease,
    visibility 0.12s ease;
  z-index: 5;
  pointer-events: none;
}

.pc-info-wrap:hover .pc-tooltip,
.pc-info-wrap:focus-within .pc-tooltip {
  visibility: visible;
  opacity: 1;
}

.pc-tip-line {
  display: flex;
  align-items: flex-start;
  gap: 0.45rem;
  margin: 0;
}

.pc-tip-line + .pc-tip-line {
  margin-top: 0.35rem;
}

.pc-tip-line i {
  margin-top: 0.12rem;
  width: 0.95rem;
  flex-shrink: 0;
  color: var(--content-tertiary);
  text-align: center;
}
</style>
