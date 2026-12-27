<script setup lang="ts">
import { computed, ref, watch } from "vue";

const props = defineProps<{
  url: string;
}>();

const emit = defineEmits<{
  copied: [];
}>();

const copied = ref(false);

const fullUrl = computed(() => {
  if (/^https?:\/\//.test(props.url)) return props.url;
  const path = props.url.startsWith("/") ? props.url : `/${props.url}`;
  return `${window.location.origin}${path}`;
});

async function copy() {
  try {
    await navigator.clipboard.writeText(fullUrl.value);
    copied.value = true;
    emit("copied");
  } catch {
    copied.value = false;
  }
}

watch(
  () => props.url,
  () => {
    copied.value = false;
  }
);
</script>

<template>
  <div class="copy-link">
    <code class="link-url">{{ fullUrl }}</code>
    <button type="button" class="copy-btn" @click="copy">
      {{ copied ? "Copied" : "Copy" }}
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

  .copy-btn:hover {
    border-color: var(--color-brand);
    color: var(--color-brand);
  }
}
</style>
