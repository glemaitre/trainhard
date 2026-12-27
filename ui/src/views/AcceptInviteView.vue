<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, ApiError, type InvitationPeek } from "../lib/api";
import { currentUser, defaultRouteForUser, loadCurrentUser, logout, startLogin } from "../lib/auth";

const route = useRoute();
const router = useRouter();
const token = computed(() => String(route.params.token ?? ""));

const peek = ref<InvitationPeek | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const cancelled = ref(false);
const submitting = ref(false);
const canManageIntegrations = ref(false);
const askOpen = ref(false);

const state = computed<"accepted" | "declined" | "expired" | "cancelled" | "pending">(() => {
  if (cancelled.value) return "cancelled";
  const invite = peek.value;
  if (!invite) return "pending";
  if (invite.accepted_at) return "accepted";
  if (invite.declined_at) return "declined";
  if (new Date(invite.expires_at).getTime() < Date.now()) return "expired";
  return "pending";
});

const terminalCopy = computed<{ title: string; sentence: string } | null>(() => {
  switch (state.value) {
    case "accepted":
      return {
        title: "This invitation was already accepted",
        sentence: "This link has already been used.",
      };
    case "declined":
      return {
        title: "This invitation was declined",
        sentence: "The invitation was declined and can no longer be accepted.",
      };
    case "expired":
      return {
        title: "This invitation has expired",
        sentence: "This link is no longer valid. Ask the person who sent it for a new one.",
      };
    case "cancelled":
      return {
        title: "This invitation was cancelled",
        sentence: "The person who sent it cancelled this link.",
      };
    default:
      return null;
  }
});

const wrongAccount = computed(() => {
  const invite = peek.value;
  const user = currentUser.value;
  return (
    state.value === "pending" &&
    user != null &&
    invite?.invitee_email != null &&
    invite.invitee_email.toLowerCase() !== user.email.toLowerCase()
  );
});

const coachName = computed(
  () => peek.value?.inviter_name ?? peek.value?.inviter_email ?? "A coach"
);
const athleteName = computed(
  () =>
    peek.value?.athlete_display ??
    peek.value?.inviter_name ??
    peek.value?.inviter_email ??
    "The athlete"
);
const isCoachInvitation = computed(() => peek.value?.kind === "athlete_invites_coach");

onMounted(async () => {
  try {
    peek.value = await api.peekInvitation(token.value);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) {
      cancelled.value = true;
    } else {
      error.value = (e as Error).message;
    }
    loading.value = false;
    return;
  }
  try {
    await loadCurrentUser();
  } catch {
    /* the page still renders for a signed-out visitor */
  }
  loading.value = false;
});

async function acceptLoggedIn() {
  submitting.value = true;
  error.value = null;
  try {
    const body = isCoachInvitation.value
      ? { raw_token: token.value }
      : { raw_token: token.value, can_manage_integrations: canManageIntegrations.value };
    const resp = await api.acceptInvitation(body);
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

async function switchAccount() {
  submitting.value = true;
  error.value = null;
  try {
    await logout();
    startLogin(`${window.location.origin}/invite/${token.value}`);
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
      <p v-if="loading" class="state-line">Loading invitation…</p>
      <p v-else-if="error && !peek" class="state-line error">{{ error }}</p>
      <template v-else-if="terminalCopy">
        <h1>{{ terminalCopy.title }}</h1>
        <p class="copy">{{ terminalCopy.sentence }}</p>
        <p v-if="askOpen" class="explanation">
          The person who sent this invitation can create a new link. Ask them for a new one.
        </p>
        <div v-if="state !== 'accepted'" class="actions">
          <button type="button" class="btn-ghost btn-lg" @click="askOpen = true">
            Ask for a new one
          </button>
        </div>
      </template>
      <template v-else-if="wrongAccount">
        <h1>This invitation is for another address</h1>
        <p class="copy">
          It was sent to {{ peek?.invitee_email }}. You are signed in as {{ currentUser?.email }}.
        </p>
        <p v-if="askOpen" class="explanation">
          The person who sent this invitation can create a new link. Ask them for a new one.
        </p>
        <p v-if="error" class="state-line error">{{ error }}</p>
        <div class="actions">
          <button type="button" class="btn-ghost btn-lg" @click="askOpen = true">
            Ask for a new one
          </button>
          <button type="button" class="btn-brand" :disabled="submitting" @click="switchAccount">
            Switch account
          </button>
        </div>
      </template>
      <template v-else-if="peek">
        <template v-if="isCoachInvitation">
          <h1>{{ athleteName }} wants you as a coach</h1>
          <p class="copy">You will be able to:</p>
          <ul class="abilities">
            <li>See rides, fitness, and recovery</li>
            <li>Plan workouts and edit thresholds</li>
            <li v-if="peek.can_manage_integrations">Manage integrations</li>
          </ul>
        </template>
        <template v-else>
          <h1>{{ coachName }} wants to coach you</h1>
          <p v-if="peek.inviter_email && peek.inviter_name" class="email">
            {{ peek.inviter_email }}
          </p>
          <p class="copy">
            If you accept, {{ coachName }} can see your rides, fitness, and recovery, and plan your
            workouts.
          </p>
          <label v-if="currentUser" class="toggle-field">
            <input v-model="canManageIntegrations" type="checkbox" />
            <span class="toggle-text">
              <span class="toggle-title">Also let {{ coachName }} manage my integrations</span>
              <span class="toggle-hint">You can change this later in settings.</span>
            </span>
          </label>
        </template>
        <p v-if="error" class="state-line error">{{ error }}</p>
        <div v-if="currentUser" class="actions">
          <button
            type="button"
            class="btn-ghost btn-lg"
            :disabled="submitting"
            @click="declineLoggedIn"
          >
            Decline
          </button>
          <button type="button" class="btn-brand" :disabled="submitting" @click="acceptLoggedIn">
            {{ isCoachInvitation ? "Accept" : `Accept ${coachName}` }}
          </button>
        </div>
        <div v-else class="actions">
          <button type="button" class="btn-brand" @click="continueWithIdp">
            Sign in to accept
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  max-width: 480px;
  margin: var(--numbers-48) auto;

  .auth-card {
    display: flex;
    flex-direction: column;
    padding: var(--numbers-24);
    gap: var(--numbers-16);
  }

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .copy,
  .email,
  .explanation,
  .state-line {
    margin: 0;
  }

  .copy {
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    line-height: var(--line-height-body);
  }

  .email,
  .state-line {
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  .explanation {
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .state-line.error {
    color: var(--content-negative);
  }

  .abilities {
    display: flex;
    flex-direction: column;
    padding-left: var(--numbers-20);
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    gap: var(--numbers-4);
  }

  .toggle-field {
    display: flex;
    align-items: flex-start;
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    gap: var(--numbers-10);
  }

  .toggle-field input {
    margin-top: var(--numbers-2);
  }

  .toggle-text {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-2);
  }

  .toggle-title {
    color: var(--content-primary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
  }

  .toggle-hint {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--numbers-12);
  }
}
</style>
