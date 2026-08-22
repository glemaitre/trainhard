<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId } from 'vue'

const props = withDefaults(
  defineProps<{
    align?: 'left' | 'right'
    maxVisibleItems?: number
    scrollable?: boolean
  }>(),
  {
    align: 'left',
    maxVisibleItems: 5,
    scrollable: true,
  },
)

const emit = defineEmits<{
  open: []
  close: []
}>()

const root = ref<HTMLElement | null>(null)
const panel = ref<HTMLElement | null>(null)
const open = ref(false)
const panelPosition = ref({ left: 0, top: 0, availableHeight: 0 })
const id = `dropdown-${useId()}`
const triggerId = `${id}-trigger`
const menuId = `${id}-menu`

const triggerAttrs = computed(() => ({
  id: triggerId,
  'aria-controls': menuId,
  'aria-expanded': open.value,
  'aria-haspopup': 'menu' as const,
  'data-dropdown-trigger': '',
}))

const bodyStyle = computed(() =>
  props.scrollable
    ? {
        maxHeight: `${props.maxVisibleItems * 2.75}rem`,
      }
    : undefined,
)

const panelStyle = computed(() => ({
  left: `${panelPosition.value.left}px`,
  top: `${panelPosition.value.top}px`,
  maxHeight: `${panelPosition.value.availableHeight}px`,
}))

function triggerElement(): HTMLElement | null {
  return root.value?.querySelector<HTMLElement>('[data-dropdown-trigger]') ?? null
}

function positionPanel() {
  if (!open.value || !panel.value) return
  const trigger = triggerElement()
  if (!trigger) return

  const viewportPadding = 16
  const gap = 8
  const triggerRect = trigger.getBoundingClientRect()
  const panelWidth = panel.value.offsetWidth
  const preferredLeft =
    props.align === 'right'
      ? triggerRect.right - panelWidth
      : triggerRect.left
  const maxLeft = Math.max(viewportPadding, window.innerWidth - panelWidth - viewportPadding)
  const left = Math.min(Math.max(preferredLeft, viewportPadding), maxLeft)
  const top = triggerRect.bottom + gap

  panelPosition.value = {
    left,
    top,
    availableHeight: Math.max(0, window.innerHeight - top - viewportPadding),
  }
}

function toggle(event?: Event) {
  event?.stopPropagation()
  if (open.value) close()
  else {
    open.value = true
    emit('open')
    void nextTick(positionPanel)
  }
}

function close(options: { restoreFocus?: boolean } = {}) {
  if (!open.value) return
  open.value = false
  emit('close')
  if (options.restoreFocus) {
    void nextTick(() => triggerElement()?.focus())
  }
}

function onPointerDown(event: PointerEvent) {
  if (root.value && !root.value.contains(event.target as Node)) close()
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    close({ restoreFocus: true })
  }
}

onMounted(() => {
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', positionPanel)
  window.addEventListener('scroll', positionPanel, true)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', positionPanel)
  window.removeEventListener('scroll', positionPanel, true)
})

defineExpose({ close, open })
</script>

<template>
  <div ref="root" class="dropdown-menu">
    <slot
      name="trigger"
      :open="open"
      :toggle="toggle"
      :trigger-attrs="triggerAttrs"
    />

    <Transition name="dropdown">
      <div
        v-if="open"
        ref="panel"
        :id="menuId"
        class="dropdown-panel"
        :class="`align-${align}`"
        :style="panelStyle"
        role="menu"
        :aria-labelledby="triggerId"
      >
        <slot name="header" :close="close" />
        <div
          class="dropdown-body"
          :class="{ scrollable }"
          :style="bodyStyle"
        >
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
  width: max-content;
  max-width: calc(100vw - 2rem);
  overflow-x: hidden;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  box-shadow: var(--shadow-large);
  display: flex;
  flex-direction: column;
}

.dropdown-body {
  min-width: 0;
  max-height: inherit;
  overflow-x: hidden;
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
  scrollbar-width: thin;
}

.dropdown-body::-webkit-scrollbar {
  width: 11px;
}

.dropdown-body::-webkit-scrollbar-track {
  background: var(--scrollbar-track);
}

.dropdown-body::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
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
