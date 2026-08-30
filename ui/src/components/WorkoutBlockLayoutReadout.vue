<script setup lang="ts">
import { computed } from "vue";
import type { TemplateGroup, BlockLayout, BlockLayoutNode } from "../lib/api";
import {
  blockLayoutShade,
  flattenBlockLayout,
  powerTargetLabel,
  stepDurationS,
  stepPctFtp,
} from "../lib/blockLayout";
import { templateGroupColor } from "../lib/templateGroups";
import BlockLayoutStepCard from "./BlockLayoutStepCard.vue";
import ExpandableCard from "./ExpandableCard.vue";

const props = defineProps<{
  blockLayout: BlockLayout;
  group?: TemplateGroup | null;
  ftpWatts?: number | null;
  mapWatts?: number | null;
}>();

const color = computed(() => templateGroupColor(props.group) ?? "var(--color-brand)");

function powerSegments(node: BlockLayoutNode) {
  return flattenBlockLayout([node]).map((step) => {
    const pct = stepPctFtp(step, props.ftpWatts, props.mapWatts);
    const grow = Math.max(1, stepDurationS(step));
    const title = powerTargetLabel(step.power);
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
    <template v-for="(node, nodeIndex) in blockLayout.nodes" :key="nodeIndex">
      <span class="power-profile" aria-hidden="true">
        <span
          v-for="(segment, segmentIndex) in powerSegments(node)"
          :key="segmentIndex"
          class="power-bar"
          :class="segment.class"
          :style="segment.style"
          :title="segment.title"
        />
      </span>

      <ExpandableCard
        v-if="node.type === 'repeat'"
        class="repeat-card"
        title="Repeated block"
        icon="fa-solid fa-repeat"
        :is-expandable="false"
        aria-label="Repeated block"
      >
        <template #actions>
          <span class="repeat-count">{{ node.count }} times</span>
        </template>
        <div class="repeat-steps">
          <template v-for="(step, childIndex) in node.nodes" :key="childIndex">
            <BlockLayoutStepCard
              v-if="step.type === 'step'"
              :step="step"
              :ftp-watts="ftpWatts"
              :map-watts="mapWatts"
              hide-actions
            />
          </template>
        </div>
      </ExpandableCard>

      <BlockLayoutStepCard
        v-else
        :step="node"
        :ftp-watts="ftpWatts"
        :map-watts="mapWatts"
        hide-actions
      />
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

.repeat-count {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.repeat-steps {
  display: grid;
  gap: var(--numbers-10);
}

.power-profile {
  display: flex;
  overflow: hidden;
  flex-direction: column;
}

.power-profile:first-child {
  border-top-left-radius: var(--radius-sm);
  border-top-right-radius: var(--radius-sm);
}

.power-profile:nth-last-child(2) {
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
