<script setup lang="ts">
import { computed, ref } from "vue";
import type { RecoveryDay } from "../lib/api";
import { fmtDecimal, fmtNumber, fmtSecondsAsHMS } from "../lib/format";
import { SLEEP_STAGES, buildHypnogram, stageDurationS } from "../lib/hypnogram";
import {
  ANS_CHARGE_RANGE,
  BREATHING_RATE_DEFINITION,
  HRV_DEFINITION,
  OVERNIGHT_HR_DEFINITION,
  SLEEP_SCORE_RANGE,
  ansChargeBand,
  sleepScoreBand,
} from "../lib/recoveryMetrics";
import {
  recoveryDelta,
  recoveryValue,
  type RecoveryBaselines,
  type RecoveryMetric,
} from "../lib/recoveryBaseline";
import { recoverySampleSeries } from "../lib/recoverySamples";
import ExpandableCard from "./ExpandableCard.vue";
import MetricBaseline from "./MetricBaseline.vue";
import MetricGauge from "./MetricGauge.vue";
import MetricChart from "./MetricChart.vue";
import MetricHint from "./MetricHint.vue";
import RecoveryBattery from "./RecoveryBattery.vue";
import ResizablePlot from "./ResizablePlot.vue";
import SleepHypnogram from "./SleepHypnogram.vue";

const METRIC_CHART_HEIGHT = 240;

const props = defineProps<{
  day: RecoveryDay;
  /** Usual level of each metric over the month before this night. */
  baselines?: RecoveryBaselines | null;
}>();

const overviewCard = ref<InstanceType<typeof ExpandableCard> | null>(null);

/** Brackets follow the night's own formatting, minus the unit. */
const BASELINE_FORMAT: Record<RecoveryMetric, (value: number) => string> = {
  nightly_recharge_status: (value) => fmtNumber(value, 1),
  sleep_score: (value) => fmtNumber(value),
  ans_charge: (value) => fmtNumber(value, 1),
  sleep_duration_s: (value) => fmtSecondsAsHMS(value),
  hrv_avg: (value) => fmtNumber(value),
  beat_to_beat_avg: (value) => fmtNumber(value),
  overnight_hr_avg: (value) => fmtNumber(value),
  breathing_rate_avg: (value) => fmtNumber(value, 1),
};

function usual(metric: RecoveryMetric): string | null {
  const baseline = props.baselines?.[metric];
  return baseline == null ? null : BASELINE_FORMAT[metric](baseline);
}

function trend(metric: RecoveryMetric) {
  return recoveryDelta(recoveryValue(props.day, metric), props.baselines?.[metric] ?? null, metric);
}

const awakeS = computed(() =>
  stageDurationS(
    buildHypnogram(props.day.hypnogram, props.day.sleep_start, props.day.sleep_end),
    SLEEP_STAGES.awake
  )
);
const heartRateSeries = computed(() =>
  recoverySampleSeries(props.day.heart_rate_samples, props.day.sleep_start)
);
const hrvSeries = computed(() =>
  recoverySampleSeries(props.day.hrv_samples, props.day.sleep_start)
);
const breathingSeries = computed(() =>
  recoverySampleSeries(props.day.breathing_samples, props.day.sleep_start)
);
const chartDuration = computed(() =>
  Math.max(
    props.day.sleep_duration_s ?? 0,
    heartRateSeries.value.xs.at(-1) ?? 0,
    hrvSeries.value.xs.at(-1) ?? 0,
    breathingSeries.value.xs.at(-1) ?? 0
  )
);

function expandOverview() {
  overviewCard.value?.expand();
}

defineExpose({ expandOverview });
</script>

<template>
  <div class="recovery-day">
    <ExpandableCard
      id="card-overview"
      ref="overviewCard"
      title="Overview"
      icon="fa-solid fa-circle-info"
      initially-expanded
    >
      <template #actions>
        <RecoveryBattery :status="day.nightly_recharge_status ?? 0" />
      </template>
      <div class="overview-stats" aria-label="Recovery summary">
        <div class="gauges">
          <MetricGauge
            label="Sleep score"
            :value="day.sleep_score"
            :display="fmtDecimal(day.sleep_score)"
            :min="SLEEP_SCORE_RANGE.min"
            :max="SLEEP_SCORE_RANGE.max"
            :min-label="String(SLEEP_SCORE_RANGE.min)"
            :max-label="String(SLEEP_SCORE_RANGE.max)"
            :band="sleepScoreBand(day.sleep_score)"
          >
            <template #hint><MetricHint metric="sleepscore" /></template>
            <template #baseline>
              <MetricBaseline :baseline="usual('sleep_score')" :delta="trend('sleep_score')" />
            </template>
          </MetricGauge>
          <MetricGauge
            label="ANS charge"
            :value="day.ans_charge"
            :display="fmtDecimal(day.ans_charge)"
            :min="ANS_CHARGE_RANGE.min"
            :max="ANS_CHARGE_RANGE.max"
            min-label="-10"
            max-label="+10"
            :reference="0"
            reference-label="0"
            :band="ansChargeBand(day.ans_charge)"
          >
            <template #hint><MetricHint metric="anscharge" /></template>
            <template #baseline>
              <MetricBaseline :baseline="usual('ans_charge')" :delta="trend('ans_charge')" />
            </template>
          </MetricGauge>
        </div>

        <div class="stats-inline">
          <div class="stats-big">
            <div class="stat-big">
              <div class="value">
                {{ fmtSecondsAsHMS(day.sleep_duration_s) }}
                <MetricBaseline
                  :baseline="usual('sleep_duration_s')"
                  :delta="trend('sleep_duration_s')"
                />
              </div>
              <div class="label">Sleep</div>
            </div>
            <div class="stat-big">
              <div class="value">
                {{ day.hrv_avg != null ? `${fmtDecimal(day.hrv_avg)} ms` : "—" }}
                <MetricBaseline :baseline="usual('hrv_avg')" :delta="trend('hrv_avg')" />
              </div>
              <div class="label">HRV <MetricHint metric="hrv" /></div>
            </div>
            <div class="stat-big">
              <div class="value">
                {{ day.beat_to_beat_avg != null ? `${fmtDecimal(day.beat_to_beat_avg)} ms` : "—" }}
                <MetricBaseline
                  :baseline="usual('beat_to_beat_avg')"
                  :delta="trend('beat_to_beat_avg')"
                />
              </div>
              <div class="label">Beat-to-beat <MetricHint metric="beattobeat" /></div>
            </div>
            <div class="stat-big">
              <div class="value">
                {{ day.overnight_hr_avg != null ? `${fmtDecimal(day.overnight_hr_avg)} bpm` : "—" }}
                <MetricBaseline
                  :baseline="usual('overnight_hr_avg')"
                  :delta="trend('overnight_hr_avg')"
                />
              </div>
              <div class="label">Overnight HR <MetricHint metric="overnighthr" /></div>
            </div>
            <div class="stat-big">
              <div class="value">
                {{
                  day.breathing_rate_avg != null
                    ? `${fmtDecimal(day.breathing_rate_avg)} /min`
                    : "—"
                }}
                <MetricBaseline
                  :baseline="usual('breathing_rate_avg')"
                  :delta="trend('breathing_rate_avg')"
                />
              </div>
              <div class="label">Breathing <MetricHint metric="breathing" /></div>
            </div>
          </div>
        </div>
      </div>

      <template #expandableContent>
        <section id="block-overview-sleep" class="overview-section">
          <h2>Sleep</h2>
          <SleepHypnogram
            :entries="day.hypnogram"
            :sleep-start="day.sleep_start"
            :sleep-end="day.sleep_end"
          />
          <table class="stages">
            <tbody>
              <tr>
                <td>
                  <span class="swatch light" /><span class="name">Light</span>
                  {{ fmtSecondsAsHMS(day.light_sleep_s) }}
                </td>
                <td>
                  <span class="swatch deep" /><span class="name">Deep</span>
                  {{ fmtSecondsAsHMS(day.deep_sleep_s) }}
                </td>
                <td>
                  <span class="swatch rem" /><span class="name">REM</span>
                  {{ fmtSecondsAsHMS(day.rem_sleep_s) }}
                </td>
                <td>
                  <span class="swatch awake" /><span class="name">Awake</span>
                  {{ fmtSecondsAsHMS(awakeS) }}
                </td>
              </tr>
            </tbody>
          </table>
        </section>
        <section id="block-overview-heart-rate" class="overview-section">
          <h2>Heart rate</h2>
          <ResizablePlot
            v-if="heartRateSeries.xs.length"
            storage-key="recovery-heart-rate"
            label="Resize heart-rate curve height"
          >
            <MetricChart
              title="Heart rate"
              :hint="OVERNIGHT_HR_DEFINITION"
              color-token="--data-negative"
              fill-color-token="--data-negative-fill-soft"
              unit="bpm"
              :xs="heartRateSeries.xs"
              :ys="heartRateSeries.ys"
              :total-duration="chartDuration"
              :range="null"
              :selectable="false"
              :height="METRIC_CHART_HEIGHT"
            />
          </ResizablePlot>
          <p v-else class="empty">No overnight heart-rate samples available.</p>
        </section>
        <section id="block-overview-hrv" class="overview-section">
          <h2>Heart rate variability</h2>
          <ResizablePlot
            v-if="hrvSeries.xs.length"
            storage-key="recovery-hrv"
            label="Resize heart-rate variability curve height"
          >
            <MetricChart
              title="Heart rate variability"
              :hint="HRV_DEFINITION"
              color-token="--data-violet"
              fill-color-token="--data-violet-fill-soft"
              unit="ms"
              :xs="hrvSeries.xs"
              :ys="hrvSeries.ys"
              :total-duration="chartDuration"
              :range="null"
              :selectable="false"
              :height="METRIC_CHART_HEIGHT"
            />
          </ResizablePlot>
          <p v-else class="empty">No overnight HRV samples available.</p>
        </section>
        <section id="block-overview-breathing" class="overview-section">
          <h2>Breathing rate</h2>
          <ResizablePlot
            v-if="breathingSeries.xs.length"
            storage-key="recovery-breathing"
            label="Resize breathing-rate curve height"
          >
            <MetricChart
              title="Breathing rate"
              :hint="BREATHING_RATE_DEFINITION"
              color-token="--data-sky"
              fill-color-token="--data-sky-muted"
              unit="/min"
              :xs="breathingSeries.xs"
              :ys="breathingSeries.ys"
              :total-duration="chartDuration"
              :range="null"
              :selectable="false"
              :height="METRIC_CHART_HEIGHT"
            />
          </ResizablePlot>
          <p v-else class="empty">No overnight breathing-rate samples available.</p>
        </section>
      </template>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.recovery-day {
  display: flex;
  flex-direction: column;
  container: recovery-overview / inline-size;
  gap: var(--numbers-16);
}

.overview-stats {
  display: grid;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-16) var(--numbers-24);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.gauges {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-12);
}

.stats-inline {
  display: flex;
  width: 100%;
  flex-direction: column;
  container: recovery-stats / inline-size;
  gap: 0;
}

.stats-inline .stats-big {
  display: grid;
  padding: 0;
  margin: 0;
  gap: var(--numbers-12) var(--numbers-6);
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.stat-big {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-1);
  text-align: center;
}

.stat-big .value {
  /* The bracketed usual level drops under the number when space runs out. */
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: center;
  color: var(--content-primary);
  font-size: var(--text-size-workout-stat-fluid);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-normal);
  gap: var(--numbers-4);
  letter-spacing: var(--tracking-tight);
  line-height: var(--line-height-display);
  white-space: nowrap;
}

.stat-big .label {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-micro-md);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-4);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.stages {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-size-tiny);
  font-variant-numeric: tabular-nums;
  table-layout: fixed;
}

.stages td {
  padding: 0;
  color: var(--content-primary);
  font-weight: var(--font-weight-medium);
  vertical-align: middle;
  white-space: nowrap;
}

.stages .name {
  margin-right: var(--numbers-6);
  color: var(--content-secondary);
}

/* Too narrow for the gauges and the stats side by side: stack the halves. */
@container recovery-overview (width < 560px) {
  .overview-stats {
    grid-template-columns: minmax(0, 1fr);
  }
}

@container recovery-stats (width < 280px) {
  .stats-inline .stats-big {
    --text-size-workout-stat-fluid: clamp(var(--numbers-14), 9cqi, var(--numbers-22));

    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.overview-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.overview-section + .overview-section {
  padding-top: var(--numbers-20);
  border-top: var(--stroke-width-md) solid var(--border-muted);
  margin-top: var(--numbers-20);
}

.overview-section h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.overview-section .empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.swatch {
  display: inline-block;
  width: var(--numbers-8);
  height: var(--numbers-8);
  border-radius: var(--numbers-2);
  margin-right: var(--numbers-6);
}

.swatch.light {
  background: var(--sleep-light);
}

.swatch.deep {
  background: var(--sleep-deep);
}

.swatch.rem {
  background: var(--sleep-rem);
}

.swatch.awake {
  background: var(--sleep-awake);
}
</style>
