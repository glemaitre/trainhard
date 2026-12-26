import { computed, ref, watch } from "vue";

export type PowerUnit = "W" | "W/kg";

const STORAGE_KEY = "trainhard-power-unit";

function readStoredUnit(): PowerUnit {
  try {
    if (localStorage.getItem(STORAGE_KEY) === "W/kg") return "W/kg";
  } catch {
    /* storage may be disabled */
  }
  return "W";
}

const unit = ref<PowerUnit>(readStoredUnit());
const perKg = computed({
  get: () => unit.value === "W/kg",
  set: (value: boolean) => {
    unit.value = value ? "W/kg" : "W";
  },
});

watch(unit, (value) => {
  try {
    localStorage.setItem(STORAGE_KEY, value);
  } catch {
    /* ignore */
  }
});

export function usePowerUnit() {
  return { unit, perKg };
}
