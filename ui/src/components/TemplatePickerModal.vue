<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type {
  PlannedWorkoutCreate,
  PlannedWorkoutPatch,
  BlockLayoutNode,
  TemplateGroup,
  WorkoutTemplate,
  BlockLayout,
} from "../lib/api";
import { fmtActivityWhen } from "../lib/format";
import { TEMPLATE_GROUPS, templateGroupColor } from "../lib/templateGroups";
import { fallbackBlockLayout, nodeDurationS, powerTargetLabel } from "../lib/blockLayout";
import { addDaysIso } from "../lib/timeWindow";
import DropdownMenu from "./DropdownMenu.vue";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import SideDrawer from "./SideDrawer.vue";

const props = defineProps<{
  open: boolean;
  day: string | null;
  loadTemplates: () => Promise<WorkoutTemplate[]>;
  createPlanned: (body: PlannedWorkoutCreate) => Promise<void>;
  ftpWatts?: number | null;
  mapWatts?: number | null;
}>();
const emit = defineEmits<{ cancel: []; created: [] }>();

const templates = ref<WorkoutTemplate[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const selectedId = ref<string | null>(null);
const selectedDay = ref(props.day ?? "");
const sessionGroup = ref<TemplateGroup>("endurance");

function blankDraft(): PlannedWorkoutPatch {
  return {
    name: "",
    total_duration_s: 3600,
    block_layout: fallbackBlockLayout(),
    notes: null,
  };
}

const overrides = ref<PlannedWorkoutPatch>(blankDraft());

const formattedDay = computed(() => fmtActivityWhen(null, selectedDay.value));
const selected = computed(
  () => templates.value.find((template) => template.template_id === selectedId.value) ?? null
);
const grouped = computed(() =>
  TEMPLATE_GROUPS.map((group) => ({
    ...group,
    templates: templates.value
      .filter((template) => template.group === group.value)
      .sort((a, b) => a.name.localeCompare(b.name)),
  })).filter((group) => group.templates.length > 0)
);

function groupSelection(group: WorkoutTemplate["group"]): string | null {
  return selected.value?.group === group ? selected.value.name : null;
}

function blockLayoutDuration(template: WorkoutTemplate): number {
  function nodeDuration(node: WorkoutTemplate["block_layout"]["nodes"][number]): number {
    if (node.type === "step") return nodeDurationS(node);
    return node.count * node.nodes.reduce((total, child) => total + nodeDuration(child), 0);
  }
  return template.block_layout.nodes.reduce((total, node) => total + nodeDuration(node), 0);
}

async function load() {
  loading.value = true;
  error.value = null;
  try {
    templates.value = await props.loadTemplates();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

function close() {
  if (!saving.value) emit("cancel");
}

function resetDraft() {
  selectedId.value = null;
  sessionGroup.value = "endurance";
  overrides.value = blankDraft();
  saveError.value = null;
}

function shiftDay(days: number) {
  selectedDay.value = addDaysIso(selectedDay.value, days);
}

function namedBlockLayout(source: BlockLayout): BlockLayout {
  const block_layout = JSON.parse(JSON.stringify(source)) as BlockLayout;
  const nameNodes = (nodes: BlockLayoutNode[]) => {
    for (const node of nodes) {
      if (node.type === "step") node.label = powerTargetLabel(node.power);
      else nameNodes(node.nodes);
    }
  };
  nameNodes(block_layout.nodes);
  return block_layout;
}

async function save() {
  if (!overrides.value.name) return;
  saving.value = true;
  saveError.value = null;
  try {
    await props.createPlanned({
      planned_day: selectedDay.value,
      ...(selected.value
        ? { template_id: selected.value.template_id }
        : { group: sessionGroup.value }),
      ...overrides.value,
    });
    emit("created");
  } catch (e) {
    saveError.value = (e as Error).message;
  } finally {
    saving.value = false;
  }
}

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    resetDraft();
    void load();
  },
  { immediate: true }
);
watch(
  () => props.day,
  (day) => {
    if (day) selectedDay.value = day;
  }
);
watch(selected, (template) => {
  if (!template) {
    overrides.value = blankDraft();
    return;
  }
  sessionGroup.value = template.group;
  overrides.value = {
    name: template.name,
    total_duration_s: template.default_duration_s ?? blockLayoutDuration(template),
    ...(template.default_distance_m == null ? {} : { distance_m: template.default_distance_m }),
    block_layout: namedBlockLayout(template.block_layout),
    notes: null,
  };
});
</script>

<template>
  <SideDrawer
    :open="open"
    :aria-label="formattedDay"
    width="92dvw"
    max-width="56rem"
    @close="close"
  >
    <template #toolbar>
      <div class="drawer-toolbar">
        <div class="navigation">
          <button type="button" class="icon-button" aria-label="Close" title="Close" @click="close">
            <i class="fa-solid fa-angles-right" aria-hidden="true" />
          </button>
          <span class="separator" aria-hidden="true" />
          <button
            type="button"
            class="icon-button"
            aria-label="Previous day"
            title="Previous day"
            @click="shiftDay(-1)"
          >
            <i class="fa-solid fa-chevron-up" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="icon-button"
            aria-label="Next day"
            title="Next day"
            @click="shiftDay(1)"
          >
            <i class="fa-solid fa-chevron-down" aria-hidden="true" />
          </button>
        </div>
        <div class="actions">
          <button
            type="button"
            class="toolbar-btn primary"
            data-testid="add-to-calendar"
            :disabled="!overrides.name || saving"
            :aria-label="saving ? 'Saving…' : 'Add to calendar'"
            :title="saving ? 'Saving…' : 'Add to calendar'"
            @click="save"
          >
            <i
              :class="saving ? 'fa-solid fa-spinner fa-spin' : 'fa-solid fa-plus'"
              aria-hidden="true"
            />
          </button>
        </div>
      </div>
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-calendar-plus" aria-hidden="true" />
        <h2>{{ formattedDay }}</h2>
      </div>
    </template>

    <form id="add-planned-workout-form" class="template-picker" @submit.prevent="save">
      <p v-if="loading" class="state-line">Loading workout sessions…</p>
      <p v-else-if="error" class="state-line error">{{ error }}</p>
      <template v-else>
        <p v-if="templates.length === 0" class="state-line">
          No workout sessions are available yet.
        </p>
        <section class="template-section">
          <div class="picker-list">
            <DropdownMenu v-for="group in grouped" :key="group.value">
              <template #trigger="{ open, toggle, triggerAttrs }">
                <button
                  v-bind="triggerAttrs"
                  type="button"
                  class="group-trigger"
                  :class="{ open, active: groupSelection(group.value) !== null }"
                  :style="{ borderLeftColor: templateGroupColor(group.value) ?? undefined }"
                  :aria-label="group.label"
                  @click="toggle"
                >
                  <span>{{ groupSelection(group.value) ?? group.label }}</span>
                  <i class="fa-solid fa-chevron-down" aria-hidden="true" />
                </button>
              </template>
              <template #default="{ close: closeMenu }">
                <button
                  v-for="template in group.templates"
                  :key="template.template_id"
                  type="button"
                  class="template"
                  role="menuitem"
                  :class="{ active: selectedId === template.template_id }"
                  @click="
                    () => {
                      closeMenu();
                      selectedId = template.template_id;
                    }
                  "
                >
                  <strong>{{ template.name }}</strong>
                  <span>
                    {{ Math.round((template.default_duration_s ?? 0) / 60) }} min ·
                    {{ Math.round(template.tss) }} TSS ·
                    {{ template.intensity_factor.toFixed(2) }} IF
                  </span>
                </button>
              </template>
            </DropdownMenu>
            <button
              type="button"
              class="clear"
              data-testid="clear-template"
              :disabled="selectedId == null && (overrides.block_layout?.nodes.length ?? 0) === 0"
              @click="resetDraft"
            >
              Clear
            </button>
          </div>
        </section>
        <PlannedWorkoutEditor
          v-model="overrides"
          v-model:group="sessionGroup"
          :group-editable="selected === null"
          :ftp-watts="ftpWatts"
          :map-watts="mapWatts"
          :reveal-block-layout="selected !== null"
          data-testid="planned-workout-editor"
        />
      </template>
      <p v-if="saveError" class="state-line error" role="alert">{{ saveError }}</p>
    </form>
  </SideDrawer>
</template>

<style scoped>
.template-picker {
  display: grid;
  gap: var(--numbers-20);
}

.template-section {
  display: grid;
  align-content: start;
}

.picker-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--numbers-8);
}

.group-trigger {
  display: inline-flex;
  max-width: 16rem;
  align-items: center;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  border-left-width: 3px;
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
  gap: var(--numbers-8);
}

.group-trigger.active {
  border-color: var(--border-brand);
  background: var(--background-brand-muted);
  color: var(--content-primary);
}

.group-trigger span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-trigger i {
  flex-shrink: 0;
  font-size: var(--text-size-tiny);
  transition: transform 0.15s ease;
}

.group-trigger.open i {
  transform: rotate(180deg);
}

.clear {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-8) var(--numbers-10);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-control);
}

.clear:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.clear:hover:not(:disabled) {
  border-color: var(--border-brand);
  color: var(--content-primary);
}

.template {
  display: grid;
  width: 100%;
  padding: var(--numbers-8) var(--numbers-11);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-primary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-1);
  text-align: left;
  white-space: nowrap;
}

.template span,
.state-line {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
}

.template:hover,
.template.active {
  background: var(--background-hover);
  color: var(--color-brand);
}

.state-line {
  margin: 0;
}

.error {
  color: var(--content-negative);
}

.drawer-toolbar {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--numbers-10);

  .toolbar-btn {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    align-items: center;
    justify-content: center;
    padding: 0;
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-base);
    transition:
      color 0.12s ease,
      border-color 0.12s ease,
      background 0.12s ease;
  }

  .toolbar-btn:disabled {
    cursor: not-allowed;
    opacity: 0.55;
  }

  .toolbar-btn:hover:not(:disabled) {
    border-color: var(--color-brand);
    background: var(--background-tertiary);
    color: var(--color-brand);
  }

  .icon-button {
    display: inline-flex;
    width: var(--numbers-32);
    height: var(--numbers-32);
    align-items: center;
    justify-content: center;
    padding: 0;
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--content-secondary);
  }

  .icon-button:focus-visible {
    outline: var(--stroke-width-lg) solid var(--border-focus);
  }

  .icon-button:hover:not(:disabled) {
    background: var(--background-hover);
    color: var(--content-primary);
  }

  .toolbar-btn.primary {
    border-color: var(--color-brand);
    background: var(--background-brand-subtle);
    color: var(--color-brand);
  }
}

.navigation {
  display: inline-flex;
  align-items: center;
  gap: var(--numbers-4);
}

.separator {
  width: var(--numbers-1);
  height: var(--numbers-24);
  margin: 0 var(--numbers-4);
  background: var(--border-primary);
}

.actions {
  display: flex;
  gap: var(--numbers-8);
}

.drawer-title {
  display: flex;
  align-items: center;
  gap: var(--numbers-10);

  h2 {
    margin: 0;
    font-size: var(--text-size-section-title);
  }
}
</style>
