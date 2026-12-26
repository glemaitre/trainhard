<script setup lang="ts">
import { computed, useSlots } from "vue";
import type { TemplateGroup, BlockLayout, BlockLayoutNode } from "../lib/api";
import {
  blockLayoutShade,
  flattenBlockLayout,
  powerTargetLabel,
  stepDurationS,
  stepPctFtp,
} from "../lib/blockLayout";
import { templateGroupColor } from "../lib/templateGroups";

const props = defineProps<{
  blockLayout: BlockLayout;
  group?: TemplateGroup | null;
  ftpWatts?: number | null;
  mapWatts?: number | null;
  perKg?: boolean;
  weightKg?: number | null;
  showTrailer?: boolean;
}>();

defineSlots<{
  node(props: { node: BlockLayoutNode; index: number }): unknown;
  trailer(): unknown;
}>();

const slots = useSlots();
const lastIndex = computed(() => props.blockLayout.nodes.length - 1);

const color = computed(() => templateGroupColor(props.group) ?? "var(--color-brand)");

/** Vertical profile of one top-level block: repeats unroll so a 4× block
 * shows its pattern four times. Height tracks duration, shade tracks intensity. */
function powerSegments(node: BlockLayoutNode) {
  return flattenBlockLayout([node]).map((step) => {
    const pct = stepPctFtp(step, props.ftpWatts, props.mapWatts);
    const grow = Math.max(1, stepDurationS(step));
    const title = powerTargetLabel(
      step.power,
      props.ftpWatts,
      props.mapWatts,
      props.perKg,
      props.weightKg
    );
    if (pct == null) return { title, class: { free: true }, style: { flexGrow: grow } };
    return {
      title,
      class: { free: false },
      style: {
        flexGrow: grow,
        background: color.value,
        opacity: blockLayoutShade(pct),
      },
    };
  });
}
</script>

<template>
  <div class="timeline">
    <template v-for="(node, index) in blockLayout.nodes" :key="index">
      <span class="power-profile" :class="{ last: index === lastIndex }" aria-hidden="true">
        <span
          v-for="(segment, segmentIndex) in powerSegments(node)"
          :key="segmentIndex"
          class="power-bar"
          :class="segment.class"
          :style="segment.style"
          :title="segment.title"
        />
      </span>
      <slot name="node" :node="node" :index="index" />
    </template>
    <template v-if="showTrailer && slots.trailer">
      <span class="power-profile trailer" aria-hidden="true">
        <span class="power-bar free" />
      </span>
      <slot name="trailer" />
    </template>
  </div>
</template>

<style scoped>
.timeline {
  display: grid;
  min-width: 0;
  column-gap: var(--numbers-10);
  grid-template-columns: var(--numbers-10) 1fr;
}

.timeline > :not(.power-profile) {
  margin-block: calc(var(--numbers-10) / 2);
}

.power-profile {
  display: flex;
  overflow: hidden;
  flex-direction: column;
}

.power-profile:first-child,
.power-profile.trailer {
  border-top-left-radius: var(--radius-sm);
  border-top-right-radius: var(--radius-sm);
}

.power-profile.last,
.power-profile.trailer {
  border-bottom-left-radius: var(--radius-sm);
  border-bottom-right-radius: var(--radius-sm);
}

.power-bar {
  min-height: var(--numbers-1);
  flex-basis: 0;
}

.power-bar.free {
  background: repeating-linear-gradient(
    -45deg,
    var(--background-tertiary),
    var(--background-tertiary) var(--numbers-4),
    var(--border-secondary) var(--numbers-4),
    var(--border-secondary) var(--numbers-8)
  );
}
</style>
