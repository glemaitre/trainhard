<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import type { UserSummary } from '../lib/auth'

const props = defineProps<{
  user: UserSummary | null
  saveRoles: (body: { is_coach: boolean; is_athlete: boolean }) => Promise<void>
}>()

const isCoach = ref(false)
const isAthlete = ref(false)
const saving = ref(false)
const error = ref<string | null>(null)
const successMsg = ref<string | null>(null)

function syncFromUser() {
  if (props.user) {
    isCoach.value = props.user.is_coach
    isAthlete.value = props.user.is_athlete
  }
}

onMounted(syncFromUser)
watch(() => props.user, syncFromUser)

async function onSave() {
  successMsg.value = null
  error.value = null
  saving.value = true
  try {
    await props.saveRoles({ is_coach: isCoach.value, is_athlete: isAthlete.value })
    successMsg.value = 'Roles updated.'
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="card">
    <div class="card-header card-header-row">
      <h3>
        <i class="fa-solid fa-id-badge card-icon" aria-hidden="true"></i>
        Roles
      </h3>
    </div>
    <div class="card-content">
      <div class="roles">
        <label><input v-model="isCoach" type="checkbox" /> Coach</label>
        <label><input v-model="isAthlete" type="checkbox" /> Athlete</label>
      </div>
      <button type="button" class="action-btn primary" :disabled="saving" @click="onSave">
        {{ saving ? 'Saving…' : 'Save roles' }}
      </button>
      <p v-if="successMsg" class="text-muted">{{ successMsg }}</p>
      <p v-if="error" class="action-error">{{ error }}</p>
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
.roles {
  display: flex;
  gap: 1.25rem;
  margin-bottom: 0.75rem;
}
.roles label {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}
.action-btn {
  display: inline-flex;
  align-items: center;
  padding: 0.35rem 0.7rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--background-secondary);
  cursor: pointer;
}
.action-btn.primary {
  background: var(--color-brand);
  color: white;
  border-color: var(--color-brand);
}
.action-error {
  color: var(--content-negative);
}
</style>
