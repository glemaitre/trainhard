<script setup lang="ts">
import { computed, ref } from "vue";
import type { RecoveryDay } from "../lib/api";
import { fmtDecimal, fmtSecondsAsHMS } from "../lib/format";
import { SLEEP_STAGES, buildHypnogram, stageDurationS } from "../lib/hypnogram";
import {
  ANS_CHARGE_RANGE,
  SLEEP_SCORE_RANGE,
  ansChargeBand,
  sleepScoreBand,
} from "../lib/recoveryMetrics";
import ExpandableCard from "./ExpandableCard.vue";
import MetricGauge from "./MetricGauge.vue";
import MetricHint from "./MetricHint.vue";
import RecoveryBattery from "./RecoveryBattery.vue";
import SleepHypnogram from "./SleepHypnogram.vue";

const props = defineProps<{ day: RecoveryDay }>();

const overviewCard = ref<InstanceType<typeof ExpandableCard> | null>(null);

const awakeS = computed(() =>
  stageDurationS(
    buildHypnogram(props.day.hypnogram, props.day.sleep_start, props.day.sleep_end),
    SLEEP_STAGES.awake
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
          </MetricGauge>
        </div>

        <div class="stats-inline">
          <div class="stats-big">
            <div class="stat-big">
              <div class="value">{{ fmtSecondsAsHMS(day.sleep_duration_s) }}</div>
              <div class="label">Sleep</div>
            </div>
            <div class="stat-big">
              <div class="value">
                {{ day.hrv_avg != null ? `${fmtDecimal(day.hrv_avg)} ms` : "—" }}
              </div>
              <div class="label">HRV <MetricHint metric="hrv" /></div>
            </div>
            <div class="stat-big">
              <div class="value">
                {{ day.overnight_hr_avg != null ? `${fmtDecimal(day.overnight_hr_avg)} bpm` : "—" }}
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
      </template>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.recovery-day {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

.overview-stats {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: stretch;
  gap: var(--numbers-16);
}

.gauges {
  display: grid;
  gap: var(--numbers-12) var(--numbers-20);
  grid-template-columns: repeat(2, minmax(0, 1fr));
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
  gap: var(--numbers-6);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stat-big {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-1);
  text-align: center;
}

.stat-big .value {
  color: var(--content-primary);
  font-size: var(--text-size-workout-stat-fluid);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-normal);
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

@container recovery-stats (width < 380px) {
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

.overview-section h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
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
