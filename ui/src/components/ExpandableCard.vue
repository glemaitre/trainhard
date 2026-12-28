<script setup lang="ts">
import { computed, ref, useSlots, watch } from "vue";

const {
  title,
  icon,
  isExpandable = true,
  hideToggleButton = false,
  flush = false,
  initiallyExpanded = false,
} = defineProps<{
  title: string;
  icon: string;
  isExpandable?: boolean;
  hideToggleButton?: boolean;
  /** Drop inner-pane padding (maps, edge-to-edge tables). */
  flush?: boolean;
  /** Open the extra pane on mount. Callers can still collapse it. */
  initiallyExpanded?: boolean;
}>();

const emit = defineEmits<{
  expanded: [isExpanded: boolean];
}>();

const slots = useSlots();
const isExpanded = ref(initiallyExpanded);

const showToggle = computed(
  () => Boolean(slots.expandableContent) && isExpandable && !hideToggleButton
);

function expand() {
  isExpanded.value = true;
}

function collapse() {
  isExpanded.value = false;
}

function toggle() {
  isExpanded.value = !isExpanded.value;
}

watch(isExpanded, (next) => {
  emit("expanded", next);
});

defineExpose({ expand, collapse });
</script>

<template>
  <section class="expandable-card">
    <header class="header">
      <h2 class="title">
        <i class="title-icon" :class="icon" aria-hidden="true" />
        <span class="title-text">
          <slot name="title">
            <span>{{ title }}</span>
          </slot>
          <slot name="title-extra" />
        </span>
      </h2>
      <div class="actions">
        <slot name="actions" />
      </div>
    </header>

    <div v-if="slots.prelude" class="pane">
      <slot name="prelude" />
    </div>

    <div v-if="slots.default" class="pane" :class="{ flush }">
      <slot />
    </div>

    <Transition name="expand">
      <div v-if="slots.expandableContent && isExpanded" class="inner">
        <div class="wrapper">
          <div class="pane">
            <slot name="expandableContent" />
          </div>
        </div>
      </div>
    </Transition>

    <button
      v-if="showToggle"
      type="button"
      class="more"
      :aria-expanded="isExpanded"
      @click="toggle"
    >
      <span class="label">
        <!-- Sizer holds the wider of the two labels so the chevron never shifts. -->
        <span class="sizer" aria-hidden="true">See more</span>
        <span class="text">{{ isExpanded ? "See less" : "See more" }}</span>
      </span>
      <i class="fa-solid fa-chevron-down" :class="{ open: isExpanded }" aria-hidden="true" />
    </button>
  </section>
</template>

<style scoped>
.expandable-card {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  padding: var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-tertiary);
  gap: var(--numbers-8);
}

.header {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  padding: var(--numbers-4) var(--numbers-16);
  gap: var(--numbers-12);
}

.title {
  display: flex;
  min-width: 0;
  align-items: center;
  margin: 0;
  gap: var(--numbers-16);
}

.title-icon {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  background: var(--background-brand-subtle);
  color: var(--content-brand);
  font-size: var(--text-size-base);
}

.title-text {
  display: flex;
  min-width: 0;
  align-items: center;
  color: var(--content-primary);
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-8);
}

.actions {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--numbers-8);
}

.actions :deep(.drag-grip) {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  cursor: grab;
  font: inherit;
  touch-action: none;
}

.actions :deep(.drag-grip:hover),
.actions :deep(.drag-grip:focus-visible) {
  box-shadow: var(--focus-ring);
  color: var(--content-brand);
  outline: none;
}

.actions :deep(.drag-grip:active),
.actions :deep(.drag-grip[aria-grabbed="true"]) {
  cursor: grabbing;
}

.pane {
  min-height: 0;
  flex: 1 1 auto;
  padding: var(--numbers-16) var(--numbers-18);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.pane.flush {
  overflow: hidden;
  padding: 0;
}

/* Chart wrappers bring their own frame; inside a card that second border is noise. */
.pane :deep(.pmc-chart.framed),
.pane :deep(.chart-frame),
.pane :deep(.metric-chart),
.pane :deep(.combined-chart) {
  padding: var(--numbers-8) 0;
  border: 0;
  border-radius: 0;
  background: transparent;
}

@media (width <= 800px) {
  .header {
    padding: var(--numbers-4) var(--numbers-10);
  }

  .pane {
    padding: var(--numbers-8) var(--numbers-4);
  }
}

.more {
  display: inline-flex;
  min-height: var(--numbers-24);
  align-items: center;
  align-self: flex-start;
  padding: var(--numbers-2) var(--numbers-4);
  border: none;
  margin-left: var(--numbers-16);
  background: transparent;
  color: var(--content-brand);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-supporting);
}

.more:hover {
  color: var(--content-brand-strong);
}

.more:focus-visible {
  border-radius: var(--radius-sm);
  box-shadow: var(--focus-ring);
  outline: none;
}

.label {
  display: grid;
  grid-template-areas: "label";
}

.label > * {
  grid-area: label;
}

.sizer {
  visibility: hidden;
}

.more i {
  margin-left: var(--numbers-8);
  font-size: var(--text-size-tiny);
  transition: transform 0.2s ease-in-out;
}

.more i.open {
  transform: rotate(180deg);
}

.inner {
  display: grid;
  grid-template-rows: 1fr;
}

.wrapper {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
}

.expand-enter-active,
.expand-leave-active {
  overflow: hidden;
  transition:
    grid-template-rows 0.2s ease-in-out,
    opacity 0.2s ease-in-out;
}

/* Clip only while collapsing so a sticky descendant can still reach the page. */
.expand-enter-active .wrapper,
.expand-leave-active .wrapper {
  overflow: hidden;
}

.expand-enter-from,
.expand-leave-to {
  grid-template-rows: 0fr;
  opacity: 0;
}

.expand-enter-to,
.expand-leave-from {
  grid-template-rows: 1fr;
  opacity: 1;
}
</style>
