<script setup lang="ts">
defineProps<{
  invites: Array<{
    id: string
    kind: string
    athlete_id: string
    invitee_email: string | null
    expires_at: string
    accepted_at: string | null
  }>
  loading: boolean
  error: string | null
}>()
</script>

<template>
  <section class="card">
    <div class="card-header card-header-row">
      <h3>
        <i class="fa-solid fa-envelope card-icon" aria-hidden="true"></i>
        Sent invitations
      </h3>
    </div>
    <div class="card-content">
      <p v-if="loading" class="text-muted">Loading…</p>
      <p v-else-if="error" class="action-error">{{ error }}</p>
      <p v-else-if="invites.length === 0" class="empty">No invitations sent yet.</p>
      <ul v-else class="invite-list">
        <li v-for="inv in invites" :key="inv.id">
          <strong>{{ inv.kind }}</strong>
          — {{ inv.invitee_email ?? 'open invite' }}
          <span class="text-muted">({{ inv.accepted_at ? 'accepted' : 'pending' }})</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}
.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}
.text-muted {
  font-size: var(--text-size-supporting);
  color: var(--content-tertiary);
}
.action-error {
  margin: 0;
  font-size: var(--text-size-supporting);
  color: var(--content-negative);
}
.invite-list {
  margin: 0;
  padding-left: 1.1rem;
  font-size: var(--text-size-body);
}
.invite-list li {
  margin-bottom: 0.35rem;
}
</style>
