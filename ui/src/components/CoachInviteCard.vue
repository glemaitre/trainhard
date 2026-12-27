<script setup lang="ts">
withDefaults(
  defineProps<{
    athleteName: string;
    canManageIntegrations?: boolean;
    headingTag?: "h1" | "h2" | "h3";
  }>(),
  { canManageIntegrations: false, headingTag: "h1" }
);
</script>

<template>
  <section class="coach-invite-card">
    <component :is="headingTag" :class="['title', `title-${headingTag}`]">
      {{ athleteName }} wants you as a coach
    </component>
    <p class="copy">You will be able to:</p>
    <ul class="abilities">
      <li>See rides, fitness, and recovery</li>
      <li>Plan workouts and edit thresholds</li>
      <li v-if="canManageIntegrations">Manage integrations</li>
    </ul>
    <slot />
  </section>
</template>

<style scoped>
.coach-invite-card {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);

  .title {
    margin: 0;
    letter-spacing: var(--tracking-tight);
  }

  .title-h1 {
    font-size: var(--text-size-page-title);
  }

  .title-h2,
  .title-h3 {
    font-size: var(--text-size-workout-title);
  }

  .copy {
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    line-height: var(--line-height-body);
  }

  .abilities {
    display: flex;
    flex-direction: column;
    padding-left: var(--numbers-20);
    margin: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-body);
    gap: var(--numbers-4);
  }
}
</style>
