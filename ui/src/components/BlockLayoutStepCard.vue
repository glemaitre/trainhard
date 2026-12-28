<script setup lang="ts">
import { computed, ref } from "vue";
import type { BlockLayoutStep, TrackPoint } from "../lib/api";
import { fmtNumber, fmtSecondsAsHMS } from "../lib/format";
import { formatPowerTarget, powerTargetLabel, stepDurationS } from "../lib/blockLayout";
import { metricWindowStats } from "../lib/metricWindowStats";
import CombinedChart from "./CombinedChart.vue";
import ConfirmDialog from "./ConfirmDialog.vue";
import DurationInput from "./DurationInput.vue";
import ExpandableCard from "./ExpandableCard.vue";
import NumericInput from "./NumericInput.vue";
import PowerTargetFields from "./PowerTargetFields.vue";
import ResizablePlot from "./ResizablePlot.vue";

const props = withDefaults(
  defineProps<{
    step: BlockLayoutStep;
    ftpWatts?: number | null;
    mapWatts?: number | null;
    perKg?: boolean;
    weightKg?: number | null;
    removable?: boolean;
    editing?: boolean | null;
    hideActions?: boolean;
    convertible?: boolean;
    confirmIcon?: "check" | "floppy-disk";
    measurementPoints?: TrackPoint[];
    measurementMetrics?: string[];
    measurementDuration?: number;
    reorderable?: boolean;
    reordering?: boolean;
  }>(),
  {
    ftpWatts: null,
    mapWatts: null,
    perKg: false,
    weightKg: null,
    removable: true,
    editing: null,
    hideActions: false,
    convertible: false,
    confirmIcon: "check",
    measurementPoints: () => [],
    measurementMetrics: () => [],
    measurementDuration: 0,
    reorderable: false,
    reordering: false,
  }
);
const emit = defineEmits<{
  patch: [Partial<BlockLayoutStep>];
  remove: [];
  convert: [];
  confirm: [];
  reorderstart: [event: PointerEvent];
  reorderstep: [direction: -1 | 1];
}>();

const localEditing = ref(false);
const confirmingRemove = ref(false);

const label = computed(() =>
  powerTargetLabel(props.step.power, props.ftpWatts, props.mapWatts, props.perKg, props.weightKg)
);
const isEditing = computed(() => props.editing ?? localEditing.value);
const removeMessage = computed(() => `Are you sure you want to remove "${label.value}"?`);

const durationLabel = computed(() => fmtSecondsAsHMS(stepDurationS(props.step)));

const powerLabel = computed(() =>
  formatPowerTarget(props.step.power, props.ftpWatts, props.mapWatts, props.perKg, props.weightKg)
);

const cadenceValue = computed(
  () => props.step.cadence?.target ?? props.step.cadence?.min ?? props.step.cadence?.max ?? null
);

function changeCadence(value: number | null) {
  emit("patch", {
    cadence: value == null ? null : { target: value, min: null, max: null },
    hr: null,
  });
}

function changeMeasurementRange(range: { start: number; end: number }) {
  const xs = props.measurementPoints.map((point) => point.t ?? 0);
  const ys = props.measurementPoints.map((point) => point.power);
  const mean = metricWindowStats(xs, ys, range).mean;
  if (mean == null) return;
  emit("patch", {
    end: { kind: "time", duration_s: Math.max(1, Math.round(range.end - range.start)) },
    power: { basis: "watts", value: Math.round(mean) },
    power_end: null,
    measurement_interval: { start_t: range.start, end_t: range.end },
  });
}

function onGripKey(event: KeyboardEvent) {
  const direction = event.key === "ArrowUp" ? -1 : event.key === "ArrowDown" ? 1 : 0;
  if (direction === 0) return;
  event.preventDefault();
  emit("reorderstep", direction);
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
    <template v-if="!hideActions || reorderable" #actions>
      <template v-if="!hideActions">
        <button
          v-if="isEditing && editing == null"
          type="button"
          class="icon-action"
          :aria-label="`Done editing ${label}`"
          title="Done"
          @click="localEditing = false"
        >
          <i class="fa-solid fa-floppy-disk" aria-hidden="true" />
        </button>
        <button
          v-else-if="isEditing && confirmIcon === 'floppy-disk'"
          type="button"
          class="icon-action"
          aria-label="Save block"
          title="Save"
          @click="emit('confirm')"
        >
          <i class="fa-solid fa-floppy-disk" aria-hidden="true" />
        </button>
        <button
          v-else-if="editing !== true"
          type="button"
          class="icon-action"
          :aria-label="`Edit ${label}`"
          title="Edit"
          @click="localEditing = true"
        >
          <i class="fa-solid fa-pen" aria-hidden="true" />
        </button>
        <button
          v-if="convertible"
          type="button"
          class="icon-action"
          :aria-label="`Convert ${label} to repeated block`"
          title="Convert to repeated block"
          @click="emit('convert')"
        >
          <i class="fa-solid fa-repeat" aria-hidden="true" />
        </button>
        <button
          type="button"
          class="icon-action danger"
          :aria-label="`Remove ${label}`"
          title="Remove"
          :disabled="!removable"
          @click="removable && (confirmingRemove = true)"
        >
          <i class="fa-solid fa-trash" aria-hidden="true" />
        </button>
      </template>
      <button
        v-if="reorderable"
        type="button"
        class="drag-grip"
        :aria-label="`Reorder ${label}`"
        :aria-grabbed="reordering"
        title="Drag to reorder"
        @pointerdown="emit('reorderstart', $event)"
        @keydown="onGripKey"
      >
        <i class="fa-solid fa-grip-vertical" aria-hidden="true" />
      </button>
    </template>

    <ConfirmDialog
      :open="confirmingRemove"
      title="Remove block"
      :message="removeMessage"
      confirm-text="Remove"
      @cancel="confirmingRemove = false"
      @confirm="
        () => {
          confirmingRemove = false;
          emit('remove');
        }
      "
    />

    <div v-if="!isEditing" class="recap">
      <div>
        <span class="caption">
          <i class="fa-solid fa-clock" aria-hidden="true" />
          Duration
        </span>
        <strong>{{ durationLabel }}</strong>
      </div>
      <div>
        <span class="caption">
          <i class="fa-solid fa-bolt" aria-hidden="true" />
          Power
        </span>
        <strong>{{ powerLabel }}</strong>
      </div>
      <div v-if="cadenceValue != null">
        <span class="caption">
          <i class="fa-solid fa-rotate" aria-hidden="true" />
          Cadence
        </span>
        <strong>{{ fmtNumber(cadenceValue) }} rpm</strong>
      </div>
    </div>

    <div v-else class="editing-content">
      <ResizablePlot
        v-if="step.measurement_interval && measurementPoints.length"
        storage-key="block-layout-measurement"
        label="Resize measurement plot height"
      >
        <CombinedChart
          class="measurement-chart"
          :points="measurementPoints"
          :available-metrics="measurementMetrics"
          :default-selected-metrics="['power', 'alt']"
          selectable
          :total-duration="measurementDuration"
          :range="{
            start: step.measurement_interval.start_t,
            end: step.measurement_interval.end_t,
          }"
          @update:range="changeMeasurementRange"
        />
      </ResizablePlot>
      <div class="block-fields">
        <label>
          <span class="caption">
            <i class="fa-solid fa-clock" aria-hidden="true" />
            Duration
          </span>
          <DurationInput
            aria-label="Step duration"
            :min="60"
            :model-value="stepDurationS(step)"
            @update:model-value="
              (value) =>
                value != null && emit('patch', { end: { kind: 'time', duration_s: value } })
            "
          />
        </label>
        <div class="field">
          <span class="caption">
            <i class="fa-solid fa-bolt" aria-hidden="true" />
            Power
          </span>
          <PowerTargetFields
            :model-value="step.power"
            :per-kg="perKg"
            :weight-kg="weightKg"
            @update:model-value="(power) => emit('patch', { power })"
          />
        </div>
        <label>
          <span class="caption">
            <i class="fa-solid fa-rotate" aria-hidden="true" />
            Cadence
          </span>
          <span class="input-unit">
            <NumericInput
              class="cadence-value"
              aria-label="Cadence"
              integer
              :min="0"
              :max="999"
              size="3"
              maxlength="3"
              :model-value="cadenceValue"
              @update:model-value="changeCadence"
            />
            rpm
          </span>
        </label>
      </div>
    </div>
  </ExpandableCard>
</template>

<style scoped>
.step-card {
  .drag-grip {
    touch-action: none;
  }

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

  .icon-action:hover:not(:disabled) {
    color: var(--content-brand);
  }

  .icon-action.danger:hover:not(:disabled) {
    color: var(--content-negative);
  }

  .recap,
  .block-fields {
    display: grid;
    gap: var(--numbers-10);
    grid-template-columns: repeat(auto-fit, minmax(var(--numbers-128), 1fr));
  }

  .editing-content {
    display: grid;
    gap: var(--numbers-12);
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

  .block-fields :deep(.power-target-fields) {
    justify-self: start;
  }

  label,
  .field {
    display: grid;
    min-width: 0;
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

  .input-unit {
    display: inline-flex;
    align-items: center;
    color: var(--content-tertiary);
    gap: var(--numbers-6);
    justify-self: start;
  }

  /* NumericInput is a fragment, so the class lands on the input via $attrs. */
  .input-unit :deep(.cadence-value) {
    width: 3ch;
    min-width: 3ch;
    max-width: 3ch;
    box-sizing: content-box;
  }
}
</style>
