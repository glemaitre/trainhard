<script setup lang="ts">
import { computed, ref } from "vue";
import type { PowerZoneTimeRow } from "../lib/powerZoneTimeDistribution";
import type { ThemeToken } from "../lib/theme";
import { fmtSecondsAsHMS } from "../lib/format";
import { CHART_SELECTOR_BAR_GAP, CHART_SELECTOR_BAR_PADDING } from "./ChartSelectorBar.vue";
import PlotHintLegend from "./PlotHintLegend.vue";

const props = withDefaults(
  defineProps<{
    title: string;
    hint?: string;
    thresholdLabel?: string;
    thresholdValue?: string;
    thresholdDate?: string;
    rows: PowerZoneTimeRow[];
    totalSeconds: number;
    /** Header for the "range" column. Defaults to power. */
    rangeColumnLabel?: string;
    /** Bar fill token, defaults to brand orange (power). */
    barColorToken?: ThemeToken;
    /** Message when no time samples were collected for this metric. */
    emptyMessage?: string;
  }>(),
  {
    rangeColumnLabel: "Power range",
    barColorToken: "--data-brand",
    emptyMessage: "No power samples with timing in this track window.",
  }
);

const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

/** Show duration inside the colored bar when the share is wide enough to fit text. */
const INNER_LABEL_MIN_PROP = 0.11;

function durationLabel(seconds: number): string {
  if (seconds <= 0) return "—";
  return fmtSecondsAsHMS(seconds);
}

function pctLabel(p: number): string {
  return `${(p * 100).toFixed(1)}%`;
}

function showInsideBar(row: PowerZoneTimeRow): boolean {
  return row.seconds > 0 && row.proportion >= INNER_LABEL_MIN_PROP;
}

const fillWidthPct = (row: PowerZoneTimeRow) =>
  `${Math.max(0, Math.min(100, row.proportion * 100))}%`;

const barFill = computed(() => `var(${props.barColorToken})`);

const hasAnyTime = computed(() => props.totalSeconds > 0);
</script>

<template>
  <div
    class="zone-dist"
    :style="{ paddingTop: `calc(var(--numbers-14) + ${selectorBarHeight}px)` }"
  >
    <PlotHintLegend
      :title="title"
      :hint="hint"
      :threshold-label="thresholdLabel"
      :threshold-value="thresholdValue"
      :threshold-date="thresholdDate"
      @height="onSelectorBarHeight"
    />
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
                <span v-if="row.seconds > 0 && !showInsideBar(row)" class="label-out">{{
                  durationLabel(row.seconds)
                }}</span>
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
  position: relative;
  overflow: hidden;
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.zone-dist :deep(.chart-selector-bar) {
  pointer-events: none;
}

.zone-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-body-compact);
}

.zone-table th {
  padding: var(--numbers-8) var(--numbers-10) var(--numbers-9);
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  color: var(--content-tertiary);
  font-size: var(--text-size-annotation);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-align: left;
  text-transform: uppercase;
}

.zone-table td {
  padding: var(--numbers-9) var(--numbers-10);
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  vertical-align: middle;
}

.zone-table tbody tr:last-child td {
  border-bottom: none;
}

.col-zone {
  width: var(--numbers-60);
}

.col-name {
  min-width: var(--numbers-96);
}

.col-range {
  width: 9rem;
}

.col-dist {
  width: 45%;
  min-width: 12rem;
}

.mono {
  font-variant-numeric: tabular-nums;
}

.muted {
  color: var(--content-secondary);
}

.dist-cell {
  padding-top: var(--numbers-8) !important;
  padding-bottom: var(--numbers-8) !important;
}

.dist-inner {
  display: flex;
  width: 100%;
  align-items: center;
  gap: var(--numbers-10);
}

.bar-track {
  display: flex;
  min-width: 0;
  min-height: var(--numbers-24);
  flex: 1;
  align-items: stretch;
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
}

.bar-fill {
  display: flex;
  min-width: 0;
  box-sizing: border-box;
  align-items: center;
  justify-content: flex-start;
  padding-right: var(--numbers-4);
  padding-left: var(--numbers-6);
  border-radius: var(--radius-sm);
  background: var(--data-brand);
  transition: width 0.15s ease;
}

.bar-fill.ghost {
  min-width: 0;
  padding: 0;
  background: transparent;
}

.label-in {
  overflow: hidden;
  color: var(--content-inverse);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.label-out {
  flex-shrink: 0;
  align-self: center;
  padding-right: var(--numbers-6);
  margin-left: var(--numbers-8);
  color: var(--content-primary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.pct {
  min-width: var(--numbers-60);
  flex-shrink: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.zone-dist-empty {
  margin: var(--numbers-12) 0 0;
  font-size: var(--text-size-supporting);
}

/* Phones: the four columns can't fit on a 375px-wide iPhone — together they
 * need ~31rem of minimums, so the distribution bar overflows. Reflow each
 * row as a 2-line card: meta on top (zone / name / range), bar full-width
 * below. Each <tr> becomes a CSS grid; tds drop their cell defaults so the
 * grid can place them via `grid-area`. */
@media (width <= 640px) {
  .zone-table thead {
    display: none;
  }

  .zone-table tbody tr {
    display: grid;
    align-items: baseline;
    padding: var(--numbers-9) var(--numbers-1) var(--numbers-10);
    border-bottom: var(--stroke-width-md) solid var(--border-muted);
    gap: var(--numbers-6) var(--numbers-9);
    grid-template-areas:
      "zone name range"
      "dist dist dist";
    grid-template-columns: auto 1fr auto;
  }

  .zone-table tbody tr:last-child {
    border-bottom: none;
  }

  .zone-table tbody td {
    padding: 0;
    border-bottom: none;
  }

  .zone-table td:nth-child(1) {
    color: var(--content-primary);
    font-weight: var(--font-weight-semibold);
    grid-area: zone;
  }

  .zone-table td:nth-child(2) {
    overflow: hidden;
    min-width: 0;
    grid-area: name;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .zone-table td:nth-child(3) {
    font-size: var(--text-size-supporting);
    grid-area: range;
    text-align: right;
  }

  .zone-table td.dist-cell {
    padding-top: var(--numbers-1) !important;
    padding-bottom: 0 !important;
    grid-area: dist;
  }
}
</style>
