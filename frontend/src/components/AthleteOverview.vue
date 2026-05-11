<script setup lang="ts">
import { computed, ref } from 'vue'
import type { AthleteDetail, ZoneGroup, ZoneRow } from '../lib/api'
import { api } from '../lib/api'
import { defaultGroup } from '../lib/zones'

const props = defineProps<{ athlete: AthleteDetail }>()

const emit = defineEmits<{
  updated: []
}>()

const settings = computed(() => props.athlete.settings ?? null)

const powerGroup = computed<ZoneGroup | null>(() => defaultGroup(settings.value?.powerZones))
const hrGroup = computed<ZoneGroup | null>(() => defaultGroup(settings.value?.heartRateZones))

function rangeLabel(z: ZoneRow): string {
  const max = z.maximum > 0 ? z.maximum : '∞'
  return `${z.minimum} – ${max}`
}

const fullName = computed(() => {
  const a = props.athlete
  const parts = [a.first_name, a.last_name].filter(Boolean)
  return parts.length ? parts.join(' ') : `Athlete #${a.athlete_id}`
})

const ageDisplay = computed(() => {
  const age = settings.value?.age
  return age != null ? String(age) : '—'
})

const lastWorkoutSyncLabel = computed(() => {
  const iso = props.athlete.last_workout_synced_at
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
})

const refreshingSettings = ref(false)
const syncingWorkouts = ref(false)
const actionError = ref<string | null>(null)

async function onRefreshSettings() {
  actionError.value = null
  refreshingSettings.value = true
  try {
    await api.refreshAthleteSettings(props.athlete.athlete_id)
    emit('updated')
  } catch (e) {
    actionError.value = (e as Error).message
  } finally {
    refreshingSettings.value = false
  }
}

async function onSyncWorkouts() {
  actionError.value = null
  syncingWorkouts.value = true
  try {
    await api.syncAthlete(props.athlete.athlete_id)
    emit('updated')
  } catch (e) {
    actionError.value = (e as Error).message
  } finally {
    syncingWorkouts.value = false
  }
}
</script>

<template>
  <div class="athlete-overview">
    <section class="card profile-card">
      <div class="card-header profile-card-header">
        <h3>
          <i class="fa-solid fa-user card-icon" aria-hidden="true"></i>
          {{ fullName }}
        </h3>
        <div class="profile-actions">
          <button
            type="button"
            class="action-btn"
            :disabled="refreshingSettings || syncingWorkouts"
            @click="onRefreshSettings"
          >
            {{ refreshingSettings ? 'Refreshing…' : 'Refresh settings' }}
          </button>
          <button
            type="button"
            class="action-btn primary"
            :disabled="refreshingSettings || syncingWorkouts"
            @click="onSyncWorkouts"
          >
            {{ syncingWorkouts ? 'Syncing…' : 'Sync workouts' }}
          </button>
        </div>
      </div>
      <div class="card-content">
        <dl class="profile-grid">
          <div class="row">
            <dt>Age</dt>
            <dd>{{ ageDisplay }}</dd>
          </div>
          <div class="row">
            <dt>Workouts</dt>
            <dd>{{ athlete.workout_count }}</dd>
          </div>
          <div class="row">
            <dt>Last workout sync</dt>
            <dd>{{ lastWorkoutSyncLabel }}</dd>
          </div>
        </dl>
        <p v-if="actionError" class="action-error">{{ actionError }}</p>
      </div>
    </section>

    <div class="zones-row">
      <section class="card zones-card">
        <div class="card-header">
          <h3>
            <i class="fa-solid fa-bolt card-icon" aria-hidden="true"></i>
            Power zones
          </h3>
          <span v-if="powerGroup?.threshold" class="threshold-pill">
            FTP {{ powerGroup.threshold }} W
          </span>
        </div>
        <div class="card-content">
          <p v-if="!powerGroup || !powerGroup.zones?.length" class="empty">
            No power zones configured for this athlete.
          </p>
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
      </section>

      <section class="card zones-card">
        <div class="card-header">
          <h3>
            <i class="fa-solid fa-heart-pulse card-icon" aria-hidden="true"></i>
            Heart-rate zones
          </h3>
          <span v-if="hrGroup?.threshold" class="threshold-pill">
            LTHR {{ hrGroup.threshold }} bpm
          </span>
          <span v-if="hrGroup?.maximumHeartRate" class="threshold-pill subtle">
            Max {{ hrGroup.maximumHeartRate }}
          </span>
        </div>
        <div class="card-content">
          <p v-if="!hrGroup || !hrGroup.zones?.length" class="empty">
            No heart-rate zones configured for this athlete.
          </p>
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
      </section>
    </div>

    <p v-if="!settings" class="empty settings-hint">
      No cached settings yet. Use <strong>Refresh settings</strong> to load zones from TrainingPeaks.
    </p>
  </div>
</template>

<style scoped>
.athlete-overview {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.profile-card-header {
  flex-wrap: wrap;
  align-items: flex-start;
}
.profile-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-left: auto;
}
.action-btn {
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
.action-btn.primary:hover:not(:disabled) {
  background: var(--brand-100);
}
.action-error {
  margin: 0.65rem 0 0;
  font-size: 0.82rem;
  color: var(--status-error);
}

.zones-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 1rem;
  align-items: stretch;
}
@media (max-width: 860px) {
  .zones-row {
    grid-template-columns: 1fr;
  }
}
.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  flex-wrap: wrap;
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
.threshold-pill.subtle {
  color: var(--text-secondary);
  background: var(--bg-tertiary);
  border-color: var(--border-primary);
}

.profile-grid {
  margin: 0;
  display: flex;
  flex-direction: column;
}
.profile-grid .row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.8rem;
  padding: 0.5rem 0;
  border-bottom: 1px solid var(--border-muted);
}
.profile-grid dt {
  color: var(--text-tertiary);
  font-size: 0.78rem;
}
.profile-grid dd {
  margin: 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.zone-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.86rem;
  font-variant-numeric: tabular-nums;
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
.empty {
  margin: 0;
  color: var(--text-tertiary);
}
.settings-hint {
  font-size: 0.85rem;
}
</style>
