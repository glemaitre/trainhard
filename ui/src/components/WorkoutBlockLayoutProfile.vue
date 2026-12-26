<script setup lang="ts">
import { computed } from "vue";
import type { TemplateGroup, BlockLayout } from "../lib/api";
import { blockLayoutShade, expandBlockLayout, powerTargetLabel } from "../lib/blockLayout";
import { templateGroupColor } from "../lib/templateGroups";

const props = defineProps<{
  blockLayout: BlockLayout;
  group?: TemplateGroup | null;
  ftpWatts?: number | null;
  mapWatts?: number | null;
  perKg?: boolean;
  weightKg?: number | null;
  totalDurationS?: number | null;
}>();

const steps = computed(() => {
  try {
    return expandBlockLayout(props.blockLayout, {
      ftpWatts: props.ftpWatts,
      mapWatts: props.mapWatts,
      totalDurationS: props.totalDurationS,
    });
  } catch {
    return [];
  }
});
const color = computed(() => templateGroupColor(props.group) ?? "var(--color-brand)");
</script>

<template>
  <div class="profile" role="img" aria-label="Workout power profile">
    <span
      v-for="(step, index) in steps"
      :key="index"
      class="block"
      :class="{ free: step.power.basis === 'free' }"
      :style="{
        flexGrow: step.duration_s,
        flexBasis: 0,
        background: color,
        opacity: blockLayoutShade(step.pct_ftp),
      }"
      :title="powerTargetLabel(step.power, ftpWatts, mapWatts, perKg, weightKg)"
    />
    <span v-if="!steps.length" class="empty" />
  </div>
</template>

<style scoped>
.profile {
  display: flex;
  overflow: hidden;
  height: var(--numbers-22);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
}

.block {
  min-width: var(--numbers-1);
}

.block.free {
  background: repeating-linear-gradient(
    -45deg,
    var(--background-tertiary),
    var(--background-tertiary) var(--numbers-4),
    var(--border-secondary) var(--numbers-4),
    var(--border-secondary) var(--numbers-8)
  );
  opacity: 1 !important;
}

.empty {
  flex: 1;
}
</style>
