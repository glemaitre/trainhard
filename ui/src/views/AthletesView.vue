<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import {
  api,
  type Athlete,
  type InvitationCreated,
  type InvitationSummary,
  type ReceivedInvitation,
} from "../lib/api";
import { currentUser } from "../lib/auth";
import { clearCrumb } from "../composables/useBreadcrumb";
import CopyLink from "../components/CopyLink.vue";
import InvitationForm from "../components/InvitationForm.vue";

const athletes = ref<Athlete[]>([]);
const invitations = ref<InvitationSummary[]>([]);
const received = ref<ReceivedInvitation[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const invitesError = ref<string | null>(null);
const inviteOpen = ref(false);
const inviteSubmitting = ref(false);
const inviteError = ref<string | null>(null);
const inviteResult = ref<InvitationCreated | null>(null);
const inviteRecipient = ref("");
const actionError = ref<string | null>(null);
const busyId = ref<string | null>(null);
const replacedLinks = ref<Record<string, string>>({});

const waitingInvites = computed(() =>
  invitations.value.filter(
    (invite) => invite.kind === "coach_invites_athlete" && !invite.athlete_id && !invite.accepted_at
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
  return [a.first_name, a.last_name].filter(Boolean).join(" ") || `Athlete #${a.athlete_id}`;
}

function initials(a: Athlete): string {
  const f = a.first_name?.[0] ?? "";
  const l = a.last_name?.[0] ?? "";
  return (f + l).toUpperCase() || "?";
}

function requestName(request: ReceivedInvitation): string {
  return request.athlete_display ?? request.inviter_name ?? request.inviter_email ?? "The athlete";
}

function inviteStatus(invite: InvitationSummary): string {
  if (invite.declined_at) return "Declined";
  const remaining = new Date(invite.expires_at).getTime() - Date.now();
  if (remaining <= 0) return "Expired";
  const days = Math.max(1, Math.ceil(remaining / 86_400_000));
  return `Expires in ${days} ${days === 1 ? "day" : "days"}`;
}

async function submitInvitation(payload: { email: string; canManageIntegrations: boolean }) {
  inviteSubmitting.value = true;
  inviteError.value = null;
  inviteResult.value = null;
  try {
    inviteRecipient.value = payload.email;
    inviteResult.value = await api.createInvitation({
      kind: "coach_invites_athlete",
      invitee_email: payload.email,
    });
    inviteOpen.value = false;
    invitations.value = await api.listInvitations();
  } catch (e) {
    inviteError.value = (e as Error).message;
  } finally {
    inviteSubmitting.value = false;
  }
}

function doneInvitation() {
  inviteResult.value = null;
  inviteRecipient.value = "";
}

async function withBusy(id: string, action: () => Promise<void>) {
  if (busyId.value === id) return;
  busyId.value = id;
  actionError.value = null;
  try {
    await action();
  } catch (e) {
    actionError.value = (e as Error).message;
  } finally {
    if (busyId.value === id) busyId.value = null;
  }
}

async function newLink(invite: InvitationSummary) {
  await withBusy(invite.id, async () => {
    const created = await api.replaceInvitationLink(invite.id);
    replacedLinks.value = { ...replacedLinks.value, [invite.id]: created.accept_url };
    invitations.value = invitations.value.map((row) =>
      row.id === invite.id ? { ...row, expires_at: created.expires_at } : row
    );
  });
}

async function removeInvitation(invite: InvitationSummary) {
  await withBusy(invite.id, async () => {
    await api.deleteInvitation(invite.id);
    invitations.value = invitations.value.filter((row) => row.id !== invite.id);
  });
}

async function acceptRequest(request: ReceivedInvitation) {
  await withBusy(request.id, async () => {
    const resp = await api.acceptInvitationById(request.id, false);
    currentUser.value = resp.user;
    received.value = received.value.filter((row) => row.id !== request.id);
    athletes.value = await api.athletes();
  });
}

async function declineRequest(request: ReceivedInvitation) {
  await withBusy(request.id, async () => {
    await api.declineInvitationById(request.id);
    received.value = received.value.filter((row) => row.id !== request.id);
  });
}
</script>

<template>
  <div class="container athletes-home">
    <header class="page-header">
      <h1>Your athletes</h1>
    </header>

    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error">{{ error }}</p>

    <template v-else>
      <section class="athletes-section">
        <div class="section-header">
          <h2>Your athletes</h2>
          <button
            type="button"
            class="btn-brand"
            :aria-expanded="inviteOpen"
            @click="inviteOpen = !inviteOpen"
          >
            Invite athlete
          </button>
        </div>

        <p v-if="athletes.length === 0" class="text-muted">No athletes yet.</p>
        <ul v-else class="athlete-list">
          <li v-for="a in athletes" :key="a.athlete_id" class="athlete-row">
            <div class="avatar">{{ initials(a) }}</div>
            <div class="meta">
              <div class="name">{{ fullName(a) }}</div>
              <div class="sub text-muted">{{ a.email ?? "" }}</div>
              <div class="count">{{ a.workout_count }} workouts synced</div>
            </div>
            <RouterLink
              :to="{ name: 'athlete', params: { athleteId: a.athlete_id } }"
              class="btn-ghost btn-lg"
            >
              Open
            </RouterLink>
          </li>
        </ul>

        <div v-if="inviteOpen && !inviteResult" class="invite-panel">
          <InvitationForm
            kind="coach_invites_athlete"
            :submitting="inviteSubmitting"
            :error="inviteError"
            @submit="submitInvitation"
          />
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
        <p v-if="invitesError" class="error">{{ invitesError }}</p>
        <p v-else-if="waitingInvites.length === 0" class="text-muted">No pending invitations.</p>
        <ul v-else class="waiting-list">
          <li v-for="invite in waitingInvites" :key="invite.id" class="waiting-row">
            <div class="waiting-main">
              <span class="name">{{ invite.invitee_email ?? "Open invitation" }}</span>
              <span class="sub text-muted">{{ inviteStatus(invite) }}</span>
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
        <p v-if="actionError" class="error">{{ actionError }}</p>
      </section>

      <section v-if="coachRequests.length" class="athletes-section">
        <h2>Requests</h2>
        <ul class="request-list">
          <li v-for="request in coachRequests" :key="request.id" class="request-card">
            <h3>{{ requestName(request) }} wants you as a coach</h3>
            <p class="request-email" v-if="request.inviter_email && request.inviter_name">
              {{ request.inviter_email }}
            </p>
            <p>You will be able to:</p>
            <ul class="abilities">
              <li>See rides, fitness, and recovery</li>
              <li>Plan workouts and edit thresholds</li>
              <li v-if="request.can_manage_integrations">Manage integrations</li>
            </ul>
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
}

.page-header h1 {
  margin: 0;
  font-size: var(--text-size-page-title);
  letter-spacing: var(--tracking-tight);
}

.athletes-section {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--numbers-12);
}

h2 {
  margin: 0;
  font-size: var(--text-size-section-title);
}

h3 {
  margin: 0;
  font-size: var(--text-size-workout-title);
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
  border-radius: 50%;
  background: var(--background-brand-gradient);
  color: var(--content-inverse);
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

.name {
  font-weight: var(--font-weight-semibold);
}

.sub {
  font-size: var(--text-size-control);
}

.count {
  color: var(--color-brand);
  font-size: var(--text-size-compact);
  font-weight: var(--font-weight-medium);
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
  gap: var(--numbers-8);
}

.request-card {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  gap: var(--numbers-8);
}

.request-card p {
  margin: 0;
  color: var(--content-secondary);
}

.request-email {
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.abilities {
  display: flex;
  flex-direction: column;
  padding-left: var(--numbers-20);
  margin: 0;
  color: var(--content-secondary);
  gap: var(--numbers-2);
}

.error {
  margin: 0;
  color: var(--content-negative);
}
</style>
