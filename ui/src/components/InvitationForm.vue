<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { InvitationCreated, InvitationKind } from "../lib/api";
import CopyLink from "./CopyLink.vue";

const props = defineProps<{
  kind: InvitationKind;
  result?: InvitationCreated | null;
  submitting?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  submit: [{ email: string; canManageIntegrations: boolean }];
}>();

const email = ref("");
const canManageIntegrations = ref(false);
const localError = ref<string | null>(null);

const emailLabel = computed(() =>
  props.kind === "athlete_invites_coach" ? "Coach email" : "Athlete email"
);
const placeholder = computed(() =>
  props.kind === "athlete_invites_coach" ? "coach@example.com" : "athlete@example.com"
);
const submitLabel = computed(() =>
  props.kind === "athlete_invites_coach" ? "Create invitation" : "Invite athlete"
);
const displayError = computed(() => props.error ?? localError.value);

function submit() {
  localError.value = null;
  const trimmed = email.value.trim();
  if (!trimmed) {
    localError.value = "Enter an email address.";
    return;
  }
  emit("submit", {
    email: trimmed,
    canManageIntegrations:
      props.kind === "athlete_invites_coach" ? canManageIntegrations.value : false,
  });
}

watch(
  () => props.result,
  (next) => {
    if (next) {
      email.value = "";
      canManageIntegrations.value = false;
    }
  }
);

watch(
  () => props.kind,
  (kind) => {
    if (kind !== "athlete_invites_coach") canManageIntegrations.value = false;
  }
);
</script>

<template>
  <form class="invitation-form" @submit.prevent="submit">
    <label class="field">
      <span class="field-label">{{ emailLabel }}</span>
      <input v-model="email" type="email" required :placeholder="placeholder" autocomplete="off" />
    </label>
    <label v-if="kind === 'athlete_invites_coach'" class="toggle-field">
      <input v-model="canManageIntegrations" type="checkbox" />
      <span class="toggle-text">
        <span class="toggle-title">Let my coach manage my integrations</span>
        <span class="toggle-hint">Connect, sync, and disconnect sources for you.</span>
      </span>
    </label>
    <p v-if="displayError" class="form-error">{{ displayError }}</p>
    <div v-if="result" class="result">
      <p class="result-hint">Share this link with them:</p>
      <CopyLink :url="result.accept_url" />
    </div>
    <button type="submit" class="submit-btn" :disabled="submitting">
      {{ submitting ? "Creating…" : submitLabel }}
    </button>
  </form>
</template>

<style scoped>
.invitation-form {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-12);

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-6);
  }

  .field-label {
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
  }

  .field input {
    padding: var(--input-padding-y) var(--input-padding-x);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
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

  .form-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .result {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-6);
  }

  .result-hint {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .submit-btn {
    align-self: flex-start;
    padding: var(--numbers-8) var(--numbers-14);
    border: none;
    border-radius: var(--radius-sm);
    background: var(--background-brand);
    color: var(--content-inverse);
    cursor: pointer;
    font: inherit;
    font-weight: var(--font-weight-medium);
  }

  .submit-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }
}
</style>
