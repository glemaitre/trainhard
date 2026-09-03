<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  label: string;
  value: number | null;
  /** Formatted value shown inside the pill. */
  display: string;
  min: number;
  max: number;
  band: "low" | "mid" | "high";
  /** Dashed tick on the track, e.g. the neutral point of the scale. */
  reference?: number;
  referenceLabel?: string;
  minLabel: string;
  maxLabel: string;
}>();

/** Fraction of the track a value sits at, clamped to the scale. */
function position(value: number): number {
  const span = props.max - props.min;
  return Math.min(100, Math.max(0, ((value - props.min) / span) * 100));
}

const valuePct = computed(() => (props.value == null ? 0 : position(props.value)));
const referencePct = computed(() => (props.reference == null ? null : position(props.reference)));

/** Anchors the pill inside the track: flush at the ends, centred between. */
function anchor(pct: number) {
  return { left: `${pct}%`, transform: `translateX(-${pct}%)` };
}
</script>

<template>
  <div class="metric-gauge">
    <div class="label">{{ label }}<slot name="hint" /><slot name="baseline" /></div>
    <div class="plot">
      <!-- Always rendered so gauges with and without a reference line stay aligned. -->
      <div class="tick-row">
        <span v-if="referencePct != null" class="tick-label" :style="anchor(referencePct)">
          {{ referenceLabel }}
        </span>
      </div>
      <div class="track">
        <span v-if="referencePct != null" class="tick" :style="{ left: `${referencePct}%` }" />
        <span class="pill" :class="value == null ? 'missing' : band" :style="anchor(valuePct)">{{
          display
        }}</span>
      </div>
      <div class="scale">
        <span>{{ minLabel }}</span>
        <span>{{ maxLabel }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.metric-gauge {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-4);
}

.label {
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

.plot {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-2);
}

.tick-row {
  min-height: 1lh;
  font-size: var(--text-size-micro);
  line-height: var(--line-height-copy);
}

.tick-label {
  position: relative;
  width: max-content;
  color: var(--content-tertiary);
  font-variant-numeric: tabular-nums;
}

.track {
  position: relative;
  height: var(--numbers-20);
  border-radius: var(--numbers-20);
  background: var(--background-tertiary);
}

/* Runs past the track so it reads as an axis mark, like the scale's zero. */
.tick {
  position: absolute;
  top: calc(var(--numbers-4) * -1);
  bottom: calc(var(--numbers-4) * -1);
  border-left: var(--stroke-width-md) dashed var(--content-muted);
}

.pill {
  position: absolute;
  top: 0;
  display: inline-flex;
  min-width: var(--numbers-40);
  height: 100%;
  align-items: center;
  justify-content: center;
  padding: 0 var(--numbers-10);
  border-radius: var(--numbers-20);
  color: var(--background-primary);
  font-size: var(--text-size-tiny-md);
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
}

.pill.low {
  background: var(--content-negative);
}

.pill.mid {
  background: var(--content-amber);
}

.pill.high {
  background: var(--content-positive);
}

.pill.missing {
  background: var(--content-muted);
}

.scale {
  display: flex;
  justify-content: space-between;
  color: var(--content-tertiary);
  font-size: var(--text-size-micro);
  font-variant-numeric: tabular-nums;
}
</style>
