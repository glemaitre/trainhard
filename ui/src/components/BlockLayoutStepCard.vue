<script setup lang="ts">
import { computed, ref } from "vue";
import type {
  CadenceTarget,
  HeartRateTarget,
  PowerBasis,
  PowerTarget,
  BlockLayoutStep,
} from "../lib/api";
import { fmtKm, fmtNumber, fmtSecondsAsHMS } from "../lib/format";
import {
  MAX_DISTANCE_KM,
  formatPowerTarget,
  powerMidpoint,
  powerTargetLabel,
} from "../lib/blockLayout";
import DropdownMenu from "./DropdownMenu.vue";
import DurationInput from "./DurationInput.vue";
import ExpandableCard from "./ExpandableCard.vue";
import NumericInput from "./NumericInput.vue";

const props = withDefaults(
  defineProps<{
    step: BlockLayoutStep;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    removable?: boolean;
    editing?: boolean | null;
    hideActions?: boolean;
    convertible?: boolean;
  }>(),
  {
    ftpWatts: null,
    mapWatts: null,
    removable: true,
    editing: null,
    hideActions: false,
    convertible: false,
  }
);
const emit = defineEmits<{
  patch: [Partial<BlockLayoutStep>];
  remove: [];
  convert: [];
}>();

const localEditing = ref(false);

const label = computed(() => powerTargetLabel(props.step.power));
const isEditing = computed(() => props.editing ?? localEditing.value);

const endLabel = computed(() => {
  const end = props.step.end;
  if (end.kind === "time") return fmtSecondsAsHMS(end.duration_s);
  if (end.kind === "distance") return fmtKm(end.distance_m);
  return "Open";
});

const powerLabel = computed(() =>
  formatPowerTarget(props.step.power, props.ftpWatts, props.mapWatts)
);

const secondary = computed(() => {
  const target = props.step.cadence ?? props.step.hr;
  if (!target) return null;
  const isCadence = props.step.cadence != null;
  const min = secondaryValue(target, "min");
  const max = secondaryValue(target, "max");
  const unit = isCadence ? "rpm" : "bpm";
  return {
    label: isCadence ? "Cadence" : "Heart rate",
    icon: isCadence ? "fa-solid fa-rotate" : "fa-solid fa-heart-pulse",
    value:
      min != null && max != null && min !== max
        ? `${fmtNumber(min)}–${fmtNumber(max)} ${unit}`
        : `${fmtNumber(min ?? max)} ${unit}`,
  };
});

function normalized(power: PowerTarget): Partial<BlockLayoutStep> {
  return { label: powerTargetLabel(power), power };
}

function changePowerBasis(basis: PowerBasis) {
  const defaults: Record<Exclude<PowerBasis, "free">, [number, number]> = {
    ftp: [0.56, 0.75],
    map: [0.5, 0.65],
    watts: [150, 200],
  };
  const power: PowerTarget =
    basis === "free"
      ? { basis: "free", value: null, min: null, max: null }
      : { basis, value: null, min: defaults[basis][0], max: defaults[basis][1] };
  emit("patch", normalized(power));
}

function rangeValue(target: PowerTarget, edge: "min" | "max"): number | null {
  const value = target[edge] ?? target.value;
  if (value == null) return null;
  return target.basis === "watts" ? Math.round(value) : Math.round(value * 1000) / 10;
}

function changePowerRange(edge: "min" | "max", raw: number | null) {
  const current = props.step.power;
  if (current.basis === "free" || raw == null) return;
  const value = current.basis === "watts" ? raw : raw / 100;
  const midpoint = powerMidpoint(current) ?? value;
  const min = edge === "min" ? value : (current.min ?? midpoint);
  const max = edge === "max" ? value : (current.max ?? midpoint);
  emit(
    "patch",
    normalized({
      basis: current.basis,
      value: null,
      min: Math.min(min, max),
      max: Math.max(min, max),
    })
  );
}

function changeEndKind(kind: "time" | "distance" | "open") {
  if (kind === "time") emit("patch", { end: { kind: "time", duration_s: 300 } });
  else if (kind === "distance") emit("patch", { end: { kind: "distance", distance_m: 5000 } });
  else emit("patch", { end: { kind: "open" } });
}

function secondaryKind(): "none" | "cadence" | "hr" {
  return props.step.cadence ? "cadence" : props.step.hr ? "hr" : "none";
}

function changeSecondary(kind: "none" | "cadence" | "hr") {
  emit("patch", {
    cadence: kind === "cadence" ? { target: null, min: 80, max: 95 } : null,
    hr: kind === "hr" ? { target: null, min: 130, max: 150 } : null,
  });
}

function secondaryValue(
  target: CadenceTarget | HeartRateTarget | null | undefined,
  edge: "min" | "max"
): number | null {
  return target?.[edge] ?? target?.target ?? null;
}

function changeSecondaryRange(edge: "min" | "max", value: number | null) {
  const key = props.step.cadence ? "cadence" : "hr";
  const target = props.step[key];
  if (!target) return;
  emit("patch", { [key]: { ...target, target: null, [edge]: value } });
}
</script>

<template>
  <ExpandableCard
    class="step-card"
    :title="label"
    icon="fa-solid fa-bolt"
    :is-expandable="false"
    :aria-label="label"
  >
    <template v-if="!hideActions" #actions>
      <button
        v-if="isEditing"
        type="button"
        class="icon-action"
        :aria-label="`Done editing ${label}`"
        title="Done"
        @click="localEditing = false"
      >
        <i class="fa-solid fa-check" aria-hidden="true" />
      </button>
      <DropdownMenu v-else align="right" :scrollable="false">
        <template #trigger="{ open, toggle, triggerAttrs }">
          <button
            v-bind="triggerAttrs"
            type="button"
            class="icon-action"
            :class="{ open }"
            :aria-label="`Actions for ${label}`"
            title="Actions"
            @click="toggle"
          >
            <i class="fa-solid fa-ellipsis-vertical" aria-hidden="true" />
          </button>
        </template>
        <template #default="{ close }">
          <button
            type="button"
            class="menu-option"
            role="menuitem"
            :aria-label="`Edit ${label}`"
            @click="
              () => {
                close();
                localEditing = true;
              }
            "
          >
            <i class="fa-solid fa-pen" aria-hidden="true" />
            Edit
          </button>
          <button
            v-if="convertible"
            type="button"
            class="menu-option"
            role="menuitem"
            :aria-label="`Convert ${label} to repeated block`"
            @click="
              () => {
                close();
                emit('convert');
              }
            "
          >
            <i class="fa-solid fa-repeat" aria-hidden="true" />
            Convert to repeated block
          </button>
          <button
            type="button"
            class="menu-option danger"
            role="menuitem"
            :aria-label="`Remove ${label}`"
            :disabled="!removable"
            @click="
              () => {
                if (!removable) return;
                close();
                emit('remove');
              }
            "
          >
            <i class="fa-solid fa-trash" aria-hidden="true" />
            Remove
          </button>
        </template>
      </DropdownMenu>
    </template>

    <div v-if="!isEditing" class="recap">
      <div>
        <span class="caption">
          <i class="fa-solid fa-clock" aria-hidden="true" />
          End
        </span>
        <strong>{{ endLabel }}</strong>
      </div>
      <div>
        <span class="caption">
          <i class="fa-solid fa-bolt" aria-hidden="true" />
          Power
        </span>
        <strong>{{ powerLabel }}</strong>
      </div>
      <div v-if="secondary">
        <span class="caption">
          <i :class="secondary.icon" aria-hidden="true" />
          {{ secondary.label }}
        </span>
        <strong>{{ secondary.value }}</strong>
      </div>
    </div>

    <div v-else class="block-fields">
      <label>
        End
        <select
          :value="step.end.kind"
          @change="
            changeEndKind(
              ($event.target as HTMLSelectElement).value as 'time' | 'distance' | 'open'
            )
          "
        >
          <option value="time">Time</option>
          <option value="distance">Distance</option>
          <option value="open">Open</option>
        </select>
      </label>
      <label v-if="step.end.kind === 'time'">
        Duration
        <DurationInput
          aria-label="Step duration"
          :min="60"
          :model-value="step.end.duration_s"
          @update:model-value="
            (value) => value != null && emit('patch', { end: { kind: 'time', duration_s: value } })
          "
        />
      </label>
      <label v-else-if="step.end.kind === 'distance'">
        Kilometres
        <NumericInput
          :min="0.1"
          :max="MAX_DISTANCE_KM"
          size="7"
          :model-value="step.end.distance_m / 1000"
          @update:model-value="
            (value) =>
              value != null &&
              emit('patch', { end: { kind: 'distance', distance_m: value * 1000 } })
          "
        />
      </label>
      <label>
        Power
        <select
          :value="step.power.basis"
          @change="changePowerBasis(($event.target as HTMLSelectElement).value as PowerBasis)"
        >
          <option value="ftp">FTP zones</option>
          <option value="map">MAP zones</option>
          <option value="watts">Watts</option>
          <option value="free">Free</option>
        </select>
      </label>
      <template v-if="step.power.basis !== 'free'">
        <label>
          Minimum
          <NumericInput
            aria-label="Minimum power"
            :integer="step.power.basis === 'watts'"
            :min="0"
            :model-value="rangeValue(step.power, 'min')"
            @update:model-value="(value) => changePowerRange('min', value)"
          />
        </label>
        <label>
          Maximum
          <NumericInput
            aria-label="Maximum power"
            :integer="step.power.basis === 'watts'"
            :min="0"
            :model-value="rangeValue(step.power, 'max')"
            @update:model-value="(value) => changePowerRange('max', value)"
          />
        </label>
      </template>
      <label>
        Secondary target
        <select
          :value="secondaryKind()"
          @change="
            changeSecondary(($event.target as HTMLSelectElement).value as 'none' | 'cadence' | 'hr')
          "
        >
          <option value="none">None</option>
          <option value="cadence">Cadence</option>
          <option value="hr">Heart rate</option>
        </select>
      </label>
      <template v-if="step.cadence || step.hr">
        <label>
          Minimum
          <NumericInput
            aria-label="Minimum secondary target"
            integer
            :model-value="secondaryValue(step.cadence ?? step.hr, 'min')"
            @update:model-value="(value) => changeSecondaryRange('min', value)"
          />
        </label>
        <label>
          Maximum
          <NumericInput
            aria-label="Maximum secondary target"
            integer
            :model-value="secondaryValue(step.cadence ?? step.hr, 'max')"
            @update:model-value="(value) => changeSecondaryRange('max', value)"
          />
        </label>
      </template>
    </div>
  </ExpandableCard>
</template>

<style scoped>
.step-card {
  .icon-action {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    flex-shrink: 0;
    align-items: center;
    justify-content: center;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--content-tertiary);
    cursor: pointer;
    font: inherit;
  }

  .icon-action:disabled {
    color: var(--content-muted);
    cursor: not-allowed;
  }

  .icon-action:hover:not(:disabled),
  .icon-action.open {
    color: var(--color-brand);
  }

  .menu-option {
    display: flex;
    width: 100%;
    min-height: var(--numbers-44);
    align-items: center;
    padding: var(--numbers-9) var(--numbers-11);
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    gap: var(--numbers-8);
    text-align: left;
    white-space: nowrap;
  }

  .menu-option i {
    width: var(--numbers-16);
    text-align: center;
  }

  .menu-option.danger {
    color: var(--content-negative);
  }

  .menu-option:disabled,
  .menu-option.danger:disabled {
    color: var(--content-muted);
    cursor: not-allowed;
  }

  .menu-option:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--color-brand);
  }

  .menu-option.danger:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--content-negative);
  }

  .recap,
  .block-fields {
    display: grid;
    gap: var(--numbers-10);
    grid-template-columns: repeat(auto-fit, minmax(var(--numbers-128), 1fr));
  }

  .recap > div {
    display: grid;
    min-width: 0;
    gap: var(--numbers-4);
  }

  .recap strong {
    overflow: hidden;
    min-width: 0;
    color: var(--content-primary);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .caption {
    display: inline-flex;
    min-width: 0;
    align-items: center;
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    gap: var(--numbers-6);
  }

  .block-fields {
    align-items: end;
  }

  label {
    display: grid;
    min-width: 0;
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    gap: var(--numbers-4);
  }

  select,
  :deep(input) {
    min-width: 0;
    padding: var(--input-padding-y) var(--input-padding-x);
    border: var(--stroke-width-md) solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
  }
}
</style>
