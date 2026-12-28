<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, useId, watch } from "vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    title: string;
    titleIcon?: string;
    message: string;
    detail?: string | null;
    confirmText?: string;
    cancelText?: string;
  }>(),
  {
    titleIcon: "fa-solid fa-trash",
    confirmText: "Delete",
    cancelText: "Cancel",
  }
);
const emit = defineEmits<{ confirm: []; cancel: [] }>();

const messageId = `confirm-message-${useId()}`;
const dialog = ref<HTMLElement | null>(null);
const cancelButton = ref<HTMLButtonElement | null>(null);
let previousFocus: HTMLElement | null = null;

function focusables(): HTMLElement[] {
  if (!dialog.value) return [];
  return Array.from(
    dialog.value.querySelectorAll<HTMLElement>(
      'button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    )
  );
}

function onKeyDown(event: KeyboardEvent) {
  if (!props.open) return;
  if (event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    emit("cancel");
    return;
  }
  if (event.key !== "Tab") return;
  const items = focusables();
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

watch(
  () => props.open,
  (open, wasOpen) => {
    if (open) {
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      void nextTick(() => cancelButton.value?.focus());
    } else if (wasOpen) {
      const target = previousFocus;
      previousFocus = null;
      void nextTick(() => target?.focus());
    }
  },
  { immediate: true }
);

onMounted(() => document.addEventListener("keydown", onKeyDown, true));
onUnmounted(() => document.removeEventListener("keydown", onKeyDown, true));
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="confirm-dialog" @click.self="emit('cancel')">
      <div
        ref="dialog"
        class="dialog"
        role="alertdialog"
        aria-modal="true"
        :aria-label="title"
        :aria-describedby="messageId"
      >
        <header class="head">
          <div class="title">
            <span class="icon" aria-hidden="true">
              <i :class="titleIcon" />
            </span>
            <h3>{{ title }}</h3>
          </div>
          <button type="button" class="close" aria-label="Close" @click="emit('cancel')">
            <i class="fa-solid fa-xmark" aria-hidden="true" />
          </button>
        </header>
        <div class="body">
          <p :id="messageId" class="message">{{ message }}</p>
          <p v-if="detail" class="detail">{{ detail }}</p>
        </div>
        <footer class="actions">
          <button ref="cancelButton" type="button" class="ghost" @click="emit('cancel')">
            {{ cancelText }}
          </button>
          <button type="button" class="confirm" @click="emit('confirm')">{{ confirmText }}</button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.confirm-dialog {
  position: fixed;
  z-index: 3000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--numbers-24);
  background: var(--background-overlay);
  inset: 0;
}

.dialog {
  width: min(480px, 100%);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-lg);
  background: var(--background-primary);
  box-shadow: var(--shadow-modal);
}

.head,
.actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--numbers-16);
  gap: var(--numbers-16);
}

.head {
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
}

.title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-8);
}

.title h3 {
  margin: 0;
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

.icon {
  display: inline-flex;
  width: var(--numbers-40);
  height: var(--numbers-40);
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: var(--numbers-6);
  background: var(--background-negative-subtle);
  color: var(--content-negative);
}

.close {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
}

.close:hover {
  background: var(--background-hover);
  color: var(--content-primary);
}

.body {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-16);
  gap: var(--numbers-8);
}

.message,
.detail {
  margin: 0;
  color: var(--content-secondary);
}

.detail {
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.actions {
  justify-content: flex-end;
  border-top: var(--stroke-width-md) solid var(--border-primary);
}

.ghost,
.confirm {
  padding: var(--numbers-8) var(--numbers-16);
  border-radius: var(--radius-sm);
  cursor: pointer;
  font: inherit;
}

.ghost {
  border: 0;
  background: transparent;
  color: var(--content-primary);
}

.ghost:hover {
  background: var(--background-hover);
}

.confirm {
  border: var(--stroke-width-md) solid var(--border-negative);
  background: var(--background-negative-subtle);
  color: var(--content-negative);
}

.confirm:hover {
  background: var(--data-negative-fill-soft);
}
</style>
