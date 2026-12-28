<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from "vue";
import { useRouter, type RouteLocationRaw } from "vue-router";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import DateInput from "../../components/DateInput.vue";
import DrawerToolbar from "../../components/DrawerToolbar.vue";
import SideDrawer from "../../components/SideDrawer.vue";
import type { ActivityDescriptor } from "../../lib/activity";
import { fmtActivityWhen } from "../../lib/format";
const WorkoutView = defineAsyncComponent(() => import("../WorkoutView.vue"));
const RecoveryView = defineAsyncComponent(() => import("../RecoveryView.vue"));
import PlannedSessionDetail from "../planning/PlannedSessionDetail.vue";

const props = defineProps<{
  open: boolean;
  activity: ActivityDescriptor | null;
  activities: ActivityDescriptor[];
  weightKg?: number | null;
}>();

const emit = defineEmits<{
  close: [];
  select: [ActivityDescriptor];
  changed: [];
}>();

const router = useRouter();

const copied = ref(false);
const detail = ref<{
  save: () => Promise<void>;
  setTitle: (value: string) => void;
  setDay?: (value: string) => void;
  beginEdit?: () => void;
} | null>(null);
const editable = ref(false);
const editingTitle = ref(false);
const detailTitle = ref("");
const canSave = ref(false);
const saving = ref(false);
const dirty = ref(false);
const plannedDay = ref(props.activity?.day ?? "");
/** Start time from the loaded workout; the calendar only knows the day. */
const loadedWhenLabel = ref("");
let copyTimer: ReturnType<typeof setTimeout> | null = null;

const index = computed(() =>
  props.activity ? props.activities.findIndex((item) => item.key === props.activity?.key) : -1
);
const whenLabel = computed(
  () =>
    loadedWhenLabel.value ||
    fmtActivityWhen(
      null,
      props.activity?.kind === "planned" ? plannedDay.value : props.activity?.day
    )
);
const hasPrevious = computed(() => index.value > 0);
const hasNext = computed(() => index.value >= 0 && index.value < props.activities.length - 1);
const headingTitle = computed(() => detailTitle.value || props.activity?.title || "");

const canonicalRoute = computed<RouteLocationRaw | null>(() => {
  const activity = props.activity;
  if (!activity) return null;
  if (activity.kind === "planned") {
    return {
      name: "planned-session",
      params: { athleteId: activity.athleteId, plannedId: activity.plannedId },
    };
  }
  if (activity.kind === "recovery") {
    return {
      name: "recovery-day",
      params: { athleteId: activity.athleteId, date: activity.date },
    };
  }
  return { name: "workout", params: { workoutId: activity.workoutId } };
});

const pendingLeave = ref<(() => void) | null>(null);

function runOrConfirmLeave(action: () => void) {
  if (!dirty.value) {
    action();
    return;
  }
  pendingLeave.value = action;
}

function confirmPendingLeave() {
  const action = pendingLeave.value;
  pendingLeave.value = null;
  action?.();
}

function selectOffset(offset: number) {
  const next = props.activities[index.value + offset];
  if (!next) return;
  runOrConfirmLeave(() => emit("select", next));
}

function expand() {
  const route = canonicalRoute.value;
  if (!route) return;
  runOrConfirmLeave(() => {
    void router.push(route);
    emit("close");
  });
}

function close() {
  runOrConfirmLeave(() => emit("close"));
}

function onHeadingClick() {
  if (!editable.value || editingTitle.value) return;
  detail.value?.beginEdit?.();
}

async function copyLink() {
  if (!canonicalRoute.value) return;
  const resolved = router.resolve(canonicalRoute.value);
  const url = new URL(resolved.href, document.baseURI).href;
  try {
    await navigator.clipboard.writeText(url);
  } catch {
    return;
  }
  copied.value = true;
  if (copyTimer) clearTimeout(copyTimer);
  copyTimer = setTimeout(() => {
    copied.value = false;
  }, 2000);
}

watch(
  () => props.activity?.key,
  () => {
    copied.value = false;
    loadedWhenLabel.value = "";
    editable.value = false;
    editingTitle.value = false;
    detailTitle.value = "";
    canSave.value = false;
    saving.value = false;
    dirty.value = false;
    plannedDay.value = props.activity?.day ?? "";
  }
);

onBeforeUnmount(() => {
  if (copyTimer) clearTimeout(copyTimer);
});
</script>

<template>
  <SideDrawer
    :open="open"
    :aria-label="activity ? `${activity.title} details` : 'Activity details'"
    @close="close"
  >
    <template #toolbar>
      <DrawerToolbar
        :has-previous="hasPrevious"
        :has-next="hasNext"
        show-expand
        show-copy
        :copied="copied"
        :show-save="editable"
        :can-save="canSave"
        :saving="saving"
        previous-label="Previous activity"
        next-label="Next activity"
        @close="close"
        @expand="expand"
        @previous="selectOffset(-1)"
        @next="selectOffset(1)"
        @copy="copyLink"
        @save="detail?.save()"
      />
    </template>

    <template #title>
      <div v-if="activity" class="drawer-title">
        <i
          :class="[
            'fa-solid',
            activity.kind === 'planned'
              ? 'fa-calendar-day'
              : activity.kind === 'recovery'
                ? 'fa-moon'
                : 'fa-person-biking',
          ]"
          aria-hidden="true"
        />
        <input
          v-if="editingTitle"
          class="title-input"
          aria-label="Title"
          placeholder="Untitled"
          :value="detailTitle"
          @input="detail?.setTitle(($event.target as HTMLInputElement).value)"
        />
        <strong
          v-else
          :class="{ editable }"
          :role="editable ? 'button' : undefined"
          :tabindex="editable ? 0 : undefined"
          @click="onHeadingClick"
          @keydown.enter.prevent="onHeadingClick"
          @keydown.space.prevent="onHeadingClick"
        >
          {{ headingTitle }}
        </strong>
        <DateInput
          v-if="activity.kind === 'planned'"
          :model-value="plannedDay"
          class="when"
          :label="whenLabel"
          :disabled="!editable"
          aria-label="Workout date"
          @update:model-value="detail?.setDay?.($event)"
        />
        <span v-else class="when">{{ whenLabel }}</span>
      </div>
    </template>

    <PlannedSessionDetail
      v-if="activity?.kind === 'planned'"
      :key="activity.key"
      ref="detail"
      embedded
      :athlete-id="activity.athleteId"
      :planned-id="activity.plannedId"
      :weight-kg="weightKg ?? null"
      @changed="emit('changed')"
      @update:editable="editable = $event"
      @update:editing="editingTitle = $event"
      @update:title="detailTitle = $event"
      @update:day="plannedDay = $event"
      @update:can-save="canSave = $event"
      @update:saving="saving = $event"
      @update:dirty="dirty = $event"
    />
    <WorkoutView
      v-else-if="activity?.kind === 'workout'"
      :key="activity.key"
      ref="detail"
      :workout-id="String(activity.workoutId)"
      embedded
      @when="(label) => (loadedWhenLabel = label)"
      @changed="emit('changed')"
      @update:editable="editable = $event"
      @update:editing="editingTitle = $event"
      @update:title="detailTitle = $event"
    />
    <RecoveryView
      v-else-if="activity?.kind === 'recovery'"
      :key="activity.key"
      embedded
      :athlete-id="activity.athleteId"
      :date="activity.date"
    />
  </SideDrawer>
  <ConfirmDialog
    :open="pendingLeave != null"
    title="Discard unsaved changes"
    title-icon="fa-solid fa-triangle-exclamation"
    message="Discard unsaved changes?"
    confirm-text="Discard"
    @cancel="pendingLeave = null"
    @confirm="confirmPendingLeave"
  />
</template>

<style scoped>
.drawer-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--numbers-8);
}

.drawer-title strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drawer-title strong.editable {
  cursor: pointer;
  text-decoration: underline;
  text-decoration-color: var(--color-brand);
  text-decoration-thickness: var(--stroke-width-lg);
  text-underline-offset: var(--numbers-4);
}

.drawer-title .title-input {
  min-width: 0;
  flex: 1 1 auto;
  padding: 0 var(--numbers-6) var(--numbers-4);
  border: 0;
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
  border-bottom: var(--stroke-width-lg) solid var(--color-brand);
  margin: 0 calc(var(--numbers-6) * -1) calc(var(--numbers-4) * -1);
  background: transparent;
  color: inherit;
  font: inherit;
}

.drawer-title .title-input:hover,
.drawer-title .title-input:focus {
  background: var(--background-hover);
}

.drawer-title .title-input::placeholder {
  color: var(--content-muted);
  opacity: 1;
}

.drawer-title .when {
  flex-shrink: 0;
  margin-left: auto;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}
</style>
