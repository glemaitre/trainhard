<template>
  <div class="app-shell">
    <TopNav />
    <main class="main">
      <router-view />
    </main>
  </div>
</template>

<script lang="ts" setup>
import TopNav from './components/TopNav.vue'
</script>

<style>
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
