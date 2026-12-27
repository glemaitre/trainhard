<script setup lang="ts">
const emit = defineEmits<{
  back: [];
  continue: [];
}>();
</script>

<template>
  <section class="welcome-tp-conflict-step">
    <h1>A coach already keeps this TrainingPeaks history</h1>
    <p class="copy">
      Ask your coach for a claim link. It gives you the existing history instead of a second copy.
    </p>
    <div class="actions">
      <button type="button" class="secondary-btn" @click="emit('back')">Back</button>
      <button type="button" class="primary-btn" @click="emit('continue')">
        Continue without rides
      </button>
    </div>
  </section>
</template>

<style scoped>
.welcome-tp-conflict-step {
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
