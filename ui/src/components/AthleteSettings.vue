<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { AthleteDetail, AthleteEditPayload, CoachTpAthlete } from "../lib/api";
import ExpandableCard from "./ExpandableCard.vue";
import NumericInput from "./NumericInput.vue";
import TpReconnectCard from "./TpReconnectCard.vue";
import TpRosterPicker from "./TpRosterPicker.vue";
import WelcomeTpConnectStep from "./WelcomeTpConnectStep.vue";

const props = withDefaults(
  defineProps<{
    athlete: AthleteDetail;
    editAthlete: (body: AthleteEditPayload) => Promise<void>;
    syncActivitiesFn: () => Promise<void>;
    listTpAthletesFn?: () => Promise<CoachTpAthlete[]>;
    connectTpFn?: (tpAthleteId: number) => Promise<void>;
    disconnectTpFn?: () => Promise<void>;
    connectPolarFn?: () => Promise<void>;
    disconnectPolarFn?: () => Promise<void>;
    hasTpCookie?: boolean;
    saveTpCookieFn?: (cookie: string) => Promise<void>;
    isOwner?: boolean;
    requestIntegrationAccessFn?: () => Promise<void>;
    reconnectRequest?: number;
  }>(),
  { hasTpCookie: true, isOwner: true, reconnectRequest: 0 }
);

const emit = defineEmits<{
  updated: [];
}>();

const personalEditing = ref(false);
const personalSaving = ref(false);
const personalError = ref<string | null>(null);
const draftFirstName = ref("");
const draftLastName = ref("");
const draftEmail = ref("");
const draftAge = ref<number | null>(null);
const draftGender = ref("");
const draftTimeZone = ref("");
const draftUnits = ref("");
const tpConnectStage = ref<"cookie" | "roster" | null>(null);
const tpConnectId = ref<number | null>(null);
const tpRoster = ref<CoachTpAthlete[]>([]);
const tpRosterLoading = ref(false);
const tpRosterError = ref<string | null>(null);
const tpCookieSaving = ref(false);
const tpCookieError = ref<string | null>(null);
const tpConnectSaving = ref(false);
const tpDisconnectSaving = ref(false);
const polarConnectSaving = ref(false);
const polarDisconnectSaving = ref(false);
const syncActivitiesLoading = ref(false);
const integrationError = ref<string | null>(null);
const tpReconnectStage = ref(false);
const askingPermission = ref(false);

const settings = computed(() => props.athlete.settings ?? null);
const tpConnected = computed(() => props.athlete.tp_athlete_id != null);
const polarConnected = computed(() => props.athlete.polar_user_id != null);
const polarAvailable = computed(() => props.athlete.polar_configured);
const viewOnly = computed(() => props.athlete.can_manage_integrations === false);
const tpNeedsReconnect = computed(() => props.athlete.tp_connected_by?.needs_reconnect === true);
const ownerLabel = computed(() => {
  const a = props.athlete;
  return a.first_name || fullName(a);
});
const askedToday = computed(() => {
  const iso = props.athlete.integrations_requested_at;
  if (!iso) return false;
  const asked = new Date(iso);
  if (Number.isNaN(asked.getTime())) return false;
  return asked.toDateString() === new Date().toDateString();
});
const askedOnLabel = computed(() => {
  const iso = props.athlete.integrations_requested_at;
  if (!iso) return "";
  const asked = new Date(iso);
  if (Number.isNaN(asked.getTime())) return "";
  return `Asked on ${asked.toLocaleDateString(undefined, { day: "numeric", month: "long" })}`;
});
const askButtonLabel = computed(() => {
  if (!props.athlete.integrations_requested_at) return "Ask for permission";
  return askedToday.value ? "Asked today" : "Ask again";
});

function fullName(a: AthleteDetail): string {
  const parts = [a.first_name, a.last_name].filter(Boolean);
  return parts.length ? parts.join(" ") : "Unnamed athlete";
}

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

function startPersonalEdit() {
  personalError.value = null;
  draftFirstName.value = props.athlete.first_name ?? "";
  draftLastName.value = props.athlete.last_name ?? "";
  draftEmail.value = props.athlete.email ?? "";
  draftAge.value = settings.value?.age ?? null;
  draftGender.value = String(settings.value?.gender ?? "");
  draftTimeZone.value = String(settings.value?.timeZone ?? "");
  draftUnits.value = String(settings.value?.units ?? "");
  personalEditing.value = true;
}

function cancelPersonalEdit() {
  personalEditing.value = false;
  personalError.value = null;
}

async function savePersonal() {
  personalSaving.value = true;
  personalError.value = null;
  try {
    const ageNum = draftAge.value;
    const settingsPatch: Record<string, unknown> = {};
    if (draftGender.value.trim()) settingsPatch.gender = draftGender.value.trim();
    else settingsPatch.gender = null;
    if (draftTimeZone.value.trim()) settingsPatch.timeZone = draftTimeZone.value.trim();
    else settingsPatch.timeZone = null;
    if (draftUnits.value.trim()) settingsPatch.units = draftUnits.value.trim();
    else settingsPatch.units = null;
    settingsPatch.age = ageNum;

    await props.editAthlete({
      first_name: draftFirstName.value.trim() || null,
      last_name: draftLastName.value.trim() || null,
      email: draftEmail.value.trim() || null,
      settings_patch: settingsPatch,
    });
    personalEditing.value = false;
    emit("updated");
  } catch (e) {
    personalError.value = (e as Error).message;
  } finally {
    personalSaving.value = false;
  }
}

async function loadTpRoster() {
  if (!props.listTpAthletesFn) return;
  tpRoster.value = [];
  tpRosterLoading.value = true;
  tpRosterError.value = null;
  try {
    tpRoster.value = await props.listTpAthletesFn();
  } catch (e) {
    tpRosterError.value = (e as Error).message;
  } finally {
    tpRosterLoading.value = false;
  }
}

async function openTpConnect() {
  tpConnectId.value = null;
  tpRosterError.value = null;
  integrationError.value = null;
  if (props.hasTpCookie === false) {
    tpCookieError.value = null;
    tpConnectStage.value = "cookie";
    return;
  }
  tpConnectStage.value = "roster";
  await loadTpRoster();
}

async function saveTpCookie(cookie: string) {
  if (!props.saveTpCookieFn) return;
  tpCookieSaving.value = true;
  tpCookieError.value = null;
  try {
    await props.saveTpCookieFn(cookie);
    if (tpReconnectStage.value) {
      tpReconnectStage.value = false;
      tpConnectStage.value = null;
      emit("updated");
      return;
    }
    tpConnectStage.value = "roster";
    await loadTpRoster();
  } catch (e) {
    tpCookieError.value = (e as Error).message;
  } finally {
    tpCookieSaving.value = false;
  }
}

function cancelTpConnect() {
  tpConnectStage.value = null;
  tpConnectId.value = null;
  tpRosterError.value = null;
  tpCookieError.value = null;
  tpReconnectStage.value = false;
}

async function connectTp() {
  const id = tpConnectId.value;
  if (id === null) {
    integrationError.value = "Choose a TrainingPeaks athlete.";
    return;
  }
  if (!props.connectTpFn) return;
  tpConnectSaving.value = true;
  integrationError.value = null;
  try {
    await props.connectTpFn(id);
    tpConnectStage.value = null;
    tpConnectId.value = null;
    emit("updated");
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    tpConnectSaving.value = false;
  }
}

async function disconnectTp() {
  if (!props.disconnectTpFn) return;
  tpDisconnectSaving.value = true;
  integrationError.value = null;
  try {
    await props.disconnectTpFn();
    emit("updated");
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    tpDisconnectSaving.value = false;
  }
}

async function connectPolar() {
  if (!props.connectPolarFn) return;
  polarConnectSaving.value = true;
  integrationError.value = null;
  try {
    await props.connectPolarFn();
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    polarConnectSaving.value = false;
  }
}

async function disconnectPolar() {
  if (!props.disconnectPolarFn) return;
  polarDisconnectSaving.value = true;
  integrationError.value = null;
  try {
    await props.disconnectPolarFn();
    emit("updated");
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    polarDisconnectSaving.value = false;
  }
}

async function syncActivities() {
  integrationError.value = null;
  syncActivitiesLoading.value = true;
  try {
    await props.syncActivitiesFn();
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    syncActivitiesLoading.value = false;
    emit("updated");
  }
}

async function askPermission() {
  if (!props.requestIntegrationAccessFn || askingPermission.value) return;
  askingPermission.value = true;
  integrationError.value = null;
  try {
    await props.requestIntegrationAccessFn();
  } catch (e) {
    integrationError.value = (e as Error).message;
  } finally {
    askingPermission.value = false;
  }
}

function openTpReconnect() {
  tpReconnectStage.value = true;
  tpConnectStage.value = "cookie";
  tpCookieError.value = null;
}

watch(
  () => props.athlete.athlete_id,
  () => {
    tpConnectStage.value = null;
    tpConnectId.value = null;
    tpRoster.value = [];
    tpRosterError.value = null;
    tpCookieError.value = null;
    integrationError.value = null;
  },
  { immediate: true }
);

watch(
  () => props.reconnectRequest,
  (value) => {
    if (value > 0) openTpReconnect();
  },
  { immediate: true }
);
</script>

<template>
  <div class="athlete-settings">
    <ExpandableCard
      id="block-personal-info"
      data-block-key="personal-info"
      title="Personal info"
      icon="fa-solid fa-user"
    >
      <template #actions>
        <div v-if="!personalEditing" class="card-actions">
          <button type="button" class="action-btn" @click="startPersonalEdit">Edit</button>
        </div>
        <div v-else class="card-actions">
          <button
            type="button"
            class="action-btn primary"
            :disabled="personalSaving"
            @click="savePersonal"
          >
            {{ personalSaving ? "Saving…" : "Save" }}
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
      </template>
      <template v-if="!personalEditing">
        <dl class="info-grid">
          <div class="row">
            <dt>Name</dt>
            <dd>{{ fullName(athlete) }}</dd>
          </div>
          <div class="row">
            <dt>Email</dt>
            <dd>{{ athlete.email ?? "—" }}</dd>
          </div>
          <div class="row">
            <dt>Age</dt>
            <dd>{{ settings?.age ?? "—" }}</dd>
          </div>
          <div class="row">
            <dt>Gender</dt>
            <dd>{{ settings?.gender ?? "—" }}</dd>
          </div>
          <div class="row">
            <dt>Time zone</dt>
            <dd>{{ settings?.timeZone ?? "—" }}</dd>
          </div>
          <div class="row">
            <dt>Units</dt>
            <dd>{{ settings?.units ?? "—" }}</dd>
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
          <NumericInput v-model="draftAge" integer :min="0" aria-label="Age" />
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
      <p v-if="personalError" class="action-error" role="alert">{{ personalError }}</p>
    </ExpandableCard>

    <ExpandableCard
      id="block-integrations"
      data-block-key="integrations"
      title="Integrations"
      icon="fa-solid fa-plug"
    >
      <div class="integration-row">
        <div class="integration-header">
          <span class="integration-name">TrainingPeaks</span>
          <span class="status-badge" :class="tpConnected ? 'connected' : 'disconnected'">
            {{ tpConnected ? "Connected" : "Not connected" }}
          </span>
          <span v-if="viewOnly" class="status-badge view-only">View only</span>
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
          <p v-if="athlete.tp_connected_by" class="connector-line">
            {{
              athlete.tp_connected_by.is_caller
                ? "Connected by you"
                : `Connected by ${athlete.tp_connected_by.display_name ?? "someone else"}`
            }}
          </p>

          <TpReconnectCard
            v-if="tpNeedsReconnect && tpConnectStage !== 'cookie'"
            :is-caller="athlete.tp_connected_by?.is_caller ?? false"
            :connector-name="athlete.tp_connected_by?.display_name"
            @reconnect="openTpReconnect"
          />
          <WelcomeTpConnectStep
            v-if="tpConnectStage === 'cookie'"
            :heading-level="2"
            :saving="tpCookieSaving"
            :error="tpCookieError"
            @submit="saveTpCookie"
            @back="cancelTpConnect"
          />

          <div v-if="!viewOnly" class="sync-actions">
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
                  'action-icon',
                ]"
                aria-hidden="true"
              />
              {{ syncActivitiesLoading ? "Syncing…" : "Sync activities" }}
            </button>

            <button
              type="button"
              class="action-btn danger"
              :disabled="tpDisconnectSaving"
              @click="disconnectTp"
            >
              {{ tpDisconnectSaving ? "Disconnecting…" : "Disconnect" }}
            </button>
          </div>
        </template>

        <template v-else>
          <p v-if="!viewOnly" class="empty">
            Link this workspace to a TrainingPeaks athlete to sync rides.
          </p>
          <button
            v-if="!tpConnectStage && !viewOnly"
            type="button"
            class="action-btn primary"
            @click="openTpConnect"
          >
            Connect to TrainingPeaks
          </button>
          <WelcomeTpConnectStep
            v-else-if="tpConnectStage === 'cookie' && !viewOnly"
            :heading-level="2"
            :saving="tpCookieSaving"
            :error="tpCookieError"
            @submit="saveTpCookie"
            @back="cancelTpConnect"
          />
          <form v-else-if="!viewOnly" class="connect-form" @submit.prevent="connectTp">
            <p v-if="tpRosterLoading" class="empty">Loading your TrainingPeaks roster…</p>
            <p v-else-if="tpRosterError" class="action-error" role="alert">
              {{ tpRosterError }}
            </p>
            <template v-else>
              <p v-if="!isOwner" class="connect-hint">
                Choose {{ ownerLabel }} in your own TrainingPeaks roster. Syncs will use your
                account.
              </p>
              <p v-if="!tpRoster.length" class="empty">No athletes in your TrainingPeaks roster.</p>
              <TpRosterPicker v-else v-model="tpConnectId" :athletes="tpRoster" />
            </template>
            <div class="card-actions">
              <button
                type="submit"
                class="action-btn primary"
                :disabled="tpConnectSaving || tpConnectId === null"
              >
                {{ tpConnectSaving ? "Connecting…" : "Connect" }}
              </button>
              <button
                type="button"
                class="action-btn"
                :disabled="tpConnectSaving"
                @click="cancelTpConnect"
              >
                Cancel
              </button>
            </div>
          </form>
        </template>
      </div>
      <div class="integration-row">
        <div class="integration-header">
          <span class="integration-name">Polar</span>
          <span class="status-badge" :class="polarConnected ? 'connected' : 'disconnected'">
            {{ polarConnected ? "Connected" : "Not connected" }}
          </span>
          <span v-if="viewOnly && polarAvailable" class="status-badge view-only">View only</span>
        </div>

        <template v-if="polarConnected">
          <dl class="info-grid compact">
            <div class="row">
              <dt>Polar user id</dt>
              <dd>{{ athlete.polar_user_id }}</dd>
            </div>
            <div class="row">
              <dt>Recovery synced</dt>
              <dd>{{ formatTimestamp(athlete.polar_last_synced_at) }}</dd>
            </div>
          </dl>
          <div v-if="!viewOnly" class="sync-actions">
            <button
              type="button"
              class="action-btn primary"
              :disabled="syncActivitiesLoading"
              @click="syncActivities"
            >
              {{ syncActivitiesLoading ? "Syncing…" : "Sync recovery" }}
            </button>
            <button
              type="button"
              class="action-btn danger"
              :disabled="polarDisconnectSaving"
              @click="disconnectPolar"
            >
              {{ polarDisconnectSaving ? "Disconnecting…" : "Disconnect" }}
            </button>
          </div>
        </template>
        <template v-else-if="polarAvailable && !viewOnly">
          <p class="empty">
            Connect Polar Flow to sync sleep, Nightly Recharge, and daily activity.
          </p>
          <button
            type="button"
            class="action-btn primary"
            :disabled="polarConnectSaving"
            @click="connectPolar"
          >
            {{ polarConnectSaving ? "Connecting…" : "Connect Polar" }}
          </button>
        </template>
        <p v-else-if="!polarAvailable" class="empty">
          Polar AccessLink is not configured on this server.
        </p>
      </div>
      <div v-if="viewOnly" class="permission-request">
        <p class="empty">Only {{ ownerLabel }} can change these connections.</p>
        <div class="ask-action">
          <p v-if="athlete.integrations_requested_at && !askedToday" class="ask-note">
            {{ askedOnLabel }}
          </p>
          <button
            type="button"
            class="action-btn primary"
            :disabled="askingPermission || askedToday"
            @click="askPermission"
          >
            {{ askButtonLabel }}
          </button>
        </div>
      </div>
      <p v-if="integrationError" class="action-error" role="alert">{{ integrationError }}</p>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.athlete-settings {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);
}

.athlete-settings :deep(.expandable-card) {
  scroll-margin-top: var(--numbers-16);
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  margin-left: auto;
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

.action-icon {
  font-size: var(--text-size-icon-relative);
}

.action-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.action-btn:hover:not(:disabled) {
  border-color: var(--color-brand);
  background: var(--background-tertiary);
  color: var(--content-brand);
}

.action-btn.primary {
  align-self: flex-start;
  padding: var(--input-padding-y) var(--input-padding-x);
  border-color: var(--color-brand);
  border-radius: var(--radius-md);
  background: var(--background-brand);
  color: var(--content-on-brand);
}

.action-btn.primary:hover:not(:disabled) {
  border-color: var(--background-brand-hover);
  background: var(--background-brand-hover);
  color: var(--content-on-brand);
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
  max-width: 60ch;
  flex-direction: column;
  margin: 0;
}

.info-grid .row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: var(--numbers-8) 0;
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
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

.edit-form {
  display: grid;
  gap: var(--numbers-12);
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
}

.edit-form label {
  display: flex;
  flex-direction: column;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-4);
}

.edit-form :deep(input) {
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}

.integration-row {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);
}

.integration-row + .integration-row {
  padding-top: var(--numbers-16);
  border-top: var(--stroke-width-md) solid var(--border-muted);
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
  padding: var(--numbers-2) var(--numbers-8);
  border-radius: var(--radius-sm);
  font-size: var(--text-size-overline);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.status-badge.connected {
  border: var(--stroke-width-md) solid var(--border-brand-subtle);
  background: var(--background-brand-subtle);
  color: var(--content-brand);
}

.status-badge.disconnected {
  border: var(--stroke-width-md) solid var(--border-primary);
  background: var(--background-tertiary);
  color: var(--content-tertiary);
}

.sync-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: var(--numbers-8);
}

.connect-form {
  display: flex;
  max-width: 320px;
  flex-direction: column;
  gap: var(--numbers-10);
}

.connect-hint {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
}

.status-badge.view-only {
  border: var(--stroke-width-md) solid var(--border-primary);
  background: var(--background-tertiary);
  color: var(--content-tertiary);
}

.permission-request {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  padding-top: var(--numbers-16);
  border-top: var(--stroke-width-md) solid var(--border-muted);
  gap: var(--numbers-10);
}

.ask-action {
  display: flex;
  align-items: center;
  gap: var(--numbers-10);
}

.ask-note {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.connector-line {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}
</style>
