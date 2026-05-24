<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../lib/api'
import {
  currentUser,
  loadCurrentUser,
  patchRoles,
} from '../lib/auth'

const invites = ref<
  Array<{
    id: string
    kind: string
    athlete_id: string
    invitee_email: string | null
    expires_at: string
    accepted_at: string | null
  }>
>([])
const loading = ref(true)
const error = ref<string | null>(null)
const roleMsg = ref<string | null>(null)

const isCoach = ref(false)
const isAthlete = ref(false)

onMounted(async () => {
  try {
    await loadCurrentUser()
    if (currentUser.value) {
      isCoach.value = currentUser.value.is_coach
      isAthlete.value = currentUser.value.is_athlete
    }
    invites.value = await api.listInvitations()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
})

async function saveRoles() {
  roleMsg.value = null
  error.value = null
  try {
    await patchRoles({ is_coach: isCoach.value, is_athlete: isAthlete.value })
    roleMsg.value = 'Roles updated.'
  } catch (e) {
    error.value = (e as Error).message
  }
}

</script>

<template>
  <div class="container page">
    <header class="page-header">
      <h1>Account</h1>
      <p class="text-muted">Manage roles and sent invitations.</p>
    </header>

    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error">{{ error }}</p>

    <section v-if="currentUser" class="card section">
      <h2>Profile</h2>
      <p>{{ currentUser.email }}</p>
    </section>

    <section class="card section">
      <h2>Roles</h2>
      <div class="roles">
        <label><input v-model="isCoach" type="checkbox" /> Coach</label>
        <label><input v-model="isAthlete" type="checkbox" /> Athlete</label>
      </div>
      <button type="button" class="btn primary" @click="saveRoles">Save roles</button>
      <p v-if="roleMsg" class="text-muted">{{ roleMsg }}</p>
    </section>

    <section class="card section">
      <h2>Sent invitations</h2>
      <p v-if="invites.length === 0" class="text-muted">No invitations sent yet.</p>
      <ul v-else class="invite-list">
        <li v-for="inv in invites" :key="inv.id">
          <strong>{{ inv.kind }}</strong>
          — {{ inv.invitee_email ?? 'open invite' }}
          <span class="text-muted">({{ inv.accepted_at ? 'accepted' : 'pending' }})</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.page {
  max-width: 720px;
  margin: 2rem auto;
}
.page-header h1 {
  margin: 0 0 0.25rem;
}
.section {
  padding: 1.25rem;
  margin-bottom: 1rem;
}
.section h2 {
  margin: 0 0 0.75rem;
  font-size: 1.1rem;
}
.roles {
  display: flex;
  gap: 1.25rem;
  margin-bottom: 0.75rem;
}
.view-toggle {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.75rem;
}
.badge {
  font-size: 0.85rem;
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-sm);
  background: var(--bg-hover);
}
.invite-list {
  margin: 0;
  padding-left: 1.1rem;
}
</style>
