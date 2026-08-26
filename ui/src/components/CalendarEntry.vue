<script setup lang="ts">
import { computed } from "vue";
import type { TemplateGroup } from "../lib/api";
import { fmtDuration, fmtNumber } from "../lib/format";
import { templateGroupColor } from "../lib/templateGroups";

/** Kilometres without the unit — the route icon already says what the number is. */
function fmtKmValue(metres: number | null | undefined): string {
  if (metres == null) return "—";
  const km = metres / 1000;
  return km >= 10 ? km.toFixed(0) : km.toFixed(1);
}

/**
 * One card inside a calendar day: a plan still to ride, a plan that was
 * completed, or a ride that no plan claimed.
 */
const {
  kind,
  label,
  distanceM = null,
  durationH = null,
  tss = null,
  plannedTss = null,
  group = null,
} = defineProps<{
  kind: "planned" | "matched" | "actual";
  label: string;
  /** Metres; planned estimate or recorded distance. */
  distanceM?: number | null;
  /** Hours; planned estimate or recorded time. */
  durationH?: number | null;
  /** Estimated TSS on a plan, reported TSS on a ride. */
  tss?: number | null;
  plannedTss?: number | null;
  group?: TemplateGroup | null;
}>();

const emit = defineEmits<{ open: []; remove: [] }>();

const entryStyle = computed(() => {
  const color = templateGroupColor(group);
  return color ? { borderLeftColor: color } : undefined;
});
</script>

<template>
  <div
    class="entry"
    :class="kind"
    :style="entryStyle"
    role="button"
    tabindex="0"
    @click.stop="emit('open')"
    @keydown.enter.stop="emit('open')"
    @keydown.space.prevent.stop="emit('open')"
  >
    <div class="head">
      <i
        v-if="kind === 'matched'"
        class="fa-solid fa-circle-check status-icon done"
        title="Completed as planned"
        aria-label="Completed as planned"
      />
      <i
        v-else-if="kind === 'planned'"
        class="fa-solid fa-calendar-day status-icon upcoming"
        title="Planned, not ridden yet"
        aria-label="Planned, not ridden yet"
      />
      <span class="title">{{ label }}</span>
      <button
        v-if="kind === 'planned'"
        type="button"
        class="remove"
        aria-label="Remove planned workout"
        @click.stop="emit('remove')"
      >
        ×
      </button>
    </div>
    <div class="stats">
      <span class="stat" :title="`Distance ${fmtKmValue(distanceM)} km`">
        <i class="fa-solid fa-route" aria-hidden="true" />
        <span class="value">{{ fmtKmValue(distanceM) }}</span>
      </span>
      <span class="stat" :title="`Duration ${fmtDuration(durationH)}`">
        <i class="fa-solid fa-clock" aria-hidden="true" />
        <span class="value">{{ fmtDuration(durationH) }}</span>
      </span>
      <span
        class="stat"
        :title="
          kind === 'matched' &&
          plannedTss != null &&
          tss != null &&
          Math.round(plannedTss) !== Math.round(tss)
            ? `TSS ${fmtNumber(plannedTss)} planned, ${fmtNumber(tss)} completed`
            : `TSS ${fmtNumber(tss)}`
        "
      >
        <i class="fa-solid fa-bolt" aria-hidden="true" />
        <span
          v-if="
            kind === 'matched' &&
            plannedTss != null &&
            tss != null &&
            Math.round(plannedTss) !== Math.round(tss)
          "
          class="value"
        >
          <s>{{ fmtNumber(plannedTss) }}</s>
          {{ fmtNumber(tss) }}
        </span>
        <span v-else class="value">{{ fmtNumber(tss) }}</span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.entry {
  display: flex;
  min-width: 0;
  flex-direction: column;
  padding: var(--numbers-4) var(--numbers-4);
  border-radius: var(--numbers-1);
  background: var(--background-tertiary);
  color: var(--content-primary);
  cursor: pointer;
  gap: var(--numbers-1);
  text-decoration: none;
}

.entry:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-1) * -1);
}

.entry.planned {
  border-left: 3px solid var(--color-brand);
}

.entry.actual {
  border-left: 3px solid var(--content-secondary);
}

.entry.matched {
  border-left: 3px solid var(--content-positive);
}

.head {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-4);
}

.status-icon {
  flex-shrink: 0;
  font-size: var(--text-size-caption);
}

.status-icon.done {
  color: var(--content-positive);
}

.status-icon.upcoming {
  color: var(--content-secondary);
}

.title {
  overflow: hidden;
  flex: 1;
  font-size: var(--text-size-table-heading);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-chip);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stats {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  color: var(--content-secondary);
  font-size: var(--text-size-micro-lg);
  gap: var(--numbers-6);
  line-height: var(--line-height-chip);
}

.stat {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-1);
}

.stat i {
  flex-shrink: 0;
}

.value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.remove {
  flex-shrink: 0;
  border: none;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
}
</style>
