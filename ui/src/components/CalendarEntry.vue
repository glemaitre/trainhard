<script setup lang="ts">
import { fmtDuration, fmtNumber } from "../lib/format";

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
} = defineProps<{
  kind: "planned" | "matched" | "actual";
  label: string;
  /** Metres; planned estimate or recorded distance. */
  distanceM?: number | null;
  /** Hours; planned estimate or recorded time. */
  durationH?: number | null;
  /** Estimated TSS on a plan, reported TSS on a ride. */
  tss?: number | null;
}>();

const emit = defineEmits<{ open: []; remove: [] }>();
</script>

<template>
  <div
    class="entry"
    :class="kind"
    role="button"
    tabindex="0"
    @click.stop="emit('open')"
    @keydown.enter.stop="emit('open')"
    @keydown.space.prevent.stop="emit('open')"
  >
    <div class="head">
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
      <span class="stat" :title="`TSS ${fmtNumber(tss)}`">
        <i class="fa-solid fa-bolt" aria-hidden="true" />
        <span class="value">{{ fmtNumber(tss) }}</span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.entry {
  display: flex;
  min-width: 0;
  flex-direction: column;
  padding: 0.2rem 0.3rem;
  border-radius: 3px;
  background: var(--background-tertiary);
  color: var(--content-primary);
  cursor: pointer;
  gap: 0.12rem;
  text-decoration: none;
}

.entry:focus-visible {
  outline: 2px solid var(--border-focus);
  outline-offset: -2px;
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
  gap: 0.25rem;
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
  gap: 0.35rem;
  line-height: var(--line-height-chip);
}

.stat {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  gap: 0.18rem;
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
