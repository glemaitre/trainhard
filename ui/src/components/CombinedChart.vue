<script setup lang="ts">
import { computed } from 'vue'
import { Line } from 'vue-chartjs'
import {
  CategoryScale,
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
} from 'chart.js'
import type { TrackPoint } from '../lib/api'
import { METRIC_SPECS, fmtChartTime, type MetricSpec } from '../lib/metrics'

ChartJS.register(
  CategoryScale,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Legend,
  Filler,
)

const props = defineProps<{
  points: TrackPoint[]
  availableMetrics: string[]
}>()

const emit = defineEmits<{
  hover: [t: number | null]
}>()

const visibleSpecs = computed<MetricSpec[]>(() =>
  METRIC_SPECS.filter((m) => props.availableMetrics.includes(m.key)),
)

const xs = computed(() => props.points.map((p) => p.t ?? 0))

const chartData = computed(() => ({
  datasets: visibleSpecs.value.map((spec) => ({
    label: `${spec.label} (${spec.unit})`,
    data: xs.value.map((x, i) => ({ x, y: spec.accessor(props.points[i]) })),
    borderColor: spec.color,
    backgroundColor: 'transparent',
    yAxisID: `y_${spec.key}`,
    pointRadius: 0,
    borderWidth: 1.4,
    tension: 0.2,
    spanGaps: true,
  })),
}))

const options = computed<ChartOptions<'line'>>(() => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const scales: Record<string, any> = {
    x: {
      type: 'linear' as const,
      bounds: 'data' as const,
      title: { display: true, text: 'Time' },
      grid: { color: 'rgba(148, 163, 184, 0.18)' },
      ticks: {
        callback: (v: number | string) => fmtChartTime(v),
        maxTicksLimit: 10,
      },
    },
  }
  visibleSpecs.value.forEach((spec, i) => {
    scales[`y_${spec.key}`] = {
      type: 'linear',
      position: i % 2 === 0 ? 'left' : 'right',
      display: 'auto',
      grid: { display: i === 0, color: 'rgba(148, 163, 184, 0.22)' },
      title: { display: true, text: spec.label },
      ticks: { color: spec.color },
    }
  })
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false as const,
    interaction: { mode: 'index' as const, intersect: false },
    onHover: (_event: unknown, elements: { index: number }[]) => {
      if (elements.length === 0) return
      const t = xs.value[elements[0].index]
      if (typeof t === 'number') emit('hover', t)
    },
    plugins: {
      legend: {
        position: 'bottom' as const,
        labels: { usePointStyle: true, boxWidth: 10 },
      },
      tooltip: {
        callbacks: {
          title: (items: TooltipItem<'line'>[]) =>
            fmtChartTime(items[0].parsed.x ?? 0),
        },
      },
    },
    scales,
  }
})
</script>

<template>
  <div class="combined-chart" @mouseleave="emit('hover', null)">
    <div class="hint text-muted">
      Click a legend entry to show or hide that metric.
    </div>
    <div class="chart-wrap">
      <Line :data="chartData" :options="options" />
    </div>
  </div>
</template>

<style scoped>
.combined-chart {
  background: var(--card-bg);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  padding: 0.85rem 1rem 1rem;
}
.hint {
  font-size: 0.78rem;
  margin-bottom: 0.35rem;
}
.chart-wrap {
  position: relative;
  height: clamp(260px, 55vh, 380px);
}
</style>
