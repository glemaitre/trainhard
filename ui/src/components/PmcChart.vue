<script setup lang="ts">
import { computed } from 'vue'
import { Chart } from 'vue-chartjs'
import {
  BarController,
  BarElement,
  CategoryScale,
  type ChartData,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  type ScriptableLineSegmentContext,
  Tooltip,
  type TooltipItem,
} from 'chart.js'
import type { PmcPoint } from '../lib/api'

ChartJS.register(
  BarController,
  BarElement,
  CategoryScale,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Filler,
  Legend,
  Tooltip,
)

const props = defineProps<{
  points: PmcPoint[]
  // First ISO day that is forecast (zero-TSS extrapolation). Points with
  // `day >= forecastStart` are rendered dashed on the CTL/ATL/TSB lines to
  // visually distinguish "what we have" from "what the model projects".
  forecastStart?: string | null
}>()

function fmtDay(iso: string): string {
  // "2026-04-15" → "Apr 15"
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (!m) return iso
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

const labels = computed(() => props.points.map((p) => p.day))

// Round-to-1 for tooltip; numbers in CTL/ATL/TSB are 30-150 range usually.
function r1(x: number): number {
  return Math.round(x * 10) / 10
}

// Index of the first forecast point (inclusive). Used by the segment dash
// callback below: a segment is forecast iff its end-point index >= this.
const forecastIndex = computed(() => {
  const fs = props.forecastStart
  if (!fs) return -1
  const idx = props.points.findIndex((p) => p.day >= fs)
  return idx
})

function forecastDash(
  ctx: ScriptableLineSegmentContext,
): number[] | undefined {
  const fi = forecastIndex.value
  if (fi < 0) return undefined
  return ctx.p1DataIndex >= fi ? [5, 4] : undefined
}

const chartData = computed<ChartData<'bar' | 'line'>>(() => ({
  labels: labels.value,
  datasets: [
    {
      type: 'bar' as const,
      label: 'TSS',
      data: props.points.map((p) => p.tss),
      backgroundColor: 'rgba(148, 163, 184, 0.55)',
      borderColor: 'transparent',
      yAxisID: 'tss',
      order: 10,
      borderRadius: 2,
      barPercentage: 0.95,
      categoryPercentage: 1.0,
    },
    {
      type: 'line' as const,
      label: 'Fitness (CTL)',
      data: props.points.map((p) => r1(p.ctl)),
      borderColor: '#ff6600',
      backgroundColor: 'rgba(255, 102, 0, 0.12)',
      fill: true,
      pointRadius: 0,
      borderWidth: 2,
      tension: 0.2,
      yAxisID: 'load',
      order: 1,
      segment: { borderDash: forecastDash },
    },
    {
      type: 'line' as const,
      label: 'Fatigue (ATL)',
      data: props.points.map((p) => r1(p.atl)),
      borderColor: '#ef4444',
      backgroundColor: 'transparent',
      fill: false,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.2,
      yAxisID: 'load',
      order: 2,
      segment: { borderDash: forecastDash },
    },
    {
      type: 'line' as const,
      label: 'Form (TSB)',
      data: props.points.map((p) => r1(p.tsb)),
      borderColor: '#10b981',
      backgroundColor: 'transparent',
      // TSB is dashed everywhere — but forecast segments switch to a tighter
      // dash via the segment callback so they still read as "projected".
      borderDash: [5, 4],
      fill: false,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.2,
      // Own axis — TSB swings negative, so sharing the CTL/ATL axis would
      // compress the fitness/fatigue detail. Rendered on the right alongside
      // the TSS bars (TSB inner, TSS outer).
      yAxisID: 'tsb',
      order: 3,
      segment: {
        borderDash: (ctx) =>
          forecastIndex.value >= 0 && ctx.p1DataIndex >= forecastIndex.value
            ? [2, 3]
            : [5, 4],
      },
    },
  ],
}))

const options = computed<ChartOptions<'bar' | 'line'>>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index', intersect: false },
  plugins: {
    legend: {
      position: 'bottom',
      labels: { usePointStyle: true, boxWidth: 10, font: { size: 12 } },
    },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<'bar' | 'line'>[]) => {
          const i = items[0]?.dataIndex
          const iso = labels.value[i ?? 0]
          return iso ? fmtDay(iso) : ''
        },
        label: (ctx: TooltipItem<'bar' | 'line'>) => {
          const v = ctx.parsed.y
          if (ctx.dataset.label === 'TSS') {
            return `TSS: ${Math.round(v ?? 0)}`
          }
          return `${ctx.dataset.label}: ${(v ?? 0).toFixed(1)}`
        },
      },
    },
  },
  scales: {
    x: {
      type: 'category',
      grid: { display: false },
      ticks: {
        autoSkip: true,
        maxTicksLimit: 12,
        font: { size: 10 },
        callback: function (_v, idx) {
          const iso = labels.value[idx]
          return iso ? fmtDay(iso) : ''
        },
      },
    },
    load: {
      // 'auto' hides this axis when both CTL and ATL are toggled off in the
      // legend, so the chart doesn't render an empty left axis.
      display: 'auto',
      type: 'linear',
      position: 'left',
      title: { display: true, text: 'CTL / ATL', font: { size: 11 } },
      grid: { color: 'rgba(148, 163, 184, 0.22)' },
      ticks: { font: { size: 10 } },
    },
    tsb: {
      display: 'auto',
      type: 'linear',
      position: 'right',
      title: { display: true, text: 'TSB', font: { size: 11, weight: 600 }, color: '#10b981' },
      grid: { display: false },
      ticks: { font: { size: 10 }, color: '#10b981' },
    },
    tss: {
      display: 'auto',
      type: 'linear',
      position: 'right',
      min: 0,
      title: { display: true, text: 'TSS', font: { size: 11 } },
      grid: { display: false },
      ticks: { font: { size: 10 } },
    },
  },
}))
</script>

<template>
  <div class="pmc-chart">
    <Chart type="bar" :data="chartData" :options="options" />
  </div>
</template>

<style scoped>
.pmc-chart {
  position: relative;
  height: clamp(280px, 55vh, 420px);
}
</style>
