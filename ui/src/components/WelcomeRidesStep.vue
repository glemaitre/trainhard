<script setup lang="ts">
const emit = defineEmits<{
  connect: [];
  skip: [];
}>();
</script>

<template>
  <section class="welcome-rides-step">
    <h1>Where are your rides?</h1>
    <div class="tiles">
      <div class="tile">
        <div class="tile-main">
          <span class="tile-name">TrainingPeaks</span>
          <span class="tile-sub">Rides and FIT files</span>
        </div>
        <button type="button" class="primary-btn" @click="emit('connect')">Connect</button>
      </div>
    </div>
    <div class="actions">
      <button type="button" class="secondary-btn" @click="emit('skip')">Skip for now</button>
    </div>
  </section>
</template>

<style scoped>
.welcome-rides-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .tiles {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-12);
  }

  .tile {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: var(--numbers-14) var(--numbers-16);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-md);
    background: var(--background-primary);
    gap: var(--numbers-12);
  }

  .tile-main {
    display: flex;
    flex-direction: column;
    gap: var(--numbers-4);
  }

  .tile-name {
    font-size: var(--text-size-card-title);
    font-weight: var(--font-weight-semibold);
  }

  .tile-sub {
    color: var(--content-tertiary);
    font-size: var(--text-size-supporting);
  }

  .actions {
    display: flex;
    justify-content: flex-end;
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
