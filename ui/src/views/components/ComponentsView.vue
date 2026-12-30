<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import WorkspaceLayout, { type WorkspaceNavItem } from "../../components/WorkspaceLayout.vue";
import ComponentsViewAthleteCard from "./ComponentsViewAthleteCard.vue";
import ComponentsViewBreadcrumb from "./ComponentsViewBreadcrumb.vue";
import ComponentsViewCalendarEntry from "./ComponentsViewCalendarEntry.vue";
import ComponentsViewDropdown from "./ComponentsViewDropdown.vue";
import ComponentsViewExpandableCard from "./ComponentsViewExpandableCard.vue";
import ComponentsViewInputs from "./ComponentsViewInputs.vue";
import ComponentsViewMarkdown from "./ComponentsViewMarkdown.vue";
import ComponentsViewBlockLayout from "./ComponentsViewBlockLayout.vue";
import ComponentsViewTypography from "./ComponentsViewTypography.vue";
import ComponentsViewUserMenu from "./ComponentsViewUserMenu.vue";
import ComponentsViewWorkspace from "./ComponentsViewWorkspace.vue";
import ComponentsViewWorkoutNotes from "./ComponentsViewWorkoutNotes.vue";
import ComponentsViewLapAnalysis from "./ComponentsViewLapAnalysis.vue";
import ComponentsViewCompactRideCurves from "./ComponentsViewCompactRideCurves.vue";
import ComponentsViewRouteRecords from "./ComponentsViewRouteRecords.vue";
import ComponentsViewRecovery from "./ComponentsViewRecovery.vue";
import ComponentsViewWeight from "./ComponentsViewWeight.vue";
import ComponentsViewPowerUnit from "./ComponentsViewPowerUnit.vue";
import ComponentsViewEffortSlider from "./ComponentsViewEffortSlider.vue";
import ComponentsViewDurability from "./ComponentsViewDurability.vue";
import ComponentsViewWelcome from "./ComponentsViewWelcome.vue";
import ComponentsViewCoaching from "./ComponentsViewCoaching.vue";
import ComponentsViewThresholds from "./ComponentsViewThresholds.vue";
import ComponentsViewPhysiology from "./ComponentsViewPhysiology.vue";

const catalogItems: WorkspaceNavItem[] = [
  { key: "dropdown", label: "Dropdown", icon: "fa-solid fa-caret-down" },
  { key: "breadcrumb", label: "Breadcrumb", icon: "fa-solid fa-shoe-prints" },
  { key: "user-menu", label: "User menu", icon: "fa-solid fa-user" },
  { key: "workspace", label: "Workspace", icon: "fa-solid fa-table-columns" },
  { key: "card", label: "Card", icon: "fa-solid fa-address-card" },
  { key: "athlete-card", label: "Athlete card", icon: "fa-solid fa-id-card" },
  { key: "inputs", label: "Inputs", icon: "fa-solid fa-keyboard" },
  { key: "markdown", label: "Markdown", icon: "fa-solid fa-heading" },
  { key: "workout-notes", label: "Workout notes", icon: "fa-solid fa-align-left" },
  { key: "calendar-entry", label: "Calendar entry", icon: "fa-solid fa-calendar-day" },
  { key: "block-layout", label: "Block layout", icon: "fa-solid fa-chart-simple" },
  { key: "lap-analysis", label: "Lap analysis", icon: "fa-solid fa-flag-checkered" },
  {
    key: "compact-ride-curves",
    label: "Compact ride curves",
    icon: "fa-solid fa-chart-line",
  },
  { key: "route-records", label: "Route records", icon: "fa-solid fa-route" },
  { key: "recovery", label: "Recovery", icon: "fa-solid fa-moon" },
  { key: "weight", label: "Weight", icon: "fa-solid fa-weight-scale" },
  { key: "thresholds", label: "Thresholds", icon: "fa-solid fa-sliders" },
  { key: "power-unit", label: "Power unit", icon: "fa-solid fa-bolt" },
  { key: "effort-slider", label: "Effort slider", icon: "fa-solid fa-sliders" },
  { key: "durability", label: "Durability", icon: "fa-solid fa-layer-group" },
  { key: "physiology", label: "Physiology", icon: "fa-solid fa-dna" },
  { key: "typography", label: "Typography", icon: "fa-solid fa-font" },
  { key: "welcome", label: "Welcome", icon: "fa-solid fa-hand-sparkles" },
  { key: "coaching", label: "Coaching", icon: "fa-solid fa-user-group" },
];

const catalogKeys = new Set(catalogItems.map((item) => item.key));

const route = useRoute();
const router = useRouter();

const activeTab = computed(() => {
  const hash = route.hash.replace(/^#/, "");
  return catalogKeys.has(hash) ? hash : "dropdown";
});

function onSelect(key: string) {
  if (!catalogKeys.has(key) || key === activeTab.value) return;
  void router.replace({ hash: `#${key}` });
}
</script>

<template>
  <WorkspaceLayout
    :active-tab="activeTab"
    :items="catalogItems"
    aria-label="Components library"
    @select="onSelect"
  >
    <div class="catalog">
      <h1>Components library</h1>
      <ComponentsViewDropdown v-if="activeTab === 'dropdown'" />
      <ComponentsViewBreadcrumb v-else-if="activeTab === 'breadcrumb'" />
      <ComponentsViewUserMenu v-else-if="activeTab === 'user-menu'" />
      <ComponentsViewWorkspace v-else-if="activeTab === 'workspace'" />
      <ComponentsViewExpandableCard v-else-if="activeTab === 'card'" />
      <ComponentsViewAthleteCard v-else-if="activeTab === 'athlete-card'" />
      <ComponentsViewInputs v-else-if="activeTab === 'inputs'" />
      <ComponentsViewMarkdown v-else-if="activeTab === 'markdown'" />
      <ComponentsViewWorkoutNotes v-else-if="activeTab === 'workout-notes'" />
      <ComponentsViewCalendarEntry v-else-if="activeTab === 'calendar-entry'" />
      <ComponentsViewBlockLayout v-else-if="activeTab === 'block-layout'" />
      <ComponentsViewLapAnalysis v-else-if="activeTab === 'lap-analysis'" />
      <ComponentsViewCompactRideCurves v-else-if="activeTab === 'compact-ride-curves'" />
      <ComponentsViewRouteRecords v-else-if="activeTab === 'route-records'" />
      <ComponentsViewRecovery v-else-if="activeTab === 'recovery'" />
      <ComponentsViewWeight v-else-if="activeTab === 'weight'" />
      <ComponentsViewThresholds v-else-if="activeTab === 'thresholds'" />
      <ComponentsViewPowerUnit v-else-if="activeTab === 'power-unit'" />
      <ComponentsViewEffortSlider v-else-if="activeTab === 'effort-slider'" />
      <ComponentsViewDurability v-else-if="activeTab === 'durability'" />
      <ComponentsViewPhysiology v-else-if="activeTab === 'physiology'" />
      <ComponentsViewTypography v-else-if="activeTab === 'typography'" />
      <ComponentsViewWelcome v-else-if="activeTab === 'welcome'" />
      <ComponentsViewCoaching v-else-if="activeTab === 'coaching'" />
    </div>
  </WorkspaceLayout>
</template>

<style scoped>
.catalog {
  min-width: 0;
  padding: var(--numbers-20) 0 var(--numbers-32);
}

h1 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-page-title);
  font-weight: var(--font-weight-semibold);
}

@media (width <= 800px) {
  .workspace :deep(.tabs) {
    flex-flow: row nowrap;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .workspace :deep(.tabs)::-webkit-scrollbar {
    display: none;
  }

  .workspace :deep(.tab-slot) {
    flex: 0 0 auto;
  }
}
</style>
