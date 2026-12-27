<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter, RouterLink } from "vue-router";
import { api, type CoachTpAthlete, type CoachTpCredentials } from "../lib/api";
import { currentUser, loadCurrentUser, patchRoles } from "../lib/auth";
import RolesCard from "../components/RolesCard.vue";
import SentInvitationsCard from "../components/SentInvitationsCard.vue";
import ExpandableCard from "../components/ExpandableCard.vue";

const router = useRouter();
const loading = ref(true);
const error = ref<string | null>(null);
const tpCreds = ref<CoachTpCredentials | null>(null);
const tpAthletes = ref<CoachTpAthlete[]>([]);
const tpAthletesLoading = ref(false);
const tpAthletesError = ref<string | null>(null);
const importingTpId = ref<number | null>(null);
const invites = ref<
  Array<{
    id: string;
    kind: string;
    athlete_id: string | null;
    invitee_email: string | null;
    expires_at: string;
    accepted_at: string | null;
    declined_at: string | null;
  }>
>([]);
const invitesLoading = ref(false);
const invitesError = ref<string | null>(null);

const tpConnectOpen = ref(false);
const tpCookieDraft = ref("");
const tpConnectSaving = ref(false);
const tpDisconnectSaving = ref(false);
const integrationError = ref<string | null>(null);
const helpOpen = ref(false);

const apiKeys = ref<
  Array<{
    id: number;
    name: string | null;
    created_at: string;
    last_used_at: string | null;
    expires_at: string | null;
  }>
>([]);
const apiKeysLoading = ref(false);
const apiKeysError = ref<string | null>(null);
const apiKeyName = ref("");
const apiKeyCreating = ref(false);
const revealedApiKey = ref<string | null>(null);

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

function tpAthleteName(a: CoachTpAthlete): string {
  const parts = [a.first_name, a.last_name].filter(Boolean);
  return parts.length ? parts.join(" ") : `Athlete #${a.tp_athlete_id}`;
}

function tpAthleteStatus(a: CoachTpAthlete): {
  label: string;
  class: "connected" | "disconnected";
} {
  if (a.coached_by_me) return { label: "Linked", class: "connected" };
  if (a.workspace_id) return { label: "Managed by another coach", class: "disconnected" };
  return { label: "Not imported", class: "disconnected" };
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

async function saveRoles(body: { is_coach: boolean; is_athlete: boolean }) {
  await patchRoles(body);
  await load();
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
    await loadApiKeys();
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

async function importTpAthlete(tpId: number) {
  importingTpId.value = tpId;
  integrationError.value = null;
  try {
    const detail = await api.importCoachTpAthlete(tpId);
    await loadTpAthletes();
    await router.push({ name: "athlete", params: { athleteId: detail.athlete_id } });
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    importingTpId.value = null;
  }
}

watch(tpConnected, (connected) => {
  if (connected) {
    void loadTpAthletes();
  } else {
    tpAthletes.value = [];
  }
});

async function loadApiKeys() {
  apiKeysLoading.value = true;
  apiKeysError.value = null;
  try {
    apiKeys.value = await api.listApiKeys();
  } catch (e) {
    apiKeysError.value = (e as Error).message;
  } finally {
    apiKeysLoading.value = false;
  }
}

async function createKey() {
  apiKeyCreating.value = true;
  apiKeysError.value = null;
  try {
    const created = await api.createApiKey({ name: apiKeyName.value.trim() || null });
    revealedApiKey.value = created.api_key;
    apiKeyName.value = "";
    await loadApiKeys();
  } catch (e) {
    apiKeysError.value = (e as Error).message;
  } finally {
    apiKeyCreating.value = false;
  }
}

async function revokeKey(id: number) {
  apiKeysError.value = null;
  try {
    await api.revokeApiKey(id);
    await loadApiKeys();
  } catch (e) {
    apiKeysError.value = (e as Error).message;
  }
}

onMounted(load);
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

      <ExpandableCard title="API keys" icon="fa-solid fa-key">
        <p class="empty">
          Use API keys to let Python scripts and notebooks read your athletes, workouts, and ride
          data through the SDK. Each key has the same access as your account, so revoke keys you no
          longer need. The secret is shown only once.
        </p>
        <p v-if="apiKeysError" class="error">{{ apiKeysError }}</p>
        <p v-if="revealedApiKey" class="help-box">
          Copy this key now:
          <code>{{ revealedApiKey }}</code>
        </p>
        <form class="api-key-form" @submit.prevent="createKey">
          <input v-model="apiKeyName" type="text" placeholder="Name (optional)" />
          <button type="submit" class="action-btn" :disabled="apiKeyCreating">
            {{ apiKeyCreating ? "Creating…" : "Create key" }}
          </button>
        </form>
        <p v-if="apiKeysLoading" class="text-muted">Loading keys…</p>
        <ul v-else class="api-key-list">
          <li v-for="key in apiKeys" :key="key.id">
            <span>{{ key.name || `Key #${key.id}` }}</span>
            <button type="button" class="action-btn danger" @click="revokeKey(key.id)">
              Revoke
            </button>
          </li>
        </ul>
      </ExpandableCard>

      <ExpandableCard title="Integrations" icon="fa-solid fa-plug">
        <div class="integration-row">
          <div class="integration-header">
            <span class="integration-name">TrainingPeaks</span>
            <span class="status-badge" :class="tpConnected ? 'connected' : 'disconnected'">
              {{ tpConnected ? "Connected" : "Not connected" }}
            </span>
          </div>

          <template v-if="tpConnected && tpCreds">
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
            <button
              type="button"
              class="action-btn help-toggle"
              :aria-expanded="helpOpen"
              @click="helpOpen = !helpOpen"
            >
              <i class="fa-solid fa-circle-question" aria-hidden="true" />
              How to get your cookie
              <i
                class="fa-solid fa-chevron-down"
                :class="{ expanded: helpOpen }"
                aria-hidden="true"
              />
            </button>
            <div v-if="helpOpen" class="help-box">
              <p class="help-intro">
                The cookie is <code>HttpOnly</code>, so <code>document.cookie</code> in the JS
                console won't show it — you must use the browser's DevTools UI.
              </p>
              <p class="help-section-title">Easiest path (works in any browser)</p>
              <ol>
                <li>
                  Open
                  <a href="https://app.trainingpeaks.com/" target="_blank" rel="noopener"
                    >app.trainingpeaks.com</a
                  >
                  and confirm you are logged in (you should see your coach dashboard, not the login
                  screen). Use a regular browser window, not Incognito/Private.
                </li>
                <li>
                  Open DevTools (<code>Cmd+Opt+I</code> on macOS, <code>F12</code> on Windows/Linux)
                  and switch to the <strong>Network</strong> tab.
                </li>
                <li>Reload the page (<code>Cmd+R</code> / <code>F5</code>).</li>
                <li>
                  Click any request whose <strong>Domain</strong> column is
                  <code>tpapi.trainingpeaks.com</code> (you can type <code>tpapi</code> in the
                  filter box to narrow the list).
                </li>
                <li>
                  In the right-hand panel, expand <strong>Request Headers</strong> and locate the
                  <code>Cookie:</code> line. It contains many <code>key=value;</code> pairs.
                </li>
                <li>
                  Find <code>Production_tpAuth=&lt;value&gt;;</code> — copy
                  <strong>only the value</strong> (everything between <code>=</code> and the next
                  <code>;</code>) and paste it below.
                </li>
              </ol>
              <p class="help-section-title">Alternative (Application tab)</p>
              <ol>
                <li>
                  DevTools → <strong>Application</strong> tab → left sidebar
                  <strong>Storage</strong> → <strong>Cookies</strong>.
                </li>
                <li>
                  There are usually several entries (<code>.trainingpeaks.com</code>,
                  <code>app.trainingpeaks.com</code>, <code>home.trainingpeaks.com</code>). Click
                  each — the cookie is typically under <code>.trainingpeaks.com</code> (note the
                  leading dot, which means it's shared across all subdomains). You can type
                  <code>tpAuth</code> into the filter row above the cookie table to narrow it down.
                </li>
                <li>
                  Copy the <strong>Value</strong> column for the <code>Production_tpAuth</code> row.
                </li>
              </ol>
              <p class="tp-hint">
                The cookie typically lasts about a week. Re-paste when sync starts failing with an
                auth error.
              </p>
            </div>

            <button
              v-if="!tpConnectOpen"
              type="button"
              class="action-btn primary"
              @click="tpConnectOpen = true"
            >
              Connect to TrainingPeaks
            </button>
            <form v-else class="connect-form" @submit.prevent="connectTp">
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
          </template>
        </div>
        <p v-if="integrationError" class="action-error">{{ integrationError }}</p>
      </ExpandableCard>

      <ExpandableCard
        v-if="tpConnected"
        title="TrainingPeaks athletes"
        icon="fa-solid fa-people-group"
      >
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
        <p v-if="tpAthletesLoading && tpAthletes.length === 0" class="empty">
          Loading athletes from TrainingPeaks…
        </p>
        <p v-else-if="tpAthletesError" class="action-error">{{ tpAthletesError }}</p>
        <p v-else-if="tpAthletes.length === 0" class="empty">
          No coached athletes returned from TrainingPeaks.
        </p>
        <ul v-else class="tp-athlete-list">
          <li v-for="a in tpAthletes" :key="a.tp_athlete_id" class="tp-athlete-row">
            <div class="tp-athlete-main">
              <span class="tp-athlete-name">{{ tpAthleteName(a) }}</span>
              <span v-if="a.email" class="tp-athlete-email">{{ a.email }}</span>
              <span class="status-badge" :class="tpAthleteStatus(a).class">
                {{ tpAthleteStatus(a).label }}
              </span>
            </div>
            <div class="tp-athlete-actions">
              <RouterLink
                v-if="a.coached_by_me && a.workspace_id"
                :to="{ name: 'athlete', params: { athleteId: a.workspace_id } }"
                class="action-btn primary"
              >
                Open
              </RouterLink>
              <button
                v-else-if="!a.workspace_id"
                type="button"
                class="action-btn primary"
                :disabled="importingTpId === a.tp_athlete_id"
                @click="importTpAthlete(a.tp_athlete_id)"
              >
                {{ importingTpId === a.tp_athlete_id ? "Importing…" : "Import" }}
              </button>
              <button
                v-else
                type="button"
                class="action-btn"
                disabled
                title="Another coach already manages this workspace"
              >
                Unavailable
              </button>
            </div>
          </li>
        </ul>
      </ExpandableCard>

      <RolesCard :user="currentUser" :save-roles="saveRoles" />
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

.help-toggle {
  align-self: flex-start;
}

.help-toggle .fa-chevron-down {
  font-size: var(--text-size-overline-sm);
  transition: transform 0.2s ease;
}

.help-toggle .fa-chevron-down.expanded {
  transform: rotate(180deg);
}

.help-box {
  padding: var(--numbers-10) var(--numbers-14);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.help-box ol {
  padding-left: var(--numbers-20);
  margin: 0 0 var(--numbers-10);
}

.help-box li {
  margin-bottom: var(--numbers-6);
}

.help-box code {
  padding: var(--numbers-1) var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  font-family: var(--font-family-mono);
  font-size: var(--text-size-caption);
}

.help-box a {
  color: var(--color-brand);
  text-decoration: underline;
}

.help-intro {
  margin: 0 0 var(--numbers-10);
  font-size: var(--text-size-compact);
}

.help-section-title {
  margin: var(--numbers-8) 0 var(--numbers-6);
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-bold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.tp-hint {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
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

.tp-athlete-list {
  display: flex;
  flex-direction: column;
  padding: 0;
  margin: 0;
  gap: var(--numbers-10);
  list-style: none;
}

.tp-athlete-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  padding: var(--numbers-10) 0;
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  gap: var(--numbers-12);
}

.tp-athlete-row:last-child {
  border-bottom: none;
}

.tp-athlete-main {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: var(--numbers-4);
}

.tp-athlete-name {
  font-size: var(--text-size-chart-title);
  font-weight: var(--font-weight-semibold);
}

.tp-athlete-email {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.tp-athlete-actions {
  display: flex;
  flex-shrink: 0;
}

.api-key-form {
  display: flex;
  margin: var(--numbers-12) 0;
  gap: var(--numbers-8);
}

.api-key-form input {
  flex: 1;
  padding: var(--numbers-8) var(--numbers-9);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
}

.api-key-list {
  padding: 0;
  margin: 0;
  list-style: none;
}

.api-key-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--numbers-8) 0;
  gap: var(--numbers-8);
}
</style>
