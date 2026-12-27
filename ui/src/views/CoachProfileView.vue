<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import {
  api,
  type CoachTpAthlete,
  type CoachTpCredentials,
  type InvitationCreated,
  type InvitationSummary,
} from "../lib/api";
import { currentUser, loadCurrentUser } from "../lib/auth";
import SentInvitationsCard from "../components/SentInvitationsCard.vue";
import ExpandableCard from "../components/ExpandableCard.vue";
import TpCookieHelp from "../components/TpCookieHelp.vue";
import TpReconnectCard from "../components/TpReconnectCard.vue";
import WelcomeInviteAthletesStep from "../components/WelcomeInviteAthletesStep.vue";
const loading = ref(true);
const error = ref<string | null>(null);
const tpCreds = ref<CoachTpCredentials | null>(null);
const tpAthletes = ref<CoachTpAthlete[]>([]);
const tpAthletesLoading = ref(false);
const tpAthletesError = ref<string | null>(null);
const rosterInvitingTpId = ref<number | null>(null);
const rosterInviteError = ref<string | null>(null);
const rosterLinks = ref<Array<InvitationCreated & { recipient: string | null }>>([]);
const rosterFormResult = ref<InvitationCreated | null>(null);
const rosterSubmitting = ref(false);
const rosterError = ref<string | null>(null);
const invitedTpIds = ref<number[]>([]);
const invites = ref<InvitationSummary[]>([]);
const invitesLoading = ref(false);
const invitesError = ref<string | null>(null);

const tpConnectOpen = ref(false);
const tpCookieDraft = ref("");
const tpConnectSaving = ref(false);
const tpDisconnectSaving = ref(false);
const integrationError = ref<string | null>(null);

const tpConnected = computed(() => tpCreds.value?.connected ?? false);

const roleLabel = computed(() => {
  const user = currentUser.value;
  if (!user) return "—";
  if (user.is_coach && user.is_athlete) return "Coach & athlete";
  if (user.is_coach) return "Coach";
  if (user.is_athlete) return "Athlete";
  return "No role selected";
});

const userInitials = computed(() => {
  const email = currentUser.value?.email ?? "";
  const local = email.split("@")[0] ?? "";
  if (!local) return "?";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return local.slice(0, 2).toUpperCase();
});

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

async function loadInvites() {
  invitesLoading.value = true;
  invitesError.value = null;
  try {
    invites.value = await api.listInvitations();
  } catch (e) {
    invitesError.value = (e as Error).message;
  } finally {
    invitesLoading.value = false;
  }
}

async function loadTpAthletes() {
  if (!tpConnected.value) {
    tpAthletes.value = [];
    return;
  }
  tpAthletesLoading.value = true;
  tpAthletesError.value = null;
  try {
    tpAthletes.value = await api.getCoachTpAthletes();
  } catch (e) {
    tpAthletesError.value = (e as Error).message;
    tpAthletes.value = [];
  } finally {
    tpAthletesLoading.value = false;
  }
}

async function load() {
  loading.value = true;
  error.value = null;
  try {
    await loadCurrentUser();
    if (currentUser.value?.is_coach) {
      tpCreds.value = await api.getCoachTpCredentials();
      await loadTpAthletes();
      await loadInvites();
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

async function connectTp() {
  const cookie = tpCookieDraft.value.trim();
  if (cookie.length < 10) {
    integrationError.value = "Paste your Production_tpAuth cookie value.";
    return;
  }
  tpConnectSaving.value = true;
  integrationError.value = null;
  try {
    tpCreds.value = await api.setCoachTpCredentials(cookie);
    tpConnectOpen.value = false;
    tpCookieDraft.value = "";
    await loadTpAthletes();
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    tpConnectSaving.value = false;
  }
}

async function disconnectTp() {
  tpDisconnectSaving.value = true;
  integrationError.value = null;
  try {
    await api.clearCoachTpCredentials();
    tpCreds.value = {
      connected: false,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    };
    tpAthletes.value = [];
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    tpDisconnectSaving.value = false;
  }
}

async function submitRosterInvitation(payload: { email: string; canManageIntegrations: boolean }) {
  rosterSubmitting.value = true;
  rosterError.value = null;
  try {
    rosterFormResult.value = await api.createInvitation({
      kind: "coach_invites_athlete",
      invitee_email: payload.email,
    });
    await loadInvites();
  } catch (e) {
    rosterError.value = (e as Error).message;
  } finally {
    rosterSubmitting.value = false;
  }
}

async function inviteRosterEntry(entry: CoachTpAthlete) {
  if (rosterInvitingTpId.value !== null) return;
  rosterInviteError.value = null;
  rosterInvitingTpId.value = entry.tp_athlete_id;
  try {
    const body = entry.email
      ? { kind: "coach_invites_athlete" as const, invitee_email: entry.email }
      : { kind: "coach_invites_athlete" as const };
    const created = await api.createInvitation(body);
    rosterLinks.value = [...rosterLinks.value, { ...created, recipient: entry.email ?? null }];
    if (entry.email) await loadInvites();
    else invitedTpIds.value = [...invitedTpIds.value, entry.tp_athlete_id];
  } catch (e) {
    rosterInviteError.value = (e as Error).message;
  } finally {
    rosterInvitingTpId.value = null;
  }
}

function doneRosterInvite() {
  rosterLinks.value = [];
  rosterFormResult.value = null;
  void loadInvites();
}

onMounted(load);

watch(tpConnected, (connected) => {
  if (connected) {
    void loadTpAthletes();
  } else {
    tpAthletes.value = [];
  }
});
</script>

<template>
  <div class="coach-profile page">
    <header class="page-header">
      <h1>Profile</h1>
      <p class="text-muted">Manage your coach account and TrainingPeaks connection.</p>
    </header>

    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error">{{ error }}</p>

    <template v-else-if="currentUser">
      <ExpandableCard title="Profile" icon="fa-solid fa-user-tie">
        <div class="profile-card">
          <div class="user-avatar" aria-hidden="true">{{ userInitials }}</div>
          <dl class="info-grid compact">
            <div class="row">
              <dt>Email</dt>
              <dd>{{ currentUser.email }}</dd>
            </div>
            <div class="row">
              <dt>Role</dt>
              <dd>{{ roleLabel }}</dd>
            </div>
          </dl>
        </div>
      </ExpandableCard>

      <ExpandableCard title="Integrations" icon="fa-solid fa-plug">
        <div class="integration-row">
          <div class="integration-header">
            <span class="integration-name">TrainingPeaks</span>
            <span class="status-badge" :class="tpConnected ? 'connected' : 'disconnected'">
              {{ tpConnected ? "Connected" : "Not connected" }}
            </span>
          </div>

          <TpReconnectCard
            v-if="tpCreds?.needs_reconnect"
            :is-caller="true"
            @reconnect="tpConnectOpen = true"
          />

          <form v-if="tpConnectOpen" class="connect-form" @submit.prevent="connectTp">
            <label>
              Production_tpAuth cookie
              <textarea
                v-model="tpCookieDraft"
                rows="4"
                required
                placeholder="Paste cookie value…"
                autocomplete="off"
                spellcheck="false"
              />
            </label>
            <div class="card-actions">
              <button type="submit" class="action-btn primary" :disabled="tpConnectSaving">
                {{ tpConnectSaving ? "Connecting…" : "Connect" }}
              </button>
              <button
                type="button"
                class="action-btn"
                :disabled="tpConnectSaving"
                @click="
                  tpConnectOpen = false;
                  tpCookieDraft = '';
                "
              >
                Cancel
              </button>
            </div>
          </form>

          <template v-else-if="tpConnected && tpCreds">
            <dl class="info-grid compact">
              <div v-if="tpCreds.tp_user_email" class="row">
                <dt>TP account</dt>
                <dd>{{ tpCreds.tp_user_email }}</dd>
              </div>
              <div v-if="tpCreds.tp_user_id" class="row">
                <dt>TP user id</dt>
                <dd>{{ tpCreds.tp_user_id }}</dd>
              </div>
              <div class="row">
                <dt>Connected</dt>
                <dd>{{ formatTimestamp(tpCreds.set_at) }}</dd>
              </div>
              <div class="row">
                <dt>Last used</dt>
                <dd>{{ formatTimestamp(tpCreds.last_used_at) }}</dd>
              </div>
            </dl>

            <button
              type="button"
              class="action-btn danger"
              :disabled="tpDisconnectSaving"
              @click="disconnectTp"
            >
              {{ tpDisconnectSaving ? "Disconnecting…" : "Disconnect" }}
            </button>
          </template>

          <template v-else>
            <p class="empty">
              Connect your TrainingPeaks coach session to sync athlete profiles, zones, and
              activities from the app.
            </p>
            <TpCookieHelp />

            <button type="button" class="action-btn primary" @click="tpConnectOpen = true">
              Connect to TrainingPeaks
            </button>
          </template>
        </div>
        <p v-if="integrationError" class="action-error">{{ integrationError }}</p>
      </ExpandableCard>

      <ExpandableCard v-if="tpConnected" title="Invite athletes" icon="fa-solid fa-people-group">
        <template #actions>
          <button
            type="button"
            class="action-btn"
            :disabled="tpAthletesLoading"
            @click="loadTpAthletes"
          >
            {{ tpAthletesLoading ? "Refreshing…" : "Refresh" }}
          </button>
        </template>
        <WelcomeInviteAthletesStep
          :roster="tpAthletes"
          :roster-loading="tpAthletesLoading"
          :roster-error="tpAthletesError"
          :sent-invites="invites"
          :invited-tp-ids="invitedTpIds"
          :inviting-tp-id="rosterInvitingTpId"
          :links="rosterLinks"
          :result="rosterFormResult"
          :submitting="rosterSubmitting"
          :error="rosterError"
          :roster-invite-error="rosterInviteError"
          :show-skip="false"
          @submit="submitRosterInvitation"
          @invite="inviteRosterEntry"
          @done="doneRosterInvite"
          @skip="doneRosterInvite"
        />
      </ExpandableCard>

      <SentInvitationsCard :invites="invites" :loading="invitesLoading" :error="invitesError" />
    </template>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  max-width: 720px;
  flex-direction: column;
  padding: 0 var(--numbers-16) var(--numbers-32);
  margin: var(--numbers-32) auto;
  gap: var(--numbers-16);
}

.page-header h1 {
  margin: 0 0 var(--numbers-4);
}

.error {
  color: var(--content-negative);
}

.profile-card {
  display: flex;
  align-items: center;
  gap: var(--numbers-16);
}

.user-avatar {
  display: flex;
  width: var(--numbers-48);
  height: var(--numbers-48);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-inverse);
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-bold);
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--numbers-8);
}

.action-btn {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-6) var(--numbers-12);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-6);
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}

.tp-athlete-actions .action-btn {
  text-decoration: none;
}

.action-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.action-btn:hover:not(:disabled) {
  border-color: var(--color-brand);
  background: var(--background-tertiary);
  color: var(--color-brand);
}

.action-btn.primary {
  border-color: var(--color-brand);
  background: var(--background-brand-subtle);
  color: var(--color-brand);
}

.action-btn.danger {
  border-color: var(--content-negative);
  background: transparent;
  color: var(--content-negative);
}

.action-btn.danger:hover:not(:disabled) {
  background: var(--background-error-subtle);
}

.action-error {
  margin: var(--numbers-10) 0 0;
  color: var(--content-negative);
  font-size: var(--text-size-supporting);
}

.info-grid {
  display: flex;
  flex: 1;
  flex-direction: column;
  margin: 0;
}

.info-grid .row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: var(--numbers-8) 0;
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  gap: var(--numbers-12);
}

.info-grid.compact .row {
  padding: var(--numbers-6) 0;
}

.info-grid dt {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.info-grid dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-weight-semibold);
}

.integration-row {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.integration-header {
  display: flex;
  align-items: center;
  gap: var(--numbers-10);
}

.integration-name {
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-semibold);
}

.status-badge {
  padding: var(--numbers-1) var(--numbers-8);
  border-radius: 999px;
  font-size: var(--text-size-overline);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.status-badge.connected {
  border: var(--stroke-width-md) solid var(--border-brand-subtle);
  background: var(--background-brand-subtle);
  color: var(--color-brand);
}

.status-badge.disconnected {
  border: var(--stroke-width-md) solid var(--border-primary);
  background: var(--background-tertiary);
  color: var(--content-tertiary);
}

.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}

.connect-form {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);
}

.connect-form label {
  display: flex;
  flex-direction: column;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-4);
}

.connect-form textarea {
  padding: var(--numbers-8) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  font-family: var(--font-family-mono);
  font-size: var(--text-size-caption);
  resize: vertical;
}
</style>
