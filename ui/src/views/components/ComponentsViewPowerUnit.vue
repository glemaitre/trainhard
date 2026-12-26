<script setup lang="ts">
import { ref } from "vue";
import PowerUnitToggle from "../../components/PowerUnitToggle.vue";

const perKg = ref(false);
const withoutWeight = ref(false);
</script>

<template>
  <section class="playground">
    <h2>Power unit</h2>
    <div class="example">
      <span>Current weight: 72.4 kg</span>
      <PowerUnitToggle v-model:per-kg="perKg" :weight-kg="72.4" />
    </div>
    <div class="example">
      <span>No weight set</span>
      <PowerUnitToggle v-model:per-kg="withoutWeight" :weight-kg="null" />
    </div>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--numbers-16);
}

.example {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-12);
}

h2 {
  margin: 0;
}
</style>
