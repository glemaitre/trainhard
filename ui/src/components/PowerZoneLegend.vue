<script setup lang="ts">
import { computed } from "vue";
import { ZONE_COLOR_TOKENS, type ZoneDisplay } from "../lib/zones";

const { ftpAvailable, mapAvailable } = defineProps<{
  ftpAvailable: boolean;
  mapAvailable: boolean;
}>();

const zoneDisplay = defineModel<ZoneDisplay>({ required: true });

const emit = defineEmits<{
  done: [];
}>();

const options = computed(() => [
  { value: "none" as const, label: "No zones", disabled: false },
  { value: "coggan" as const, label: "Coggan (FTP)", disabled: !ftpAvailable },
  { value: "grappe" as const, label: "Grappe (MAP)", disabled: !mapAvailable },
]);

function select(value: ZoneDisplay, disabled: boolean) {
  if (disabled) return;
  zoneDisplay.value = value;
  emit("done");
}
</script>

<template>
  <section class="section">
    <h3 class="heading">Zones</h3>
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      class="option"
      :class="{ selected: option.value === zoneDisplay }"
      :disabled="option.disabled"
      role="menuitemradio"
      :aria-checked="option.value === zoneDisplay"
      @click="select(option.value, option.disabled)"
    >
      <span v-if="option.value !== 'none'" class="preview" aria-hidden="true">
        <span
          v-for="token in ZONE_COLOR_TOKENS"
          :key="token"
          class="preview-segment"
          :style="{ background: `var(${token})` }"
        />
      </span>
      <span v-else class="preview none" aria-hidden="true" />
      <span>{{ option.label }}</span>
    </button>
  </section>
</template>

<style scoped>
.section {
  display: flex;
  min-width: 14rem;
  flex-direction: column;
  padding-bottom: var(--numbers-6);
  border-top: var(--stroke-width-md) solid var(--border-primary);
}

.heading {
  padding: var(--numbers-10) var(--numbers-12) var(--numbers-6);
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

/* Indented under the heading, so the rows read as belonging to the section. */
.option {
  display: flex;
  width: 100%;
  min-height: var(--numbers-36);
  align-items: center;
  padding: var(--numbers-6) var(--numbers-16) var(--numbers-6) var(--numbers-26);
  border: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-9);
  text-align: left;
  white-space: nowrap;
}

.option.selected {
  color: var(--content-brand);
}

.option:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

.option:hover:not(:disabled) {
  background: var(--background-hover);
}

.preview {
  display: inline-flex;
  overflow: hidden;
  width: var(--numbers-36);
  height: var(--numbers-8);
  flex-shrink: 0;
  border-radius: var(--radius-sm);
}

.preview-segment {
  min-width: 0;
  flex: 1;
}

.preview.none {
  border: var(--stroke-width-md) solid var(--border-secondary);
  background: var(--background-tertiary);
}
</style>
