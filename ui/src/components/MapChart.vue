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
import type { AthleteMap } from '../lib/api'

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

const props = defineProps<{ data: AthleteMap }>()

function fmtDurationShort(secs: number): string {
  if (secs < 60) return `${Math.round(secs)}s`
  if (secs < 3600) return `${Math.round(secs / 60)}m`
  const h = secs / 3600
  return h >= 10 ? `${h.toFixed(0)}h` : `${h.toFixed(1)}h`
}

// 80 evenly log-spaced x's between candidate_min_s and fit_max_s — enough to
// look smooth on a log x-axis without bloating the dataset.
const bandXs = computed<number[]>(() => {
  const d = props.data
  const xLo = Math.log(d.candidate_min_s)
  const xHi = Math.log(d.fit_max_s)
  const n = 80
  return Array.from({ length: n }, (_, i) =>
    Math.exp(xLo + ((xHi - xLo) * i) / (n - 1)),
  )
})

function predict(t: number): number {
  const d = props.data
  return (d.slope ?? 0) * Math.log(t / 60) + (d.intercept ?? 0)
}

const chartData = computed<ChartData<'line'>>(() => {
  const d = props.data
  const band = 2 * (d.residual_sd ?? 0)
  const xs = bandXs.value

  // Color the chosen MAP point separately from other in_band candidates.
  const inBandOthers = d.candidates.filter(
    (c) => c.status === 'in_band' && c.duration_s !== d.map_duration_s,
  )
  const mapPoint = d.candidates.find(
    (c) => c.duration_s === d.map_duration_s && c.status === 'in_band',
  )

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const datasets: any[] = [
    {
      label: 'Upper band (+2·SD)',
      data: xs.map((x) => ({ x, y: predict(x) + band })),
      borderColor: 'rgba(148, 163, 184, 0.55)',
      borderDash: [4, 4],
      borderWidth: 1.2,
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    },
    {
      label: 'Lower band (−2·SD)',
      data: xs.map((x) => ({ x, y: predict(x) - band })),
      borderColor: 'rgba(148, 163, 184, 0.55)',
      borderDash: [4, 4],
      borderWidth: 1.2,
      pointRadius: 0,
      tension: 0,
      fill: '-1',
      backgroundColor: 'rgba(148, 163, 184, 0.10)',
      showLine: true,
    },
    {
      label: 'Regression',
      data: xs.map((x) => ({ x, y: predict(x) })),
      borderColor: '#64748b',
      borderWidth: 2,
      pointRadius: 0,
      tension: 0,
      fill: false,
      showLine: true,
    },
    {
      label: 'Fit window (10 min – 4 h)',
      data: d.fit_points.map((p) => ({ x: p.duration_s, y: p.max_power })),
      borderColor: 'transparent',
      backgroundColor: '#0f172a',
      pointBackgroundColor: '#0f172a',
      pointBorderColor: '#0f172a',
      pointRadius: 4,
      pointHoverRadius: 6,
      showLine: false,
    },
    {
      label: 'Anaerobic-dominated (above band)',
      data: d.candidates
        .filter((c) => c.status === 'above')
        .map((c) => ({ x: c.duration_s, y: c.max_power })),
      borderColor: 'transparent',
      backgroundColor: '#ff6600',
      pointBackgroundColor: '#ff6600',
      pointBorderColor: '#ff6600',
      pointRadius: 4,
      pointHoverRadius: 6,
      showLine: false,
    },
    {
      label: 'Candidate inside band',
      data: inBandOthers.map((c) => ({ x: c.duration_s, y: c.max_power })),
      borderColor: 'transparent',
      backgroundColor: '#94a3b8',
      pointBackgroundColor: '#94a3b8',
      pointBorderColor: '#94a3b8',
      pointRadius: 3.5,
      pointHoverRadius: 5.5,
      showLine: false,
    },
    {
      label: 'Below band',
      data: d.candidates
        .filter((c) => c.status === 'below')
        .map((c) => ({ x: c.duration_s, y: c.max_power })),
      borderColor: 'transparent',
      backgroundColor: '#475569',
      pointBackgroundColor: '#475569',
      pointBorderColor: '#475569',
      pointRadius: 3.5,
      pointHoverRadius: 5.5,
      showLine: false,
    },
  ]
  if (mapPoint) {
    datasets.push({
      label: `MAP (TMAP = ${fmtDurationShort(mapPoint.duration_s)})`,
      data: [{ x: mapPoint.duration_s, y: mapPoint.max_power }],
      borderColor: '#16a34a',
      backgroundColor: '#16a34a',
      pointBackgroundColor: '#16a34a',
      pointBorderColor: '#ffffff',
      pointBorderWidth: 2,
      pointRadius: 7,
      pointHoverRadius: 8,
      showLine: false,
    })
  }
  return { datasets }
})

const options = computed<ChartOptions<'line'>>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'nearest', intersect: true },
  layout: {
    padding: { top: 12, right: 14, left: 4, bottom: 4 },
  },
  scales: {
    x: {
      type: 'logarithmic',
      title: { display: true, text: 'Duration' },
      grid: { color: 'rgba(148, 163, 184, 0.22)' },
      ticks: {
        callback: (v) => {
          const n = Number(v)
          const nice = [60, 180, 300, 600, 1200, 1800, 3600, 7200, 14400]
          return nice.includes(n) ? fmtDurationShort(n) : ''
        },
      },
    },
    y: {
      title: { display: true, text: 'Power (W)' },
      grid: { color: 'rgba(148, 163, 184, 0.22)' },
    },
  },
  plugins: {
    legend: { display: false },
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

const equation = computed(() => {
  const d = props.data
  if (d.slope == null || d.intercept == null) return ''
  const a = d.slope.toFixed(1)
  const b = d.intercept.toFixed(0)
  const sign = d.intercept >= 0 ? '+' : '−'
  return `PO = ${a} · ln(t) ${sign} ${Math.abs(Number(b))}`
})
</script>

<template>
  <div class="map-chart">
    <div class="readout">
      <div class="readout-row">
        <span v-if="data.map_power != null" class="readout-pill primary">
          MAP = {{ Math.round(data.map_power) }} W
        </span>
        <span v-if="data.map_duration_s != null" class="readout-pill">
          T<sub>MAP</sub> = {{ fmtDurationShort(data.map_duration_s) }}
        </span>
        <span
          v-if="data.r_squared != null"
          class="readout-pill ghost"
          :title="`Residual SD = ${data.residual_sd?.toFixed(1)} W`"
        >
          R² = {{ data.r_squared.toFixed(3) }}
        </span>
        <span
          v-if="data.map_power == null && data.slope != null"
          class="readout-pill warn"
        >
          No deflection found in 3–7 min window
        </span>
      </div>
      <div v-if="equation" class="readout-eq">{{ equation }}</div>
    </div>
    <div class="legend">
      <span class="leg"><span class="dot fit" /> Fit (10 min – 4 h)</span>
      <span class="leg"><span class="dot above" /> Anaerobic (above band)</span>
      <span class="leg"><span class="dot inband" /> In band</span>
      <span v-if="data.map_power != null" class="leg">
        <span class="dot map" /> MAP point
      </span>
      <span class="leg"><span class="dash" /> Regression ± 2·SD</span>
    </div>
    <div class="chart-wrap">
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
.map-chart {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
}
.readout {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}
.readout-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  align-items: center;
}
.readout-pill {
  display: inline-flex;
  align-items: center;
  font-size: 0.85rem;
  font-weight: 600;
  padding: 0.25rem 0.55rem;
  border-radius: var(--radius-sm);
  background: var(--bg-tertiary);
  color: var(--text-primary);
  border: 1px solid var(--border-primary);
}
.readout-pill.primary {
  background: var(--brand-primary);
  border-color: var(--brand-primary);
  color: #fff;
}
.readout-pill.ghost {
  background: transparent;
  color: var(--text-secondary);
  font-weight: 500;
}
.readout-pill.warn {
  background: rgba(255, 102, 0, 0.10);
  border-color: rgba(255, 102, 0, 0.45);
  color: var(--brand-primary);
  font-weight: 500;
}
.readout-eq {
  font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
  font-size: 0.78rem;
  color: var(--text-tertiary);
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.85rem;
  font-size: 0.76rem;
  color: var(--text-secondary);
}
.leg {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
}
.dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}
.dot.fit {
  background: #0f172a;
}
.dot.above {
  background: #ff6600;
}
.dot.inband {
  background: #94a3b8;
}
.dot.map {
  background: #16a34a;
  border: 2px solid #fff;
  box-sizing: content-box;
  width: 8px;
  height: 8px;
}
.dash {
  display: inline-block;
  width: 24px;
  border-top: 2px dashed rgba(148, 163, 184, 0.85);
  vertical-align: middle;
}
.chart-wrap {
  position: relative;
  height: clamp(320px, 60vh, 480px);
}
</style>
