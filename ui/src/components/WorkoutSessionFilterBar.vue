<script setup lang="ts">
import type { TemplateGroup } from "../lib/api";
import { TEMPLATE_GROUPS } from "../lib/templateGroups";
import {
  createWorkoutSessionFilter,
  type WorkoutSessionFilter,
  type WorkoutSessionFilterId,
} from "../lib/workoutSessionFilters";
import DropdownMenu from "./DropdownMenu.vue";
import DurationInput from "./DurationInput.vue";
import NumericInput from "./NumericInput.vue";

const filters = defineModel<WorkoutSessionFilter[]>({ default: () => [] });

const FILTER_OPTIONS: {
  id: WorkoutSessionFilterId;
  label: string;
  icon: string;
}[] = [
  { id: "group", label: "Group", icon: "fa-solid fa-layer-group" },
  { id: "duration", label: "Duration", icon: "fa-solid fa-clock" },
  { id: "tss", label: "TSS", icon: "fa-solid fa-bolt" },
  { id: "if", label: "IF", icon: "fa-solid fa-gauge-high" },
];

function optionFor(id: WorkoutSessionFilterId) {
  return FILTER_OPTIONS.find((option) => option.id === id)!;
}

function isAdded(id: WorkoutSessionFilterId): boolean {
  return filters.value.some((filter) => filter.id === id);
}

function addFilter(id: WorkoutSessionFilterId) {
  if (!isAdded(id)) filters.value = [...filters.value, createWorkoutSessionFilter(id)];
}

function replaceFilter(next: WorkoutSessionFilter) {
  filters.value = filters.value.map((filter) => (filter.id === next.id ? next : filter));
}

function removeFilter(id: WorkoutSessionFilterId) {
  filters.value = filters.value.filter((filter) => filter.id !== id);
}

function toggleGroup(filter: Extract<WorkoutSessionFilter, { id: "group" }>, group: TemplateGroup) {
  const selected = filter.selected.includes(group)
    ? filter.selected.filter((value) => value !== group)
    : [...filter.selected, group];
  replaceFilter({ ...filter, selected });
}

function groupSelectionLabel(filter: Extract<WorkoutSessionFilter, { id: "group" }>): string {
  if (filter.selected.length === 0) return "Select groups";
  if (filter.selected.length === 1) {
    return (
      TEMPLATE_GROUPS.find((group) => group.value === filter.selected[0])?.label ?? "1 selected"
    );
  }
  return `${filter.selected.length} selected`;
}

function updateBound(
  id: Exclude<WorkoutSessionFilterId, "group">,
  bound: "min" | "max",
  value: number | null
) {
  const filter = filters.value.find(
    (candidate): candidate is Extract<WorkoutSessionFilter, { id: typeof id }> =>
      candidate.id === id
  );
  if (filter) replaceFilter({ ...filter, [bound]: value });
}
</script>

<template>
  <div class="workout-session-filter-bar">
    <span v-if="filters.length > 0" class="applied-label">Filters applied</span>
    <div v-if="filters.length > 0" class="filters-scroll">
      <div class="filters-row">
        <section
          v-for="filter in filters"
          :key="filter.id"
          class="filter"
          :aria-label="`${optionFor(filter.id).label} filter`"
          :data-filter-id="filter.id"
        >
          <i :class="optionFor(filter.id).icon" aria-hidden="true" />
          <span class="filter-label">{{ optionFor(filter.id).label }}</span>

          <DropdownMenu v-if="filter.id === 'group'" :scrollable="false">
            <template #trigger="{ open, toggle, triggerAttrs }">
              <button
                v-bind="triggerAttrs"
                type="button"
                class="group-trigger"
                :class="{ open }"
                @click="toggle"
              >
                <span>{{ groupSelectionLabel(filter) }}</span>
                <i class="fa-solid fa-chevron-down" aria-hidden="true" />
              </button>
            </template>
            <button
              v-for="group in TEMPLATE_GROUPS"
              :key="group.value"
              type="button"
              class="menu-option"
              role="menuitemcheckbox"
              :aria-checked="filter.selected.includes(group.value)"
              @click="toggleGroup(filter, group.value)"
            >
              <span>{{ group.label }}</span>
              <i
                v-if="filter.selected.includes(group.value)"
                class="fa-solid fa-check"
                aria-hidden="true"
              />
            </button>
          </DropdownMenu>

          <div v-else-if="filter.id === 'duration'" class="range duration-range">
            <span>Min</span>
            <DurationInput
              :model-value="filter.min"
              aria-label="Minimum duration"
              @update:model-value="updateBound('duration', 'min', $event)"
            />
            <span>Max</span>
            <DurationInput
              :model-value="filter.max"
              aria-label="Maximum duration"
              @update:model-value="updateBound('duration', 'max', $event)"
            />
          </div>

          <div v-else class="range">
            <NumericInput
              :model-value="filter.min"
              :integer="filter.id === 'tss'"
              :min="0"
              :aria-label="`Minimum ${optionFor(filter.id).label}`"
              placeholder="Min"
              size="4"
              @update:model-value="updateBound(filter.id, 'min', $event)"
            />
            <NumericInput
              :model-value="filter.max"
              :integer="filter.id === 'tss'"
              :min="0"
              :aria-label="`Maximum ${optionFor(filter.id).label}`"
              placeholder="Max"
              size="4"
              @update:model-value="updateBound(filter.id, 'max', $event)"
            />
          </div>

          <button
            type="button"
            class="remove-filter"
            :aria-label="`Remove ${optionFor(filter.id).label} filter`"
            :title="`Remove ${optionFor(filter.id).label} filter`"
            @click="removeFilter(filter.id)"
          >
            <i class="fa-solid fa-xmark" aria-hidden="true" />
          </button>
        </section>
      </div>
    </div>

    <DropdownMenu class="add-filter" :scrollable="false">
      <template #trigger="{ open, toggle, triggerAttrs }">
        <button
          v-bind="triggerAttrs"
          type="button"
          class="add-filter-trigger"
          :class="{ bare: filters.length > 0, open }"
          :aria-label="filters.length > 0 ? 'Add filter' : undefined"
          :title="filters.length > 0 ? 'Add filter' : undefined"
          @click="toggle"
        >
          <i
            :class="filters.length > 0 ? 'fa-solid fa-plus' : 'fa-solid fa-filter'"
            aria-hidden="true"
          />
          <span v-if="filters.length === 0">Filters</span>
        </button>
      </template>
      <template #default="{ close }">
        <button
          v-for="option in FILTER_OPTIONS"
          :key="option.id"
          type="button"
          class="menu-option"
          :disabled="isAdded(option.id)"
          role="menuitem"
          @click="
            () => {
              addFilter(option.id);
              close();
            }
          "
        >
          <i :class="option.icon" aria-hidden="true" />
          <span>{{ option.label }}</span>
          <i v-if="isAdded(option.id)" class="fa-solid fa-check" aria-hidden="true" />
        </button>
      </template>
    </DropdownMenu>
  </div>
</template>

<style scoped>
.workout-session-filter-bar {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-12);

  .applied-label {
    flex-shrink: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
    white-space: nowrap;
  }

  .filters-scroll {
    min-width: 0;
    flex: 1 1 auto;
    overflow-x: auto;
    scrollbar-color: var(--scrollbar-thumb) transparent;
    scrollbar-width: thin;
  }

  .filters-row {
    display: flex;
    width: max-content;
    align-items: stretch;
    gap: var(--numbers-12);
  }

  .filter {
    display: flex;
    min-height: var(--numbers-40);
    flex-shrink: 0;
    align-items: center;
    padding: var(--numbers-6) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-tertiary);
    gap: var(--numbers-8);
  }

  .filter-label {
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
    white-space: nowrap;
  }

  .group-trigger,
  .add-filter-trigger,
  .remove-filter {
    display: inline-flex;
    align-items: center;
    border: 0;
    background: transparent;
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
  }

  .group-trigger {
    padding: var(--numbers-4) var(--numbers-6);
    gap: var(--numbers-6);
    white-space: nowrap;
  }

  .group-trigger:hover,
  .group-trigger.open {
    color: var(--content-brand);
  }

  .group-trigger i {
    font-size: var(--text-size-tiny);
  }

  .range {
    display: flex;
    align-items: center;
    gap: var(--numbers-6);
  }

  .range :deep(input) {
    width: 4.5rem;
    padding: var(--input-padding-y) var(--input-padding-x);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
  }

  .duration-range > span {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .duration-range :deep(.duration-input) {
    font-size: var(--text-size-control);
  }

  .remove-filter {
    width: var(--numbers-24);
    height: var(--numbers-24);
    justify-content: center;
    padding: 0;
  }

  .remove-filter:hover {
    color: var(--content-primary);
  }

  .add-filter {
    flex-shrink: 0;
  }

  .add-filter-trigger {
    min-height: var(--numbers-36);
    padding: var(--numbers-8) var(--numbers-10);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    gap: var(--numbers-8);
  }

  .add-filter-trigger:hover,
  .add-filter-trigger.open {
    color: var(--content-brand);
  }

  .add-filter-trigger.bare {
    width: var(--numbers-32);
    height: var(--numbers-32);
    min-height: 0;
    justify-content: center;
    padding: 0;
    border: 0;
    background: transparent;
  }

  .menu-option {
    display: flex;
    width: 100%;
    min-height: var(--numbers-40);
    align-items: center;
    padding: var(--numbers-8) var(--numbers-12);
    border: 0;
    background: transparent;
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    gap: var(--numbers-8);
    text-align: left;
    white-space: nowrap;
  }

  .menu-option:disabled {
    cursor: default;
    opacity: 0.65;
  }

  .menu-option:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--content-primary);
  }

  .menu-option > .fa-check {
    margin-left: auto;
  }
}
</style>
