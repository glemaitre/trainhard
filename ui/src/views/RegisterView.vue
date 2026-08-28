<script setup lang="ts">
import { onMounted } from "vue";
import { startRegistration } from "../lib/auth";

onMounted(() => {
  startRegistration(`${window.location.origin}/`);
});
</script>

<template>
  <div class="container auth-page">
    <div class="card auth-card">
      <h1>Create account</h1>
      <p class="text-muted">Redirecting to registration…</p>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  max-width: 420px;
  margin: var(--numbers-48) auto;
}

.auth-card {
  padding: var(--numbers-24);
}
</style>
