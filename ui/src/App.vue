<template>
  <div class="app-shell" :class="{ 'workspace-active': isWorkspace }">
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
    <main class="main" :class="{ workspace: isWorkspace }">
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
