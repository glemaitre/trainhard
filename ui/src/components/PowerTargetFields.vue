<script setup lang="ts">
import { computed } from "vue";
import type { PowerBasis, PowerTarget } from "../lib/api";
import { hasPositiveWeight, scalePower } from "../lib/format";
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
    perKg?: boolean;
    weightKg?: number | null;
  }>(),
  {
    label: "",
    basisAriaLabel: "Power basis",
    valueAriaLabel: "Power value",
    perKg: false,
    weightKg: null,
  }
);
const emit = defineEmits<{ "update:modelValue": [value: PowerTarget] }>();

const displayPerKg = computed(() => props.perKg && hasPositiveWeight(props.weightKg));
const basisOptions = computed(() =>
  BASIS_OPTIONS.map((option) =>
    option.value === "watts" && displayPerKg.value ? { ...option, label: "W/kg" } : option
  )
);

function displayValue(target: PowerTarget): number | null {
  if (target.basis === "free" || target.value == null) return null;
  if (target.basis !== "watts") return Math.round(target.value * 1000) / 10;
  if (!displayPerKg.value) return Math.round(target.value);
  return Math.round(scalePower(target.value, true, props.weightKg) * 100) / 100;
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
  // Normalize floating-point noise without rounding to whole watts.
  emit("update:modelValue", {
    basis: current.basis,
    value:
      current.basis === "watts"
        ? displayPerKg.value
          ? Number((raw * props.weightKg!).toPrecision(12))
          : raw
        : raw / 100,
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
        :integer="modelValue.basis === 'watts' && !displayPerKg"
        :digits="modelValue.basis === 'watts' && displayPerKg ? 2 : undefined"
        :min="0"
        :model-value="displayValue(modelValue)"
        @update:model-value="changePowerValue"
      />
      <MenuSelect
        :model-value="modelValue.basis"
        :options="basisOptions"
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
