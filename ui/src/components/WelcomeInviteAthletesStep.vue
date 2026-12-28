<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";
import type { CoachTpAthlete, InvitationCreated, InvitationSummary } from "../lib/api";
import { tpAthleteName } from "../lib/format";
import CopyLink from "./CopyLink.vue";
import InvitationForm from "./InvitationForm.vue";

const props = withDefaults(
  defineProps<{
    roster: CoachTpAthlete[];
    rosterLoading?: boolean;
    rosterError?: string | null;
    sentInvites: InvitationSummary[];
    invitedTpIds?: number[];
    invitingTpId?: number | null;
    links?: Array<InvitationCreated & { recipient?: string | null }>;
    result?: InvitationCreated | null;
    submitting?: boolean;
    error?: string | null;
    rosterInviteError?: string | null;
    showSkip?: boolean;
    headingLevel?: 1 | 2 | 3 | null;
  }>(),
  { showSkip: true, headingLevel: 1 }
);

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
</script>

<template>
  <section class="welcome-invite-athletes-step">
    <component :is="`h${headingLevel}`" v-if="headingLevel" class="title">
      Invite your athletes
    </component>
    <InvitationForm
      kind="coach_invites_athlete"
      :submitting="submitting"
      :error="error"
      :result="result"
      @submit="emit('submit', $event)"
    />
    <p class="divider">Or choose from your TrainingPeaks roster</p>
    <p v-if="rosterLoading" class="state-line">Loading athletes from TrainingPeaks…</p>
    <p v-else-if="rosterError" class="form-error" role="alert">{{ rosterError }}</p>
    <slot v-else-if="roster.length === 0" name="roster-empty">
      <p class="state-line">No athletes returned from TrainingPeaks.</p>
    </slot>
    <ul v-else class="roster">
      <li v-for="entry in roster" :key="entry.tp_athlete_id" class="roster-row">
        <div class="roster-main">
          <span class="roster-name">{{ tpAthleteName(entry) }}</span>
          <span class="roster-email">{{ entry.email ?? "No email in TrainingPeaks" }}</span>
        </div>
        <div v-if="entry.coached_by_me" class="roster-status">
          <span class="status-badge">Linked</span>
          <RouterLink
            v-if="entry.workspace_id"
            :to="{ name: 'athlete', params: { athleteId: entry.workspace_id } }"
            class="btn-ghost btn-lg"
          >
            Open
          </RouterLink>
        </div>
        <span v-else-if="isInvited(entry)" class="status-badge">Invited</span>
        <button
          v-else
          type="button"
          class="btn-ghost btn-lg"
          :disabled="invitingTpId === entry.tp_athlete_id"
          @click="emit('invite', entry)"
        >
          Invite
        </button>
      </li>
    </ul>
    <p v-if="rosterInviteError" class="form-error" role="alert">{{ rosterInviteError }}</p>
    <div v-if="links && links.length" class="links">
      <div v-for="link in links" :key="link.invitation_id" class="link-row">
        <span v-if="link.recipient" class="link-recipient">{{ link.recipient }}</span>
        <CopyLink :url="link.accept_url" />
      </div>
    </div>
    <div class="actions">
      <button
        v-if="(links && links.length) || result"
        type="button"
        class="btn-brand"
        @click="emit('done')"
      >
        Done
      </button>
      <button
        v-else-if="showSkip !== false"
        type="button"
        class="btn-ghost btn-lg"
        @click="emit('skip')"
      >
        Skip for now
      </button>
    </div>
  </section>
</template>

<style scoped>
.welcome-invite-athletes-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  .title {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  h2.title {
    font-size: var(--text-size-section-title);
  }

  h3.title {
    font-size: var(--text-size-workout-title);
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
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    padding: var(--numbers-12) 0;
    border-bottom: var(--stroke-width-md) solid var(--border-muted);
    gap: var(--numbers-12);
  }

  .roster-status {
    display: flex;
    flex-shrink: 0;
    align-items: center;
    gap: var(--numbers-8);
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
    overflow-wrap: anywhere;
  }

  .roster-email {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    overflow-wrap: anywhere;
  }

  .status-badge {
    padding: var(--numbers-2) var(--numbers-8);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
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
    overflow-wrap: anywhere;
  }

  .actions {
    display: flex;
    justify-content: flex-end;
  }
}
</style>
