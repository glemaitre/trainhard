<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import {
  api,
  ApiError,
  type CoachTpAthlete,
  type InvitationCreated,
  type InvitationSummary,
} from "../lib/api";
import { currentUser, loadCurrentUser, patchRoles, resolveViewMode } from "../lib/auth";
import WelcomeRoleStep from "../components/WelcomeRoleStep.vue";
import WelcomeNameStep from "../components/WelcomeNameStep.vue";
import WelcomeTpConnectStep from "../components/WelcomeTpConnectStep.vue";
import WelcomeTpChoiceStep from "../components/WelcomeTpChoiceStep.vue";
import WelcomeInviteAthletesStep from "../components/WelcomeInviteAthletesStep.vue";
import InvitationForm from "../components/InvitationForm.vue";

type Step =
  | "role"
  | "name"
  | "rides"
  | "tp-connect"
  | "tp-choice"
  | "tp-conflict"
  | "invite-coach"
  | "coach-tp-intro"
  | "coach-tp-connect"
  | "invite-athletes";

const router = useRouter();

const step = ref<Step>(initialStep());
const conflictBackStep = ref<Step>("tp-connect");

const roleSaving = ref(false);
const roleError = ref<string | null>(null);

const nameSaving = ref(false);
const nameError = ref<string | null>(null);

const tpSaving = ref(false);
const tpError = ref<string | null>(null);
const tpRoster = ref<CoachTpAthlete[]>([]);

const inviteSaving = ref(false);
const inviteError = ref<string | null>(null);
const inviteResult = ref<InvitationCreated | null>(null);
const syncStartError = ref<string | null>(null);

const c2Roster = ref<CoachTpAthlete[]>([]);
const c2RosterLoading = ref(false);
const c2RosterError = ref<string | null>(null);
const c2RosterInviteError = ref<string | null>(null);
const c2SentInvites = ref<InvitationSummary[]>([]);
const c2InvitedTpIds = ref<number[]>([]);
const c2Links = ref<Array<InvitationCreated & { recipient?: string | null }>>([]);
const c2FormResult = ref<InvitationCreated | null>(null);
const c2Submitting = ref(false);
const c2Error = ref<string | null>(null);
const rosterInvitingTpId = ref<number | null>(null);

const greetingName = computed(() => {
  const user = currentUser.value;
  if (!user) return "";
  return user.first_name || (user.email.split("@")[0] ?? "");
});

function initialStep(): Step {
  const user = currentUser.value;
  if (!user || (!user.is_coach && !user.is_athlete)) return "role";
  return resolveViewMode(user) === "athlete" ? "name" : "coach-tp-intro";
}

async function chooseRole(role: "athlete" | "coach") {
  roleSaving.value = true;
  roleError.value = null;
  try {
    await patchRoles({
      is_coach: role === "coach",
      is_athlete: role === "athlete",
    });
    step.value = role === "athlete" ? "name" : "coach-tp-intro";
  } catch (e) {
    roleError.value = (e as Error).message;
  } finally {
    roleSaving.value = false;
  }
}

async function saveName(body: { first_name: string | null; last_name: string | null }) {
  const athleteId = currentUser.value?.owned_athlete_id;
  if (!athleteId) {
    nameError.value = "Your athlete workspace is not ready yet.";
    return;
  }
  nameSaving.value = true;
  nameError.value = null;
  try {
    await api.editAthlete(athleteId, body);
    step.value = "rides";
  } catch (e) {
    nameError.value = (e as Error).message;
  } finally {
    nameSaving.value = false;
  }
}

async function connectOwnTrainingPeaks(tpAthleteId: number) {
  const athleteId = currentUser.value?.owned_athlete_id;
  if (!athleteId) {
    tpError.value = "Your athlete workspace is not ready yet.";
    return;
  }
  conflictBackStep.value = step.value;
  tpSaving.value = true;
  tpError.value = null;
  syncStartError.value = null;
  try {
    await api.connectAthleteTrainingPeaks(athleteId, tpAthleteId);
    void api.syncAthlete(athleteId).catch((e) => {
      syncStartError.value = (e as Error).message;
    });
    step.value = "invite-coach";
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) {
      step.value = "tp-conflict";
    } else {
      tpError.value = (e as Error).message;
    }
  } finally {
    tpSaving.value = false;
  }
}

async function submitAthleteTpCookie(cookie: string) {
  tpError.value = null;
  if (cookie.length < 10) {
    tpError.value = "Paste your Production_tpAuth cookie value.";
    return;
  }
  tpSaving.value = true;
  try {
    await api.setCoachTpCredentials(cookie);
    const roster = await api.getCoachTpAthletes();
    tpRoster.value = roster;
    if (roster.length === 1) {
      await connectOwnTrainingPeaks(roster[0].tp_athlete_id);
    } else if (roster.length > 1) {
      step.value = "tp-choice";
    } else {
      tpError.value = "TrainingPeaks returned no athletes for this account.";
    }
  } catch (e) {
    tpError.value = (e as Error).message;
  } finally {
    tpSaving.value = false;
  }
}

async function submitCoachTpCookie(cookie: string) {
  tpError.value = null;
  if (cookie.length < 10) {
    tpError.value = "Paste your Production_tpAuth cookie value.";
    return;
  }
  tpSaving.value = true;
  try {
    await api.setCoachTpCredentials(cookie);
    await enterInviteAthletes();
  } catch (e) {
    tpError.value = (e as Error).message;
  } finally {
    tpSaving.value = false;
  }
}

async function loadCoachRoster() {
  c2RosterLoading.value = true;
  c2RosterError.value = null;
  try {
    const credentials = await api.getCoachTpCredentials();
    if (!credentials.connected) {
      c2Roster.value = [];
      return;
    }
    c2Roster.value = await api.getCoachTpAthletes();
  } catch (e) {
    c2Roster.value = [];
    c2RosterError.value = (e as Error).message;
  } finally {
    c2RosterLoading.value = false;
  }
}

async function loadSentInvitations() {
  try {
    c2SentInvites.value = await api.listInvitations();
  } catch (e) {
    c2RosterInviteError.value = (e as Error).message;
  }
}

async function enterInviteAthletes() {
  step.value = "invite-athletes";
  c2Error.value = null;
  c2RosterInviteError.value = null;
  c2FormResult.value = null;
  c2Links.value = [];
  c2InvitedTpIds.value = [];
  await Promise.all([loadCoachRoster(), loadSentInvitations()]);
}

async function submitCoachInvitation(payload: { email: string; canManageIntegrations: boolean }) {
  inviteSaving.value = true;
  inviteError.value = null;
  try {
    inviteResult.value = await api.createInvitation({
      kind: "athlete_invites_coach",
      invitee_email: payload.email,
      can_manage_integrations: payload.canManageIntegrations,
    });
  } catch (e) {
    inviteError.value = (e as Error).message;
  } finally {
    inviteSaving.value = false;
  }
}

async function submitAthleteInvitation(payload: { email: string; canManageIntegrations: boolean }) {
  c2Submitting.value = true;
  c2Error.value = null;
  try {
    c2FormResult.value = await api.createInvitation({
      kind: "coach_invites_athlete",
      invitee_email: payload.email,
    });
    await loadSentInvitations();
  } catch (e) {
    c2Error.value = (e as Error).message;
  } finally {
    c2Submitting.value = false;
  }
}

async function inviteRosterEntry(entry: CoachTpAthlete) {
  if (rosterInvitingTpId.value !== null) return;
  c2RosterInviteError.value = null;
  rosterInvitingTpId.value = entry.tp_athlete_id;
  try {
    const body = entry.email
      ? { kind: "coach_invites_athlete" as const, invitee_email: entry.email }
      : { kind: "coach_invites_athlete" as const };
    const created = await api.createInvitation(body);
    c2Links.value = [...c2Links.value, { ...created, recipient: entry.email ?? null }];
    if (entry.email) await loadSentInvitations();
    else c2InvitedTpIds.value = [...c2InvitedTpIds.value, entry.tp_athlete_id];
  } catch (e) {
    c2RosterInviteError.value = (e as Error).message;
  } finally {
    rosterInvitingTpId.value = null;
  }
}

async function goAthleteHome() {
  const athleteId = currentUser.value?.owned_athlete_id;
  if (athleteId) {
    await router.push({ name: "athlete", params: { athleteId } });
    return;
  }
  await loadCurrentUser();
  const next = currentUser.value?.owned_athlete_id;
  if (next) await router.push({ name: "athlete", params: { athleteId: next } });
}

async function goAthletes() {
  await router.push({ name: "athletes" });
}

onMounted(async () => {
  if (!currentUser.value) {
    await loadCurrentUser();
  }
  step.value = initialStep();
  const user = currentUser.value;
  if (step.value === "name" && user && !user.owned_athlete_id) {
    try {
      await patchRoles({ is_athlete: true, is_coach: user.is_coach });
    } catch (e) {
      nameError.value = (e as Error).message;
    }
  }
});
</script>

<template>
  <div class="container welcome-page">
    <div class="card welcome-card">
      <WelcomeRoleStep
        v-if="step === 'role'"
        :greeting-name="greetingName"
        :saving="roleSaving"
        :error="roleError"
        @choose="chooseRole"
      />
      <WelcomeNameStep
        v-else-if="step === 'name'"
        :first-name="currentUser?.first_name"
        :last-name="currentUser?.last_name"
        :saving="nameSaving"
        :error="nameError"
        @save="saveName"
      />
      <section v-else-if="step === 'rides'" class="welcome-section">
        <h1>Where are your rides?</h1>
        <div class="rides-tiles">
          <div class="rides-tile">
            <div class="tile-main">
              <span class="tile-name">TrainingPeaks</span>
              <span class="tile-sub">Rides and FIT files</span>
            </div>
            <button type="button" class="btn-brand" @click="step = 'tp-connect'">Connect</button>
          </div>
        </div>
        <div class="step-actions end">
          <button type="button" class="btn-ghost btn-lg" @click="step = 'invite-coach'">
            Skip for now
          </button>
        </div>
      </section>
      <section v-else-if="step === 'coach-tp-intro'" class="welcome-section">
        <h1>Do your athletes use TrainingPeaks?</h1>
        <p class="copy">
          Connect your coach account to pick athletes from your roster. Nothing is imported.
        </p>
        <div class="step-actions end">
          <button type="button" class="btn-ghost btn-lg" @click="enterInviteAthletes">
            Skip for now
          </button>
          <button type="button" class="btn-brand" @click="step = 'coach-tp-connect'">
            Connect TrainingPeaks
          </button>
        </div>
        <p class="note">Optional. A coach can work without TrainingPeaks.</p>
      </section>
      <WelcomeTpConnectStep
        v-else-if="step === 'tp-connect'"
        :saving="tpSaving"
        :error="tpError"
        @submit="submitAthleteTpCookie"
        @back="
          tpError = null;
          step = 'rides';
        "
      />
      <WelcomeTpConnectStep
        v-else-if="step === 'coach-tp-connect'"
        :saving="tpSaving"
        :error="tpError"
        @submit="submitCoachTpCookie"
        @back="
          tpError = null;
          step = 'coach-tp-intro';
        "
      />
      <WelcomeTpChoiceStep
        v-else-if="step === 'tp-choice'"
        :athletes="tpRoster"
        :saving="tpSaving"
        :error="tpError"
        @choose="connectOwnTrainingPeaks"
        @back="
          tpError = null;
          step = 'tp-connect';
        "
      />
      <section v-else-if="step === 'tp-conflict'" class="welcome-section">
        <h1>A coach already keeps this TrainingPeaks history</h1>
        <p class="copy">
          Ask your coach for a claim link. It gives you the existing history instead of a second
          copy.
        </p>
        <div class="step-actions between">
          <button type="button" class="btn-ghost btn-lg" @click="step = conflictBackStep">
            Back
          </button>
          <button type="button" class="btn-brand" @click="step = 'invite-coach'">
            Continue without rides
          </button>
        </div>
      </section>
      <section v-else-if="step === 'invite-coach'" class="welcome-section">
        <h1>Do you have a coach?</h1>
        <p v-if="syncStartError" class="form-error sync-error" role="alert">{{ syncStartError }}</p>
        <InvitationForm
          kind="athlete_invites_coach"
          :submitting="inviteSaving"
          :error="inviteError"
          :result="inviteResult"
          @submit="submitCoachInvitation"
        />
        <p class="note">
          Optional. The permission starts off. After this step you get a link to copy.
        </p>
        <div class="step-actions end">
          <button
            v-if="!inviteResult"
            type="button"
            class="btn-ghost btn-lg"
            @click="goAthleteHome"
          >
            Skip for now
          </button>
          <button v-else type="button" class="btn-brand" @click="goAthleteHome">Done</button>
        </div>
      </section>
      <WelcomeInviteAthletesStep
        v-else-if="step === 'invite-athletes'"
        :roster="c2Roster"
        :roster-loading="c2RosterLoading"
        :roster-error="c2RosterError"
        :sent-invites="c2SentInvites"
        :invited-tp-ids="c2InvitedTpIds"
        :inviting-tp-id="rosterInvitingTpId"
        :links="c2Links"
        :result="c2FormResult"
        :submitting="c2Submitting"
        :error="c2Error"
        :roster-invite-error="c2RosterInviteError"
        @submit="submitAthleteInvitation"
        @invite="inviteRosterEntry"
        @skip="goAthletes"
        @done="goAthletes"
      />
    </div>
  </div>
</template>

<style scoped>
.welcome-page {
  max-width: 640px;
  margin: var(--numbers-32) auto;

  .welcome-card {
    padding: var(--numbers-24);
  }

  .welcome-section {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-16);

    h1 {
      margin: 0;
      font-size: var(--text-size-page-title);
      letter-spacing: var(--tracking-tight);
    }

    .copy {
      margin: 0;
      color: var(--content-secondary);
      font-size: var(--text-size-body);
      line-height: var(--line-height-body);
    }

    .note {
      margin: 0;
      color: var(--content-tertiary);
      font-size: var(--text-size-supporting);
    }

    .form-error {
      margin: 0;
      color: var(--content-negative);
      font-size: var(--text-size-supporting);
    }

    .rides-tiles {
      display: flex;
      flex-direction: column;
      gap: var(--numbers-12);
    }

    .rides-tile {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: var(--numbers-14) var(--numbers-16);
      border: var(--stroke-width-md) solid var(--border-primary);
      border-radius: var(--radius-md);
      background: var(--background-primary);
      gap: var(--numbers-12);
    }

    .tile-main {
      display: flex;
      flex-direction: column;
      gap: var(--numbers-4);
    }

    .tile-name {
      font-size: var(--text-size-card-title);
      font-weight: var(--font-weight-semibold);
    }

    .tile-sub {
      color: var(--content-tertiary);
      font-size: var(--text-size-supporting);
    }

    .step-actions {
      display: flex;
      align-items: center;
      gap: var(--numbers-12);

      &.end {
        justify-content: flex-end;
      }

      &.between {
        justify-content: space-between;
      }
    }
  }
}
</style>
