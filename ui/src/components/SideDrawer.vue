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

function close() {
  emit("close");
}

function onKeydown(event: KeyboardEvent) {
  if (event.key !== "Escape") return;
  event.preventDefault();
  close();
}

watch(
  () => props.open,
  (open) => {
    if (open) void nextTick(() => surface.value?.focus());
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
  height: calc(100dvh - 2rem);
  min-height: 0;
  box-sizing: border-box;
  flex-direction: column;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-lg);
  margin: 1rem 1rem 1rem 0;
  background: var(--background-primary);
  box-shadow: var(--shadow-modal);
  outline: none;
}

.toolbar {
  display: flex;
  min-height: 3rem;
  flex-shrink: 0;
  align-items: center;
  border-bottom: 1px solid var(--border-primary);
}

.title {
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-muted);
}

.scroller {
  min-width: 0;
  height: 100%;
  min-height: 0;
  flex: 1 1 auto;
}

.body {
  min-height: 100%;
  padding: 1rem;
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

@media (width < 800px) {
  .surface {
    width: calc(100dvw - 1rem) !important;
    max-width: none;
    height: calc(100dvh - 1rem);
    margin: 0.5rem;
  }
}
</style>
