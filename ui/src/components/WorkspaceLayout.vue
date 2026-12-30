<script setup lang="ts">
import {
  Comment,
  type ComponentPublicInstance,
  Fragment,
  Text,
  type VNode,
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
  watch,
} from "vue";
import Simplebar from "simplebar-vue";
import { useWorkspaceStats } from "../composables/useWorkspaceStats";

export interface WorkspaceBarAction {
  icon: string;
  label: string;
  disabled?: boolean;
}

export interface WorkspaceNavItem {
  key: string;
  label: string;
  /** Optional Font Awesome class (e.g. 'fa-solid fa-user'). */
  icon?: string;
  /** Render only the icon in the tab bar, keeping label as aria-label/title. */
  iconOnly?: boolean;
  /** Push this tab to the trailing (right) end of the tab bar. */
  trailing?: boolean;
  disabled?: boolean;
  /** Render a show/hide toggle instead of a navigating entry. */
  toggle?: boolean;
  pressed?: boolean;
  /** Keep this entry's children unfolded. */
  expanded?: boolean;
  /** When set, the item is a submenu entry of the tab — or of the submenu
   * entry — carrying this key. */
  parentKey?: string;
}

const MOBILE_QUERY = "(max-width: 800px)";

/** True when a named slot renders real nodes. `v-if` on the caller's
 * `<template #slot>` still leaves `slots[name]` defined, so presence alone
 * would keep an empty pane (e.g. Key stats on Settings). */
function slotHasContent(nodes: unknown): boolean {
  if (Array.isArray(nodes)) return nodes.some(vnodeHasContent);
  return vnodeHasContent(nodes);
}

function vnodeHasContent(node: unknown): boolean {
  if (node == null || typeof node === "boolean") return false;
  if (typeof node === "string") return node.trim().length > 0;
  if (typeof node === "number") return true;
  if (Array.isArray(node)) return node.some(vnodeHasContent);
  if (typeof node !== "object") return false;
  const vnode = node as VNode;
  if (vnode.type === Comment) return false;
  if (vnode.type === Text || vnode.type === Fragment) {
    return vnodeHasContent(vnode.children);
  }
  return true;
}

const props = defineProps<{
  activeTab: string;
  activeAnchor?: string | null;
  items: WorkspaceNavItem[];
  /** Optional control on the far left of the tab bar (e.g. Back). */
  back?: { label?: string };
  /** Optional title shown in the bar, after Back and before tabs. */
  heading?: string;
  /** Optional Font Awesome class rendered before the heading. */
  headingIcon?: string;
  /** Optional supporting line next to the heading (e.g. a date). */
  detail?: string;
  /** Optional control pinned to the far right of the tab bar. */
  action?: WorkspaceBarAction;
}>();

const emit = defineEmits<{ select: [key: string]; action: []; back: [] }>();
const slots = defineSlots<{
  default?(): unknown;
  heading?(): unknown;
  detail?(): unknown;
  /** Optional view switch above Contents. */
  "panel-view"?(props: { collapsed: boolean }): unknown;
  /** Optional stats pane; folds to icons on the rail. */
  "panel-stats"?(props: { collapsed: boolean }): unknown;
}>();
const { statsOpen } = useWorkspaceStats();
const hasHeading = computed(() => Boolean(props.heading) || Boolean(slots.heading));
const hasDetail = computed(() => Boolean(props.detail) || Boolean(slots.detail));

const id = `workspace-${useId()}`;
const panelId = `${id}-panel`;
const statsId = `${id}-stats`;

const isMobile = ref(matchesMobile());
const desktopCollapsed = ref(false);
const drawerOpen = ref(false);
const menuToggle = ref<HTMLButtonElement | null>(null);

const tablist = ref<HTMLElement | null>(null);
const mainScroller = ref<ComponentPublicInstance | null>(null);
const panelItems = ref<HTMLElement | null>(null);
const panelView = ref<HTMLElement | null>(null);
const panelStats = ref<HTMLElement | null>(null);
const panelCollapse = ref<HTMLElement | null>(null);
const panelWidth = ref<number | null>(null);

const backLabel = computed(() => props.back?.label ?? "Back");
const tabs = computed(() => props.items.filter((item) => item.parentKey == null));
// Each child of the active tab, followed by its own entries indented under it.
// Only the section currently in view stays unfolded, so the panel stays scannable.
const unfoldedKey = computed(
  () =>
    props.items.find(
      (item) =>
        item.key === props.activeAnchor &&
        props.items.some(
          (child) => child.key === item.parentKey && child.parentKey === props.activeTab
        )
    )?.parentKey ??
    props.items.find(
      (child) => child.parentKey === props.activeTab && child.key === props.activeAnchor
    )?.key
);
const children = computed(() =>
  props.items
    .filter((item) => item.parentKey === props.activeTab)
    .flatMap((child) => [
      { item: child, nested: false, unfolded: true },
      ...props.items
        .filter((entry) => entry.parentKey === child.key)
        .map(({ ...entry }) => ({
          item: entry,
          nested: true,
          unfolded: child.key === unfoldedKey.value || child.expanded === true,
        })),
    ])
);
const hasChildren = computed(() => children.value.length > 0);
const panelVisible = computed(() => hasChildren.value && (!isMobile.value || drawerOpen.value));
// Mirror the body columns so the heading lines up with the content, not the panel.
const barAligned = computed(() => hasHeading.value && hasChildren.value && !isMobile.value);
const panelExpanded = computed(() => (isMobile.value ? drawerOpen.value : !desktopCollapsed.value));
// Folded to the icon rail: labels are dropped but every entry keeps its icon.
const railCollapsed = computed(() => !isMobile.value && desktopCollapsed.value);
const toggleLabel = computed(() => {
  if (isMobile.value) return "Close sidebar";
  return railCollapsed.value ? "Expand sidebar" : "Collapse sidebar";
});
const toggleIcon = computed(() => {
  if (isMobile.value) return "fa-xmark";
  return railCollapsed.value ? "fa-chevron-right" : "fa-chevron-left";
});
// Keyboard entry point for the tablist: the active tab, or the first one when
// `activeTab` matches nothing.
const focusableTabKey = computed(
  () => tabs.value.find((tab) => tab.key === props.activeTab)?.key ?? tabs.value[0]?.key
);

function matchesMobile(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.(MOBILE_QUERY).matches === true;
}

function panelViewFilled() {
  return slotHasContent(slots["panel-view"]?.({ collapsed: railCollapsed.value }));
}

function panelStatsFilled() {
  return slotHasContent(slots["panel-stats"]?.({ collapsed: railCollapsed.value }));
}

function itemVisible(item: WorkspaceNavItem, nested: boolean, unfolded: boolean): boolean {
  if (!nested || item.toggle) return true;
  return unfolded && !railCollapsed.value;
}

function tabId(key: string): string {
  return `${id}-tab-${key}`;
}

function toggleStats() {
  statsOpen.value = !statsOpen.value;
  notifyLayoutResize();
}

function togglePanel() {
  if (isMobile.value) {
    drawerOpen.value = !drawerOpen.value;
    if (drawerOpen.value) {
      void nextTick(() =>
        panelItems.value?.querySelector<HTMLElement>(".panel-item:not(:disabled)")?.focus()
      );
    }
  } else {
    desktopCollapsed.value = !desktopCollapsed.value;
  }
  notifyLayoutResize();
}

function closePanel() {
  const wasOpen = drawerOpen.value;
  drawerOpen.value = false;
  if (wasOpen && isMobile.value) void nextTick(() => menuToggle.value?.focus());
}

function selectTab(item: WorkspaceNavItem) {
  if (item.disabled) return;
  emit("select", item.key);
}

function runAction() {
  if (props.action?.disabled) return;
  emit("action");
}

function selectChild(item: WorkspaceNavItem) {
  if (item.disabled) return;
  emit("select", item.key);
  if (isMobile.value && !item.toggle) closePanel();
}

function onTabKeydown(event: KeyboardEvent, item: WorkspaceNavItem) {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  const buttons = Array.from(
    tablist.value?.querySelectorAll<HTMLButtonElement>(".tab:not(:disabled)") ?? []
  );
  const current = buttons.findIndex((button) => button.id === tabId(item.key));
  if (current === -1 || buttons.length === 0) return;
  event.preventDefault();
  const step = event.key === "ArrowRight" ? 1 : -1;
  buttons[(current + step + buttons.length) % buttons.length].focus();
}

function onViewportChange(event: MediaQueryListEvent) {
  isMobile.value = event.matches;
  drawerOpen.value = false;
  notifyLayoutResize();
}

function drawerFocusables(): HTMLElement[] {
  const panel = panelItems.value?.closest<HTMLElement>(".workspace-panel");
  if (!panel) return [];
  return Array.from(
    panel.querySelectorAll<HTMLElement>(
      'button:not(:disabled), a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    )
  ).filter((el) => el.offsetParent !== null);
}

function onKeydown(event: KeyboardEvent) {
  if (!isMobile.value || !drawerOpen.value) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closePanel();
    return;
  }
  if (event.key !== "Tab") return;
  // The drawer is modal: keep Tab inside it instead of walking the page behind it.
  const items = drawerFocusables();
  if (items.length === 0) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

let mql: MediaQueryList | null = null;
let resizeTimer: ReturnType<typeof setTimeout> | null = null;

/** Width the element wants for its content, ignoring the width we feed back. */
function naturalWidth(element: HTMLElement | null): number {
  if (!element) return 0;
  const { width, minWidth } = element.style;
  element.style.width = "max-content";
  element.style.minWidth = "0";
  const measured = element.getBoundingClientRect().width;
  element.style.width = width;
  element.style.minWidth = minWidth;
  return measured;
}

// The submenu lives inside SimpleBar's absolutely positioned scroller, so the
// panel can't size itself to its content. Measure the TOC, optional stats pane,
// and collapse toggle so none of them is the cramped one. Card chrome and the
// left inset are added in CSS via --workspace-panel-chrome.
async function measurePanel() {
  await nextTick();
  if (!panelVisible.value || railCollapsed.value) return;
  const width = Math.ceil(
    Math.max(
      naturalWidth(panelItems.value),
      naturalWidth(panelView.value),
      naturalWidth(panelStats.value),
      naturalWidth(panelCollapse.value)
    )
  );
  if (width > 0) panelWidth.value = width;
}

watch(
  [() => props.items, () => props.activeTab, unfoldedKey, panelVisible, railCollapsed],
  () => void measurePanel()
);

function notifyLayoutResize() {
  void nextTick(() => window.dispatchEvent(new Event("resize")));
  if (resizeTimer) clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    window.dispatchEvent(new Event("resize"));
    resizeTimer = null;
  }, 220);
}

onMounted(() => {
  mql = window.matchMedia?.(MOBILE_QUERY) ?? null;
  mql?.addEventListener("change", onViewportChange);
  document.addEventListener("keydown", onKeydown);
  void measurePanel();
  // Labels shift once the workspace font swaps in.
  void document.fonts?.ready.then(() => void measurePanel());
});

onBeforeUnmount(() => {
  if (resizeTimer) clearTimeout(resizeTimer);
  mql?.removeEventListener("change", onViewportChange);
  document.removeEventListener("keydown", onKeydown);
});

defineExpose({
  get scrollElement(): HTMLElement | null {
    return (
      (mainScroller.value?.$el as HTMLElement | undefined)?.querySelector<HTMLElement>(
        ".simplebar-content-wrapper"
      ) ?? null
    );
  },
});
</script>

<template>
  <div
    class="workspace"
    :style="panelWidth ? { '--workspace-panel-width': `${panelWidth}px` } : undefined"
  >
    <div
      class="workspace-bar"
      :class="{
        aligned: barAligned,
        'panel-collapsed': barAligned && desktopCollapsed,
      }"
    >
      <button
        v-if="hasChildren && isMobile"
        type="button"
        ref="menuToggle"
        class="panel-toggle mobile-menu-toggle"
        :class="{ open: drawerOpen }"
        :aria-expanded="drawerOpen"
        :aria-controls="panelId"
        :aria-label="drawerOpen ? 'Close sidebar' : 'Open sidebar'"
        :title="drawerOpen ? 'Close sidebar' : 'Open sidebar'"
        @click="togglePanel"
      >
        <i class="fa-solid fa-bars" aria-hidden="true" />
      </button>

      <button
        v-if="back"
        type="button"
        class="bar-back"
        :aria-label="backLabel"
        :title="backLabel"
        @click="emit('back')"
      >
        <i class="fa-solid fa-arrow-left" aria-hidden="true" />
        <span>{{ backLabel }}</span>
      </button>

      <div v-if="hasHeading" class="bar-heading">
        <h1 class="bar-title">
          <i v-if="headingIcon" :class="['bar-title-icon', headingIcon]" aria-hidden="true" />
          <slot name="heading">
            <span>{{ heading }}</span>
          </slot>
        </h1>
        <div v-if="hasDetail" class="bar-detail">
          <slot name="detail">{{ detail }}</slot>
        </div>
      </div>

      <div
        v-if="tabs.length"
        ref="tablist"
        class="tabs"
        role="tablist"
        aria-label="Workspace sections"
      >
        <div
          v-for="tab in tabs"
          :key="tab.key"
          class="tab-slot"
          :class="{ trailing: tab.trailing }"
          role="presentation"
        >
          <button
            :id="tabId(tab.key)"
            type="button"
            class="tab"
            :class="{ active: tab.key === activeTab, 'icon-only': tab.iconOnly }"
            role="tab"
            :aria-selected="tab.key === activeTab"
            :aria-label="tab.iconOnly ? tab.label : undefined"
            :title="tab.iconOnly ? tab.label : undefined"
            :tabindex="tab.key === focusableTabKey ? 0 : -1"
            :disabled="tab.disabled"
            @click="selectTab(tab)"
            @keydown="onTabKeydown($event, tab)"
          >
            <i v-if="tab.icon" :class="['tab-icon', tab.icon]" aria-hidden="true" />
            <span v-if="!tab.iconOnly">{{ tab.label }}</span>
          </button>
        </div>
      </div>
      <button
        v-if="action"
        type="button"
        class="bar-action"
        :disabled="action.disabled"
        :aria-label="action.label"
        :title="action.label"
        @click="runAction"
      >
        <i :class="action.icon" aria-hidden="true" />
        <span>{{ action.label }}</span>
      </button>
    </div>

    <div
      class="workspace-body"
      :class="{
        'with-panel': hasChildren && !isMobile,
        'panel-collapsed': hasChildren && !isMobile && desktopCollapsed,
      }"
    >
      <div
        v-if="isMobile && drawerOpen"
        class="workspace-backdrop"
        data-testid="workspace-backdrop"
        @click="closePanel"
      />

      <nav
        v-if="panelVisible"
        :id="panelId"
        class="workspace-panel"
        :class="{ drawer: isMobile, collapsed: railCollapsed }"
        :role="isMobile && drawerOpen ? 'dialog' : undefined"
        :aria-modal="isMobile && drawerOpen ? 'true' : undefined"
        aria-label="Section contents"
      >
        <Simplebar class="panel-scroller">
          <div class="panel-card">
            <div v-if="panelViewFilled()" ref="panelView" class="pane panel-view">
              <p v-if="!railCollapsed" class="pane-title">
                <i class="pane-title-icon fa-solid fa-table-columns" aria-hidden="true" />
                <span>View</span>
              </p>
              <div class="panel-view-content">
                <slot name="panel-view" :collapsed="railCollapsed" />
              </div>
            </div>

            <div class="pane toc">
              <div ref="panelCollapse" class="toc-header panel-collapse">
                <p v-show="!railCollapsed" class="pane-title">
                  <i class="pane-title-icon fa-solid fa-list-ul" aria-hidden="true" />
                  <span>Contents</span>
                </p>
                <button
                  type="button"
                  class="panel-toggle collapse-toggle"
                  :aria-expanded="panelExpanded"
                  :aria-controls="panelId"
                  :aria-label="toggleLabel"
                  :title="toggleLabel"
                  @click="togglePanel"
                >
                  <i :class="['fa-solid', toggleIcon]" aria-hidden="true" />
                </button>
              </div>
              <div ref="panelItems" class="panel-items">
                <button
                  v-for="{ item: child, nested, unfolded } in children"
                  :key="child.key"
                  v-show="itemVisible(child, nested, unfolded)"
                  type="button"
                  class="panel-item"
                  :class="{
                    active: child.key === activeAnchor,
                    nested,
                    toggle: child.toggle,
                    off: child.toggle && !child.pressed,
                  }"
                  :aria-current="child.key === activeAnchor ? 'true' : undefined"
                  :aria-pressed="child.toggle ? child.pressed : undefined"
                  :disabled="child.disabled"
                  :aria-label="railCollapsed ? child.label : undefined"
                  :title="
                    child.toggle
                      ? `${child.pressed ? 'Hide' : 'Show'} ${child.label}`
                      : railCollapsed
                        ? child.label
                        : undefined
                  "
                  @click="selectChild(child)"
                >
                  <i
                    v-if="child.icon && (!nested || child.toggle)"
                    :class="['panel-icon', child.icon]"
                    aria-hidden="true"
                  />
                  <span v-if="!railCollapsed">{{ child.label }}</span>
                  <i
                    v-if="child.toggle"
                    :class="['toggle-state', 'fa-solid', child.pressed ? 'fa-eye' : 'fa-eye-slash']"
                    aria-hidden="true"
                  />
                </button>
              </div>
            </div>

            <div v-if="panelStatsFilled()" ref="panelStats" class="pane stats">
              <slot v-if="railCollapsed" name="panel-stats" :collapsed="true" />
              <template v-else>
                <button
                  type="button"
                  class="pane-title stats-toggle"
                  :aria-expanded="statsOpen"
                  :aria-controls="statsId"
                  @click="toggleStats"
                >
                  <i class="pane-title-icon fa-solid fa-chart-simple" aria-hidden="true" />
                  <span>Key stats</span>
                  <i
                    :class="['fa-solid', 'fa-chevron-down', 'stats-chevron', { open: statsOpen }]"
                    aria-hidden="true"
                  />
                </button>
                <Transition name="expand" @after-enter="measurePanel" @after-leave="measurePanel">
                  <div v-show="statsOpen" :id="statsId" class="stats-content">
                    <div class="stats-wrapper">
                      <slot name="panel-stats" :collapsed="false" />
                    </div>
                  </div>
                </Transition>
              </template>
            </div>
          </div>
        </Simplebar>
      </nav>

      <div class="workspace-main">
        <Simplebar ref="mainScroller" class="workspace-scroller">
          <div
            class="workspace-content"
            :role="tabs.length ? 'tabpanel' : undefined"
            :aria-labelledby="tabs.length ? tabId(activeTab) : undefined"
          >
            <slot />
          </div>
        </Simplebar>
      </div>
    </div>
  </div>
</template>

<style scoped>
.workspace {
  position: relative;
  display: flex;
  height: 100%;
  min-height: 0;
  flex-direction: column;
  background: var(--background-secondary);
  font-family: var(--font-family-workspace);
}

.workspace-bar {
  display: flex;
  min-height: var(--workspace-tab-height);
  flex: 0 0 auto;
  flex-wrap: wrap;
  align-items: center;
  padding: var(--numbers-4) var(--page-padding);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  gap: var(--numbers-4) var(--numbers-8);
}

/* Heading mode: the bar takes the body columns, so the heading sits above the
 * content rather than above the panel. */
.workspace-bar.aligned {
  display: grid;
  padding: 0;
  gap: 0;
  grid-template-columns:
    calc(
      max(var(--workspace-panel-width), var(--workspace-panel-min-width)) +
        var(--workspace-panel-chrome)
    )
    minmax(0, 1fr);
  transition: grid-template-columns var(--workspace-collapse-duration)
    var(--workspace-collapse-easing);
}

.workspace-bar.aligned.panel-collapsed {
  grid-template-columns:
    calc(var(--workspace-panel-rail-width) + var(--workspace-panel-chrome))
    minmax(0, 1fr);
}

.panel-toggle {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  transition:
    color var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    background var(--workspace-collapse-duration) var(--workspace-collapse-easing);
}

.panel-toggle:hover,
.panel-toggle.open {
  background: var(--background-hover);
  color: var(--content-primary);
}

.panel-toggle:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.bar-back {
  display: inline-flex;
  min-height: var(--workspace-tab-height);
  flex-shrink: 0;
  align-items: center;
  padding: 0 var(--numbers-4);
  border: none;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control-lg);
  gap: var(--numbers-8);
  transition: color 0.12s ease;
  white-space: nowrap;
}

.bar-back:hover {
  color: var(--content-brand);
}

.bar-back:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.workspace-bar.aligned .bar-back {
  margin-left: var(--page-padding);
  justify-self: start;
}

.bar-heading {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--numbers-4) var(--numbers-16);
}

/* Content-column inset plus ExpandableCard's 0.25rem chrome and 1rem header
 * padding, so the title and date line up with the card titles. */
.workspace-bar.aligned .bar-heading {
  padding: 0 calc(var(--page-padding) + var(--numbers-20));
}

.bar-title {
  display: flex;
  min-width: 0;
  align-items: baseline;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-workout-title);
  font-weight: var(--font-weight-bold);
  gap: var(--numbers-8);
  letter-spacing: var(--tracking-tight);
  line-height: var(--line-height-heading);
}

.bar-title span,
.bar-title :slotted(span) {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Chrome-less so the field reads as the heading, but it keeps the brand
 * underline the idle title carries, and the negative margins hold the title in
 * place across the read/edit swap. */
.bar-title :slotted(.title-input) {
  min-width: 0;
  flex: 1 1 auto;
  padding: 0 var(--numbers-6) var(--numbers-4);
  border: 0;
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
  border-bottom: var(--stroke-width-lg) solid var(--color-brand);
  margin: 0 calc(var(--numbers-6) * -1) calc(var(--numbers-4) * -1);
  background: transparent;
  color: inherit;
  font: inherit;
  letter-spacing: inherit;
}

.bar-title :slotted(.title-input:hover),
.bar-title :slotted(.title-input:focus) {
  background: var(--background-hover);
}

.bar-title :slotted(.title-input::placeholder) {
  color: var(--content-muted);
  opacity: 1;
}

.bar-title-icon {
  flex-shrink: 0;
  color: inherit;
  font-size: var(--text-size-nav-relative);
}

.bar-detail {
  flex-shrink: 0;
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-overline);
  font-weight: var(--font-weight-medium);
  letter-spacing: var(--tracking-label);
}

.tabs {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  flex-flow: row wrap;
  align-items: stretch;
  gap: var(--numbers-16);
}

.tab-slot {
  display: inline-flex;
  align-items: center;
}

.tab-slot.trailing {
  margin-left: auto;
}

.bar-action {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  padding: var(--numbers-4) var(--numbers-9);
  border: none;
  border-radius: var(--radius-sm);
  margin-left: auto;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-nav-relative);
  gap: var(--numbers-6);
  transition:
    color 0.12s ease,
    background 0.12s ease;
  white-space: nowrap;
}

.bar-action:disabled {
  color: var(--content-muted);
  cursor: default;
}

.bar-action:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.bar-action:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-brand);
}

.tab {
  display: inline-flex;
  min-height: var(--workspace-tab-height);
  align-items: center;
  padding: 0 var(--numbers-4);
  border: none;
  border-bottom: var(--stroke-width-lg) solid transparent;
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control-lg);
  gap: var(--numbers-8);
  transition:
    color var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    border-color var(--workspace-collapse-duration) var(--workspace-collapse-easing);
  white-space: nowrap;
}

.tab:disabled {
  color: var(--content-muted);
  cursor: default;
}

.tab:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.tab:hover:not(:disabled) {
  color: var(--content-brand);
}

.tab.icon-only {
  justify-content: center;
  padding: 0 var(--numbers-8);
}

.tab.active {
  border-bottom-color: var(--border-brand);
  color: var(--content-brand);
}

.tab-icon,
.panel-icon {
  display: inline-flex;
  width: 1.05em;
  justify-content: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-nav-relative);
}

.tab.active .tab-icon,
.tab:hover:not(:disabled) .tab-icon {
  color: var(--content-brand);
}

.workspace-body {
  position: relative;
  display: grid;
  min-height: 0;
  flex: 1 1 auto;
  grid-template-columns: 1fr;
  transition: grid-template-columns var(--workspace-collapse-duration)
    var(--workspace-collapse-easing);
}

.workspace-body.with-panel {
  grid-template-columns:
    calc(
      max(var(--workspace-panel-width), var(--workspace-panel-min-width)) +
        var(--workspace-panel-chrome)
    )
    minmax(0, 1fr);
}

.workspace-body.with-panel.panel-collapsed {
  grid-template-columns:
    calc(var(--workspace-panel-rail-width) + var(--workspace-panel-chrome))
    minmax(0, 1fr);
}

/* One outer scroller owns the whole left menu; every pane keeps its natural
 * height instead of scrolling the Contents independently. */
.workspace-panel {
  display: flex;
  width: 100%;
  min-height: 0;
  max-height: 100%;
  flex-direction: column;
  align-self: stretch;
  padding: var(--page-padding) 0 var(--page-padding) var(--page-padding);
  overflow-x: hidden;
  transition: width var(--workspace-collapse-duration) var(--workspace-collapse-easing);
}

.panel-card {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex: 0 0 auto;
  flex-direction: column;
  padding: var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-tertiary);
  gap: var(--numbers-6);
  overflow-x: hidden;
}

.pane {
  min-width: 0;
  border-radius: var(--radius-md);
  background: var(--background-card);
}

.pane.panel-view {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-12);
  gap: var(--numbers-8);
}

.panel-view-content {
  display: flex;
  justify-content: center;
}

.pane.toc {
  display: flex;
  min-height: 0;
  flex: 0 0 auto;
  flex-direction: column;
  padding-top: var(--numbers-8);
}

.toc-header {
  display: flex;
  min-height: var(--numbers-32);
  align-items: center;
  padding: 0 var(--numbers-8);
  gap: var(--numbers-4);
}

.toc-header .collapse-toggle {
  flex: 0 0 var(--numbers-32);
}

.pane.stats {
  max-width: var(--workspace-panel-max-width);
  flex: 0 0 auto;
  padding: var(--numbers-8);
}

.pane-title {
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-6);
  letter-spacing: var(--tracking-overline);
  text-transform: uppercase;
}

.toc-header .pane-title {
  flex: 1;
  justify-content: flex-start;
}

.pane-title-icon {
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny);
}

.stats-toggle {
  display: flex;
  width: 100%;
  min-height: var(--numbers-32);
  align-items: center;
  justify-content: flex-start;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
  font-family: inherit;
  gap: var(--numbers-6);
}

.stats-toggle:hover {
  color: var(--content-primary);
}

.stats-toggle:focus-visible {
  border-radius: var(--radius-sm);
  box-shadow: var(--focus-ring);
  outline: none;
}

.stats-chevron {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  margin-left: auto;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
  transition:
    transform var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    color var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    background var(--workspace-collapse-duration) var(--workspace-collapse-easing);
}

.stats-toggle:hover .stats-chevron {
  background: var(--background-hover);
  color: var(--content-primary);
}

.stats-chevron.open {
  transform: rotate(180deg);
}

.stats-content {
  display: grid;
  grid-template-rows: 1fr;
}

.stats-wrapper {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  padding-top: var(--numbers-8);
}

.expand-enter-active,
.expand-leave-active {
  overflow: hidden;
  transition:
    grid-template-rows var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    opacity var(--workspace-collapse-duration) var(--workspace-collapse-easing);
}

.expand-enter-active .stats-wrapper,
.expand-leave-active .stats-wrapper {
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

/* This box, the stats pane, and the collapse header are measured at their content
 * width and fed back as the panel width, so entries and the toggle always fit. */
.panel-items {
  display: flex;
  max-width: var(--workspace-panel-max-width);
  flex-direction: column;
  padding: var(--numbers-8) 0;
}

.panel-scroller {
  width: 100%;
  min-height: 0;
  flex: 1 1 auto;
}

.panel-item {
  display: flex;
  width: 100%;
  min-height: var(--numbers-24);
  align-items: center;
  padding: var(--numbers-6) var(--numbers-12) var(--numbers-6)
    calc(var(--numbers-12) - var(--numbers-2));
  border: none;
  border-left: var(--stroke-width-lg) solid transparent;
  background: transparent;
  color: var(--content-tertiary);
  font: inherit;
  font-size: var(--text-size-control);
  gap: var(--numbers-8);
  text-align: left;
  transition:
    color 0.12s ease,
    background 0.12s ease,
    border-color 0.12s ease;
  white-space: nowrap;
}

.panel-item span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
}

/* Entries of a submenu entry, e.g. the sections behind a card's "See more". */
.panel-item.nested {
  padding-top: var(--numbers-4);
  padding-bottom: var(--numbers-4);
  padding-left: calc(var(--numbers-24) - var(--numbers-2));
  font-size: var(--text-size-caption);
}

@media (width <= 800px) {
  .panel-item.nested {
    padding-block: var(--numbers-8);
  }
}

.panel-item:disabled {
  color: var(--content-muted);
  cursor: default;
}

.panel-item:focus-visible {
  box-shadow: var(--focus-ring);
  outline: none;
}

.panel-item:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-primary);
}

.panel-item.active {
  border-left-color: var(--color-brand);
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
}

.panel-item.active .panel-icon {
  color: var(--content-brand);
}

.toggle-state {
  flex-shrink: 0;
  margin-left: auto;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.panel-item.toggle:not(.off) {
  color: var(--content-primary);
}

.panel-item.off,
.panel-item.off:hover:not(:disabled),
.panel-item.off .panel-icon,
.panel-item.off .toggle-state {
  color: var(--content-muted);
}

/* Folded rail: only the icons remain, so entries centre inside the 48px strip. */
.workspace-panel.collapsed .panel-item {
  justify-content: center;
  padding: var(--numbers-8) 0;
}

.workspace-panel.collapsed .panel-item.toggle {
  gap: var(--numbers-4);
}

.workspace-panel.collapsed .toggle-state {
  margin-left: 0;
}

.workspace-panel.collapsed .pane.panel-view {
  padding: var(--numbers-4) 0;
}

.workspace-panel.collapsed .pane.toc,
.workspace-panel.collapsed .pane.stats {
  padding: var(--numbers-4) 0;
}

.workspace-panel.collapsed .toc-header {
  justify-content: center;
  padding: 0;
}

.workspace-main {
  overflow: hidden;
  min-width: 0;
  min-height: 0;
  background: var(--background-secondary);
}

.workspace-scroller {
  width: 100%;
  height: 100%;
  min-height: 0;
}

.workspace-content {
  padding: 0 var(--page-padding);
}

.workspace-panel.drawer {
  position: absolute;
  z-index: 901;
  top: 0;
  bottom: 0;
  left: 0;
  width: calc(
    max(var(--workspace-panel-width), var(--workspace-panel-min-width)) +
      var(--workspace-panel-chrome)
  );
  max-width: 80vw;
  background: var(--background-secondary);
  box-shadow: var(--shadow-modal);
}

.workspace-backdrop {
  position: absolute;
  z-index: 900;
  background: var(--background-overlay);
  inset: 0;
}
</style>
