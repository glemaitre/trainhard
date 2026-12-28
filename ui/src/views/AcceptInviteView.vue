<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, ApiError, type InvitationPeek } from "../lib/api";
import { currentUser, defaultRouteForUser, loadCurrentUser, logout, startLogin } from "../lib/auth";
import ToggleField from "../components/ToggleField.vue";
import CoachInviteCard from "../components/CoachInviteCard.vue";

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
const claimBlockers = ref<Record<string, number> | null>(null);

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
const isClaim = computed(() => peek.value?.is_claim === true);
const claimWorkoutCount = computed(() => peek.value?.claim_workout_count ?? 0);
const claimWorkoutLabel = computed(
  () =>
    `${claimWorkoutCount.value.toLocaleString("en-US")} ${claimWorkoutCount.value === 1 ? "workout" : "workouts"}`
);
const claimCoachCopy = computed(() =>
  peek.value?.claim_can_manage_integrations
    ? `${coachName.value} stays your coach and keeps managing your integrations. You can change both in settings.`
    : `${coachName.value} stays your coach. You can change this in settings.`
);
const BLOCKER_NAMES: Record<string, [string, string]> = {
  planned_workouts: ["a planned workout", "planned workouts"],
  saved_routes: ["a saved route", "saved routes"],
  threshold_events: ["a threshold event", "threshold events"],
  recovery_days: ["a recovery day", "recovery days"],
  coach_links: ["a coach link", "coach links"],
  trainingpeaks: ["a TrainingPeaks connection", "TrainingPeaks connections"],
  polar: ["a Polar connection", "Polar connections"],
};
const claimBlockedCopy = computed<{ lead: string; advice: string } | null>(() => {
  const blockers = claimBlockers.value;
  if (!blockers) return null;
  const history = `the history ${coachName.value} keeps`;
  const workouts = blockers.workouts ?? 0;
  if (workouts > 0) {
    const label = `${workouts.toLocaleString("en-US")} ${workouts === 1 ? "workout" : "workouts"}`;
    return {
      lead: `Your account holds ${label}, so we cannot replace it with ${history}.`,
      advice: `Nothing was changed. Ask ${coachName.value} to coach your current account instead.`,
    };
  }
  if ((blockers.coach_links ?? 0) > 0) {
    return {
      lead: `Your account is linked to a coach, so we cannot replace it with ${history}.`,
      advice:
        "Nothing was changed. Remove that coach link from the Coaches card in settings to let the claim go through.",
    };
  }
  const [key, count] = Object.entries(blockers)[0] ?? ["data", 1];
  const names = BLOCKER_NAMES[key] ?? ["existing data", "existing data"];
  const described = count === 1 ? names[0] : `${count.toLocaleString("en-US")} ${names[1]}`;
  return {
    lead: `Your account already has ${described}, so we cannot replace it with ${history}.`,
    advice: `Nothing was changed. Ask ${coachName.value} to coach your current account instead.`,
  };
});

let loadSeq = 0;

watch(
  token,
  async (currentToken) => {
    const seq = ++loadSeq;
    loading.value = true;
    error.value = null;
    cancelled.value = false;
    askOpen.value = false;
    claimBlockers.value = null;
    peek.value = null;
    try {
      const result = await api.peekInvitation(currentToken);
      if (seq !== loadSeq) return;
      peek.value = result;
    } catch (e) {
      if (seq !== loadSeq) return;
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
    if (seq === loadSeq) loading.value = false;
  },
  { immediate: true }
);

async function acceptLoggedIn() {
  submitting.value = true;
  error.value = null;
  claimBlockers.value = null;
  try {
    const body =
      isCoachInvitation.value || isClaim.value
        ? { raw_token: token.value }
        : { raw_token: token.value, can_manage_integrations: canManageIntegrations.value };
    const resp = await api.acceptInvitation(body);
    currentUser.value = resp.user;
    if (isClaim.value && resp.user.owned_athlete_id) {
      await router.replace({
        name: "athlete",
        params: { athleteId: resp.user.owned_athlete_id },
      });
      return;
    }
    await router.replace(defaultRouteForUser(resp.user));
  } catch (e) {
    if (e instanceof ApiError && e.status === 409 && e.blockers && Object.keys(e.blockers).length) {
      claimBlockers.value = e.blockers;
    } else {
      error.value = (e as Error).message;
    }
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
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    submitting.value = false;
  }
}

function goToDefaultPage() {
  const user = currentUser.value;
  if (user) void router.replace(defaultRouteForUser(user));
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
      <p v-else-if="error && !peek" class="state-line error" role="alert">{{ error }}</p>
      <template v-else-if="terminalCopy">
        <h1>{{ terminalCopy.title }}</h1>
        <p class="copy">{{ terminalCopy.sentence }}</p>
        <p v-if="askOpen" class="explanation">
          The person who sent this invitation can create a new link. Ask them for a new one.
        </p>
        <div v-if="state !== 'accepted' || currentUser" class="actions">
          <button
            v-if="state !== 'accepted'"
            type="button"
            class="btn-ghost btn-lg"
            @click="askOpen = true"
          >
            Ask for a new one
          </button>
          <button v-else type="button" class="btn-brand" @click="goToDefaultPage">
            Go to Trainhard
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
        <p v-if="error" class="state-line error" role="alert">{{ error }}</p>
        <div class="actions">
          <button type="button" class="btn-ghost btn-lg" @click="askOpen = true">
            Ask for a new one
          </button>
          <button type="button" class="btn-brand" :disabled="submitting" @click="switchAccount">
            Switch account
          </button>
        </div>
      </template>
      <template v-else-if="claimBlockedCopy">
        <h1>You already have training data</h1>
        <p class="copy">{{ claimBlockedCopy.lead }}</p>
        <p class="copy">{{ claimBlockedCopy.advice }}</p>
        <div class="actions">
          <button type="button" class="btn-brand" @click="goToDefaultPage">
            Back to my calendar
          </button>
        </div>
      </template>
      <template v-else-if="peek">
        <template v-if="isClaim">
          <h1>Your training history is ready</h1>
          <p class="copy">
            {{ coachName }} already keeps {{ claimWorkoutLabel }} for you. Claim them to become the
            owner.
          </p>
          <p class="copy">{{ claimCoachCopy }}</p>
        </template>
        <template v-else-if="isCoachInvitation">
          <CoachInviteCard
            :athlete-name="athleteName"
            :can-manage-integrations="peek.can_manage_integrations"
          />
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
          <ToggleField
            v-if="currentUser"
            v-model="canManageIntegrations"
            :title="`Also let ${coachName} manage my integrations`"
            hint="You can change this later in settings."
          />
        </template>
        <p v-if="error" class="state-line error" role="alert">{{ error }}</p>
        <div v-if="currentUser && isClaim" class="actions">
          <button
            type="button"
            class="btn-ghost btn-lg"
            :disabled="submitting"
            @click="declineLoggedIn"
          >
            Not me
          </button>
          <button type="button" class="btn-brand" :disabled="submitting" @click="acceptLoggedIn">
            Claim my history
          </button>
        </div>
        <div v-else-if="currentUser" class="actions">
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
            {{ isClaim ? "Sign in to claim" : "Sign in to accept" }}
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

  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--numbers-12);
  }
}
</style>
