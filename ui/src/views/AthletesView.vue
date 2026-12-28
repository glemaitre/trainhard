<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import {
  api,
  type Athlete,
  type CoachTpAthlete,
  type InvitationSummary,
  type ReceivedInvitation,
} from "../lib/api";
import { currentUser } from "../lib/auth";
import { invitationStatus } from "../lib/invitations";
import { clearCrumb } from "../composables/useBreadcrumb";
import { fmtWatts } from "../lib/format";
import CoachInviteCard from "../components/CoachInviteCard.vue";
import CopyLink from "../components/CopyLink.vue";
import WelcomeInviteAthletesStep from "../components/WelcomeInviteAthletesStep.vue";
import { withBusyAction } from "./useCoaching";
import { useRosterInvites } from "./useRosterInvites";

const athletes = ref<Athlete[]>([]);
const invitations = ref<InvitationSummary[]>([]);
const received = ref<ReceivedInvitation[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const {
  rosterInvitingTpId,
  rosterInviteError,
  rosterLinks,
  invitedTpIds,
  formResult: inviteResult,
  formRecipient: inviteRecipient,
  formSubmitting: inviteSubmitting,
  formError: inviteError,
  inviteRosterEntry,
  submitInvitation: submitRosterInvitation,
  clearFormResult,
  doneRosterInvite,
} = useRosterInvites(async () => {
  invitations.value = await api.listInvitations();
});

const inviteOpen = ref(false);
const actionError = ref<string | null>(null);
const busyId = ref<string | null>(null);
const claimLinkBusyId = ref<string | null>(null);
const claimLinks = ref<Record<string, string>>({});
const replacedLinks = ref<Record<string, string>>({});
const roster = ref<CoachTpAthlete[]>([]);
const rosterLoading = ref(false);
const rosterError = ref<string | null>(null);
const rosterConnected = ref(false);

const waitingInvites = computed(() =>
  invitations.value.filter(
    (invite) => invite.kind === "coach_invites_athlete" && !invite.accepted_at
  )
);
const coachRequests = computed(() =>
  received.value.filter((invite) => invite.kind === "athlete_invites_coach")
);

onMounted(async () => {
  clearCrumb();
  try {
    const [athleteRows, sent, inbox] = await Promise.all([
      api.athletes(),
      api.listInvitations(),
      api.listReceivedInvitations(),
    ]);
    athletes.value = athleteRows;
    invitations.value = sent;
    received.value = inbox;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
});

function fullName(a: Athlete): string {
  return [a.first_name, a.last_name].filter(Boolean).join(" ") || "Unnamed athlete";
}

function initials(a: Athlete): string {
  const f = a.first_name?.[0] ?? "";
  const l = a.last_name?.[0] ?? "";
  return (f + l).toUpperCase() || "?";
}

function hasTriage(a: Athlete): boolean {
  return a.last_ride_day != null || a.ftp_watts != null || a.ctl != null || a.tsb != null;
}

function fmtTriageNumber(value: number | null | undefined): string {
  return value == null ? "—" : value.toFixed(1);
}

function fmtTsb(value: number | null | undefined): string {
  if (value == null) return "—";
  const rounded = Math.round(value * 10) / 10;
  const text = rounded.toFixed(1);
  return rounded > 0 ? `+${text}` : text;
}

function triageTone(value: number | null | undefined): "positive" | "negative" | "" {
  if (value == null) return "";
  const rounded = Math.round(value * 10) / 10;
  if (rounded > 0) return "positive";
  if (rounded < 0) return "negative";
  return "";
}

function fmtLastRide(iso: string | null | undefined): string {
  if (!iso) return "—";
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return iso;
  const at = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  const sameYear = at.getFullYear() === new Date().getFullYear();
  return at.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(sameYear ? {} : { year: "numeric" }),
  });
}

function requestName(request: ReceivedInvitation): string {
  return request.athlete_display ?? request.inviter_name ?? request.inviter_email ?? "The athlete";
}

function isClaimInvite(invite: InvitationSummary): boolean {
  return invite.kind === "coach_invites_athlete" && invite.athlete_id != null;
}

function claimInviteLabel(invite: InvitationSummary): string {
  const name = invite.athlete_display ?? invite.invitee_email ?? "an athlete";
  return `Claim link for ${name} · ${invitationStatus(invite)}`;
}

function pendingClaimFor(a: Athlete): InvitationSummary | undefined {
  const now = Date.now();
  return invitations.value.find(
    (invite) =>
      invite.kind === "coach_invites_athlete" &&
      invite.athlete_id === a.athlete_id &&
      !invite.accepted_at &&
      !invite.declined_at &&
      new Date(invite.expires_at).getTime() > now
  );
}

async function loadRoster() {
  rosterLoading.value = true;
  rosterError.value = null;
  try {
    const credentials = await api.getCoachTpCredentials();
    if (!credentials.connected) {
      roster.value = [];
      rosterConnected.value = false;
      return;
    }
    rosterConnected.value = true;
    roster.value = await api.getCoachTpAthletes();
  } catch (e) {
    roster.value = [];
    rosterError.value = (e as Error).message;
  } finally {
    rosterLoading.value = false;
  }
}

async function toggleInvite() {
  if (inviteResult.value) {
    inviteResult.value = null;
    inviteRecipient.value = "";
  }
  inviteOpen.value = !inviteOpen.value;
  if (inviteOpen.value) await loadRoster();
}

async function submitInvitation(payload: { email: string; canManageIntegrations: boolean }) {
  await submitRosterInvitation(payload);
  if (inviteResult.value) inviteOpen.value = false;
}

async function refreshClaimLink(a: Athlete, invite: InvitationSummary) {
  await withBusyAction(claimLinkBusyId, a.athlete_id, actionError, async () => {
    const created = await api.replaceInvitationLink(invite.id);
    claimLinks.value = { ...claimLinks.value, [a.athlete_id]: created.accept_url };
    invitations.value = invitations.value.map((row) =>
      row.id === invite.id ? { ...row, expires_at: created.expires_at } : row
    );
  });
}

async function sendClaimLink(a: Athlete) {
  await withBusyAction(claimLinkBusyId, a.athlete_id, actionError, async () => {
    const created = await api.createInvitation({
      kind: "coach_invites_athlete",
      athlete_id: a.athlete_id,
    });
    claimLinks.value = { ...claimLinks.value, [a.athlete_id]: created.accept_url };
    invitations.value = await api.listInvitations();
  });
}

function newClaimLink(a: Athlete) {
  const pending = pendingClaimFor(a);
  if (pending) void refreshClaimLink(a, pending);
}

function doneInvitation() {
  clearFormResult();
}

async function newLink(invite: InvitationSummary) {
  await withBusyAction(busyId, invite.id, actionError, async () => {
    const created = await api.replaceInvitationLink(invite.id);
    replacedLinks.value = { ...replacedLinks.value, [invite.id]: created.accept_url };
    invitations.value = invitations.value.map((row) =>
      row.id === invite.id ? { ...row, expires_at: created.expires_at } : row
    );
  });
}

async function removeInvitation(invite: InvitationSummary) {
  await withBusyAction(busyId, invite.id, actionError, async () => {
    await api.deleteInvitation(invite.id);
    invitations.value = invitations.value.filter((row) => row.id !== invite.id);
  });
}

async function acceptRequest(request: ReceivedInvitation) {
  await withBusyAction(busyId, request.id, actionError, async () => {
    const resp = await api.acceptInvitationById(request.id, false);
    currentUser.value = resp.user;
    received.value = received.value.filter((row) => row.id !== request.id);
    athletes.value = await api.athletes();
  });
}

async function declineRequest(request: ReceivedInvitation) {
  await withBusyAction(busyId, request.id, actionError, async () => {
    await api.declineInvitationById(request.id);
    received.value = received.value.filter((row) => row.id !== request.id);
  });
}
</script>

<template>
  <div class="container athletes-home">
    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error" role="alert">{{ error }}</p>

    <template v-else>
      <section class="athletes-section">
        <header class="page-header">
          <h1>Your athletes</h1>
          <button type="button" class="btn-brand" :aria-expanded="inviteOpen" @click="toggleInvite">
            Invite athlete
          </button>
        </header>

        <p v-if="athletes.length === 0" class="text-muted">No athletes yet.</p>
        <ul v-else class="athlete-list">
          <li v-for="a in athletes" :key="a.athlete_id" class="athlete-row">
            <div class="avatar" aria-hidden="true">{{ initials(a) }}</div>
            <div class="meta">
              <div class="name">{{ fullName(a) }}</div>
              <template v-if="a.has_owner === false">
                <div class="sub text-muted">Imported, no account yet</div>
                <div v-if="claimLinks[a.athlete_id]" class="claim-link">
                  <CopyLink :url="claimLinks[a.athlete_id]" />
                </div>
              </template>
              <template v-else>
                <div class="sub text-muted">{{ a.email ?? "" }}</div>
                <div class="count">{{ a.workout_count }} workouts synced</div>
              </template>
              <div v-if="hasTriage(a)" class="triage">
                <span class="triage-item">
                  <span class="triage-label">FTP</span>
                  <span class="triage-value">{{ fmtWatts(a.ftp_watts) }}</span>
                </span>
                <span class="triage-item">
                  <span class="triage-label">Fitness</span>
                  <span class="triage-value">{{ fmtTriageNumber(a.ctl) }}</span>
                </span>
                <span class="triage-item">
                  <span class="triage-label">Form</span>
                  <span class="triage-value" :class="triageTone(a.tsb)">{{ fmtTsb(a.tsb) }}</span>
                </span>
                <span class="triage-item">
                  <span class="triage-label">Last ride</span>
                  <span class="triage-value">{{ fmtLastRide(a.last_ride_day) }}</span>
                </span>
              </div>
            </div>
            <div class="row-actions">
              <template v-if="a.has_owner === false">
                <button
                  v-if="!pendingClaimFor(a)"
                  type="button"
                  class="link-button"
                  :disabled="claimLinkBusyId === a.athlete_id"
                  @click="sendClaimLink(a)"
                >
                  Send claim link
                </button>
                <button
                  v-else
                  type="button"
                  class="link-button"
                  :disabled="claimLinkBusyId === a.athlete_id"
                  @click="newClaimLink(a)"
                >
                  New link
                </button>
              </template>
              <RouterLink
                :to="{ name: 'athlete', params: { athleteId: a.athlete_id } }"
                class="btn-brand open-link"
              >
                Open
                <i class="fa-solid fa-chevron-right" aria-hidden="true" />
              </RouterLink>
            </div>
          </li>
        </ul>

        <div v-if="inviteOpen && !inviteResult" class="invite-panel">
          <WelcomeInviteAthletesStep
            :roster="roster"
            :roster-loading="rosterLoading"
            :roster-error="rosterError"
            :sent-invites="invitations"
            :invited-tp-ids="invitedTpIds"
            :inviting-tp-id="rosterInvitingTpId"
            :links="rosterLinks"
            :result="null"
            :submitting="inviteSubmitting"
            :error="inviteError"
            :roster-invite-error="rosterInviteError"
            :show-skip="false"
            :heading-level="2"
            @submit="submitInvitation"
            @invite="inviteRosterEntry"
            @done="
              doneRosterInvite();
              inviteOpen = false;
            "
          >
            <template #roster-empty>
              <p v-if="!rosterConnected" class="state-line">
                TrainingPeaks is not connected.
                <RouterLink to="/coach/profile">Connect it on your coach profile</RouterLink>.
              </p>
              <p v-else class="state-line">No athletes returned from TrainingPeaks.</p>
            </template>
          </WelcomeInviteAthletesStep>
        </div>

        <article v-if="inviteResult" class="invite-created">
          <h3>Invitation for {{ inviteRecipient }}</h3>
          <p>
            They will see it in Trainhard if they have an account. Otherwise, send them this link.
          </p>
          <p class="label">Link, valid for 7 days</p>
          <CopyLink :url="inviteResult.accept_url" />
          <div class="created-actions">
            <button type="button" class="btn-ghost btn-lg" @click="doneInvitation">Done</button>
          </div>
        </article>
      </section>

      <section class="athletes-section">
        <h2>Waiting for an answer</h2>
        <p v-if="waitingInvites.length === 0" class="text-muted">No pending invitations.</p>
        <ul v-else class="waiting-list">
          <li v-for="invite in waitingInvites" :key="invite.id" class="waiting-row">
            <div class="waiting-main">
              <template v-if="isClaimInvite(invite)">
                <span class="name">{{ claimInviteLabel(invite) }}</span>
              </template>
              <template v-else>
                <span class="name">{{ invite.invitee_email ?? "Open invitation" }}</span>
                <span class="sub text-muted">{{ invitationStatus(invite) }}</span>
              </template>
            </div>
            <div v-if="!invite.declined_at" class="row-actions">
              <button
                type="button"
                class="btn-ghost"
                :disabled="busyId === invite.id"
                @click="newLink(invite)"
              >
                New link
              </button>
              <button
                type="button"
                class="btn-ghost"
                :disabled="busyId === invite.id"
                @click="removeInvitation(invite)"
              >
                Cancel
              </button>
            </div>
            <button
              v-else
              type="button"
              class="btn-ghost"
              :disabled="busyId === invite.id"
              @click="removeInvitation(invite)"
            >
              Remove
            </button>
            <CopyLink v-if="replacedLinks[invite.id]" :url="replacedLinks[invite.id]" />
          </li>
        </ul>
        <p v-if="actionError" class="error" role="alert">{{ actionError }}</p>
      </section>

      <section v-if="coachRequests.length" class="athletes-section">
        <h2>Requests</h2>
        <ul class="request-list">
          <li v-for="request in coachRequests" :key="request.id" class="request-card">
            <CoachInviteCard
              :athlete-name="requestName(request)"
              :can-manage-integrations="request.can_manage_integrations"
              heading-tag="h3"
            >
              <div class="row-actions">
                <button
                  type="button"
                  class="btn-ghost btn-lg"
                  :disabled="busyId === request.id"
                  @click="declineRequest(request)"
                >
                  Decline
                </button>
                <button
                  type="button"
                  class="btn-brand"
                  :disabled="busyId === request.id"
                  @click="acceptRequest(request)"
                >
                  Accept
                </button>
              </div>
            </CoachInviteCard>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.athletes-home {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-24);

  .state-line {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  h2 {
    margin: 0;
    font-size: var(--text-size-section-title);
  }

  h3 {
    margin: 0;
    font-size: var(--text-size-workout-title);
  }
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-12);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }
}

.athletes-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.athlete-list,
.waiting-list,
.request-list {
  display: flex;
  flex-direction: column;
  padding: 0;
  margin: 0;
  gap: var(--numbers-10);
  list-style: none;
}

.athlete-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  padding: var(--numbers-14) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  gap: var(--numbers-12);
}

.avatar {
  display: flex;
  width: var(--numbers-40);
  height: var(--numbers-40);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  background: var(--background-brand-gradient);
  color: var(--content-on-brand);
  font-weight: var(--font-weight-bold);
}

.meta,
.waiting-main {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: var(--numbers-2);
}

.claim-link {
  margin-top: var(--numbers-6);
}

.name {
  font-weight: var(--font-weight-semibold);
  overflow-wrap: anywhere;
}

.sub {
  font-size: var(--text-size-control);
  overflow-wrap: anywhere;
}

.count {
  color: var(--content-tertiary);
  font-size: var(--text-size-compact);
  font-weight: var(--font-weight-medium);
}

.triage {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  margin-top: var(--numbers-4);
  color: var(--content-secondary);
  font-family: var(--font-family-mono);
  font-size: var(--text-size-caption);
  font-variant-numeric: tabular-nums;
  gap: var(--numbers-4) var(--numbers-12);
  line-height: var(--line-height-copy-tight);
}

.triage-item {
  display: inline-flex;
  align-items: baseline;
  gap: var(--numbers-4);
  white-space: nowrap;
}

.triage-label {
  color: var(--content-tertiary);
  font-size: var(--text-size-micro);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.triage-value.positive {
  color: var(--content-positive);
}

.triage-value.negative {
  color: var(--content-negative);
}

.invite-panel,
.invite-created {
  padding: var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.invite-created {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);

  p {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .label {
    color: var(--content-tertiary);
    font-weight: var(--font-weight-semibold);
  }
}

.created-actions {
  display: flex;
}

.waiting-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  padding: var(--numbers-12) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  gap: var(--numbers-12);
}

.row-actions {
  display: flex;
  flex-shrink: 0;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-8);
}

.open-link {
  display: inline-flex;
  align-items: center;
  padding: calc(var(--numbers-8) - var(--stroke-width-md)) var(--numbers-14);
  gap: var(--numbers-4);
  text-decoration: none;
}

.open-link:hover {
  text-decoration: none;
}

.link-button {
  padding: var(--numbers-8) var(--numbers-4);
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
  text-decoration: underline;
  text-underline-offset: var(--numbers-2);
}

.link-button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.link-button:hover:not(:disabled) {
  color: var(--content-primary);
}

@media (width <= 640px) {
  .row-actions {
    width: 100%;
    justify-content: flex-end;
  }
}

.request-card {
  padding: var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.error {
  margin: 0;
  color: var(--content-negative);
}
</style>
