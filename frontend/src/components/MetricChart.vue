<script setup lang="ts">
import { computed } from 'vue'
import { Line } from 'vue-chartjs'
import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from 'chart.js'
import { fmtChartTime } from '../lib/metrics'

ChartJS.register(
  CategoryScale,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Filler,
)

const props = withDefaults(
  defineProps<{
    title: string
    color: string
    unit?: string
    xs: number[]
    ys: (number | null)[]
    fill?: boolean
    height?: number
  }>(),
  { fill: false, height: 160, unit: '' },
)

const emit = defineEmits<{
  hover: [t: number | null]
}>()

const chartData = computed(() => ({
  datasets: [
    {
      label: props.title,
      data: props.xs.map((x, i) => ({ x, y: props.ys[i] })),
      borderColor: props.color,
      backgroundColor: props.fill ? `${props.color}26` : 'transparent',
      fill: props.fill,
      pointRadius: 0,
      borderWidth: 1.5,
      tension: 0.25,
      spanGaps: true,
    },
  ],
}))

const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  interaction: { mode: 'index' as const, intersect: false },
  onHover: (_event: unknown, elements: { index: number }[]) => {
    if (elements.length === 0) return
    const idx = elements[0].index
    const dp = props.xs[idx]
    if (typeof dp === 'number') emit('hover', dp)
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<'line'>[]) =>
          fmtChartTime(items[0].parsed.x ?? 0),
        label: (ctx: TooltipItem<'line'>) =>
          ctx.parsed.y == null
            ? `${props.title}: —`
            : `${props.title}: ${ctx.parsed.y.toFixed(1)} ${props.unit}`.trim(),
      },
    },
  },
  scales: {
    x: {
      type: 'linear' as const,
      bounds: 'data' as const,
      title: { display: false },
      grid: { color: 'rgba(148, 163, 184, 0.18)' },
      ticks: {
        callback: (v: number | string) => fmtChartTime(v),
        maxTicksLimit: 8,
      },
    },
    y: {
      title: { display: !!props.unit, text: props.unit },
      grid: { color: 'rgba(148, 163, 184, 0.22)' },
    },
  },
}))
</script>

<template>
  <div class="metric-chart" @mouseleave="emit('hover', null)">
    <div class="chart-header">
      <span class="dot" :style="{ background: color }" />
      <span class="title">{{ title }}</span>
      <span v-if="unit" class="unit text-muted">{{ unit }}</span>
    </div>
    <div class="chart-wrap" :style="{ height: `${height}px` }">
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
.metric-chart {
  background: var(--card-bg);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  padding: 0.85rem 1rem 0.9rem;
}
.chart-header {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  margin-bottom: 0.3rem;
}
.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  display: inline-block;
  transform: translateY(-1px);
}
.title {
  font-weight: 600;
  font-size: 0.92rem;
}
.unit {
  font-size: 0.78rem;
}
.chart-wrap {
  position: relative;
}
</style>
