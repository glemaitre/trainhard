<script setup lang="ts">
import { computed } from "vue";
import FloatingTooltip from "./FloatingTooltip.vue";

const STATUS_LABEL: Record<number, string> = {
  0: "unavailable",
  1: "very poor",
  2: "poor",
  3: "compromised",
  4: "OK",
  5: "good",
  6: "very good",
};

const props = defineProps<{
  status: number;
  /** Calendar cells open the recovery drawer; elsewhere the battery is tooltip-only. */
  clickable?: boolean;
  /** Show the 0–6 score beside the gauge so it reads as daily recovery at a glance. */
  showScore?: boolean;
}>();

const emit = defineEmits<{ open: [] }>();

const level = computed(() => Math.min(6, Math.max(0, Math.round(props.status))));
const caption = computed(() =>
  level.value === 0
    ? `Nightly Recharge: ${STATUS_LABEL[0]}`
    : `Nightly Recharge: ${STATUS_LABEL[level.value]} (${level.value} of 6)`
);
const band = computed(() => {
  if (level.value === 0) return "missing";
  if (level.value <= 2) return "low";
  if (level.value <= 4) return "mid";
  return "high";
});
</script>

<template>
  <FloatingTooltip :text="caption" placement="top">
    <template #default="{ tooltipId }">
      <button
        type="button"
        class="battery"
        :class="[band, { clickable }]"
        :aria-label="caption"
        :aria-describedby="tooltipId"
        @click.stop="clickable && emit('open')"
      >
        <span class="gauge" aria-hidden="true">
          <span class="body">
            <span v-if="level > 0" class="fill" :style="{ width: `${(level / 6) * 100}%` }" />
            <span v-else class="mark">!</span>
          </span>
          <span class="nub" />
        </span>
        <span v-if="showScore" class="score" aria-hidden="true">{{ level }}</span>
      </button>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
.battery {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-primary);
  cursor: help;
}

.battery.clickable {
  cursor: pointer;
}

.score {
  margin-left: var(--numbers-2);
  color: var(--content-secondary);
  font-family: var(--font-family-mono);
  font-size: var(--text-size-overline-sm);
  line-height: var(--line-height-none);
}

.gauge {
  display: inline-flex;
  align-items: center;
}

.body {
  position: relative;
  display: flex;
  overflow: hidden;
  width: var(--numbers-18);
  height: var(--numbers-8);
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-md) solid var(--content-primary);
  border-radius: var(--numbers-2);
}

.fill {
  position: absolute;
  height: 100%;
  inset: 0 auto 0 0;
}

.mark {
  color: var(--content-negative);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-none);
}

.nub {
  display: block;
  width: var(--numbers-2);
  height: var(--numbers-4);
  border-radius: 0 var(--numbers-2) var(--numbers-2) 0;
  background: var(--content-primary);
}

.battery.low .fill {
  background: var(--content-negative);
}

.battery.mid .fill {
  background: var(--content-amber);
}

.battery.high .fill {
  background: var(--content-positive);
}

.battery.missing .body {
  overflow: visible;
}

.battery:focus-visible {
  outline: var(--stroke-width-md) solid var(--content-primary);
  outline-offset: var(--numbers-2);
}
</style>
