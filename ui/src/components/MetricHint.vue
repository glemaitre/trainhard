<script setup lang="ts">
import { computed } from "vue";
import {
  CP_DEFINITION,
  FTP_DEFINITION,
  K_DEFINITION,
  LT1_DEFINITION,
  LT2_DEFINITION,
  MAP_DEFINITION,
  VT1_DEFINITION,
  VT2_DEFINITION,
  WEIGHT_DEFINITION,
  W_PRIME_DEFINITION,
} from "../lib/powerMetrics";
import {
  FATIGUE_DEFINITION,
  FITNESS_DEFINITION,
  FORM_DEFINITION,
  IF_DEFINITION,
  TSS_DEFINITION,
} from "../lib/trainingLoad";
import { HR_MAX_DEFINITION, LTHR_DEFINITION } from "../lib/heartRate";
import {
  ANS_CHARGE_DEFINITION,
  BEAT_TO_BEAT_DEFINITION,
  BREATHING_RATE_DEFINITION,
  HRV_DEFINITION,
  NIGHTLY_RECHARGE_DEFINITION,
  OVERNIGHT_HR_DEFINITION,
  SLEEP_SCORE_DEFINITION,
} from "../lib/recoveryMetrics";
import FloatingTooltip from "./FloatingTooltip.vue";

const HINTS = {
  tss: { label: "TSS", hint: TSS_DEFINITION },
  if: { label: "IF", hint: IF_DEFINITION },
  fitness: { label: "Fitness", hint: FITNESS_DEFINITION },
  fatigue: { label: "Fatigue", hint: FATIGUE_DEFINITION },
  form: { label: "Form", hint: FORM_DEFINITION },
  ftp: { label: "FTP", hint: FTP_DEFINITION },
  map: { label: "MAP", hint: MAP_DEFINITION },
  lt1: { label: "LT1", hint: LT1_DEFINITION },
  lt2: { label: "LT2", hint: LT2_DEFINITION },
  vt1: { label: "VT1", hint: VT1_DEFINITION },
  vt2: { label: "VT2", hint: VT2_DEFINITION },
  lthr: { label: "LTHR", hint: LTHR_DEFINITION },
  hrmax: { label: "HRmax", hint: HR_MAX_DEFINITION },
  weight: { label: "Weight", hint: WEIGHT_DEFINITION },
  cp: { label: "CP", hint: CP_DEFINITION },
  wprime: { label: "W′", hint: W_PRIME_DEFINITION },
  k: { label: "k", hint: K_DEFINITION },
  sleepscore: { label: "Sleep score", hint: SLEEP_SCORE_DEFINITION },
  nightlyrecharge: { label: "Nightly Recharge", hint: NIGHTLY_RECHARGE_DEFINITION },
  anscharge: { label: "ANS charge", hint: ANS_CHARGE_DEFINITION },
  hrv: { label: "HRV", hint: HRV_DEFINITION },
  beattobeat: { label: "Beat-to-beat", hint: BEAT_TO_BEAT_DEFINITION },
  overnighthr: { label: "Overnight HR", hint: OVERNIGHT_HR_DEFINITION },
  breathing: { label: "Breathing", hint: BREATHING_RATE_DEFINITION },
} as const;

const { metric, note } = defineProps<{
  metric: keyof typeof HINTS;
  /** Extra line under the definition, such as when the value was set. */
  note?: string | null;
}>();

const label = computed(() => HINTS[metric].label);
const hint = computed(() => HINTS[metric].hint);
</script>

<template>
  <FloatingTooltip :text="hint" placement="bottom" class="metric-hint">
    <template #default="{ tooltipId, isVisible }">
      <button
        type="button"
        class="info"
        :aria-label="`${label} definition`"
        :aria-describedby="isVisible ? tooltipId : undefined"
      >
        <i class="fa-solid fa-circle-info" aria-hidden="true" />
      </button>
    </template>
    <template v-if="note" #tooltipContent>
      <p class="definition">{{ hint }}</p>
      <p class="note">{{ note }}</p>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
.metric-hint {
  align-items: center;
  justify-content: center;
}

.definition,
.note {
  margin: 0;
}

.note {
  margin-top: var(--numbers-6);
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-md);
}

.info {
  display: grid;
  min-width: var(--numbers-24);
  min-height: var(--numbers-24);
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: inherit;
  line-height: var(--line-height-none);
  place-items: center;
}

.info i {
  display: block;
  line-height: var(--line-height-none);
}

.info:hover,
.info:focus-visible {
  color: var(--content-brand);
}

.info:focus-visible {
  box-shadow: var(--focus-ring);
}
</style>
