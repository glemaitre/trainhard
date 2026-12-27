<script setup lang="ts">
import type { InvitationCreated } from "../lib/api";
import InvitationForm from "./InvitationForm.vue";

defineProps<{
  submitting?: boolean;
  error?: string | null;
  result?: InvitationCreated | null;
}>();

const emit = defineEmits<{
  submit: [{ email: string; canManageIntegrations: boolean }];
  skip: [];
  done: [];
}>();
</script>

<template>
  <section class="welcome-invite-coach-step">
    <h1>Do you have a coach?</h1>
    <InvitationForm
      kind="athlete_invites_coach"
      :submitting="submitting"
      :error="error"
      :result="result"
      @submit="emit('submit', $event)"
    />
    <p class="note">Optional. The permission starts off. After this step you get a link to copy.</p>
    <div class="actions">
      <button v-if="!result" type="button" class="secondary-btn" @click="emit('skip')">
        Skip for now
      </button>
      <button v-else type="button" class="primary-btn" @click="emit('done')">Done</button>
    </div>
  </section>
</template>

<style scoped>
.welcome-invite-coach-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .note {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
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
