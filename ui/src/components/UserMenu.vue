<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useTheme, type ThemeMode } from '../composables/useTheme'
import type { UserSummary, ViewMode } from '../lib/auth'

const props = defineProps<{
  user: UserSummary | null
  viewMode: ViewMode
}>()

const emit = defineEmits<{
  logout: []
  'view-mode': [ViewMode]
}>()

const { mode } = useTheme()

const menuOpen = ref(false)
const themeOpen = ref(false)
const menuRoot = ref<HTMLElement | null>(null)

const viewMode = computed(() => props.viewMode)

const userInitials = computed(() => {
  const email = props.user?.email ?? ''
  const local = email.split('@')[0] ?? ''
  if (!local) return '?'
  const parts = local.split(/[._-]+/).filter(Boolean)
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase()
  }
  return local.slice(0, 2).toUpperCase()
})

const viewModeLabel = computed(() =>
  viewMode.value === 'coach' ? 'Viewing as coach' : 'Viewing as athlete',
)

const canToggleViewMode = computed(() => {
  const u = props.user
  return !!(u && u.is_coach && u.is_athlete)
})

const profileLink = computed<string | null>(() => {
  const u = props.user
  if (!u) return null
  if (viewMode.value === 'athlete') {
    return u.is_athlete && u.owned_athlete_id
      ? `/athletes/${u.owned_athlete_id}?section=profile`
      : null
  }
  return u.is_coach ? '/coach/profile' : null
})

const profileLabel = computed(() => 'Profile')

const profileIcon = computed(() =>
  viewMode.value === 'athlete' ? 'fa-user' : 'fa-user-tie',
)

const themeOptions: { value: ThemeMode; label: string; icon: string }[] = [
  { value: 'light', label: 'Light', icon: 'fa-sun' },
  { value: 'dark', label: 'Dark', icon: 'fa-moon' },
  { value: 'system', label: 'System', icon: 'fa-desktop' },
]

function toggleMenu(event: Event) {
  event.stopPropagation()
  menuOpen.value = !menuOpen.value
  if (!menuOpen.value) themeOpen.value = false
}

function closeMenu(event: MouseEvent) {
  if (menuRoot.value && !menuRoot.value.contains(event.target as Node)) {
    menuOpen.value = false
    themeOpen.value = false
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    menuOpen.value = false
    themeOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', closeMenu)
  document.addEventListener('keydown', onKey)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', closeMenu)
  document.removeEventListener('keydown', onKey)
})

function signOut() {
  menuOpen.value = false
  emit('logout')
}

function pickTheme(next: ThemeMode) {
  mode.value = next
  themeOpen.value = false
}

function toggleThemeDropdown(event: Event) {
  event.stopPropagation()
  themeOpen.value = !themeOpen.value
}

function switchViewMode(next: ViewMode) {
  if (next === viewMode.value) return
  menuOpen.value = false
  emit('view-mode', next)
}

function closeForNav() {
  menuOpen.value = false
  themeOpen.value = false
}
</script>

<template>
  <div ref="menuRoot" class="menu-dropdown">
    <button
      type="button"
      class="menu-trigger"
      :class="{ active: menuOpen }"
      aria-label="Account menu"
      :aria-expanded="menuOpen"
      @click="toggleMenu"
    >
      <i class="fa-solid fa-ellipsis-vertical" aria-hidden="true" />
    </button>

    <div class="menu-panel" :class="{ open: menuOpen }">
      <section class="menu-section">
        <div class="menu-section-title">Account</div>

        <template v-if="user">
          <div class="user-card">
            <div class="user-avatar" aria-hidden="true">{{ userInitials }}</div>
            <div class="user-details">
              <div class="user-email">{{ user.email }}</div>
              <div class="user-view-label">{{ viewModeLabel }}</div>
            </div>
            <button
              type="button"
              class="disconnect-btn"
              title="Sign out"
              aria-label="Sign out"
              @click="signOut"
            >
              <i class="fa-solid fa-right-from-bracket" aria-hidden="true" />
            </button>
          </div>
        </template>

        <template v-else>
          <RouterLink to="/login" class="menu-item sign-in-btn" @click="closeForNav">
            Sign in
          </RouterLink>
          <RouterLink to="/register" class="menu-item sign-up-link" @click="closeForNav">
            Create account
          </RouterLink>
        </template>
      </section>

      <template v-if="user">
        <hr class="menu-divider" />

        <section class="menu-section">
          <div class="menu-section-title">View mode</div>

          <div v-if="canToggleViewMode" class="view-mode-toggle">
            <button
              type="button"
              class="view-mode-btn"
              :class="{ active: viewMode === 'coach' }"
              @click="switchViewMode('coach')"
            >
              Coach
            </button>
            <button
              type="button"
              class="view-mode-btn"
              :class="{ active: viewMode === 'athlete' }"
              @click="switchViewMode('athlete')"
            >
              Athlete
            </button>
          </div>
          <div v-else class="view-mode-label">{{ viewModeLabel }}</div>

          <RouterLink
            v-if="profileLink"
            :to="profileLink"
            class="menu-item profile-link"
            @click="closeForNav"
          >
            <i :class="['fa-solid', profileIcon]" aria-hidden="true" />
            <span>{{ profileLabel }}</span>
          </RouterLink>
        </section>

        <hr class="menu-divider" />

        <section class="menu-section">
          <div class="menu-section-title">Settings</div>

          <button type="button" class="menu-item settings-button" @click="toggleThemeDropdown">
            <i class="fa-solid fa-palette" aria-hidden="true" />
            <span>Theme</span>
            <i
              class="fa-solid fa-chevron-down settings-chevron"
              :class="{ expanded: themeOpen }"
              aria-hidden="true"
            />
          </button>

          <div v-if="themeOpen" class="settings-dropdown">
            <button
              v-for="opt in themeOptions"
              :key="opt.value"
              type="button"
              class="menu-item theme-option"
              :class="{ active: mode === opt.value }"
              @click="pickTheme(opt.value)"
            >
              <i :class="['fa-solid', opt.icon]" aria-hidden="true" />
              <span>{{ opt.label }}</span>
              <i
                v-if="mode === opt.value"
                class="fa-solid fa-check checkmark"
                aria-hidden="true"
              />
            </button>
          </div>
        </section>
      </template>
    </div>
  </div>
</template>

<style scoped>
.menu-dropdown {
  position: relative;
}

.menu-trigger {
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
  font-size: 1rem;
  transition: all 0.2s ease;
}

.menu-trigger:hover,
.menu-trigger.active {
  background: var(--bg-hover);
  border-color: var(--border-secondary);
  color: var(--brand-primary);
}

.menu-panel {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  width: 280px;
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  opacity: 0;
  visibility: hidden;
  transform: translateY(-8px);
  transition: all 0.2s ease;
  z-index: 1002;
  max-height: calc(100vh - var(--navbar-height) - 1rem);
  overflow-y: auto;
}

.menu-panel.open {
  opacity: 1;
  visibility: visible;
  transform: translateY(0);
}

.menu-section {
  padding: 0.75rem;
}

.menu-section-title {
  font-size: 0.7rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-tertiary);
  margin-bottom: 0.5rem;
}

.menu-divider {
  border: none;
  border-top: 1px solid var(--border-primary);
  margin: 0;
}

.user-card {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.65rem 0.75rem;
  background: var(--bg-tertiary);
  border-radius: var(--radius-sm);
}

.user-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--brand-primary);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.8rem;
  font-weight: 700;
  flex-shrink: 0;
}

.user-details {
  flex: 1;
  min-width: 0;
}

.user-email {
  font-weight: 600;
  font-size: 0.875rem;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-view-label {
  font-size: 0.75rem;
  color: var(--text-tertiary);
  margin-top: 0.125rem;
}

.disconnect-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  flex-shrink: 0;
  transition: all 0.15s ease;
}

.disconnect-btn:hover {
  background: rgba(185, 28, 28, 0.1);
  color: var(--status-error);
}

.sign-in-btn {
  display: flex;
  justify-content: center;
  background: var(--brand-primary);
  color: #fff;
  font-weight: 600;
  border-radius: var(--radius-sm);
  margin-bottom: 0.35rem;
}

.sign-in-btn:hover {
  background: var(--brand-primary-hover);
  color: #fff;
  text-decoration: none;
}

.sign-up-link {
  justify-content: center;
  font-size: 0.85rem;
  color: var(--text-secondary);
}

.view-mode-toggle {
  display: flex;
  gap: 0.35rem;
}

.view-mode-btn {
  flex: 1;
  padding: 0.45rem 0.65rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--bg-primary);
  color: var(--text-secondary);
  font: inherit;
  font-size: 0.85rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.view-mode-btn:hover {
  background: var(--bg-hover);
}

.view-mode-btn.active {
  background: var(--brand-50);
  border-color: var(--brand-primary);
  color: var(--brand-primary);
  font-weight: 600;
}

.view-mode-label {
  font-size: 0.85rem;
  color: var(--text-secondary);
  padding: 0.25rem 0;
}

.profile-link {
  margin-top: 0.45rem;
}

.menu-item {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  width: 100%;
  padding: 0.55rem 0.65rem;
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

.settings-button {
  justify-content: flex-start;
}

.settings-button span {
  flex: 1;
}

.settings-chevron {
  font-size: 0.7rem;
  color: var(--text-tertiary);
  transition: transform 0.2s ease;
}

.settings-chevron.expanded {
  transform: rotate(180deg);
}

.settings-dropdown {
  margin-left: 1.25rem;
  margin-top: 0.25rem;
  padding-left: 0.75rem;
  border-left: 2px solid var(--border-primary);
}

.theme-option.active {
  background: var(--brand-50);
  color: var(--brand-primary);
  font-weight: 600;
}

.checkmark {
  margin-left: auto;
  font-size: 0.75rem;
  color: var(--brand-primary);
}

@media (max-width: 480px) {
  .menu-panel {
    width: 260px;
  }
}
</style>
