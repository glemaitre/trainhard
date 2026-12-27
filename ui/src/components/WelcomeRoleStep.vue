<script setup lang="ts">
import { ref } from "vue";

const props = defineProps<{
  greetingName?: string | null;
  initialRole?: "athlete" | "coach" | null;
  saving?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  choose: ["athlete" | "coach"];
}>();

const selected = ref<"athlete" | "coach" | null>(props.initialRole ?? null);

function choose() {
  if (selected.value) emit("choose", selected.value);
}
</script>

<template>
  <section class="welcome-role-step">
    <h1>
      Welcome<span v-if="greetingName">, {{ greetingName }}</span
      >. How will you use Trainhard?
    </h1>
    <div class="role-options">
      <button
        type="button"
        class="role-option"
        :class="{ selected: selected === 'athlete' }"
        :aria-pressed="selected === 'athlete'"
        @click="selected = 'athlete'"
      >
        <span class="role-title">I am an athlete</span>
        <span class="role-sub">See my own rides, fitness, and plan.</span>
      </button>
      <button
        type="button"
        class="role-option"
        :class="{ selected: selected === 'coach' }"
        :aria-pressed="selected === 'coach'"
        @click="selected = 'coach'"
      >
        <span class="role-title">I am a coach</span>
        <span class="role-sub">Follow and plan for athletes who accept me.</span>
      </button>
    </div>
    <p v-if="error" class="form-error">{{ error }}</p>
    <div class="actions">
      <span class="note">You can add the other role later.</span>
      <button type="button" class="primary-btn" :disabled="!selected || saving" @click="choose">
        {{ saving ? "Saving…" : "Continue" }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.welcome-role-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .role-options {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .role-option {
    display: flex;
    flex-direction: column;
    padding: var(--numbers-14) var(--numbers-16);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-primary);
    color: var(--content-primary);
    cursor: pointer;
    font: inherit;
    gap: var(--numbers-4);
    text-align: left;
  }

  .role-option:hover,
  .role-option.selected {
    border-color: var(--color-brand);
    background: var(--background-brand-subtle);
  }

  .role-title {
    font-weight: var(--font-weight-semibold);
  }

  .role-sub {
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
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

  .note {
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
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
}
</style>
