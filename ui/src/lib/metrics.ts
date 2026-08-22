import type { TrackPoint } from './api'

export interface MetricSpec {
  key: 'alt' | 'power' | 'hr' | 'cadence'
  label: string
  unit: string
  color: string
  accessor: (p: TrackPoint) => number | null
}

export const METRIC_SPECS: MetricSpec[] = [
  {
    key: 'power',
    label: 'Power',
    unit: 'W',
    color: '#ff6600',
    accessor: (p) => p.power,
  },
  {
    key: 'hr',
    label: 'Heart rate',
    unit: 'bpm',
    color: '#ef4444',
    accessor: (p) => p.hr,
  },
  {
    key: 'cadence',
    label: 'Cadence',
    unit: 'rpm',
    color: '#8b5cf6',
    accessor: (p) => p.cadence,
  },
  {
    key: 'alt',
    label: 'Elevation',
    unit: 'm',
    color: '#94a3b8',
    accessor: (p) => p.alt,
  },
]

export function fmtChartTime(secs: number | string): string {
  const s = Number(secs)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}`
  return `${m}m`
}
