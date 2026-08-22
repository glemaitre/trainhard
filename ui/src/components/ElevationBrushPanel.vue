<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { Line } from 'vue-chartjs'
import {
  CategoryScale,
  type Chart as ChartType,
  type ChartOptions,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  type Plugin,
  Title,
  Tooltip,
  type TooltipItem,
} from 'chart.js'
import { useTheme } from '../composables/useTheme'
import type { TrackLap } from '../lib/api'
import { fmtChartTime } from '../lib/metrics'
import { readThemeNumber, readThemeToken } from '../lib/theme'

ChartJS.register(
  CategoryScale,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Filler,
)

const props = defineProps<{
  xs: number[]
  elevation: (number | null)[]
  laps: TrackLap[]
  totalDuration: number
  range: { start: number; end: number } | null
}>()

const emit = defineEmits<{
  'update:range': [value: { start: number; end: number } | null]
  hover: [t: number | null]
}>()

// --- Chart ---

const { resolved } = useTheme()

// Chart.js only accepts literal colors, so tokens are resolved when the config
// is built. Touching `resolved` makes the reads re-run on a live theme switch.
const chartTheme = computed(() => {
  void resolved.value
  return {
    line: readThemeToken('--data-slate'),
    fill: readThemeToken('--data-grid-subtle'),
    grid: readThemeToken('--data-grid'),
    fontTick: readThemeNumber('--chart-font-size-tick'),
  }
})

const chartData = computed(() => ({
  datasets: [
    {
      label: 'Elevation',
      data: props.xs.map((x, i) => ({ x, y: props.elevation[i] })),
      borderColor: chartTheme.value.line,
      backgroundColor: chartTheme.value.fill,
      fill: true,
      pointRadius: 0,
      borderWidth: 1.4,
      tension: 0.25,
      spanGaps: true,
    },
  ],
}))

// Chart.js plugin: every time the chart re-lays out (resize, data change),
// capture the plot-area bounds so the brush overlay and lap strip below
// can align with the line — not with the y-axis labels' gutter.
const chartLeftPx = ref(0)
const chartRightInsetPx = ref(0)
const captureLayout: Plugin<'line'> = {
  id: 'capture-elev-layout',
  afterLayout(chart: ChartType<'line'>) {
    const area = chart.chartArea
    chartLeftPx.value = area.left
    chartRightInsetPx.value = chart.width - area.right
  },
}
const chartPlugins = [captureLayout]

const options = computed<ChartOptions<'line'>>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index', intersect: false },
  layout: { padding: { left: 0, right: 0, top: 4, bottom: 0 } },
  onHover: (_event, elements) => {
    if (elements.length === 0) return
    const t = props.xs[elements[0].index]
    if (typeof t === 'number') emit('hover', t)
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<'line'>[]) =>
          fmtChartTime(items[0].parsed.x ?? 0),
        label: (ctx: TooltipItem<'line'>) =>
          ctx.parsed.y == null
            ? 'Elevation: —'
            : `Elevation: ${(ctx.parsed.y as number).toFixed(1)} m`,
      },
    },
  },
  scales: {
    x: {
      type: 'linear',
      bounds: 'data',
      display: false,
      grid: { display: false },
    },
    y: {
      display: true,
      grid: { color: chartTheme.value.grid },
      ticks: {
        font: { size: chartTheme.value.fontTick },
        maxTicksLimit: 5,
        callback: (v) => `${Math.round(Number(v))}`,
      },
      title: { display: false },
    },
  },
}))

// --- Brush state ---

const containerRef = ref<HTMLDivElement | null>(null)
type DragKind = 'start' | 'end'
const dragging = ref<DragKind | null>(null)
let pendingEvent: MouseEvent | null = null
let rafId: number | null = null

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v))
}
function pct(t: number): number {
  if (props.totalDuration <= 0) return 0
  return clamp((t / props.totalDuration) * 100, 0, 100)
}

const effectiveRange = computed(() =>
  props.range ?? { start: 0, end: props.totalDuration },
)
const hasRange = computed(() => props.range != null)

function startDrag(which: DragKind, ev: MouseEvent) {
  ev.preventDefault()
  ev.stopPropagation()
  dragging.value = which
  window.addEventListener('mousemove', onDrag)
  window.addEventListener('mouseup', endDrag)
}

function onDrag(ev: MouseEvent) {
  pendingEvent = ev
  if (rafId == null) rafId = requestAnimationFrame(processDrag)
}

function processDrag() {
  rafId = null
  const ev = pendingEvent
  pendingEvent = null
  if (!ev || !containerRef.value || !dragging.value) return
  const rect = containerRef.value.getBoundingClientRect()
  if (rect.width <= 0 || props.totalDuration <= 0) return
  const x = clamp(ev.clientX - rect.left, 0, rect.width)
  const t = (x / rect.width) * props.totalDuration

  const cur = effectiveRange.value
  const minSpan = Math.max(1, props.totalDuration * 0.005)
  let next: { start: number; end: number }
  if (dragging.value === 'start') {
    next = { start: clamp(t, 0, cur.end - minSpan), end: cur.end }
  } else {
    next = {
      start: cur.start,
      end: clamp(t, cur.start + minSpan, props.totalDuration),
    }
  }
  if (next.start <= 0.5 && next.end >= props.totalDuration - 0.5) {
    emit('update:range', null)
  } else {
    emit('update:range', next)
  }
}

function endDrag() {
  dragging.value = null
  pendingEvent = null
  if (rafId != null) {
    cancelAnimationFrame(rafId)
    rafId = null
  }
  window.removeEventListener('mousemove', onDrag)
  window.removeEventListener('mouseup', endDrag)
}
onBeforeUnmount(endDrag)

// --- Compact lap strip ---

interface Seg {
  index: number
  start: number
  duration: number
}
const segments = computed<Seg[]>(() =>
  props.laps
    .filter((lp) => lp.start_t != null && lp.duration_s != null)
    .map((lp) => ({
      index: lp.index,
      start: lp.start_t as number,
      duration: lp.duration_s as number,
    })),
)
function segColor(i: number): string {
  return i % 2 === 0 ? 'var(--border-focus)' : 'var(--data-lap-alternate)'
}
function selectLap(seg: Seg) {
  emit('update:range', { start: seg.start, end: seg.start + seg.duration })
}
function reset() {
  emit('update:range', null)
}
</script>

<template>
  <div class="elev-panel">
    <div class="elev-header">
      <span class="elev-dot" />
      <span class="elev-title">Elevation</span>
      <span class="elev-unit text-muted">m</span>
    </div>

    <div class="chart-wrap" @mouseleave="emit('hover', null)">
      <Line :data="chartData" :options="options" :plugins="chartPlugins" />

      <!-- Brush overlay: dim outside the selected range + two draggable handles.
           Inset to match the chart's plot area (excludes the y-axis gutter). -->
      <div
        ref="containerRef"
        class="brush-overlay"
        :style="{
          left: chartLeftPx + 'px',
          right: chartRightInsetPx + 'px',
        }"
        aria-hidden="true"
      >
        <div
          v-if="effectiveRange.start > 0"
          class="dim"
          :style="{ left: 0, width: pct(effectiveRange.start) + '%' }"
        />
        <div
          v-if="effectiveRange.end < totalDuration"
          class="dim"
          :style="{
            left: pct(effectiveRange.end) + '%',
            width: 100 - pct(effectiveRange.end) + '%',
          }"
        />
        <div
          class="handle"
          :class="{ active: dragging === 'start' }"
          :style="{ left: pct(effectiveRange.start) + '%' }"
          @mousedown="startDrag('start', $event)"
        >
          <div class="grip" />
        </div>
        <div
          class="handle"
          :class="{ active: dragging === 'end' }"
          :style="{ left: pct(effectiveRange.end) + '%' }"
          @mousedown="startDrag('end', $event)"
        >
          <div class="grip" />
        </div>
      </div>
    </div>

    <!-- Compact lap strip, aligned with chart x-axis -->
    <div
      v-if="segments.length > 0"
      class="lap-strip-wrap"
      :style="{
        paddingLeft: chartLeftPx + 'px',
        paddingRight: chartRightInsetPx + 'px',
      }"
    >
      <div class="lap-strip">
        <button
          v-for="seg in segments"
          :key="seg.index"
          class="lap-seg"
          type="button"
          :style="{
            left: pct(seg.start) + '%',
            width: pct(seg.duration) + '%',
            background: segColor(seg.index),
          }"
          :title="`Lap ${seg.index + 1} · ${fmtChartTime(seg.duration)}`"
          @click="selectLap(seg)"
        />
      </div>
    </div>

    <div v-if="hasRange" class="range-row">
      <span class="range-label">
        {{ fmtChartTime(effectiveRange.start) }} —
        {{ fmtChartTime(effectiveRange.end) }}
      </span>
      <button type="button" class="reset-btn" @click="reset">Reset range</button>
    </div>
  </div>
</template>

<style scoped>
.elev-panel {
  position: relative;
  user-select: none;
}
.elev-header {
  display: flex;
  align-items: baseline;
  gap: 0.45rem;
  margin: 0 0 0.25rem;
}
.elev-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--data-slate);
  display: inline-block;
  transform: translateY(-1px);
  flex-shrink: 0;
}
.elev-title {
  font-weight: var(--font-weight-semibold);
  font-size: var(--text-size-chart-title);
}
.elev-unit {
  font-size: var(--text-size-caption);
}
.chart-wrap {
  position: relative;
  height: 140px;
  border-radius: var(--radius-sm);
  background: var(--data-track);
}
.brush-overlay {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.dim {
  position: absolute;
  top: 0;
  bottom: 0;
  background: var(--brush-dim);
  pointer-events: none;
}
.handle {
  position: absolute;
  top: -2px;
  bottom: -2px;
  width: 12px;
  transform: translateX(-50%);
  cursor: ew-resize;
  pointer-events: auto;
  display: flex;
  justify-content: center;
}
.grip {
  width: 2px;
  background: var(--content-primary);
  border-radius: 1px;
  box-shadow: 0 0 0 1px var(--brush-grip-ring);
}
.handle:hover .grip,
.handle.active .grip {
  background: var(--color-brand);
}

/* Lap strip: 10px tall, segments fill the full chart width via percentages. */
.lap-strip {
  position: relative;
  height: 10px;
  margin-top: 2px;
  background: var(--background-tertiary);
  border-radius: var(--radius-sm);
  overflow: hidden;
}
.lap-seg {
  position: absolute;
  top: 0;
  bottom: 0;
  border: none;
  border-right: 1px solid var(--brush-divider);
  padding: 0;
  cursor: pointer;
  transition: filter 0.12s ease;
}
.lap-seg:last-child {
  border-right: none;
}
.lap-seg:hover {
  filter: brightness(1.08);
}

.range-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 0.45rem;
  font-size: var(--text-size-annotation);
}
.range-label {
  color: var(--content-tertiary);
  font-variant-numeric: tabular-nums;
}
.reset-btn {
  font: inherit;
  background: transparent;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  padding: 0.22rem 0.6rem;
  font-size: var(--text-size-annotation);
  color: var(--content-secondary);
  cursor: pointer;
}
.reset-btn:hover {
  background: var(--background-hover);
  color: var(--content-primary);
}
</style>
