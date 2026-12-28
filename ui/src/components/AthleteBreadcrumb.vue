<script setup lang="ts">
import { computed } from "vue";
import type {
  BreadcrumbAthlete,
  BreadcrumbSelect as BreadcrumbSelectModel,
} from "../composables/useBreadcrumb";
import type { Athlete } from "../lib/api";
import BreadcrumbSelect from "./BreadcrumbSelect.vue";
import DropdownMenu from "./DropdownMenu.vue";

const props = defineProps<{
  athlete?: BreadcrumbAthlete;
  current?: string;
  tab?: BreadcrumbSelectModel;
  block?: BreadcrumbSelectModel;
  entry?: BreadcrumbSelectModel;
  athletes: Athlete[] | null;
  loading: boolean;
  error: string | null;
}>();

const emit = defineEmits<{
  open: [];
}>();

const sortedAthletes = computed(() => {
  const list = props.athletes ?? [];
  return [...list].sort((a, b) => {
    const lastName = (a.last_name ?? "").localeCompare(b.last_name ?? "");
    if (lastName !== 0) return lastName;
    const firstName = (a.first_name ?? "").localeCompare(b.first_name ?? "");
    if (firstName !== 0) return firstName;
    return a.athlete_id.localeCompare(b.athlete_id);
  });
});

function fullName(athlete: Athlete): string {
  const parts = [athlete.first_name, athlete.last_name].filter(Boolean);
  if (parts.length) return parts.join(" ");
  return athlete.email ?? `Athlete ${athlete.athlete_id.slice(0, 8)}`;
}
</script>

<template>
  <nav class="athlete-breadcrumb" aria-label="Athlete breadcrumb">
    <RouterLink to="/athletes" class="breadcrumb-link">
      <i class="fa-solid fa-users" aria-hidden="true" />
      <span>Athletes</span>
    </RouterLink>

    <template v-if="athlete">
      <i class="breadcrumb-separator fa-solid fa-chevron-right" aria-hidden="true" />

      <DropdownMenu align="right" :max-visible-items="5" @open="emit('open')">
        <template #trigger="{ open, toggle, triggerAttrs }">
          <button
            v-bind="triggerAttrs"
            type="button"
            class="athlete-trigger"
            :class="{ open }"
            :title="athlete.label"
            @click="toggle"
          >
            <span>{{ athlete.label }}</span>
            <i class="fa-solid fa-chevron-down" aria-hidden="true" />
          </button>
        </template>

        <template #default="{ close }">
          <p v-if="loading" class="menu-state">Loading…</p>
          <p v-else-if="error" class="menu-state error">{{ error }}</p>
          <p v-else-if="sortedAthletes.length === 0" class="menu-state">No athletes synced yet.</p>

          <template v-else>
            <RouterLink
              v-for="option in sortedAthletes"
              :key="option.athlete_id"
              :to="`/athletes/${option.athlete_id}`"
              class="athlete-option"
              :class="{ selected: option.athlete_id === athlete.athleteId }"
              role="menuitem"
              @click="close()"
            >
              <span class="athlete-name">{{ fullName(option) }}</span>
            </RouterLink>
          </template>
        </template>
      </DropdownMenu>
    </template>

    <template v-if="current">
      <i
        class="breadcrumb-separator block-separator fa-solid fa-chevron-right"
        aria-hidden="true"
      />
      <span class="breadcrumb-current" :title="current">{{ current }}</span>
    </template>

    <template v-if="tab">
      <i
        class="breadcrumb-separator block-separator fa-solid fa-chevron-right"
        aria-hidden="true"
      />
      <BreadcrumbSelect class="breadcrumb-block" :select="tab" label="Section" />
    </template>

    <template v-if="block">
      <i
        class="breadcrumb-separator block-separator fa-solid fa-chevron-right"
        aria-hidden="true"
      />
      <BreadcrumbSelect class="breadcrumb-block" :select="block" label="Subsection" />
    </template>

    <template v-if="entry">
      <i
        class="breadcrumb-separator block-separator fa-solid fa-chevron-right"
        aria-hidden="true"
      />
      <BreadcrumbSelect class="breadcrumb-block" :select="entry" label="Detail" />
    </template>
  </nav>
</template>

<style scoped>
.athlete-breadcrumb {
  display: inline-flex;
  min-width: 0;
  max-width: 100%;
  align-items: center;
  font-size: var(--text-size-nav);
  gap: var(--numbers-6);
}

.breadcrumb-link,
.athlete-trigger {
  display: inline-flex;
  align-items: center;
  border-radius: var(--radius-sm);
  color: var(--content-secondary);
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-6);
  text-decoration: none;
  white-space: nowrap;
}

.breadcrumb-link {
  padding: var(--numbers-6) var(--numbers-8);
}

.athlete-trigger {
  min-width: 0;
  max-width: 100%;
  padding: var(--numbers-6) var(--numbers-8);
  border: 0;
  background: transparent;
  cursor: pointer;
  font: inherit;
  font-weight: var(--font-weight-semibold);
}

.breadcrumb-link:hover,
.athlete-trigger:hover,
.athlete-trigger.open {
  background: var(--background-hover);
  color: var(--content-brand);
  text-decoration: none;
}

.athlete-trigger span,
.breadcrumb-current {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.athlete-trigger i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  transition: transform 0.15s ease;
}

.athlete-trigger.open i {
  transform: rotate(180deg);
}

.breadcrumb-separator {
  flex-shrink: 0;
  color: var(--content-muted);
  font-size: var(--text-size-tiny);
}

.breadcrumb-current {
  color: var(--content-tertiary);
}

.athlete-option {
  display: flex;
  max-width: calc(100vw - var(--numbers-48));
  min-height: var(--numbers-44);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-11);
  border-radius: var(--radius-sm);
  color: var(--content-secondary);
  text-decoration: none;
  white-space: nowrap;
}

.athlete-option:hover {
  background: var(--background-hover);
  color: var(--content-brand);
  text-decoration: none;
}

.athlete-option.selected {
  color: var(--content-brand);
  font-weight: var(--font-weight-semibold);
}

.athlete-name {
  overflow: hidden;
  text-overflow: ellipsis;
}

.menu-state {
  padding: var(--numbers-12);
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.menu-state.error {
  color: var(--content-negative);
}

@media (width <= 800px) {
  .athlete-breadcrumb {
    font-size: var(--text-size-compact);
    gap: var(--numbers-4);
  }

  .breadcrumb-link,
  .athlete-trigger {
    padding: var(--numbers-6);
  }

  .breadcrumb-link span {
    display: none;
  }

  .breadcrumb-current,
  .breadcrumb-block,
  .block-separator {
    display: none;
  }
}
</style>
