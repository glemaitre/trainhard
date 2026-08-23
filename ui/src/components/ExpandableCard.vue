<script setup lang="ts">
import { computed, ref, useSlots, watch } from "vue";

const {
  title,
  icon,
  isExpandable = true,
  hideToggleButton = false,
  flush = false,
} = defineProps<{
  title: string;
  icon: string;
  isExpandable?: boolean;
  hideToggleButton?: boolean;
  /** Drop inner-pane padding (maps, edge-to-edge tables). */
  flush?: boolean;
}>();

const emit = defineEmits<{
  expanded: [isExpanded: boolean];
}>();

const slots = useSlots();
const isExpanded = ref(false);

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
      <div class="title">
        <i class="title-icon" :class="icon" aria-hidden="true" />
        <span class="title-text">
          <span>{{ title }}</span>
          <slot name="title-extra" />
        </span>
      </div>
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

    <button v-if="showToggle" type="button" class="more" @click="toggle">
      <span>{{ isExpanded ? "See less" : "See more" }}</span>
      <i class="fa-solid fa-chevron-right" :class="{ open: isExpanded }" aria-hidden="true" />
    </button>
  </section>
</template>

<style scoped>
.expandable-card {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  padding: 0.25rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-tertiary);
  gap: 0.5rem;
}

.header {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  padding: 0.25rem 1rem;
  gap: 0.75rem;
}

.title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 1rem;
}

.title-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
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
  gap: 0.5rem;
}

.actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 0.5rem;
}

.pane {
  min-height: 0;
  flex: 1 1 auto;
  padding: 1rem 1.1rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-card);
}

.pane.flush {
  overflow: hidden;
  padding: 0;
}

.more {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  padding: 0.15rem 0;
  border: none;
  margin-left: 1rem;
  background: transparent;
  color: var(--content-brand);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-supporting);
}

.more:hover {
  color: var(--content-brand-strong);
}

.more i {
  margin-left: 0.5rem;
  font-size: var(--text-size-tiny);
  transition: transform 0.2s ease-in-out;
}

.more i.open {
  transform: rotate(90deg);
}

.inner {
  display: grid;
  overflow: hidden;
  grid-template-rows: 1fr;
}

.wrapper {
  display: flex;
  overflow: hidden;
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
