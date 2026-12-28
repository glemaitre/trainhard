<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { useTheme, type ThemeMode } from "../composables/useTheme";
import type { UserSummary, ViewMode } from "../lib/auth";
import DropdownMenu from "./DropdownMenu.vue";

const props = defineProps<{
  user: UserSummary | null;
  viewMode: ViewMode;
}>();

const emit = defineEmits<{
  logout: [];
  "sign-in": [];
  "view-mode": [ViewMode];
}>();

const { mode } = useTheme();

const themeOpen = ref(false);
const dropdown = ref<InstanceType<typeof DropdownMenu> | null>(null);

const viewMode = computed(() => props.viewMode);

const userInitials = computed(() => {
  const email = props.user?.email ?? "";
  const local = email.split("@")[0] ?? "";
  if (!local) return "?";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return local.slice(0, 2).toUpperCase();
});

const viewModeLabel = computed(() =>
  viewMode.value === "coach" ? "Viewing as coach" : "Viewing as athlete"
);

const canToggleViewMode = computed(() => {
  const u = props.user;
  return !!(u && u.is_coach && u.is_athlete);
});

const profileLink = computed<string | null>(() => {
  const u = props.user;
  if (!u) return null;
  if (viewMode.value === "athlete") {
    return u.is_athlete && u.owned_athlete_id
      ? `/athletes/${u.owned_athlete_id}?section=profile`
      : null;
  }
  return u.is_coach ? "/coach/profile" : null;
});

const profileLabel = computed(() => "Profile");

const profileIcon = computed(() => (viewMode.value === "athlete" ? "fa-user" : "fa-user-tie"));

const themeOptions: { value: ThemeMode; label: string; icon: string }[] = [
  { value: "light", label: "Light", icon: "fa-sun" },
  { value: "dark", label: "Dark", icon: "fa-moon" },
  { value: "system", label: "System", icon: "fa-desktop" },
];

function signOut() {
  dropdown.value?.close();
  emit("logout");
}

function signIn() {
  dropdown.value?.close();
  emit("sign-in");
}

function pickTheme(next: ThemeMode) {
  mode.value = next;
  themeOpen.value = false;
}

function toggleThemeDropdown(event: Event) {
  event.stopPropagation();
  themeOpen.value = !themeOpen.value;
}

function switchViewMode(next: ViewMode) {
  if (next === viewMode.value) return;
  dropdown.value?.close();
  emit("view-mode", next);
}

function closeForNav() {
  dropdown.value?.close();
  themeOpen.value = false;
}
</script>

<template>
  <DropdownMenu ref="dropdown" align="right" :scrollable="false" @close="themeOpen = false">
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
            <button type="button" class="menu-item sign-in-btn" @click="signIn">Sign in</button>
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
                :aria-pressed="viewMode === 'coach'"
                @click="switchViewMode('coach')"
              >
                Coach
              </button>
              <button
                type="button"
                class="view-mode-btn"
                :class="{ active: viewMode === 'athlete' }"
                :aria-pressed="viewMode === 'athlete'"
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
            <RouterLink to="/account" class="menu-item account-link" @click="closeForNav">
              <i class="fa-solid fa-id-badge" aria-hidden="true" />
              <span>Account</span>
            </RouterLink>
          </section>

          <hr class="menu-divider" />

          <section class="menu-section">
            <div class="menu-section-title">Settings</div>

            <button
              type="button"
              class="menu-item settings-button"
              :aria-expanded="themeOpen"
              @click="toggleThemeDropdown"
            >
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
                :aria-pressed="mode === opt.value"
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
  font-size: var(--text-size-base);
  transition:
    background-color 0.2s ease,
    border-color 0.2s ease,
    color 0.2s ease;
}

.menu-trigger:hover,
.menu-trigger.active {
  border-color: var(--border-secondary);
  background: var(--background-hover);
  color: var(--content-brand);
}

.user-menu-content {
  width: max-content;
  min-width: 17.5rem;
  max-width: calc(100vw - var(--numbers-32));
}

.menu-section {
  padding: var(--numbers-12);
}

.menu-section-title {
  margin-bottom: var(--numbers-8);
  color: var(--content-tertiary);
  font-size: var(--text-size-overline-sm);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.menu-divider {
  border: none;
  border-top: var(--stroke-width-md) solid var(--border-primary);
  margin: 0;
}

.user-card {
  display: flex;
  align-items: center;
  padding: var(--numbers-10) var(--numbers-12);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  gap: var(--numbers-12);
}

.user-avatar {
  display: flex;
  width: var(--numbers-36);
  height: var(--numbers-36);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-on-brand);
  font-size: var(--text-size-compact);
  font-weight: var(--font-weight-bold);
}

.user-details {
  min-width: 0;
  flex: 1;
}

.user-email {
  overflow: hidden;
  color: var(--content-primary);
  font-size: var(--text-size-nav);
  font-weight: var(--font-weight-semibold);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-view-label {
  margin-top: var(--numbers-2);
  color: var(--content-tertiary);
  font-size: var(--text-size-badge);
}

.disconnect-btn {
  display: flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.disconnect-btn:hover {
  background: var(--background-error-muted);
  color: var(--content-negative);
}

.sign-in-btn {
  display: flex;
  justify-content: center;
  border-radius: var(--radius-sm);
  margin-bottom: var(--numbers-6);
  background: var(--color-brand);
  color: var(--content-on-brand);
  font-weight: var(--font-weight-semibold);
}

.sign-in-btn:hover {
  background: var(--color-brand-hover);
  color: var(--content-on-brand);
  text-decoration: none;
}

.sign-up-link {
  justify-content: center;
  color: var(--content-secondary);
  font-size: var(--text-size-control);
}

.view-mode-toggle {
  display: flex;
  gap: var(--numbers-6);
}

.view-mode-btn {
  flex: 1;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-medium);
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.view-mode-btn:hover {
  background: var(--background-hover);
}

.view-mode-btn.active {
  border-color: var(--color-brand);
  background: var(--background-brand-subtle);
  color: var(--content-brand);
  font-weight: var(--font-weight-semibold);
}

.view-mode-label {
  padding: var(--numbers-4) 0;
  color: var(--content-secondary);
  font-size: var(--text-size-control);
}

.profile-link,
.account-link {
  margin-top: var(--numbers-8);
}

.menu-item {
  display: flex;
  width: 100%;
  align-items: center;
  padding: var(--numbers-9) var(--numbers-10);
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-nav);
  gap: var(--numbers-10);
  text-align: left;
  text-decoration: none;
  transition: background 0.15s ease;
}

.menu-item:hover {
  background: var(--background-hover);
  color: var(--content-brand);
  text-decoration: none;
}

.settings-button {
  justify-content: flex-start;
}

.settings-button span {
  flex: 1;
}

.settings-chevron {
  color: var(--content-tertiary);
  font-size: var(--text-size-overline-sm);
  transition: transform 0.2s ease;
}

.settings-chevron.expanded {
  transform: rotate(180deg);
}

.settings-dropdown {
  padding-left: var(--numbers-12);
  border-left: var(--stroke-width-lg) solid var(--border-primary);
  margin-top: var(--numbers-4);
  margin-left: var(--numbers-20);
}

.theme-option.active {
  background: var(--background-brand-subtle);
  color: var(--content-brand);
  font-weight: var(--font-weight-semibold);
}

.checkmark {
  margin-left: auto;
  color: var(--content-brand);
  font-size: var(--text-size-badge);
}

@media (width <= 640px) {
  .user-menu-content {
    min-width: 16.25rem;
  }
}
</style>
