import { computed, onBeforeUnmount, ref, watch } from "vue";

export type ChartRange = { start: number; end: number };
type Cursor = "start" | "end";

type Options = {
  overlay: () => HTMLElement | null;
  selectable: () => boolean;
  axisSpan: () => number;
  bounds: () => ChartRange;
  effectiveRange: () => ChartRange;
  timeAtRatio: (ratio: number) => number;
  moveCursor: (which: Cursor, time: number) => void;
  commitRange: (range: ChartRange) => void;
  onCursorEnd?: () => void;
  onBrushActivate: () => void;
};

const BRUSH_THRESHOLD_PX = 4;

/** Shared pointer state for cursor handles and click-drag interval brushes. */
export function useChartRangeDrag(options: Options) {
  const dragging = ref<Cursor | null>(null);
  const brushRange = ref<ChartRange | null>(null);
  const pendingBrush = ref(false);
  const brushing = computed(() => brushRange.value !== null);
  const gestureActive = computed(
    () => dragging.value !== null || pendingBrush.value || brushing.value
  );
  const displayRange = computed(() => brushRange.value ?? options.effectiveRange());

  let gesture: "cursor" | "brush" | null = null;
  let pointerGesture = false;
  let activePointerId: number | null = null;
  let captureTarget: HTMLElement | null = null;
  let anchorClientX = 0;
  let anchorRatio = 0;

  function matchesPointer(event: Event): boolean {
    if (!gesture) return false;
    if (!pointerGesture) return !("pointerId" in event);
    return "pointerId" in event && event.pointerId === activePointerId;
  }

  function cancel() {
    const target = captureTarget;
    const pointerId = activePointerId;
    gesture = null;
    dragging.value = null;
    pendingBrush.value = false;
    brushRange.value = null;
    pointerGesture = false;
    activePointerId = null;
    captureTarget = null;
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("mouseup", onUp);
    window.removeEventListener("pointercancel", onCancel);
    window.removeEventListener("lostpointercapture", onCancel);
    window.removeEventListener("blur", onCancel);
    window.removeEventListener("keydown", onKeydown);
    if (target && pointerId !== null && target.hasPointerCapture?.(pointerId)) {
      target.releasePointerCapture(pointerId);
    }
  }

  function listen(event: PointerEvent | MouseEvent) {
    pointerGesture = "pointerId" in event;
    activePointerId = pointerGesture ? (event as PointerEvent).pointerId : null;
    captureTarget = event.currentTarget as HTMLElement | null;
    window.addEventListener("pointermove", onMove);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("mouseup", onUp);
    window.addEventListener("pointercancel", onCancel);
    window.addEventListener("lostpointercapture", onCancel);
    window.addEventListener("blur", onCancel);
    window.addEventListener("keydown", onKeydown);
    if (pointerGesture && activePointerId !== null) {
      try {
        captureTarget?.setPointerCapture?.(activePointerId);
      } catch {
        // Synthetic pointer events have no active browser pointer to capture.
      }
    }
  }

  function startDrag(which: Cursor, event: PointerEvent | MouseEvent) {
    if ("button" in event && event.button !== 0) return;
    event.preventDefault();
    event.stopPropagation();
    if (gesture || !options.selectable() || options.axisSpan() <= 0) return;
    cancel();
    gesture = "cursor";
    dragging.value = which;
    listen(event);
  }

  function startBrush(event: PointerEvent | MouseEvent) {
    if ("button" in event && event.button !== 0) return;
    if (gesture || !options.selectable() || options.axisSpan() <= 0) return;
    const rect = options.overlay()?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return;
    if (
      event.clientX < rect.left ||
      event.clientX > rect.left + rect.width ||
      event.clientY < rect.top ||
      event.clientY > rect.top + rect.height
    ) {
      return;
    }
    event.preventDefault();
    cancel();
    gesture = "brush";
    pendingBrush.value = true;
    anchorClientX = event.clientX;
    anchorRatio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    listen(event);
  }

  function ratioAt(clientX: number): number | null {
    const rect = options.overlay()?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return null;
    return Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
  }

  function updateBrush(clientX: number) {
    const currentRatio = ratioAt(clientX);
    if (currentRatio === null) return;
    const anchorTime = options.timeAtRatio(anchorRatio);
    const currentTime = options.timeAtRatio(currentRatio);
    const { start: viewStart, end: viewEnd } = options.bounds();
    const viewSpan = Math.max(0, viewEnd - viewStart);
    const minSpan = Math.min(Math.max(1, viewSpan * 0.005), viewSpan);
    const clamp = (value: number) => Math.max(viewStart, Math.min(viewEnd, value));
    let lo = clamp(Math.min(anchorTime, currentTime));
    let hi = clamp(Math.max(anchorTime, currentTime));
    if (hi - lo < minSpan) {
      if (currentRatio >= anchorRatio) {
        hi = Math.min(viewEnd, lo + minSpan);
        lo = Math.max(viewStart, hi - minSpan);
      } else {
        lo = Math.max(viewStart, hi - minSpan);
        hi = Math.min(viewEnd, lo + minSpan);
      }
    }
    brushRange.value = { start: lo, end: hi };
  }

  function onMove(event: PointerEvent | MouseEvent) {
    if (!matchesPointer(event)) return;
    if (gesture === "cursor" && dragging.value) {
      const ratio = ratioAt(event.clientX);
      if (ratio !== null) options.moveCursor(dragging.value, options.timeAtRatio(ratio));
      return;
    }
    if (gesture !== "brush" || !pendingBrush.value) return;
    if (!brushRange.value && Math.abs(event.clientX - anchorClientX) < BRUSH_THRESHOLD_PX) return;
    if (!brushRange.value) options.onBrushActivate();
    updateBrush(event.clientX);
  }

  function onUp(event: PointerEvent | MouseEvent) {
    if (!matchesPointer(event)) return;
    const wasCursor = gesture === "cursor";
    const range = gesture === "brush" ? brushRange.value : null;
    cancel();
    if (range) options.commitRange(range);
    else if (wasCursor) options.onCursorEnd?.();
  }

  function onCancel(event: Event) {
    if (event.type === "blur" || matchesPointer(event)) cancel();
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key !== "Escape") return;
    event.preventDefault();
    cancel();
  }

  watch(
    () => options.selectable(),
    (selectable) => {
      if (!selectable) cancel();
    }
  );
  onBeforeUnmount(cancel);

  return {
    dragging,
    brushRange,
    brushing,
    gestureActive,
    displayRange,
    startDrag,
    startBrush,
    cancel,
  };
}
