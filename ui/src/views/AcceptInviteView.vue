<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../lib/api";
import { currentUser, defaultRouteForUser, loadCurrentUser, startLogin } from "../lib/auth";

const route = useRoute();
const router = useRouter();
const token = computed(() => String(route.params.token ?? ""));

const peek = ref<{
  kind: string;
  inviter_name: string | null;
  inviter_email: string | null;
  athlete_display: string | null;
  invitee_email: string | null;
  expires_at: string;
  accepted_at: string | null;
  declined_at: string | null;
} | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const submitting = ref(false);

const kindLabel = computed(() => {
  if (!peek.value) return "";
  return peek.value.kind === "coach_invites_athlete"
    ? "Coach invited you to join a workspace"
    : "Athlete invited you to coach their workspace";
});

const state = computed<"accepted" | "declined" | "expired" | "pending">(() => {
  const invite = peek.value;
  if (!invite) return "pending";
  if (invite.accepted_at) return "accepted";
  if (invite.declined_at) return "declined";
  if (new Date(invite.expires_at).getTime() < Date.now()) return "expired";
  return "pending";
});

onMounted(async () => {
  try {
    peek.value = await api.peekInvitation(token.value);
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
    currentUser.value = resp.user;
    await router.replace(defaultRouteForUser(resp.user));
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    submitting.value = false;
  }
}

async function declineLoggedIn() {
  submitting.value = true;
  error.value = null;
  try {
    await api.declineInvitation({ raw_token: token.value });
    if (peek.value) {
      peek.value = { ...peek.value, declined_at: new Date().toISOString() };
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    submitting.value = false;
  }
}

function continueWithIdp() {
  const success = `${window.location.origin}/invite/${token.value}`;
  startLogin(success);
}
</script>

<template>
  <div class="container auth-page">
    <div class="card auth-card">
      <h1>Accept invitation</h1>
      <p v-if="loading" class="text-muted">Loading invitation…</p>
      <p v-else-if="error && !peek" class="error">{{ error }}</p>
      <template v-else-if="peek">
        <p v-if="state === 'accepted'" class="text-muted">This invitation was already accepted.</p>
        <p v-else-if="state === 'declined'" class="text-muted">This invitation was declined.</p>
        <p v-else-if="state === 'expired'" class="text-muted">This invitation has expired.</p>
        <template v-else>
          <p class="text-muted">{{ kindLabel }}</p>
          <dl class="peek-dl">
            <dt>From</dt>
            <dd>{{ peek.inviter_name ?? peek.inviter_email ?? "Unknown" }}</dd>
            <dt>Workspace</dt>
            <dd>{{ peek.athlete_display ?? "Unnamed workspace" }}</dd>
            <dt>Expires</dt>
            <dd>{{ new Date(peek.expires_at).toLocaleString() }}</dd>
          </dl>
          <p v-if="error" class="state-line error">{{ error }}</p>
          <div v-if="currentUser" class="actions">
            <p>
              Signed in as <strong>{{ currentUser.email }}</strong>
            </p>
            <button type="button" class="btn-brand" :disabled="submitting" @click="acceptLoggedIn">
              Accept as {{ currentUser.email }}
            </button>
            <button type="button" class="btn-ghost" :disabled="submitting" @click="declineLoggedIn">
              Decline
            </button>
          </div>
          <div v-else class="actions">
            <button type="button" class="btn-brand" @click="continueWithIdp">
              Sign in to accept
            </button>
          </div>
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

.actions {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}
</style>
