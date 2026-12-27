<script setup lang="ts">
import { ref } from "vue";
import TpCookieHelp from "./TpCookieHelp.vue";

defineProps<{
  saving?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  submit: [cookie: string];
  back: [];
}>();

const cookie = ref("");

function submit() {
  emit("submit", cookie.value.trim());
}
</script>

<template>
  <section class="welcome-tp-connect-step">
    <h1>Connect TrainingPeaks</h1>
    <p class="copy">
      TrainingPeaks has no official connection for apps, so you copy one cookie from your browser.
      It lasts about a week.
    </p>
    <TpCookieHelp label="Show me how to find it" />
    <form class="cookie-form" @submit.prevent="submit">
      <label class="field">
        <span>Production_tpAuth cookie</span>
        <input
          v-model="cookie"
          type="text"
          placeholder="Paste the value here"
          autocomplete="off"
          spellcheck="false"
          required
        />
      </label>
      <p v-if="error" class="form-error">{{ error }}</p>
      <div class="actions">
        <button type="button" class="secondary-btn" @click="emit('back')">Back</button>
        <button type="submit" class="primary-btn" :disabled="saving">
          {{ saving ? "Connecting…" : "Connect" }}
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.welcome-tp-connect-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .copy {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    line-height: var(--line-height-body);
  }

  .cookie-form {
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

  .form-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--numbers-12);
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

  .primary-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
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
