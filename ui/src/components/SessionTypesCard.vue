<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import type { SessionType, WorkoutTemplate } from "../lib/api";
import ExpandableCard from "./ExpandableCard.vue";
import { fmtDuration, fmtKm } from "../lib/format";

const props = defineProps<{
  loadSessionTypes: () => Promise<SessionType[]>;
  loadTemplates: () => Promise<WorkoutTemplate[]>;
  createSessionType: (body: {
    name?: string;
    source_template_id?: string;
    estimated_duration_h?: number;
    estimated_distance_m?: number | null;
    estimated_tss?: number;
  }) => Promise<void>;
  patchSessionType: (
    id: number,
    body: {
      name?: string;
      estimated_duration_h?: number;
      estimated_distance_m?: number | null;
      estimated_tss?: number;
      archived?: boolean;
    }
  ) => Promise<void>;
  deleteSessionType: (id: number) => Promise<void>;
}>();

const rows = ref<SessionType[]>([]);
const templates = ref<WorkoutTemplate[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);
const catalogOpen = ref(false);
const editingId = ref<number | null>(null);
const draft = ref({ name: "", durationH: "", distanceKm: "", tss: "" });

async function load() {
  loading.value = true;
  error.value = null;
  try {
    rows.value = await props.loadSessionTypes();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
onMounted(load);

async function openCatalog() {
  catalogOpen.value = true;
  templates.value = await props.loadTemplates();
}

async function addFromCatalog(template: WorkoutTemplate) {
  await props.createSessionType({
    source_template_id: template.template_id,
  });
  catalogOpen.value = false;
  await load();
}

async function addBlank() {
  await props.createSessionType({
    name: "New session",
    estimated_duration_h: 1,
    estimated_tss: 50,
  });
  await load();
}

function startEdit(row: SessionType) {
  editingId.value = row.id;
  draft.value = {
    name: row.name,
    durationH: String(row.estimated_duration_h),
    distanceKm: row.estimated_distance_m != null ? String(row.estimated_distance_m / 1000) : "",
    tss: String(row.estimated_tss),
  };
}

async function saveEdit(id: number) {
  await props.patchSessionType(id, {
    name: draft.value.name,
    estimated_duration_h: Number(draft.value.durationH),
    estimated_distance_m:
      draft.value.distanceKm === "" ? null : Number(draft.value.distanceKm) * 1000,
    estimated_tss: Number(draft.value.tss),
  });
  editingId.value = null;
  await load();
}

async function archive(row: SessionType) {
  await props.deleteSessionType(row.id);
  await load();
}

const visible = computed(() => rows.value);
</script>

<template>
  <ExpandableCard title="Session types" icon="fa-solid fa-layer-group" :is-expandable="false">
    <p v-if="loading" class="state">Loading session types…</p>
    <p v-else-if="error" class="state error">{{ error }}</p>
    <div v-else>
      <div class="toolbar">
        <button type="button" class="btn" @click="openCatalog">Add from catalog</button>
        <button type="button" class="btn" @click="addBlank">New</button>
      </div>
      <div v-if="catalogOpen" class="catalog">
        <button
          v-for="t in templates"
          :key="t.template_id"
          type="button"
          class="catalog-row"
          @click="addFromCatalog(t)"
        >
          <span>{{ t.name }}</span>
          <span class="meta">{{ t.category }} · {{ Math.round(t.tss) }} TSS</span>
        </button>
      </div>
      <table class="table">
        <thead>
          <tr>
            <th>Name</th>
            <th class="num">Duration</th>
            <th class="num">Distance</th>
            <th class="num">TSS</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in visible" :key="row.id">
            <template v-if="editingId === row.id">
              <td><input v-model="draft.name" aria-label="Name" /></td>
              <td class="num"><input v-model="draft.durationH" aria-label="Duration (h)" /></td>
              <td class="num"><input v-model="draft.distanceKm" aria-label="Distance (km)" /></td>
              <td class="num"><input v-model="draft.tss" aria-label="TSS" /></td>
              <td>
                <button type="button" class="btn" @click="saveEdit(row.id)">Save</button>
              </td>
            </template>
            <template v-else>
              <td>{{ row.name }}</td>
              <td class="num">{{ fmtDuration(row.estimated_duration_h) }}</td>
              <td class="num">
                {{ row.estimated_distance_m != null ? fmtKm(row.estimated_distance_m) : "—" }}
              </td>
              <td class="num">{{ Math.round(row.estimated_tss) }}</td>
              <td>
                <button type="button" class="link" @click="startEdit(row)">Edit</button>
                <button type="button" class="link" @click="archive(row)">Archive</button>
              </td>
            </template>
          </tr>
        </tbody>
      </table>
    </div>
  </ExpandableCard>
</template>

<style scoped>
.toolbar {
  display: flex;
  margin-bottom: 0.75rem;
  gap: 0.5rem;
}

.btn,
.link {
  padding: 0.35rem 0.7rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
}

.link {
  border: none;
  background: transparent;
  color: var(--color-brand);
}

.catalog {
  display: flex;
  overflow: auto;
  max-height: 16rem;
  flex-direction: column;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  margin-bottom: 0.75rem;
}

.catalog-row {
  display: flex;
  justify-content: space-between;
  padding: 0.45rem 0.7rem;
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font: inherit;
  text-align: left;
}

.catalog-row:hover {
  background: var(--background-tertiary);
}

.meta {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.table {
  width: 100%;
  border-collapse: collapse;
}

th,
td {
  padding: 0.4rem 0.5rem;
  border-bottom: 1px solid var(--border-primary);
  text-align: left;
}

.num {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

input {
  width: 100%;
  padding: 0.25rem 0.4rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: inherit;
  font: inherit;
}

.state {
  margin: 0;
  color: var(--content-tertiary);
}

.error {
  color: var(--content-negative);
}
</style>
