<script setup lang="ts">
import type { PowerBasis, PowerTarget } from "../lib/api";
import MenuSelect from "./MenuSelect.vue";
import NumericInput from "./NumericInput.vue";

const BASIS_OPTIONS = [
  { value: "ftp", label: "% FTP" },
  { value: "map", label: "% MAP" },
  { value: "watts", label: "Watts" },
];

const props = withDefaults(
  defineProps<{
    modelValue: PowerTarget;
    label?: string;
    basisAriaLabel?: string;
    valueAriaLabel?: string;
  }>(),
  {
    label: "",
    basisAriaLabel: "Power basis",
    valueAriaLabel: "Power value",
  }
);
const emit = defineEmits<{ "update:modelValue": [value: PowerTarget] }>();

function displayValue(target: PowerTarget): number | null {
  if (target.basis === "free" || target.value == null) return null;
  return target.basis === "watts" ? Math.round(target.value) : Math.round(target.value * 1000) / 10;
}

function changePowerBasis(basis: PowerBasis) {
  const defaults: Record<Exclude<PowerBasis, "free">, number> = {
    ftp: 0.65,
    map: 0.575,
    watts: 180,
  };
  const current = props.modelValue;
  if (basis === "free") {
    emit("update:modelValue", { basis: "free", value: null });
    return;
  }
  const keepRatio =
    current.basis !== "free" &&
    current.basis !== "watts" &&
    basis !== "watts" &&
    current.value != null;
  emit("update:modelValue", {
    basis,
    value: keepRatio ? current.value : defaults[basis],
  });
}

function changePowerValue(raw: number | null) {
  const current = props.modelValue;
  if (current.basis === "free" || raw == null) return;
  emit("update:modelValue", {
    basis: current.basis,
    value: current.basis === "watts" ? raw : raw / 100,
  });
}
</script>

<template>
  <div class="power-target-fields">
    <span v-if="label" class="caption">{{ label }}</span>
    <div class="controls">
      <NumericInput
        v-if="modelValue.basis !== 'free'"
        class="power-value"
        size="6"
        maxlength="6"
        :aria-label="valueAriaLabel"
        :integer="modelValue.basis === 'watts'"
        :min="0"
        :model-value="displayValue(modelValue)"
        @update:model-value="changePowerValue"
      />
      <MenuSelect
        :model-value="modelValue.basis"
        :options="BASIS_OPTIONS"
        :aria-label="basisAriaLabel"
        align="left"
        @update:model-value="changePowerBasis($event as PowerBasis)"
      />
    </div>
  </div>
</template>

<style scoped>
.power-target-fields {
  display: grid;
  gap: var(--numbers-4);
  justify-items: start;
}

.caption {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.controls {
  display: flex;
  align-items: center;
  gap: var(--numbers-8);
}

.controls :deep(.menu-select),
.controls :deep(.dropdown-menu),
.controls :deep(.trigger) {
  width: max-content;
  min-width: 0;
  max-width: max-content;
}

.controls :deep(.power-value) {
  width: 6ch;
  min-width: 6ch;
  max-width: 6ch;
  box-sizing: content-box;
  flex: none;
}
</style>
