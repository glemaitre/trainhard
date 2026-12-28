<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Line } from "vue-chartjs";
import {
  CategoryScale,
  type ChartData,
  Chart as ChartJS,
  type ChartOptions,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "../composables/useTheme";
import type { ThresholdEvent, ThresholdHistoryPage } from "../lib/api";
import { readThemeNumber, readThemeToken } from "../lib/theme";
import {
  timeWindowBounds,
  timeWindowRangeLabels,
  todayIso,
  type TimeWindow,
} from "../lib/timeWindow";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import ChartSelectorBar, {
  CHART_SELECTOR_BAR_GAP,
  CHART_SELECTOR_BAR_PADDING,
} from "./ChartSelectorBar.vue";
import ExpandableCard from "./ExpandableCard.vue";
import NumericInput from "./NumericInput.vue";
import ResizablePlot from "./ResizablePlot.vue";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Title, Tooltip);

const UNSET_HINT = "Weight is not set. Open See more, then save your weight.";

const props = defineProps<{
  storedWeight: number | null;
  window: TimeWindow;
  events: ThresholdEvent[];
  history: ThresholdHistoryPage;
  loading?: boolean;
  error?: string | null;
  historyLoading?: boolean;
  historyError?: string | null;
  saving?: boolean;
  deletingHistoryId?: number | null;
}>();

const emit = defineEmits<{
  expanded: [boolean];
  "update:window": [TimeWindow];
  save: [
    {
      weight_kg: number;
      weight_source: "manual";
      threshold_effective_on: string;
    },
  ];
  "history-page": [number];
  "delete-history": [ThresholdEvent];
}>();

const { resolved } = useTheme();

const draftWeight = ref<number | null>(props.storedWeight);
const effectiveOn = ref(todayIso());
const card = ref<InstanceType<typeof ExpandableCard> | null>(null);
const selectorBarHeight = ref(CHART_SELECTOR_BAR_PADDING);

function onSelectorBarHeight(px: number) {
  selectorBarHeight.value = px + CHART_SELECTOR_BAR_GAP;
}

const windowModel = computed({
  get: () => props.window,
  set: (next: TimeWindow) => emit("update:window", next),
});

const bounds = computed(() => timeWindowBounds(props.window));
const chartEvents = computed(() =>
  props.events
    .filter(
      (event) =>
        event.value != null &&
        event.effective_on >= bounds.value.start &&
        event.effective_on <= bounds.value.end
    )
    .sort((a, b) => a.effective_on.localeCompare(b.effective_on) || a.id - b.id)
);

const chartTheme = computed(() => {
  void resolved.value;
  return {
    line: readThemeToken("--data-brand"),
    grid: readThemeToken("--data-grid"),
    gridSubtle: readThemeToken("--data-grid-subtle"),
    axis: readThemeToken("--content-secondary"),
    axisMuted: readThemeToken("--content-tertiary"),
    fontTick: readThemeNumber("--chart-font-size-tick"),
    fontAxis: readThemeNumber("--chart-font-size-axis"),
  };
});

function dayTimestamp(day: string): number {
  return Date.parse(`${day}T00:00:00Z`);
}

function formatDay(value: number | string | null): string {
  if (value == null) return "";
  return new Date(Number(value)).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

const chartData = computed<ChartData<"line">>(() => ({
  datasets: [
    {
      label: "Weight",
      data: chartEvents.value.map((event) => ({
        x: dayTimestamp(event.effective_on),
        y: event.value!,
      })),
      borderColor: chartTheme.value.line,
      backgroundColor: chartTheme.value.line,
      pointRadius: 4,
      pointHoverRadius: 6,
      borderWidth: 2,
      stepped: "after",
    },
  ],
}));

const options = computed<ChartOptions<"line">>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: "nearest", intersect: true },
  layout: {
    padding: {
      top: selectorBarHeight.value,
      right: 10,
      left: 4,
      bottom: 4,
    },
  },
  scales: {
    x: {
      type: "linear",
      min: dayTimestamp(bounds.value.start),
      max: dayTimestamp(bounds.value.end),
      grid: { color: chartTheme.value.gridSubtle },
      ticks: {
        callback: (value) => formatDay(value),
        color: chartTheme.value.axisMuted,
        font: { size: chartTheme.value.fontTick },
        maxTicksLimit: 6,
      },
    },
    y: {
      title: {
        display: true,
        text: "Weight (kg)",
        color: chartTheme.value.axis,
        font: { size: chartTheme.value.fontAxis },
      },
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.axisMuted, font: { size: chartTheme.value.fontTick } },
      grace: "15%",
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        title: (items: TooltipItem<"line">[]) => formatDay(items[0].parsed.x),
        label: (context) =>
          context.parsed.y == null ? "Weight: —" : `Weight: ${context.parsed.y.toFixed(1)} kg`,
      },
    },
  },
}));

function save() {
  if (draftWeight.value == null || !effectiveOn.value) return;
  emit("save", {
    weight_kg: Math.round(draftWeight.value * 10) / 10,
    weight_source: "manual",
    threshold_effective_on: effectiveOn.value,
  });
}

watch(
  () => props.storedWeight,
  (value) => {
    draftWeight.value = value;
  }
);

defineExpose({ expand: () => card.value?.expand() });
</script>

<template>
  <ExpandableCard
    ref="card"
    title="Weight"
    icon="fa-solid fa-weight-scale"
    @expanded="emit('expanded', $event)"
  >
    <template #actions>
      <div class="header-actions">
        <span class="pill" :class="{ ghost: storedWeight == null }">
          <i
            v-if="storedWeight == null"
            class="fa-solid fa-triangle-exclamation warn"
            role="img"
            :title="UNSET_HINT"
            :aria-label="UNSET_HINT"
          />
          Weight {{ storedWeight != null ? `${storedWeight.toFixed(1)} kg` : "not set" }}
        </span>
      </div>
    </template>

    <ResizablePlot storage-key="profile-weight" label="Resize weight chart height">
      <div class="chart framed">
        <ChartSelectorBar @height="onSelectorBarHeight">
          <ChartLegendSelect title="Time of interest" :range="timeWindowRangeLabels(window)">
            <TimeWindowSelect v-model="windowModel" />
          </ChartLegendSelect>
        </ChartSelectorBar>
        <p v-if="loading" class="state-line chart-placeholder">Loading weight history…</p>
        <p v-else-if="error" class="state-line chart-placeholder error">{{ error }}</p>
        <p v-else-if="chartEvents.length === 0" class="state-line chart-placeholder">
          No weight entries in this time of interest.
        </p>
        <Line v-else :data="chartData" :options="options" />
      </div>
    </ResizablePlot>

    <template #expandableContent>
      <section
        id="block-weight-edit"
        class="weight-form"
        data-block-key="weight-edit"
        aria-labelledby="weight-title"
      >
        <h2 id="weight-title">Set weight</h2>
        <div class="save-row">
          <label class="field">
            <span>Weight</span>
            <span class="input-unit">
              <NumericInput
                v-model="draftWeight"
                :min="30"
                :max="200"
                :digits="1"
                required
                aria-label="Weight (kg)"
              />
              <span>kg</span>
            </span>
          </label>
          <label class="field">
            <span>Effective from</span>
            <input
              v-model="effectiveOn"
              type="date"
              :max="todayIso()"
              required
              aria-label="Weight effective date"
            />
          </label>
          <button
            type="button"
            class="save"
            :disabled="saving || draftWeight == null || !effectiveOn"
            @click="save"
          >
            {{ saving ? "Saving…" : "Save" }}
          </button>
        </div>
      </section>

      <section
        id="block-weight-history"
        class="history"
        data-block-key="weight-history"
        aria-labelledby="weight-history-title"
      >
        <h2 id="weight-history-title">History</h2>
        <ThresholdHistoryTable
          :items="history.items"
          :total="history.total"
          :page="history.page"
          :page-size="history.page_size"
          :loading="historyLoading ?? false"
          :error="historyError ?? null"
          :deleting-id="deletingHistoryId ?? null"
          @page="emit('history-page', $event)"
          @delete="emit('delete-history', $event)"
        />
      </section>
    </template>
  </ExpandableCard>
</template>

<style scoped>
.header-actions,
.save-row,
.input-unit {
  display: flex;
  align-items: center;
}

.header-actions {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--numbers-8) var(--numbers-12);
}

.pill {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-2) var(--numbers-8);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-4);
  white-space: nowrap;
}

.pill.ghost {
  background: transparent;
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}

.warn {
  color: var(--content-warning);
}

.chart {
  position: relative;
  height: var(--chart-height, calc(var(--numbers-128) * 2));
}

/* Frame matching PmcChart and PowerCurveCompare, so the corner bar has a border to sit on. */
.chart.framed {
  overflow: hidden;
  box-sizing: border-box;
  padding: var(--numbers-14) var(--numbers-16) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.state-line {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.state-line.error {
  color: var(--content-negative);
}

.weight-form,
.history {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.history {
  padding-top: var(--numbers-14);
  border-top: var(--stroke-width-md) solid var(--border-primary);
  margin-top: var(--numbers-14);
}

h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.save-row {
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--numbers-12);
}

.field {
  display: flex;
  flex-direction: column;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-4);
}

.field :deep(input) {
  height: var(--numbers-36);
  box-sizing: border-box;
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

.input-unit {
  gap: var(--numbers-6);
}

.save {
  display: inline-flex;
  height: var(--numbers-36);
  box-sizing: border-box;
  align-items: center;
  justify-content: center;
  padding: 0 var(--numbers-16);
  border: var(--stroke-width-md) solid transparent;
  border-radius: var(--radius-md);
  background: var(--color-brand);
  color: var(--content-on-brand);
  cursor: pointer;
  font: inherit;
  font-weight: var(--font-weight-medium);
}

.save:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.save:hover:not(:disabled) {
  background: var(--color-brand-hover);
}
</style>
