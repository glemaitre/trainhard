<script setup lang="ts">
import {
  autoUpdate,
  flip,
  offset,
  shift,
  size,
  useFloating,
  type Placement,
  type Strategy,
} from "@floating-ui/vue";
import { computed, onBeforeUnmount, ref, useId, useTemplateRef, watch } from "vue";

const {
  placement = "bottom",
  enabled = true,
  strategy = "fixed",
  persist = false,
} = defineProps<{
  text?: string;
  placement?: Placement;
  enabled?: boolean;
  strategy?: Strategy;
  persist?: boolean;
}>();

defineSlots<{
  default(props: { tooltipId: string; isVisible: boolean }): unknown;
  tooltipContent?(): unknown;
}>();

const tooltipId = `floating-tooltip-${useId()}`;
const reference = useTemplateRef<HTMLElement>("reference");
const floating = useTemplateRef<HTMLDivElement>("floating");
const referenceHovered = ref(false);
const clicked = ref(false);
const referenceFocused = ref(false);
const floatingHovered = ref(false);
const gracePeriodActive = ref(false);
let gracePeriodTimeout: ReturnType<typeof setTimeout> | null = null;

const { floatingStyles } = useFloating(reference, floating, {
  placement,
  strategy,
  middleware: [
    offset(10),
    shift({ padding: 8 }),
    flip({
      crossAxis: false,
      fallbackAxisSideDirection: placement.startsWith("bottom") ? "end" : "start",
    }),
    size({
      padding: 8,
      apply({ availableWidth, availableHeight, elements }) {
        elements.floating.style.maxWidth = `min(24rem, 80dvw, ${Math.max(0, availableWidth)}px)`;
        elements.floating.style.maxHeight = `min(80dvh, ${Math.max(0, availableHeight)}px)`;
      },
    }),
  ],
  whileElementsMounted: autoUpdate,
});

const isVisible = computed(
  () =>
    enabled &&
    (referenceHovered.value ||
      referenceFocused.value ||
      clicked.value ||
      (persist && (floatingHovered.value || gracePeriodActive.value)))
);

function onReferenceClick() {
  if (!enabled) return;
  clicked.value = !clicked.value;
}

function onDocumentPointerDown(event: PointerEvent) {
  if (!clicked.value) return;
  const target = event.target as Node;
  if (reference.value?.contains(target) || floating.value?.contains(target)) return;
  clicked.value = false;
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key !== "Escape" || !isVisible.value) return;
  clicked.value = false;
  referenceHovered.value = false;
  referenceFocused.value = false;
  clearGracePeriod();
}

function detachDocumentListeners() {
  document.removeEventListener("pointerdown", onDocumentPointerDown);
  document.removeEventListener("keydown", onDocumentKeydown);
}

watch(
  () => enabled,
  (value) => {
    if (!value) clicked.value = false;
  }
);

watch(isVisible, (visible) => {
  if (visible) {
    document.addEventListener("pointerdown", onDocumentPointerDown);
    document.addEventListener("keydown", onDocumentKeydown);
  } else {
    detachDocumentListeners();
  }
});

onBeforeUnmount(() => {
  detachDocumentListeners();
  clearGracePeriod();
});

function clearGracePeriod() {
  if (gracePeriodTimeout) {
    clearTimeout(gracePeriodTimeout);
    gracePeriodTimeout = null;
  }
  gracePeriodActive.value = false;
}

function onReferenceEnter() {
  clearGracePeriod();
  referenceHovered.value = true;
}

function onReferenceLeave() {
  referenceHovered.value = false;
  if (!persist) return;
  gracePeriodActive.value = true;
  gracePeriodTimeout = setTimeout(clearGracePeriod, 150);
}

function onFocusOut(event: FocusEvent) {
  const next = event.relatedTarget;
  referenceFocused.value = next instanceof Node && reference.value?.contains(next) === true;
}
</script>

<template>
  <span
    ref="reference"
    class="floating-tooltip"
    @mouseenter="onReferenceEnter"
    @mouseleave="onReferenceLeave"
    @focusin="referenceFocused = true"
    @focusout="onFocusOut"
    @click="onReferenceClick"
  >
    <slot :tooltip-id="tooltipId" :is-visible="isVisible" />
    <Teleport to="body">
      <Transition name="floating-tooltip-fade">
        <div
          v-if="isVisible"
          :id="tooltipId"
          ref="floating"
          class="floating-tooltip-content"
          :style="floatingStyles"
          role="tooltip"
          @mouseenter="persist && (floatingHovered = true)"
          @mouseleave="persist && (floatingHovered = false)"
        >
          <slot v-if="$slots.tooltipContent" name="tooltipContent" />
          <template v-else>{{ text }}</template>
        </div>
      </Transition>
    </Teleport>
  </span>
</template>

<style scoped>
.floating-tooltip {
  display: inline-flex;
}

.floating-tooltip-content {
  z-index: 9000;
  overflow: auto;
  width: max-content;
  max-width: min(24rem, 80dvw);
  max-height: 80dvh;
  padding: var(--numbers-9) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  box-shadow: var(--shadow-popover);
  color: var(--content-secondary);
  font-size: var(--text-size-annotation);
  font-weight: var(--font-weight-normal);
  letter-spacing: normal;
  line-height: var(--line-height-copy);
  text-align: left;
  text-transform: none;
  white-space: normal;
}

.floating-tooltip-fade-enter-active,
.floating-tooltip-fade-leave-active {
  transition: opacity 0.12s ease;
}

.floating-tooltip-fade-enter-from,
.floating-tooltip-fade-leave-to {
  opacity: 0;
}
</style>
