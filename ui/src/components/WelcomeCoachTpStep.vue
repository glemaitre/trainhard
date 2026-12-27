<script setup lang="ts">
const emit = defineEmits<{
  connect: [];
  skip: [];
}>();
</script>

<template>
  <section class="welcome-coach-tp-step">
    <h1>Do your athletes use TrainingPeaks?</h1>
    <p class="copy">
      Connect your coach account to pick athletes from your roster. Nothing is imported.
    </p>
    <div class="actions">
      <button type="button" class="secondary-btn" @click="emit('skip')">Skip for now</button>
      <button type="button" class="primary-btn" @click="emit('connect')">
        Connect TrainingPeaks
      </button>
    </div>
    <p class="note">Optional. A coach can work without TrainingPeaks.</p>
  </section>
</template>

<style scoped>
.welcome-coach-tp-step {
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

  .actions {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: var(--numbers-12);
  }

  .note {
    margin: 0;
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
