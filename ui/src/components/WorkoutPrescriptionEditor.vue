<script setup lang="ts">
import { computed, ref } from "vue";
import type {
  CadenceTarget,
  HeartRateTarget,
  PowerBasis,
  PowerTarget,
  PrescriptionNode,
  PrescriptionStep,
  TemplateGroup,
  WorkoutTemplateCreate,
} from "../lib/api";
import {
  estimatePrescription,
  expandPrescription,
  formatPowerTarget,
  nodeDurationS,
  stepDurationS,
  timeStep,
} from "../lib/prescription";
import { TEMPLATE_GROUPS } from "../lib/templateGroups";
import WorkoutPrescriptionProfile from "./WorkoutPrescriptionProfile.vue";

const props = withDefaults(
  defineProps<{
    modelValue: WorkoutTemplateCreate;
    mode?: "template" | "planned";
    ftpWatts?: number | null;
    mapWatts?: number | null;
  }>(),
  { mode: "template", ftpWatts: null, mapWatts: null }
);
const emit = defineEmits<{ "update:modelValue": [value: WorkoutTemplateCreate] }>();

const selected = ref<{ node: number; child?: number }>({ node: 0 });

const PRESETS: Record<TemplateGroup, { nodes: PrescriptionNode[]; remainingTarget: PowerTarget }> =
  {
    endurance: {
      nodes: [timeStep("One-hour endurance block", 3600, "ftp", 0.65)],
      remainingTarget: { basis: "ftp", value: 0.65 },
    },
    sprint: {
      nodes: [
        timeStep("Warmup", 900, "ftp", 0.55),
        {
          type: "repeat",
          count: 8,
          nodes: [
            timeStep("Maximal burst", 10, "free", null),
            timeStep("Recovery", 180, "ftp", 0.5),
          ],
        },
        timeStep("Cooldown", 600, "ftp", 0.5),
      ],
      remainingTarget: { basis: "ftp", value: 0.55 },
    },
    power_interval: {
      nodes: [
        timeStep("Warmup", 900, "ftp", 0.55),
        {
          type: "repeat",
          count: 4,
          nodes: [
            timeStep("Work interval", 300, "ftp", 1.1),
            timeStep("Recovery", 300, "ftp", 0.5),
          ],
        },
        timeStep("Cooldown", 600, "ftp", 0.5),
      ],
      remainingTarget: { basis: "ftp", value: 0.55 },
    },
    cadence_force: {
      nodes: [
        timeStep("Warmup", 900, "ftp", 0.55),
        {
          type: "repeat",
          count: 4,
          nodes: [
            timeStep("Force interval", 300, "ftp", 0.75, {
              cadence: { target: 55, min: null, max: null },
            }),
            timeStep("Easy spin", 180, "ftp", 0.5, {
              cadence: { target: 90, min: null, max: null },
            }),
          ],
        },
        timeStep("Cooldown", 600, "ftp", 0.5),
      ],
      remainingTarget: { basis: "ftp", value: 0.55 },
    },
  };

const estimate = computed(() => {
  try {
    return estimatePrescription(
      expandPrescription(props.modelValue.prescription, {
        ftpWatts: props.ftpWatts,
        mapWatts: props.mapWatts,
        totalDurationS: props.modelValue.default_duration_s ?? null,
      })
    );
  } catch {
    return { duration_s: 0, intensity_factor: 0, tss: 0 };
  }
});

const selectedStep = computed<PrescriptionStep | null>(() => {
  const node = props.modelValue.prescription.nodes[selected.value.node];
  if (!node) return null;
  if (selected.value.child != null && node.type === "repeat") {
    const child = node.nodes[selected.value.child];
    return child?.type === "step" ? child : null;
  }
  return node.type === "step" ? node : null;
});

function cloneDraft(): WorkoutTemplateCreate {
  return JSON.parse(JSON.stringify(props.modelValue)) as WorkoutTemplateCreate;
}

function updateField<K extends keyof WorkoutTemplateCreate>(
  field: K,
  value: WorkoutTemplateCreate[K]
) {
  emit("update:modelValue", { ...props.modelValue, [field]: value });
}

function commit(draft: WorkoutTemplateCreate) {
  emit("update:modelValue", draft);
}

function applyPreset(group: TemplateGroup) {
  const draft = cloneDraft();
  const preset = PRESETS[group];
  draft.group = group;
  draft.prescription.nodes = structuredClone(preset.nodes);
  draft.prescription.duration_behavior = "fill";
  draft.prescription.remaining_target = structuredClone(preset.remainingTarget);
  selected.value = { node: 0 };
  commit(draft);
}

function patchSelected(patch: Partial<PrescriptionStep>) {
  const draft = cloneDraft();
  const node = draft.prescription.nodes[selected.value.node];
  if (!node) return;
  if (selected.value.child != null && node.type === "repeat") {
    const child = node.nodes[selected.value.child];
    if (child?.type !== "step") return;
    node.nodes[selected.value.child] = { ...child, ...patch };
  } else if (node.type === "step") {
    draft.prescription.nodes[selected.value.node] = { ...node, ...patch };
  }
  commit(draft);
}

function updatePowerBasis(basis: PowerBasis) {
  const step = selectedStep.value;
  if (!step) return;
  patchSelected({
    power: {
      basis,
      value: basis === "free" ? null : (step.power.value ?? step.power.min ?? 0.75),
      min: null,
      max: null,
    },
  });
}

function updatePowerMode(band: boolean) {
  const step = selectedStep.value;
  if (!step || step.power.basis === "free") return;
  const mid = step.power.value ?? ((step.power.min ?? 0.8) + (step.power.max ?? 0.9)) / 2;
  patchSelected({
    power: band
      ? { basis: step.power.basis, value: null, min: mid * 0.95, max: mid * 1.05 }
      : { basis: step.power.basis, value: mid, min: null, max: null },
  });
}

function updateCadence(enabled: boolean) {
  patchSelected({ cadence: enabled ? { target: 90, min: null, max: null } : null });
}

function updateCadenceValue(field: keyof CadenceTarget, value: string) {
  const step = selectedStep.value;
  if (!step?.cadence) return;
  patchSelected({ cadence: { ...step.cadence, [field]: value === "" ? null : Number(value) } });
}

function updateHr(enabled: boolean) {
  patchSelected({ hr: enabled ? { target: 150, min: null, max: null } : null });
}

function updateHrValue(field: keyof HeartRateTarget, value: string) {
  const step = selectedStep.value;
  if (!step?.hr) return;
  patchSelected({ hr: { ...step.hr, [field]: value === "" ? null : Number(value) } });
}

function updateEndKind(kind: "time" | "distance" | "open") {
  const step = selectedStep.value;
  if (!step) return;
  if (kind === "time")
    patchSelected({ end: { kind: "time", duration_s: Math.max(1, stepDurationS(step) || 300) } });
  else if (kind === "distance") {
    patchSelected({
      end: {
        kind: "distance",
        distance_m: 5000,
        expected_duration_s: stepDurationS(step) || 1200,
      },
    });
  } else patchSelected({ end: { kind: "open" } });
}

function durationParts(duration: number) {
  return { minutes: Math.floor(duration / 60), seconds: duration % 60 };
}

function setTimeDuration(part: "minutes" | "seconds", value: string) {
  const step = selectedStep.value;
  if (!step || step.end.kind !== "time") return;
  const current = durationParts(step.end.duration_s);
  current[part] = Math.max(0, Number(value) || 0);
  patchSelected({
    end: { kind: "time", duration_s: Math.max(1, current.minutes * 60 + current.seconds) },
  });
}

function addStep() {
  const draft = cloneDraft();
  draft.prescription.nodes.push(timeStep("New step", 300, "free", null));
  selected.value = { node: draft.prescription.nodes.length - 1 };
  commit(draft);
}

function addRepeat() {
  const draft = cloneDraft();
  draft.prescription.nodes.push({
    type: "repeat",
    count: 4,
    nodes: [timeStep("Work", 300, "ftp", 1.05), timeStep("Recovery", 180, "ftp", 0.55)],
  });
  selected.value = { node: draft.prescription.nodes.length - 1, child: 0 };
  commit(draft);
}

function removeNode(index: number) {
  const draft = cloneDraft();
  if (draft.prescription.nodes.length === 1) return;
  draft.prescription.nodes.splice(index, 1);
  selected.value = { node: Math.max(0, index - 1) };
  commit(draft);
}

function updateRepeatCount(index: number, count: number) {
  const draft = cloneDraft();
  const node = draft.prescription.nodes[index];
  if (node?.type !== "repeat") return;
  node.count = Math.max(1, count);
  commit(draft);
}

function nodeWidth(node: PrescriptionNode): number {
  if (node.type === "step")
    return Math.max(stepDurationS(node), node.end.kind === "open" ? 240 : 60);
  return Math.max(1, nodeDurationS(node));
}

function powerInputValue(target: PowerTarget): number | "" {
  if (target.basis === "free") return "";
  const raw = target.value ?? target.min ?? 0;
  return target.basis === "watts" ? raw : Math.round(raw * 1000) / 10;
}

function parsePowerInput(basis: PowerBasis, value: string): number {
  const parsed = Number(value);
  return basis === "watts" ? parsed : parsed / 100;
}
</script>

<template>
  <div class="prescription-editor">
    <div v-if="mode === 'template'" class="preset-row" aria-label="Quick presets">
      <span>Quick preset</span>
      <button
        v-for="group in TEMPLATE_GROUPS"
        :key="group.value"
        type="button"
        @click="applyPreset(group.value)"
      >
        {{ group.label }}
      </button>
    </div>

    <div class="details-grid">
      <label>
        Name
        <input
          :value="modelValue.name"
          required
          @input="updateField('name', ($event.target as HTMLInputElement).value)"
        />
      </label>
      <label v-if="mode === 'template'">
        Group
        <select
          :value="modelValue.group"
          @change="
            updateField('group', ($event.target as HTMLSelectElement).value as TemplateGroup)
          "
        >
          <option v-for="group in TEMPLATE_GROUPS" :key="group.value" :value="group.value">
            {{ group.label }}
          </option>
        </select>
      </label>
      <label>
        {{ mode === "planned" ? "Total duration (minutes)" : "Default duration (minutes)" }}
        <input
          type="number"
          min="1"
          :value="modelValue.default_duration_s ? modelValue.default_duration_s / 60 : ''"
          @input="
            updateField(
              'default_duration_s',
              ($event.target as HTMLInputElement).value
                ? Number(($event.target as HTMLInputElement).value) * 60
                : null
            )
          "
        />
      </label>
      <label>
        {{ mode === "planned" ? "Distance (km)" : "Default distance (km)" }}
        <input
          type="number"
          min="0"
          step="0.1"
          :value="modelValue.default_distance_m ? modelValue.default_distance_m / 1000 : ''"
          @input="
            updateField(
              'default_distance_m',
              ($event.target as HTMLInputElement).value
                ? Number(($event.target as HTMLInputElement).value) * 1000
                : null
            )
          "
        />
      </label>
      <label v-if="mode === 'template'">
        Environment
        <select
          :value="modelValue.environment ?? 'unspecified'"
          @change="
            updateField(
              'environment',
              ($event.target as HTMLSelectElement).value as NonNullable<
                WorkoutTemplateCreate['environment']
              >
            )
          "
        >
          <option value="unspecified">Unspecified</option>
          <option value="indoor">Indoor</option>
          <option value="outdoor">Outdoor</option>
        </select>
      </label>
      <label v-if="mode === 'template'" class="description">
        Description
        <textarea
          :value="modelValue.description"
          rows="2"
          @input="updateField('description', ($event.target as HTMLTextAreaElement).value)"
        />
      </label>
    </div>

    <div class="stats">
      <span>{{ Math.round(estimate.duration_s / 60) }} min</span>
      <span>IF {{ estimate.intensity_factor.toFixed(2) }}</span>
      <span>TSS {{ Math.round(estimate.tss) }}</span>
    </div>
    <WorkoutPrescriptionProfile
      :prescription="modelValue.prescription"
      :group="modelValue.group"
      :ftp-watts="ftpWatts"
      :map-watts="mapWatts"
      :total-duration-s="modelValue.default_duration_s"
    />

    <div class="steps-heading">
      <strong>Prescription</strong>
      <div>
        <button type="button" @click="addStep">Add step</button>
        <button type="button" @click="addRepeat">Add repeat</button>
      </div>
    </div>
    <ol class="timeline">
      <li v-for="(node, nodeIndex) in modelValue.prescription.nodes" :key="nodeIndex">
        <div v-if="node.type === 'repeat'" class="repeat">
          <div class="repeat-heading">
            <label>
              Repeat
              <input
                type="number"
                min="1"
                :value="node.count"
                @input="
                  updateRepeatCount(nodeIndex, Number(($event.target as HTMLInputElement).value))
                "
              />
              times
            </label>
            <button
              type="button"
              class="remove"
              :disabled="modelValue.prescription.nodes.length === 1"
              @click="removeNode(nodeIndex)"
            >
              Remove
            </button>
          </div>
          <div class="repeat-track">
            <button
              v-for="(child, childIndex) in node.nodes"
              :key="childIndex"
              type="button"
              class="block"
              :class="{ selected: selected.node === nodeIndex && selected.child === childIndex }"
              :style="{ flexGrow: nodeWidth(child) }"
              @click="selected = { node: nodeIndex, child: childIndex }"
            >
              <strong v-if="child.type === 'step'">{{ child.label }}</strong>
              <span v-if="child.type === 'step'">{{
                formatPowerTarget(child.power, ftpWatts, mapWatts)
              }}</span>
            </button>
          </div>
        </div>
        <button
          v-else
          type="button"
          class="block"
          :class="{ selected: selected.node === nodeIndex && selected.child == null }"
          :style="{ minWidth: `${Math.max(6, nodeWidth(node) / 40)}rem` }"
          @click="selected = { node: nodeIndex }"
        >
          <strong>{{ node.label }}</strong>
          <span>{{ formatPowerTarget(node.power, ftpWatts, mapWatts) }}</span>
          <span v-if="node.end.kind === 'open'" class="badge">open</span>
          <span v-else-if="node.end.kind === 'distance'" class="badge">km</span>
        </button>
      </li>
    </ol>

    <div v-if="selectedStep" class="inspector">
      <label>
        Label
        <input
          aria-label="Step label"
          :value="selectedStep.label"
          @input="patchSelected({ label: ($event.target as HTMLInputElement).value })"
        />
      </label>
      <label>
        End
        <select
          aria-label="Step end"
          :value="selectedStep.end.kind"
          @change="
            updateEndKind(
              ($event.target as HTMLSelectElement).value as 'time' | 'distance' | 'open'
            )
          "
        >
          <option value="time">Time</option>
          <option value="distance">Distance</option>
          <option value="open">Open</option>
        </select>
      </label>
      <template v-if="selectedStep.end.kind === 'time'">
        <label>
          Min
          <input
            aria-label="Minutes"
            type="number"
            min="0"
            :value="durationParts(selectedStep.end.duration_s).minutes"
            @input="setTimeDuration('minutes', ($event.target as HTMLInputElement).value)"
          />
        </label>
        <label>
          Sec
          <input
            aria-label="Seconds"
            type="number"
            min="0"
            max="59"
            :value="durationParts(selectedStep.end.duration_s).seconds"
            @input="setTimeDuration('seconds', ($event.target as HTMLInputElement).value)"
          />
        </label>
      </template>
      <template v-else-if="selectedStep.end.kind === 'distance'">
        <label>
          Distance (km)
          <input
            type="number"
            min="0.1"
            step="0.1"
            :value="selectedStep.end.distance_m / 1000"
            @input="
              patchSelected({
                end: {
                  ...selectedStep.end,
                  distance_m: Number(($event.target as HTMLInputElement).value) * 1000,
                },
              })
            "
          />
        </label>
      </template>
      <label>
        Power
        <select
          aria-label="Power basis"
          :value="selectedStep.power.basis"
          @change="updatePowerBasis(($event.target as HTMLSelectElement).value as PowerBasis)"
        >
          <option value="ftp">FTP</option>
          <option value="map">MAP</option>
          <option value="watts">Watts</option>
          <option value="free">Free</option>
        </select>
      </label>
      <label v-if="selectedStep.power.basis !== 'free'" class="band-toggle">
        <input
          type="checkbox"
          :checked="selectedStep.power.min != null"
          @change="updatePowerMode(($event.target as HTMLInputElement).checked)"
        />
        Band
      </label>
      <label v-if="selectedStep.power.basis !== 'free' && selectedStep.power.min == null">
        Target
        <input
          aria-label="Power value"
          type="number"
          min="0"
          step="0.1"
          :value="powerInputValue(selectedStep.power)"
          @input="
            patchSelected({
              power: {
                ...selectedStep.power,
                value: parsePowerInput(
                  selectedStep.power.basis,
                  ($event.target as HTMLInputElement).value
                ),
              },
            })
          "
        />
      </label>
      <template v-else-if="selectedStep.power.min != null && selectedStep.power.max != null">
        <label>
          Min
          <input
            type="number"
            :value="powerInputValue({ ...selectedStep.power, value: selectedStep.power.min })"
            @input="
              patchSelected({
                power: {
                  ...selectedStep.power,
                  min: parsePowerInput(
                    selectedStep.power.basis,
                    ($event.target as HTMLInputElement).value
                  ),
                },
              })
            "
          />
        </label>
        <label>
          Max
          <input
            type="number"
            :value="powerInputValue({ ...selectedStep.power, value: selectedStep.power.max })"
            @input="
              patchSelected({
                power: {
                  ...selectedStep.power,
                  max: parsePowerInput(
                    selectedStep.power.basis,
                    ($event.target as HTMLInputElement).value
                  ),
                },
              })
            "
          />
        </label>
      </template>
      <label class="cadence-toggle">
        <input
          type="checkbox"
          aria-label="Cadence target"
          :checked="selectedStep.cadence != null"
          @change="updateCadence(($event.target as HTMLInputElement).checked)"
        />
        Cadence
      </label>
      <template v-if="selectedStep.cadence">
        <input
          aria-label="Cadence target rpm"
          type="number"
          placeholder="Target"
          :value="selectedStep.cadence.target ?? ''"
          @input="updateCadenceValue('target', ($event.target as HTMLInputElement).value)"
        />
        <input
          aria-label="Cadence minimum rpm"
          type="number"
          placeholder="Min"
          :value="selectedStep.cadence.min ?? ''"
          @input="updateCadenceValue('min', ($event.target as HTMLInputElement).value)"
        />
        <input
          aria-label="Cadence maximum rpm"
          type="number"
          placeholder="Max"
          :value="selectedStep.cadence.max ?? ''"
          @input="updateCadenceValue('max', ($event.target as HTMLInputElement).value)"
        />
      </template>
      <label class="cadence-toggle">
        <input
          type="checkbox"
          :checked="selectedStep.hr != null"
          @change="updateHr(($event.target as HTMLInputElement).checked)"
        />
        HR
      </label>
      <template v-if="selectedStep.hr">
        <input
          type="number"
          placeholder="Target"
          :value="selectedStep.hr.target ?? ''"
          @input="updateHrValue('target', ($event.target as HTMLInputElement).value)"
        />
        <input
          type="number"
          placeholder="Min"
          :value="selectedStep.hr.min ?? ''"
          @input="updateHrValue('min', ($event.target as HTMLInputElement).value)"
        />
        <input
          type="number"
          placeholder="Max"
          :value="selectedStep.hr.max ?? ''"
          @input="updateHrValue('max', ($event.target as HTMLInputElement).value)"
        />
      </template>
    </div>

    <fieldset class="behavior">
      <legend>If the session is longer than the recipe</legend>
      <label>
        <input
          type="radio"
          :checked="modelValue.prescription.duration_behavior === 'fill'"
          @change="
            commit({
              ...modelValue,
              prescription: {
                ...modelValue.prescription,
                duration_behavior: 'fill',
                remaining_target: modelValue.prescription.remaining_target ?? {
                  basis: 'ftp',
                  value: 0.65,
                },
              },
            })
          "
        />
        Fill remaining at
      </label>
      <select
        v-if="modelValue.prescription.duration_behavior === 'fill'"
        :value="modelValue.prescription.remaining_target?.basis ?? 'ftp'"
        @change="
          commit({
            ...modelValue,
            prescription: {
              ...modelValue.prescription,
              remaining_target: {
                basis: ($event.target as HTMLSelectElement).value as PowerBasis,
                value: ($event.target as HTMLSelectElement).value === 'free' ? null : 0.65,
              },
            },
          })
        "
      >
        <option value="ftp">endurance FTP</option>
        <option value="map">endurance MAP</option>
        <option value="free">free ride</option>
      </select>
      <label>
        <input
          type="radio"
          :checked="modelValue.prescription.duration_behavior === 'repeat'"
          @change="
            commit({
              ...modelValue,
              prescription: { ...modelValue.prescription, duration_behavior: 'repeat' },
            })
          "
        />
        Repeat the last block
      </label>
    </fieldset>
  </div>
</template>

<style scoped>
.prescription-editor {
  display: grid;
  gap: 1rem;

  button,
  input,
  select,
  textarea {
    padding: 0.35rem 0.5rem;
    border: 1px solid var(--border-secondary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-primary);
    font: inherit;
  }

  button {
    cursor: pointer;
  }

  label {
    display: grid;
    color: var(--content-secondary);
    font-size: var(--text-size-caption);
    gap: 0.25rem;
  }
}

.preset-row,
.steps-heading,
.stats,
.behavior,
.inspector {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.preset-row span,
.stats {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.details-grid {
  display: grid;
  gap: 0.75rem;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.description {
  grid-column: 1 / -1;
}

.steps-heading {
  justify-content: space-between;
}

.timeline {
  display: grid;
  padding: 0;
  margin: 0;
  gap: 0.5rem;
  list-style: none;
}

.block {
  display: grid;
  min-width: 6rem;
  padding: 0.55rem 0.65rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-primary);
  gap: 0.15rem;
  text-align: left;
}

.block.selected {
  border-color: var(--color-brand);
}

.badge {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.repeat {
  padding: 0.6rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
}

.repeat-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.repeat-heading input[type="number"] {
  width: 4rem;
}

.repeat-track {
  display: flex;
  margin-top: 0.45rem;
  gap: 0.35rem;
}

.inspector {
  align-items: end;
  padding: 0.75rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
}

.cadence-toggle,
.band-toggle {
  display: flex !important;
  flex-direction: row;
  align-items: center;
}

.cadence-toggle input,
.band-toggle input,
.behavior input {
  width: auto;
}

.remove {
  color: var(--content-negative) !important;
}

.behavior {
  padding: 0;
  border: 0;
}

.behavior legend {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}
</style>
