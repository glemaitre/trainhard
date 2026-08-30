<script setup lang="ts">
import type { TemplateGroup, BlockLayout } from "../lib/api";
import BlockLayoutStepCard from "./BlockLayoutStepCard.vue";
import BlockLayoutTimeline from "./BlockLayoutTimeline.vue";
import ExpandableCard from "./ExpandableCard.vue";

defineProps<{
  blockLayout: BlockLayout;
  group?: TemplateGroup | null;
  ftpWatts?: number | null;
  mapWatts?: number | null;
}>();
</script>

<template>
  <BlockLayoutTimeline
    :block-layout="blockLayout"
    :group="group"
    :ftp-watts="ftpWatts"
    :map-watts="mapWatts"
  >
    <template #node="{ node }">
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
  </BlockLayoutTimeline>
</template>

<style scoped>
.repeat-count {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.repeat-steps {
  display: grid;
  gap: var(--numbers-10);
}
</style>
