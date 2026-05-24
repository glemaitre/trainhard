<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AthleteDetail, ZoneGroup, ZoneRow } from '../lib/api'
import { api } from '../lib/api'
import { defaultGroup } from '../lib/zones'

const props = defineProps<{ athlete: AthleteDetail }>()

const emit = defineEmits<{
  updated: []
}>()

const TP_SYNC_RANGE_KEY = 'trainhard.tpSyncRange'

const settings = computed(() => props.athlete.settings ?? null)
const tpConnected = computed(() => props.athlete.tp_athlete_id != null)

const powerGroup = computed<ZoneGroup | null>(() =>
  defaultGroup(settings.value?.powerZones),
)
const hrGroup = computed<ZoneGroup | null>(() =>
  defaultGroup(settings.value?.heartRateZones),
)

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

function defaultSyncRange(): { start: string; end: string } {
  const end = new Date()
  const start = new Date()
  start.setDate(start.getDate() - 90)
  return {
    start: start.toISOString().slice(0, 10),
    end: end.toISOString().slice(0, 10),
  }
}

function loadSyncRange(): { start: string; end: string } {
  try {
    const raw = localStorage.getItem(TP_SYNC_RANGE_KEY)
    if (raw) {
      const parsed = JSON.parse(raw) as { start?: string; end?: string }
      if (parsed.start && parsed.end) return { start: parsed.start, end: parsed.end }
    }
  } catch {
    /* ignore */
  }
  return defaultSyncRange()
}

function saveSyncRange(range: { start: string; end: string }): void {
  try {
    localStorage.setItem(TP_SYNC_RANGE_KEY, JSON.stringify(range))
  } catch {
    /* ignore */
  }
}

// --- Personal info edit state ---
const personalEditing = ref(false)
const personalSaving = ref(false)
const personalError = ref<string | null>(null)
const draftFirstName = ref('')
const draftLastName = ref('')
const draftEmail = ref('')
const draftAge = ref<string>('')
const draftGender = ref('')
const draftTimeZone = ref('')
const draftUnits = ref('')

function startPersonalEdit() {
  personalError.value = null
  draftFirstName.value = props.athlete.first_name ?? ''
  draftLastName.value = props.athlete.last_name ?? ''
  draftEmail.value = props.athlete.email ?? ''
  draftAge.value =
    settings.value?.age != null ? String(settings.value.age) : ''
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
    const ageNum = draftAge.value.trim() ? Number(draftAge.value) : null
    const settingsPatch: Record<string, unknown> = {}
    if (draftGender.value.trim()) settingsPatch.gender = draftGender.value.trim()
    else settingsPatch.gender = null
    if (draftTimeZone.value.trim()) settingsPatch.timeZone = draftTimeZone.value.trim()
    else settingsPatch.timeZone = null
    if (draftUnits.value.trim()) settingsPatch.units = draftUnits.value.trim()
    else settingsPatch.units = null
    settingsPatch.age =
      ageNum != null && !Number.isNaN(ageNum) ? ageNum : null

    await api.editAthlete(props.athlete.athlete_id, {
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

// --- Performance edit state ---
const perfEditing = ref(false)
const perfSaving = ref(false)
const perfError = ref<string | null>(null)
const draftPowerThreshold = ref<string>('')
const draftHrMax = ref<string>('')
const draftPowerZones = ref<ZoneRow[]>([])
const draftHrZones = ref<ZoneRow[]>([])

function cloneZones(zones: ZoneRow[] | null | undefined): ZoneRow[] {
  return (zones ?? []).map((z) => ({
    label: z.label ?? '',
    minimum: z.minimum,
    maximum: z.maximum,
  }))
}

function startPerfEdit() {
  perfError.value = null
  draftPowerThreshold.value =
    powerGroup.value?.threshold != null ? String(powerGroup.value.threshold) : ''
  draftHrMax.value =
    hrGroup.value?.maximumHeartRate != null
      ? String(hrGroup.value.maximumHeartRate)
      : ''
  draftPowerZones.value = cloneZones(powerGroup.value?.zones)
  draftHrZones.value = cloneZones(hrGroup.value?.zones)
  perfEditing.value = true
}

function cancelPerfEdit() {
  perfEditing.value = false
  perfError.value = null
}

function mergeGroup(
  groups: ZoneGroup[] | null | undefined,
  updated: ZoneGroup,
): ZoneGroup[] {
  const list = groups ? [...groups] : []
  const idx = list.findIndex((g) => (g.workoutTypeId ?? 0) === 0)
  if (idx >= 0) {
    list[idx] = { ...list[idx], ...updated }
    return list
  }
  return [{ workoutTypeId: 0, ...updated }, ...list]
}

async function savePerf() {
  perfSaving.value = true
  perfError.value = null
  try {
    const ftp = draftPowerThreshold.value.trim()
      ? Number(draftPowerThreshold.value)
      : null
    const hrMax = draftHrMax.value.trim() ? Number(draftHrMax.value) : null

    const powerUpdated: ZoneGroup = {
      ...(powerGroup.value ?? { workoutTypeId: 0 }),
      threshold: ftp != null && !Number.isNaN(ftp) ? ftp : null,
      zones: draftPowerZones.value.map((z) => ({
        label: z.label || null,
        minimum: Number(z.minimum) || 0,
        maximum: Number(z.maximum) || 0,
      })),
    }
    const hrUpdated: ZoneGroup = {
      ...(hrGroup.value ?? { workoutTypeId: 0 }),
      maximumHeartRate: hrMax != null && !Number.isNaN(hrMax) ? hrMax : null,
      zones: draftHrZones.value.map((z) => ({
        label: z.label || null,
        minimum: Number(z.minimum) || 0,
        maximum: Number(z.maximum) || 0,
      })),
    }

    await api.editAthlete(props.athlete.athlete_id, {
      settings_patch: {
        powerZones: mergeGroup(settings.value?.powerZones, powerUpdated),
        heartRateZones: mergeGroup(settings.value?.heartRateZones, hrUpdated),
      },
    })
    perfEditing.value = false
    emit('updated')
  } catch (e) {
    perfError.value = (e as Error).message
  } finally {
    perfSaving.value = false
  }
}

function addPowerZone() {
  draftPowerZones.value.push({ label: '', minimum: 0, maximum: 0 })
}

function addHrZone() {
  draftHrZones.value.push({ label: '', minimum: 0, maximum: 0 })
}

function removePowerZone(index: number) {
  draftPowerZones.value.splice(index, 1)
}

function removeHrZone(index: number) {
  draftHrZones.value.splice(index, 1)
}

function rangeLabel(z: ZoneRow): string {
  const max = z.maximum > 0 ? z.maximum : '∞'
  return `${z.minimum} – ${max}`
}

// --- Integrations ---
const tpConnectOpen = ref(false)
const tpConnectId = ref('')
const tpConnectSaving = ref(false)
const tpDisconnectSaving = ref(false)
const syncProfileLoading = ref(false)
const syncActivitiesLoading = ref(false)
const integrationError = ref<string | null>(null)
const syncRangeOpen = ref(false)
const syncStart = ref('')
const syncEnd = ref('')

watch(
  () => props.athlete.athlete_id,
  () => {
    const range = loadSyncRange()
    syncStart.value = range.start
    syncEnd.value = range.end
    tpConnectOpen.value = false
    tpConnectId.value = ''
    integrationError.value = null
  },
  { immediate: true },
)

async function connectTp() {
  const id = Number(tpConnectId.value.trim())
  if (!id || Number.isNaN(id)) {
    integrationError.value = 'Enter a valid TrainingPeaks athlete id.'
    return
  }
  tpConnectSaving.value = true
  integrationError.value = null
  try {
    await api.editAthlete(props.athlete.athlete_id, { tp_athlete_id: id })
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
    await api.editAthlete(props.athlete.athlete_id, { tp_athlete_id: null })
    emit('updated')
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    tpDisconnectSaving.value = false
  }
}

async function syncProfile() {
  integrationError.value = null
  syncProfileLoading.value = true
  try {
    await api.refreshAthleteSettings(props.athlete.athlete_id)
    emit('updated')
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    syncProfileLoading.value = false
  }
}

async function syncActivities() {
  integrationError.value = null
  syncActivitiesLoading.value = true
  saveSyncRange({ start: syncStart.value, end: syncEnd.value })
  try {
    await api.syncAthlete(props.athlete.athlete_id, {
      start: syncStart.value,
      end: syncEnd.value,
    })
    syncRangeOpen.value = false
    emit('updated')
  } catch (e) {
    integrationError.value = (e as Error).message
  } finally {
    syncActivitiesLoading.value = false
  }
}
</script>

<template>
  <div class="athlete-profile">
    <!-- Personal info -->
    <section class="card">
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
        <p v-if="tpConnected" class="tp-hint">
          TrainingPeaks sync will overwrite these values.
        </p>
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

    <!-- Performance settings -->
    <section class="card">
      <div class="card-header card-header-row">
        <h3>
          <i class="fa-solid fa-bolt card-icon" aria-hidden="true"></i>
          Performance settings
        </h3>
        <div v-if="!perfEditing" class="card-actions">
          <button type="button" class="action-btn" @click="startPerfEdit">Edit</button>
        </div>
        <div v-else class="card-actions">
          <button
            type="button"
            class="action-btn primary"
            :disabled="perfSaving"
            @click="savePerf"
          >
            {{ perfSaving ? 'Saving…' : 'Save' }}
          </button>
          <button type="button" class="action-btn" :disabled="perfSaving" @click="cancelPerfEdit">
            Cancel
          </button>
        </div>
      </div>
      <div class="card-content">
        <p v-if="tpConnected" class="tp-hint">
          TrainingPeaks sync will overwrite these values.
        </p>
        <template v-if="!perfEditing">
          <div class="zones-row">
            <div class="zone-block">
              <div class="zone-block-header">
                <span class="zone-title">Power zones</span>
                <span v-if="powerGroup?.threshold" class="threshold-pill">
                  FTP {{ powerGroup.threshold }} W
                </span>
              </div>
              <p v-if="!powerGroup?.zones?.length" class="empty">No power zones configured.</p>
              <table v-else class="zone-table">
                <thead>
                  <tr>
                    <th>Zone</th>
                    <th>Name</th>
                    <th>Range (W)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(z, i) in powerGroup.zones" :key="i">
                    <td class="zone-num">{{ i + 1 }}</td>
                    <td>{{ z.label || '—' }}</td>
                    <td class="num">{{ rangeLabel(z) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="zone-block">
              <div class="zone-block-header">
                <span class="zone-title">Heart-rate zones</span>
                <span v-if="hrGroup?.maximumHeartRate" class="threshold-pill">
                  Max {{ hrGroup.maximumHeartRate }} bpm
                </span>
              </div>
              <p v-if="!hrGroup?.zones?.length" class="empty">No HR zones configured.</p>
              <table v-else class="zone-table">
                <thead>
                  <tr>
                    <th>Zone</th>
                    <th>Name</th>
                    <th>Range (bpm)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(z, i) in hrGroup.zones" :key="i">
                    <td class="zone-num">{{ i + 1 }}</td>
                    <td>{{ z.label || '—' }}</td>
                    <td class="num">{{ rangeLabel(z) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
        <template v-else>
          <div class="zones-row">
            <div class="zone-block">
              <label class="threshold-field">
                FTP (W)
                <input v-model="draftPowerThreshold" type="number" min="0" step="1" />
              </label>
              <table class="zone-table edit-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Min</th>
                    <th>Max</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(z, i) in draftPowerZones" :key="i">
                    <td><input v-model="z.label" type="text" class="cell-input" /></td>
                    <td>
                      <input v-model.number="z.minimum" type="number" class="cell-input num" />
                    </td>
                    <td>
                      <input v-model.number="z.maximum" type="number" class="cell-input num" />
                    </td>
                    <td>
                      <button type="button" class="icon-btn" @click="removePowerZone(i)">
                        <i class="fa-solid fa-trash" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
              <button type="button" class="action-btn" @click="addPowerZone">Add zone</button>
            </div>
            <div class="zone-block">
              <label class="threshold-field">
                HR max (bpm)
                <input v-model="draftHrMax" type="number" min="0" step="1" />
              </label>
              <table class="zone-table edit-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Min</th>
                    <th>Max</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(z, i) in draftHrZones" :key="i">
                    <td><input v-model="z.label" type="text" class="cell-input" /></td>
                    <td>
                      <input v-model.number="z.minimum" type="number" class="cell-input num" />
                    </td>
                    <td>
                      <input v-model.number="z.maximum" type="number" class="cell-input num" />
                    </td>
                    <td>
                      <button type="button" class="icon-btn" @click="removeHrZone(i)">
                        <i class="fa-solid fa-trash" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
              <button type="button" class="action-btn" @click="addHrZone">Add zone</button>
            </div>
          </div>
        </template>
        <p v-if="perfError" class="action-error">{{ perfError }}</p>
      </div>
    </section>

    <!-- Integrations -->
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

          <template v-if="tpConnected">
            <dl class="info-grid compact">
              <div class="row">
                <dt>TP athlete id</dt>
                <dd>{{ athlete.tp_athlete_id }}</dd>
              </div>
              <div class="row">
                <dt>Profile synced</dt>
                <dd>{{ formatTimestamp(athlete.settings_synced_at) }}</dd>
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
                :disabled="syncProfileLoading || syncActivitiesLoading"
                @click="syncProfile"
              >
                <i
                  :class="[
                    'fa-solid',
                    syncProfileLoading ? 'fa-circle-notch fa-spin' : 'fa-user-gear',
                    'btn-icon',
                  ]"
                  aria-hidden="true"
                />
                {{ syncProfileLoading ? 'Syncing…' : 'Sync profile and zones' }}
              </button>

              <div class="sync-activities-wrap">
                <button
                  type="button"
                  class="action-btn primary"
                  :disabled="syncProfileLoading || syncActivitiesLoading"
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
                  class="action-btn range-btn"
                  :aria-expanded="syncRangeOpen"
                  @click="syncRangeOpen = !syncRangeOpen"
                >
                  {{ syncStart }} – {{ syncEnd }}
                  <i class="fa-solid fa-chevron-down" aria-hidden="true" />
                </button>
                <div v-if="syncRangeOpen" class="range-popover">
                  <label>
                    Start
                    <input v-model="syncStart" type="date" />
                  </label>
                  <label>
                    End
                    <input v-model="syncEnd" type="date" />
                  </label>
                </div>
              </div>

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
              Link this workspace to a TrainingPeaks athlete to sync profile, zones, and
              activities.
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
.athlete-profile {
  display: flex;
  flex-direction: column;
  gap: 1rem;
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
  font-size: 0.78rem;
  font-weight: 600;
  padding: 0.35rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--bg-primary);
  color: var(--text-secondary);
  cursor: pointer;
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}
.btn-icon {
  font-size: 0.8em;
}
.action-btn:hover:not(:disabled) {
  color: var(--brand-primary);
  border-color: var(--brand-primary);
  background: var(--bg-tertiary);
}
.action-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.action-btn.primary {
  border-color: var(--brand-primary);
  color: var(--brand-primary);
  background: var(--brand-50);
}
.action-btn.danger {
  border-color: var(--status-error);
  color: var(--status-error);
  background: transparent;
}
.action-btn.danger:hover:not(:disabled) {
  background: rgba(185, 28, 28, 0.08);
}
.action-error {
  margin: 0.65rem 0 0;
  font-size: 0.82rem;
  color: var(--status-error);
}
.tp-hint {
  margin: 0 0 0.75rem;
  font-size: 0.78rem;
  color: var(--text-tertiary);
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
  color: var(--text-tertiary);
  font-size: 0.78rem;
}
.info-grid dd {
  margin: 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.edit-form {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 0.75rem;
}
.edit-form label,
.connect-form label,
.range-popover label {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  font-size: 0.82rem;
  color: var(--text-secondary);
}
.edit-form input,
.connect-form input,
.range-popover input,
.threshold-field input,
.cell-input {
  font: inherit;
  padding: 0.45rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--bg-primary);
  color: var(--text-primary);
}
.zones-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 1rem;
}
@media (max-width: 860px) {
  .zones-row {
    grid-template-columns: 1fr;
  }
}
.zone-block-header {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}
.zone-title {
  font-weight: 600;
  font-size: 0.9rem;
}
.threshold-pill {
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--brand-primary-hover);
  background: var(--brand-50);
  border: 1px solid var(--brand-100);
  padding: 0.18rem 0.55rem;
  border-radius: 999px;
}
.threshold-field {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  font-size: 0.82rem;
  margin-bottom: 0.65rem;
}
.zone-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.86rem;
  font-variant-numeric: tabular-nums;
  margin-bottom: 0.5rem;
}
.zone-table th {
  text-align: left;
  font-size: 0.66rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-tertiary);
  font-weight: 600;
  padding: 0 0 0.35rem;
  border-bottom: 1px solid var(--border-primary);
}
.zone-table td {
  padding: 0.45rem 0;
  border-bottom: 1px solid var(--border-muted);
}
.zone-num {
  width: 2rem;
  font-weight: 700;
  color: var(--brand-primary);
}
.zone-table td.num,
.zone-table th:last-child {
  text-align: right;
}
.cell-input.num {
  width: 4.5rem;
  text-align: right;
}
.icon-btn {
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  padding: 0.2rem;
}
.icon-btn:hover {
  color: var(--status-error);
}
.empty {
  margin: 0;
  color: var(--text-tertiary);
  font-size: 0.85rem;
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
  font-weight: 600;
  font-size: 0.95rem;
}
.status-badge {
  font-size: 0.72rem;
  font-weight: 600;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.status-badge.connected {
  background: var(--brand-50);
  color: var(--brand-primary);
  border: 1px solid var(--brand-100);
}
.status-badge.disconnected {
  background: var(--bg-tertiary);
  color: var(--text-tertiary);
  border: 1px solid var(--border-primary);
}
.sync-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  align-items: flex-start;
}
.sync-activities-wrap {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  align-items: center;
}
.range-btn {
  font-variant-numeric: tabular-nums;
}
.range-popover {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.65rem;
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  min-width: 12rem;
}
.connect-form {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  max-width: 280px;
}
</style>
