<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useTheme, type ThemeMode } from '../composables/useTheme'
import type { UserSummary, ViewMode } from '../lib/auth'
import DropdownMenu from './DropdownMenu.vue'

const props = defineProps<{
  user: UserSummary | null
  viewMode: ViewMode
}>()

const emit = defineEmits<{
  logout: []
  'view-mode': [ViewMode]
}>()

const { mode } = useTheme()

const themeOpen = ref(false)
const dropdown = ref<InstanceType<typeof DropdownMenu> | null>(null)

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

function signOut() {
  dropdown.value?.close()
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
  dropdown.value?.close()
  emit('view-mode', next)
}

function closeForNav() {
  dropdown.value?.close()
  themeOpen.value = false
}
</script>

<template>
  <DropdownMenu
    ref="dropdown"
    align="right"
    :scrollable="false"
    @close="themeOpen = false"
  >
    <template #trigger="{ open, toggle, triggerAttrs }">
      <button
        v-bind="triggerAttrs"
        type="button"
        class="menu-trigger"
        :class="{ active: open }"
        aria-label="Account menu"
        @click="toggle"
      >
        <i class="fa-solid fa-ellipsis-vertical" aria-hidden="true" />
      </button>
    </template>

    <template #default>
      <div class="user-menu-content">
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
    </template>
  </DropdownMenu>
</template>

<style scoped>
.menu-trigger {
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
  font-size: var(--text-size-base);
  transition: all 0.2s ease;
}

.menu-trigger:hover,
.menu-trigger.active {
  background: var(--background-hover);
  border-color: var(--border-secondary);
  color: var(--color-brand);
}

.user-menu-content {
  width: max-content;
  min-width: 17.5rem;
  max-width: calc(100vw - 2rem);
}

.menu-section {
  padding: 0.75rem;
}

.menu-section-title {
  font-size: var(--text-size-overline-sm);
  font-weight: var(--font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: var(--tracking-badge);
  color: var(--content-tertiary);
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
  background: var(--background-tertiary);
  border-radius: var(--radius-sm);
}

.user-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-inverse);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-size-compact);
  font-weight: var(--font-weight-bold);
  flex-shrink: 0;
}

.user-details {
  flex: 1;
  min-width: 0;
}

.user-email {
  font-weight: var(--font-weight-semibold);
  font-size: var(--text-size-nav);
  color: var(--content-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-view-label {
  font-size: var(--text-size-badge);
  color: var(--content-tertiary);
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
  color: var(--content-tertiary);
  cursor: pointer;
  flex-shrink: 0;
  transition: all 0.15s ease;
}

.disconnect-btn:hover {
  background: var(--background-error-muted);
  color: var(--content-negative);
}

.sign-in-btn {
  display: flex;
  justify-content: center;
  background: var(--color-brand);
  color: var(--content-inverse);
  font-weight: var(--font-weight-semibold);
  border-radius: var(--radius-sm);
  margin-bottom: 0.35rem;
}

.sign-in-btn:hover {
  background: var(--color-brand-hover);
  color: var(--content-inverse);
  text-decoration: none;
}

.sign-up-link {
  justify-content: center;
  font-size: var(--text-size-control);
  color: var(--content-secondary);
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
  background: var(--background-primary);
  color: var(--content-secondary);
  font: inherit;
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-medium);
  cursor: pointer;
  transition: all 0.15s ease;
}

.view-mode-btn:hover {
  background: var(--background-hover);
}

.view-mode-btn.active {
  background: var(--background-brand-subtle);
  border-color: var(--color-brand);
  color: var(--color-brand);
  font-weight: var(--font-weight-semibold);
}

.view-mode-label {
  font-size: var(--text-size-control);
  color: var(--content-secondary);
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
  font-size: var(--text-size-nav);
  color: var(--content-secondary);
  cursor: pointer;
  text-align: left;
  text-decoration: none;
  transition: background 0.15s ease;
}

.menu-item:hover {
  background: var(--background-hover);
  color: var(--color-brand);
  text-decoration: none;
}

.settings-button {
  justify-content: flex-start;
}

.settings-button span {
  flex: 1;
}

.settings-chevron {
  font-size: var(--text-size-overline-sm);
  color: var(--content-tertiary);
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
  background: var(--background-brand-subtle);
  color: var(--color-brand);
  font-weight: var(--font-weight-semibold);
}

.checkmark {
  margin-left: auto;
  font-size: var(--text-size-badge);
  color: var(--color-brand);
}

@media (max-width: 480px) {
  .user-menu-content {
    min-width: 16.25rem;
  }
}
</style>
