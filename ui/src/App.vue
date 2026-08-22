<template>
  <div class="app-shell" :class="{ 'workspace-active': isWorkspace }">
    <TopNav
      :user="currentUser"
      :view-mode="shellViewMode"
      :athletes="athletes"
      :athletes-loading="athletesLoading"
      :athletes-error="athletesError"
      @logout="onLogout"
      @view-mode="onViewMode"
      @open-athletes="ensureRoster"
    />
    <main class="main" :class="{ workspace: isWorkspace }">
      <router-view />
    </main>
  </div>
</template>

<script lang="ts" setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import TopNav from './components/TopNav.vue'
import { useAppShell } from './views/useAppShell'

const route = useRoute()
const isWorkspace = computed(() => route.meta.workspace === true)

const {
  currentUser,
  shellViewMode,
  athletes,
  athletesLoading,
  athletesError,
  ensureRoster,
  onLogout,
  onViewMode,
} = useAppShell()
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--background-primary);
}
.app-shell.workspace-active {
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
}
.main {
  flex: 1;
  min-width: 0;
}
.main.workspace {
  min-height: 0;
  overflow: hidden;
}
</style>
