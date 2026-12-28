<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { renderMarkdown } from "../lib/markdown";

const props = withDefaults(
  defineProps<{
    modelValue?: string | null;
    editing?: boolean;
    placeholder?: string;
    ariaLabel?: string;
  }>(),
  {
    modelValue: "",
    editing: false,
    placeholder: "",
    ariaLabel: "Description",
  }
);
const emit = defineEmits<{ "update:modelValue": [value: string] }>();

const textarea = ref<HTMLTextAreaElement | null>(null);

const source = computed(() => props.modelValue ?? "");
const html = computed(() => (source.value.trim() ? renderMarkdown(source.value) : ""));

function commit(value: string, start: number, end: number) {
  emit("update:modelValue", value);
  void nextTick(() => {
    const el = textarea.value;
    if (!el) return;
    el.focus();
    el.setSelectionRange(start, end);
  });
}

function wrap(prefix: string, suffix = prefix, fallback = "text") {
  const el = textarea.value;
  const value = source.value;
  const start = el?.selectionStart ?? value.length;
  const end = el?.selectionEnd ?? value.length;
  const selected = value.slice(start, end) || fallback;
  const next = `${value.slice(0, start)}${prefix}${selected}${suffix}${value.slice(end)}`;
  const inner = start + prefix.length;
  commit(next, inner, inner + selected.length);
}

function prefixLines(kind: "ul" | "ol") {
  const el = textarea.value;
  const value = source.value;
  const start = el?.selectionStart ?? value.length;
  const end = el?.selectionEnd ?? value.length;
  const from = value.lastIndexOf("\n", Math.max(0, start - 1)) + 1;
  const selected = value.slice(from, end) || "item";
  const nextBlock = selected
    .split("\n")
    .map((line, index) => (kind === "ol" ? `${index + 1}. ${line}` : `- ${line}`))
    .join("\n");
  const next = `${value.slice(0, from)}${nextBlock}${value.slice(end)}`;
  commit(next, from, from + nextBlock.length);
}

function insertLink() {
  const href = window.prompt("Link URL");
  if (!href) return;
  wrap("[", `](${href})`, "link");
}
</script>

<template>
  <div class="markdown-note" :class="{ editing }">
    <template v-if="editing">
      <div class="toolbar" role="toolbar" :aria-label="`${ariaLabel} formatting`">
        <button type="button" title="Bold" aria-label="Bold" @click="wrap('**')">
          <i class="fa-solid fa-bold" aria-hidden="true" />
        </button>
        <button type="button" title="Italic" aria-label="Italic" @click="wrap('*')">
          <i class="fa-solid fa-italic" aria-hidden="true" />
        </button>
        <button
          type="button"
          title="Bulleted list"
          aria-label="Bulleted list"
          @click="prefixLines('ul')"
        >
          <i class="fa-solid fa-list-ul" aria-hidden="true" />
        </button>
        <button
          type="button"
          title="Numbered list"
          aria-label="Numbered list"
          @click="prefixLines('ol')"
        >
          <i class="fa-solid fa-list-ol" aria-hidden="true" />
        </button>
        <button type="button" title="Link" aria-label="Link" @click="insertLink">
          <i class="fa-solid fa-link" aria-hidden="true" />
        </button>
      </div>
      <textarea
        ref="textarea"
        :value="source"
        :placeholder="placeholder"
        :aria-label="ariaLabel"
        rows="5"
        @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
      />
    </template>
    <div v-else-if="html" class="prose" v-html="html" />
  </div>
</template>

<style scoped>
.markdown-note {
  display: grid;
  min-width: 0;
  gap: var(--numbers-8);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--numbers-4);
}

.toolbar button {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-tertiary);
  cursor: pointer;
}

.toolbar button:hover {
  color: var(--content-brand);
}

textarea {
  width: 100%;
  min-width: 0;
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
  resize: vertical;
}

.prose {
  color: var(--content-secondary);
  font-size: var(--text-size-body-compact);
  line-height: var(--line-height-copy);
}

.prose :deep(p),
.prose :deep(ul),
.prose :deep(ol) {
  margin: 0 0 var(--numbers-8);
}

.prose :deep(p:last-child),
.prose :deep(ul:last-child),
.prose :deep(ol:last-child) {
  margin-bottom: 0;
}

.prose :deep(a) {
  color: var(--content-brand);
}

.prose :deep(ul),
.prose :deep(ol) {
  padding-left: var(--numbers-20);
}
</style>
