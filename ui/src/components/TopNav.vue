<script setup lang="ts">
import { computed } from 'vue'
import { useBreadcrumb } from '../composables/useBreadcrumb'
import type { Athlete } from '../lib/api'
import type { UserSummary, ViewMode } from '../lib/auth'
import AthleteBreadcrumb from './AthleteBreadcrumb.vue'
import BreadcrumbSelect from './BreadcrumbSelect.vue'
import UserMenu from './UserMenu.vue'

const props = defineProps<{
  user: UserSummary | null
  viewMode: 'coach' | 'athlete'
  athletes: Athlete[] | null
  athletesLoading: boolean
  athletesError: string | null
}>()

const emit = defineEmits<{
  logout: []
  'view-mode': [ViewMode]
  'open-athletes': []
}>()

const { crumb } = useBreadcrumb()

const showAthleteBreadcrumb = computed(() => props.viewMode === 'coach')
</script>

<template>
  <header class="navbar">
    <div class="navbar-container">
      <div class="navbar-brand">
        <RouterLink to="/" class="brand-link" aria-label="#TRAINHARD home">
          <span class="brand-name">
            <span class="hash">#</span>TRAINHARD
          </span>
        </RouterLink>

        <AthleteBreadcrumb
          v-if="showAthleteBreadcrumb"
          :athlete="crumb?.athlete"
          :current="crumb?.athlete ? crumb.current : undefined"
          :tab="crumb?.tab"
          :block="crumb?.block"
          :athletes="athletes"
          :loading="athletesLoading"
          :error="athletesError"
          @open="emit('open-athletes')"
        />

        <nav
          v-else-if="crumb"
          class="breadcrumb-nav"
          aria-label="Breadcrumb"
        >
          <RouterLink
            v-if="crumb.parent"
            :to="crumb.parent.to"
            class="breadcrumb-back"
          >
            ← {{ crumb.parent.label }}
          </RouterLink>
          <span v-if="crumb.parent && crumb.current" class="breadcrumb-sep">/</span>
          <span v-if="crumb.current" class="breadcrumb-current">{{ crumb.current }}</span>
          <template v-if="crumb.tab">
            <span class="breadcrumb-sep">/</span>
            <BreadcrumbSelect :select="crumb.tab" label="Section" />
          </template>
          <template v-if="crumb.block">
            <span class="breadcrumb-sep block-separator">/</span>
            <BreadcrumbSelect
              class="breadcrumb-block"
              :select="crumb.block"
              label="Subsection"
            />
          </template>
        </nav>
      </div>

      <nav class="navbar-nav">
        <a href="/help" class="help-button" title="Help" aria-label="Help">
          <i class="fa-solid fa-circle-question" aria-hidden="true" />
        </a>
        <UserMenu
          :user="user"
          :view-mode="viewMode"
          @logout="emit('logout')"
          @view-mode="emit('view-mode', $event)"
        />
      </nav>
    </div>
  </header>
</template>

<style scoped>
.navbar {
  position: sticky;
  top: 0;
  left: 0;
  right: 0;
  width: 100%;
  z-index: 1001;
  background: var(--background-primary);
  border-bottom: 1px solid var(--border-primary);
  box-shadow: var(--shadow-medium);
  min-height: var(--navbar-height);
}

.navbar-container {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  max-width: 1400px;
  margin: 0 auto;
  padding: 0.75rem 1.5rem;
  min-height: var(--navbar-height);
  box-sizing: border-box;
  gap: 1rem;
}

.navbar-brand {
  display: flex;
  align-items: center;
  flex-shrink: 1;
  min-width: 0;
  gap: 1rem;
}

.brand-link {
  display: inline-flex;
  align-items: center;
  text-decoration: none;
  flex-shrink: 0;
}

.brand-link:hover {
  text-decoration: none;
}

.brand-name {
  font-family: var(--font-family-display);
  font-size: var(--text-size-brand);
  letter-spacing: var(--tracking-brand);
  text-transform: uppercase;
  color: var(--color-brand);
  display: inline-flex;
  align-items: flex-start;
  line-height: var(--line-height-none);
}

.hash {
  margin-right: 0.04em;
}

.breadcrumb-nav {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
  font-size: var(--text-size-nav);
}

.breadcrumb-back {
  color: var(--content-secondary);
  text-decoration: none;
  white-space: nowrap;
  flex-shrink: 0;
}

.breadcrumb-back:hover {
  color: var(--color-brand);
  text-decoration: none;
}

.breadcrumb-sep {
  color: var(--content-muted);
  flex-shrink: 0;
}

.breadcrumb-current {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.navbar-nav {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-shrink: 0;
}

.help-button {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  padding: 0;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  cursor: pointer;
  color: var(--content-secondary);
  font-size: var(--text-size-section-title);
  text-decoration: none;
  transition: all 0.15s ease;
}

.help-button:hover {
  background: var(--background-hover);
  border-color: var(--border-secondary);
  color: var(--color-brand);
  text-decoration: none;
}

@media (max-width: 768px) {
  .navbar-container {
    padding: 0.75rem 1rem;
  }

  .navbar-brand {
    gap: 0.85rem;
  }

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

@media (max-width: 480px) {
  .navbar-container {
    padding: 0.75rem 0.75rem;
    gap: 0.5rem;
  }

  .navbar-brand {
    gap: 0.4rem;
  }

  .navbar-nav {
    gap: 0.35rem;
  }

  .brand-name {
    font-size: var(--text-size-base);
  }
}

</style>
