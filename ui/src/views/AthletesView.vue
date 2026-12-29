<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import {
  api,
  type Athlete,
  type CoachTeam,
  type CoachTpAthlete,
  type InvitationSummary,
  type ReceivedInvitation,
} from "../lib/api";
import { currentUser } from "../lib/auth";
import { invitationStatus } from "../lib/invitations";
import { readThemeToken } from "../lib/theme";
import { clearCrumb } from "../composables/useBreadcrumb";
import AthleteCard from "../components/AthleteCard.vue";
import CoachInviteCard from "../components/CoachInviteCard.vue";
import CopyLink from "../components/CopyLink.vue";
import MenuSelect, { type MenuSelectOption } from "../components/MenuSelect.vue";
import WelcomeInviteAthletesStep from "../components/WelcomeInviteAthletesStep.vue";
import { withBusyAction } from "./useCoaching";
import { useRosterInvites } from "./useRosterInvites";
import { type RosterSortBy, useRosterPreferences } from "./useRosterPreferences";
import { useRosterSync } from "./useRosterSync";

const SORT_OPTIONS: MenuSelectOption[] = [
  { value: "name", label: "Name" },
  { value: "lastRide", label: "Last ride" },
  { value: "form", label: "Form (TSB)" },
  { value: "fitness", label: "Fitness (CTL)" },
  { value: "ftp", label: "FTP" },
];

const TEAM_COLORS = [
  { key: "--team-color-orange", label: "Orange", value: readThemeToken("--team-color-orange") },
  { key: "--team-color-sky", label: "Sky", value: readThemeToken("--team-color-sky") },
  {
    key: "--team-color-emerald",
    label: "Emerald",
    value: readThemeToken("--team-color-emerald"),
  },
  { key: "--team-color-violet", label: "Violet", value: readThemeToken("--team-color-violet") },
  { key: "--team-color-pink", label: "Pink", value: readThemeToken("--team-color-pink") },
];
const DEFAULT_TEAM_COLOR = TEAM_COLORS[0]?.value ?? "";

interface RosterGroup {
  key: string;
  name: string;
  color: string;
  items: Athlete[];
}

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
const {
  statuses: syncStatuses,
  errors: syncErrors,
  running: syncRunning,
  bannerVisible: syncBannerVisible,
  total: syncTotal,
  synced: syncSynced,
  failed: syncFailed,
  skipped: syncSkipped,
  finished: syncFinished,
  progress: syncProgress,
  syncAll: syncAllAthletes,
  syncAthlete: syncOneAthlete,
  dismiss: dismissSync,
} = useRosterSync(refreshAthletes);
const { groupBy, sortBy, direction } = useRosterPreferences();

const athletes = ref<Athlete[]>([]);
const teams = ref<CoachTeam[]>([]);
const invitations = ref<InvitationSummary[]>([]);
const received = ref<ReceivedInvitation[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const inviteOpen = ref(false);
const actionError = ref<string | null>(null);
const busyId = ref<string | null>(null);
const claimLinkBusyId = ref<string | null>(null);
const assignmentBusyId = ref<string | null>(null);
const claimLinks = ref<Record<string, string>>({});
const replacedLinks = ref<Record<string, string>>({});
const roster = ref<CoachTpAthlete[]>([]);
const rosterLoading = ref(false);
const rosterError = ref<string | null>(null);
const rosterConnected = ref(false);
const teamsOpen = ref(false);
const teamBusy = ref(false);
const newTeamName = ref("");
const newTeamColor = ref(DEFAULT_TEAM_COLOR);
const editingTeamId = ref<string | null>(null);
const editingTeamName = ref("");
const editingTeamColor = ref(DEFAULT_TEAM_COLOR);
const collapsedGroups = ref<Set<string>>(new Set());

const waitingInvites = computed(() =>
  invitations.value.filter(
    (invite) => invite.kind === "coach_invites_athlete" && !invite.accepted_at
  )
);
const coachRequests = computed(() =>
  received.value.filter((invite) => invite.kind === "athlete_invites_coach")
);
const hasSyncable = computed(() => athletes.value.some((athlete) => athlete.can_sync === true));
const syncButtonTitle = computed(() => {
  if (syncRunning.value) return "Sync in progress";
  return hasSyncable.value
    ? "Sync every athlete with an integration and permission"
    : "No athlete has both a sync source and integration permission";
});
const syncNoun = computed(() => (syncTotal.value === 1 ? "athlete" : "athletes"));
const syncedNoun = computed(() => (syncSynced.value === 1 ? "athlete" : "athletes"));
const firstSyncError = computed(() => Object.values(syncErrors.value)[0] ?? null);
const syncBannerText = computed(() =>
  syncRunning.value
    ? `Syncing ${syncFinished.value} of ${syncTotal.value} ${syncNoun.value}…`
    : `Synced ${syncSynced.value} ${syncedNoun.value} · Failed ${syncFailed.value} · Skipped ${syncSkipped.value}`
);
const sortedAthletes = computed(() => [...athletes.value].sort(compareAthletes));
const rosterGroups = computed<RosterGroup[]>(() => {
  if (groupBy.value === "none") {
    return [{ key: "all", name: "", color: "", items: sortedAthletes.value }];
  }
  const byTeam = new Map(teams.value.map((team) => [team.id, [] as Athlete[]]));
  const unassigned: Athlete[] = [];
  for (const athlete of sortedAthletes.value) {
    const items = athlete.team_id ? byTeam.get(athlete.team_id) : undefined;
    if (items) items.push(athlete);
    else unassigned.push(athlete);
  }
  return [
    ...teams.value
      .map((team) => ({
        key: team.id,
        name: team.name,
        color: team.color,
        items: byTeam.get(team.id) ?? [],
      }))
      .filter((group) => group.items.length > 0),
    ...(unassigned.length
      ? [{ key: "unassigned", name: "Unassigned", color: "", items: unassigned }]
      : []),
  ];
});

function fullName(athlete: Athlete): string {
  return [athlete.first_name, athlete.last_name].filter(Boolean).join(" ") || "Unnamed athlete";
}

function compareAthletes(left: Athlete, right: Athlete): number {
  const sign = direction.value === "asc" ? 1 : -1;
  const value = (athlete: Athlete): string | number | null => {
    if (sortBy.value === "name") return fullName(athlete);
    if (sortBy.value === "lastRide") return athlete.last_ride_day ?? null;
    if (sortBy.value === "form") return athlete.tsb ?? null;
    if (sortBy.value === "fitness") return athlete.ctl ?? null;
    return athlete.ftp_watts ?? null;
  };
  const a = value(left);
  const b = value(right);
  if (a == null && b == null) return fullName(left).localeCompare(fullName(right));
  if (a == null) return 1;
  if (b == null) return -1;
  const compared =
    typeof a === "string" && typeof b === "string" ? a.localeCompare(b) : Number(a) - Number(b);
  return compared * sign || fullName(left).localeCompare(fullName(right));
}

function selectSort(value: string) {
  if (value === sortBy.value) return;
  sortBy.value = value as RosterSortBy;
  direction.value = sortBy.value === "name" ? "asc" : "desc";
}

function teamCount(teamId: string): number {
  return athletes.value.filter((athlete) => athlete.team_id === teamId).length;
}

function isCollapsed(key: string): boolean {
  return collapsedGroups.value.has(key);
}

function toggleGroup(key: string) {
  const next = new Set(collapsedGroups.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  collapsedGroups.value = next;
}

async function refreshAthletes() {
  athletes.value = await api.athletes();
}

async function reloadTeams() {
  teams.value = await api.listTeams();
}

async function runTeamAction(action: () => Promise<void>) {
  if (teamBusy.value) return;
  teamBusy.value = true;
  actionError.value = null;
  try {
    await action();
  } catch (e) {
    actionError.value = (e as Error).message;
  } finally {
    teamBusy.value = false;
  }
}

function createTeam() {
  if (!newTeamName.value.trim()) return;
  void runTeamAction(async () => {
    await api.createTeam({ name: newTeamName.value, color: newTeamColor.value });
    newTeamName.value = "";
    await reloadTeams();
  });
}

function startRename(team: CoachTeam) {
  editingTeamId.value = team.id;
  editingTeamName.value = team.name;
  editingTeamColor.value = team.color;
}

function saveTeam(team: CoachTeam) {
  if (!editingTeamName.value.trim()) return;
  void runTeamAction(async () => {
    await api.updateTeam(team.id, {
      name: editingTeamName.value,
      color: editingTeamColor.value,
    });
    editingTeamId.value = null;
    await reloadTeams();
  });
}

function removeTeam(team: CoachTeam) {
  void runTeamAction(async () => {
    await api.deleteTeam(team.id);
    athletes.value = athletes.value.map((athlete) =>
      athlete.team_id === team.id ? { ...athlete, team_id: null } : athlete
    );
    if (editingTeamId.value === team.id) editingTeamId.value = null;
    await reloadTeams();
  });
}

async function assignTeam(athleteId: string, teamId: string | null) {
  await withBusyAction(assignmentBusyId, athleteId, actionError, async () => {
    const updated = await api.setAthleteTeam(athleteId, teamId);
    athletes.value = athletes.value.map((athlete) =>
      athlete.athlete_id === athleteId ? { ...athlete, team_id: updated.team_id } : athlete
    );
  });
}

async function syncAll() {
  actionError.value = null;
  try {
    await syncAllAthletes(athletes.value);
  } catch (e) {
    actionError.value = (e as Error).message;
  }
}

async function syncOne(athlete: Athlete) {
  actionError.value = null;
  try {
    await syncOneAthlete(athlete);
  } catch (e) {
    actionError.value = (e as Error).message;
  }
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

function pendingClaimFor(athlete: Athlete): InvitationSummary | undefined {
  const now = Date.now();
  return invitations.value.find(
    (invite) =>
      invite.kind === "coach_invites_athlete" &&
      invite.athlete_id === athlete.athlete_id &&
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

async function refreshClaimLink(athlete: Athlete, invite: InvitationSummary) {
  await withBusyAction(claimLinkBusyId, athlete.athlete_id, actionError, async () => {
    const created = await api.replaceInvitationLink(invite.id);
    claimLinks.value = { ...claimLinks.value, [athlete.athlete_id]: created.accept_url };
    invitations.value = invitations.value.map((row) =>
      row.id === invite.id ? { ...row, expires_at: created.expires_at } : row
    );
  });
}

async function sendClaimLink(athlete: Athlete) {
  await withBusyAction(claimLinkBusyId, athlete.athlete_id, actionError, async () => {
    const created = await api.createInvitation({
      kind: "coach_invites_athlete",
      athlete_id: athlete.athlete_id,
    });
    claimLinks.value = { ...claimLinks.value, [athlete.athlete_id]: created.accept_url };
    invitations.value = await api.listInvitations();
  });
}

async function openClaimLink(athlete: Athlete) {
  const pending = pendingClaimFor(athlete);
  if (pending) await refreshClaimLink(athlete, pending);
  else await sendClaimLink(athlete);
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

onMounted(async () => {
  clearCrumb();
  try {
    const [athleteRows, teamRows, sent, inbox] = await Promise.all([
      api.athletes(),
      api.listTeams(),
      api.listInvitations(),
      api.listReceivedInvitations(),
    ]);
    athletes.value = athleteRows;
    teams.value = teamRows;
    invitations.value = sent;
    received.value = inbox;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
});
</script>

<template>
  <div class="container athletes-home">
    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error" role="alert">{{ error }}</p>

    <template v-else>
      <section class="roster-section">
        <header class="page-header">
          <div class="title-wrap">
            <h1>Your athletes</h1>
            <span class="count-pill" aria-label="Athlete count">{{ athletes.length }}</span>
          </div>
          <div class="header-actions">
            <button
              type="button"
              class="btn-ghost sync-all"
              :disabled="syncRunning || !hasSyncable"
              :title="syncButtonTitle"
              @click="syncAll"
            >
              <i
                class="fa-solid fa-rotate"
                :class="{ 'fa-spin': syncRunning }"
                aria-hidden="true"
              />
              {{ syncRunning ? `Syncing ${syncFinished}/${syncTotal}…` : "Sync all" }}
            </button>
            <button
              type="button"
              class="btn-brand"
              :aria-expanded="inviteOpen"
              @click="toggleInvite"
            >
              Invite athlete
            </button>
          </div>
        </header>

        <div v-if="syncBannerVisible" class="sync-banner" role="status" aria-live="polite">
          <span>{{ syncBannerText }}</span>
          <span v-if="!syncRunning && firstSyncError" class="sync-error-detail">
            {{ firstSyncError }}
          </span>
          <div
            class="sync-progress"
            role="progressbar"
            aria-label="Roster sync progress"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuenow="syncProgress"
          >
            <span class="sync-progress-fill" :style="{ width: `${syncProgress}%` }" />
          </div>
          <button
            v-if="!syncRunning"
            type="button"
            class="btn-ghost btn-small"
            @click="dismissSync"
          >
            Dismiss
          </button>
        </div>

        <div class="toolbar">
          <div class="toolbar-group">
            <span class="control-label">Group by</span>
            <div class="segmented" role="group" aria-label="Group athletes">
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: groupBy === 'team' }"
                :aria-pressed="groupBy === 'team'"
                @click="groupBy = 'team'"
              >
                Team
              </button>
              <button
                type="button"
                class="segmented-btn"
                :class="{ active: groupBy === 'none' }"
                :aria-pressed="groupBy === 'none'"
                @click="groupBy = 'none'"
              >
                None
              </button>
            </div>
          </div>
          <div class="toolbar-group">
            <MenuSelect
              :model-value="sortBy"
              :options="SORT_OPTIONS"
              label="Sort"
              align="left"
              @update:model-value="selectSort"
            />
            <button
              type="button"
              class="direction-button"
              title="Toggle sort direction"
              :aria-label="direction === 'asc' ? 'Sort descending' : 'Sort ascending'"
              @click="direction = direction === 'asc' ? 'desc' : 'asc'"
            >
              {{ direction === "asc" ? "↑" : "↓" }}
            </button>
          </div>
          <button
            type="button"
            class="btn-ghost btn-small manage-teams"
            :aria-expanded="teamsOpen"
            @click="teamsOpen = !teamsOpen"
          >
            <i class="fa-solid fa-user-group" aria-hidden="true" />
            Manage teams
          </button>
        </div>

        <Transition name="roster-expand">
          <div v-if="teamsOpen" class="expand-shell">
            <div class="expand-inner">
              <div class="teams-panel">
                <div class="teams-panel-head">
                  <strong>Teams</strong>
                  <span class="text-muted">Assign riders from any card's ⋮ menu</span>
                </div>
                <form class="team-create" @submit.prevent="createTeam">
                  <input
                    v-model="newTeamName"
                    class="team-input"
                    type="text"
                    maxlength="80"
                    placeholder="New team name…"
                    aria-label="New team name"
                  />
                  <div class="color-picker" role="group" aria-label="New team color">
                    <button
                      v-for="color in TEAM_COLORS"
                      :key="color.key"
                      type="button"
                      class="color-swatch"
                      :class="{ active: newTeamColor === color.value }"
                      :style="{ backgroundColor: color.value }"
                      :aria-label="`Use ${color.label}`"
                      :title="color.label"
                      :aria-pressed="newTeamColor === color.value"
                      @click="newTeamColor = color.value"
                    />
                  </div>
                  <button
                    type="submit"
                    class="btn-brand btn-small"
                    :disabled="teamBusy || !newTeamName.trim()"
                  >
                    Add team
                  </button>
                </form>
                <p v-if="teams.length === 0" class="text-muted">No teams yet.</p>
                <ul v-else class="team-manage-list">
                  <li v-for="team in teams" :key="team.id" class="team-manage-row">
                    <template v-if="editingTeamId === team.id">
                      <input
                        v-model="editingTeamName"
                        class="team-input"
                        type="text"
                        maxlength="80"
                        :aria-label="`Rename ${team.name}`"
                        @keydown.enter.prevent="saveTeam(team)"
                        @keydown.escape="editingTeamId = null"
                      />
                      <div class="color-picker" role="group" :aria-label="`Color for ${team.name}`">
                        <button
                          v-for="color in TEAM_COLORS"
                          :key="color.key"
                          type="button"
                          class="color-swatch"
                          :class="{ active: editingTeamColor === color.value }"
                          :style="{ backgroundColor: color.value }"
                          :aria-label="`Use ${color.label} for ${team.name}`"
                          :title="color.label"
                          :aria-pressed="editingTeamColor === color.value"
                          @click="editingTeamColor = color.value"
                        />
                      </div>
                      <button
                        type="button"
                        class="btn-brand btn-small"
                        :disabled="teamBusy || !editingTeamName.trim()"
                        @click="saveTeam(team)"
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        class="btn-ghost btn-small"
                        @click="editingTeamId = null"
                      >
                        Cancel
                      </button>
                    </template>
                    <template v-else>
                      <span
                        class="team-dot"
                        :style="{ backgroundColor: team.color }"
                        aria-hidden="true"
                      />
                      <span class="team-name">{{ team.name }}</span>
                      <span class="count-pill">{{ teamCount(team.id) }}</span>
                      <button type="button" class="btn-ghost btn-small" @click="startRename(team)">
                        Rename
                      </button>
                      <button
                        type="button"
                        class="btn-ghost btn-small delete-team"
                        :disabled="teamBusy"
                        @click="removeTeam(team)"
                      >
                        Delete
                      </button>
                    </template>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </Transition>

        <p v-if="actionError" class="error" role="alert">{{ actionError }}</p>
        <p v-if="athletes.length === 0" class="text-muted">No athletes yet.</p>
        <Transition v-else name="roster-switch" mode="out-in">
          <div :key="groupBy" class="groups">
            <section v-for="group in rosterGroups" :key="group.key" class="team-group">
              <div v-if="groupBy === 'team'" class="group-header">
                <button
                  type="button"
                  class="group-toggle"
                  :aria-expanded="!isCollapsed(group.key)"
                  @click="toggleGroup(group.key)"
                >
                  <i
                    class="fa-solid fa-chevron-down group-chevron"
                    :class="{ collapsed: isCollapsed(group.key) }"
                    aria-hidden="true"
                  />
                  <span
                    v-if="group.color"
                    class="team-dot"
                    :style="{ backgroundColor: group.color }"
                    aria-hidden="true"
                  />
                  <span>{{ group.name }}</span>
                  <span class="count-pill">{{ group.items.length }}</span>
                </button>
              </div>
              <Transition name="roster-expand">
                <div v-show="groupBy === 'none' || !isCollapsed(group.key)" class="expand-shell">
                  <div class="expand-inner">
                    <div class="card-grid">
                      <AthleteCard
                        v-for="athlete in group.items"
                        :key="athlete.athlete_id"
                        :athlete="athlete"
                        :teams="teams"
                        :sync-status="syncStatuses[athlete.athlete_id] || 'idle'"
                        :sync-error="syncErrors[athlete.athlete_id]"
                        :sync-disabled="syncRunning"
                        :claim-url="claimLinks[athlete.athlete_id]"
                        :claim-pending="Boolean(pendingClaimFor(athlete))"
                        :claim-busy="claimLinkBusyId === athlete.athlete_id"
                        @sync="syncOne(athlete)"
                        @claim="openClaimLink(athlete)"
                        @set-team="assignTeam"
                      />
                    </div>
                  </div>
                </div>
              </Transition>
            </section>
          </div>
        </Transition>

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

      <section class="roster-section">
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
      </section>

      <section v-if="coachRequests.length" class="roster-section">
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
  max-width: none;
  flex-direction: column;
  gap: var(--numbers-24);

  h2,
  h3,
  p {
    margin: 0;
  }

  h2 {
    font-size: var(--text-size-section-title);
  }

  h3 {
    font-size: var(--text-size-workout-title);
  }

  .roster-section {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .page-header,
  .title-wrap,
  .header-actions,
  .toolbar,
  .toolbar-group,
  .teams-panel-head,
  .team-create,
  .team-manage-row,
  .row-actions {
    display: flex;
    align-items: center;
  }

  .page-header,
  .toolbar,
  .teams-panel-head {
    flex-wrap: wrap;
    justify-content: space-between;
    gap: var(--numbers-12);
  }

  .page-header h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .title-wrap,
  .header-actions,
  .toolbar-group,
  .team-create,
  .team-manage-row,
  .row-actions {
    flex-wrap: wrap;
    gap: var(--numbers-8);
  }

  .count-pill {
    display: inline-flex;
    align-items: center;
    padding: var(--numbers-2) var(--numbers-8);
    border-radius: var(--numbers-16);
    background: var(--background-tertiary);
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    font-variant-numeric: tabular-nums;
    font-weight: var(--font-weight-semibold);
  }

  .sync-all {
    display: inline-flex;
    align-items: center;
    gap: var(--numbers-6);
  }

  .sync-banner {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    padding: var(--numbers-10) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-brand-subtle);
    border-radius: var(--radius-md);
    background: var(--background-brand-subtle);
    font-size: var(--text-size-supporting);
    gap: var(--numbers-12);
  }

  .sync-error-detail {
    flex-basis: 100%;
    color: var(--content-negative);
    font-size: var(--text-size-caption);
  }

  .sync-progress {
    overflow: hidden;
    width: calc(var(--numbers-16) * 10);
    height: var(--numbers-6);
    border-radius: var(--numbers-6);
    background: var(--background-tertiary);
  }

  .sync-progress-fill {
    display: block;
    height: 100%;
    background: var(--color-brand);
    transition: width 0.2s ease;
  }

  .toolbar,
  .teams-panel,
  .invite-panel,
  .invite-created {
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);
  }

  .toolbar {
    justify-content: flex-start;
  }

  .manage-teams {
    margin-left: auto;
  }

  .control-label {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-medium);
  }

  .direction-button {
    width: var(--numbers-28);
    height: var(--numbers-28);
    padding: 0;
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
  }

  .direction-button:hover {
    background: var(--background-hover);
  }

  .btn-small {
    display: inline-flex;
    align-items: center;
    padding: var(--numbers-4) var(--numbers-8);
    font-size: var(--text-size-caption);
    gap: var(--numbers-4);
  }

  .teams-panel {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .teams-panel-head {
    font-size: var(--text-size-caption);
  }

  .team-input {
    width: calc(var(--numbers-16) * 12);
    max-width: 100%;
    padding: var(--numbers-4) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
    font-size: var(--text-size-caption);
  }

  .color-picker {
    display: inline-flex;
    align-items: center;
    gap: var(--numbers-4);
  }

  .color-swatch {
    width: var(--numbers-20);
    height: var(--numbers-20);
    padding: 0;
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: 50%;
  }

  .color-swatch.active {
    outline: var(--stroke-width-lg) solid var(--border-focus);
    outline-offset: var(--numbers-2);
  }

  .team-manage-list,
  .waiting-list,
  .request-list {
    display: flex;
    flex-direction: column;
    padding: 0;
    margin: 0;
    gap: var(--numbers-8);
    list-style: none;
  }

  .team-manage-row {
    padding: var(--numbers-6) 0;
    border-top: var(--stroke-width-md) solid var(--border-primary);
  }

  .team-dot {
    width: var(--numbers-10);
    height: var(--numbers-10);
    flex-shrink: 0;
    border-radius: 50%;
  }

  .team-name {
    font-weight: var(--font-weight-medium);
  }

  .delete-team {
    color: var(--content-negative);
  }

  .groups {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-20);
  }

  .team-group {
    min-width: 0;
  }

  .group-header {
    margin-bottom: var(--numbers-10);
  }

  .group-toggle {
    display: inline-flex;
    align-items: center;
    padding: var(--numbers-2) var(--numbers-4);
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-primary);
    font-weight: var(--font-weight-semibold);
    gap: var(--numbers-8);
  }

  .group-toggle:hover {
    background: var(--background-hover);
  }

  .group-chevron {
    color: var(--content-tertiary);
    font-size: var(--text-size-tiny);
    transition: transform var(--workspace-collapse-duration) var(--workspace-collapse-easing);
  }

  .group-chevron.collapsed {
    transform: rotate(-90deg);
  }

  .expand-shell {
    display: grid;
    grid-template-rows: 1fr;
  }

  .expand-inner {
    min-height: 0;
  }

  .roster-expand-enter-active,
  .roster-expand-leave-active {
    overflow: hidden;
    transition:
      grid-template-rows var(--workspace-collapse-duration) var(--workspace-collapse-easing),
      opacity var(--workspace-collapse-duration) var(--workspace-collapse-easing);
  }

  .roster-expand-enter-active .expand-inner,
  .roster-expand-leave-active .expand-inner {
    overflow: hidden;
  }

  .roster-expand-enter-from,
  .roster-expand-leave-to {
    grid-template-rows: 0fr;
    opacity: 0;
  }

  .roster-expand-enter-to,
  .roster-expand-leave-from {
    grid-template-rows: 1fr;
    opacity: 1;
  }

  .roster-switch-enter-active,
  .roster-switch-leave-active {
    transition:
      opacity 0.16s ease,
      transform 0.16s ease;
  }

  .roster-switch-enter-from {
    opacity: 0;
    transform: translateY(var(--numbers-4));
  }

  .roster-switch-leave-to {
    opacity: 0;
    transform: translateY(calc(var(--numbers-4) * -1));
  }

  @media (prefers-reduced-motion: reduce) {
    .group-chevron,
    .roster-expand-enter-active,
    .roster-expand-leave-active,
    .roster-switch-enter-active,
    .roster-switch-leave-active {
      transition: none;
    }
  }

  .card-grid {
    display: grid;
    gap: var(--numbers-12);
    grid-template-columns: repeat(auto-fill, minmax(calc(var(--numbers-16) * 17), 1fr));
  }

  .invite-panel,
  .invite-created {
    background: var(--background-tertiary);
  }

  .invite-created {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-10);

    p {
      color: var(--content-secondary);
      font-size: var(--text-size-supporting);
    }

    .label {
      color: var(--content-tertiary);
      font-weight: var(--font-weight-semibold);
    }
  }

  .waiting-row,
  .request-card {
    padding: var(--numbers-12) var(--numbers-16);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-card);
  }

  .waiting-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--numbers-12);
  }

  .waiting-main {
    display: flex;
    min-width: 0;
    flex: 1;
    flex-direction: column;
  }

  .name {
    font-weight: var(--font-weight-semibold);
    overflow-wrap: anywhere;
  }

  .sub {
    font-size: var(--text-size-control);
    overflow-wrap: anywhere;
  }

  .error {
    color: var(--content-negative);
  }

  @media (width <= 640px) {
    .manage-teams {
      margin-left: 0;
    }

    .card-grid {
      grid-template-columns: minmax(0, 1fr);
    }

    .row-actions {
      width: 100%;
      justify-content: flex-end;
    }
  }
}
</style>
