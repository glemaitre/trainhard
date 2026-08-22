<script setup lang="ts">
import { computed, ref, toRef, useSlots, watch } from "vue";
import {
  MAX_CARD_HEIGHT,
  MIN_CARD_HEIGHT,
  useStoredCardHeight,
} from "../composables/useStoredCardHeight";

const {
  title,
  icon,
  isExpandable = true,
  hideToggleButton = false,
  flush = false,
  resizable = false,
  resizeKey = undefined,
} = defineProps<{
  title: string;
  icon: string;
  isExpandable?: boolean;
  hideToggleButton?: boolean;
  /** Drop inner-pane padding (maps, edge-to-edge tables). */
  flush?: boolean;
  /** Show a drag handle that sets the pane's `--chart-height`. */
  resizable?: boolean;
  /** Storage key the dragged height is remembered under. */
  resizeKey?: string;
}>();

const emit = defineEmits<{
  expanded: [isExpanded: boolean];
}>();

const slots = useSlots();
const isExpanded = ref(false);
const pane = ref<HTMLElement | null>(null);

const { height, setHeight, reset: resetHeight } = useStoredCardHeight(toRef(() => resizeKey));

const paneStyle = computed(() =>
  height.value === null ? undefined : { "--chart-height": `${height.value}px` }
);

// Until the first drag the pane is on its responsive default, so the gesture
// starts from whatever it currently measures rather than a fixed number.
function currentHeight(): number {
  return height.value ?? Math.round(pane.value?.getBoundingClientRect().height || MIN_CARD_HEIGHT);
}

function onPointerDown(event: PointerEvent) {
  if (event.button !== 0) return;
  event.preventDefault();
  const startY = event.clientY;
  const startHeight = currentHeight();
  const target = event.currentTarget as HTMLElement;
  target.setPointerCapture?.(event.pointerId);

  const onMove = (move: PointerEvent) => setHeight(startHeight + (move.clientY - startY));
  const onUp = () => {
    target.removeEventListener("pointermove", onMove);
    target.removeEventListener("pointerup", onUp);
    target.removeEventListener("pointercancel", onUp);
  };

  target.addEventListener("pointermove", onMove);
  target.addEventListener("pointerup", onUp);
  target.addEventListener("pointercancel", onUp);
}

function onKeydown(event: KeyboardEvent) {
  const step = event.key === "ArrowUp" ? -32 : event.key === "ArrowDown" ? 32 : 0;
  if (step === 0) return;
  event.preventDefault();
  setHeight(currentHeight() + step);
}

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

    <div v-if="slots.default" ref="pane" class="pane" :class="{ flush }" :style="paneStyle">
      <slot />
    </div>

    <div
      v-if="resizable"
      class="resize-handle"
      role="separator"
      aria-orientation="horizontal"
      aria-label="Resize plot height"
      :aria-valuenow="height ?? undefined"
      :aria-valuemin="MIN_CARD_HEIGHT"
      :aria-valuemax="MAX_CARD_HEIGHT"
      tabindex="0"
      title="Drag to resize, double-click to reset"
      @pointerdown="onPointerDown"
      @dblclick="resetHeight"
      @keydown="onKeydown"
    >
      <span class="grip" aria-hidden="true" />
    </div>

    <div v-if="slots.expandableContent" class="expandable">
      <Transition name="expand">
        <div v-if="isExpanded" class="inner">
          <div class="wrapper">
            <div class="pane">
              <slot name="expandableContent" />
            </div>
          </div>
        </div>
      </Transition>

      <button v-if="isExpandable && !hideToggleButton" type="button" class="more" @click="toggle">
        <span>{{ isExpanded ? "See less" : "See more" }}</span>
        <i class="fa-solid fa-chevron-right" :class="{ open: isExpanded }" aria-hidden="true" />
      </button>
    </div>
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

.resize-handle {
  display: flex;
  height: 0.9rem;
  align-items: center;
  justify-content: center;
  cursor: ns-resize;
  touch-action: none;
}

.grip {
  width: 2.5rem;
  height: 3px;
  border-radius: var(--radius-sm);
  background: var(--border-primary);
  transition: background 0.15s ease;
}

.resize-handle:hover .grip,
.resize-handle:focus-visible .grip {
  background: var(--color-brand);
}

.resize-handle:focus-visible {
  border-radius: var(--radius-sm);
  outline: 2px solid var(--border-focus);
  outline-offset: -2px;
}

.more {
  display: inline-flex;
  align-items: center;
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
  margin-bottom: 0.5rem;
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
