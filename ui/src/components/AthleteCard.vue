<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";
import type { Athlete, CoachTeam } from "../lib/api";
import { fmtNumber, fmtWatts } from "../lib/format";
import CopyLink from "./CopyLink.vue";
import DropdownMenu from "./DropdownMenu.vue";

const props = withDefaults(
  defineProps<{
    athlete: Athlete;
    teams: CoachTeam[];
    syncStatus?: "idle" | "syncing" | "done" | "error" | "skipped";
    syncError?: string | null;
    syncDisabled?: boolean;
    claimUrl?: string | null;
    claimPending?: boolean;
    claimBusy?: boolean;
  }>(),
  {
    syncStatus: "idle",
    syncError: null,
    syncDisabled: false,
    claimUrl: null,
    claimPending: false,
    claimBusy: false,
  }
);

const emit = defineEmits<{
  sync: [athleteId: string];
  claim: [athleteId: string];
  setTeam: [athleteId: string, teamId: string | null];
}>();

const fullName = computed(
  () =>
    [props.athlete.first_name, props.athlete.last_name].filter(Boolean).join(" ") ||
    "Unnamed athlete"
);
const initials = computed(() => {
  const first = props.athlete.first_name?.[0] ?? "";
  const last = props.athlete.last_name?.[0] ?? "";
  return (first + last).toUpperCase() || "?";
});
const team = computed(() => props.teams.find((row) => row.id === props.athlete.team_id) ?? null);
const teamInitial = computed(() => team.value?.name.trim()[0]?.toUpperCase() ?? "");
const hasTriage = computed(
  () =>
    props.athlete.last_ride_day != null ||
    props.athlete.ftp_watts != null ||
    props.athlete.ctl != null ||
    props.athlete.tsb != null
);
const status = computed<{ label: string; tone: string; title?: string } | null>(() => {
  if (props.syncStatus === "syncing") return { label: "Syncing…", tone: "syncing" };
  if (props.syncStatus === "done") return { label: "Synced", tone: "synced" };
  if (props.syncStatus === "error") {
    return { label: "Sync failed", tone: "failed", title: props.syncError ?? undefined };
  }
  if (props.syncStatus === "skipped") {
    return {
      label: "Skipped",
      tone: "muted",
      title: "No sync source or integration permission",
    };
  }
  if (props.athlete.has_owner === false) return { label: "No account", tone: "warning" };
  return null;
});
const subtitle = computed(() => {
  const count = props.athlete.workout_count;
  if (props.athlete.has_owner === false && count === 0) return "Imported, no rides yet";
  return `${count} ${count === 1 ? "workout" : "workouts"} synced`;
});
const claimLabel = computed(() =>
  props.claimPending || props.claimUrl ? "New claim link" : "Send claim link"
);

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

function fmtTsb(value: number | null | undefined): string {
  if (value == null) return "—";
  const rounded = Math.round(value * 10) / 10;
  return rounded > 0 ? `+${rounded.toFixed(1)}` : rounded.toFixed(1);
}

function tsbTone(value: number | null | undefined): "positive" | "negative" | "" {
  if (value == null) return "";
  const rounded = Math.round(value * 10) / 10;
  return rounded > 0 ? "positive" : rounded < 0 ? "negative" : "";
}
</script>

<template>
  <article class="athlete-card">
    <div class="card-head">
      <div class="avatar" aria-hidden="true">{{ initials }}</div>
      <div class="identity">
        <div class="name-row">
          <RouterLink
            class="card-link"
            :to="{ name: 'athlete', params: { athleteId: athlete.athlete_id } }"
            :aria-label="`Open ${fullName}`"
          >
            {{ fullName }}
          </RouterLink>
          <span v-if="status" class="status" :class="`status-${status.tone}`" :title="status.title">
            {{ status.label }}
          </span>
        </div>
        <span class="subtitle">{{ subtitle }}</span>
      </div>
      <DropdownMenu class="menu" align="right" :max-visible-items="12" @click.stop>
        <template #trigger="{ toggle, triggerAttrs }">
          <button
            type="button"
            class="menu-trigger"
            v-bind="triggerAttrs"
            :aria-label="`Actions for ${fullName}`"
            @click.stop="toggle"
          >
            <span aria-hidden="true">⋮</span>
          </button>
        </template>
        <template #default="{ close }">
          <RouterLink
            role="menuitem"
            class="menu-item"
            :to="{
              name: 'athlete',
              params: { athleteId: athlete.athlete_id },
              query: { section: 'settings' },
            }"
            @click.stop="close()"
          >
            <i class="fa-solid fa-gear menu-icon" aria-hidden="true" />
            Athlete settings
          </RouterLink>
          <button
            v-if="athlete.can_sync === true"
            type="button"
            role="menuitem"
            class="menu-item"
            :disabled="syncStatus === 'syncing' || syncDisabled"
            @click.stop="
              close();
              emit('sync', athlete.athlete_id);
            "
          >
            <i class="fa-solid fa-rotate menu-icon" aria-hidden="true" />
            Sync athlete
          </button>
          <button
            v-if="athlete.has_owner === false"
            type="button"
            role="menuitem"
            class="menu-item menu-accent"
            :disabled="claimBusy"
            @click.stop="
              close();
              emit('claim', athlete.athlete_id);
            "
          >
            <i class="fa-solid fa-link menu-icon" aria-hidden="true" />
            {{ claimLabel }}
          </button>
          <div class="menu-separator" role="separator" />
          <div class="menu-heading">Team</div>
          <button
            v-for="row in teams"
            :key="row.id"
            type="button"
            role="menuitem"
            class="menu-item"
            @click.stop="
              close();
              emit('setTeam', athlete.athlete_id, row.id);
            "
          >
            <span class="team-dot" :style="{ backgroundColor: row.color }" aria-hidden="true" />
            <span>{{ row.name }}</span>
            <span v-if="athlete.team_id === row.id" class="menu-check" aria-hidden="true">✓</span>
            <span v-if="athlete.team_id === row.id" class="sr-only"> (current)</span>
          </button>
          <button
            type="button"
            role="menuitem"
            class="menu-item"
            @click.stop="
              close();
              emit('setTeam', athlete.athlete_id, null);
            "
          >
            <span class="team-dot team-dot-empty" aria-hidden="true" />
            <span>Unassigned</span>
            <span v-if="athlete.team_id == null" class="menu-check" aria-hidden="true">✓</span>
            <span v-if="athlete.team_id == null" class="sr-only"> (current)</span>
          </button>
        </template>
      </DropdownMenu>
    </div>

    <div class="card-rows">
      <div class="kv-row">
        <span class="kv-label">
          <i class="fa-solid fa-calendar-days kv-icon" aria-hidden="true" />
          Last ride
        </span>
        <span class="kv-value">{{ fmtLastRide(athlete.last_ride_day) }}</span>
      </div>
      <div class="kv-row">
        <span class="kv-label">
          <i class="fa-solid fa-user-group kv-icon" aria-hidden="true" />
          Team
        </span>
        <span v-if="team" class="kv-value">
          <span class="team-initial" :style="{ backgroundColor: team.color }" aria-hidden="true">
            {{ teamInitial }}
          </span>
          <span>{{ team.name }}</span>
        </span>
        <span v-else class="kv-value kv-muted">Unassigned</span>
      </div>
    </div>

    <div class="card-footer">
      <template v-if="hasTriage">
        <span class="branch" aria-hidden="true">↳</span>
        <span class="metric-chip" title="FTP">
          <i class="fa-solid fa-bolt metric-icon metric-ftp" aria-hidden="true" />
          <span class="metric-label">FTP</span>
          <span>{{ fmtWatts(athlete.ftp_watts) }}</span>
        </span>
        <span class="metric-chip" title="Fitness (CTL)">
          <i class="fa-solid fa-wave-square metric-icon metric-ctl" aria-hidden="true" />
          <span class="metric-label">CTL</span>
          <span>{{ fmtNumber(athlete.ctl, 1) }}</span>
        </span>
        <span class="metric-chip" title="Form (TSB)">
          <span class="metric-label">Form</span>
          <span :class="tsbTone(athlete.tsb)">{{ fmtTsb(athlete.tsb) }}</span>
        </span>
      </template>
      <span v-else class="empty-triage">No rides synced yet</span>
    </div>

    <div v-if="claimUrl" class="claim-bar" @click.stop>
      <CopyLink :url="claimUrl" />
    </div>
  </article>
</template>

<style scoped>
.athlete-card {
  position: relative;
  display: flex;
  min-width: 0;
  flex-direction: column;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-card);
  box-shadow: var(--shadow-card);
  transition:
    border-color 0.14s ease,
    box-shadow 0.14s ease;

  &:hover,
  &:focus-within {
    border-color: var(--border-brand);
    box-shadow: var(--shadow-popover);
  }

  .card-head {
    display: flex;
    align-items: center;
    padding: var(--numbers-10) var(--numbers-12);
    gap: var(--numbers-8);
  }

  .avatar {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    flex-shrink: 0;
    align-items: center;
    justify-content: center;
    border: var(--stroke-width-md) solid var(--border-brand-subtle);
    border-radius: 50%;
    background: var(--background-brand-subtle);
    color: var(--content-brand);
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-bold);
  }

  .identity {
    display: flex;
    min-width: 0;
    flex: 1;
    flex-direction: column;
  }

  .name-row {
    display: flex;
    min-width: 0;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--numbers-4);
  }

  .card-link {
    overflow: hidden;
    min-width: 0;
    max-width: 100%;
    flex: 1 0 auto;
    color: var(--content-primary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
    text-overflow: ellipsis;
    white-space: nowrap;

    &::after {
      position: absolute;
      z-index: 1;
      content: "";
      inset: 0;
    }

    &:hover {
      text-decoration: none;
    }
  }

  .status {
    display: inline-flex;
    flex-shrink: 0;
    align-items: center;
    padding: var(--numbers-1) var(--numbers-6);
    border-radius: var(--numbers-16);
    background: var(--background-tertiary);
    color: var(--content-tertiary);
    font-size: var(--text-size-micro);
    font-weight: var(--font-weight-medium);
    white-space: nowrap;
  }

  .status-syncing {
    background: var(--background-brand-subtle);
    color: var(--content-brand);
  }

  .status-synced {
    background: var(--background-tertiary);
    color: var(--content-positive);
  }

  .status-failed {
    background: var(--background-error-subtle);
    color: var(--content-negative);
  }

  .status-warning {
    background: var(--background-brand-subtle);
    color: var(--content-amber);
  }

  .subtitle {
    overflow: hidden;
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .menu {
    position: relative;
    z-index: 2;
    flex-shrink: 0;

    :deep(.dropdown-panel) {
      min-width: calc(var(--numbers-16) * 14);
    }
  }

  .menu-trigger {
    display: inline-flex;
    width: var(--numbers-28);
    height: var(--numbers-28);
    align-items: center;
    justify-content: center;
    padding: 0;
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-tertiary);
    font-size: var(--text-size-workout-title);
    line-height: var(--line-height-none);
  }

  .menu-trigger:hover,
  .menu-trigger[aria-expanded="true"] {
    background: var(--background-hover);
    color: var(--content-primary);
  }

  .menu-item {
    display: flex;
    width: 100%;
    align-items: center;
    padding: var(--numbers-8) var(--numbers-10);
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-secondary);
    cursor: pointer;
    font-size: var(--text-size-supporting);
    gap: var(--numbers-8);
    text-align: left;
    text-decoration: none;
  }

  .menu-item:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .menu-item:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--content-primary);
    text-decoration: none;
  }

  .menu-accent,
  .menu-check {
    color: var(--content-brand);
  }

  .menu-check {
    margin-left: auto;
  }

  .menu-separator {
    height: var(--stroke-width-md);
    margin: var(--numbers-4);
    background: var(--border-primary);
  }

  .menu-icon,
  .kv-icon,
  .metric-icon {
    width: var(--numbers-12);
    flex-shrink: 0;
    color: var(--content-muted);
    font-size: var(--text-size-micro);
    text-align: center;
  }

  .menu-heading {
    padding: var(--numbers-4) var(--numbers-10) var(--numbers-2);
    color: var(--content-muted);
    font-size: var(--text-size-micro);
    font-weight: var(--font-weight-semibold);
    letter-spacing: var(--tracking-overline);
    text-transform: uppercase;
  }

  .team-dot {
    width: var(--numbers-10);
    height: var(--numbers-10);
    flex-shrink: 0;
    border-radius: 50%;
  }

  .team-dot-empty {
    background: var(--content-muted);
  }

  .card-rows {
    display: flex;
    flex-direction: column;
    padding: var(--numbers-10) var(--numbers-12);
    border-top: var(--stroke-width-md) solid var(--border-primary);
    gap: var(--numbers-6);
  }

  .kv-row,
  .kv-value {
    display: flex;
    align-items: center;
  }

  .kv-row {
    justify-content: space-between;
    font-size: var(--text-size-supporting);
    gap: var(--numbers-6);
  }

  .kv-label {
    display: inline-flex;
    align-items: center;
    gap: var(--numbers-4);
  }

  .kv-label,
  .kv-muted,
  .empty-triage {
    color: var(--content-muted);
  }

  .kv-value {
    min-width: 0;
    color: var(--content-primary);
    font-variant-numeric: tabular-nums;
    font-weight: var(--font-weight-medium);
    gap: var(--numbers-6);
    text-align: right;
  }

  .kv-value.kv-muted {
    color: var(--content-muted);
    font-weight: var(--font-weight-normal);
  }

  .team-initial {
    display: inline-flex;
    width: var(--numbers-16);
    height: var(--numbers-16);
    flex-shrink: 0;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    color: var(--content-inverse);
    font-size: var(--text-size-micro);
    font-weight: var(--font-weight-bold);
  }

  .card-footer {
    display: flex;
    min-height: var(--numbers-40);
    flex-wrap: wrap;
    align-items: center;
    padding: var(--numbers-10) var(--numbers-12);
    border-top: var(--stroke-width-md) solid var(--border-primary);
    gap: var(--numbers-2);
  }

  .branch {
    flex-shrink: 0;
    margin-right: 0;
    color: var(--content-muted);
  }

  .metric-chip {
    display: inline-flex;
    flex-shrink: 0;
    align-items: center;
    padding: var(--numbers-2);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    font-family: var(--font-family-mono);
    font-size: var(--text-size-micro);
    font-variant-numeric: tabular-nums;
    gap: var(--numbers-2);
    white-space: nowrap;
  }

  .metric-ftp {
    color: var(--content-brand);
  }

  .metric-ctl {
    color: var(--data-sky);
  }

  .metric-label {
    color: var(--content-tertiary);
    font-family: var(--font-family-base);
    font-size: var(--text-size-micro);
  }

  .positive {
    color: var(--content-positive);
    font-weight: var(--font-weight-semibold);
  }

  .negative {
    color: var(--content-negative);
    font-weight: var(--font-weight-semibold);
  }

  .empty-triage {
    font-size: var(--text-size-caption);
  }

  .claim-bar {
    position: relative;
    z-index: 2;
    padding: var(--numbers-10) var(--numbers-12);
    border-radius: 0 0 var(--radius-lg) var(--radius-lg);
    border-top: var(--stroke-width-md) dashed var(--border-brand-subtle);
    background: var(--background-brand-subtle);

    :deep(.copy-link) {
      padding: 0;
      border: 0;
      background: transparent;
    }
  }
}
</style>
