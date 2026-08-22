<script setup lang="ts">
import { computed, ref } from "vue";
import type { AthleteDetail, AthleteEditPayload, ZoneGroup, ZoneRow } from "../lib/api";
import { defaultGroup } from "../lib/zones";
import ExpandableCard from "./ExpandableCard.vue";

const props = defineProps<{
  athlete: AthleteDetail;
  editAthlete: (body: AthleteEditPayload) => Promise<void>;
}>();

const emit = defineEmits<{
  updated: [];
}>();

const settings = computed(() => props.athlete.settings ?? null);

const powerGroup = computed<ZoneGroup | null>(() => defaultGroup(settings.value?.powerZones));
const hrGroup = computed<ZoneGroup | null>(() => defaultGroup(settings.value?.heartRateZones));

/**
 * Vue applies the `.number` modifier automatically to `<input type="number">`,
 * so these drafts start as a string and become a number once edited.
 */
type NumericDraft = string | number;

function parseNumericDraft(value: NumericDraft): number | null {
  const text = String(value).trim();
  if (!text) return null;
  const parsed = Number(text);
  return Number.isFinite(parsed) ? parsed : null;
}

const perfEditing = ref(false);
const perfSaving = ref(false);
const perfError = ref<string | null>(null);
const draftPowerThreshold = ref<NumericDraft>("");
const draftHrMax = ref<NumericDraft>("");
const draftPowerZones = ref<ZoneRow[]>([]);
const draftHrZones = ref<ZoneRow[]>([]);

function cloneZones(zones: ZoneRow[] | null | undefined): ZoneRow[] {
  return (zones ?? []).map((z) => ({
    label: z.label ?? "",
    minimum: z.minimum,
    maximum: z.maximum,
  }));
}

function startPerfEdit() {
  perfError.value = null;
  draftPowerThreshold.value =
    powerGroup.value?.threshold != null ? String(powerGroup.value.threshold) : "";
  draftHrMax.value =
    hrGroup.value?.maximumHeartRate != null ? String(hrGroup.value.maximumHeartRate) : "";
  draftPowerZones.value = cloneZones(powerGroup.value?.zones);
  draftHrZones.value = cloneZones(hrGroup.value?.zones);
  perfEditing.value = true;
}

function cancelPerfEdit() {
  perfEditing.value = false;
  perfError.value = null;
}

function mergeGroup(groups: ZoneGroup[] | null | undefined, updated: ZoneGroup): ZoneGroup[] {
  const list = groups ? [...groups] : [];
  const idx = list.findIndex((g) => (g.workoutTypeId ?? 0) === 0);
  if (idx >= 0) {
    list[idx] = { ...list[idx], ...updated };
    return list;
  }
  return [{ workoutTypeId: 0, ...updated }, ...list];
}

async function savePerf() {
  perfSaving.value = true;
  perfError.value = null;
  try {
    const ftp = parseNumericDraft(draftPowerThreshold.value);
    const hrMax = parseNumericDraft(draftHrMax.value);

    const powerUpdated: ZoneGroup = {
      ...(powerGroup.value ?? { workoutTypeId: 0 }),
      threshold: ftp,
      zones: draftPowerZones.value.map((z) => ({
        label: z.label || null,
        minimum: Number(z.minimum) || 0,
        maximum: Number(z.maximum) || 0,
      })),
    };
    const hrUpdated: ZoneGroup = {
      ...(hrGroup.value ?? { workoutTypeId: 0 }),
      maximumHeartRate: hrMax,
      zones: draftHrZones.value.map((z) => ({
        label: z.label || null,
        minimum: Number(z.minimum) || 0,
        maximum: Number(z.maximum) || 0,
      })),
    };

    await props.editAthlete({
      settings_patch: {
        powerZones: mergeGroup(settings.value?.powerZones, powerUpdated),
        heartRateZones: mergeGroup(settings.value?.heartRateZones, hrUpdated),
      },
    });
    perfEditing.value = false;
    emit("updated");
  } catch (e) {
    perfError.value = (e as Error).message;
  } finally {
    perfSaving.value = false;
  }
}

function addPowerZone() {
  draftPowerZones.value.push({ label: "", minimum: 0, maximum: 0 });
}

function addHrZone() {
  draftHrZones.value.push({ label: "", minimum: 0, maximum: 0 });
}

function removePowerZone(index: number) {
  draftPowerZones.value.splice(index, 1);
}

function removeHrZone(index: number) {
  draftHrZones.value.splice(index, 1);
}

function rangeLabel(z: ZoneRow): string {
  const max = z.maximum > 0 ? z.maximum : "∞";
  return `${z.minimum} – ${max}`;
}
</script>

<template>
  <div class="athlete-profile">
    <ExpandableCard title="Performance settings" icon="fa-solid fa-bolt">
      <template #actions>
        <div v-if="!perfEditing" class="card-actions">
          <button type="button" class="action-btn" @click="startPerfEdit">Edit</button>
        </div>
        <div v-else class="card-actions">
          <button type="button" class="action-btn primary" :disabled="perfSaving" @click="savePerf">
            {{ perfSaving ? "Saving…" : "Save" }}
          </button>
          <button type="button" class="action-btn" :disabled="perfSaving" @click="cancelPerfEdit">
            Cancel
          </button>
        </div>
      </template>
      <template v-if="!perfEditing">
        <div class="zones-row">
          <div class="zone-block">
            <div class="zone-block-header">
              <span class="zone-title">Power zones</span>
              <span v-if="powerGroup?.threshold" class="threshold-pill">
                FTP {{ powerGroup.threshold }} W
              </span>
            </div>
            <p v-if="!powerGroup?.zones?.length" class="empty">No power zones configured.</p>
            <table v-else class="zone-table">
              <thead>
                <tr>
                  <th>Zone</th>
                  <th>Name</th>
                  <th>Range (W)</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(z, i) in powerGroup.zones" :key="i">
                  <td class="zone-num">{{ i + 1 }}</td>
                  <td>{{ z.label || "—" }}</td>
                  <td class="num">{{ rangeLabel(z) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="zone-block">
            <div class="zone-block-header">
              <span class="zone-title">Heart-rate zones</span>
              <span v-if="hrGroup?.maximumHeartRate" class="threshold-pill">
                Max {{ hrGroup.maximumHeartRate }} bpm
              </span>
            </div>
            <p v-if="!hrGroup?.zones?.length" class="empty">No HR zones configured.</p>
            <table v-else class="zone-table">
              <thead>
                <tr>
                  <th>Zone</th>
                  <th>Name</th>
                  <th>Range (bpm)</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(z, i) in hrGroup.zones" :key="i">
                  <td class="zone-num">{{ i + 1 }}</td>
                  <td>{{ z.label || "—" }}</td>
                  <td class="num">{{ rangeLabel(z) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
      <template v-else>
        <div class="zones-row">
          <div class="zone-block">
            <label class="threshold-field">
              FTP (W)
              <input v-model="draftPowerThreshold" type="number" min="0" step="1" />
            </label>
            <table class="zone-table edit-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Min</th>
                  <th>Max</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(z, i) in draftPowerZones" :key="i">
                  <td><input v-model="z.label" type="text" class="cell-input" /></td>
                  <td>
                    <input v-model.number="z.minimum" type="number" class="cell-input num" />
                  </td>
                  <td>
                    <input v-model.number="z.maximum" type="number" class="cell-input num" />
                  </td>
                  <td>
                    <button type="button" class="icon-btn" @click="removePowerZone(i)">
                      <i class="fa-solid fa-trash" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
            <button type="button" class="action-btn" @click="addPowerZone">Add zone</button>
          </div>
          <div class="zone-block">
            <label class="threshold-field">
              HR max (bpm)
              <input v-model="draftHrMax" type="number" min="0" step="1" />
            </label>
            <table class="zone-table edit-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Min</th>
                  <th>Max</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(z, i) in draftHrZones" :key="i">
                  <td><input v-model="z.label" type="text" class="cell-input" /></td>
                  <td>
                    <input v-model.number="z.minimum" type="number" class="cell-input num" />
                  </td>
                  <td>
                    <input v-model.number="z.maximum" type="number" class="cell-input num" />
                  </td>
                  <td>
                    <button type="button" class="icon-btn" @click="removeHrZone(i)">
                      <i class="fa-solid fa-trash" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
            <button type="button" class="action-btn" @click="addHrZone">Add zone</button>
          </div>
        </div>
      </template>
      <p v-if="perfError" class="action-error">{{ perfError }}</p>
    </ExpandableCard>
  </div>
</template>

<style scoped>
.athlete-profile {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  margin-left: auto;
  gap: 0.45rem;
}

.action-btn {
  display: inline-flex;
  align-items: center;
  padding: 0.35rem 0.75rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  gap: 0.4rem;
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}

.action-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.action-btn:hover:not(:disabled) {
  border-color: var(--color-brand);
  background: var(--background-tertiary);
  color: var(--color-brand);
}

.action-btn.primary {
  border-color: var(--color-brand);
  background: var(--background-brand-subtle);
  color: var(--color-brand);
}

.action-error {
  margin: 0.65rem 0 0;
  color: var(--content-negative);
  font-size: var(--text-size-supporting);
}

.threshold-field input,
.cell-input {
  padding: 0.45rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

.zones-row {
  display: grid;
  gap: 1rem;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}

@media (width <= 860px) {
  .zones-row {
    grid-template-columns: 1fr;
  }
}

.zone-block-header {
  display: flex;
  align-items: center;
  margin-bottom: 0.5rem;
  gap: 0.5rem;
}

.zone-title {
  font-size: var(--text-size-body);
  font-weight: var(--font-weight-semibold);
}

.threshold-pill {
  padding: 0.18rem 0.55rem;
  border: 1px solid var(--border-brand-subtle);
  border-radius: 999px;
  background: var(--background-brand-subtle);
  color: var(--color-brand-hover);
  font-size: var(--text-size-annotation);
  font-weight: var(--font-weight-semibold);
}

.threshold-field {
  display: flex;
  flex-direction: column;
  margin-bottom: 0.65rem;
  font-size: var(--text-size-supporting);
  gap: 0.3rem;
}

.zone-table {
  width: 100%;
  margin-bottom: 0.5rem;
  border-collapse: collapse;
  font-size: var(--text-size-control-lg);
  font-variant-numeric: tabular-nums;
}

.zone-table th {
  padding: 0 0 0.35rem;
  border-bottom: 1px solid var(--border-primary);
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-md);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-align: left;
  text-transform: uppercase;
}

.zone-table td {
  padding: 0.45rem 0;
  border-bottom: 1px solid var(--border-muted);
}

.zone-num {
  width: 2rem;
  color: var(--color-brand);
  font-weight: var(--font-weight-bold);
}

.zone-table td.num,
.zone-table th:last-child {
  text-align: right;
}

.cell-input.num {
  width: 4.5rem;
  text-align: right;
}

.icon-btn {
  padding: 0.2rem;
  border: none;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
}

.icon-btn:hover {
  color: var(--content-negative);
}

.empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}
</style>
