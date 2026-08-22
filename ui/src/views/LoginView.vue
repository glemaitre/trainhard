<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { redirectAfterAuth, login } from "../lib/auth";

const route = useRoute();
const router = useRouter();

const email = ref("");
const password = ref("");
const error = ref<string | null>(null);
const loading = ref(false);

async function submit() {
  error.value = null;
  loading.value = true;
  try {
    const redirect = typeof route.query.redirect === "string" ? route.query.redirect : null;
    await login(email.value, password.value);
    await redirectAfterAuth(router, redirect);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  if (route.query.email && typeof route.query.email === "string") {
    email.value = route.query.email;
  }
});
</script>

<template>
  <div class="container auth-page">
    <div class="card auth-card">
      <h1>Sign in</h1>
      <p class="text-muted">Use your trainhard account to access athlete workspaces.</p>
      <form class="auth-form" @submit.prevent="submit">
        <label>
          Email
          <input v-model="email" type="email" autocomplete="username" required />
        </label>
        <label>
          Password
          <input v-model="password" type="password" autocomplete="current-password" required />
        </label>
        <p v-if="error" class="error">{{ error }}</p>
        <button type="submit" class="btn primary" :disabled="loading">
          {{ loading ? "Signing in…" : "Sign in" }}
        </button>
      </form>
      <p class="footer-link text-muted">
        No account?
        <router-link to="/register">Register</router-link>
      </p>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  max-width: 420px;
  margin: 3rem auto;
}

.auth-card {
  padding: 1.5rem;
}

.auth-card h1 {
  margin: 0 0 0.35rem;
}

.auth-form {
  display: flex;
  flex-direction: column;
  margin-top: 1rem;
  gap: 0.85rem;
}

label {
  display: flex;
  flex-direction: column;
  font-size: var(--text-size-body);
  gap: 0.35rem;
}

input,
select {
  padding: 0.55rem 0.65rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
}

.footer-link {
  margin-top: 1rem;
  font-size: var(--text-size-body);
}
</style>
