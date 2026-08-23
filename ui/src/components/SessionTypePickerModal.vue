<script setup lang="ts">
import { onMounted, ref } from "vue";
import Simplebar from "simplebar-vue";
import type { SessionType } from "../lib/api";
import { fmtDuration, fmtKm } from "../lib/format";

const props = defineProps<{
  day: string;
  loadSessionTypes: () => Promise<SessionType[]>;
  createPlanned: (body: { planned_day: string; session_type_id: number }) => Promise<void>;
}>();
const emit = defineEmits<{ cancel: []; created: [] }>();

const types = ref<SessionType[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const selectedId = ref<number | null>(null);

async function load() {
  loading.value = true;
  error.value = null;
  try {
    types.value = await props.loadSessionTypes();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
onMounted(load);

async function save() {
  if (selectedId.value == null) return;
  saving.value = true;
  saveError.value = null;
  try {
    await props.createPlanned({ planned_day: props.day, session_type_id: selectedId.value });
    emit("created");
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="modal-backdrop" @click.self="emit('cancel')">
    <div class="modal" role="dialog" aria-modal="true" aria-labelledby="session-picker-title">
      <header class="modal-head">
        <h3 id="session-picker-title">Plan a session — {{ day }}</h3>
        <button type="button" class="modal-close" aria-label="Close" @click="emit('cancel')">
          ×
        </button>
      </header>
      <Simplebar class="modal-body">
        <div class="modal-body-content">
          <p v-if="loading" class="state-line">Loading session types…</p>
          <p v-else-if="error" class="state-line error">{{ error }}</p>
          <p v-else-if="types.length === 0" class="state-line">
            No session types yet. Add some in the Session types card first.
          </p>
          <div v-else class="list">
            <button
              v-for="row in types"
              :key="row.id"
              type="button"
              class="row"
              :class="{ active: selectedId === row.id }"
              @click="selectedId = row.id"
            >
              <span class="name">{{ row.name }}</span>
              <span class="meta">
                {{ fmtDuration(row.estimated_duration_h) }}
                <template v-if="row.estimated_distance_m != null">
                  · {{ fmtKm(row.estimated_distance_m) }}
                </template>
                · {{ Math.round(row.estimated_tss) }} TSS
              </span>
            </button>
          </div>
          <p v-if="saveError" class="state-line error">{{ saveError }}</p>
        </div>
      </Simplebar>
      <footer class="modal-foot">
        <button type="button" class="btn secondary" @click="emit('cancel')">Cancel</button>
        <button
          type="button"
          class="btn primary"
          :disabled="selectedId == null || saving"
          @click="save"
        >
          {{ saving ? "Saving…" : "Add to calendar" }}
        </button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.5rem;
  background: var(--background-overlay);
  inset: 0;
}

.modal {
  display: flex;
  width: min(480px, 100%);
  max-height: 92vh;
  flex-direction: column;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-primary);
}

.modal-head,
.modal-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.9rem 1.1rem;
  border-width: 0;
  border-style: solid;
  border-color: var(--border-primary);
}

.modal-head {
  border-bottom-width: 1px;
}

.modal-foot {
  justify-content: flex-end;
  border-top-width: 1px;
  gap: 0.5rem;
}

.modal-head h3 {
  margin: 0;
  font-size: var(--text-size-base);
}

.modal-close {
  border: none;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
  font-size: var(--text-size-display-sm);
}

.modal-body {
  min-height: 0;
  flex: 1;
}

.modal-body-content {
  padding: 0.9rem 1.1rem;
}

.list {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.row {
  display: flex;
  width: 100%;
  flex-direction: column;
  padding: 0.5rem 0.7rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-tertiary);
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  gap: 0.2rem;
  text-align: left;
}

.row.active,
.row:hover {
  border-color: var(--color-brand);
}

.name {
  font-weight: var(--font-weight-semibold);
}

.meta {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.btn {
  padding: 0.45rem 0.85rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font: inherit;
}

.secondary {
  border-color: var(--border-secondary);
  background: var(--background-tertiary);
  color: var(--content-primary);
}

.primary {
  background: var(--color-brand);
  color: var(--content-inverse);
}

.btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.state-line {
  margin: 0.4rem 0;
}

.error {
  color: var(--content-negative);
}
</style>
