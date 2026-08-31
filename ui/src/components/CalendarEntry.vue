<script setup lang="ts">
import { computed } from "vue";
import type { TemplateGroup } from "../lib/api";
import { fmtDuration, fmtNumber } from "../lib/format";
import { templateGroupColor } from "../lib/templateGroups";
import DropdownMenu from "./DropdownMenu.vue";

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

const emit = defineEmits<{ open: []; remove: []; duplicate: [] }>();

const entryStyle = computed(() => {
  const color = templateGroupColor(group);
  return color ? { borderLeftColor: color } : undefined;
});

/** Colour belongs to the group, so the icon alone says planned or done. */
const status = computed(() =>
  kind === "planned"
    ? { icon: "fa-calendar-day", label: "Planned, not ridden yet" }
    : { icon: "fa-circle-check", label: kind === "matched" ? "Completed as planned" : "Completed" }
);

const removeLabel = computed(() =>
  kind === "planned"
    ? "Remove planned workout"
    : kind === "matched"
      ? "Unlink planned workout"
      : "Remove completed workout"
);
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
        class="fa-solid status-icon"
        :class="status.icon"
        :title="status.label"
        :aria-label="status.label"
      />
      <span class="title">{{ label }}</span>
      <DropdownMenu align="right" :scrollable="false" @click.stop>
        <template #trigger="{ open, toggle, triggerAttrs }">
          <button
            v-bind="triggerAttrs"
            type="button"
            class="menu-trigger"
            :class="{ open }"
            aria-label="More actions"
            @click="toggle"
          >
            <i class="fa-solid fa-ellipsis-vertical" aria-hidden="true" />
          </button>
        </template>
        <template #default="{ close }">
          <button
            type="button"
            class="menu-item"
            role="menuitem"
            @click="
              close();
              emit('duplicate');
            "
          >
            <i class="fa-solid fa-clone" aria-hidden="true" />
            Duplicate
          </button>
          <button
            type="button"
            class="menu-item"
            role="menuitem"
            :aria-label="removeLabel"
            @click="
              close();
              emit('remove');
            "
          >
            <i class="fa-solid fa-xmark" aria-hidden="true" />
            {{ removeLabel }}
          </button>
        </template>
      </DropdownMenu>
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
  border-left: 3px solid var(--color-brand);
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

.head {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-4);
}

.status-icon {
  flex-shrink: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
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

.head :deep(.dropdown-menu) {
  flex-shrink: 0;
}

.menu-trigger {
  flex-shrink: 0;
  padding: var(--numbers-2) var(--numbers-6);
  border: none;
  border-radius: var(--numbers-1);
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  line-height: var(--line-height-chip);
}

.menu-trigger.open,
.menu-trigger:hover {
  background: var(--background-hover);
  color: var(--content-primary);
}

.menu-item {
  display: flex;
  width: 100%;
  min-height: var(--numbers-32);
  align-items: center;
  padding: var(--numbers-6) var(--numbers-10);
  border: none;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  gap: var(--numbers-8);
  text-align: left;
  white-space: nowrap;
}

.menu-item:hover {
  background: var(--background-hover);
  color: var(--color-brand);
}
</style>
