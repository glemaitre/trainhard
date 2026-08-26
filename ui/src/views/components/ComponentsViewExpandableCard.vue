<script setup lang="ts">
import { ref } from "vue";
import ExpandableCard from "../../components/ExpandableCard.vue";
import MenuSelect from "../../components/MenuSelect.vue";
import ResizablePlot from "../../components/ResizablePlot.vue";

const period = ref("3m");
const periodOptions = [
  { value: "3m", label: "Last 3 months" },
  { value: "6m", label: "Last 6 months" },
];
</script>

<template>
  <section class="playground">
    <h2>Static card</h2>
    <ExpandableCard title="Performance settings" icon="fa-solid fa-bolt">
      <p>Always-visible body. No See more control when the extra pane is unused.</p>
    </ExpandableCard>

    <h2>Actions and title extra</h2>
    <ExpandableCard title="Performance manager" icon="fa-solid fa-chart-line">
      <template #title-extra>
        <i class="fa-solid fa-circle-info extra" aria-hidden="true" />
      </template>
      <template #actions>
        <MenuSelect v-model="period" label="Window" :options="periodOptions" />
      </template>
      <p>Header actions sit on the right. Title extras sit next to the title.</p>
    </ExpandableCard>

    <h2>Expandable details</h2>
    <ExpandableCard title="Checks" icon="fa-solid fa-list-check">
      <p>Summary stays visible.</p>
      <template #expandableContent>
        <p>Secondary details appear after See more.</p>
      </template>
    </ExpandableCard>

    <h2>Resizable plot</h2>
    <ExpandableCard title="Plot" icon="fa-solid fa-chart-area">
      <ResizablePlot storage-key="components-demo">
        <div class="resizable-body">Drag the handle below to resize, double-click to reset.</div>
      </ResizablePlot>
      <template #expandableContent>
        <ResizablePlot storage-key="components-demo-details">
          <div class="resizable-body">A plot in the details pane resizes on its own.</div>
        </ResizablePlot>
      </template>
    </ExpandableCard>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-16);
}

h2 {
  margin: var(--numbers-12) 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}

.extra {
  color: var(--content-tertiary);
}

.resizable-body {
  display: flex;
  height: var(--chart-height, 200px);
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-md) dashed var(--border-primary);
  border-radius: var(--radius-md);
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}
</style>
