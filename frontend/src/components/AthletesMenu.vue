<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api, type Athlete } from '../lib/api'
import { athletesRosterCache } from '../composables/useAthletesRoster'

const route = useRoute()

const menuOpen = ref(false)
const menuRoot = ref<HTMLElement | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

const athletesActive = computed(() => {
  const p = route.path
  return p === '/athletes' || p.startsWith('/athletes/')
})

const sortedAthletes = computed(() => {
  const list = athletesRosterCache.value ?? []
  return [...list].sort((a, b) => {
    const ln = (a.last_name ?? '').localeCompare(b.last_name ?? '')
    if (ln !== 0) return ln
    const fn = (a.first_name ?? '').localeCompare(b.first_name ?? '')
    if (fn !== 0) return fn
    return a.athlete_id.localeCompare(b.athlete_id)
  })
})

function fullName(a: Athlete): string {
  const parts = [a.first_name, a.last_name].filter(Boolean)
  if (parts.length) return parts.join(' ')
  return a.email ?? `Athlete ${a.athlete_id.slice(0, 8)}`
}

async function ensureRoster() {
  if (athletesRosterCache.value !== null || loading.value) return
  loading.value = true
  error.value = null
  try {
    athletesRosterCache.value = await api.athletes()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function toggleMenu(event: Event) {
  event.stopPropagation()
  menuOpen.value = !menuOpen.value
  if (menuOpen.value) {
    await ensureRoster()
  }
}

function closeMenu(event: MouseEvent) {
  if (menuRoot.value && !menuRoot.value.contains(event.target as Node)) {
    menuOpen.value = false
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') menuOpen.value = false
}

onMounted(() => {
  document.addEventListener('click', closeMenu)
  document.addEventListener('keydown', onKey)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', closeMenu)
  document.removeEventListener('keydown', onKey)
})

function closeForNav() {
  menuOpen.value = false
}
</script>

<template>
  <div ref="menuRoot" class="athletes-menu" :class="{ active: athletesActive }">
    <RouterLink to="/athletes" class="nav-link athletes-label" :class="{ active: athletesActive }">
      <i class="fa-solid fa-users" aria-hidden="true" />
      <span>Athletes</span>
    </RouterLink>
    <button
      type="button"
      class="caret-btn"
      :class="{ open: menuOpen }"
      aria-label="Open athletes menu"
      :aria-expanded="menuOpen"
      @click="toggleMenu"
    >
      <i class="fa-solid fa-chevron-down" aria-hidden="true" />
    </button>

    <div class="menu-panel" :class="{ open: menuOpen }">
      <RouterLink to="/athletes" class="menu-item roster-link" @click="closeForNav">
        <i class="fa-solid fa-table-cells" aria-hidden="true" />
        <span>View all athletes</span>
      </RouterLink>

      <hr class="menu-divider" />

      <p v-if="loading" class="menu-state">Loading…</p>
      <p v-else-if="error" class="menu-state error">{{ error }}</p>
      <p v-else-if="sortedAthletes.length === 0" class="menu-state">No athletes synced yet.</p>

      <RouterLink
        v-for="a in sortedAthletes"
        :key="a.athlete_id"
        :to="`/athletes/${a.athlete_id}`"
        class="menu-item athlete-row"
        @click="closeForNav"
      >
        <span class="athlete-name">{{ fullName(a) }}</span>
        <span class="count">{{ a.workout_count }}</span>
      </RouterLink>
    </div>
  </div>
</template>

<style scoped>
.athletes-menu {
  position: relative;
  display: inline-flex;
  align-items: stretch;
  border-radius: var(--radius-sm);
}

.athletes-menu.active {
  background: var(--brand-50);
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.45rem 0.55rem 0.45rem 0.75rem;
  border-radius: var(--radius-sm) 0 0 var(--radius-sm);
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
  color: var(--brand-primary);
}

.athletes-menu.active .nav-link:hover {
  background: transparent;
}

.caret-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  padding: 0;
  border: none;
  border-left: 1px solid var(--border-primary);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s ease;
}

.caret-btn:hover,
.caret-btn.open {
  background: var(--bg-hover);
  color: var(--brand-primary);
}

.athletes-menu.active .caret-btn {
  border-left-color: rgba(255, 102, 0, 0.25);
}

.caret-btn i {
  font-size: 0.65rem;
  transition: transform 0.2s ease;
}

.caret-btn.open i {
  transform: rotate(180deg);
}

.menu-panel {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  min-width: 240px;
  max-width: 320px;
  max-height: min(420px, calc(100vh - var(--navbar-height) - 1.5rem));
  overflow-y: auto;
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  opacity: 0;
  visibility: hidden;
  transform: translateY(-8px);
  transition: all 0.2s ease;
  z-index: 1002;
  padding: 0.35rem;
}

.menu-panel.open {
  opacity: 1;
  visibility: visible;
  transform: translateY(0);
}

.menu-item {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  padding: 0.5rem 0.65rem;
  border: none;
  background: transparent;
  border-radius: var(--radius-sm);
  font: inherit;
  font-size: 0.875rem;
  color: var(--text-secondary);
  cursor: pointer;
  text-align: left;
  text-decoration: none;
  transition: background 0.15s ease;
}

.menu-item:hover {
  background: var(--bg-hover);
  color: var(--brand-primary);
  text-decoration: none;
}

.roster-link {
  font-weight: 500;
}

.menu-divider {
  border: none;
  border-top: 1px solid var(--border-primary);
  margin: 0.25rem 0;
}

.menu-state {
  margin: 0.35rem 0.65rem;
  font-size: 0.82rem;
  color: var(--text-tertiary);
}

.menu-state.error {
  color: var(--status-error);
}

.athlete-row {
  justify-content: space-between;
}

.athlete-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

.count {
  flex-shrink: 0;
  font-size: 0.72rem;
  font-weight: 600;
  padding: 0.12rem 0.4rem;
  border-radius: 999px;
  background: var(--bg-tertiary);
  color: var(--text-tertiary);
}

@media (max-width: 768px) {
  .nav-link span {
    display: none;
  }
}
</style>
