<script setup lang="ts">
import { computed } from "vue";
import { useBreadcrumb } from "../composables/useBreadcrumb";
import type { Athlete } from "../lib/api";
import type { UserSummary, ViewMode } from "../lib/auth";
import AthleteBreadcrumb from "./AthleteBreadcrumb.vue";
import BreadcrumbSelect from "./BreadcrumbSelect.vue";
import UserMenu from "./UserMenu.vue";

const props = defineProps<{
  user: UserSummary | null;
  viewMode: "coach" | "athlete";
  athletes: Athlete[] | null;
  athletesLoading: boolean;
  athletesError: string | null;
}>();

const emit = defineEmits<{
  logout: [];
  "sign-in": [];
  "view-mode": [ViewMode];
  "open-athletes": [];
}>();

const { crumb } = useBreadcrumb();

const showAthleteBreadcrumb = computed(
  () => props.viewMode === "coach" && !(crumb.value && !crumb.value.athlete)
);
</script>

<template>
  <header class="navbar">
    <div class="navbar-container">
      <div class="navbar-trail">
        <RouterLink to="/" class="brand-link" aria-label="#TRAINHARD home">
          <span class="brand-name"> <span class="hash">#</span>TRAINHARD </span>
          <span class="brand-short" aria-hidden="true"><span class="hash">#</span>TH</span>
        </RouterLink>

        <i
          v-if="showAthleteBreadcrumb || crumb"
          class="trail-separator fa-solid fa-chevron-right"
          aria-hidden="true"
        />

        <AthleteBreadcrumb
          v-if="showAthleteBreadcrumb"
          :athlete="crumb?.athlete"
          :current="crumb?.athlete ? crumb.current : undefined"
          :tab="crumb?.tab"
          :block="crumb?.block"
          :entry="crumb?.entry"
          :athletes="athletes"
          :loading="athletesLoading"
          :error="athletesError"
          @open="emit('open-athletes')"
        />

        <nav v-else-if="crumb" class="breadcrumb-nav" aria-label="Breadcrumb">
          <RouterLink v-if="crumb.parent" :to="crumb.parent.to" class="breadcrumb-back">
            ← {{ crumb.parent.label }}
          </RouterLink>
          <span v-if="crumb.parent && crumb.current" class="breadcrumb-sep">/</span>
          <span v-if="crumb.current" class="breadcrumb-current">{{ crumb.current }}</span>
          <template v-if="crumb.tab">
            <span class="breadcrumb-sep" aria-hidden="true">/</span>
            <BreadcrumbSelect :select="crumb.tab" label="Section" />
          </template>
          <template v-if="crumb.block">
            <span class="breadcrumb-sep block-separator" aria-hidden="true">/</span>
            <BreadcrumbSelect class="breadcrumb-block" :select="crumb.block" label="Subsection" />
          </template>
          <template v-if="crumb.entry">
            <span class="breadcrumb-sep block-separator" aria-hidden="true">/</span>
            <BreadcrumbSelect class="breadcrumb-block" :select="crumb.entry" label="Detail" />
          </template>
        </nav>
      </div>

      <nav class="navbar-nav" aria-label="Account and help">
        <a href="/help" class="help-button" title="Help" aria-label="Help">
          <i class="fa-solid fa-circle-question" aria-hidden="true" />
        </a>
        <UserMenu
          :user="user"
          :view-mode="viewMode"
          @logout="emit('logout')"
          @sign-in="emit('sign-in')"
          @view-mode="emit('view-mode', $event)"
        />
      </nav>
    </div>
  </header>
</template>

<style scoped>
.navbar {
  position: sticky;
  z-index: 1001;
  top: 0;
  right: 0;
  left: 0;
  width: 100%;
  height: var(--navbar-height);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  background: var(--background-primary);
}

.navbar-container {
  display: flex;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--page-padding);
  gap: var(--numbers-16);
}

/* The wordmark is the first crumb: it shares the trail's separator rhythm
 * instead of sitting in its own block. */
.navbar-trail {
  display: inline-flex;
  overflow: hidden;
  min-width: 0;
  max-width: 100%;
  flex-shrink: 1;
  align-items: center;
  gap: var(--numbers-6);
}

.trail-separator {
  flex-shrink: 0;
  color: var(--content-muted);
  font-size: var(--text-size-tiny);
}

.brand-link {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  text-decoration: none;
}

.brand-link:hover {
  text-decoration: none;
}

.brand-name {
  display: inline-flex;
  align-items: flex-start;
  color: var(--content-brand);
  font-family: var(--font-family-display);
  font-size: var(--text-size-brand);
  letter-spacing: var(--tracking-brand);
  line-height: var(--line-height-none);
  text-transform: uppercase;
}

.hash {
  margin-right: 0.04em;
}

.brand-short {
  display: none;
  align-items: flex-start;
  color: var(--content-brand);
  font-family: var(--font-family-display);
  font-size: var(--text-size-base);
  letter-spacing: var(--tracking-brand);
  line-height: var(--line-height-none);
  text-transform: uppercase;
}

.breadcrumb-nav {
  display: inline-flex;
  min-width: 0;
  max-width: 100%;
  align-items: center;
  font-size: var(--text-size-nav);
  gap: var(--numbers-6);
}

.breadcrumb-back {
  flex-shrink: 0;
  color: var(--content-secondary);
  text-decoration: none;
  white-space: nowrap;
}

.breadcrumb-back:hover {
  color: var(--content-brand);
  text-decoration: none;
}

.breadcrumb-sep {
  flex-shrink: 0;
  color: var(--content-muted);
}

.breadcrumb-current {
  overflow: hidden;
  min-width: 0;
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.navbar-nav {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: var(--numbers-10);
}

.help-button {
  display: flex;
  width: var(--numbers-40);
  height: var(--numbers-40);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  font-size: var(--text-size-section-title);
  text-decoration: none;
  transition: all 0.15s ease;
}

.help-button:hover {
  border-color: var(--border-secondary);
  background: var(--background-hover);
  color: var(--content-brand);
  text-decoration: none;
}

@media (width <= 800px) {
  .brand-name {
    font-size: var(--text-size-nav-mobile);
  }

  .breadcrumb-nav {
    font-size: var(--text-size-compact);
  }

  .breadcrumb-block,
  .block-separator {
    display: none;
  }
}

@media (width <= 640px) {
  .navbar-container {
    gap: var(--numbers-6);
  }

  .navbar-nav {
    gap: var(--numbers-4);
  }

  .brand-name {
    display: none;
  }

  .brand-short {
    display: inline-flex;
  }

  .help-button {
    width: var(--numbers-32);
    height: var(--numbers-32);
    font-size: var(--text-size-base);
  }
}
</style>
