<script setup lang="ts">
import { computed, useId } from "vue";
import { hasPositiveWeight } from "../lib/format";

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

const hintId = useId();
const hasWeight = computed(() => hasPositiveWeight(props.weightKg));
const activePerKg = computed(() => props.perKg && hasWeight.value);
</script>

<template>
  <div class="power-unit">
    <div
      class="segmented"
      role="group"
      aria-label="Power unit"
      :aria-describedby="hasWeight ? undefined : hintId"
    >
      <button
        type="button"
        class="segmented-btn"
        :class="{ active: !activePerKg }"
        :aria-pressed="!activePerKg"
        @click="emit('update:perKg', false)"
      >
        W
      </button>
      <button
        type="button"
        class="segmented-btn"
        :class="{ active: activePerKg }"
        :aria-pressed="activePerKg"
        :disabled="!hasWeight"
        @click="emit('update:perKg', true)"
      >
        W/kg
      </button>
    </div>
    <span v-if="!hasWeight" :id="hintId" class="hint">
      Set your weight in the profile to use W/kg
    </span>
  </div>
</template>

<style scoped>
.power-unit {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-6);
}

.hint {
  max-width: calc(var(--numbers-128) * 2);
  color: var(--content-tertiary);
  font-size: var(--text-size-annotation);
  line-height: var(--line-height-snug);
}
</style>
