<script setup lang="ts">
import { computed } from 'vue'
import { useBreadcrumb } from '../composables/useBreadcrumb'
import type { Athlete } from '../lib/api'
import type { UserSummary, ViewMode } from '../lib/auth'
import AthletesMenu from './AthletesMenu.vue'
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

const showAthletesMenu = computed(() => props.viewMode === 'coach')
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

        <nav v-if="showAthletesMenu" class="nav-menu">
          <AthletesMenu
            :athletes="athletes"
            :loading="athletesLoading"
            :error="athletesError"
            @open="emit('open-athletes')"
          />
        </nav>

        <nav v-if="crumb" class="breadcrumb-nav" aria-label="Breadcrumb">
          <RouterLink
            v-if="crumb.parent"
            :to="crumb.parent.to"
            class="breadcrumb-back"
          >
            ← {{ crumb.parent.label }}
          </RouterLink>
          <span v-if="crumb.parent && crumb.current" class="breadcrumb-sep">/</span>
          <span v-if="crumb.current" class="breadcrumb-current">{{ crumb.current }}</span>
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
  background: var(--bg-primary);
  border-bottom: 1px solid var(--border-primary);
  box-shadow: var(--shadow-md);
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
  font-family: 'Saira Stencil One', 'Stardos Stencil', 'Black Ops One', Impact, sans-serif;
  font-size: 1.45rem;
  letter-spacing: 0.045em;
  text-transform: uppercase;
  color: var(--brand-primary);
  display: inline-flex;
  align-items: flex-start;
  line-height: 1;
}

.hash {
  margin-right: 0.04em;
}

.nav-menu {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.45rem 0.75rem;
  border-radius: var(--radius-sm);
  text-decoration: none;
  color: var(--text-secondary);
  font-size: 0.875rem;
  font-weight: 500;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.nav-link:hover {
  background: var(--bg-hover);
  color: var(--brand-primary);
  text-decoration: none;
}

.nav-link.active {
  background: var(--brand-50);
  color: var(--brand-primary);
}

.breadcrumb-nav {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
  font-size: 0.875rem;
}

.breadcrumb-back {
  color: var(--text-secondary);
  text-decoration: none;
  white-space: nowrap;
  flex-shrink: 0;
}

.breadcrumb-back:hover {
  color: var(--brand-primary);
  text-decoration: none;
}

.breadcrumb-sep {
  color: var(--text-muted);
  flex-shrink: 0;
}

.breadcrumb-current {
  color: var(--text-primary);
  font-weight: 600;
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
  background: var(--bg-primary);
  cursor: pointer;
  color: var(--text-secondary);
  font-size: 1.05rem;
  text-decoration: none;
  transition: all 0.15s ease;
}

.help-button:hover {
  background: var(--bg-hover);
  border-color: var(--border-secondary);
  color: var(--brand-primary);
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
    font-size: 1.15rem;
  }

  .nav-link span {
    display: none;
  }

  .breadcrumb-nav {
    font-size: 0.8rem;
  }
}

@media (max-width: 480px) {
  .navbar-container {
    padding: 0.75rem 0.75rem;
  }

  .brand-name {
    font-size: 1rem;
  }
}
</style>
