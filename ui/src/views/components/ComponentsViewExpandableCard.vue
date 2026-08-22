<script setup lang="ts">
import { ref } from "vue";
import ExpandableCard from "../../components/ExpandableCard.vue";

const period = ref("3m");
</script>

<template>
  <section class="playground">
    <h2>Static card</h2>
    <ExpandableCard title="Performance settings" icon="fa-solid fa-bolt">
      <p>Always-visible body. No See more control when the extra pane is unused.</p>
    </ExpandableCard>

    <h2>Actions and title extra</h2>
    <ExpandableCard title="Performance manager" icon="fa-solid fa-chart-line">
      <template #title-extra>
        <i class="fa-solid fa-circle-info extra" aria-hidden="true" />
      </template>
      <template #actions>
        <label class="pmc-period">
          <span class="pmc-period-label">Window</span>
          <select v-model="period" class="pmc-period-select">
            <option value="3m">Last 3 months</option>
            <option value="6m">Last 6 months</option>
          </select>
        </label>
      </template>
      <p>Header actions sit on the right. Title extras sit next to the title.</p>
    </ExpandableCard>

    <h2>Expandable details</h2>
    <ExpandableCard title="Checks" icon="fa-solid fa-list-check">
      <p>Summary stays visible.</p>
      <template #expandableContent>
        <p>Secondary details appear after See more.</p>
      </template>
    </ExpandableCard>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  padding: 1.5rem 0 2.5rem;
  color: var(--content-primary);
  gap: 1rem;
}

h2 {
  margin: 0.75rem 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}

.extra {
  color: var(--content-tertiary);
}
</style>
