<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { SavedRouteDetail, SavedRouteSummary } from "../lib/api";
import {
  clonePlannedRoute,
  emptyPlannedRoute,
  type PlannedRoute,
  type PlannedRouteWaypoint,
  type RouteElevation,
  type RouteLeg,
} from "../lib/plannedRoute";
import DrawerToolbar from "./DrawerToolbar.vue";
import PlannedRouteCard from "./PlannedRouteCard.vue";
import SideDrawer from "./SideDrawer.vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    mode: "new" | "edit" | "duplicate";
    route: SavedRouteDetail | null;
    saving?: boolean;
    error?: string | null;
    loadSavedRoutes?: () => Promise<SavedRouteSummary[]>;
    loadSavedRoute?: (id: number) => Promise<SavedRouteDetail>;
    routeLeg?: RouteLeg;
    routeElevation?: RouteElevation;
  }>(),
  {
    saving: false,
    error: null,
    routeLeg: (start, end) => Promise.resolve([start, end]),
    routeElevation: (points: PlannedRouteWaypoint[]) => Promise.resolve(points.map(() => null)),
  }
);
const emit = defineEmits<{
  close: [];
  save: [geometry: PlannedRoute];
}>();

const geometry = ref<PlannedRoute | null>(null);
const canSave = computed(
  () => (geometry.value?.waypoints.length ?? 0) >= 2 && (geometry.value?.points.length ?? 0) >= 2
);

function close() {
  if (!props.saving) emit("close");
}

function save() {
  if (geometry.value) emit("save", geometry.value);
}

watch(
  () => [props.open, props.mode, props.route?.id] as const,
  () => {
    if (!props.open) {
      geometry.value = null;
    } else if (props.mode === "new") {
      geometry.value = emptyPlannedRoute();
    } else {
      geometry.value = props.route ? clonePlannedRoute(props.route.geometry) : null;
    }
  },
  { immediate: true }
);
</script>

<template>
  <SideDrawer
    :open="open"
    :aria-label="
      mode === 'new'
        ? 'Add route record'
        : mode === 'edit'
          ? 'Edit route record'
          : 'Duplicate route record'
    "
    width="92dvw"
    max-width="64rem"
    @close="close"
  >
    <template #toolbar>
      <DrawerToolbar
        :show-nav="false"
        show-save
        save-primary
        save-form="saved-route-editor-form"
        :save-icon="mode === 'new' ? 'plus' : 'floppy-disk'"
        :save-label="mode === 'new' ? 'Add route record' : 'Save route record'"
        :save-title="mode === 'new' ? 'Add route record' : 'Save route record'"
        :can-save="canSave"
        :saving="saving"
        @close="close"
      />
    </template>

    <template #title>
      <div class="drawer-title">
        <i class="fa-solid fa-route" aria-hidden="true" />
        <h2>
          {{
            mode === "new"
              ? "Add route record"
              : mode === "edit"
                ? "Edit route record"
                : "Duplicate route record"
          }}
        </h2>
      </div>
    </template>

    <form v-if="open" id="saved-route-editor-form" class="editor-form" @submit.prevent="save">
      <PlannedRouteCard
        v-model="geometry"
        :name="route?.name ?? 'New route'"
        initially-editable
        :load-saved-routes="loadSavedRoutes"
        :load-saved-route="loadSavedRoute"
        :route-leg="routeLeg"
        :route-elevation="routeElevation"
      />
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </form>
  </SideDrawer>
</template>

<style scoped>
.drawer-title {
  display: flex;
  align-items: center;
  gap: var(--numbers-10);
}

h2 {
  margin: 0;
  font-size: var(--text-size-section-title);
}

.editor-form {
  display: grid;
  gap: var(--numbers-12);
}

.error {
  margin: 0;
  color: var(--content-negative);
}
</style>
