<template>
  <div class="app-shell" :class="{ 'workspace-active': isWorkspace }">
    <a href="#main-content" class="skip-link">Skip to main content</a>
    <TopNav
      :user="currentUser"
      :view-mode="shellViewMode"
      :athletes="athletes"
      :athletes-loading="athletesLoading"
      :athletes-error="athletesError"
      @logout="onLogout"
      @sign-in="onSignIn"
      @view-mode="onViewMode"
      @open-athletes="ensureRoster"
    />
    <main id="main-content" tabindex="-1" class="main" :class="{ workspace: isWorkspace }">
      <router-view />
    </main>
  </div>
</template>

<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";
import TopNav from "./components/TopNav.vue";
import { useAppShell } from "./views/useAppShell";

const route = useRoute();
const isWorkspace = computed(() => route.meta.workspace === true);

const {
  currentUser,
  shellViewMode,
  athletes,
  athletesLoading,
  athletesError,
  ensureRoster,
  onLogout,
  onSignIn,
  onViewMode,
} = useAppShell();
</script>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
  flex-direction: column;
  background: var(--background-primary);
}

.skip-link {
  position: absolute;
  z-index: 2000;
  top: var(--numbers-8);
  left: var(--numbers-8);
  padding: var(--numbers-8) var(--numbers-12);
  border-radius: var(--radius-sm);
  background: var(--background-brand);
  color: var(--content-on-brand);
  font-weight: var(--font-weight-medium);
  transform: translateY(-200%);
}

.skip-link:focus-visible {
  transform: translateY(0);
}

.app-shell.workspace-active {
  overflow: hidden;
  height: 100dvh;
  min-height: 0;
}

.main {
  min-width: 0;
  flex: 1;
}

.main.workspace {
  overflow: hidden;
  min-height: 0;
}
</style>
