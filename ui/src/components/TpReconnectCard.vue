<script setup lang="ts">
defineProps<{
  isCaller: boolean;
  connectorName?: string | null;
}>();

defineEmits<{
  reconnect: [];
}>();
</script>

<template>
  <aside class="tp-reconnect-card">
    <template v-if="isCaller">
      <h2>TrainingPeaks needs a new cookie</h2>
      <p class="copy">The last sync stopped. Your rides are safe.</p>
      <button type="button" class="btn-brand reconnect-btn" @click="$emit('reconnect')">
        Reconnect
      </button>
    </template>
    <p v-else class="copy">{{ connectorName ?? "The connector" }} must reconnect TrainingPeaks.</p>
  </aside>
</template>

<style scoped>
.tp-reconnect-card {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-tertiary);
  color: var(--content-primary);
  gap: var(--numbers-10);

  h2 {
    margin: 0;
    font-size: var(--text-size-section-title);
  }

  .copy {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
  }

  .reconnect-btn {
    align-self: flex-start;
  }
}
</style>
