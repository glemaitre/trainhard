<script setup lang="ts">
import { computed } from "vue";
import { fmtSecondsAsHMS } from "../lib/format";
import { buildHypnogram, SLEEP_STAGES } from "../lib/hypnogram";

const props = defineProps<{
  entries: Record<string, number> | null;
  sleepStart: string | null;
  sleepEnd: string | null;
}>();

/** Class per Polar stage code, so the bar and the table share one palette. */
const STAGE_CLASS: Record<number, string> = {
  [SLEEP_STAGES.awake]: "awake",
  [SLEEP_STAGES.rem]: "rem",
  [SLEEP_STAGES.light]: "light",
  [SLEEP_STAGES.deep]: "deep",
  [SLEEP_STAGES.unknown]: "unknown",
};

/** Room an "HH:MM" label needs, as a share of the bar, to clear the edges. */
const LABEL_ROOM_PCT = 8;

const night = computed(() => buildHypnogram(props.entries, props.sleepStart, props.sleepEnd));

function share(seconds: number): number {
  const total = night.value?.totalS ?? 0;
  return total > 0 ? (seconds / total) * 100 : 0;
}

function pct(seconds: number): string {
  return `${share(seconds)}%`;
}

/** The onset and wake labels are fixed at the ends, so hour marks crowding
 * them keep their tick but lose their label. */
const labelledTicks = computed(() =>
  (night.value?.ticks ?? []).filter((tick) => {
    const at = share(tick.atS);
    return at > LABEL_ROOM_PCT && at < 100 - LABEL_ROOM_PCT;
  })
);
</script>

<template>
  <div v-if="night" class="hypnogram">
    <div
      class="bar"
      role="img"
      :aria-label="`Sleep stages from ${night.startLabel} to ${night.endLabel}`"
    >
      <span
        v-for="segment in night.segments"
        :key="segment.startS"
        class="stage"
        :class="STAGE_CLASS[segment.stage] ?? 'unknown'"
        :style="{ left: pct(segment.startS), width: pct(segment.durationS) }"
        :title="`${segment.startLabel} · ${segment.label} · ${fmtSecondsAsHMS(segment.durationS)}`"
      />
      <span
        v-for="tick in night.ticks"
        :key="`tick-${tick.atS}`"
        class="tick"
        :style="{ left: pct(tick.atS) }"
      />
    </div>
    <div class="axis">
      <span class="edge">{{ night.startLabel }}</span>
      <span
        v-for="tick in labelledTicks"
        :key="`label-${tick.atS}`"
        class="tick-label"
        :style="{ left: pct(tick.atS) }"
        >{{ tick.label }}</span
      >
      <span class="edge">{{ night.endLabel }}</span>
    </div>
  </div>
</template>

<style scoped>
.hypnogram {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-4);
}

.bar {
  position: relative;
  overflow: hidden;
  height: var(--numbers-24);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
}

.stage {
  position: absolute;
  top: 0;
  bottom: 0;
}

.tick {
  position: absolute;
  top: 0;
  bottom: 0;
  border-left: var(--stroke-width-md) solid var(--background-primary);
  opacity: 0.5;
}

.axis {
  position: relative;
  display: flex;
  justify-content: space-between;
  color: var(--content-tertiary);
  font-size: var(--text-size-micro);
  font-variant-numeric: tabular-nums;
}

.edge {
  font-weight: var(--font-weight-semibold);
}

/* Hour marks ride above the row so they stay put between the two edges. */
.tick-label {
  position: absolute;
  transform: translateX(-50%);
}

.stage.deep {
  background: var(--sleep-deep);
}

.stage.light {
  background: var(--sleep-light);
}

.stage.rem {
  background: var(--sleep-rem);
}

.stage.awake {
  background: var(--sleep-awake);
}

.stage.unknown {
  background: var(--sleep-unknown);
}
</style>
