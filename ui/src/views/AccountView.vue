<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { api, type ApiKeySummary } from "../lib/api";
import { currentUser, loadCurrentUser, patchRoles } from "../lib/auth";
import { clearCrumb, setCrumb } from "../composables/useBreadcrumb";
import ExpandableCard from "../components/ExpandableCard.vue";
import RolesCard from "../components/RolesCard.vue";

const loading = ref(true);
const error = ref<string | null>(null);
const apiKeys = ref<ApiKeySummary[]>([]);
const apiKeysLoading = ref(false);
const apiKeysError = ref<string | null>(null);
const apiKeyName = ref("");
const apiKeyCreating = ref(false);
const revokingId = ref<number | null>(null);
const revealedApiKey = ref<string | null>(null);

async function saveRoles(body: { is_coach: boolean; is_athlete: boolean }) {
  await patchRoles(body);
}

async function loadApiKeys() {
  apiKeysLoading.value = true;
  apiKeysError.value = null;
  try {
    apiKeys.value = await api.listApiKeys();
  } catch (e) {
    apiKeysError.value = (e as Error).message;
  } finally {
    apiKeysLoading.value = false;
  }
}

async function createKey() {
  apiKeyCreating.value = true;
  apiKeysError.value = null;
  try {
    const created = await api.createApiKey({ name: apiKeyName.value.trim() || null });
    revealedApiKey.value = created.api_key;
    apiKeyName.value = "";
    await loadApiKeys();
  } catch (e) {
    apiKeysError.value = (e as Error).message;
  } finally {
    apiKeyCreating.value = false;
  }
}

async function revokeKey(id: number) {
  if (revokingId.value === id) return;
  revokingId.value = id;
  apiKeysError.value = null;
  try {
    await api.revokeApiKey(id);
    await loadApiKeys();
  } catch (e) {
    apiKeysError.value = (e as Error).message;
  } finally {
    revokingId.value = null;
  }
}

async function load() {
  loading.value = true;
  error.value = null;
  try {
    if (!currentUser.value) await loadCurrentUser();
    await loadApiKeys();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  setCrumb({ current: "Account" });
  void load();
});

onBeforeUnmount(clearCrumb);
</script>

<template>
  <div class="account page">
    <header class="page-header">
      <h1>Account</h1>
      <p class="text-muted">Manage your roles and API keys.</p>
    </header>

    <p v-if="loading" class="text-muted">Loading…</p>
    <p v-else-if="error" class="error" role="alert">{{ error }}</p>
    <template v-else>
      <RolesCard :user="currentUser" :save-roles="saveRoles" />
      <ExpandableCard title="API keys" icon="fa-solid fa-key">
        <p class="empty">
          Use API keys to let Python scripts and notebooks read your athletes, workouts, and ride
          data through the SDK. Each key has the same access as your account, so revoke keys you no
          longer need. The secret is shown only once.
        </p>
        <p v-if="apiKeysError" class="error" role="alert">{{ apiKeysError }}</p>
        <p v-if="revealedApiKey" class="help-box">
          Copy this key now:
          <code>{{ revealedApiKey }}</code>
        </p>
        <form class="api-key-form" @submit.prevent="createKey">
          <input
            v-model="apiKeyName"
            type="text"
            aria-label="API key name (optional)"
            placeholder="Name (optional)"
          />
          <button type="submit" class="action-btn" :disabled="apiKeyCreating">
            {{ apiKeyCreating ? "Creating…" : "Create key" }}
          </button>
        </form>
        <p v-if="apiKeysLoading" class="text-muted">Loading keys…</p>
        <ul v-else-if="apiKeys.length > 0" class="api-key-list">
          <li v-for="key in apiKeys" :key="key.id">
            <span>{{ key.name || `Key #${key.id}` }}</span>
            <button
              type="button"
              class="action-btn danger"
              :disabled="revokingId === key.id"
              @click="revokeKey(key.id)"
            >
              Revoke
            </button>
          </li>
        </ul>
        <p v-else class="empty">No API keys yet.</p>
      </ExpandableCard>
    </template>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  max-width: 720px;
  flex-direction: column;
  padding: 0 var(--numbers-16) var(--numbers-32);
  margin: var(--numbers-32) auto;
  gap: var(--numbers-16);

  .page-header h1 {
    margin: 0 0 var(--numbers-4);
  }

  .error {
    color: var(--content-negative);
  }

  .empty {
    max-width: 60ch;
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-control);
  }

  .help-box {
    padding: var(--numbers-10) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .help-box code {
    padding: var(--numbers-2) var(--numbers-4);
    border: var(--stroke-width-md) solid var(--border-muted);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    font-family: var(--font-family-mono);
    font-size: var(--text-size-caption);
  }

  .action-btn {
    display: inline-flex;
    align-items: center;
    padding: var(--numbers-6) var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-semibold);
    gap: var(--numbers-6);
    transition:
      color 0.12s ease,
      border-color 0.12s ease,
      background 0.12s ease;
  }

  .action-btn:focus-visible {
    border-color: var(--border-focus);
    outline: var(--stroke-width-lg) solid var(--border-focus);
    outline-offset: var(--numbers-2);
  }

  .action-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .action-btn:hover:not(:disabled) {
    border-color: var(--color-brand);
    background: var(--background-tertiary);
    color: var(--color-brand);
  }

  .action-btn.danger {
    border-color: var(--content-negative);
    background: transparent;
    color: var(--content-negative);
  }

  .action-btn.danger:hover:not(:disabled) {
    background: var(--background-error-subtle);
  }

  .api-key-form {
    display: flex;
    flex-wrap: wrap;
    margin: var(--numbers-12) 0;
    gap: var(--numbers-8);
  }

  .api-key-form input {
    flex: 1;
    padding: var(--input-padding-y) var(--input-padding-x);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
  }

  .api-key-form input:focus-visible {
    border-color: var(--border-focus);
    box-shadow: var(--focus-ring);
    outline: none;
  }

  .api-key-list {
    padding: 0;
    margin: 0;
    list-style: none;
  }

  .api-key-list li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: var(--numbers-8) 0;
    gap: var(--numbers-8);
  }
}
</style>
