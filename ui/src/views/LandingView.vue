<script setup lang="ts">
import { startLogin } from "../lib/auth";
</script>

<template>
  <div class="landing">
    <div class="card fallback-card">
      <i class="fa-solid fa-triangle-exclamation warn-icon" aria-hidden="true" />
      <h1 class="fallback-title">Couldn’t sign you in</h1>
      <p class="fallback-body">
        The sign-in did not complete. Try again, or contact your coach if it keeps happening.
      </p>
      <button type="button" class="btn-brand" @click="startLogin()">Try again</button>
    </div>
  </div>
</template>

<style scoped>
.landing {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--numbers-48) var(--numbers-24);
}

.fallback-card {
  width: 100%;
  max-width: 420px;
  align-items: center;
  padding: var(--numbers-32) var(--numbers-24);
  gap: var(--numbers-12);
  text-align: center;
}

.warn-icon {
  color: var(--content-warning);
  font-size: var(--text-size-display-sm);
}

.fallback-title {
  margin: 0;
  font-size: var(--text-size-page-title);
  font-weight: var(--font-weight-bold);
}

.fallback-body {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
  line-height: var(--line-height-body);
}
</style>
