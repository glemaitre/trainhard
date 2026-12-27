<script setup lang="ts">
import { ref } from "vue";
import type { CoachLink, InvitationSummary, ReceivedInvitation } from "../../lib/api";
import AthleteRequests from "../../components/AthleteRequests.vue";
import CoachInviteCard from "../../components/CoachInviteCard.vue";
import CoachesCard from "../../components/CoachesCard.vue";
import ToggleField from "../../components/ToggleField.vue";
import TpReconnectCard from "../../components/TpReconnectCard.vue";

const toggleDemo = ref(false);

const coaches: CoachLink[] = [
  {
    coach_user_id: "coach-1",
    name: "Anna Costa",
    email: "anna@example.com",
    accepted_at: "2026-03-12T10:00:00Z",
    can_manage_integrations: true,
    integrations_requested_at: null,
    is_tp_connector: false,
  },
];

const sentInvites: InvitationSummary[] = [
  {
    id: "invite-1",
    kind: "athlete_invites_coach",
    athlete_id: "ws-1",
    invitee_email: "ben@example.com",
    expires_at: "2099-01-01T00:00:00Z",
    accepted_at: null,
    declined_at: null,
    can_manage_integrations: false,
  },
  {
    id: "invite-2",
    kind: "athlete_invites_coach",
    athlete_id: "ws-1",
    invitee_email: "tom@example.com",
    expires_at: "2099-01-01T00:00:00Z",
    accepted_at: null,
    declined_at: "2026-03-01T10:00:00Z",
    can_manage_integrations: false,
  },
];

const requests: ReceivedInvitation[] = [
  {
    id: "request-1",
    kind: "coach_invites_athlete",
    inviter_name: "Anna Costa",
    inviter_email: "anna@example.com",
    athlete_display: null,
    is_claim: false,
    expires_at: "2099-01-01T00:00:00Z",
    can_manage_integrations: false,
  },
];

const permissionRequests: CoachLink[] = [
  {
    coach_user_id: "coach-2",
    name: "Ben Smith",
    email: "ben@example.com",
    accepted_at: "2026-02-01T10:00:00Z",
    can_manage_integrations: false,
    integrations_requested_at: "2026-03-02T10:00:00Z",
    is_tp_connector: false,
  },
];
</script>

<template>
  <section class="playground">
    <h2>Coaches card</h2>
    <CoachesCard :coaches="coaches" :sent-invites="sentInvites" />

    <h2>Athlete requests</h2>
    <AthleteRequests :requests="requests" :permission-requests="permissionRequests" />

    <h2>Coach invite card (S2)</h2>
    <CoachInviteCard athlete-name="Léa Martin" :can-manage-integrations="true" />

    <h2>TrainingPeaks reconnect (E1)</h2>
    <TpReconnectCard :is-caller="true" />

    <h2>Toggle field</h2>
    <ToggleField
      v-model="toggleDemo"
      title="Let my coach manage my integrations"
      hint="Connect, sync, and disconnect sources for you."
    />
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  max-width: 640px;
  flex-direction: column;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-20);

  h2 {
    margin: var(--numbers-12) 0 0;
    font-size: var(--text-size-section-title);
    font-weight: var(--font-weight-semibold);
  }
}
</style>
