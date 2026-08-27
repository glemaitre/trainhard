<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import type { AthletePmc } from "../lib/api";
import ExpandableCard from "./ExpandableCard.vue";
import FloatingTooltip from "./FloatingTooltip.vue";
import PmcChart from "./PmcChart.vue";

const props = defineProps<{
  athleteId: string;
  loadForecast: (period: "3m" | "6m" | "1y" | "all") => Promise<AthletePmc>;
}>();

// Long enough to see the plan affect CTL — full PMC dynamics need ~6 weeks
// of forward run to settle. 56 days = 8 weeks.
const FORECAST_DAYS = 56;

const data = ref<AthletePmc | null>(null);
const loading = ref(false);
const error = ref<string | null>(null);
type Period = "3m" | "6m" | "1y" | "all";
const period = ref<Period>("3m");

async function load() {
  loading.value = true;
  error.value = null;
  try {
    data.value = await props.loadForecast(period.value);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
onMounted(load);
watch([() => props.athleteId, period], load);
</script>

<template>
  <ExpandableCard title="Forecast" icon="fa-solid fa-chart-line">
    <template v-if="data && data.points.length > 0" #title-extra>
      <FloatingTooltip placement="bottom-start" class="forecast-info">
        <template #default="{ tooltipId }">
          <button
            type="button"
            class="forecast-info-button"
            aria-label="Forecast details"
            :aria-describedby="tooltipId"
          >
            <i class="fa-solid fa-circle-info" aria-hidden="true" />
          </button>
        </template>
        <template #tooltipContent>
          Same fitness–fatigue model as the Performance manager, but the next
          {{ FORECAST_DAYS }} days take their TSS from planned workouts — days without a plan get
          zero, so fatigue decays and fitness drifts down.
        </template>
      </FloatingTooltip>
    </template>
    <template #actions>
      <label class="pmc-period">
        <span class="pmc-period-label">Window</span>
        <select v-model="period" class="pmc-period-select">
          <option value="3m">Last 3 months</option>
          <option value="6m">Last 6 months</option>
          <option value="1y">Last 12 months</option>
          <option value="all">All time</option>
        </select>
      </label>
    </template>
    <p v-if="loading" class="state-line text-muted">Loading forecast…</p>
    <p v-else-if="error" class="state-line error">{{ error }}</p>
    <PmcChart
      v-else-if="data && data.points.length > 0"
      :points="data.points"
      :forecast-start="data.forecast_start"
    />
    <p v-else class="state-line text-muted">No TSS data yet for this athlete.</p>
  </ExpandableCard>
</template>

<style scoped>
.forecast-info {
  align-items: center;
  margin-left: var(--numbers-4);
  vertical-align: middle;
}

.forecast-info-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: var(--text-size-code-relative);
  line-height: var(--line-height-none);
}

.forecast-info-button i {
  display: block;
  line-height: var(--line-height-none);
}

.forecast-info-button:hover,
.forecast-info-button:focus-visible {
  color: var(--content-brand);
  outline: none;
}
</style>
