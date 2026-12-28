<script setup lang="ts">
import { computed } from "vue";
import { hasPositiveWeight } from "../lib/format";
import FloatingTooltip from "./FloatingTooltip.vue";

const props = withDefaults(
  defineProps<{
    perKg: boolean;
    weightKg?: number | null;
  }>(),
  { weightKg: null }
);

const emit = defineEmits<{
  "update:perKg": [boolean];
}>();

const hasWeight = computed(() => hasPositiveWeight(props.weightKg));
const activePerKg = computed(() => props.perKg && hasWeight.value);
</script>

<template>
  <div class="power-unit">
    <div class="segmented" role="group" aria-label="Power unit">
      <button
        type="button"
        class="segmented-btn"
        :class="{ active: !activePerKg }"
        :aria-pressed="!activePerKg"
        @click="emit('update:perKg', false)"
      >
        W
      </button>
      <FloatingTooltip
        text="Set your weight in the profile to use W/kg"
        :enabled="!hasWeight"
        placement="top"
      >
        <template #default="{ tooltipId, isVisible }">
          <button
            type="button"
            class="segmented-btn"
            :class="{ active: activePerKg }"
            :aria-pressed="activePerKg"
            :aria-describedby="isVisible ? tooltipId : undefined"
            :aria-disabled="!hasWeight ? 'true' : undefined"
            @click="hasWeight && emit('update:perKg', true)"
          >
            W/kg
          </button>
        </template>
      </FloatingTooltip>
    </div>
  </div>
</template>

<style scoped>
.power-unit {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-6);
}

.power-unit :deep(.floating-tooltip) {
  display: inline-flex;
}

.power-unit :deep(.floating-tooltip .segmented-btn) {
  height: 100%;
}
</style>
