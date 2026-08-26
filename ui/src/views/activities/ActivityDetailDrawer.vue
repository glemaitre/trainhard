<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRouter, type RouteLocationRaw } from "vue-router";
import ActivityDrawerToolbar from "../../components/ActivityDrawerToolbar.vue";
import SideDrawer from "../../components/SideDrawer.vue";
import type { ActivityDescriptor } from "../../lib/activity";
import { fmtActivityWhen } from "../../lib/format";
import WorkoutView from "../WorkoutView.vue";
import PlannedSessionDetail from "../planning/PlannedSessionDetail.vue";

const props = defineProps<{
  open: boolean;
  activity: ActivityDescriptor | null;
  activities: ActivityDescriptor[];
}>();

const emit = defineEmits<{
  close: [];
  select: [ActivityDescriptor];
  changed: [];
}>();

const router = useRouter();

const copied = ref(false);
/** Start time from the loaded workout; the calendar only knows the day. */
const loadedWhenLabel = ref("");
let copyTimer: ReturnType<typeof setTimeout> | null = null;

const index = computed(() =>
  props.activity ? props.activities.findIndex((item) => item.key === props.activity?.key) : -1
);
const whenLabel = computed(
  () => loadedWhenLabel.value || fmtActivityWhen(null, props.activity?.day)
);
const hasPrevious = computed(() => index.value > 0);
const hasNext = computed(() => index.value >= 0 && index.value < props.activities.length - 1);

const canonicalRoute = computed<RouteLocationRaw | null>(() => {
  const activity = props.activity;
  if (!activity) return null;
  if (activity.kind === "planned") {
    return {
      name: "planned-session",
      params: { athleteId: activity.athleteId, plannedId: activity.plannedId },
    };
  }
  return { name: "workout", params: { workoutId: activity.workoutId } };
});

function selectOffset(offset: number) {
  const next = props.activities[index.value + offset];
  if (next) emit("select", next);
}

function expand() {
  if (!canonicalRoute.value) return;
  void router.push(canonicalRoute.value);
  emit("close");
}

async function copyLink() {
  if (!canonicalRoute.value) return;
  const resolved = router.resolve(canonicalRoute.value);
  const url = new URL(resolved.href, document.baseURI).href;
  await navigator.clipboard.writeText(url);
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
    @close="emit('close')"
  >
    <template #toolbar>
      <ActivityDrawerToolbar
        :has-previous="hasPrevious"
        :has-next="hasNext"
        :copied="copied"
        @close="emit('close')"
        @expand="expand"
        @previous="selectOffset(-1)"
        @next="selectOffset(1)"
        @copy="copyLink"
      />
    </template>

    <template #title>
      <div v-if="activity" class="drawer-title">
        <i
          :class="[
            'fa-solid',
            activity.kind === 'planned' ? 'fa-calendar-day' : 'fa-person-biking',
          ]"
          aria-hidden="true"
        />
        <strong>{{ activity.title }}</strong>
        <span class="when">{{ whenLabel }}</span>
      </div>
    </template>

    <PlannedSessionDetail
      v-if="activity?.kind === 'planned'"
      :key="activity.key"
      :athlete-id="activity.athleteId"
      :planned-id="activity.plannedId"
      @changed="emit('changed')"
    />
    <WorkoutView
      v-else-if="activity?.kind === 'workout'"
      :key="activity.key"
      :workout-id="String(activity.workoutId)"
      embedded
      @when="(label) => (loadedWhenLabel = label)"
    />
  </SideDrawer>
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

.drawer-title .when {
  flex-shrink: 0;
  margin-left: auto;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}
</style>
