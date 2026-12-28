<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId } from "vue";

const props = withDefaults(
  defineProps<{
    align?: "left" | "right";
    maxVisibleItems?: number;
    scrollable?: boolean;
    /** Open over the anchor's own box instead of hanging below it. */
    inPlace?: boolean;
    /** Menu semantics for action menus; a disclosure panel drops them. */
    menu?: boolean;
  }>(),
  {
    align: "left",
    maxVisibleItems: 5,
    scrollable: true,
    inPlace: false,
    menu: true,
  }
);

const emit = defineEmits<{
  open: [];
  close: [];
}>();

const root = ref<HTMLElement | null>(null);
const panel = ref<HTMLElement | null>(null);
const open = ref(false);
const panelPosition = ref<{
  left: number | null;
  right: number | null;
  top: number;
  availableHeight: number | null;
}>({ left: 0, right: null, top: 0, availableHeight: null });
const id = `dropdown-${useId()}`;
const triggerId = `${id}-trigger`;
const headerId = `${id}-header`;
const menuId = `${id}-menu`;
let resizeObserver: ResizeObserver | null = null;
let contentObserver: MutationObserver | null = null;

const triggerAttrs = computed(() => ({
  id: triggerId,
  "aria-controls": menuId,
  "aria-expanded": open.value,
  ...(props.menu ? { "aria-haspopup": "menu" as const } : {}),
  "data-dropdown-trigger": "",
}));

const headerAttrs = computed(() => ({
  id: headerId,
  "aria-controls": menuId,
  "aria-expanded": open.value,
}));

const bodyStyle = computed(() =>
  props.scrollable && !props.inPlace
    ? {
        maxHeight: `${props.maxVisibleItems * 2.75}rem`,
      }
    : undefined
);

const panelStyle = computed(() => ({
  left: panelPosition.value.left === null ? "auto" : `${panelPosition.value.left}px`,
  right: panelPosition.value.right === null ? "auto" : `${panelPosition.value.right}px`,
  top: `${panelPosition.value.top}px`,
  maxHeight:
    panelPosition.value.availableHeight === null
      ? undefined
      : `${panelPosition.value.availableHeight}px`,
}));

function triggerElement(): HTMLElement | null {
  return root.value?.querySelector<HTMLElement>("[data-dropdown-trigger]") ?? null;
}

/**
 * The box the menu lines up with. Triggers are often wrapped in the frame that
 * actually reads as the control — a legend frame, a chart corner bar — and the
 * menu should hang off that border rather than off the chevron inside it.
 */
function anchorElement(): HTMLElement | null {
  const trigger = triggerElement();
  return trigger?.closest<HTMLElement>("[data-dropdown-anchor]") ?? trigger;
}

function panelNaturalHeight(el: HTMLElement): number {
  const style = window.getComputedStyle(el);
  const border =
    (Number.parseFloat(style.borderTopWidth) || 0) +
    (Number.parseFloat(style.borderBottomWidth) || 0);
  const body = el.querySelector<HTMLElement>(".dropdown-body");
  return body ? body.offsetTop + body.scrollHeight + border : el.scrollHeight;
}

function findScrollParent(el: HTMLElement): HTMLElement | null {
  let node = el.parentElement;
  while (node && node !== document.body) {
    const overflowY = window.getComputedStyle(node).overflowY;
    if ((overflowY === "auto" || overflowY === "scroll") && node.scrollHeight > node.clientHeight) {
      return node;
    }
    node = node.parentElement;
  }
  return document.scrollingElement instanceof HTMLElement ? document.scrollingElement : null;
}

/**
 * Scroll just enough when an in-place legend opens near the bottom of the
 * viewport so the panel stays anchored to the plot corner instead of floating
 * detached above the chart.
 */
function scrollInPlaceAnchorIntoView() {
  if (!props.inPlace || !open.value || !panel.value) return;
  const anchor = anchorElement();
  if (!anchor) return;
  const viewportPadding = 16;
  const topClearance = 76;
  const anchorRect = anchor.getBoundingClientRect();
  const natural = panelNaturalHeight(panel.value);
  const overflow = anchorRect.top + natural - (window.innerHeight - viewportPadding);
  if (overflow <= 0) return;
  const scroller = findScrollParent(anchor);
  if (!scroller) return;
  const maxScrollDown = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop;
  const safeShift = Math.max(0, anchorRect.top - topClearance);
  const delta = Math.min(overflow, maxScrollDown, safeShift);
  if (delta > 0) scroller.scrollTop += delta;
}

function positionPanel() {
  if (!open.value || !panel.value) return;
  const anchor = anchorElement();
  if (!anchor) return;

  const viewportPadding = 16;
  const gap = 8;
  const anchorRect = anchor.getBoundingClientRect();
  // Fixed panels are laid out against the viewport, which excludes a classic
  // page scrollbar; `innerWidth` covers environments without a layout box.
  const viewportWidth = document.documentElement.clientWidth || window.innerWidth;
  let top = props.inPlace ? anchorRect.top : anchorRect.bottom + gap;
  // An in-place panel replaces its anchor's corner: grow it over the frame border
  // so one edge shows instead of the panel and the frame drawing two.
  let edgeBleed = 0;
  if (props.inPlace) {
    const frame = anchor.parentElement;
    const frameStyle = frame ? window.getComputedStyle(frame) : null;
    if (frameStyle) {
      top -= Number.parseFloat(frameStyle.borderTopWidth) || 0;
      edgeBleed = Number.parseFloat(frameStyle.borderRightWidth) || 0;
    }
  }
  if (props.inPlace) {
    // Fallback when no scroll room remains: lift just enough to fit header + body.
    const natural = panelNaturalHeight(panel.value);
    const maxTop =
      window.innerHeight -
      viewportPadding -
      Math.min(natural, window.innerHeight - viewportPadding * 2);
    top = Math.max(viewportPadding, Math.min(top, maxTop));
  } else {
    // Flip above the anchor when the menu would run off the bottom of the viewport
    // and there is room above it.
    const natural = panel.value.offsetHeight;
    const below = anchorRect.bottom + gap + natural;
    const fitsBelow = below <= window.innerHeight - viewportPadding;
    const above = anchorRect.top - gap - natural;
    if (!fitsBelow && above >= viewportPadding) top = above;
  }
  const availableHeight = Math.max(0, window.innerHeight - top - viewportPadding);

  const panelWidth = panel.value.offsetWidth;

  if (props.align === "right") {
    // Pinned to the anchor's right edge rather than derived from the measured
    // width: the panel is still collapsed when it is measured, so its scrollbar
    // shows and pushes the menu clear of the edge it should line up with. The
    // width only comes back in to keep a wide panel on screen.
    const maxRight = Math.max(viewportPadding, viewportWidth - panelWidth - viewportPadding);
    const right = Math.min(
      Math.max(viewportWidth - anchorRect.right - edgeBleed, viewportPadding),
      maxRight
    );
    panelPosition.value = { left: null, right, top, availableHeight };
    return;
  }

  const maxLeft = Math.max(viewportPadding, viewportWidth - panelWidth - viewportPadding);
  const left = Math.min(Math.max(anchorRect.left, viewportPadding), maxLeft);

  panelPosition.value = { left, right: null, top, availableHeight };
}

let positionFrame = 0;

/** Coalesce scroll/resize bursts into one layout read per frame. */
function schedulePosition() {
  if (positionFrame) return;
  positionFrame = requestAnimationFrame(() => {
    positionFrame = 0;
    positionPanel();
  });
}

function stopObserving() {
  resizeObserver?.disconnect();
  resizeObserver = null;
  contentObserver?.disconnect();
  contentObserver = null;
}

function startObserving() {
  stopObserving();
  if (!panel.value || !props.inPlace) return;
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(() => positionPanel());
    resizeObserver.observe(panel.value);
  }
  if (typeof MutationObserver !== "undefined") {
    // Content can grow inside a panel already capped by the viewport, which
    // does not change its box size, so watch the subtree as well.
    contentObserver = new MutationObserver(() => positionPanel());
    contentObserver.observe(panel.value, { childList: true, subtree: true, characterData: true });
  }
}

function cancelPositionFrame() {
  if (!positionFrame) return;
  cancelAnimationFrame(positionFrame);
  positionFrame = 0;
}

function attachListeners() {
  document.addEventListener("pointerdown", onPointerDown);
  document.addEventListener("keydown", onKeydown);
  window.addEventListener("resize", positionPanel);
  window.addEventListener("scroll", schedulePosition, true);
}

function detachListeners() {
  cancelPositionFrame();
  document.removeEventListener("pointerdown", onPointerDown);
  document.removeEventListener("keydown", onKeydown);
  window.removeEventListener("resize", positionPanel);
  window.removeEventListener("scroll", schedulePosition, true);
}

function toggle(event?: Event) {
  event?.stopPropagation();
  if (open.value) close({ restoreFocus: props.inPlace });
  else {
    panelPosition.value = { left: 0, right: null, top: 0, availableHeight: null };
    open.value = true;
    emit("open");
    attachListeners();
    void nextTick(() => {
      scrollInPlaceAnchorIntoView();
      positionPanel();
      startObserving();
    });
  }
}

function close(options: { restoreFocus?: boolean; commitFocus?: boolean } = {}) {
  if (!open.value) return;
  if (options.commitFocus !== false) {
    // Removing the panel would skip the blur that commits a typed date.
    const active = document.activeElement;
    if (active instanceof HTMLElement && panel.value?.contains(active)) active.blur();
  }
  open.value = false;
  stopObserving();
  detachListeners();
  emit("close");
  if (options.restoreFocus) {
    void nextTick(() => triggerElement()?.focus());
  }
}

function onPointerDown(event: PointerEvent) {
  if (root.value && !root.value.contains(event.target as Node)) close();
}

function menuItems(): HTMLElement[] {
  if (!panel.value) return [];
  return Array.from(panel.value.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)'));
}

function onKeydown(event: KeyboardEvent) {
  if (!open.value) return;
  if (event.key === "Escape") {
    event.preventDefault();
    // Escape cancels an uncommitted edit instead of committing it.
    close({ restoreFocus: true, commitFocus: false });
    return;
  }
  if (!props.menu) return;
  if (
    event.key !== "ArrowDown" &&
    event.key !== "ArrowUp" &&
    event.key !== "Home" &&
    event.key !== "End"
  ) {
    return;
  }
  const items = menuItems();
  if (items.length === 0) return;
  event.preventDefault();
  const current = items.indexOf(document.activeElement as HTMLElement);
  if (event.key === "Home") {
    items[0].focus();
  } else if (event.key === "End") {
    items[items.length - 1].focus();
  } else {
    const step = event.key === "ArrowDown" ? 1 : -1;
    const next =
      current === -1
        ? step > 0
          ? 0
          : items.length - 1
        : (current + step + items.length) % items.length;
    items[next].focus();
  }
}

onBeforeUnmount(() => {
  stopObserving();
  detachListeners();
});

defineExpose({ close, open });
</script>

<template>
  <div ref="root" class="dropdown-menu">
    <slot
      name="trigger"
      :open="open"
      :toggle="toggle"
      :trigger-attrs="triggerAttrs"
      :in-panel="false"
    />

    <Transition name="dropdown">
      <div
        v-if="open"
        ref="panel"
        :id="menuId"
        class="dropdown-panel"
        :class="[`align-${align}`, { 'in-place': inPlace }]"
        :style="panelStyle"
        :role="menu ? 'menu' : 'group'"
        :aria-labelledby="inPlace ? headerId : triggerId"
      >
        <!-- An in-place panel is titled by the trigger slot itself. -->
        <slot
          v-if="inPlace"
          name="trigger"
          :open="open"
          :toggle="toggle"
          :trigger-attrs="headerAttrs"
          :in-panel="true"
        />
        <div class="dropdown-body" :class="{ scrollable }" :style="bodyStyle">
          <slot :close="close" />
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.dropdown-menu {
  position: relative;
  display: inline-flex;
  min-width: 0;
}

.dropdown-panel {
  position: fixed;
  z-index: 1002;
  display: flex;
  width: max-content;
  max-width: calc(100vw - var(--numbers-32));
  flex-direction: column;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  box-shadow: var(--shadow-large);
  overflow-x: hidden;
}

.dropdown-body {
  min-width: 0;
  max-height: inherit;
  overflow-x: hidden;
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
  scrollbar-width: thin;
}

.dropdown-body::-webkit-scrollbar {
  width: var(--numbers-11);
}

.dropdown-body::-webkit-scrollbar-track {
  background: var(--scrollbar-track);
}

.dropdown-body::-webkit-scrollbar-thumb {
  border: var(--stroke-width-lg) solid transparent;
  border-radius: var(--radius-lg);
  background: var(--scrollbar-thumb);
  background-clip: content-box;
}

.dropdown-body::-webkit-scrollbar-thumb:hover {
  background-color: var(--scrollbar-thumb-hover);
}

.dropdown-body:not(.scrollable) {
  overflow-y: auto;
}

.dropdown-body.scrollable {
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
}

.dropdown-panel.in-place {
  overflow: hidden;
}

.dropdown-panel.in-place .dropdown-body {
  min-height: 0;
  max-height: none;
  flex: 1 1 auto;
}

.dropdown-enter-active,
.dropdown-leave-active {
  transition:
    opacity 0.15s ease,
    transform 0.15s ease;
}

.dropdown-enter-from,
.dropdown-leave-to {
  opacity: 0;
  transform: translateY(-0.35rem);
}
</style>
