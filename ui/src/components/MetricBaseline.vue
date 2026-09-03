<script setup lang="ts">
defineProps<{
  /** Rolling usual level, shown in brackets behind the value. */
  baseline: string | null;
  /** Which way the value sits against that level, and whether that reads well. */
  delta: { direction: "up" | "down"; tone: "good" | "bad" } | null;
}>();
</script>

<template>
  <span v-if="baseline" class="metric-baseline">
    <span class="baseline">({{ baseline }})</span>
    <i
      v-if="delta"
      class="delta fa-solid"
      :class="[`fa-caret-${delta.direction}`, delta.tone]"
      aria-hidden="true"
    />
  </span>
</template>

<style scoped>
.metric-baseline {
  display: inline-flex;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
  font-weight: var(--font-weight-medium);
  gap: var(--numbers-2);
  letter-spacing: normal;
  text-transform: none;
  white-space: nowrap;
}

.delta.good {
  color: var(--content-positive);
}

.delta.bad {
  color: var(--content-negative);
}
</style>
