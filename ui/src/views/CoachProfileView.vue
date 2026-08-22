<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { api, type CoachTpAthlete, type CoachTpCredentials } from '../lib/api'
import { currentUser, loadCurrentUser, patchRoles } from '../lib/auth'
import RolesCard from '../components/RolesCard.vue'
import SentInvitationsCard from '../components/SentInvitationsCard.vue'

const router = useRouter()
const loading = ref(true)
const error = ref<string | null>(null)
const tpCreds = ref<CoachTpCredentials | null>(null)
const tpAthletes = ref<CoachTpAthlete[]>([])
const tpAthletesLoading = ref(false)
const tpAthletesError = ref<string | null>(null)
const importingTpId = ref<number | null>(null)
const invites = ref<
  Array<{
    id: string
    kind: string
    athlete_id: string
    invitee_email: string | null
    expires_at: string
    accepted_at: string | null
  }>
>([])
const invitesLoading = ref(false)
const invitesError = ref<string | null>(null)

const tpConnectOpen = ref(false)
const tpCookieDraft = ref('')
const tpConnectSaving = ref(false)
const tpDisconnectSaving = ref(false)
const integrationError = ref<string | null>(null)
const helpOpen = ref(false)

const tpConnected = computed(() => tpCreds.value?.connected ?? false)

const userInitials = computed(() => {
  const email = currentUser.value?.email ?? ''
  const local = email.split('@')[0] ?? ''
  if (!local) return '?'
  const parts = local.split(/[._-]+/).filter(Boolean)
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase()
  return local.slice(0, 2).toUpperCase()
})

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function tpAthleteName(a: CoachTpAthlete): string {
  const parts = [a.first_name, a.last_name].filter(Boolean)
  return parts.length ? parts.join(' ') : `Athlete #${a.tp_athlete_id}`
}

function tpAthleteStatus(a: CoachTpAthlete): {
  label: string
  class: 'connected' | 'disconnected'
} {
  if (a.coached_by_me) return { label: 'Linked', class: 'connected' }
  if (a.workspace_id) return { label: 'Managed by another coach', class: 'disconnected' }
  return { label: 'Not imported', class: 'disconnected' }
}

async function loadInvites() {
  invitesLoading.value = true
  invitesError.value = null
  try {
    invites.value = await api.listInvitations()
  } catch (e) {
    invitesError.value = (e as Error).message
  } finally {
    invitesLoading.value = false
  }
}

async function saveRoles(body: { is_coach: boolean; is_athlete: boolean }) {
  await patchRoles(body)
}

async function loadTpAthletes() {
  if (!tpConnected.value) {
    tpAthletes.value = []
    return
  }
  tpAthletesLoading.value = true
  tpAthletesError.value = null
  try {
    tpAthletes.value = await api.getCoachTpAthletes()
  } catch (e) {
    tpAthletesError.value = (e as Error).message
    tpAthletes.value = []
  } finally {
    tpAthletesLoading.value = false
  }
}

async function load() {
  loading.value = true
  error.value = null
  try {
    await loadCurrentUser()
    tpCreds.value = await api.getCoachTpCredentials()
    await loadTpAthletes()
    await loadInvites()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function connectTp() {
  const cookie = tpCookieDraft.value.trim()
  if (cookie.length < 10) {
    integrationError.value = 'Paste your Production_tpAuth cookie value.'
    return
  }
  tpConnectSaving.value = true
  integrationError.value = null
  try {
    tpCreds.value = await api.setCoachTpCredentials(cookie)
    tpConnectOpen.value = false
    tpCookieDraft.value = ''
    await loadTpAthletes()
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    tpConnectSaving.value = false
  }
}

async function disconnectTp() {
  tpDisconnectSaving.value = true
  integrationError.value = null
  try {
    await api.clearCoachTpCredentials()
    tpCreds.value = {
      connected: false,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    }
    tpAthletes.value = []
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    tpDisconnectSaving.value = false
  }
}

async function importTpAthlete(tpId: number) {
  importingTpId.value = tpId
  integrationError.value = null
  try {
    const detail = await api.importCoachTpAthlete(tpId)
    await loadTpAthletes()
    await router.push({ name: 'athlete', params: { athleteId: detail.athlete_id } })
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    importingTpId.value = null
  }
}

watch(tpConnected, (connected) => {
  if (connected) {
    void loadTpAthletes()
  } else {
    tpAthletes.value = []
  }
})

onMounted(load)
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
      <section class="card">
        <div class="card-header card-header-row">
          <h3>
            <i class="fa-solid fa-user-tie card-icon" aria-hidden="true"></i>
            Profile
          </h3>
        </div>
        <div class="card-content profile-card">
          <div class="user-avatar" aria-hidden="true">{{ userInitials }}</div>
          <dl class="info-grid compact">
            <div class="row">
              <dt>Email</dt>
              <dd>{{ currentUser.email }}</dd>
            </div>
            <div class="row">
              <dt>Role</dt>
              <dd>Coach</dd>
            </div>
          </dl>
        </div>
      </section>

      <section class="card">
        <div class="card-header card-header-row">
          <h3>
            <i class="fa-solid fa-plug card-icon" aria-hidden="true"></i>
            Integrations
          </h3>
        </div>
        <div class="card-content">
          <div class="integration-row">
            <div class="integration-header">
              <span class="integration-name">TrainingPeaks</span>
              <span
                class="status-badge"
                :class="tpConnected ? 'connected' : 'disconnected'"
              >
                {{ tpConnected ? 'Connected' : 'Not connected' }}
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
                {{ tpDisconnectSaving ? 'Disconnecting…' : 'Disconnect' }}
              </button>
            </template>

            <template v-else>
              <p class="empty">
                Connect your TrainingPeaks coach session to sync athlete profiles, zones,
                and activities from the app.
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
                  The cookie is <code>HttpOnly</code>, so <code>document.cookie</code> in
                  the JS console won't show it — you must use the browser's DevTools UI.
                </p>
                <p class="help-section-title">Easiest path (works in any browser)</p>
                <ol>
                  <li>
                    Open
                    <a
                      href="https://app.trainingpeaks.com/"
                      target="_blank"
                      rel="noopener"
                      >app.trainingpeaks.com</a
                    >
                    and confirm you are logged in (you should see your coach dashboard,
                    not the login screen). Use a regular browser window, not
                    Incognito/Private.
                  </li>
                  <li>
                    Open DevTools (<code>Cmd+Opt+I</code> on macOS, <code>F12</code> on
                    Windows/Linux) and switch to the <strong>Network</strong> tab.
                  </li>
                  <li>Reload the page (<code>Cmd+R</code> / <code>F5</code>).</li>
                  <li>
                    Click any request whose <strong>Domain</strong> column is
                    <code>tpapi.trainingpeaks.com</code> (you can type
                    <code>tpapi</code> in the filter box to narrow the list).
                  </li>
                  <li>
                    In the right-hand panel, expand <strong>Request Headers</strong> and
                    locate the <code>Cookie:</code> line. It contains many
                    <code>key=value;</code> pairs.
                  </li>
                  <li>
                    Find <code>Production_tpAuth=&lt;value&gt;;</code> — copy
                    <strong>only the value</strong> (everything between <code>=</code>
                    and the next <code>;</code>) and paste it below.
                  </li>
                </ol>
                <p class="help-section-title">Alternative (Application tab)</p>
                <ol>
                  <li>
                    DevTools → <strong>Application</strong> tab → left sidebar
                    <strong>Storage</strong> → <strong>Cookies</strong>.
                  </li>
                  <li>
                    There are usually several entries
                    (<code>.trainingpeaks.com</code>,
                    <code>app.trainingpeaks.com</code>,
                    <code>home.trainingpeaks.com</code>). Click each — the cookie is
                    typically under <code>.trainingpeaks.com</code> (note the leading
                    dot, which means it's shared across all subdomains). You can type
                    <code>tpAuth</code> into the filter row above the cookie table to
                    narrow it down.
                  </li>
                  <li>
                    Copy the <strong>Value</strong> column for the
                    <code>Production_tpAuth</code> row.
                  </li>
                </ol>
                <p class="tp-hint">
                  The cookie typically lasts about a week. Re-paste when sync starts
                  failing with an auth error.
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
                  <button
                    type="submit"
                    class="action-btn primary"
                    :disabled="tpConnectSaving"
                  >
                    {{ tpConnectSaving ? 'Connecting…' : 'Connect' }}
                  </button>
                  <button
                    type="button"
                    class="action-btn"
                    :disabled="tpConnectSaving"
                    @click="
                      tpConnectOpen = false;
                      tpCookieDraft = ''
                    "
                  >
                    Cancel
                  </button>
                </div>
              </form>
            </template>
          </div>
          <p v-if="integrationError" class="action-error">{{ integrationError }}</p>
        </div>
      </section>

      <section v-if="tpConnected" class="card">
        <div class="card-header card-header-row">
          <h3>
            <i class="fa-solid fa-people-group card-icon" aria-hidden="true"></i>
            TrainingPeaks athletes
          </h3>
          <button
            type="button"
            class="action-btn"
            :disabled="tpAthletesLoading"
            @click="loadTpAthletes"
          >
            {{ tpAthletesLoading ? 'Refreshing…' : 'Refresh' }}
          </button>
        </div>
        <div class="card-content">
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
                  {{ importingTpId === a.tp_athlete_id ? 'Importing…' : 'Import' }}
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
        </div>
      </section>

      <RolesCard :user="currentUser" :save-roles="saveRoles" />
      <SentInvitationsCard
        :invites="invites"
        :loading="invitesLoading"
        :error="invitesError"
      />
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 720px;
  margin: 2rem auto;
  padding: 0 1rem 2rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.page-header h1 {
  margin: 0 0 0.25rem;
}
.error {
  color: var(--content-negative);
}
.profile-card {
  display: flex;
  align-items: center;
  gap: 1rem;
}
.user-avatar {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-inverse);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-bold);
  flex-shrink: 0;
}
.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}
.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}
.action-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  padding: 0.35rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}
.action-btn:hover:not(:disabled) {
  color: var(--color-brand);
  border-color: var(--color-brand);
  background: var(--background-tertiary);
}
.action-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.action-btn.primary {
  border-color: var(--color-brand);
  color: var(--color-brand);
  background: var(--background-brand-subtle);
}
.action-btn.danger {
  border-color: var(--content-negative);
  color: var(--content-negative);
  background: transparent;
}
.action-btn.danger:hover:not(:disabled) {
  background: var(--background-error-subtle);
}
.action-error {
  margin: 0.65rem 0 0;
  font-size: var(--text-size-supporting);
  color: var(--content-negative);
}
.info-grid {
  margin: 0;
  display: flex;
  flex-direction: column;
  flex: 1;
}
.info-grid.compact .row {
  padding: 0.35rem 0;
}
.info-grid .row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.8rem;
  padding: 0.5rem 0;
  border-bottom: 1px solid var(--border-muted);
}
.info-grid dt {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}
.info-grid dd {
  margin: 0;
  font-weight: var(--font-weight-semibold);
  font-variant-numeric: tabular-nums;
}
.integration-row {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.integration-header {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}
.integration-name {
  font-weight: var(--font-weight-semibold);
  font-size: var(--text-size-card-title);
}
.status-badge {
  font-size: var(--text-size-overline);
  font-weight: var(--font-weight-semibold);
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
}
.status-badge.connected {
  background: var(--background-brand-subtle);
  color: var(--color-brand);
  border: 1px solid var(--border-brand-subtle);
}
.status-badge.disconnected {
  background: var(--background-tertiary);
  color: var(--content-tertiary);
  border: 1px solid var(--border-primary);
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
  font-size: var(--text-size-supporting);
  color: var(--content-secondary);
  padding: 0.65rem 0.85rem;
  background: var(--background-tertiary);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
}
.help-box ol {
  margin: 0 0 0.65rem;
  padding-left: 1.2rem;
}
.help-box li {
  margin-bottom: 0.35rem;
}
.help-box code {
  font-family: var(--font-family-mono);
  font-size: var(--text-size-caption);
  padding: 0.05rem 0.3rem;
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  border: 1px solid var(--border-muted);
}
.help-box a {
  color: var(--color-brand);
  text-decoration: underline;
}
.help-intro {
  margin: 0 0 0.65rem;
  font-size: var(--text-size-compact);
}
.help-section-title {
  margin: 0.5rem 0 0.35rem;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-bold);
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
  color: var(--content-tertiary);
}
.tp-hint {
  margin: 0;
  font-size: var(--text-size-caption);
  color: var(--content-tertiary);
}
.connect-form {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}
.connect-form label {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  font-size: var(--text-size-supporting);
  color: var(--content-secondary);
}
.connect-form textarea {
  font: inherit;
  font-size: var(--text-size-caption);
  padding: 0.45rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  resize: vertical;
  font-family: var(--font-family-mono);
}
.tp-athlete-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}
.tp-athlete-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
  padding: 0.65rem 0;
  border-bottom: 1px solid var(--border-muted);
}
.tp-athlete-row:last-child {
  border-bottom: none;
}
.tp-athlete-main {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
  min-width: 0;
}
.tp-athlete-name {
  font-weight: var(--font-weight-semibold);
  font-size: var(--text-size-chart-title);
}
.tp-athlete-email {
  font-size: var(--text-size-caption);
  color: var(--content-tertiary);
}
.tp-athlete-actions {
  display: flex;
  flex-shrink: 0;
}
.tp-athlete-actions .action-btn {
  text-decoration: none;
}
</style>
