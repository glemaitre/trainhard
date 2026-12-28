<script setup lang="ts">
import { nextTick, ref, watch } from "vue";
import Simplebar from "simplebar-vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    ariaLabel?: string;
    width?: string;
    maxWidth?: string;
  }>(),
  {
    ariaLabel: "Details",
    width: "88dvw",
    maxWidth: "50dvw",
  }
);

const emit = defineEmits<{ close: [] }>();

const surface = ref<HTMLElement | null>(null);
let previousFocus: HTMLElement | null = null;

function focusables(): HTMLElement[] {
  if (!surface.value) return [];
  return Array.from(
    surface.value.querySelectorAll<HTMLElement>(
      'button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    )
  ).filter((el) => el.offsetParent !== null);
}

function close() {
  emit("close");
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape") {
    event.preventDefault();
    close();
    return;
  }
  if (event.key !== "Tab") return;
  const items = focusables();
  if (items.length === 0) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (
    event.shiftKey &&
    (document.activeElement === first || document.activeElement === surface.value)
  ) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

watch(
  () => props.open,
  (open, wasOpen) => {
    if (open) {
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      void nextTick(() => surface.value?.focus());
    } else if (wasOpen) {
      const target = previousFocus;
      previousFocus = null;
      void nextTick(() => target?.focus());
    }
  },
  { immediate: true }
);
</script>

<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div v-if="open" class="drawer" @keydown="onKeydown">
        <button
          type="button"
          class="backdrop"
          tabindex="-1"
          aria-label="Close details"
          @click="close"
        />
        <section
          ref="surface"
          class="surface"
          role="dialog"
          aria-modal="true"
          :aria-label="ariaLabel"
          tabindex="-1"
          :style="{ width, maxWidth }"
        >
          <header class="toolbar">
            <slot name="toolbar" />
          </header>
          <div v-if="$slots.title" class="title">
            <slot name="title" />
          </div>
          <Simplebar class="scroller">
            <div class="body">
              <slot />
            </div>
          </Simplebar>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.drawer {
  position: fixed;
  z-index: 2000;
  display: flex;
  justify-content: flex-end;
  background: var(--background-overlay);
  inset: 0;
}

.backdrop {
  position: absolute;
  z-index: 0;
  border: 0;
  background: transparent;
  cursor: default;
  inset: 0;
}

.surface {
  position: relative;
  z-index: 1;
  display: flex;
  overflow: hidden;
  max-width: 100dvw;
  height: calc(100dvh - var(--numbers-32));
  min-height: 0;
  box-sizing: border-box;
  flex-direction: column;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  margin: var(--numbers-16) var(--numbers-16) var(--numbers-16) 0;
  background: var(--background-primary);
  box-shadow: var(--shadow-modal);
  outline: none;
}

.toolbar {
  display: flex;
  min-height: var(--numbers-48);
  flex-shrink: 0;
  align-items: center;
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
}

.title {
  padding: var(--numbers-12) var(--numbers-16);
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
}

.scroller {
  min-width: 0;
  height: 100%;
  min-height: 0;
  flex: 1 1 auto;
}

.body {
  min-height: 100%;
  padding: var(--numbers-16);
}

.drawer-enter-active,
.drawer-leave-active {
  transition: background 0.18s ease;
}

.drawer-enter-active .surface,
.drawer-leave-active .surface {
  transition: transform 0.18s ease;
}

.drawer-enter-from,
.drawer-leave-to {
  background: transparent;
}

.drawer-enter-from .surface,
.drawer-leave-to .surface {
  transform: translateX(100%);
}

@media (width <= 800px) {
  .surface {
    width: calc(100dvw - var(--numbers-16)) !important;
    max-width: none !important;
    height: calc(100dvh - var(--numbers-16));
    margin: var(--numbers-8);
  }
}
</style>
