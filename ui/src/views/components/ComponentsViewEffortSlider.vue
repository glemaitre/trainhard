<script setup lang="ts">
import { ref } from "vue";
import EffortSlider from "../../components/EffortSlider.vue";
import { effortLevels } from "../../lib/effort";

const kjLevel = ref(1000);
const kgLevel = ref(5);
const disabledLevel = ref(0);

const kjLevels = effortLevels(2300, false);
const kgLevels = effortLevels(35, true);
</script>

<template>
  <section class="playground">
    <h2>Effort slider</h2>
    <div class="example">
      <span>Kilojoules, levels above 1,500 kJ hatched</span>
      <EffortSlider v-model="kjLevel" :levels="kjLevels" :max-value="1500" />
    </div>
    <div class="example">
      <span>Per kilogram, levels above 20 kJ/kg hatched</span>
      <EffortSlider
        v-model="kgLevel"
        :levels="kgLevels"
        :max-value="20"
        per-kg
        color="var(--data-sky)"
      />
    </div>
    <div class="example">
      <span>Disabled with a hint</span>
      <EffortSlider
        v-model="disabledLevel"
        :levels="kjLevels"
        :max-value="2300"
        disabled
        hint="Clear the selected range to set an effort level"
      />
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
  width: var(--numbers-128);
  flex-direction: column;
  gap: var(--numbers-8);
}

h2 {
  margin: 0;
}
</style>
