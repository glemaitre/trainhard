<script setup lang="ts">
import {
  type ComponentPublicInstance,
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
} from "vue";
import Simplebar from "simplebar-vue";

export interface WorkspaceNavItem {
  key: string;
  label: string;
  /** Optional Font Awesome class (e.g. 'fa-solid fa-user'). */
  icon?: string;
  disabled?: boolean;
  /** When set, the item is a submenu entry of the tab carrying this key. */
  parentKey?: string;
  /** Icon button rendered next to the tab, e.g. a refresh shortcut. */
  action?: { icon: string; label: string; disabled?: boolean };
}

const MOBILE_QUERY = "(max-width: 768px)";

const props = defineProps<{
  activeTab: string;
  activeAnchor?: string | null;
  items: WorkspaceNavItem[];
}>();

const emit = defineEmits<{ select: [key: string]; action: [key: string] }>();

const id = `workspace-${useId()}`;
const panelId = `${id}-panel`;

const isMobile = ref(matchesMobile());
const desktopCollapsed = ref(false);
const drawerOpen = ref(false);

const tablist = ref<HTMLElement | null>(null);
const mainScroller = ref<ComponentPublicInstance | null>(null);

const tabs = computed(() => props.items.filter((item) => item.parentKey == null));
const children = computed(() => props.items.filter((item) => item.parentKey === props.activeTab));
const hasChildren = computed(() => children.value.length > 0);
const panelVisible = computed(() => hasChildren.value && (!isMobile.value || drawerOpen.value));
const panelExpanded = computed(() => (isMobile.value ? drawerOpen.value : !desktopCollapsed.value));
// Keyboard entry point for the tablist: the active tab, or the first one when
// `activeTab` matches nothing.
const focusableTabKey = computed(
  () => tabs.value.find((tab) => tab.key === props.activeTab)?.key ?? tabs.value[0]?.key
);

function matchesMobile(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.(MOBILE_QUERY).matches === true;
}

function tabId(key: string): string {
  return `${id}-tab-${key}`;
}

function togglePanel() {
  if (isMobile.value) drawerOpen.value = !drawerOpen.value;
  else desktopCollapsed.value = !desktopCollapsed.value;
  notifyLayoutResize();
}

function closePanel() {
  drawerOpen.value = false;
}

function selectTab(item: WorkspaceNavItem) {
  if (item.disabled) return;
  emit("select", item.key);
}

function runTabAction(item: WorkspaceNavItem) {
  if (item.action?.disabled) return;
  emit("action", item.key);
}

function selectChild(item: WorkspaceNavItem) {
  if (item.disabled) return;
  emit("select", item.key);
  if (isMobile.value) closePanel();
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

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && isMobile.value && drawerOpen.value) {
    event.preventDefault();
    closePanel();
  }
}

let mql: MediaQueryList | null = null;
let resizeTimer: ReturnType<typeof setTimeout> | null = null;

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
  <div class="workspace">
    <div class="workspace-bar">
      <button
        v-if="hasChildren && isMobile"
        type="button"
        class="panel-toggle mobile-menu-toggle"
        :class="{ open: drawerOpen }"
        :aria-expanded="drawerOpen"
        :aria-controls="panelId"
        :aria-label="drawerOpen ? 'Close section menu' : 'Open section menu'"
        :title="drawerOpen ? 'Close section menu' : 'Open section menu'"
        @click="togglePanel"
      >
        <i class="fa-solid fa-bars" aria-hidden="true" />
      </button>

      <div ref="tablist" class="tabs" role="tablist" aria-label="Workspace sections">
        <div v-for="tab in tabs" :key="tab.key" class="tab-slot" role="presentation">
          <button
            :id="tabId(tab.key)"
            type="button"
            class="tab"
            :class="{ active: tab.key === activeTab }"
            role="tab"
            :aria-selected="tab.key === activeTab"
            :tabindex="tab.key === focusableTabKey ? 0 : -1"
            :disabled="tab.disabled"
            @click="selectTab(tab)"
            @keydown="onTabKeydown($event, tab)"
          >
            <i v-if="tab.icon" :class="['tab-icon', tab.icon]" aria-hidden="true" />
            <span>{{ tab.label }}</span>
          </button>
          <button
            v-if="tab.action"
            type="button"
            class="tab-action"
            :disabled="tab.action.disabled"
            :aria-label="tab.action.label"
            :title="tab.action.label"
            @click="runTabAction(tab)"
          >
            <i :class="tab.action.icon" aria-hidden="true" />
          </button>
        </div>
      </div>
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
        :class="{ drawer: isMobile, collapsed: !isMobile && desktopCollapsed }"
        aria-label="Section contents"
      >
        <div class="panel-header">
          <h2 class="panel-title">Menu</h2>
          <button
            v-if="isMobile || !desktopCollapsed"
            type="button"
            class="panel-toggle"
            :aria-expanded="panelExpanded"
            :aria-controls="panelId"
            :aria-label="isMobile ? 'Close section menu' : 'Collapse section menu'"
            :title="isMobile ? 'Close section menu' : 'Collapse section menu'"
            @click="togglePanel"
          >
            <i
              :class="['fa-solid', isMobile ? 'fa-xmark' : 'fa-chevron-left']"
              aria-hidden="true"
            />
          </button>
          <button
            v-else
            type="button"
            class="panel-toggle rail-toggle"
            :aria-expanded="false"
            :aria-controls="panelId"
            aria-label="Expand section menu"
            title="Expand section menu"
            @click="togglePanel"
          >
            <i class="fa-solid fa-chevron-right" aria-hidden="true" />
          </button>
        </div>

        <Simplebar v-if="isMobile || !desktopCollapsed" class="panel-scroller">
          <div class="panel-items">
            <button
              v-for="child in children"
              :key="child.key"
              type="button"
              class="panel-item"
              :class="{ active: child.key === activeAnchor }"
              :aria-current="child.key === activeAnchor ? 'true' : undefined"
              :disabled="child.disabled"
              @click="selectChild(child)"
            >
              <i v-if="child.icon" :class="['panel-icon', child.icon]" aria-hidden="true" />
              <span>{{ child.label }}</span>
            </button>
          </div>
        </Simplebar>
      </nav>

      <main class="workspace-main" role="tabpanel" :aria-labelledby="tabId(activeTab)">
        <Simplebar ref="mainScroller" class="workspace-scroller">
          <div class="workspace-content">
            <slot />
          </div>
        </Simplebar>
      </main>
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
  align-items: center;
  padding: 0 var(--page-padding);
  border-bottom: 1px solid var(--border-primary);
  gap: 0.5rem;
}

.panel-toggle {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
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

.tabs {
  display: flex;
  min-width: 0;
  flex-flow: row wrap;
  align-items: stretch;
  gap: 1rem;
}

.tab-slot {
  display: inline-flex;
  align-items: center;
  gap: 0.15rem;
}

.tab-action {
  display: inline-flex;
  width: 1.6rem;
  height: 1.6rem;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font-size: var(--text-size-nav-relative);
  transition:
    color 0.12s ease,
    background 0.12s ease;
}

.tab-action:disabled {
  color: var(--content-muted);
  cursor: default;
}

.tab-action:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-brand);
}

.tab {
  display: inline-flex;
  min-height: var(--workspace-tab-height);
  align-items: center;
  padding: 0 0.25rem;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control-lg);
  gap: 0.5rem;
  transition:
    color var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    border-color var(--workspace-collapse-duration) var(--workspace-collapse-easing);
  white-space: nowrap;
}

.tab:disabled {
  color: var(--content-muted);
  cursor: default;
}

.tab:hover:not(:disabled) {
  color: var(--content-brand);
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

.tab.active .tab-icon {
  color: var(--color-brand);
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
  grid-template-columns: var(--workspace-panel-width) minmax(0, 1fr);
}

.workspace-body.with-panel.panel-collapsed {
  grid-template-columns: var(--workspace-panel-rail-width) minmax(0, 1fr);
}

.workspace-panel {
  display: flex;
  width: 100%;
  min-height: 0;
  flex-direction: column;
  background: var(--background-secondary);
  box-shadow: inset -1px 0 0 var(--border-primary);
  overflow-x: hidden;
  transition: width var(--workspace-collapse-duration) var(--workspace-collapse-easing);
}

.panel-header {
  display: flex;
  min-height: 3rem;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  padding: 0.5rem 0.65rem 0.5rem 1.1rem;
  border-bottom: 1px solid var(--border-muted);
  gap: 0.5rem;
}

.panel-title {
  overflow: hidden;
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-overline);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-overline);
  text-overflow: ellipsis;
  text-transform: uppercase;
  white-space: nowrap;
}

/* Folded rail: the toggle sits on top and the title turns on its side so the
 * panel stays labelled at 48px wide. */
.workspace-panel.collapsed .panel-header {
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  padding: 0.65rem 0;
  border-bottom: 0;
}

.workspace-panel.collapsed .panel-title {
  order: 1;
  writing-mode: vertical-rl;
}

.panel-items {
  display: flex;
  flex-direction: column;
  padding: 0.5rem 0;
}

.panel-scroller {
  width: 100%;
  height: 100%;
  min-height: 0;
  flex: 1 1 auto;
}

.panel-item {
  display: flex;
  width: 100%;
  align-items: center;
  padding: 0.4rem 1.1rem 0.4rem calc(1.1rem - 3px);
  border: none;
  border-left: 3px solid transparent;
  background: transparent;
  color: var(--content-tertiary);
  font: inherit;
  font-size: var(--text-size-control);
  gap: 0.6rem;
  text-align: left;
  transition:
    color 0.12s ease,
    background 0.12s ease,
    border-color 0.12s ease;
  white-space: normal;
}

.panel-item:disabled {
  color: var(--content-muted);
  cursor: default;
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
  color: var(--color-brand);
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
  width: var(--workspace-panel-width);
  max-width: 80vw;
  box-shadow: var(--shadow-large);
}

.workspace-backdrop {
  position: absolute;
  z-index: 900;
  background: var(--background-overlay);
  inset: 0;
}
</style>
