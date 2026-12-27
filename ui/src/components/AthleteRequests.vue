<script setup lang="ts">
import { reactive } from "vue";
import type { CoachLink, ReceivedInvitation } from "../lib/api";

defineProps<{
  requests: ReceivedInvitation[];
  permissionRequests: CoachLink[];
  busyId?: string | null;
  error?: string | null;
}>();

const emit = defineEmits<{
  accept: [{ id: string; canManageIntegrations: boolean }];
  decline: [id: string];
  allow: [coachUserId: string];
  dismiss: [coachUserId: string];
}>();

const manageChoice = reactive<Record<string, boolean>>({});

function requestName(invitation: ReceivedInvitation): string {
  return invitation.inviter_name ?? invitation.inviter_email ?? "A coach";
}

function permissionName(coach: CoachLink): string {
  return coach.name ?? coach.email ?? "A coach";
}
</script>

<template>
  <section v-if="requests.length || permissionRequests.length" class="athlete-requests">
    <p v-if="error" class="error">{{ error }}</p>
    <article v-for="request in requests" :key="request.id" class="request-card">
      <h2>{{ requestName(request) }} wants to coach you</h2>
      <p v-if="request.inviter_email && request.inviter_name" class="email">
        {{ request.inviter_email }}
      </p>
      <p class="copy">
        If you accept, {{ requestName(request) }} can see your rides, fitness, and recovery, and
        plan your workouts.
      </p>
      <label class="toggle-field">
        <input v-model="manageChoice[request.id]" type="checkbox" />
        <span class="toggle-text">
          <span class="toggle-title">
            Also let {{ requestName(request) }} manage my integrations
          </span>
          <span class="toggle-hint">You can change this later in settings.</span>
        </span>
      </label>
      <div class="actions">
        <button
          type="button"
          class="btn-ghost btn-lg"
          :disabled="busyId === request.id"
          @click="emit('decline', request.id)"
        >
          Decline
        </button>
        <button
          type="button"
          class="btn-brand"
          :disabled="busyId === request.id"
          @click="
            emit('accept', {
              id: request.id,
              canManageIntegrations: manageChoice[request.id] ?? false,
            })
          "
        >
          Accept {{ requestName(request) }}
        </button>
      </div>
    </article>
    <aside v-for="coach in permissionRequests" :key="coach.coach_user_id" class="permission-banner">
      <h2>{{ permissionName(coach) }} wants to manage your integrations</h2>
      <p class="copy">
        They could connect, sync, and disconnect your sources. They never see your passwords.
      </p>
      <div class="actions">
        <button
          type="button"
          class="btn-brand"
          :disabled="busyId === coach.coach_user_id"
          @click="emit('allow', coach.coach_user_id)"
        >
          Allow
        </button>
        <button
          type="button"
          class="btn-ghost btn-lg"
          :disabled="busyId === coach.coach_user_id"
          @click="emit('dismiss', coach.coach_user_id)"
        >
          Not now
        </button>
      </div>
    </aside>
  </section>
</template>

<style scoped>
.athlete-requests {
  display: flex;
  flex-direction: column;
  margin-bottom: var(--numbers-20);
  gap: var(--numbers-12);

  .request-card,
  .permission-banner {
    display: flex;
    flex-direction: column;
    padding: var(--numbers-20);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-lg);
    background: var(--background-card);
    color: var(--content-primary);
    gap: var(--numbers-12);
  }

  .permission-banner {
    background: var(--background-tertiary);
  }

  h2 {
    margin: 0;
    font-size: var(--text-size-workout-title);
    letter-spacing: var(--tracking-tight);
  }

  .email {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  .copy {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    line-height: var(--line-height-body);
  }

  .toggle-field {
    display: flex;
    align-items: flex-start;
    padding: var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    gap: var(--numbers-10);
  }

  .toggle-field input {
    margin-top: var(--numbers-2);
  }

  .toggle-text {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-2);
  }

  .toggle-title {
    color: var(--content-primary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
  }

  .toggle-hint {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--numbers-10);
  }

  .error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }
}
</style>
