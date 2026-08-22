<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AthleteDetail, AthleteEditPayload } from '../lib/api'

const props = defineProps<{
  athlete: AthleteDetail
  editAthlete: (body: AthleteEditPayload) => Promise<void>
  syncActivitiesFn: () => Promise<void>
}>()

const emit = defineEmits<{
  updated: []
}>()

const settings = computed(() => props.athlete.settings ?? null)
const tpConnected = computed(() => props.athlete.tp_athlete_id != null)

function fullName(a: AthleteDetail): string {
  const parts = [a.first_name, a.last_name].filter(Boolean)
  return parts.length ? parts.join(' ') : `Athlete #${a.athlete_id}`
}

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

/**
 * Vue applies the `.number` modifier automatically to `<input type="number">`,
 * so these drafts start as a string and become a number once edited.
 */
type NumericDraft = string | number

function parseNumericDraft(value: NumericDraft): number | null {
  const text = String(value).trim()
  if (!text) return null
  const parsed = Number(text)
  return Number.isFinite(parsed) ? parsed : null
}

const personalEditing = ref(false)
const personalSaving = ref(false)
const personalError = ref<string | null>(null)
const draftFirstName = ref('')
const draftLastName = ref('')
const draftEmail = ref('')
const draftAge = ref<NumericDraft>('')
const draftGender = ref('')
const draftTimeZone = ref('')
const draftUnits = ref('')

function startPersonalEdit() {
  personalError.value = null
  draftFirstName.value = props.athlete.first_name ?? ''
  draftLastName.value = props.athlete.last_name ?? ''
  draftEmail.value = props.athlete.email ?? ''
  draftAge.value = settings.value?.age != null ? String(settings.value.age) : ''
  draftGender.value = String(settings.value?.gender ?? '')
  draftTimeZone.value = String(settings.value?.timeZone ?? '')
  draftUnits.value = String(settings.value?.units ?? '')
  personalEditing.value = true
}

function cancelPersonalEdit() {
  personalEditing.value = false
  personalError.value = null
}

async function savePersonal() {
  personalSaving.value = true
  personalError.value = null
  try {
    const ageNum = parseNumericDraft(draftAge.value)
    const settingsPatch: Record<string, unknown> = {}
    if (draftGender.value.trim()) settingsPatch.gender = draftGender.value.trim()
    else settingsPatch.gender = null
    if (draftTimeZone.value.trim()) settingsPatch.timeZone = draftTimeZone.value.trim()
    else settingsPatch.timeZone = null
    if (draftUnits.value.trim()) settingsPatch.units = draftUnits.value.trim()
    else settingsPatch.units = null
    settingsPatch.age = ageNum

    await props.editAthlete({
      first_name: draftFirstName.value.trim() || null,
      last_name: draftLastName.value.trim() || null,
      email: draftEmail.value.trim() || null,
      settings_patch: settingsPatch,
    })
    personalEditing.value = false
    emit('updated')
  } catch (e) {
    personalError.value = (e as Error).message
  } finally {
    personalSaving.value = false
  }
}

const tpConnectOpen = ref(false)
const tpConnectId = ref<NumericDraft>('')
const tpConnectSaving = ref(false)
const tpDisconnectSaving = ref(false)
const syncActivitiesLoading = ref(false)
const integrationError = ref<string | null>(null)

watch(
  () => props.athlete.athlete_id,
  () => {
    tpConnectOpen.value = false
    tpConnectId.value = ''
    integrationError.value = null
  },
  { immediate: true },
)

async function connectTp() {
  const id = parseNumericDraft(tpConnectId.value)
  if (id === null || id <= 0) {
    integrationError.value = 'Enter a valid TrainingPeaks athlete id.'
    return
  }
  tpConnectSaving.value = true
  integrationError.value = null
  try {
    await props.editAthlete({ tp_athlete_id: id })
    tpConnectOpen.value = false
    tpConnectId.value = ''
    emit('updated')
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
    await props.editAthlete({ tp_athlete_id: null })
    emit('updated')
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    tpDisconnectSaving.value = false
  }
}

async function syncActivities() {
  integrationError.value = null
  syncActivitiesLoading.value = true
  try {
    await props.syncActivitiesFn()
    emit('updated')
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    syncActivitiesLoading.value = false
  }
}
</script>

<template>
  <div class="athlete-settings">
    <section id="block-personal-info" data-block-key="personal-info" class="card">
      <div class="card-header card-header-row">
        <h3>
          <i class="fa-solid fa-user card-icon" aria-hidden="true"></i>
          Personal info
        </h3>
        <div v-if="!personalEditing" class="card-actions">
          <button type="button" class="action-btn" @click="startPersonalEdit">
            Edit
          </button>
        </div>
        <div v-else class="card-actions">
          <button
            type="button"
            class="action-btn primary"
            :disabled="personalSaving"
            @click="savePersonal"
          >
            {{ personalSaving ? 'Saving…' : 'Save' }}
          </button>
          <button
            type="button"
            class="action-btn"
            :disabled="personalSaving"
            @click="cancelPersonalEdit"
          >
            Cancel
          </button>
        </div>
      </div>
      <div class="card-content">
        <template v-if="!personalEditing">
          <dl class="info-grid">
            <div class="row">
              <dt>Name</dt>
              <dd>{{ fullName(athlete) }}</dd>
            </div>
            <div class="row">
              <dt>Email</dt>
              <dd>{{ athlete.email ?? '—' }}</dd>
            </div>
            <div class="row">
              <dt>Age</dt>
              <dd>{{ settings?.age ?? '—' }}</dd>
            </div>
            <div class="row">
              <dt>Gender</dt>
              <dd>{{ settings?.gender ?? '—' }}</dd>
            </div>
            <div class="row">
              <dt>Time zone</dt>
              <dd>{{ settings?.timeZone ?? '—' }}</dd>
            </div>
            <div class="row">
              <dt>Units</dt>
              <dd>{{ settings?.units ?? '—' }}</dd>
            </div>
            <div class="row">
              <dt>Workouts</dt>
              <dd>{{ athlete.workout_count }}</dd>
            </div>
          </dl>
        </template>
        <form v-else class="edit-form" @submit.prevent="savePersonal">
          <label>
            First name
            <input v-model="draftFirstName" type="text" autocomplete="given-name" />
          </label>
          <label>
            Last name
            <input v-model="draftLastName" type="text" autocomplete="family-name" />
          </label>
          <label>
            Email
            <input v-model="draftEmail" type="email" autocomplete="email" />
          </label>
          <label>
            Age
            <input v-model="draftAge" type="number" min="0" step="1" />
          </label>
          <label>
            Gender
            <input v-model="draftGender" type="text" />
          </label>
          <label>
            Time zone
            <input v-model="draftTimeZone" type="text" placeholder="e.g. Europe/Paris" />
          </label>
          <label>
            Units
            <input v-model="draftUnits" type="text" placeholder="e.g. metric" />
          </label>
        </form>
        <p v-if="personalError" class="action-error">{{ personalError }}</p>
      </div>
    </section>

    <section id="block-integrations" data-block-key="integrations" class="card">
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

          <template v-if="tpConnected">
            <dl class="info-grid compact">
              <div class="row">
                <dt>TP athlete id</dt>
                <dd>{{ athlete.tp_athlete_id }}</dd>
              </div>
              <div class="row">
                <dt>Activities synced</dt>
                <dd>{{ formatTimestamp(athlete.last_workout_synced_at) }}</dd>
              </div>
            </dl>

            <div class="sync-actions">
              <button
                type="button"
                class="action-btn primary"
                :disabled="syncActivitiesLoading"
                @click="syncActivities"
              >
                <i
                  :class="[
                    'fa-solid',
                    syncActivitiesLoading ? 'fa-circle-notch fa-spin' : 'fa-calendar-days',
                    'btn-icon',
                  ]"
                  aria-hidden="true"
                />
                {{ syncActivitiesLoading ? 'Syncing…' : 'Sync activities' }}
              </button>

              <button
                type="button"
                class="action-btn danger"
                :disabled="tpDisconnectSaving"
                @click="disconnectTp"
              >
                {{ tpDisconnectSaving ? 'Disconnecting…' : 'Disconnect' }}
              </button>
            </div>
          </template>

          <template v-else>
            <p class="empty">
              Link this workspace to a TrainingPeaks athlete to sync rides.
            </p>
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
                TrainingPeaks athlete id
                <input
                  v-model="tpConnectId"
                  type="number"
                  min="1"
                  step="1"
                  required
                  placeholder="e.g. 1234567"
                />
              </label>
              <div class="card-actions">
                <button type="submit" class="action-btn primary" :disabled="tpConnectSaving">
                  {{ tpConnectSaving ? 'Connecting…' : 'Connect' }}
                </button>
                <button
                  type="button"
                  class="action-btn"
                  :disabled="tpConnectSaving"
                  @click="tpConnectOpen = false"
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
  </div>
</template>

<style scoped>
.athlete-settings {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.athlete-settings > .card {
  scroll-margin-top: 1rem;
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
  margin-left: auto;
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
.btn-icon {
  font-size: var(--text-size-icon-relative);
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
.edit-form {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 0.75rem;
}
.edit-form label,
.connect-form label {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  font-size: var(--text-size-supporting);
  color: var(--content-secondary);
}
.edit-form input,
.connect-form input {
  font: inherit;
  padding: 0.45rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
}
.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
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
.sync-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  align-items: flex-start;
}
.connect-form {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  max-width: 280px;
}
</style>
