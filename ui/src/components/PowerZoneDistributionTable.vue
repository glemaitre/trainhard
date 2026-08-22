<script setup lang="ts">
import { computed } from 'vue'
import type { PowerZoneTimeRow } from '../lib/powerZoneTimeDistribution'
import type { ThemeToken } from '../lib/theme'
import { fmtSecondsAsHMS } from '../lib/format'

const props = withDefaults(
  defineProps<{
    rows: PowerZoneTimeRow[]
    totalSeconds: number
    /** Header for the "range" column. Defaults to power. */
    rangeColumnLabel?: string
    /** Bar fill token, defaults to brand orange (power). */
    barColorToken?: ThemeToken
    /** Message when no time samples were collected for this metric. */
    emptyMessage?: string
  }>(),
  {
    rangeColumnLabel: 'Power range',
    barColorToken: '--data-brand',
    emptyMessage: 'No power samples with timing in this track window.',
  },
)

/** Show duration inside the colored bar when the share is wide enough to fit text. */
const INNER_LABEL_MIN_PROP = 0.11

function durationLabel(seconds: number): string {
  if (seconds <= 0) return '—'
  return fmtSecondsAsHMS(seconds)
}

function pctLabel(p: number): string {
  return `${(p * 100).toFixed(1)}%`
}

function showInsideBar(row: PowerZoneTimeRow): boolean {
  return row.seconds > 0 && row.proportion >= INNER_LABEL_MIN_PROP
}

const fillWidthPct = (row: PowerZoneTimeRow) =>
  `${Math.max(0, Math.min(100, row.proportion * 100))}%`

const barFill = computed(() => `var(${props.barColorToken})`)

const hasAnyTime = computed(() => props.totalSeconds > 0)
</script>

<template>
  <div class="zone-dist">
    <table class="zone-table">
      <thead>
        <tr>
          <th class="col-zone">Zone</th>
          <th class="col-name">Name</th>
          <th class="col-range">{{ rangeColumnLabel }}</th>
          <th class="col-dist">Time / share</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.rowKey">
          <td class="mono">{{ row.zoneShortLabel }}</td>
          <td>{{ row.name }}</td>
          <td class="mono muted">{{ row.rangeLabel }}</td>
          <td class="dist-cell">
            <div class="dist-inner">
              <div class="bar-track">
                <div
                  class="bar-fill"
                  :style="{ width: fillWidthPct(row), background: barFill }"
                  :class="{ ghost: row.seconds <= 0 }"
                >
                  <span v-if="showInsideBar(row)" class="label-in">{{
                    durationLabel(row.seconds)
                  }}</span>
                </div>
                <span
                  v-if="row.seconds > 0 && !showInsideBar(row)"
                  class="label-out"
                  >{{ durationLabel(row.seconds) }}</span
                >
              </div>
              <span class="pct">{{ pctLabel(row.proportion) }}</span>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-if="!hasAnyTime" class="zone-dist-empty text-muted">
      {{ emptyMessage }}
    </p>
  </div>
</template>

<style scoped>
.zone-dist {
  width: 100%;
  min-width: 0;
}

.zone-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-body-compact);
}

.zone-table th {
  text-align: left;
  font-weight: var(--font-weight-semibold);
  font-size: var(--text-size-annotation);
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
  color: var(--content-tertiary);
  padding: 0.5rem 0.65rem 0.55rem;
  border-bottom: 1px solid var(--border-muted);
}

.zone-table td {
  padding: 0.55rem 0.65rem;
  vertical-align: middle;
  border-bottom: 1px solid var(--border-muted);
}

.zone-table tbody tr:last-child td {
  border-bottom: none;
}

.col-zone {
  width: 4rem;
}
.col-name {
  min-width: 6rem;
}
.col-range {
  width: 9rem;
}
.col-dist {
  min-width: 12rem;
  width: 45%;
}

.mono {
  font-variant-numeric: tabular-nums;
}

.muted {
  color: var(--content-secondary);
}

.dist-cell {
  padding-top: 0.45rem !important;
  padding-bottom: 0.45rem !important;
}

.dist-inner {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  width: 100%;
}

.bar-track {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: stretch;
  min-height: 1.55rem;
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  border: 1px solid var(--border-muted);
}

.bar-fill {
  min-width: 0;
  border-radius: var(--radius-sm);
  background: var(--data-brand);
  display: flex;
  align-items: center;
  justify-content: flex-start;
  padding-left: 0.4rem;
  padding-right: 0.25rem;
  box-sizing: border-box;
  transition: width 0.15s ease;
}

.bar-fill.ghost {
  background: transparent;
  padding: 0;
  min-width: 0;
}

.label-in {
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  color: var(--content-inverse);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.label-out {
  flex-shrink: 0;
  align-self: center;
  margin-left: 0.45rem;
  padding-right: 0.35rem;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  color: var(--content-primary);
  white-space: nowrap;
}

.pct {
  flex-shrink: 0;
  min-width: 3.75rem;
  text-align: right;
  font-variant-numeric: tabular-nums;
  font-size: var(--text-size-supporting);
  color: var(--content-secondary);
}

.zone-dist-empty {
  margin: 0.75rem 0 0;
  font-size: var(--text-size-supporting);
}

/* Phones: the four columns can't fit on a 375px-wide iPhone — together they
 * need ~31rem of minimums, so the distribution bar overflows. Reflow each
 * row as a 2-line card: meta on top (zone / name / range), bar full-width
 * below. Each <tr> becomes a CSS grid; tds drop their cell defaults so the
 * grid can place them via `grid-area`. */
@media (max-width: 640px) {
  .zone-table thead {
    display: none;
  }
  .zone-table tbody tr {
    display: grid;
    grid-template-columns: auto 1fr auto;
    grid-template-areas:
      'zone name range'
      'dist dist dist';
    column-gap: 0.55rem;
    row-gap: 0.35rem;
    align-items: baseline;
    padding: 0.55rem 0.15rem 0.65rem;
    border-bottom: 1px solid var(--border-muted);
  }
  .zone-table tbody tr:last-child {
    border-bottom: none;
  }
  .zone-table tbody td {
    padding: 0;
    border-bottom: none;
  }
  .zone-table td:nth-child(1) {
    grid-area: zone;
    font-weight: var(--font-weight-semibold);
    color: var(--content-primary);
  }
  .zone-table td:nth-child(2) {
    grid-area: name;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .zone-table td:nth-child(3) {
    grid-area: range;
    text-align: right;
    font-size: var(--text-size-supporting);
  }
  .zone-table td.dist-cell {
    grid-area: dist;
    padding-top: 0.15rem !important;
    padding-bottom: 0 !important;
  }
}
</style>
