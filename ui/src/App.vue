<template>
  <div class="app-shell">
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
    <main class="main">
      <router-view />
    </main>
  </div>
</template>

<script lang="ts" setup>
import TopNav from './components/TopNav.vue'
import { useAppShell } from './views/useAppShell'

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
  background: var(--bg-primary);
}
.main {
  flex: 1;
  min-width: 0;
}
</style>
