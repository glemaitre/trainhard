<script setup lang="ts">
import { computed, ref, watch } from "vue";

const props = defineProps<{
  url: string;
}>();

const emit = defineEmits<{
  copied: [];
}>();

const copied = ref(false);
const copyFailed = ref(false);

const fullUrl = computed(() => {
  if (/^https?:\/\//.test(props.url)) return props.url;
  const path = props.url.startsWith("/") ? props.url : `/${props.url}`;
  return `${window.location.origin}${path}`;
});

async function copy() {
  copyFailed.value = false;
  try {
    await navigator.clipboard.writeText(fullUrl.value);
    copied.value = true;
    emit("copied");
  } catch {
    copied.value = false;
    copyFailed.value = true;
  }
}

watch(
  () => props.url,
  () => {
    copied.value = false;
    copyFailed.value = false;
  }
);
</script>

<template>
  <div class="copy-link">
    <code class="link-url">{{ fullUrl }}</code>
    <button type="button" class="copy-btn" aria-live="polite" @click="copy">
      {{ copied ? "Copied" : copyFailed ? "Copy failed" : "Copy" }}
    </button>
  </div>
</template>

<style scoped>
.copy-link {
  display: flex;
  align-items: center;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  gap: var(--numbers-10);

  .link-url {
    min-width: 0;
    flex: 1;
    font-family: var(--font-family-mono);
    font-size: var(--text-size-caption);
    overflow-wrap: anywhere;
  }

  .copy-btn {
    flex-shrink: 0;
    padding: var(--numbers-6) var(--numbers-10);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-semibold);
  }

  .copy-btn:focus-visible {
    border-color: var(--border-focus);
    box-shadow: var(--focus-ring);
    outline: none;
  }

  .copy-btn:hover {
    border-color: var(--color-brand);
    color: var(--content-brand);
  }
}
</style>
