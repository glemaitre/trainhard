<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { WorkoutTemplate } from '../lib/api'

const props = defineProps<{
  day: string
  loadTemplates: () => Promise<WorkoutTemplate[]>
  createPlanned: (body: {
    planned_day: string
    template_id: string
    notes?: string
  }) => Promise<void>
}>()
const emit = defineEmits<{
  cancel: []
  created: []
}>()

const templates = ref<WorkoutTemplate[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const saving = ref(false)
const saveError = ref<string | null>(null)
const notes = ref('')
const selectedId = ref<string | null>(null)

async function load() {
  loading.value = true
  error.value = null
  try {
    templates.value = await props.loadTemplates()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}
onMounted(load)

// Group templates by tradition for the picker; sort by category within.
const CATEGORY_ORDER = [
  'Recovery',
  'Endurance',
  'Tempo',
  'Threshold',
  'VO2max',
  'Anaerobic',
  'Sprint',
]
const grouped = computed(() => {
  const byTrad = new Map<string, WorkoutTemplate[]>()
  for (const t of templates.value) {
    if (!byTrad.has(t.tradition)) byTrad.set(t.tradition, [])
    byTrad.get(t.tradition)!.push(t)
  }
  for (const list of byTrad.values()) {
    list.sort(
      (a, b) =>
        CATEGORY_ORDER.indexOf(a.category) -
          CATEGORY_ORDER.indexOf(b.category) ||
        a.name.localeCompare(b.name),
    )
  }
  return [...byTrad.entries()]
})

const selected = computed(() =>
  templates.value.find((t) => t.template_id === selectedId.value) ?? null,
)

function fmtH(h: number): string {
  if (h < 1) return `${Math.round(h * 60)} min`
  const hours = Math.floor(h)
  const mins = Math.round((h - hours) * 60)
  return mins ? `${hours} h ${mins} min` : `${hours} h`
}

async function save() {
  if (!selectedId.value) return
  saving.value = true
  saveError.value = null
  try {
    await props.createPlanned({
      planned_day: props.day,
      template_id: selectedId.value,
      notes: notes.value || undefined,
    })
    emit('created')
  } catch (e) {
    saveError.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="modal-backdrop" @click.self="emit('cancel')">
    <div
      class="modal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="picker-title"
    >
      <header class="modal-head">
        <h3 id="picker-title">Plan a workout — {{ day }}</h3>
        <button
          type="button"
          class="modal-close"
          aria-label="Close"
          @click="emit('cancel')"
        >
          ×
        </button>
      </header>

      <div class="modal-body">
        <p v-if="loading" class="state-line text-muted">Loading templates…</p>
        <p v-else-if="error" class="state-line error">{{ error }}</p>

        <template v-else>
          <div class="picker-grid">
            <div class="picker-list">
              <div v-for="[tradition, list] in grouped" :key="tradition">
                <h4 class="tradition-label">{{ tradition }}</h4>
                <button
                  v-for="t in list"
                  :key="t.template_id"
                  type="button"
                  class="tpl"
                  :class="{ active: selectedId === t.template_id }"
                  @click="selectedId = t.template_id"
                >
                  <div class="tpl-row1">
                    <span class="tpl-name">{{ t.name }}</span>
                    <span class="tpl-cat">{{ t.category }}</span>
                  </div>
                  <div class="tpl-row2">
                    <span>{{ fmtH(t.duration_h) }}</span>
                    <span>IF {{ t.intensity_factor.toFixed(2) }}</span>
                    <span>{{ Math.round(t.tss) }} TSS</span>
                  </div>
                </button>
              </div>
            </div>
            <aside class="picker-detail">
              <template v-if="selected">
                <h4>{{ selected.name }}</h4>
                <p class="detail-desc">{{ selected.description }}</p>
                <table class="detail-segments">
                  <thead>
                    <tr>
                      <th>Segment</th>
                      <th class="num">Duration</th>
                      <th class="num">% FTP</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(s, i) in selected.segments" :key="i">
                      <td>{{ s.label }}</td>
                      <td class="num">{{ fmtH(s.duration_s / 3600) }}</td>
                      <td class="num">{{ Math.round(s.pct_ftp * 100) }}%</td>
                    </tr>
                  </tbody>
                </table>
                <label class="notes-label">
                  Notes (optional)
                  <textarea
                    v-model="notes"
                    rows="2"
                    placeholder="e.g. lake loop, indoor on trainer…"
                    class="notes-input"
                  />
                </label>
              </template>
              <p v-else class="text-muted">
                Pick a template to see its segment breakdown.
              </p>
            </aside>
          </div>
        </template>
        <p v-if="saveError" class="state-line error">{{ saveError }}</p>
      </div>

      <footer class="modal-foot">
        <button
          type="button"
          class="btn btn-secondary"
          @click="emit('cancel')"
        >
          Cancel
        </button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!selectedId || saving"
          @click="save"
        >
          {{ saving ? 'Saving…' : 'Add to calendar' }}
        </button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
  padding: 1.5rem;
}
.modal {
  background: var(--bg-primary);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  width: min(880px, 100%);
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
}
.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.9rem 1.1rem;
  border-bottom: 1px solid var(--border-primary);
}
.modal-head h3 {
  margin: 0;
  font-size: 1rem;
  font-weight: 600;
}
.modal-close {
  background: transparent;
  border: none;
  font-size: 1.4rem;
  line-height: 1;
  color: var(--text-tertiary);
  cursor: pointer;
  padding: 0 0.3rem;
}
.modal-close:hover {
  color: var(--text-primary);
}
.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 0.9rem 1.1rem;
}
.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
  padding: 0.75rem 1.1rem;
  border-top: 1px solid var(--border-primary);
}
.picker-grid {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) minmax(260px, 1fr);
  gap: 1rem;
}
@media (max-width: 640px) {
  .picker-grid {
    grid-template-columns: 1fr;
  }
}
.picker-list {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}
.tradition-label {
  margin: 0.8rem 0 0.35rem;
  font-size: 0.78rem;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--text-tertiary);
}
.tradition-label:first-child {
  margin-top: 0;
}
.tpl {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  width: 100%;
  text-align: left;
  background: var(--bg-tertiary);
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  padding: 0.5rem 0.7rem;
  cursor: pointer;
  font: inherit;
  font-size: 0.85rem;
  color: var(--text-primary);
}
.tpl:hover {
  border-color: var(--brand-primary);
}
.tpl.active {
  border-color: var(--brand-primary);
  background: rgba(255, 102, 0, 0.10);
}
.tpl-row1 {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
}
.tpl-name {
  font-weight: 600;
}
.tpl-cat {
  font-size: 0.72rem;
  color: var(--text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.tpl-row2 {
  display: flex;
  gap: 0.8rem;
  font-size: 0.78rem;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
}
.picker-detail {
  border-left: 1px solid var(--border-primary);
  padding-left: 1rem;
}
@media (max-width: 640px) {
  .picker-detail {
    border-left: none;
    padding-left: 0;
    border-top: 1px solid var(--border-primary);
    padding-top: 0.8rem;
  }
}
.picker-detail h4 {
  margin: 0 0 0.4rem;
  font-size: 0.95rem;
}
.detail-desc {
  margin: 0 0 0.6rem;
  color: var(--text-secondary);
  font-size: 0.85rem;
}
.detail-segments {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.82rem;
  margin-bottom: 0.75rem;
}
.detail-segments th,
.detail-segments td {
  text-align: left;
  padding: 0.3rem 0.45rem;
  border-bottom: 1px solid var(--border-primary);
}
.detail-segments th.num,
.detail-segments td.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.notes-label {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  font-size: 0.8rem;
  color: var(--text-secondary);
}
.notes-input {
  font: inherit;
  font-size: 0.85rem;
  padding: 0.4rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--bg-primary);
  color: var(--text-primary);
  resize: vertical;
}
.btn {
  font: inherit;
  font-size: 0.85rem;
  padding: 0.45rem 0.85rem;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  cursor: pointer;
}
.btn-secondary {
  background: var(--bg-tertiary);
  border-color: var(--border-secondary);
  color: var(--text-primary);
}
.btn-secondary:hover {
  border-color: var(--text-tertiary);
}
.btn-primary {
  background: var(--brand-primary);
  color: #fff;
}
.btn-primary:hover:not(:disabled) {
  filter: brightness(1.08);
}
.btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.text-muted {
  color: var(--text-tertiary);
}
.state-line {
  margin: 0.4rem 0;
}
.state-line.error {
  color: var(--status-error);
}
</style>
