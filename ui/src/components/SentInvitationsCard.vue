<script setup lang="ts">
import ExpandableCard from "./ExpandableCard.vue";

defineProps<{
  invites: Array<{
    id: string;
    kind: string;
    athlete_id: string | null;
    invitee_email: string | null;
    expires_at: string;
    accepted_at: string | null;
    declined_at: string | null;
  }>;
  loading: boolean;
  error: string | null;
}>();

function statusLabel(invite: { accepted_at: string | null; declined_at: string | null }): string {
  if (invite.accepted_at) return "accepted";
  if (invite.declined_at) return "declined";
  return "pending";
}
</script>

<template>
  <ExpandableCard title="Sent invitations" icon="fa-solid fa-envelope">
    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="action-error">{{ error }}</p>
    <p v-else-if="invites.length === 0" class="empty">No invitations sent yet.</p>
    <ul v-else class="invite-list">
      <li v-for="inv in invites" :key="inv.id">
        <strong>{{ inv.kind }}</strong>
        — {{ inv.invitee_email ?? "open invite" }}
        <span class="text-muted">({{ statusLabel(inv) }})</span>
      </li>
    </ul>
  </ExpandableCard>
</template>

<style scoped>
.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}

.text-muted {
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.action-error {
  margin: 0;
  color: var(--content-negative);
  font-size: var(--text-size-supporting);
}

.invite-list {
  padding-left: var(--numbers-18);
  margin: 0;
  font-size: var(--text-size-body);
}

.invite-list li {
  margin-bottom: var(--numbers-6);
}
</style>
