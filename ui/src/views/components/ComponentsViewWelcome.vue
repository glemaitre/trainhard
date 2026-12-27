<script setup lang="ts">
import type { CoachTpAthlete, InvitationCreated, InvitationSummary } from "../../lib/api";
import InvitationForm from "../../components/InvitationForm.vue";
import WelcomeRoleStep from "../../components/WelcomeRoleStep.vue";
import WelcomeNameStep from "../../components/WelcomeNameStep.vue";
import WelcomeRidesStep from "../../components/WelcomeRidesStep.vue";
import WelcomeCoachTpStep from "../../components/WelcomeCoachTpStep.vue";
import WelcomeTpConnectStep from "../../components/WelcomeTpConnectStep.vue";
import WelcomeTpChoiceStep from "../../components/WelcomeTpChoiceStep.vue";
import WelcomeTpConflictStep from "../../components/WelcomeTpConflictStep.vue";
import WelcomeInviteCoachStep from "../../components/WelcomeInviteCoachStep.vue";
import WelcomeInviteAthletesStep from "../../components/WelcomeInviteAthletesStep.vue";
import AthleteHomeEmpty from "../../components/AthleteHomeEmpty.vue";

const created: InvitationCreated = {
  invitation_id: "invite-1",
  accept_url: "/invite/demo-token",
  raw_token: "demo-token",
  expires_at: "2099-01-01T00:00:00Z",
};

const roster: CoachTpAthlete[] = [
  {
    tp_athlete_id: 1,
    first_name: "Léa",
    last_name: "Martin",
    email: "lea@example.com",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 2,
    first_name: "Tom",
    last_name: "Berg",
    email: "tom@example.com",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 3,
    first_name: "Lines",
    last_name: "Roy",
    email: null,
    workspace_id: null,
    coached_by_me: false,
  },
];

const sentInvites: InvitationSummary[] = [
  {
    id: "invite-2",
    kind: "coach_invites_athlete",
    athlete_id: null,
    invitee_email: "tom@example.com",
    expires_at: "2099-01-01T00:00:00Z",
    accepted_at: null,
    declined_at: null,
    can_manage_integrations: false,
  },
];
</script>

<template>
  <section class="playground">
    <h2>Invitation form</h2>
    <InvitationForm kind="athlete_invites_coach" :result="created" />

    <h2>Role step</h2>
    <WelcomeRoleStep greeting-name="Léa" initial-role="athlete" />

    <h2>Name step</h2>
    <WelcomeNameStep first-name="Léa" last-name="Martin" />

    <h2>Rides step</h2>
    <WelcomeRidesStep />

    <h2>Coach TrainingPeaks step</h2>
    <WelcomeCoachTpStep />

    <h2>TrainingPeaks cookie step</h2>
    <WelcomeTpConnectStep />

    <h2>TrainingPeaks choice step</h2>
    <WelcomeTpChoiceStep :athletes="roster" />

    <h2>TrainingPeaks conflict step</h2>
    <WelcomeTpConflictStep />

    <h2>Invite coach step</h2>
    <WelcomeInviteCoachStep :result="created" />

    <h2>Empty athlete home</h2>
    <AthleteHomeEmpty />

    <h2>Invite athletes step</h2>
    <WelcomeInviteAthletesStep
      :roster="roster"
      :sent-invites="sentInvites"
      :invited-tp-ids="[3]"
      :links="[{ ...created, recipient: 'lea@example.com' }]"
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
