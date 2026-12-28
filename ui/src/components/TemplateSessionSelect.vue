<script setup lang="ts">
import { computed } from "vue";
import type { WorkoutTemplate } from "../lib/api";
import {
  compareCatalogTemplates,
  TEMPLATE_GROUPS,
  templateGroupColor,
} from "../lib/templateGroups";
import DropdownMenu from "./DropdownMenu.vue";
import WorkoutBlockLayoutProfile from "./WorkoutBlockLayoutProfile.vue";

const props = withDefaults(
  defineProps<{
    templates: WorkoutTemplate[];
    selectedId: string | null;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    clearDisabled?: boolean;
    /** What each option shows below its name. Estimated duration / TSS / IF only
     * mean something while planning; a recorded ride has its own numbers, so
     * there the shape of the session is the useful hint. */
    optionDetail?: "estimates" | "profile";
  }>(),
  { clearDisabled: undefined, optionDetail: "estimates" }
);
const emit = defineEmits<{ "update:selectedId": [value: string | null]; clear: [] }>();

const grouped = computed(() =>
  TEMPLATE_GROUPS.map((group) => ({
    ...group,
    templates: props.templates
      .filter((template) => template.group === group.value)
      .sort(compareCatalogTemplates),
  })).filter((group) => group.templates.length > 0)
);

const selected = computed(
  () => props.templates.find((template) => template.template_id === props.selectedId) ?? null
);

const clearDisabled = computed(() => props.clearDisabled ?? props.selectedId == null);

function groupSelection(group: WorkoutTemplate["group"]): string | null {
  return selected.value?.group === group ? selected.value.name : null;
}

function select(templateId: string) {
  emit("update:selectedId", templateId);
}

function clear() {
  emit("update:selectedId", null);
  emit("clear");
}
</script>

<template>
  <div class="picker-list">
    <DropdownMenu v-for="group in grouped" :key="group.value">
      <template #trigger="{ open, toggle, triggerAttrs }">
        <button
          v-bind="triggerAttrs"
          type="button"
          class="group-trigger"
          :class="{ open, active: groupSelection(group.value) !== null }"
          :style="{ borderLeftColor: templateGroupColor(group.value) ?? undefined }"
          :aria-label="group.label"
          @click="toggle"
        >
          <span>{{ groupSelection(group.value) ?? group.label }}</span>
          <i class="fa-solid fa-chevron-down" aria-hidden="true" />
        </button>
      </template>
      <template #default="{ close: closeMenu }">
        <button
          v-for="template in group.templates"
          :key="template.template_id"
          type="button"
          class="template"
          role="menuitem"
          :class="{ active: selectedId === template.template_id }"
          @click="
            () => {
              closeMenu();
              select(template.template_id);
            }
          "
        >
          <strong>{{ template.name }}</strong>
          <WorkoutBlockLayoutProfile
            v-if="optionDetail === 'profile'"
            class="option-profile"
            :block-layout="template.block_layout"
            :group="template.group"
            :ftp-watts="ftpWatts"
            :map-watts="mapWatts"
            :per-kg="perKg"
            :weight-kg="weightKg"
          />
          <span v-else>
            {{ Math.round((template.default_duration_s ?? 0) / 60) }} min ·
            {{ Math.round(template.tss) }} TSS · {{ template.intensity_factor.toFixed(2) }} IF
          </span>
        </button>
      </template>
    </DropdownMenu>
    <button
      type="button"
      class="clear"
      data-testid="clear-template"
      :disabled="clearDisabled"
      @click="clear"
    >
      Clear
    </button>
  </div>
</template>

<style scoped>
.picker-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-8);
}

.group-trigger {
  display: inline-flex;
  max-width: 16rem;
  align-items: center;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  border-left-width: var(--stroke-width-lg);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  gap: var(--numbers-8);
}

.group-trigger.active {
  border-color: var(--border-brand);
  background: var(--background-brand-muted);
  color: var(--content-primary);
}

.group-trigger span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-trigger i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  transition: transform 0.15s ease;
}

.group-trigger.open i {
  transform: rotate(180deg);
}

.clear {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
}

.clear:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.clear:hover:not(:disabled) {
  border-color: var(--border-brand);
  color: var(--content-primary);
}

.template {
  display: grid;
  width: 100%;
  padding: var(--numbers-8) var(--numbers-11);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-2);
  text-align: left;
  white-space: nowrap;
}

.template span {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.option-profile {
  width: var(--numbers-128);
  margin-top: var(--numbers-2);
}

.template:hover,
.template.active {
  background: var(--background-hover);
  color: var(--content-brand);
}
</style>
