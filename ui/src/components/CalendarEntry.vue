<script setup lang="ts">
import { computed } from "vue";
import type { TemplateGroup } from "../lib/api";
import { fmtDuration, fmtNumber } from "../lib/format";
import { templateGroupColor } from "../lib/templateGroups";
import DropdownMenu from "./DropdownMenu.vue";
import FloatingTooltip from "./FloatingTooltip.vue";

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
  group?: TemplateGroup | null;
}>();

const emit = defineEmits<{ open: []; remove: []; duplicate: [] }>();

function onCardClick(e: MouseEvent) {
  if ((e.target as HTMLElement | null)?.closest('button, a, [role="menu"]')) return;
  emit("open");
}

const entryColor = computed(() => templateGroupColor(group));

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
  <div class="entry" :class="kind" @click.stop="onCardClick">
    <div class="head">
      <span
        v-if="entryColor"
        class="group-dot"
        :style="{ background: entryColor }"
        aria-hidden="true"
      />
      <i
        class="fa-solid status-icon"
        :class="status.icon"
        :title="status.label"
        role="img"
        :aria-label="status.label"
      />
      <FloatingTooltip :text="label" placement="top" class="title-tooltip">
        <template #default="{ tooltipId, isVisible }">
          <button
            type="button"
            class="title"
            :aria-describedby="isVisible ? tooltipId : undefined"
            @click.stop="emit('open')"
          >
            {{ label }}
          </button>
        </template>
      </FloatingTooltip>
      <span class="menu-wrap" @click.stop>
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
      </span>
    </div>
    <div class="stats">
      <span v-if="distanceM != null" class="stat" :title="`Distance ${fmtKmValue(distanceM)} km`">
        <i class="fa-solid fa-route" aria-hidden="true" />
        <span class="value">{{ fmtKmValue(distanceM) }}</span>
      </span>
      <span class="stat" :title="`Duration ${fmtDuration(durationH)}`">
        <i class="fa-solid fa-clock" aria-hidden="true" />
        <span class="value">{{ fmtDuration(durationH) }}</span>
      </span>
      <span class="stat" :title="`TSS ${fmtNumber(tss)}`">
        <i class="fa-solid fa-bolt" aria-hidden="true" />
        <span class="sr-only">TSS </span>
        <span class="value">{{ fmtNumber(tss) }}</span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.entry {
  position: relative;
  display: flex;
  min-width: 0;
  max-width: 100%;
  flex-direction: column;
  padding: var(--numbers-4) var(--numbers-2);
  border: var(--stroke-width-md) solid var(--border-brand-subtle);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-primary);
  cursor: pointer;
  gap: var(--numbers-2);
  text-decoration: none;
}

.entry:focus-visible {
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-2) * -1);
}

.head {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-2);
}

.group-dot {
  width: var(--numbers-6);
  height: var(--numbers-6);
  flex-shrink: 0;
  border-radius: var(--radius-sm);
}

.status-icon {
  flex-shrink: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.title-tooltip {
  min-width: 0;
  flex: 1;
}

.title::after {
  position: absolute;
  content: "";
  inset: 0;
}

.title {
  display: -webkit-box;
  overflow: hidden;
  min-width: 0;
  padding: 0;
  border: 0;
  background: transparent;
  -webkit-box-orient: vertical;
  color: inherit;
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-table-heading);
  font-weight: var(--font-weight-semibold);
  -webkit-line-clamp: 2;
  line-height: var(--line-height-chip);
  text-align: left;
  text-overflow: ellipsis;
}

.stats {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  color: var(--content-secondary);
  font-size: var(--text-size-micro-lg);
  gap: var(--numbers-4);
  line-height: var(--line-height-chip);
}

.stat {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-2);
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
  position: relative;
  z-index: 1;
  flex-shrink: 0;
}

.menu-trigger {
  display: inline-flex;
  min-width: var(--numbers-24);
  min-height: var(--numbers-24);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  border-radius: var(--numbers-2);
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
  color: var(--content-brand);
}

@media (pointer: coarse), (width <= 800px) {
  .menu-trigger {
    min-width: var(--numbers-36);
    min-height: var(--numbers-36);
  }
}
</style>
