<script setup lang="ts">
import { ref } from "vue";

const props = defineProps<{
  firstName?: string | null;
  lastName?: string | null;
  saving?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  save: [{ first_name: string | null; last_name: string | null }];
}>();

const firstName = ref(props.firstName ?? "");
const lastName = ref(props.lastName ?? "");

function save() {
  emit("save", {
    first_name: firstName.value.trim() || null,
    last_name: lastName.value.trim() || null,
  });
}
</script>

<template>
  <section class="welcome-name-step">
    <h1>Check your name</h1>
    <form class="name-form" @submit.prevent="save">
      <label class="field">
        <span>First name</span>
        <input v-model="firstName" type="text" autocomplete="given-name" />
      </label>
      <label class="field">
        <span>Last name</span>
        <input v-model="lastName" type="text" autocomplete="family-name" />
      </label>
      <p class="hint">Your coach will see this name.</p>
      <p v-if="error" class="form-error">{{ error }}</p>
      <button type="submit" class="primary-btn" :disabled="saving">
        {{ saving ? "Saving…" : "Continue" }}
      </button>
    </form>
  </section>
</template>

<style scoped>
.welcome-name-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .name-form {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-6);
  }

  .field span {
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

  .hint {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  .form-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .primary-btn {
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

  .primary-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }
}
</style>
