<script setup lang="ts">
import { computed, ref, toRef } from "vue";
import {
  MAX_PLOT_HEIGHT,
  MIN_PLOT_HEIGHT,
  useStoredPlotHeight,
} from "../composables/useStoredPlotHeight";

const { storageKey = undefined, label = "Resize plot height" } = defineProps<{
  /** Key the dragged height is remembered under. Omit to forget on unmount. */
  storageKey?: string;
  label?: string;
}>();

const plot = ref<HTMLElement | null>(null);

const { height, setHeight, reset } = useStoredPlotHeight(toRef(() => storageKey));

const plotStyle = computed(() =>
  height.value === null ? undefined : { "--chart-height": `${height.value}px` }
);

// Until the first drag the plot is on its responsive default, so the gesture
// starts from whatever it currently measures rather than a fixed number.
function currentHeight(): number {
  return height.value ?? Math.round(plot.value?.getBoundingClientRect().height || MIN_PLOT_HEIGHT);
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
  if (event.key === "Home" || event.key === "Enter" || event.key === "Backspace") {
    event.preventDefault();
    reset();
    return;
  }
  const step = event.key === "ArrowUp" ? -32 : event.key === "ArrowDown" ? 32 : 0;
  if (step === 0) return;
  event.preventDefault();
  setHeight(currentHeight() + step);
}
</script>

<template>
  <div class="resizable-plot">
    <div ref="plot" class="plot" :style="plotStyle">
      <slot />
    </div>

    <div
      class="resize-handle"
      role="separator"
      aria-orientation="horizontal"
      :aria-label="label"
      :aria-valuenow="height ?? currentHeight()"
      :aria-valuemin="MIN_PLOT_HEIGHT"
      :aria-valuemax="MAX_PLOT_HEIGHT"
      tabindex="0"
      title="Drag to resize, double-click or press Enter to reset"
      @pointerdown="onPointerDown"
      @dblclick="reset"
      @keydown="onKeydown"
    >
      <span class="grip" aria-hidden="true" />
    </div>
  </div>
</template>

<style scoped>
.resizable-plot {
  display: flex;
  min-height: 0;
  flex-direction: column;
}

.plot {
  min-height: 0;
}

.resize-handle {
  display: flex;
  min-height: var(--numbers-24);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  cursor: ns-resize;
  touch-action: none;
}

.grip {
  width: var(--numbers-40);
  height: var(--numbers-1);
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
  outline: var(--stroke-width-lg) solid var(--border-focus);
  outline-offset: calc(var(--numbers-1) * -1);
}
</style>
