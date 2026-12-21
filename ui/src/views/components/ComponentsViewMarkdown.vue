<script setup lang="ts">
import { ref } from "vue";
import MarkdownNote from "../../components/MarkdownNote.vue";

const draft = ref(
  "Hold **Z2** on the climbs.\n\n- Last interval is optional\n- Sip early\n\nSee [the plan](https://example.com)."
);
</script>

<template>
  <section class="playground">
    <h2>Markdown note</h2>
    <p>Minimal formatting stored as markdown. The same field is the session description.</p>
    <div class="grid">
      <div>
        <h3>Editing</h3>
        <MarkdownNote v-model="draft" editing aria-label="Playground description" />
      </div>
      <div>
        <h3>Read</h3>
        <MarkdownNote :model-value="draft" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.playground {
  display: grid;
  gap: var(--numbers-16);
}

h2,
h3,
p {
  margin: 0;
}

h2 {
  font-size: var(--text-size-section-title);
}

h3 {
  margin-bottom: var(--numbers-8);
  font-size: var(--text-size-card-title);
}

p {
  color: var(--content-secondary);
}

.grid {
  display: grid;
  gap: var(--numbers-20);
  grid-template-columns: repeat(auto-fit, minmax(var(--numbers-128), 1fr));
}
</style>
