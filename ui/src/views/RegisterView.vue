<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { redirectAfterAuth, register } from "../lib/auth";

const router = useRouter();

const email = ref("");
const password = ref("");
const role = ref<"athlete" | "coach" | "both">("athlete");
const error = ref<string | null>(null);
const loading = ref(false);

async function submit() {
  error.value = null;
  loading.value = true;
  try {
    await register(email.value, password.value, role.value);
    await redirectAfterAuth(router);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="container auth-page">
    <div class="card auth-card">
      <h1>Create account</h1>
      <p class="text-muted">Trainhard accounts are primary; link TrainingPeaks later via sync.</p>
      <form class="auth-form" @submit.prevent="submit">
        <label>
          Email
          <input v-model="email" type="email" autocomplete="username" required />
        </label>
        <label>
          Password
          <input
            v-model="password"
            type="password"
            autocomplete="new-password"
            minlength="8"
            required
          />
        </label>
        <label>
          Role
          <select v-model="role">
            <option value="athlete">Athlete</option>
            <option value="coach">Coach</option>
            <option value="both">Both</option>
          </select>
        </label>
        <p v-if="error" class="error">{{ error }}</p>
        <button type="submit" class="btn primary" :disabled="loading">
          {{ loading ? "Creating…" : "Register" }}
        </button>
      </form>
      <p class="footer-link text-muted">
        Already have an account?
        <router-link to="/login">Sign in</router-link>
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
