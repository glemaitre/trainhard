<script setup lang="ts">
import { ref } from "vue";
import type { InvitationCreated } from "../lib/api";
import InvitationForm from "./InvitationForm.vue";

defineProps<{
  invitationResult?: InvitationCreated | null;
  invitationSubmitting?: boolean;
  invitationError?: string | null;
}>();

const emit = defineEmits<{
  "connect-rides": [];
  "plan-workout": [];
  "submit-invitation": [{ email: string; canManageIntegrations: boolean }];
}>();

const inviteOpen = ref(false);
</script>

<template>
  <section class="athlete-home-empty">
    <h2>No rides yet</h2>
    <p class="copy">Connect a source to fill your calendar. You can already plan workouts.</p>
    <div class="actions">
      <button type="button" class="primary-btn" @click="emit('connect-rides')">
        Connect rides
      </button>
      <button type="button" class="secondary-btn" @click="emit('plan-workout')">
        Plan a workout
      </button>
    </div>
    <div class="coach-row">
      <span class="coach-prompt">Working with a coach?</span>
      <button
        type="button"
        class="secondary-btn"
        :aria-expanded="inviteOpen"
        @click="inviteOpen = !inviteOpen"
      >
        Invite a coach
      </button>
    </div>
    <div v-if="inviteOpen" class="invite-panel">
      <InvitationForm
        kind="athlete_invites_coach"
        :result="invitationResult"
        :submitting="invitationSubmitting"
        :error="invitationError"
        @submit="emit('submit-invitation', $event)"
      />
    </div>
  </section>
</template>

<style scoped>
.athlete-home-empty {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-24);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  margin-bottom: var(--numbers-20);
  background: var(--background-card);
  color: var(--content-primary);
  gap: var(--numbers-14);

  h2 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .copy {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    line-height: var(--line-height-body);
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--numbers-10);
  }

  .coach-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    padding-top: var(--numbers-14);
    border-top: var(--stroke-width-md) solid var(--border-muted);
    gap: var(--numbers-12);
  }

  .coach-prompt {
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
  }

  .invite-panel {
    padding: var(--numbers-16);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-tertiary);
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
