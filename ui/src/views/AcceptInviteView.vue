<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../lib/api";
import { currentUser, defaultRouteForUser, loadCurrentUser, setToken } from "../lib/auth";

const route = useRoute();
const router = useRouter();
const token = computed(() => String(route.params.token ?? ""));

const peek = ref<{
  kind: string;
  inviter_display: string | null;
  athlete_display: string | null;
  invitee_email: string | null;
  expires_at: string;
  accepted_at: string | null;
} | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const submitting = ref(false);

const email = ref("");
const password = ref("");
const role = ref<"athlete" | "coach" | "both">("athlete");

const kindLabel = computed(() => {
  if (!peek.value) return "";
  return peek.value.kind === "coach_invites_athlete"
    ? "Coach invited you to join a workspace"
    : "Athlete invited you to coach their workspace";
});

onMounted(async () => {
  try {
    peek.value = await api.peekInvitation(token.value);
    if (peek.value.invitee_email) email.value = peek.value.invitee_email;
    await loadCurrentUser();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
});

async function acceptLoggedIn() {
  submitting.value = true;
  error.value = null;
  try {
    const resp = await api.acceptInvitation({ raw_token: token.value });
    if (resp.access_token) setToken(resp.access_token);
    currentUser.value = resp.user;
    await router.replace(defaultRouteForUser(resp.user));
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    submitting.value = false;
  }
}

async function acceptWithRegister() {
  submitting.value = true;
  error.value = null;
  try {
    const resp = await api.acceptInvitation({
      raw_token: token.value,
      register: {
        email: email.value,
        password: password.value,
        role: role.value,
      },
    });
    if (resp.access_token) setToken(resp.access_token);
    currentUser.value = resp.user;
    await router.replace(defaultRouteForUser(resp.user));
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="container auth-page">
    <div class="card auth-card">
      <h1>Accept invitation</h1>
      <p v-if="loading" class="text-muted">Loading invitation…</p>
      <p v-else-if="error && !peek" class="error">{{ error }}</p>
      <template v-else-if="peek">
        <p v-if="peek.accepted_at" class="text-muted">This invitation was already accepted.</p>
        <template v-else>
          <p class="text-muted">{{ kindLabel }}</p>
          <dl class="peek-dl">
            <dt>From</dt>
            <dd>{{ peek.inviter_display ?? "Unknown" }}</dd>
            <dt>Workspace</dt>
            <dd>{{ peek.athlete_display ?? "Unnamed workspace" }}</dd>
            <dt>Expires</dt>
            <dd>{{ new Date(peek.expires_at).toLocaleString() }}</dd>
          </dl>
          <p v-if="error" class="error">{{ error }}</p>
          <div v-if="currentUser" class="actions">
            <p>
              Signed in as <strong>{{ currentUser.email }}</strong>
            </p>
            <button
              type="button"
              class="btn primary"
              :disabled="submitting"
              @click="acceptLoggedIn"
            >
              Accept as {{ currentUser.email }}
            </button>
          </div>
          <form v-else class="auth-form" @submit.prevent="acceptWithRegister">
            <label>
              Email
              <input v-model="email" type="email" required />
            </label>
            <label>
              Password
              <input v-model="password" type="password" minlength="8" required />
            </label>
            <label>
              Role
              <select v-model="role">
                <option value="athlete">Athlete</option>
                <option value="coach">Coach</option>
                <option value="both">Both</option>
              </select>
            </label>
            <button type="submit" class="btn primary" :disabled="submitting">
              Register & accept
            </button>
            <p class="text-muted footer-link">
              Have an account?
              <router-link :to="{ name: 'login', query: { redirect: route.fullPath } }">
                Sign in first
              </router-link>
            </p>
          </form>
        </template>
      </template>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  max-width: 480px;
  margin: var(--numbers-48) auto;
}

.auth-card {
  padding: var(--numbers-24);
}

.peek-dl {
  display: grid;
  margin: var(--numbers-16) 0;
  gap: var(--numbers-6) var(--numbers-16);
  grid-template-columns: auto 1fr;
}

.peek-dl dt {
  color: var(--content-tertiary);
}

.auth-form {
  display: flex;
  flex-direction: column;
  margin-top: var(--numbers-16);
  gap: var(--numbers-14);
}

label {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-6);
}

input,
select {
  padding: var(--numbers-9) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
}

.footer-link {
  font-size: var(--text-size-body);
}
</style>
