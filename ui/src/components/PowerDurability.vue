<script setup lang="ts">
import { computed, ref } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  type ChartOptions,
  Chart as ChartJS,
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
import type { AthleteDurability, FtpMethod } from "../lib/api";
import {
  DURABILITY_DURATIONS,
  DURABILITY_MAP_METHOD_LABELS,
  DURABILITY_METHOD_IDS,
  DURABILITY_METHOD_SERIES,
  FTP_METHOD_LABELS,
  FTP_METHODS,
  durabilityLevelLabel,
  durabilityMapValue,
  durabilityMethodPoints,
  durabilityMethodValue,
  durationMaxPower,
  formatPercent,
  isBelowFreshThreshold,
  percentOfFresh,
  rampColors,
  type DurabilityMapMethod,
  type DurabilityMethodId,
} from "../lib/durability";
import { formatEffortLevel } from "../lib/effort";
import { fmtDurationShort, fmtPower } from "../lib/format";
import { timeWindowRangeLabels, type TimeWindow } from "../lib/timeWindow";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import MenuSelect, { type MenuSelectOption } from "./MenuSelect.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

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

const props = withDefaults(
  defineProps<{
    data: AthleteDurability | null;
    window: TimeWindow;
    perKg?: boolean;
    loading?: boolean;
    error?: string | null;
  }>(),
  { perKg: false, loading: false, error: null }
);

const emit = defineEmits<{
  "update:window": [TimeWindow];
}>();

const { resolved } = useTheme();

const ftpMethod = ref<FtpMethod>("ftp_20min");
const mapMethod = ref<DurabilityMapMethod>("estimate");
const visibleMethods = ref<DurabilityMethodId[]>([...DURABILITY_METHOD_IDS]);
const hoveredLevel = ref<number | null>(null);
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

const chartTheme = computed(() => {
  void resolved.value;
  return {
    brand: readThemeToken("--data-brand"),
    rampEnd: readThemeToken("--data-sprint"),
    grid: readThemeToken("--data-grid"),
    axis: readThemeToken("--content-secondary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
    methodColors: Object.fromEntries(
      DURABILITY_METHOD_SERIES.map((series) => [series.id, readThemeToken(series.colorToken)])
    ) as Record<DurabilityMethodId, string>,
  };
});

const levels = computed(() => props.data?.levels ?? []);

const fanColors = computed(() =>
  rampColors(chartTheme.value.brand, chartTheme.value.rampEnd, levels.value.length)
);

const freshLevel = computed(() => levels.value[0] ?? null);

const rows = computed(() =>
  levels.value.map((level, index) => ({
    level,
    label: durabilityLevelLabel(level.after, props.perKg),
    color: fanColors.value[index] ?? chartTheme.value.brand,
    durations: DURABILITY_DURATIONS.map((duration) => {
      const fresh = freshLevel.value
        ? durationMaxPower(freshLevel.value, duration.durationS)
        : null;
      const percent = percentOfFresh(fresh, durationMaxPower(level, duration.durationS));
      return {
        durationS: duration.durationS,
        label: duration.label,
        percent,
        text: formatPercent(percent),
        low: isBelowFreshThreshold(percent),
      };
    }),
    ftp: durabilityMethodValue(level, ftpMethod.value),
    map: durabilityMapValue(level, mapMethod.value, ftpMethod.value),
    rides: level.ride_count,
  }))
);

const ftpOptions = computed<MenuSelectOption[]>(() =>
  FTP_METHODS.map((method) => ({ value: method, label: FTP_METHOD_LABELS[method] }))
);

const mapOptions = computed<MenuSelectOption[]>(() =>
  (["estimate", "ftp"] as DurabilityMapMethod[]).map((method) => ({
    value: method,
    label: DURABILITY_MAP_METHOD_LABELS[method],
  }))
);

const fanPoints = computed(() =>
  rows.value.map((row) =>
    row.level.points.map((point) => ({
      x: point.duration_s,
      y: point.max_power,
    }))
  )
);

const fanChartData = computed<ChartData<"line">>(() => {
  void chartTheme.value;
  const hovered = hoveredLevel.value;
  return {
    datasets: rows.value.map((row, index) => {
      const highlighted = hovered != null && row.level.after === hovered;
      return {
        label: row.label,
        data: fanPoints.value[index] ?? [],
        borderColor: row.color,
        backgroundColor: "transparent",
        borderWidth: highlighted ? 4 : hovered != null ? 1.2 : 1.8,
        pointRadius: highlighted ? 3 : 1.5,
        pointHoverRadius: 4.5,
        order: highlighted ? 0 : 1,
        tension: 0.25,
        fill: false,
      };
    }),
  };
});

const fanOptions = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "nearest", intersect: true },
  layout: {
    padding: { top: selectorBarHeight.value, right: 12, left: 4, bottom: 4 },
  },
  scales: {
    x: {
      type: "logarithmic",
      title: {
        display: true,
        text: "Duration",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontTick },
        callback: (value) => {
          const n = Number(value);
          const nice = [1, 5, 10, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200];
          return nice.includes(n) ? fmtDurationShort(n) : "";
        },
      },
    },
    y: {
      title: {
        display: true,
        text: `Power (${props.perKg ? "W/kg" : "W"})`,
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axis, font: { size: chartTheme.value.fontTick } },
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => fmtDurationShort(items[0].parsed.x ?? 0),
        label: (ctx: TooltipItem<"line">) =>
          `${ctx.dataset.label}: ${fmtPower(ctx.parsed.y, props.perKg)}`,
      },
    },
  },
}));

const methodsChartData = computed<ChartData<"line">>(() => {
  void chartTheme.value;
  return {
    datasets: DURABILITY_METHOD_SERIES.filter((series) =>
      visibleMethods.value.includes(series.id)
    ).map((series) => {
      const color = chartTheme.value.methodColors[series.id];
      return {
        label: series.label,
        data: durabilityMethodPoints(levels.value, series.id),
        borderColor: color,
        backgroundColor: color,
        borderWidth: 2,
        pointRadius: 4,
        pointHoverRadius: 6,
        spanGaps: false,
        tension: 0,
      };
    }),
  };
});

const methodsOptions = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "index", intersect: false },
  layout: { padding: { top: 8, right: 12, left: 4, bottom: 4 } },
  scales: {
    x: {
      type: "linear",
      title: {
        display: true,
        text: `Work done (${props.perKg ? "kJ/kg" : "kJ"})`,
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontTick },
        callback: (value) => {
          const n = Number(value);
          return n <= 0 ? "Fresh" : formatEffortLevel(n, props.perKg);
        },
      },
    },
    y: {
      title: {
        display: true,
        text: `Power (${props.perKg ? "W/kg" : "W"})`,
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axis, font: { size: chartTheme.value.fontTick } },
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => {
          const x = items[0]?.parsed.x ?? 0;
          return x <= 0 ? "Fresh" : `≥${formatEffortLevel(x, props.perKg)}`;
        },
        label: (ctx: TooltipItem<"line">) =>
          `${ctx.dataset.label}: ${fmtPower(ctx.parsed.y, props.perKg)}`,
      },
    },
  },
}));

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

function toggleMethod(id: DurabilityMethodId) {
  visibleMethods.value = visibleMethods.value.includes(id)
    ? visibleMethods.value.filter((item) => item !== id)
    : DURABILITY_METHOD_IDS.filter((item) => item === id || visibleMethods.value.includes(item));
}
</script>

<template>
  <div class="power-durability">
    <div class="chart-wrap fan-wrap">
      <ChartSelectorBar @height="onSelectorBarHeight">
        <ChartLegendSelect title="Durability" :range="timeWindowRangeLabels(window)">
          <TimeWindowSelect
            :model-value="window"
            hide-heading
            @update:model-value="emit('update:window', $event)"
          />
        </ChartLegendSelect>
      </ChartSelectorBar>
      <div class="plot">
        <p v-if="loading && !data" class="state-line">Loading durability…</p>
        <p v-else-if="error" class="state-line error">{{ error }}</p>
        <p v-else-if="levels.length === 0" class="state-line">
          No rides with power data in this window.
        </p>
        <Line v-else :data="fanChartData" :options="fanOptions" />
      </div>
    </div>

    <template v-if="levels.length > 0">
      <div class="table-wrap">
        <table class="durability-table">
          <thead>
            <tr>
              <th scope="col">Work done</th>
              <th
                v-for="duration in DURABILITY_DURATIONS"
                :key="duration.durationS"
                scope="col"
                class="num"
              >
                {{ duration.label }}
              </th>
              <th scope="col">
                <div class="method-head">
                  <span>FTP</span>
                  <MenuSelect
                    :model-value="ftpMethod"
                    :options="ftpOptions"
                    aria-label="FTP method"
                    align="right"
                    @update:model-value="ftpMethod = $event as FtpMethod"
                  />
                </div>
              </th>
              <th scope="col">
                <div class="method-head">
                  <span>MAP</span>
                  <MenuSelect
                    :model-value="mapMethod"
                    :options="mapOptions"
                    aria-label="MAP method"
                    align="right"
                    @update:model-value="mapMethod = $event as DurabilityMapMethod"
                  />
                </div>
              </th>
              <th scope="col" class="num">Rides</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in rows"
              :key="row.level.after"
              :class="{ highlighted: hoveredLevel === row.level.after }"
              @mouseenter="hoveredLevel = row.level.after"
              @mouseleave="hoveredLevel = null"
            >
              <th scope="row" class="level-cell">
                <span class="swatch" :style="{ background: row.color }" aria-hidden="true" />
                {{ row.label }}
              </th>
              <td
                v-for="cell in row.durations"
                :key="cell.durationS"
                class="num"
                :class="{ low: cell.low, muted: cell.percent == null }"
              >
                {{ cell.text }}
              </td>
              <td class="num" :class="{ muted: row.ftp == null }">
                {{ fmtPower(row.ftp, perKg) }}
              </td>
              <td class="num" :class="{ muted: row.map == null }">
                {{ fmtPower(row.map, perKg) }}
              </td>
              <td class="num">{{ row.rides }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <section class="methods-section" aria-label="FTP and MAP against work done">
        <div class="chips" role="group" aria-label="Compare methods">
          <button
            v-for="series in DURABILITY_METHOD_SERIES"
            :key="series.id"
            type="button"
            class="chip"
            :class="{ active: visibleMethods.includes(series.id) }"
            :aria-pressed="visibleMethods.includes(series.id)"
            @click="toggleMethod(series.id)"
          >
            <span
              class="chip-swatch"
              :style="{ background: `var(${series.colorToken})` }"
              aria-hidden="true"
            />
            {{ series.label }}
          </button>
        </div>
        <div class="chart-wrap method-wrap">
          <div class="plot">
            <Line :data="methodsChartData" :options="methodsOptions" />
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.power-durability {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-12);
}

.chart-wrap {
  position: relative;
  display: flex;
  overflow: hidden;
  box-sizing: border-box;
  flex-direction: column;
  padding: var(--numbers-14) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.fan-wrap {
  height: clamp(320px, 55vh, 460px);
}

.method-wrap {
  height: clamp(260px, 42vh, 380px);
}

.plot {
  position: relative;
  min-height: 0;
  flex: 1 1 auto;
}

.state-line {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.state-line.error {
  color: var(--content-negative);
}

.table-wrap {
  overflow-x: auto;
}

.durability-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-table);
}

.durability-table th,
.durability-table td {
  padding: var(--numbers-6) var(--numbers-9);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  text-align: left;
  white-space: nowrap;
}

.durability-table thead th {
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-weight: var(--font-weight-semibold);
  vertical-align: middle;
}

.durability-table .num {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.durability-table tbody tr.highlighted {
  background: var(--background-hover);
}

.level-cell {
  color: var(--content-primary);
  font-weight: var(--font-weight-medium);
}

.swatch {
  display: inline-block;
  width: var(--numbers-14);
  height: var(--numbers-2);
  margin-right: var(--numbers-6);
  vertical-align: middle;
}

.method-head {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--numbers-4);
}

.durability-table td.low {
  color: var(--content-negative);
  font-weight: var(--font-weight-semibold);
}

.durability-table .muted {
  color: var(--content-tertiary);
}

.methods-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-8);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--numbers-6);
}

.chip {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-4) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  gap: var(--numbers-6);
}

.chip.active {
  border-color: var(--border-brand-muted);
  background: var(--background-brand-muted);
  color: var(--content-primary);
}

.chip:hover {
  background: var(--background-hover);
}

.chip:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: var(--numbers-2);
}

.chip-swatch {
  display: inline-block;
  width: var(--numbers-10);
  height: var(--numbers-10);
  flex-shrink: 0;
  border-radius: 50%;
}
</style>
