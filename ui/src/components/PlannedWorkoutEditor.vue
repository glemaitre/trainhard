<script setup lang="ts">
import { computed } from "vue";
import type {
  HeartRateTarget,
  PlannedWorkoutPatch,
  PowerBasis,
  PowerTarget,
  PrescriptionStep,
  TemplateGroup,
  WorkoutPrescription,
} from "../lib/api";
import {
  estimatePrescription,
  expandPrescription,
  powerMidpoint,
  powerTargetLabel,
  timeStep,
} from "../lib/prescription";

const props = defineProps<{
  modelValue: PlannedWorkoutPatch;
  group: TemplateGroup;
  ftpWatts?: number | null;
  mapWatts?: number | null;
}>();
const emit = defineEmits<{ "update:modelValue": [value: PlannedWorkoutPatch] }>();

const prescription = computed<WorkoutPrescription>(
  () =>
    props.modelValue.prescription ?? {
      nodes: [timeStep("Free", props.modelValue.total_duration_s ?? 3600, "free", null)],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
    }
);

const estimate = computed(() => {
  try {
    return estimatePrescription(
      expandPrescription(JSON.parse(JSON.stringify(prescription.value)) as WorkoutPrescription, {
        ftpWatts: props.ftpWatts,
        mapWatts: props.mapWatts,
        totalDurationS: props.modelValue.total_duration_s,
      })
    );
  } catch {
    return { duration_s: 0, intensity_factor: 0, tss: 0 };
  }
});

function update(patch: Partial<PlannedWorkoutPatch>) {
  emit("update:modelValue", { ...props.modelValue, ...patch });
}

function commitPrescription(next: WorkoutPrescription) {
  update({ prescription: next });
}

function clonePrescription(): WorkoutPrescription {
  return JSON.parse(JSON.stringify(prescription.value)) as WorkoutPrescription;
}

function targetLabel(target: PowerTarget): string {
  return powerTargetLabel(target);
}

function normalizedStep(step: PrescriptionStep, power: PowerTarget): PrescriptionStep {
  return { ...step, label: targetLabel(power), power };
}

function patchStep(nodeIndex: number, childIndex: number | null, patch: Partial<PrescriptionStep>) {
  const next = clonePrescription();
  const node = next.nodes[nodeIndex];
  if (!node) return;
  if (childIndex == null && node.type === "step") {
    next.nodes[nodeIndex] = { ...node, ...patch };
  } else if (childIndex != null && node.type === "repeat") {
    const child = node.nodes[childIndex];
    if (child?.type === "step") node.nodes[childIndex] = { ...child, ...patch };
  }
  commitPrescription(next);
}

function changePowerBasis(
  nodeIndex: number,
  childIndex: number | null,
  step: PrescriptionStep,
  basis: PowerBasis
) {
  const defaults: Record<Exclude<PowerBasis, "free">, [number, number]> = {
    ftp: [0.56, 0.75],
    map: [0.5, 0.65],
    watts: [150, 200],
  };
  const power: PowerTarget =
    basis === "free"
      ? { basis: "free", value: null, min: null, max: null }
      : { basis, value: null, min: defaults[basis][0], max: defaults[basis][1] };
  patchStep(nodeIndex, childIndex, normalizedStep(step, power));
}

function rangeValue(target: PowerTarget, edge: "min" | "max"): number | "" {
  const value = target[edge] ?? target.value;
  if (value == null) return "";
  return target.basis === "watts" ? Math.round(value) : Math.round(value * 1000) / 10;
}

function changePowerRange(
  nodeIndex: number,
  childIndex: number | null,
  step: PrescriptionStep,
  edge: "min" | "max",
  raw: string
) {
  if (step.power.basis === "free" || raw === "") return;
  const value = step.power.basis === "watts" ? Number(raw) : Number(raw) / 100;
  const current = powerMidpoint(step.power) ?? value;
  const min = edge === "min" ? value : (step.power.min ?? current);
  const max = edge === "max" ? value : (step.power.max ?? current);
  const power: PowerTarget = {
    basis: step.power.basis,
    value: null,
    min: Math.min(min, max),
    max: Math.max(min, max),
  };
  patchStep(nodeIndex, childIndex, normalizedStep(step, power));
}

function changeEndKind(
  nodeIndex: number,
  childIndex: number | null,
  kind: "time" | "distance" | "open"
) {
  if (kind === "time") {
    patchStep(nodeIndex, childIndex, { end: { kind: "time", duration_s: 300 } });
  } else if (kind === "distance") {
    patchStep(nodeIndex, childIndex, { end: { kind: "distance", distance_m: 5000 } });
  } else {
    patchStep(nodeIndex, childIndex, { end: { kind: "open" } });
  }
}

function changeSecondary(
  nodeIndex: number,
  childIndex: number | null,
  kind: "none" | "cadence" | "hr"
) {
  patchStep(nodeIndex, childIndex, {
    cadence: kind === "cadence" ? { target: null, min: 80, max: 95 } : null,
    hr: kind === "hr" ? { target: null, min: 130, max: 150 } : null,
  });
}

function secondaryKind(step: PrescriptionStep): "none" | "cadence" | "hr" {
  return step.cadence ? "cadence" : step.hr ? "hr" : "none";
}

function secondaryValue(
  target: HeartRateTarget | PrescriptionStep["cadence"] | undefined,
  edge: "min" | "max"
): number | "" {
  return target?.[edge] ?? target?.target ?? "";
}

function changeSecondaryRange(
  nodeIndex: number,
  childIndex: number | null,
  step: PrescriptionStep,
  edge: "min" | "max",
  raw: string
) {
  const value = raw === "" ? null : Number(raw);
  const key = step.cadence ? "cadence" : "hr";
  const target = step[key];
  if (!target) return;
  patchStep(nodeIndex, childIndex, {
    [key]: { ...target, target: null, [edge]: value },
  });
}

function updateRepeatCount(nodeIndex: number, count: number) {
  const next = clonePrescription();
  const node = next.nodes[nodeIndex];
  if (node?.type !== "repeat") return;
  node.count = Math.max(1, count);
  commitPrescription(next);
}

function removeNode(nodeIndex: number, childIndex: number | null) {
  const next = clonePrescription();
  const node = next.nodes[nodeIndex];
  if (childIndex == null) next.nodes.splice(nodeIndex, 1);
  else if (node?.type === "repeat") node.nodes.splice(childIndex, 1);
  if (next.nodes.length === 0) next.nodes.push(timeStep("Free", 300, "free", null));
  commitPrescription(next);
}

function addStep() {
  const next = clonePrescription();
  next.nodes.push(
    timeStep("Z2 · Endurance", 300, "ftp", null, {
      power: { basis: "ftp", value: null, min: 0.56, max: 0.75 },
    })
  );
  commitPrescription(next);
}
</script>

<template>
  <div class="planned-workout-editor">
    <section class="summary" aria-label="Workout summary">
      <label class="title">
        Title
        <input
          required
          :value="modelValue.name ?? ''"
          @input="update({ name: ($event.target as HTMLInputElement).value })"
        />
      </label>
      <label>
        Time
        <span class="input-unit">
          <input
            aria-label="Total time in minutes"
            type="number"
            min="1"
            :value="modelValue.total_duration_s ? modelValue.total_duration_s / 60 : ''"
            @input="
              update({
                total_duration_s: Number(($event.target as HTMLInputElement).value) * 60,
              })
            "
          />
          min
        </span>
      </label>
      <label>
        Distance
        <span class="input-unit">
          <input
            aria-label="Distance in kilometres"
            type="number"
            min="0"
            step="0.1"
            :value="modelValue.distance_m != null ? modelValue.distance_m / 1000 : ''"
            @input="
              update({
                distance_m: Number(($event.target as HTMLInputElement).value) * 1000,
              })
            "
          />
          km
        </span>
      </label>
      <div class="metric">
        <span>TSS</span>
        <strong>{{ Math.round(estimate.tss) }}</strong>
      </div>
    </section>

    <section class="prescription">
      <div class="section-heading">
        <h3>Prescription</h3>
        <button type="button" @click="addStep">Add block</button>
      </div>

      <div class="timeline">
        <template v-for="(node, nodeIndex) in prescription.nodes" :key="nodeIndex">
          <fieldset v-if="node.type === 'repeat'" class="repeat">
            <legend>
              Repeat
              <input
                aria-label="Repeat count"
                type="number"
                min="1"
                :value="node.count"
                @input="
                  updateRepeatCount(nodeIndex, Number(($event.target as HTMLInputElement).value))
                "
              />
              times
            </legend>
            <div v-for="(step, childIndex) in node.nodes" :key="childIndex" class="block">
              <template v-if="step.type === 'step'">
                <div class="block-heading">
                  <strong>{{ targetLabel(step.power) }}</strong>
                  <button
                    type="button"
                    :aria-label="`Remove ${targetLabel(step.power)}`"
                    @click="removeNode(nodeIndex, childIndex)"
                  >
                    ×
                  </button>
                </div>
                <div class="block-fields">
                  <label>
                    End
                    <select
                      :value="step.end.kind"
                      @change="
                        changeEndKind(
                          nodeIndex,
                          childIndex,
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
                    Minutes
                    <input
                      type="number"
                      min="1"
                      :value="step.end.duration_s / 60"
                      @input="
                        patchStep(nodeIndex, childIndex, {
                          end: {
                            kind: 'time',
                            duration_s: Number(($event.target as HTMLInputElement).value) * 60,
                          },
                        })
                      "
                    />
                  </label>
                  <label v-else-if="step.end.kind === 'distance'">
                    Kilometres
                    <input
                      type="number"
                      min="0.1"
                      step="0.1"
                      :value="step.end.distance_m / 1000"
                      @input="
                        patchStep(nodeIndex, childIndex, {
                          end: {
                            ...step.end,
                            distance_m: Number(($event.target as HTMLInputElement).value) * 1000,
                          },
                        })
                      "
                    />
                  </label>
                  <label>
                    Power
                    <select
                      :value="step.power.basis"
                      @change="
                        changePowerBasis(
                          nodeIndex,
                          childIndex,
                          step,
                          ($event.target as HTMLSelectElement).value as PowerBasis
                        )
                      "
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
                      <input
                        aria-label="Minimum power"
                        type="number"
                        min="0"
                        :value="rangeValue(step.power, 'min')"
                        @input="
                          changePowerRange(
                            nodeIndex,
                            childIndex,
                            step,
                            'min',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                      />
                    </label>
                    <label>
                      Maximum
                      <input
                        aria-label="Maximum power"
                        type="number"
                        min="0"
                        :value="rangeValue(step.power, 'max')"
                        @input="
                          changePowerRange(
                            nodeIndex,
                            childIndex,
                            step,
                            'max',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                      />
                    </label>
                  </template>
                  <label>
                    Secondary target
                    <select
                      :value="secondaryKind(step)"
                      @change="
                        changeSecondary(
                          nodeIndex,
                          childIndex,
                          ($event.target as HTMLSelectElement).value as 'none' | 'cadence' | 'hr'
                        )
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
                      <input
                        aria-label="Minimum secondary target"
                        type="number"
                        :value="secondaryValue(step.cadence ?? step.hr, 'min')"
                        @input="
                          changeSecondaryRange(
                            nodeIndex,
                            childIndex,
                            step,
                            'min',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                      />
                    </label>
                    <label>
                      Maximum
                      <input
                        aria-label="Maximum secondary target"
                        type="number"
                        :value="secondaryValue(step.cadence ?? step.hr, 'max')"
                        @input="
                          changeSecondaryRange(
                            nodeIndex,
                            childIndex,
                            step,
                            'max',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                      />
                    </label>
                  </template>
                </div>
              </template>
            </div>
          </fieldset>

          <div v-else class="block">
            <div class="block-heading">
              <strong>{{ targetLabel(node.power) }}</strong>
              <button
                type="button"
                :aria-label="`Remove ${targetLabel(node.power)}`"
                @click="removeNode(nodeIndex, null)"
              >
                ×
              </button>
            </div>
            <div class="block-fields">
              <label>
                End
                <select
                  :value="node.end.kind"
                  @change="
                    changeEndKind(
                      nodeIndex,
                      null,
                      ($event.target as HTMLSelectElement).value as 'time' | 'distance' | 'open'
                    )
                  "
                >
                  <option value="time">Time</option>
                  <option value="distance">Distance</option>
                  <option value="open">Open</option>
                </select>
              </label>
              <label v-if="node.end.kind === 'time'">
                Minutes
                <input
                  type="number"
                  min="1"
                  :value="node.end.duration_s / 60"
                  @input="
                    patchStep(nodeIndex, null, {
                      end: {
                        kind: 'time',
                        duration_s: Number(($event.target as HTMLInputElement).value) * 60,
                      },
                    })
                  "
                />
              </label>
              <label v-else-if="node.end.kind === 'distance'">
                Kilometres
                <input
                  type="number"
                  min="0.1"
                  step="0.1"
                  :value="node.end.distance_m / 1000"
                  @input="
                    patchStep(nodeIndex, null, {
                      end: {
                        ...node.end,
                        distance_m: Number(($event.target as HTMLInputElement).value) * 1000,
                      },
                    })
                  "
                />
              </label>
              <label>
                Power
                <select
                  :value="node.power.basis"
                  @change="
                    changePowerBasis(
                      nodeIndex,
                      null,
                      node,
                      ($event.target as HTMLSelectElement).value as PowerBasis
                    )
                  "
                >
                  <option value="ftp">FTP zones</option>
                  <option value="map">MAP zones</option>
                  <option value="watts">Watts</option>
                  <option value="free">Free</option>
                </select>
              </label>
              <template v-if="node.power.basis !== 'free'">
                <label>
                  Minimum
                  <input
                    aria-label="Minimum power"
                    type="number"
                    min="0"
                    :value="rangeValue(node.power, 'min')"
                    @input="
                      changePowerRange(
                        nodeIndex,
                        null,
                        node,
                        'min',
                        ($event.target as HTMLInputElement).value
                      )
                    "
                  />
                </label>
                <label>
                  Maximum
                  <input
                    aria-label="Maximum power"
                    type="number"
                    min="0"
                    :value="rangeValue(node.power, 'max')"
                    @input="
                      changePowerRange(
                        nodeIndex,
                        null,
                        node,
                        'max',
                        ($event.target as HTMLInputElement).value
                      )
                    "
                  />
                </label>
              </template>
              <label>
                Secondary target
                <select
                  :value="secondaryKind(node)"
                  @change="
                    changeSecondary(
                      nodeIndex,
                      null,
                      ($event.target as HTMLSelectElement).value as 'none' | 'cadence' | 'hr'
                    )
                  "
                >
                  <option value="none">None</option>
                  <option value="cadence">Cadence</option>
                  <option value="hr">Heart rate</option>
                </select>
              </label>
              <template v-if="node.cadence || node.hr">
                <label>
                  Minimum
                  <input
                    aria-label="Minimum secondary target"
                    type="number"
                    :value="secondaryValue(node.cadence ?? node.hr, 'min')"
                    @input="
                      changeSecondaryRange(
                        nodeIndex,
                        null,
                        node,
                        'min',
                        ($event.target as HTMLInputElement).value
                      )
                    "
                  />
                </label>
                <label>
                  Maximum
                  <input
                    aria-label="Maximum secondary target"
                    type="number"
                    :value="secondaryValue(node.cadence ?? node.hr, 'max')"
                    @input="
                      changeSecondaryRange(
                        nodeIndex,
                        null,
                        node,
                        'max',
                        ($event.target as HTMLInputElement).value
                      )
                    "
                  />
                </label>
              </template>
            </div>
          </div>
        </template>
      </div>
    </section>
  </div>
</template>

<style scoped>
.planned-workout-editor {
  display: grid;
  gap: 1.25rem;
}

.summary {
  display: grid;
  padding: 1rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
  gap: 0.75rem;
  grid-template-columns: minmax(12rem, 2fr) repeat(3, minmax(7rem, 1fr));
}

label,
.metric {
  display: grid;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  gap: 0.3rem;
}

input,
select,
button {
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

input,
select {
  min-width: 0;
  padding: 0.45rem 0.5rem;
}

button {
  padding: 0.35rem 0.6rem;
  cursor: pointer;
}

.input-unit {
  display: grid;
  align-items: center;
  color: var(--content-tertiary);
  gap: 0.35rem;
  grid-template-columns: 1fr auto;
}

.metric strong {
  align-self: end;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
}

.prescription {
  display: grid;
  gap: 0.75rem;
}

.section-heading,
.block-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

h3 {
  margin: 0;
  font-size: var(--text-size-section-title);
}

.timeline {
  display: grid;
  gap: 0.65rem;
}

.block,
.repeat {
  min-width: 0;
  padding: 0.75rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.repeat {
  display: grid;
  gap: 0.65rem;
}

.repeat legend {
  padding: 0 0.3rem;
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.repeat legend input {
  width: 3.5rem;
}

.block-heading {
  margin-bottom: 0.65rem;
}

.block-heading strong {
  color: var(--content-primary);
}

.block-heading button {
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
  font-size: var(--text-size-section-title);
}

.block-fields {
  display: grid;
  align-items: end;
  gap: 0.6rem;
  grid-template-columns: repeat(auto-fit, minmax(8rem, 1fr));
}

@media (width <= 760px) {
  .summary {
    grid-template-columns: 1fr 1fr;
  }

  .summary .title {
    grid-column: 1 / -1;
  }
}
</style>
