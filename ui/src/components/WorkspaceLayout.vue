<script setup lang="ts">
import {
  type ComponentPublicInstance,
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
} from 'vue'
import Simplebar from 'simplebar-vue'

export interface WorkspaceNavItem {
  key: string
  label: string
  /** Optional Font Awesome class (e.g. 'fa-solid fa-user'). */
  icon?: string
  disabled?: boolean
  /** When set, the item is a submenu entry of the tab carrying this key. */
  parentKey?: string
  /** Icon button rendered next to the tab, e.g. a refresh shortcut. */
  action?: { icon: string; label: string; disabled?: boolean }
}

const MOBILE_QUERY = '(max-width: 768px)'

const props = defineProps<{
  activeTab: string
  activeAnchor?: string | null
  items: WorkspaceNavItem[]
}>()

const emit = defineEmits<{ select: [key: string]; action: [key: string] }>()

const id = `workspace-${useId()}`
const panelId = `${id}-panel`

const isMobile = ref(matchesMobile())
const desktopCollapsed = ref(false)
const drawerOpen = ref(false)

const tablist = ref<HTMLElement | null>(null)
const mainScroller = ref<ComponentPublicInstance | null>(null)

const tabs = computed(() => props.items.filter((item) => item.parentKey == null))
const children = computed(() =>
  props.items.filter((item) => item.parentKey === props.activeTab),
)
const hasChildren = computed(() => children.value.length > 0)
const panelVisible = computed(
  () => hasChildren.value && (!isMobile.value || drawerOpen.value),
)
const panelExpanded = computed(() =>
  isMobile.value ? drawerOpen.value : !desktopCollapsed.value,
)
// Keyboard entry point for the tablist: the active tab, or the first one when
// `activeTab` matches nothing.
const focusableTabKey = computed(
  () =>
    tabs.value.find((tab) => tab.key === props.activeTab)?.key ?? tabs.value[0]?.key,
)

function matchesMobile(): boolean {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia?.(MOBILE_QUERY).matches === true
  )
}

function tabId(key: string): string {
  return `${id}-tab-${key}`
}

function togglePanel() {
  if (isMobile.value) drawerOpen.value = !drawerOpen.value
  else desktopCollapsed.value = !desktopCollapsed.value
  notifyLayoutResize()
}

function closePanel() {
  drawerOpen.value = false
}

function selectTab(item: WorkspaceNavItem) {
  if (item.disabled) return
  emit('select', item.key)
}

function runTabAction(item: WorkspaceNavItem) {
  if (item.action?.disabled) return
  emit('action', item.key)
}

function selectChild(item: WorkspaceNavItem) {
  if (item.disabled) return
  emit('select', item.key)
  if (isMobile.value) closePanel()
}

function onTabKeydown(event: KeyboardEvent, item: WorkspaceNavItem) {
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
  const buttons = Array.from(
    tablist.value?.querySelectorAll<HTMLButtonElement>('.tab:not(:disabled)') ?? [],
  )
  const current = buttons.findIndex((button) => button.id === tabId(item.key))
  if (current === -1 || buttons.length === 0) return
  event.preventDefault()
  const step = event.key === 'ArrowRight' ? 1 : -1
  buttons[(current + step + buttons.length) % buttons.length].focus()
}

function onViewportChange(event: MediaQueryListEvent) {
  isMobile.value = event.matches
  drawerOpen.value = false
  notifyLayoutResize()
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && isMobile.value && drawerOpen.value) {
    event.preventDefault()
    closePanel()
  }
}

let mql: MediaQueryList | null = null
let resizeTimer: ReturnType<typeof setTimeout> | null = null

function notifyLayoutResize() {
  void nextTick(() => window.dispatchEvent(new Event('resize')))
  if (resizeTimer) clearTimeout(resizeTimer)
  resizeTimer = setTimeout(() => {
    window.dispatchEvent(new Event('resize'))
    resizeTimer = null
  }, 220)
}

onMounted(() => {
  mql = window.matchMedia?.(MOBILE_QUERY) ?? null
  mql?.addEventListener('change', onViewportChange)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  if (resizeTimer) clearTimeout(resizeTimer)
  mql?.removeEventListener('change', onViewportChange)
  document.removeEventListener('keydown', onKeydown)
})

defineExpose({
  get scrollElement(): HTMLElement | null {
    return (
      (mainScroller.value?.$el as HTMLElement | undefined)?.querySelector<HTMLElement>(
        '.simplebar-content-wrapper',
      ) ?? null
    )
  },
})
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
              :class="[
                'fa-solid',
                isMobile ? 'fa-xmark' : 'fa-chevron-left',
              ]"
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

        <Simplebar
          v-if="isMobile || !desktopCollapsed"
          class="panel-scroller"
        >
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
              <i
                v-if="child.icon"
                :class="['panel-icon', child.icon]"
                aria-hidden="true"
              />
              <span>{{ child.label }}</span>
            </button>
          </div>
        </Simplebar>
      </nav>

      <main
        class="workspace-main"
        role="tabpanel"
        :aria-labelledby="tabId(activeTab)"
      >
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
  flex-direction: column;
  height: 100%;
  min-height: 0;
  font-family: var(--font-family-workspace);
}

.workspace-bar {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: 0 0 auto;
  min-height: var(--workspace-tab-height);
  padding: 0 var(--page-padding);
  border-bottom: 1px solid var(--border-primary);
  background: var(--background-primary);
}

.panel-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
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
  flex-flow: row wrap;
  align-items: stretch;
  gap: 1rem;
  min-width: 0;
}

.tab-slot {
  display: inline-flex;
  align-items: center;
  gap: 0.15rem;
}

.tab-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.6rem;
  height: 1.6rem;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-tertiary);
  font-size: var(--text-size-nav-relative);
  cursor: pointer;
  transition:
    color 0.12s ease,
    background 0.12s ease;
}

.tab-action:hover:not(:disabled) {
  color: var(--content-brand);
  background: var(--background-hover);
}

.tab-action:disabled {
  color: var(--content-muted);
  cursor: default;
}

.tab {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  min-height: var(--workspace-tab-height);
  padding: 0 0.25rem;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--content-primary);
  font: inherit;
  font-size: var(--text-size-control-lg);
  white-space: nowrap;
  cursor: pointer;
  transition:
    color var(--workspace-collapse-duration) var(--workspace-collapse-easing),
    border-color var(--workspace-collapse-duration)
      var(--workspace-collapse-easing);
}

.tab:hover:not(:disabled) {
  color: var(--content-brand);
}

.tab.active {
  color: var(--content-brand);
  border-bottom-color: var(--border-brand);
}

.tab.active .tab-icon {
  color: var(--color-brand);
}

.tab:disabled {
  color: var(--content-muted);
  cursor: default;
}

.tab-icon,
.panel-icon {
  display: inline-flex;
  justify-content: center;
  width: 1.05em;
  font-size: var(--text-size-nav-relative);
  color: var(--content-tertiary);
}

.workspace-body {
  position: relative;
  display: grid;
  grid-template-columns: 1fr;
  flex: 1 1 auto;
  min-height: 0;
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
  flex-direction: column;
  width: 100%;
  min-height: 0;
  background: var(--background-secondary);
  box-shadow: inset -1px 0 0 var(--border-primary);
  overflow-x: hidden;
  transition: width var(--workspace-collapse-duration)
    var(--workspace-collapse-easing);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  min-height: 3rem;
  padding: 0.5rem 0.65rem;
  border-bottom: 1px solid var(--border-muted);
}

.workspace-panel.collapsed .panel-header {
  flex: 1;
  justify-content: flex-start;
  padding: 0.65rem 0;
  border-bottom: 0;
}

.panel-items {
  display: flex;
  flex-direction: column;
  padding: 0.5rem 0;
}

.panel-scroller {
  flex: 1 1 auto;
  width: 100%;
  height: 100%;
  min-height: 0;
}

.panel-item {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  width: 100%;
  padding: 0.4rem 1.1rem 0.4rem calc(1.1rem - 3px);
  border: none;
  border-left: 3px solid transparent;
  background: transparent;
  color: var(--content-tertiary);
  font: inherit;
  font-size: var(--text-size-control);
  text-align: left;
  white-space: normal;
  transition: color 0.12s ease, background 0.12s ease, border-color 0.12s ease;
}

.panel-item:hover:not(:disabled) {
  color: var(--content-primary);
  background: var(--background-hover);
}

.panel-item.active {
  color: var(--content-primary);
  font-weight: var(--font-weight-semibold);
  border-left-color: var(--color-brand);
}

.panel-item.active .panel-icon {
  color: var(--color-brand);
}

.panel-item:disabled {
  color: var(--content-muted);
  cursor: default;
}

.workspace-main {
  min-width: 0;
  min-height: 0;
  overflow: hidden;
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
  top: 0;
  bottom: 0;
  left: 0;
  z-index: 901;
  width: var(--workspace-panel-width);
  max-width: 80vw;
  box-shadow: var(--shadow-large);
}

.workspace-backdrop {
  position: absolute;
  inset: 0;
  z-index: 900;
  background: var(--background-overlay);
}
</style>
