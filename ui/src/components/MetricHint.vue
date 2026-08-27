<script setup lang="ts">
import { computed } from "vue";
import { IF_DEFINITION, TSS_DEFINITION } from "../lib/trainingLoad";
import FloatingTooltip from "./FloatingTooltip.vue";

const { metric } = defineProps<{ metric: "tss" | "if" }>();

const label = computed(() => (metric === "tss" ? "TSS" : "IF"));
const hint = computed(() => (metric === "tss" ? TSS_DEFINITION : IF_DEFINITION));
</script>

<template>
  <FloatingTooltip :text="hint" placement="bottom" class="metric-hint">
    <template #default="{ tooltipId }">
      <button
        type="button"
        class="info"
        :aria-label="`${label} definition`"
        :aria-describedby="tooltipId"
      >
        <i class="fa-solid fa-circle-info" aria-hidden="true" />
      </button>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
.metric-hint {
  align-items: center;
  justify-content: center;
}

.info {
  display: grid;
  padding: 0;
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: help;
  font-size: inherit;
  line-height: var(--line-height-none);
  place-items: center;
}

.info i {
  display: block;
  line-height: var(--line-height-none);
}

.info:hover,
.info:focus-visible {
  color: var(--color-brand);
  outline: none;
}
</style>
