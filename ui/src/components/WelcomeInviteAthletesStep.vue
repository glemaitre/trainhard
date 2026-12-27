<script setup lang="ts">
import { computed } from "vue";
import type { CoachTpAthlete, InvitationCreated, InvitationSummary } from "../lib/api";
import CopyLink from "./CopyLink.vue";
import InvitationForm from "./InvitationForm.vue";

const props = defineProps<{
  roster: CoachTpAthlete[];
  rosterLoading?: boolean;
  rosterError?: string | null;
  sentInvites: InvitationSummary[];
  invitedTpIds?: number[];
  links?: Array<InvitationCreated & { recipient?: string | null }>;
  submitting?: boolean;
  error?: string | null;
  rosterInviteError?: string | null;
}>();

const emit = defineEmits<{
  submit: [{ email: string; canManageIntegrations: boolean }];
  invite: [entry: CoachTpAthlete];
  skip: [];
  done: [];
}>();

const pendingEmails = computed(() => {
  const now = Date.now();
  return new Set(
    props.sentInvites
      .filter(
        (invite) =>
          invite.kind === "coach_invites_athlete" &&
          !invite.accepted_at &&
          !invite.declined_at &&
          new Date(invite.expires_at).getTime() > now &&
          invite.invitee_email
      )
      .map((invite) => invite.invitee_email!.toLowerCase())
  );
});

function isInvited(entry: CoachTpAthlete): boolean {
  if (props.invitedTpIds?.includes(entry.tp_athlete_id)) return true;
  return entry.email ? pendingEmails.value.has(entry.email.toLowerCase()) : false;
}

function athleteName(entry: CoachTpAthlete): string {
  const parts = [entry.first_name, entry.last_name].filter(Boolean);
  return parts.length ? parts.join(" ") : `Athlete #${entry.tp_athlete_id}`;
}
</script>

<template>
  <section class="welcome-invite-athletes-step">
    <h1>Invite your athletes</h1>
    <InvitationForm
      kind="coach_invites_athlete"
      :submitting="submitting"
      :error="error"
      @submit="emit('submit', $event)"
    />
    <p class="divider">Or choose from your TrainingPeaks roster</p>
    <p v-if="rosterLoading" class="state-line">Loading athletes from TrainingPeaks…</p>
    <p v-else-if="rosterError" class="form-error">{{ rosterError }}</p>
    <p v-else-if="roster.length === 0" class="state-line">
      No athletes returned from TrainingPeaks.
    </p>
    <ul v-else class="roster">
      <li v-for="entry in roster" :key="entry.tp_athlete_id" class="roster-row">
        <div class="roster-main">
          <span class="roster-name">{{ athleteName(entry) }}</span>
          <span class="roster-email">{{ entry.email ?? "No email in TrainingPeaks" }}</span>
        </div>
        <span v-if="isInvited(entry)" class="invited-badge">Invited</span>
        <button v-else type="button" class="secondary-btn" @click="emit('invite', entry)">
          Invite
        </button>
      </li>
    </ul>
    <p v-if="rosterInviteError" class="form-error">{{ rosterInviteError }}</p>
    <div v-if="links && links.length" class="links">
      <div v-for="link in links" :key="link.invitation_id" class="link-row">
        <span v-if="link.recipient" class="link-recipient">{{ link.recipient }}</span>
        <CopyLink :url="link.accept_url" />
      </div>
    </div>
    <div class="actions">
      <button v-if="links && links.length" type="button" class="primary-btn" @click="emit('done')">
        Done
      </button>
      <button v-else type="button" class="secondary-btn" @click="emit('skip')">Skip for now</button>
    </div>
  </section>
</template>

<style scoped>
.welcome-invite-athletes-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .divider {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  .state-line {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  .form-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .roster {
    display: flex;
    flex-direction: column;
    padding: 0;
    margin: 0;
    gap: var(--numbers-8);
    list-style: none;
  }

  .roster-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: var(--numbers-12) 0;
    border-bottom: var(--stroke-width-md) solid var(--border-muted);
    gap: var(--numbers-12);
  }

  .roster-row:last-child {
    border-bottom: none;
  }

  .roster-main {
    display: flex;
    min-width: 0;
    flex-direction: column;
    gap: var(--numbers-2);
  }

  .roster-name {
    font-weight: var(--font-weight-semibold);
  }

  .roster-email {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .invited-badge {
    padding: var(--numbers-1) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: 999px;
    background: var(--background-tertiary);
    color: var(--content-tertiary);
    font-size: var(--text-size-overline);
    font-weight: var(--font-weight-semibold);
    letter-spacing: var(--tracking-overline);
    text-transform: uppercase;
  }

  .links {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-8);
  }

  .link-row {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-4);
  }

  .link-recipient {
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-semibold);
  }

  .actions {
    display: flex;
    justify-content: flex-end;
  }

  .primary-btn {
    padding: var(--numbers-8) var(--numbers-14);
    border: none;
    border-radius: var(--radius-sm);
    background: var(--background-brand);
    color: var(--content-inverse);
    cursor: pointer;
    font: inherit;
    font-weight: var(--font-weight-medium);
  }

  .secondary-btn {
    padding: var(--numbers-8) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-weight: var(--font-weight-medium);
  }
}
</style>
