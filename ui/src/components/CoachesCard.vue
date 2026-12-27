<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import type { CoachLink, InvitationCreated, InvitationSummary } from "../lib/api";
import ConfirmDialog from "./ConfirmDialog.vue";
import CopyLink from "./CopyLink.vue";
import ExpandableCard from "./ExpandableCard.vue";
import InvitationForm from "./InvitationForm.vue";
import ToggleField from "./ToggleField.vue";

const props = withDefaults(
  defineProps<{
    coaches: CoachLink[];
    coachesLoading?: boolean;
    coachesError?: string | null;
    sentInvites: InvitationSummary[];
    invitationsLoading?: boolean;
    invitationsError?: string | null;
    newLinks?: Record<string, string>;
    invitationResult?: InvitationCreated | null;
    invitationSubmitting?: boolean;
    invitationError?: string | null;
    actionError?: string | null;
    busyCoachId?: string | null;
  }>(),
  { newLinks: () => ({}) }
);

const emit = defineEmits<{
  "submit-invitation": [{ email: string; canManageIntegrations: boolean }];
  "set-permission": [{ coachUserId: string; allowed: boolean }];
  "remove-coach": [coachUserId: string];
  "new-link": [invitationId: string];
  "cancel-invitation": [invitationId: string];
}>();

const inviteOpen = ref(false);
const pendingRemoval = ref<CoachLink | null>(null);

const localPermissions = reactive<Record<string, boolean>>({});
const visibleInvites = computed(() => props.sentInvites.filter((invite) => !invite.accepted_at));

watch(
  () => props.coaches,
  (coaches) => {
    for (const id of Object.keys(localPermissions)) {
      const coach = coaches.find((item) => item.coach_user_id === id);
      if (!coach || coach.can_manage_integrations === localPermissions[id]) {
        delete localPermissions[id];
      }
    }
  }
);

watch(
  () => props.actionError,
  (error) => {
    if (!error) return;
    for (const id of Object.keys(localPermissions)) delete localPermissions[id];
  }
);

const removalName = computed(() => coachName(pendingRemoval.value));
const removalMessage = computed(
  () => `${removalName.value} loses access now. Your rides and plans stay.`
);
const removalDetail = computed(() => {
  const coach = pendingRemoval.value;
  if (!coach?.is_tp_connector) return null;
  return `TrainingPeaks syncs through ${coachName(coach)}'s account and will stop until you connect your own.`;
});

function coachName(coach: CoachLink | null | undefined): string {
  return coach?.name ?? coach?.email ?? "Your coach";
}

function formatSince(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Since —";
  return `Since ${date.toLocaleDateString(undefined, { day: "numeric", month: "long" })}`;
}

function inviteStatus(invite: InvitationSummary): string {
  if (invite.declined_at) return "Declined";
  const remaining = new Date(invite.expires_at).getTime() - Date.now();
  if (remaining <= 0) return "Invited, expired";
  const days = Math.max(1, Math.ceil(remaining / 86_400_000));
  return `Invited, expires in ${days} ${days === 1 ? "day" : "days"}`;
}

function isPermissionChecked(coach: CoachLink): boolean {
  return localPermissions[coach.coach_user_id] ?? coach.can_manage_integrations;
}

function onPermissionChange(coach: CoachLink, allowed: boolean) {
  localPermissions[coach.coach_user_id] = allowed;
  emit("set-permission", {
    coachUserId: coach.coach_user_id,
    allowed,
  });
}

function askRemove(coach: CoachLink) {
  pendingRemoval.value = coach;
}

function confirmRemove() {
  const coach = pendingRemoval.value;
  pendingRemoval.value = null;
  if (coach) emit("remove-coach", coach.coach_user_id);
}
</script>

<template>
  <ExpandableCard title="Coaches" icon="fa-solid fa-user-group">
    <template #actions>
      <button
        type="button"
        class="btn-brand invite-btn"
        :aria-expanded="inviteOpen"
        @click="inviteOpen = !inviteOpen"
      >
        Invite a coach
      </button>
    </template>
    <div class="coaches-card">
      <div v-if="inviteOpen" class="invite-panel">
        <InvitationForm
          kind="athlete_invites_coach"
          :result="invitationResult"
          :submitting="invitationSubmitting"
          :error="invitationError"
          @submit="emit('submit-invitation', $event)"
        />
      </div>
      <p v-if="actionError" class="error">{{ actionError }}</p>
      <p v-if="coachesLoading" class="empty">Loading coaches…</p>
      <p v-else-if="coachesError" class="error">{{ coachesError }}</p>
      <p v-else-if="coaches.length === 0" class="empty">No coaches yet.</p>
      <ul v-else class="coach-list">
        <li v-for="coach in coaches" :key="coach.coach_user_id" class="coach-row">
          <div class="coach-header">
            <div class="coach-main">
              <span class="coach-name">{{ coachName(coach) }}</span>
              <span class="coach-since">{{ formatSince(coach.accepted_at) }}</span>
            </div>
            <button
              type="button"
              class="btn-ghost remove-btn"
              :disabled="busyCoachId === coach.coach_user_id"
              @click="askRemove(coach)"
            >
              Remove
            </button>
          </div>
          <ToggleField
            class="coach-permission"
            :model-value="isPermissionChecked(coach)"
            :title="`${coachName(coach)} can manage integrations`"
            hint="Connect, sync, and disconnect sources."
            :disabled="busyCoachId === coach.coach_user_id"
            @update:model-value="onPermissionChange(coach, $event)"
          />
        </li>
      </ul>

      <div class="pending-section">
        <h3>Pending invitations</h3>
        <p v-if="invitationsLoading" class="empty">Loading invitations…</p>
        <p v-else-if="invitationsError" class="error">{{ invitationsError }}</p>
        <p v-else-if="visibleInvites.length === 0" class="empty">No pending invitations.</p>
        <ul v-else class="invite-list">
          <li v-for="invite in visibleInvites" :key="invite.id" class="invite-row">
            <div class="invite-header">
              <div class="invite-main">
                <span class="invite-email">{{ invite.invitee_email ?? "Open invitation" }}</span>
                <span class="invite-status">{{ inviteStatus(invite) }}</span>
              </div>
              <div class="invite-actions">
                <template v-if="!invite.declined_at">
                  <button
                    type="button"
                    class="btn-ghost"
                    :disabled="busyCoachId === invite.id"
                    @click="emit('new-link', invite.id)"
                  >
                    New link
                  </button>
                  <button
                    type="button"
                    class="btn-ghost"
                    :disabled="busyCoachId === invite.id"
                    @click="emit('cancel-invitation', invite.id)"
                  >
                    Cancel
                  </button>
                </template>
                <button
                  v-else
                  type="button"
                  class="btn-ghost"
                  :disabled="busyCoachId === invite.id"
                  @click="emit('cancel-invitation', invite.id)"
                >
                  Remove
                </button>
              </div>
            </div>
            <CopyLink v-if="newLinks[invite.id]" :url="newLinks[invite.id]" />
          </li>
        </ul>
      </div>

      <ConfirmDialog
        :open="pendingRemoval != null"
        :title="`Remove ${removalName} as your coach?`"
        :message="removalMessage"
        :detail="removalDetail"
        :confirm-text="`Remove ${removalName}`"
        :cancel-text="`Keep ${removalName}`"
        title-icon="fa-solid fa-user-minus"
        @confirm="confirmRemove"
        @cancel="pendingRemoval = null"
      />
    </div>
  </ExpandableCard>
</template>

<style scoped>
.coaches-card {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  .invite-btn {
    padding: var(--numbers-6) var(--numbers-12);
  }

  .invite-panel {
    padding: var(--numbers-16);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-tertiary);
  }

  .coach-list,
  .invite-list {
    display: flex;
    flex-direction: column;
    padding: 0;
    margin: 0;
    gap: var(--numbers-12);
    list-style: none;
  }

  .coach-row {
    display: flex;
    flex-direction: column;
    padding-bottom: var(--numbers-14);
    border-bottom: var(--stroke-width-md) solid var(--border-muted);
    gap: var(--numbers-12);
  }

  .coach-row:last-child {
    padding-bottom: 0;
    border-bottom: none;
  }

  .coach-header,
  .invite-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--numbers-12);
  }

  .coach-main,
  .invite-main {
    display: flex;
    min-width: 0;
    flex-direction: column;
    gap: var(--numbers-2);
  }

  .coach-name,
  .invite-email {
    color: var(--content-primary);
    font-weight: var(--font-weight-semibold);
  }

  .coach-since,
  .invite-status {
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }

  .remove-btn {
    flex-shrink: 0;
  }

  .pending-section {
    display: flex;
    flex-direction: column;
    padding-top: var(--numbers-16);
    border-top: var(--stroke-width-md) solid var(--border-muted);
    gap: var(--numbers-10);
  }

  .pending-section h3 {
    margin: 0;
    color: var(--content-primary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
  }

  .invite-row {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-8);
  }

  .invite-actions {
    display: flex;
    flex-shrink: 0;
    flex-wrap: wrap;
    gap: var(--numbers-8);
  }

  .empty {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-control);
  }

  .error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }
}
</style>
